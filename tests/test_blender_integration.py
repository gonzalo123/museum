"""Opt-in real Blender build, reopen and GLB semantic inspection."""

import json
import os
import shutil
import struct
import subprocess
from pathlib import Path
from typing import Any, cast

import pytest

from virtual_museum.blender.artifacts import directory_manifest
from virtual_museum.blender.pipeline import build_blender_slice
from virtual_museum.blender.prepare import sha256_file


@pytest.mark.blender_integration
def test_real_blender_build_reopens_and_exports_semantic_glb(tmp_path: Path) -> None:
    if os.environ.get("RUN_BLENDER_INTEGRATION") != "1":
        pytest.skip("set RUN_BLENDER_INTEGRATION=1 or use make blender-integration")
    blender = _blender_executable()
    if blender is None:
        pytest.fail("Blender 4.5 or later is required for the explicit integration gate")
    plan_path = Path("output/museum-plan.v1.json")
    catalog_path = Path("output/catalog.json")
    if not plan_path.is_file() or not catalog_path.is_file():
        pytest.fail("run make import and make plan before Blender integration")
    source_before = {path: sha256_file(path) for path in (plan_path, catalog_path)}
    output = tmp_path / "slice"

    first = build_blender_slice(
        plan_path,
        catalog_path,
        output_path=output,
        blender_bin=blender,
    )

    assert first.report is not None
    assert first.report.object_counts.model_dump() == {
        "rooms": 1,
        "walls": 4,
        "floors": 1,
        "paintings": 2,
        "frames": 2,
        "label_anchors": 2,
        "lights": 2,
        "cameras": 1,
    }
    _assert_blend_reopens(blender, output / "museum.blend")
    gltf = _glb_json(output / "museum.glb")
    extras = {
        node.get("extras", {}).get("artwork_id"): node.get("extras", {})
        for node in gltf["nodes"]
        if node.get("extras", {}).get("interactive") is True
    }
    assert set(extras) == {
        "242071c1640a803bba34c7829e4cb2d7",
        "53be594f9baa45aeaed520524097bcd4",
    }
    assert all(item["interactive"] for item in extras.values())
    assert {item["title"] for item in extras.values()} == {"Aretusa", "La dríade"}
    assert len(gltf.get("cameras", [])) == 1
    assert "KHR_lights_punctual" in gltf.get("extensions", {})
    first_semantics = _semantic_manifest(output)

    second = build_blender_slice(
        plan_path,
        catalog_path,
        output_path=output,
        blender_bin=blender,
    )

    assert second.report is not None
    assert _semantic_manifest(output) == first_semantics
    assert {path: sha256_file(path) for path in source_before} == source_before


def _blender_executable() -> Path | None:
    configured = os.environ.get("BLENDER_BIN", "").strip()
    candidates = [
        Path(configured) if configured else None,
        Path(found) if (found := shutil.which("blender")) else None,
        Path("/Applications/Blender.app/Contents/MacOS/Blender"),
    ]
    return next((item for item in candidates if item is not None and item.is_file()), None)


def _assert_blend_reopens(blender: Path, blend: Path) -> None:
    expression = (
        "import bpy; "
        "assert len([o for o in bpy.data.objects if o.name.startswith('artwork_')]) == 2; "
        "assert len([o for o in bpy.data.objects if o.type == 'LIGHT']) == 2; "
        "assert bpy.context.scene.camera.name == 'camera_preview'; "
        "assert all(i.packed_file is not None for i in bpy.data.images "
        "if i.name.startswith('VM_IMAGE_'))"
    )
    result = subprocess.run(
        [str(blender), "--background", str(blend), "--python-expr", expression],
        check=False,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert result.returncode == 0, result.stdout + result.stderr


def _glb_json(path: Path) -> dict[str, Any]:
    with path.open("rb") as handle:
        magic, version, _ = struct.unpack("<4sII", handle.read(12))
        chunk_length, chunk_type = struct.unpack("<II", handle.read(8))
        content = handle.read(chunk_length)
    assert (magic, version, chunk_type) == (b"glTF", 2, 0x4E4F534A)
    return cast(dict[str, Any], json.loads(content.rstrip(b" \x00").decode("utf-8")))


def _semantic_manifest(output: Path) -> dict[str, object]:
    report = json.loads((output / "build-report.json").read_text(encoding="utf-8"))
    spec = json.loads((output / "blender-build-spec.json").read_text(encoding="utf-8"))
    return {
        "room": spec["room"],
        "paintings": spec["paintings"],
        "object_counts": report["object_counts"],
        "artwork_ids": report["artwork_ids"],
        "textures": {key: value for key, value in directory_manifest(output / "textures").items()},
    }
