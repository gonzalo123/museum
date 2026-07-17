"""Resolve a validated museum plan into the fixed Blender vertical slice."""

import hashlib
import json
import shutil
from pathlib import Path
from typing import Literal, cast

from PIL import Image, UnidentifiedImageError
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from virtual_museum.blender.models import (
    BlenderBuildSource,
    BlenderBuildSpec,
    BlenderPaintingSpec,
    BlenderRoomSpec,
    PreparedBlenderSlice,
)
from virtual_museum.catalog.models import Artwork, ArtworkImage, Catalog
from virtual_museum.planning.models import MuseumPlan
from virtual_museum.planning.validation import PlanValidator

SLICE_ROOM_ID = "bodies-of-nature"
SLICE_ARTWORK_IDS = (
    "242071c1640a803bba34c7829e4cb2d7",
    "53be594f9baa45aeaed520524097bcd4",
)

PreparationCode = Literal[
    "CATALOG_SCHEMA_ERROR",
    "IMAGE_CATALOG_MISMATCH",
    "MISSING_AUTHOR",
    "MISSING_DISPLAY_IMAGE",
    "MISSING_TEXTURE",
    "PLAN_CONTEXT_ERROR",
    "PLAN_SCHEMA_ERROR",
    "SLICE_IDENTITY_ERROR",
    "TEXTURE_READ_ERROR",
    "UNSAFE_TEXTURE_PATH",
]


class SlicePreparationIssue(BaseModel):
    """One stable host-side problem found before Blender invocation."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    code: PreparationCode
    message: str = Field(min_length=1)
    artwork_id: str | None = None


class SlicePreparationError(ValueError):
    """All safely discoverable errors that prevent slice preparation."""

    def __init__(self, issues: list[SlicePreparationIssue]) -> None:
        self.issues = tuple(
            sorted(issues, key=lambda issue: (issue.artwork_id or "", issue.code, issue.message))
        )
        super().__init__("; ".join(format_preparation_issue(issue) for issue in self.issues))


def prepare_blender_slice(
    plan_path: Path,
    catalog_path: Path,
    *,
    source_base: Path | None = None,
) -> PreparedBlenderSlice:
    """Load, validate and resolve the fixed two-painting build without writing."""
    plan_bytes = _read_bytes(plan_path, "PLAN_SCHEMA_ERROR")
    catalog_bytes = _read_bytes(catalog_path, "CATALOG_SCHEMA_ERROR")
    issues: list[SlicePreparationIssue] = []
    try:
        plan = MuseumPlan.model_validate_json(plan_bytes)
    except ValidationError as error:
        issues.append(_schema_issue("PLAN_SCHEMA_ERROR", error))
        raise SlicePreparationError(issues) from error
    try:
        catalog = Catalog.model_validate_json(catalog_bytes)
    except ValidationError as error:
        issues.append(_schema_issue("CATALOG_SCHEMA_ERROR", error))
        raise SlicePreparationError(issues) from error

    report = PlanValidator().validate(plan, catalog)
    for validation_error in report.errors:
        issues.append(
            SlicePreparationIssue(
                code="PLAN_CONTEXT_ERROR",
                artwork_id=validation_error.artwork_id,
                message=f"{validation_error.code}: {validation_error.message}",
            )
        )

    room = next((item for item in plan.rooms if item.id == SLICE_ROOM_ID), None)
    route_ids = [stop.artwork_id for stop in plan.route if stop.room_id == SLICE_ROOM_ID][
        : len(SLICE_ARTWORK_IDS)
    ]
    if plan.schema_version != "1.0" or plan.plan_version != 1:
        issues.append(
            SlicePreparationIssue(
                code="SLICE_IDENTITY_ERROR",
                message="Source plan must use schema 1.0 and plan version 1.",
            )
        )
    if room is None:
        issues.append(
            SlicePreparationIssue(
                code="SLICE_IDENTITY_ERROR",
                message=f"Source plan must contain room {SLICE_ROOM_ID!r}.",
            )
        )
    if route_ids != list(SLICE_ARTWORK_IDS):
        issues.append(
            SlicePreparationIssue(
                code="SLICE_IDENTITY_ERROR",
                message=f"First room route IDs must begin with {list(SLICE_ARTWORK_IDS)}.",
            )
        )
    if issues:
        raise SlicePreparationError(issues)
    assert room is not None

    catalog_by_id = {artwork.id: artwork for artwork in catalog.artworks}
    placement_by_id = {placement.artwork_id: placement for placement in room.artworks}
    inferred_base = catalog_path.resolve().parent.parent
    resolved_root = _resolve_catalog_root(catalog.source.root, source_base or inferred_base)
    paintings: list[BlenderPaintingSpec] = []
    source_textures: dict[str, Path] = {}
    for artwork_id in SLICE_ARTWORK_IDS:
        artwork = catalog_by_id[artwork_id]
        placement = placement_by_id.get(artwork_id)
        if placement is None:
            issues.append(
                SlicePreparationIssue(
                    code="SLICE_IDENTITY_ERROR",
                    artwork_id=artwork_id,
                    message="Selected artwork is not placed in the slice room.",
                )
            )
            continue
        resolved = _resolve_artwork(artwork, resolved_root, issues)
        if resolved is None:
            continue
        image, source_path = resolved
        extension = source_path.suffix.lower()
        texture_path = f"textures/artwork_{artwork_id}{extension}"
        source_textures[artwork_id] = source_path
        paintings.append(
            BlenderPaintingSpec(
                artwork_id=artwork_id,
                title=artwork.title,
                author=artwork.author or "",
                texture_path=texture_path,
                texture_sha256=sha256_file(source_path),
                source_width=image.width,
                source_height=image.height,
                aspect_ratio=image.aspect_ratio,
                wall=placement.wall,
                position=placement.position,
                display_width=placement.display_width,
                display_height=placement.display_width / image.aspect_ratio,
                center_height=placement.center_height,
                lighting=placement.lighting,
                show_label=placement.show_label,
                focal_point=placement.focal_point,
            )
        )
    if issues:
        raise SlicePreparationError(issues)

    return PreparedBlenderSlice(
        build_spec=BlenderBuildSpec(
            source=BlenderBuildSource(
                plan_schema_version=plan.schema_version,
                plan_version=cast(Literal[1], plan.plan_version),
                plan_sha256=sha256_bytes(plan_bytes),
                catalog_sha256=sha256_bytes(catalog_bytes),
            ),
            room=BlenderRoomSpec(
                id=cast(Literal["bodies-of-nature"], room.id),
                title=room.title,
                dimensions=room.dimensions,
                atmosphere=room.atmosphere,
            ),
            paintings=paintings,
        ),
        source_textures=source_textures,
    )


def stage_blender_slice(prepared: PreparedBlenderSlice, staging_path: Path) -> Path:
    """Copy validated textures and serialize the build spec into staging."""
    texture_root = staging_path / "textures"
    texture_root.mkdir(parents=True, exist_ok=True)
    for painting in prepared.build_spec.paintings:
        source = prepared.source_textures[painting.artwork_id]
        destination = staging_path / painting.texture_path
        shutil.copyfile(source, destination)
        if sha256_file(destination) != painting.texture_sha256:
            msg = f"Staged texture hash differs from source for {painting.artwork_id}."
            raise SlicePreparationError(
                [
                    SlicePreparationIssue(
                        code="TEXTURE_READ_ERROR",
                        artwork_id=painting.artwork_id,
                        message=msg,
                    )
                ]
            )
    build_spec_path = staging_path / "blender-build-spec.json"
    build_spec_path.write_text(
        json.dumps(
            prepared.build_spec.model_dump(mode="json"),
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
        newline="\n",
    )
    return build_spec_path


def wall_position(wall: str, position: float, width: float, depth: float) -> tuple[float, float]:
    """Translate normalized plan position to the documented room coordinates."""
    if wall == "north":
        return -width / 2 + position * width, depth / 2
    if wall == "east":
        return width / 2, depth / 2 - position * depth
    if wall == "south":
        return width / 2 - position * width, -depth / 2
    if wall == "west":
        return -width / 2, -depth / 2 + position * depth
    msg = f"Unknown wall: {wall}"
    raise ValueError(msg)


def sha256_file(path: Path) -> str:
    """Hash one file without loading large Blender artifacts into memory."""
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def sha256_bytes(content: bytes) -> str:
    """Return a lowercase SHA-256 digest for exact serialized bytes."""
    return hashlib.sha256(content).hexdigest()


def format_preparation_issue(issue: SlicePreparationIssue) -> str:
    """Format one stable user-facing preflight diagnostic."""
    context = f" [artwork={issue.artwork_id}]" if issue.artwork_id else ""
    return f"{issue.code}{context}: {issue.message}"


def _read_bytes(path: Path, code: PreparationCode) -> bytes:
    try:
        return path.read_bytes()
    except OSError as error:
        raise SlicePreparationError(
            [SlicePreparationIssue(code=code, message=str(error))]
        ) from error


def _schema_issue(code: PreparationCode, error: ValidationError) -> SlicePreparationIssue:
    details = []
    for item in error.errors(include_url=False):
        location = ".".join(str(part) for part in item["loc"])
        details.append(f"{location}: {item['msg']}" if location else item["msg"])
    return SlicePreparationIssue(code=code, message="; ".join(details))


def _resolve_catalog_root(root: str, source_base: Path) -> Path:
    candidate = Path(root)
    return candidate.resolve() if candidate.is_absolute() else (source_base / candidate).resolve()


def _resolve_artwork(
    artwork: Artwork,
    catalog_root: Path,
    issues: list[SlicePreparationIssue],
) -> tuple[ArtworkImage, Path] | None:
    display_images = [image for image in artwork.images if image.display_image]
    if len(display_images) != 1:
        issues.append(
            SlicePreparationIssue(
                code="MISSING_DISPLAY_IMAGE",
                artwork_id=artwork.id,
                message="Selected artwork must have exactly one display image.",
            )
        )
        return None
    if artwork.author is None or not artwork.author.strip():
        issues.append(
            SlicePreparationIssue(
                code="MISSING_AUTHOR",
                artwork_id=artwork.id,
                message="Selected artwork must have an author for Blender metadata.",
            )
        )
        return None

    image = display_images[0]
    path = (catalog_root / image.source_path).resolve()
    try:
        path.relative_to(catalog_root)
    except ValueError:
        issues.append(
            SlicePreparationIssue(
                code="UNSAFE_TEXTURE_PATH",
                artwork_id=artwork.id,
                message="Display image resolves outside the catalog source root.",
            )
        )
        return None
    if not path.is_file():
        issues.append(
            SlicePreparationIssue(
                code="MISSING_TEXTURE",
                artwork_id=artwork.id,
                message=f"Display image is not a regular file: {image.source_path}",
            )
        )
        return None
    try:
        with Image.open(path) as opened:
            width, height = opened.size
            opened.verify()
    except (OSError, UnidentifiedImageError) as error:
        issues.append(
            SlicePreparationIssue(
                code="TEXTURE_READ_ERROR",
                artwork_id=artwork.id,
                message=f"Display image cannot be decoded: {error}",
            )
        )
        return None
    if (width, height) != (image.width, image.height) or round(
        width / height, 4
    ) != image.aspect_ratio:
        issues.append(
            SlicePreparationIssue(
                code="IMAGE_CATALOG_MISMATCH",
                artwork_id=artwork.id,
                message="Image dimensions or rounded aspect ratio differ from catalog metadata.",
            )
        )
        return None
    return image, path
