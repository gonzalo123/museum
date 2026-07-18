"""Complete pipeline dry-run, publication, GLB and rollback tests."""

import json
import struct
import subprocess
from collections.abc import Callable
from pathlib import Path

import pytest
from PIL import Image

from blender.artifacts import BlenderArtifactError, directory_manifest
from blender.complete_pipeline import build_complete_museum
from blender.prepare import sha256_file

from .blender_fixture import build_blender_slice_inputs


def test_complete_dry_run_writes_nothing_and_invokes_no_process(tmp_path: Path) -> None:
    plan_path, catalog_path = build_blender_slice_inputs(tmp_path)
    output = tmp_path / "generated"

    def forbidden(arguments: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        raise AssertionError(f"dry run invoked process: {arguments}")

    result = build_complete_museum(
        plan_path,
        catalog_path,
        output_path=output,
        dry_run=True,
        source_base=tmp_path,
        run_process=forbidden,
    )

    assert result.dry_run
    assert any(part.endswith("blender_museum_entrypoint.py") for part in result.command)
    assert not output.exists()


def test_mocked_complete_build_publishes_all_strict_artifacts(tmp_path: Path) -> None:
    plan_path, catalog_path = build_blender_slice_inputs(tmp_path)
    output = tmp_path / "generated"

    result = build_complete_museum(
        plan_path,
        catalog_path,
        output_path=output,
        blender_bin=Path("/fake/blender"),
        source_base=tmp_path,
        run_process=_fake_complete_blender(),
    )

    assert result.report is not None
    assert result.report.object_counts.paintings == 8
    assert [artifact.path for artifact in result.report.artifacts] == [
        "museum.blend",
        "museum.glb",
        "museum-content.json",
        "museum-plan.v1.json",
        "preview.png",
        "preview-room2.png",
        "preview-final.png",
    ]
    assert Image.open(output / "preview-final.png").size == (960, 540)


def test_semantically_invalid_glb_preserves_previous_complete_build(tmp_path: Path) -> None:
    plan_path, catalog_path = build_blender_slice_inputs(tmp_path)
    output = tmp_path / "generated"
    output.mkdir()
    (output / "accepted.txt").write_bytes(b"accepted")
    before = directory_manifest(output)

    with pytest.raises(BlenderArtifactError, match="interactive artwork nodes differ"):
        build_complete_museum(
            plan_path,
            catalog_path,
            output_path=output,
            blender_bin=Path("/fake/blender"),
            source_base=tmp_path,
            run_process=_fake_complete_blender(valid_glb=False),
        )

    assert directory_manifest(output) == before
    assert not list(tmp_path.glob(".generated.staging-*"))
    assert not (tmp_path / ".generated.backup").exists()


def _fake_complete_blender(
    *, valid_glb: bool = True
) -> Callable[..., subprocess.CompletedProcess[str]]:
    def run(arguments: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        if arguments[-1] == "--version":
            return subprocess.CompletedProcess(arguments, 0, "Blender 5.2.0 LTS\n", "")
        output = Path(arguments[arguments.index("--output") + 1])
        spec_path = Path(arguments[arguments.index("--build-spec") + 1])
        spec = json.loads(spec_path.read_text(encoding="utf-8"))
        content = json.loads((output / "museum-content.json").read_text(encoding="utf-8"))
        (output / "museum.blend").write_bytes(b"BLENDER-v005mock")
        _write_mock_glb(output / "museum.glb", content, valid=valid_glb)
        preview_names = tuple(preview["filename"] for preview in spec["previews"])
        for filename in preview_names:
            Image.new("RGB", (960, 540), "white").save(output / filename)
        artifact_names = (
            "museum.blend",
            "museum.glb",
            "museum-content.json",
            "museum-plan.v1.json",
            *preview_names,
        )
        report = {
            "schema_version": "2.0",
            "status": "success",
            "blender_version": "5.2.0",
            "exhibition_slug": spec["exhibition_slug"],
            "room_count": len(spec["rooms"]),
            "connection_count": len(spec["connections"]),
            "artwork_ids": [item["artwork_id"] for item in spec["route"]],
            "object_counts": {
                "room_collections": len(spec["rooms"]),
                "room_floors": len(spec["rooms"]),
                "wall_segments": 4 if len(spec["rooms"]) == 1 else 12,
                "corridor_segments": 0 if len(spec["connections"]) == 0 else 4,
                "paintings": len(spec["paintings"]),
                "frames": len(spec["paintings"]),
                "label_anchors": len(spec["paintings"]),
                "route_stops": len(spec["route"]),
                "painting_lights": len(spec["paintings"]),
                "room_fills": len(spec["rooms"]),
                "visitor_spawns": 1,
                "exported_cameras": 1,
            },
            "source_hashes": {
                "plan": spec["source"]["plan_sha256"],
                "catalog": spec["source"]["catalog_sha256"],
                "build_spec": sha256_file(spec_path),
                "content": sha256_file(output / "museum-content.json"),
                "staged_plan": sha256_file(output / "museum-plan.v1.json"),
            },
            "semantic_scene_sha256": "a" * 64,
            "artifacts": [
                {
                    "path": name,
                    "size": (output / name).stat().st_size,
                    "sha256": sha256_file(output / name),
                }
                for name in artifact_names
            ],
            "warnings": [],
            "errors": [],
        }
        (output / "complete-build-report.json").write_text(json.dumps(report), encoding="utf-8")
        return subprocess.CompletedProcess(arguments, 0, "built", "")

    return run


def _write_mock_glb(path: Path, content: dict[str, object], *, valid: bool) -> None:
    artworks = content["artworks"]
    assert isinstance(artworks, list)
    interactive = [
        {
            "name": artwork["object_name"],
            "extras": {"interactive": True, "artwork_id": artwork["id"]},
        }
        for artwork in artworks
    ]
    if not valid:
        interactive.pop()
    rooms = content["rooms"]
    assert isinstance(rooms, list)
    connection_id = content["connection_id"]
    wall_count = 4 if connection_id is None else 12
    collider_names = [
        *[f"VM_ARCH_{room['id']}_floor" for room in rooms],
        *[f"VM_ARCH_wall_{index}" for index in range(wall_count)],
    ]
    if connection_id is not None:
        collider_names.extend(
            [
                "VM_CORRIDOR_floor",
                "VM_CORRIDOR_wall_a",
                "VM_CORRIDOR_wall_b",
                "VM_CORRIDOR_ceiling",
            ]
        )
    gltf = {
        "asset": {"version": "2.0"},
        "nodes": [
            *interactive,
            *[{"name": name, "extras": {"collider": True}} for name in collider_names],
            *[
                {
                    "name": f"fill_{room_id}",
                    "extras": {"lighting_role": "room_fill"},
                    "extensions": {"KHR_lights_punctual": {"light": index}},
                }
                for index, room_id in enumerate((room["id"] for room in rooms), start=len(artworks))
            ],
            {"name": "camera_visitor_spawn", "camera": 0},
        ],
        "images": [{"bufferView": index} for index in range(len(artworks))],
        "textures": [{"source": index} for index in range(len(artworks))],
        "cameras": [{"type": "perspective"}],
        "extensions": {
            "KHR_lights_punctual": {
                "lights": [{"type": "spot"} for _ in artworks] + [{"type": "point"} for _ in rooms]
            }
        },
    }
    payload = json.dumps(gltf, separators=(",", ":")).encode("utf-8")
    payload += b" " * (-len(payload) % 4)
    total = 12 + 8 + len(payload)
    path.write_bytes(
        struct.pack("<4sII", b"glTF", 2, total)
        + struct.pack("<II", len(payload), 0x4E4F534A)
        + payload
    )
