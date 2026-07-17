"""Prepare the complete nymph museum and accessible viewer content."""

import json
import shutil
from pathlib import Path
from typing import Literal, cast

from PIL import Image, UnidentifiedImageError
from pydantic import BaseModel, ValidationError

from virtual_museum.blender.complete_models import (
    COMPLETE_ROUTE_IDS,
    CompleteBuildSource,
    CompleteConnectionSpec,
    CompleteMuseumBuildSpec,
    CompletePaintingSpec,
    CompletePreviewSpec,
    CompleteRoomSpec,
    CompleteRouteStop,
    MuseumContent,
    MuseumContentArtwork,
    MuseumContentImage,
    MuseumContentRoom,
    MuseumContentRouteStop,
    PreparedCompleteMuseum,
)
from virtual_museum.blender.prepare import (
    SlicePreparationError,
    SlicePreparationIssue,
    sha256_bytes,
    sha256_file,
)
from virtual_museum.catalog.models import Artwork, ArtworkImage, Catalog
from virtual_museum.planning.models import MuseumPlan
from virtual_museum.planning.validation import PlanValidator

ROOM_IDS = ("bodies-of-nature", "desire-and-response")
CORRIDOR_LENGTH = 2.0


def prepare_complete_museum(
    plan_path: Path,
    catalog_path: Path,
    *,
    source_base: Path | None = None,
) -> PreparedCompleteMuseum:
    """Validate all inputs and derive complete build/content contracts without writing."""
    try:
        plan_bytes = plan_path.read_bytes()
        catalog_bytes = catalog_path.read_bytes()
    except OSError as error:
        raise SlicePreparationError(
            [SlicePreparationIssue(code="PLAN_SCHEMA_ERROR", message=str(error))]
        ) from error
    try:
        plan = MuseumPlan.model_validate_json(plan_bytes)
    except ValidationError as error:
        raise SlicePreparationError(
            [SlicePreparationIssue(code="PLAN_SCHEMA_ERROR", message=str(error))]
        ) from error
    try:
        catalog = Catalog.model_validate_json(catalog_bytes)
    except ValidationError as error:
        raise SlicePreparationError(
            [SlicePreparationIssue(code="CATALOG_SCHEMA_ERROR", message=str(error))]
        ) from error

    issues: list[SlicePreparationIssue] = []
    validation = PlanValidator().validate(plan, catalog)
    issues.extend(
        SlicePreparationIssue(
            code="PLAN_CONTEXT_ERROR",
            artwork_id=error.artwork_id,
            message=f"{error.code}: {error.message}",
        )
        for error in validation.errors
    )
    _validate_complete_identity(plan, issues)
    if issues:
        raise SlicePreparationError(issues)

    rooms_by_id = {room.id: room for room in plan.rooms}
    first_room = rooms_by_id[ROOM_IDS[0]]
    second_room = rooms_by_id[ROOM_IDS[1]]
    room_origins = {
        ROOM_IDS[0]: (0.0, 0.0, 0.0),
        ROOM_IDS[1]: (
            first_room.dimensions.width / 2 + CORRIDOR_LENGTH + second_room.dimensions.width / 2,
            0.0,
            0.0,
        ),
    }
    catalog_by_id = {artwork.id: artwork for artwork in catalog.artworks}
    placement_by_id = {
        placement.artwork_id: (room.id, placement)
        for room in plan.rooms
        for placement in room.artworks
    }
    base = source_base or catalog_path.resolve().parent.parent
    catalog_root = (base / catalog.source.root).resolve()
    paintings: list[CompletePaintingSpec] = []
    content_artworks: list[MuseumContentArtwork] = []
    source_textures: dict[str, Path] = {}
    route_ids = [stop.artwork_id for stop in plan.route]
    for order, artwork_id in enumerate(route_ids, start=1):
        artwork = catalog_by_id[artwork_id]
        resolved = _resolve_complete_artwork(artwork, catalog_root, issues)
        if resolved is None:
            continue
        image, source_path = resolved
        room_id, placement = placement_by_id[artwork_id]
        texture_path = f"textures/artwork_{artwork_id}{source_path.suffix.lower()}"
        source_textures[artwork_id] = source_path
        origin = room_origins[room_id]
        paintings.append(
            CompletePaintingSpec(
                artwork_id=artwork_id,
                title=artwork.title,
                author=artwork.author or "",
                room_id=cast(Literal["bodies-of-nature", "desire-and-response"], room_id),
                room_origin=origin,
                route_order=order,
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
        content_artworks.append(
            MuseumContentArtwork(
                id=artwork_id,
                object_name=f"artwork_{artwork_id}",
                route_order=order,
                room_id=cast(Literal["bodies-of-nature", "desire-and-response"], room_id),
                title=artwork.title,
                author=artwork.author or "",
                century=cast(Literal["XIX"], artwork.century),
                styles=artwork.styles,
                deities=artwork.deities,
                mortals=artwork.mortals,
                museum=artwork.museum,
                review_markdown=artwork.review_markdown or "",
                display_image=MuseumContentImage(
                    path=texture_path,
                    width=image.width,
                    height=image.height,
                    aspect_ratio=image.aspect_ratio,
                    mean_luminance=image.mean_luminance,
                ),
            )
        )
    if issues:
        raise SlicePreparationError(issues)

    rooms = [
        CompleteRoomSpec(
            id=cast(Literal["bodies-of-nature", "desire-and-response"], room_id),
            title=rooms_by_id[room_id].title,
            dimensions=rooms_by_id[room_id].dimensions,
            atmosphere=rooms_by_id[room_id].atmosphere,
            origin=room_origins[room_id],
        )
        for room_id in ROOM_IDS
    ]
    connection = plan.connections[0]
    complete_connection = CompleteConnectionSpec(
        id="nature-to-desire",
        from_endpoint=connection.from_endpoint,
        to_endpoint=connection.to_endpoint,
        doorway_width=connection.doorway_width,
        corridor_length=CORRIDOR_LENGTH,
        corridor_origin=(first_room.dimensions.width / 2 + CORRIDOR_LENGTH / 2, 0.0, 0.0),
    )
    route = [
        CompleteRouteStop(
            order=order,
            room_id=cast(
                Literal["bodies-of-nature", "desire-and-response"],
                plan.route[order - 1].room_id,
            ),
            artwork_id=artwork_id,
        )
        for order, artwork_id in enumerate(route_ids, start=1)
    ]
    build_spec = CompleteMuseumBuildSpec(
        title=plan.title,
        thesis=plan.thesis,
        source=CompleteBuildSource(
            plan_schema_version=plan.schema_version,
            plan_version=plan.plan_version,
            plan_sha256=sha256_bytes(plan_bytes),
            catalog_sha256=sha256_bytes(catalog_bytes),
        ),
        rooms=rooms,
        connections=[complete_connection],
        paintings=paintings,
        route=route,
        previews=[
            CompletePreviewSpec(
                filename="preview.png",
                kind="room1",
                artwork_ids=[stop.artwork_id for stop in route if stop.room_id == ROOM_IDS[0]],
            ),
            CompletePreviewSpec(
                filename="preview-room2.png",
                kind="room2",
                artwork_ids=[
                    stop.artwork_id
                    for stop in route
                    if stop.room_id == ROOM_IDS[1] and stop.artwork_id != route[-1].artwork_id
                ],
            ),
            CompletePreviewSpec(
                filename="preview-final.png", kind="final", artwork_ids=[route[-1].artwork_id]
            ),
        ],
    )
    content = MuseumContent(
        plan_version=plan.plan_version,
        title=plan.title,
        thesis=plan.thesis,
        entrance_room_id="bodies-of-nature",
        rooms=[MuseumContentRoom(id=room.id, title=room.title) for room in rooms],
        connection_id="nature-to-desire",
        route=[
            MuseumContentRouteStop(
                order=stop.order,
                room_id=stop.room_id,
                artwork_id=stop.artwork_id,
                object_name=f"artwork_{stop.artwork_id}",
            )
            for stop in route
        ],
        artworks=content_artworks,
    )
    return PreparedCompleteMuseum(
        build_spec=build_spec,
        content=content,
        source_textures=source_textures,
        plan_bytes=plan_bytes,
    )


def stage_complete_museum(prepared: PreparedCompleteMuseum, staging: Path) -> Path:
    """Stage eight textures, source plan, content and deterministic build spec."""
    (staging / "textures").mkdir(parents=True, exist_ok=True)
    for painting in prepared.build_spec.paintings:
        destination = staging / painting.texture_path
        shutil.copyfile(prepared.source_textures[painting.artwork_id], destination)
        if sha256_file(destination) != painting.texture_sha256:
            raise SlicePreparationError(
                [
                    SlicePreparationIssue(
                        code="TEXTURE_READ_ERROR",
                        artwork_id=painting.artwork_id,
                        message="Staged texture differs from validated source bytes.",
                    )
                ]
            )
    (staging / "museum-plan.v1.json").write_bytes(prepared.plan_bytes)
    _write_model(prepared.content, staging / "museum-content.json")
    build_spec_path = staging / "complete-museum-build-spec.json"
    _write_model(prepared.build_spec, build_spec_path)
    return build_spec_path


def _validate_complete_identity(plan: MuseumPlan, issues: list[SlicePreparationIssue]) -> None:
    if [room.id for room in plan.rooms] != list(ROOM_IDS):
        issues.append(
            SlicePreparationIssue(
                code="SLICE_IDENTITY_ERROR",
                message="Plan rooms must equal the documented complete room order.",
            )
        )
    if len(plan.connections) != 1 or plan.connections[0].id != "nature-to-desire":
        issues.append(
            SlicePreparationIssue(
                code="SLICE_IDENTITY_ERROR",
                message="Plan must contain only connection 'nature-to-desire'.",
            )
        )
    elif (
        plan.connections[0].from_endpoint.room_id != "bodies-of-nature"
        or plan.connections[0].from_endpoint.wall != "east"
        or plan.connections[0].from_endpoint.position != 0.5
        or plan.connections[0].to_endpoint.room_id != "desire-and-response"
        or plan.connections[0].to_endpoint.wall != "west"
        or plan.connections[0].to_endpoint.position != 0.5
        or plan.connections[0].doorway_width != 1.8
    ):
        issues.append(
            SlicePreparationIssue(
                code="SLICE_IDENTITY_ERROR",
                message="Complete connection must be the aligned east-to-west 1.8 m doorway.",
            )
        )
    route_ids = [stop.artwork_id for stop in plan.route]
    if len(set(route_ids)) != len(COMPLETE_ROUTE_IDS) or set(route_ids) != set(COMPLETE_ROUTE_IDS):
        issues.append(
            SlicePreparationIssue(
                code="SLICE_IDENTITY_ERROR",
                message="Plan route must contain exactly the fixed nymph artwork corpus.",
            )
        )
    if plan.entrance_room_id != "bodies-of-nature":
        issues.append(
            SlicePreparationIssue(
                code="SLICE_IDENTITY_ERROR",
                message="Complete museum entrance must be bodies-of-nature.",
            )
        )


def _resolve_complete_artwork(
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
                message="Artwork must have exactly one display image.",
            )
        )
        return None
    if artwork.author is None or not artwork.author.strip():
        issues.append(
            SlicePreparationIssue(
                code="MISSING_AUTHOR",
                artwork_id=artwork.id,
                message="Artwork must have an author for exported metadata.",
            )
        )
        return None
    if artwork.review_markdown is None or not artwork.review_markdown.strip():
        issues.append(
            SlicePreparationIssue(
                code="SLICE_IDENTITY_ERROR",
                artwork_id=artwork.id,
                message="Artwork must have a complete non-empty review.",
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
                message="Display image resolves outside catalog root.",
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
                message="Image dimensions or rounded aspect ratio differ from catalog.",
            )
        )
        return None
    return image, path


def _write_model(model: BaseModel, path: Path) -> None:
    content = json.dumps(
        model.model_dump(mode="json"),
        ensure_ascii=False,
        indent=2,
    )
    path.write_text(content + "\n", encoding="utf-8", newline="\n")
