"""Host-side validation and publication of generated Blender artifacts."""

import json
import os
import shutil
import struct
from pathlib import Path

from PIL import Image, UnidentifiedImageError
from pydantic import ValidationError

from virtual_museum.blender.models import (
    BlenderBuildReport,
    BlenderBuildSpec,
    PreparedBlenderSlice,
)
from virtual_museum.blender.prepare import sha256_file


class BlenderArtifactError(RuntimeError):
    """A generated report or binary failed host-side inspection."""


def validate_blender_artifacts(
    staging_path: Path,
    prepared: PreparedBlenderSlice,
) -> BlenderBuildReport:
    """Validate report consistency, signatures, dimensions, sizes and hashes."""
    report_path = staging_path / "build-report.json"
    build_spec_path = staging_path / "blender-build-spec.json"
    try:
        report = BlenderBuildReport.model_validate_json(report_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, ValidationError) as error:
        msg = f"BUILD_REPORT_INVALID: {error}"
        raise BlenderArtifactError(msg) from error

    spec = prepared.build_spec
    if report.source_plan_sha256 != spec.source.plan_sha256:
        raise BlenderArtifactError("BUILD_REPORT_INVALID: source plan hash mismatch")
    if report.build_spec_sha256 != sha256_file(build_spec_path):
        raise BlenderArtifactError("BUILD_REPORT_INVALID: build spec hash mismatch")
    if report.artwork_ids != [painting.artwork_id for painting in spec.paintings]:
        raise BlenderArtifactError("BUILD_REPORT_INVALID: artwork order mismatch")

    for artifact in report.artifacts:
        path = (staging_path / artifact.path).resolve()
        try:
            path.relative_to(staging_path.resolve())
        except ValueError as error:
            raise BlenderArtifactError(
                "ARTIFACT_PATH_UNSAFE: report path escapes staging"
            ) from error
        if not path.is_file():
            raise BlenderArtifactError(f"ARTIFACT_MISSING: {artifact.path}")
        if path.stat().st_size != artifact.size or sha256_file(path) != artifact.sha256:
            raise BlenderArtifactError(f"ARTIFACT_HASH_MISMATCH: {artifact.path}")

    _validate_blend(staging_path / "museum.blend")
    _validate_glb(staging_path / "museum.glb")
    _validate_png(staging_path / "preview.png", spec)
    for painting in spec.paintings:
        texture = staging_path / painting.texture_path
        if not texture.is_file() or sha256_file(texture) != painting.texture_sha256:
            raise BlenderArtifactError(f"TEXTURE_HASH_MISMATCH: {painting.artwork_id}")
    return report


def publish_staged_build(staging_path: Path, output_path: Path) -> None:
    """Replace a prior successful directory with backup-and-rollback semantics."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    backup = output_path.with_name(f".{output_path.name}.backup")
    if backup.exists():
        msg = f"PUBLICATION_BLOCKED: stale backup exists: {backup}"
        raise BlenderArtifactError(msg)
    previous_exists = output_path.exists()
    if previous_exists and not output_path.is_dir():
        raise BlenderArtifactError(f"PUBLICATION_BLOCKED: output is not a directory: {output_path}")
    if previous_exists:
        os.replace(output_path, backup)
    try:
        os.replace(staging_path, output_path)
        if previous_exists:
            shutil.rmtree(backup)
    except OSError as error:
        if output_path.exists() and not staging_path.exists():
            os.replace(output_path, staging_path)
        if backup.exists() and not output_path.exists():
            os.replace(backup, output_path)
        raise BlenderArtifactError(f"PUBLICATION_FAILED: {error}") from error


def directory_manifest(path: Path) -> dict[str, str]:
    """Return stable relative-file hashes for preservation tests and acceptance."""
    return {
        item.relative_to(path).as_posix(): sha256_file(item)
        for item in sorted(candidate for candidate in path.rglob("*") if candidate.is_file())
    }


def _validate_blend(path: Path) -> None:
    header = path.read_bytes()[:7]
    if header != b"BLENDER" and header[:4] != b"\x28\xb5\x2f\xfd":
        raise BlenderArtifactError(
            "BLEND_INVALID: expected classic Blender or Zstandard-compressed signature"
        )


def _validate_glb(path: Path) -> None:
    with path.open("rb") as handle:
        header = handle.read(12)
    if len(header) != 12:
        raise BlenderArtifactError("GLB_INVALID: header is truncated")
    magic, version, declared_length = struct.unpack("<4sII", header)
    if magic != b"glTF" or version != 2 or declared_length != path.stat().st_size:
        raise BlenderArtifactError("GLB_INVALID: expected glTF 2 header and exact declared length")


def _validate_png(path: Path, spec: BlenderBuildSpec) -> None:
    try:
        if path.read_bytes()[:8] != b"\x89PNG\r\n\x1a\n":
            raise BlenderArtifactError("PREVIEW_INVALID: missing PNG signature")
        with Image.open(path) as image:
            if image.size != (spec.render.width, spec.render.height):
                raise BlenderArtifactError("PREVIEW_INVALID: dimensions differ from build spec")
            image.verify()
    except (OSError, UnidentifiedImageError) as error:
        raise BlenderArtifactError(f"PREVIEW_INVALID: {error}") from error


def read_build_spec(path: Path) -> BlenderBuildSpec:
    """Load a staged build spec for focused tests and diagnostics."""
    return BlenderBuildSpec.model_validate(json.loads(path.read_text(encoding="utf-8")))
