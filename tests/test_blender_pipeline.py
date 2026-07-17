"""Mocked subprocess, artifact validation and transactional publication tests."""

import json
import struct
import subprocess
from pathlib import Path

import pytest
from PIL import Image

from virtual_museum.blender.artifacts import directory_manifest
from virtual_museum.blender.command import BlenderCommandError
from virtual_museum.blender.pipeline import build_blender_slice
from virtual_museum.blender.prepare import sha256_file

from .blender_fixture import build_blender_slice_inputs


def test_dry_run_writes_nothing_and_does_not_call_process(tmp_path: Path) -> None:
    plan_path, catalog_path = build_blender_slice_inputs(tmp_path)
    output = tmp_path / "slice"
    called = False

    def forbidden(command: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        nonlocal called
        called = True
        raise AssertionError("dry run invoked Blender")

    result = build_blender_slice(
        plan_path,
        catalog_path,
        output_path=output,
        dry_run=True,
        source_base=tmp_path,
        run_process=forbidden,
    )

    assert result.dry_run
    assert "--" in result.command
    assert not called
    assert not output.exists()


def test_mocked_build_publishes_strict_artifacts(tmp_path: Path) -> None:
    plan_path, catalog_path = build_blender_slice_inputs(tmp_path)
    output = tmp_path / "slice"

    result = build_blender_slice(
        plan_path,
        catalog_path,
        output_path=output,
        blender_bin=Path("/fake/blender"),
        source_base=tmp_path,
        run_process=_successful_fake_blender,
    )

    assert result.report is not None
    assert result.report.blender_version == "5.2.0"
    assert (output / "museum.blend").is_file()
    assert (output / "museum.glb").is_file()
    assert Image.open(output / "preview.png").size == (960, 540)


def test_failed_rebuild_preserves_existing_directory(tmp_path: Path) -> None:
    plan_path, catalog_path = build_blender_slice_inputs(tmp_path)
    output = tmp_path / "slice"
    output.mkdir()
    (output / "accepted.txt").write_bytes(b"accepted bytes")
    before = directory_manifest(output)

    def failing(command: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        if command[-1] == "--version":
            return subprocess.CompletedProcess(command, 0, "Blender 5.2.0 LTS\n", "")
        return subprocess.CompletedProcess(command, 9, "", "controlled failure")

    with pytest.raises(BlenderCommandError, match="exited 9"):
        build_blender_slice(
            plan_path,
            catalog_path,
            output_path=output,
            blender_bin=Path("/fake/blender"),
            source_base=tmp_path,
            run_process=failing,
        )

    assert directory_manifest(output) == before
    assert not list(tmp_path.glob(".slice.staging-*"))
    assert not (tmp_path / ".slice.backup").exists()


def _successful_fake_blender(
    arguments: list[str], **kwargs: object
) -> subprocess.CompletedProcess[str]:
    if arguments[-1] == "--version":
        return subprocess.CompletedProcess(arguments, 0, "Blender 5.2.0 LTS\n", "")
    output = Path(arguments[arguments.index("--output") + 1])
    spec_path = Path(arguments[arguments.index("--build-spec") + 1])
    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    (output / "museum.blend").write_bytes(b"BLENDER-v005mock")
    (output / "museum.glb").write_bytes(struct.pack("<4sII", b"glTF", 2, 12))
    Image.new("RGB", (960, 540), "white").save(output / "preview.png")
    artifacts = [
        {
            "path": name,
            "size": (output / name).stat().st_size,
            "sha256": sha256_file(output / name),
        }
        for name in ("museum.blend", "museum.glb", "preview.png")
    ]
    report = {
        "schema_version": "1.0",
        "status": "success",
        "blender_version": "5.2.0",
        "source_plan_sha256": spec["source"]["plan_sha256"],
        "build_spec_sha256": sha256_file(spec_path),
        "room_count": 1,
        "artwork_ids": [item["artwork_id"] for item in spec["paintings"]],
        "object_counts": {
            "rooms": 1,
            "walls": 4,
            "floors": 1,
            "paintings": 2,
            "frames": 2,
            "label_anchors": 2,
            "lights": 2,
            "cameras": 1,
        },
        "artifacts": artifacts,
        "warnings": [],
        "errors": [],
    }
    (output / "build-report.json").write_text(json.dumps(report), encoding="utf-8")
    return subprocess.CompletedProcess(arguments, 0, "built", "")
