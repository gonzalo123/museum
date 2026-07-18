"""Host validation for the complete Blender museum artifact set."""

import json
import struct
from pathlib import Path
from typing import Any, cast

from PIL import Image, UnidentifiedImageError
from pydantic import ValidationError

from blender.artifacts import BlenderArtifactError
from blender.complete_models import (
    CompleteBuildReport,
    MuseumContent,
    PreparedCompleteMuseum,
)
from blender.prepare import sha256_bytes, sha256_file


def validate_complete_artifacts(
    staging: Path,
    prepared: PreparedCompleteMuseum,
) -> CompleteBuildReport:
    """Validate the complete report, artifacts, content and staged sources."""
    report_path = staging / "complete-build-report.json"
    spec_path = staging / "complete-museum-build-spec.json"
    content_path = staging / "museum-content.json"
    plan_path = staging / "museum-plan.v1.json"
    try:
        report = CompleteBuildReport.model_validate_json(report_path.read_text(encoding="utf-8"))
        content = MuseumContent.model_validate_json(content_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, ValidationError) as error:
        raise BlenderArtifactError(f"COMPLETE_REPORT_INVALID: {error}") from error

    expected_hashes = {
        "plan": prepared.build_spec.source.plan_sha256,
        "catalog": prepared.build_spec.source.catalog_sha256,
        "build_spec": sha256_file(spec_path),
        "content": sha256_file(content_path),
        "staged_plan": sha256_file(plan_path),
    }
    if report.source_hashes.model_dump() != expected_hashes:
        raise BlenderArtifactError("COMPLETE_REPORT_INVALID: source hash mapping differs")
    if plan_path.read_bytes() != prepared.plan_bytes:
        raise BlenderArtifactError("STAGED_PLAN_MISMATCH: source plan copy changed")
    if content != prepared.content:
        raise BlenderArtifactError("CONTENT_MISMATCH: staged content differs from preparation")
    expected_route = [stop.artwork_id for stop in prepared.build_spec.route]
    if (
        report.exhibition_slug != prepared.build_spec.exhibition_slug
        or report.room_count != len(prepared.build_spec.rooms)
        or report.connection_count != len(prepared.build_spec.connections)
        or report.artwork_ids != expected_route
    ):
        raise BlenderArtifactError("COMPLETE_REPORT_INVALID: artwork route differs")

    for artifact in report.artifacts:
        path = (staging / artifact.path).resolve()
        try:
            path.relative_to(staging.resolve())
        except ValueError as error:
            raise BlenderArtifactError("ARTIFACT_PATH_UNSAFE: path escapes staging") from error
        if not path.is_file():
            raise BlenderArtifactError(f"ARTIFACT_MISSING: {artifact.path}")
        if path.stat().st_size != artifact.size or sha256_file(path) != artifact.sha256:
            raise BlenderArtifactError(f"ARTIFACT_HASH_MISMATCH: {artifact.path}")

    _validate_blend(staging / "museum.blend")
    validate_complete_glb(staging / "museum.glb", content)
    for preview in prepared.build_spec.previews:
        _validate_png(staging / preview.filename)
    for painting in prepared.build_spec.paintings:
        texture = staging / painting.texture_path
        if not texture.is_file() or sha256_file(texture) != painting.texture_sha256:
            raise BlenderArtifactError(f"TEXTURE_HASH_MISMATCH: {painting.artwork_id}")
    if sha256_bytes(prepared.plan_bytes) != report.source_hashes.plan:
        raise BlenderArtifactError("SOURCE_PLAN_HASH_MISMATCH")
    return report


def _validate_blend(path: Path) -> None:
    header = path.read_bytes()[:7]
    if header != b"BLENDER" and header[:4] != b"\x28\xb5\x2f\xfd":
        raise BlenderArtifactError("BLEND_INVALID: unknown Blender file signature")


def validate_complete_glb(path: Path, content: MuseumContent) -> None:
    """Validate browser-visible GLB identities and variable semantic counts."""
    with path.open("rb") as handle:
        header = handle.read(12)
        if len(header) != 12:
            raise BlenderArtifactError("GLB_INVALID: truncated header")
        magic, version, declared = struct.unpack("<4sII", header)
        if magic != b"glTF" or version != 2 or declared != path.stat().st_size:
            raise BlenderArtifactError("GLB_INVALID: expected exact glTF 2 binary header")
        chunk_header = handle.read(8)
        if len(chunk_header) != 8:
            raise BlenderArtifactError("GLB_INVALID: missing JSON chunk")
        chunk_length, chunk_type = struct.unpack("<II", chunk_header)
        if chunk_type != 0x4E4F534A:
            raise BlenderArtifactError("GLB_INVALID: first chunk must contain JSON")
        try:
            gltf = cast(
                dict[str, Any],
                json.loads(handle.read(chunk_length).rstrip(b" \x00").decode("utf-8")),
            )
        except (UnicodeError, json.JSONDecodeError) as error:
            raise BlenderArtifactError(f"GLB_INVALID: malformed JSON chunk: {error}") from error

    nodes = gltf.get("nodes", [])
    interactive = {
        node.get("name"): node.get("extras", {})
        for node in nodes
        if node.get("extras", {}).get("interactive") is True
    }
    expected_names = {artwork.object_name for artwork in content.artworks}
    expected_ids = {artwork.id for artwork in content.artworks}
    if (
        set(interactive) != expected_names
        or {extras.get("artwork_id") for extras in interactive.values()} != expected_ids
    ):
        raise BlenderArtifactError("GLB_CONTENT_MISMATCH: interactive artwork nodes differ")
    artwork_count = len(content.artworks)
    if (
        len(gltf.get("images", [])) != artwork_count
        or len(gltf.get("textures", [])) != artwork_count
    ):
        raise BlenderArtifactError("GLB_CONTENT_MISMATCH: embedded artwork texture count differs")
    if any("uri" in image for image in gltf.get("images", [])):
        raise BlenderArtifactError("GLB_CONTENT_MISMATCH: artwork images must be embedded")
    camera_nodes = [node for node in nodes if "camera" in node]
    if len(gltf.get("cameras", [])) != 1 or [node.get("name") for node in camera_nodes] != [
        "camera_visitor_spawn"
    ]:
        raise BlenderArtifactError("GLB_CONTENT_MISMATCH: visitor camera identity differs")
    if any(str(node.get("name", "")).startswith("camera_preview") for node in nodes):
        raise BlenderArtifactError("GLB_CONTENT_MISMATCH: preview camera was exported")
    light_extension = gltf.get("extensions", {}).get("KHR_lights_punctual")
    if not isinstance(light_extension, dict):
        raise BlenderArtifactError("GLB_CONTENT_MISMATCH: punctual lights extension is absent")
    lights = light_extension.get("lights", [])
    fill_nodes = {
        node.get("name"): node.get("extras", {})
        for node in nodes
        if str(node.get("name", "")).startswith("fill_")
        and "KHR_lights_punctual" in node.get("extensions", {})
    }
    expected_fills = {f"fill_{room.id}" for room in content.rooms}
    if (
        len(lights) != artwork_count + len(content.rooms)
        or set(fill_nodes) != expected_fills
        or {extras.get("lighting_role") for extras in fill_nodes.values()} != {"room_fill"}
    ):
        raise BlenderArtifactError("GLB_CONTENT_MISMATCH: exportable room fills differ")
    collider_names = {
        node.get("name") for node in nodes if node.get("extras", {}).get("collider") is True
    }
    expected_colliders = {f"VM_ARCH_{room.id}_floor" for room in content.rooms}
    if len(content.rooms) == 2:
        expected_colliders.update(
            {
                "VM_CORRIDOR_floor",
                "VM_CORRIDOR_wall_a",
                "VM_CORRIDOR_wall_b",
                "VM_CORRIDOR_ceiling",
            }
        )
    expected_count = 5 if len(content.rooms) == 1 else 18
    if len(collider_names) != expected_count or not expected_colliders.issubset(collider_names):
        raise BlenderArtifactError("GLB_CONTENT_MISMATCH: architecture collider extras differ")


def _validate_png(path: Path) -> None:
    try:
        if path.read_bytes()[:8] != b"\x89PNG\r\n\x1a\n":
            raise BlenderArtifactError(f"PREVIEW_INVALID: {path.name} signature")
        with Image.open(path) as image:
            if image.size != (960, 540):
                raise BlenderArtifactError(f"PREVIEW_INVALID: {path.name} dimensions")
            image.verify()
    except (OSError, UnidentifiedImageError) as error:
        raise BlenderArtifactError(f"PREVIEW_INVALID: {path.name}: {error}") from error
