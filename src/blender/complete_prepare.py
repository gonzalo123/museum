"""Prepare a complete generic museum and accessible viewer content."""

import json
import shutil
from pathlib import Path

from PIL import Image, UnidentifiedImageError
from pydantic import BaseModel, ValidationError

from blender.complete_models import (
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
from blender.prepare import (
    SlicePreparationError,
    SlicePreparationIssue,
    sha256_bytes,
    sha256_file,
)
from catalog.models import Artwork, ArtworkImage, Catalog
from planning.models import MuseumPlan, RoomPlan, Wall
from planning.validation import PlanValidator

CORRIDOR_LENGTH = 2.0


def prepare_complete_museum(
    plan_path: Path,
    catalog_path: Path,
    *,
    exhibition_slug: str = "ninfas",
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
    _validate_complete_geometry(plan, issues)
    if issues:
        raise SlicePreparationError(issues)

    room_origins, complete_connection = _derive_layout(plan)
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
                room_id=room_id,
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
                room_id=room_id,
                title=artwork.title,
                author=artwork.author or "",
                century=artwork.century or "",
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
            id=room.id,
            title=room.title,
            dimensions=room.dimensions,
            atmosphere=room.atmosphere,
            origin=room_origins[room.id],
        )
        for room in plan.rooms
    ]
    route = [
        CompleteRouteStop(
            order=order,
            room_id=plan.route[order - 1].room_id,
            artwork_id=artwork_id,
        )
        for order, artwork_id in enumerate(route_ids, start=1)
    ]
    previews = [
        CompletePreviewSpec(
            filename="preview.png",
            kind="room",
            room_id=plan.rooms[0].id,
            artwork_ids=[stop.artwork_id for stop in route if stop.room_id == plan.rooms[0].id],
        )
    ]
    if len(plan.rooms) == 2:
        previews.append(
            CompletePreviewSpec(
                filename="preview-room2.png",
                kind="room",
                room_id=plan.rooms[1].id,
                artwork_ids=[stop.artwork_id for stop in route if stop.room_id == plan.rooms[1].id],
            )
        )
    previews.append(
        CompletePreviewSpec(
            filename="preview-final.png",
            kind="final",
            room_id=route[-1].room_id,
            artwork_ids=[route[-1].artwork_id],
        )
    )
    build_spec = CompleteMuseumBuildSpec(
        exhibition_slug=exhibition_slug,
        title=plan.title,
        thesis=plan.thesis,
        source=CompleteBuildSource(
            plan_schema_version=plan.schema_version,
            plan_version=plan.plan_version,
            plan_sha256=sha256_bytes(plan_bytes),
            catalog_sha256=sha256_bytes(catalog_bytes),
        ),
        entrance_room_id=plan.entrance_room_id,
        rooms=rooms,
        connections=[] if complete_connection is None else [complete_connection],
        paintings=paintings,
        route=route,
        previews=previews,
    )
    content = MuseumContent(
        exhibition_slug=exhibition_slug,
        plan_version=plan.plan_version,
        title=plan.title,
        thesis=plan.thesis,
        entrance_room_id=plan.entrance_room_id,
        rooms=[MuseumContentRoom(id=room.id, title=room.title) for room in rooms],
        connection_id=complete_connection.id if complete_connection is not None else None,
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


def _validate_complete_geometry(plan: MuseumPlan, issues: list[SlicePreparationIssue]) -> None:
    if len(plan.rooms) == 1:
        return
    connection = plan.connections[0]
    opposites = {("east", "west"), ("west", "east"), ("north", "south"), ("south", "north")}
    if (connection.from_endpoint.wall, connection.to_endpoint.wall) not in opposites:
        issues.append(
            SlicePreparationIssue(
                code="SLICE_IDENTITY_ERROR",
                message="Complete connection must use aligned opposite walls.",
            )
        )
        return
    rooms = {room.id: room for room in plan.rooms}
    for endpoint in (connection.from_endpoint, connection.to_endpoint):
        room = rooms[endpoint.room_id]
        wall_length = (
            room.dimensions.depth if endpoint.wall in {"east", "west"} else room.dimensions.width
        )
        center = (endpoint.position - 0.5) * wall_length
        if wall_length / 2 - abs(center) <= connection.doorway_width / 2:
            issues.append(
                SlicePreparationIssue(
                    code="SLICE_IDENTITY_ERROR",
                    message=f"Doorway {connection.id} does not fit on room {room.id} wall.",
                )
            )


def _derive_layout(
    plan: MuseumPlan,
) -> tuple[dict[str, tuple[float, float, float]], CompleteConnectionSpec | None]:
    if len(plan.rooms) == 1:
        return {plan.rooms[0].id: (0.0, 0.0, 0.0)}, None
    connection = plan.connections[0]
    rooms = {room.id: room for room in plan.rooms}
    from_room = rooms[connection.from_endpoint.room_id]
    to_room = rooms[connection.to_endpoint.room_id]
    from_origin = (0.0, 0.0, 0.0)
    from_offset = _endpoint_offset(
        from_room, connection.from_endpoint.wall, connection.from_endpoint.position
    )
    to_offset = _endpoint_offset(
        to_room, connection.to_endpoint.wall, connection.to_endpoint.position
    )
    direction = _wall_direction(connection.from_endpoint.wall)
    from_door = (from_offset[0], from_offset[1])
    to_door = (
        from_door[0] + direction[0] * CORRIDOR_LENGTH,
        from_door[1] + direction[1] * CORRIDOR_LENGTH,
    )
    to_origin = (to_door[0] - to_offset[0], to_door[1] - to_offset[1], 0.0)
    origins = {from_room.id: from_origin, to_room.id: to_origin}
    corridor_origin = (
        from_door[0] + direction[0] * CORRIDOR_LENGTH / 2,
        from_door[1] + direction[1] * CORRIDOR_LENGTH / 2,
        0.0,
    )
    complete = CompleteConnectionSpec(
        id=connection.id,
        from_endpoint=connection.from_endpoint,
        to_endpoint=connection.to_endpoint,
        doorway_width=connection.doorway_width,
        corridor_length=CORRIDOR_LENGTH,
        corridor_origin=corridor_origin,
        axis="x" if direction[0] else "y",
    )
    return origins, complete


def _endpoint_offset(room: RoomPlan, wall: Wall, position: float) -> tuple[float, float]:
    dimensions = room.dimensions
    if wall == "east":
        return dimensions.width / 2, (position - 0.5) * dimensions.depth
    if wall == "west":
        return -dimensions.width / 2, (position - 0.5) * dimensions.depth
    if wall == "north":
        return (position - 0.5) * dimensions.width, dimensions.depth / 2
    return (position - 0.5) * dimensions.width, -dimensions.depth / 2


def _wall_direction(wall: Wall) -> tuple[int, int]:
    return {"east": (1, 0), "west": (-1, 0), "north": (0, 1), "south": (0, -1)}[wall]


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
