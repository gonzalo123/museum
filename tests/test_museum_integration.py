"""Opt-in real complete-museum build, reopen, GLB and determinism acceptance."""

import json
import os
import shutil
import struct
import subprocess
from pathlib import Path
from typing import Any, cast

import pytest
from PIL import Image

from virtual_museum.blender.artifacts import directory_manifest
from virtual_museum.blender.complete_models import COMPLETE_ROUTE_IDS
from virtual_museum.blender.complete_pipeline import build_complete_museum
from virtual_museum.blender.prepare import sha256_file


@pytest.mark.museum_integration
def test_real_complete_museum_reopens_exports_and_is_semantically_deterministic(
    tmp_path: Path,
) -> None:
    if os.environ.get("RUN_MUSEUM_INTEGRATION") != "1":
        pytest.skip("set RUN_MUSEUM_INTEGRATION=1 or use make museum-integration")
    blender = _blender_executable()
    if blender is None:
        pytest.fail("Blender 4.5 or later is required for the explicit integration gate")
    plan_path = Path("output/museum-plan.v1.json")
    catalog_path = Path("output/catalog.json")
    if not plan_path.is_file() or not catalog_path.is_file():
        pytest.fail("run make import and make plan before complete-museum integration")
    source_hashes = {path: sha256_file(path) for path in (plan_path, catalog_path)}
    db_state = _filesystem_state(Path("db"))
    slice_state = (
        directory_manifest(Path("output/blender-slice"))
        if Path("output/blender-slice").is_dir()
        else {}
    )
    output = tmp_path / "generated"

    first = build_complete_museum(
        plan_path,
        catalog_path,
        output_path=output,
        blender_bin=blender,
    )

    assert first.report is not None
    assert first.report.object_counts.model_dump() == {
        "room_collections": 2,
        "room_floors": 2,
        "wall_segments": 12,
        "corridor_segments": 4,
        "paintings": 8,
        "frames": 8,
        "label_anchors": 8,
        "route_stops": 8,
        "painting_lights": 8,
        "room_fills": 2,
        "visitor_spawns": 1,
        "exported_cameras": 1,
    }
    _assert_blend_reopens(blender, output / "museum.blend")
    gltf = _glb_json(output / "museum.glb")
    interactive = {
        node["name"]: node.get("extras", {})
        for node in gltf["nodes"]
        if node.get("extras", {}).get("interactive") is True
    }
    expected_names = {f"artwork_{artwork_id}" for artwork_id in COMPLETE_ROUTE_IDS}
    assert set(interactive) == expected_names
    assert {item["artwork_id"] for item in interactive.values()} == set(COMPLETE_ROUTE_IDS)
    assert len(gltf["images"]) == len(gltf["textures"]) == 8
    assert all("bufferView" in image and "uri" not in image for image in gltf["images"])
    assert len(gltf["cameras"]) == 1
    assert "KHR_lights_punctual" in gltf["extensions"]
    assert len(gltf["extensions"]["KHR_lights_punctual"]["lights"]) == 10
    assert {
        node["name"]
        for node in gltf["nodes"]
        if node.get("name", "").startswith("fill_")
        and "KHR_lights_punctual" in node.get("extensions", {})
    } == {"fill_bodies-of-nature", "fill_desire-and-response"}
    assert not any(node.get("name", "").startswith("camera_preview") for node in gltf["nodes"])
    assert sum(node.get("extras", {}).get("collider") is True for node in gltf["nodes"]) == 18
    content = json.loads((output / "museum-content.json").read_text(encoding="utf-8"))
    assert {artwork["object_name"] for artwork in content["artworks"]} == expected_names
    for filename in ("preview.png", "preview-room2.png", "preview-final.png"):
        with Image.open(output / filename) as image:
            assert image.size == (960, 540)
            assert image.getbbox() is not None
    deterministic = {
        "spec": (output / "complete-museum-build-spec.json").read_bytes(),
        "content": (output / "museum-content.json").read_bytes(),
        "semantic": first.report.semantic_scene_sha256,
    }

    second = build_complete_museum(
        plan_path,
        catalog_path,
        output_path=output,
        blender_bin=blender,
    )

    assert second.report is not None
    assert (output / "complete-museum-build-spec.json").read_bytes() == deterministic["spec"]
    assert (output / "museum-content.json").read_bytes() == deterministic["content"]
    assert second.report.semantic_scene_sha256 == deterministic["semantic"]
    assert {path: sha256_file(path) for path in source_hashes} == source_hashes
    assert _filesystem_state(Path("db")) == db_state
    current_slice = (
        directory_manifest(Path("output/blender-slice"))
        if Path("output/blender-slice").is_dir()
        else {}
    )
    assert current_slice == slice_state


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
        "assert len([o for o in bpy.data.objects if o.name.startswith('artwork_')]) == 8; "
        "assert len([o for o in bpy.data.objects if o.name.startswith('VM_CORRIDOR_')]) == 4; "
        "assert len([o for o in bpy.data.objects if o.name.startswith('fill_') "
        "and o.type == 'LIGHT' and o.data.type == 'POINT']) == 2; "
        "assert len([o for o in bpy.data.objects if o.get('collider') is True]) == 18; "
        "assert bpy.context.scene.camera.name == 'camera_visitor_spawn'; "
        "assert not any(o.name.startswith('camera_preview') for o in bpy.data.objects); "
        "assert {'VM_ROOM_bodies-of-nature', 'VM_ROOM_desire-and-response', "
        "'VM_CONNECTION_nature-to-desire'}.issubset({c.name for c in bpy.data.collections}); "
        "assert len([i for i in bpy.data.images if i.name.startswith('VM_IMAGE_')]) == 8; "
        "assert all(i.packed_file is not None for i in bpy.data.images "
        "if i.name.startswith('VM_IMAGE_'))"
    )
    result = subprocess.run(
        [str(blender), "--background", str(blend), "--python-expr", expression],
        check=False,
        capture_output=True,
        text=True,
        timeout=90,
    )
    assert result.returncode == 0, result.stdout + result.stderr


def _glb_json(path: Path) -> dict[str, Any]:
    with path.open("rb") as handle:
        magic, version, _ = struct.unpack("<4sII", handle.read(12))
        chunk_length, chunk_type = struct.unpack("<II", handle.read(8))
        payload = handle.read(chunk_length)
    assert (magic, version, chunk_type) == (b"glTF", 2, 0x4E4F534A)
    return cast(dict[str, Any], json.loads(payload.rstrip(b" \x00").decode("utf-8")))


def _filesystem_state(root: Path) -> dict[str, tuple[int, int]]:
    if not root.is_dir():
        return {}
    return {
        path.relative_to(root).as_posix(): (path.stat().st_size, path.stat().st_mtime_ns)
        for path in root.rglob("*")
        if path.is_file()
    }
