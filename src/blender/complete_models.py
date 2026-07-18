"""Strict contracts for a complete one- or two-room Blender exhibition."""

from pathlib import Path, PurePosixPath
from typing import Annotated, Literal, Self

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
)

from blender.models import BlenderArtifact, BlenderContractModel, Sha256
from planning.models import (
    AtmosphereIntent,
    DoorwayEndpoint,
    RoomDimensions,
    Slug,
    Wall,
)

ArtworkId = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{32}$")]
Vector3 = tuple[float, float, float]

# Compatibility fixture for the original exhibition. Generic contracts below do not depend on it.
COMPLETE_ROUTE_IDS = (
    "242071c1640a803bba34c7829e4cb2d7",
    "53be594f9baa45aeaed520524097bcd4",
    "34c071c1640a8075ae37fb25cf8e6c73",
    "24a071c1640a809cbd72ef7b265147af",
    "f6a1f95c4a144aa893febcc1f365ef4f",
    "15b071c1640a80babb88e94d9622e2fc",
    "2eb071c1640a80b1acfcca4b11bd756b",
    "314071c1640a802e8db1eea183048bdc",
)


class CompleteBuildSource(BlenderContractModel):
    plan_schema_version: Literal["1.0"] = "1.0"
    plan_version: int = Field(ge=1, le=9999)
    plan_sha256: Sha256
    catalog_sha256: Sha256


class CompleteRoomSpec(BlenderContractModel):
    id: Slug
    title: str = Field(min_length=1)
    dimensions: RoomDimensions
    atmosphere: AtmosphereIntent
    origin: Vector3


class CompleteConnectionSpec(BlenderContractModel):
    id: Slug
    from_endpoint: DoorwayEndpoint
    to_endpoint: DoorwayEndpoint
    doorway_width: float = Field(ge=1, le=3)
    doorway_height: float = Field(default=2.4, gt=0)
    corridor_length: float = Field(default=2.0, gt=0)
    corridor_origin: Vector3
    axis: Literal["x", "y"]

    @model_validator(mode="after")
    def adapter_geometry_is_supported(self) -> Self:
        if self.doorway_height != 2.4 or self.corridor_length != 2.0:
            msg = "complete connection requires a 2.4 m doorway and 2.0 m corridor"
            raise ValueError(msg)
        opposites = {("east", "west"), ("west", "east"), ("north", "south"), ("south", "north")}
        walls = (self.from_endpoint.wall, self.to_endpoint.wall)
        if walls not in opposites:
            msg = "complete connection endpoints must use opposite walls"
            raise ValueError(msg)
        expected_axis = "x" if self.from_endpoint.wall in {"east", "west"} else "y"
        if self.axis != expected_axis:
            msg = "connection axis must match its endpoint walls"
            raise ValueError(msg)
        return self


class CompletePaintingSpec(BlenderContractModel):
    artwork_id: ArtworkId
    title: str = Field(min_length=1)
    author: str = Field(min_length=1)
    room_id: Slug
    room_origin: Vector3
    route_order: int = Field(ge=1, le=24)
    texture_path: str
    texture_sha256: Sha256
    source_width: int = Field(gt=0)
    source_height: int = Field(gt=0)
    aspect_ratio: float = Field(gt=0)
    wall: Wall
    position: float = Field(ge=0, le=1)
    display_width: float = Field(gt=0)
    display_height: float = Field(gt=0)
    center_height: float = Field(gt=0)
    lighting: Literal["soft", "standard", "focal"]
    show_label: bool
    focal_point: bool

    @field_validator("title", "author")
    @classmethod
    def narrative_is_not_blank(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            msg = "painting title and author must not be blank"
            raise ValueError(msg)
        return normalized

    @field_validator("texture_path")
    @classmethod
    def texture_path_is_safe(cls, value: str) -> str:
        path = PurePosixPath(value)
        if path.is_absolute() or ".." in path.parts or not value.startswith("textures/"):
            msg = "texture_path must be a safe path below textures/"
            raise ValueError(msg)
        return path.as_posix()

    @model_validator(mode="after")
    def geometry_matches_image(self) -> Self:
        if abs(self.display_height - self.display_width / self.aspect_ratio) > 1e-6:
            msg = "display_height must equal display_width / aspect_ratio"
            raise ValueError(msg)
        return self


class CompleteRouteStop(BlenderContractModel):
    order: int = Field(ge=1, le=24)
    room_id: Slug
    artwork_id: ArtworkId


class CompletePreviewSpec(BlenderContractModel):
    filename: str
    kind: Literal["room", "final"]
    room_id: Slug
    artwork_ids: list[ArtworkId] = Field(min_length=1, max_length=24)

    @field_validator("filename")
    @classmethod
    def filename_is_supported(cls, value: str) -> str:
        allowed = {"preview.png", "preview-room2.png", "preview-final.png"}
        if value not in allowed:
            msg = f"preview filename must be one of {sorted(allowed)}"
            raise ValueError(msg)
        return value


class CompleteRenderSpec(BlenderContractModel):
    width: Literal[960] = 960
    height: Literal[540] = 540
    engine: Literal["EEVEE"] = "EEVEE"
    samples: Literal[64] = 64
    view_transform: Literal["AgX"] = "AgX"


class CompleteMuseumBuildSpec(BlenderContractModel):
    schema_version: Literal["2.0"] = "2.0"
    build_kind: Literal["complete_museum"] = "complete_museum"
    exhibition_slug: Slug
    title: str = Field(min_length=1)
    thesis: str = Field(min_length=1)
    source: CompleteBuildSource
    entrance_room_id: Slug
    rooms: list[CompleteRoomSpec] = Field(min_length=1, max_length=2)
    connections: list[CompleteConnectionSpec] = Field(default_factory=list, max_length=1)
    paintings: list[CompletePaintingSpec] = Field(min_length=1, max_length=24)
    route: list[CompleteRouteStop] = Field(min_length=1, max_length=24)
    previews: list[CompletePreviewSpec] = Field(min_length=2, max_length=3)
    render: CompleteRenderSpec = Field(default_factory=CompleteRenderSpec)

    @model_validator(mode="after")
    def complete_identity_is_coherent(self) -> Self:
        room_ids = [room.id for room in self.rooms]
        if len(room_ids) != len(set(room_ids)) or self.entrance_room_id not in room_ids:
            msg = "complete build rooms and entrance must be unique and coherent"
            raise ValueError(msg)
        expected_connections = 0 if len(self.rooms) == 1 else 1
        if len(self.connections) != expected_connections:
            msg = (
                f"complete build with {len(self.rooms)} room(s) requires "
                f"{expected_connections} connection(s)"
            )
            raise ValueError(msg)
        if self.connections:
            connection = self.connections[0]
            endpoint_rooms = {
                connection.from_endpoint.room_id,
                connection.to_endpoint.room_id,
            }
            if endpoint_rooms != set(room_ids):
                msg = "complete connection must reference both build rooms"
                raise ValueError(msg)

        painting_ids = [painting.artwork_id for painting in self.paintings]
        route_ids = [stop.artwork_id for stop in self.route]
        if route_ids != painting_ids or len(route_ids) != len(set(route_ids)):
            msg = "complete paintings and route must contain the same unique ordered corpus"
            raise ValueError(msg)
        if [stop.order for stop in self.route] != list(range(1, len(self.route) + 1)):
            msg = "route orders must be contiguous from 1 through the artwork count"
            raise ValueError(msg)
        rooms_by_id = {room.id: room for room in self.rooms}
        for order, (painting, stop) in enumerate(zip(self.paintings, self.route, strict=True), 1):
            room = rooms_by_id.get(painting.room_id)
            if (
                room is None
                or painting.route_order != order
                or stop.order != order
                or stop.room_id != painting.room_id
                or painting.room_origin != room.origin
            ):
                msg = "painting and route identity, order, room and origin must agree"
                raise ValueError(msg)

        preview_names = [preview.filename for preview in self.previews]
        expected_names = ["preview.png"]
        if len(self.rooms) == 2:
            expected_names.append("preview-room2.png")
        expected_names.append("preview-final.png")
        if preview_names != expected_names:
            msg = "complete previews must use stable room/final order"
            raise ValueError(msg)
        known_ids = set(route_ids)
        for preview in self.previews:
            if preview.room_id not in room_ids or not set(preview.artwork_ids).issubset(known_ids):
                msg = "preview room and artwork identities must belong to the build"
                raise ValueError(msg)
        return self


class MuseumContentRoom(BlenderContractModel):
    id: Slug
    title: str = Field(min_length=1)


class MuseumContentRouteStop(BlenderContractModel):
    order: int = Field(ge=1, le=24)
    room_id: Slug
    artwork_id: ArtworkId
    object_name: str = Field(pattern=r"^artwork_[0-9a-f]{32}$")


class MuseumContentImage(BlenderContractModel):
    path: str
    width: int = Field(gt=0)
    height: int = Field(gt=0)
    aspect_ratio: float = Field(gt=0)
    mean_luminance: float = Field(ge=0, le=255)

    _path_is_safe = field_validator("path")(CompletePaintingSpec.texture_path_is_safe)


class MuseumContentArtwork(BlenderContractModel):
    id: ArtworkId
    object_name: str = Field(pattern=r"^artwork_[0-9a-f]{32}$")
    route_order: int = Field(ge=1, le=24)
    room_id: Slug
    title: str = Field(min_length=1)
    author: str = Field(min_length=1)
    century: str = Field(min_length=1)
    styles: list[str] = Field(default_factory=list)
    deities: list[str] = Field(default_factory=list)
    mortals: list[str] = Field(default_factory=list)
    museum: str | None = None
    review_markdown: str = Field(min_length=1)
    display_image: MuseumContentImage


class MuseumContent(BlenderContractModel):
    schema_version: Literal["2.0"] = "2.0"
    exhibition_slug: Slug
    plan_version: int = Field(ge=1, le=9999)
    title: str = Field(min_length=1)
    thesis: str = Field(min_length=1)
    entrance_room_id: Slug
    rooms: list[MuseumContentRoom] = Field(min_length=1, max_length=2)
    connection_id: Slug | None = None
    route: list[MuseumContentRouteStop] = Field(min_length=1, max_length=24)
    artworks: list[MuseumContentArtwork] = Field(min_length=1, max_length=24)

    @model_validator(mode="after")
    def content_identity_matches_route(self) -> Self:
        room_ids = [room.id for room in self.rooms]
        if len(room_ids) != len(set(room_ids)) or self.entrance_room_id not in room_ids:
            msg = "content room and entrance identities are incoherent"
            raise ValueError(msg)
        if (len(self.rooms) == 1) != (self.connection_id is None):
            msg = "content connection identity must match room count"
            raise ValueError(msg)
        route_ids = [stop.artwork_id for stop in self.route]
        artwork_ids = [artwork.id for artwork in self.artworks]
        if artwork_ids != route_ids or len(route_ids) != len(set(route_ids)):
            msg = "content route and artworks must contain the same unique ordered corpus"
            raise ValueError(msg)
        if [stop.order for stop in self.route] != list(range(1, len(self.route) + 1)):
            msg = "content route order must be contiguous"
            raise ValueError(msg)
        for order, (stop, artwork) in enumerate(zip(self.route, self.artworks, strict=True), 1):
            expected_name = f"artwork_{artwork.id}"
            if (
                stop.order != order
                or artwork.route_order != order
                or stop.room_id not in room_ids
                or artwork.room_id != stop.room_id
                or stop.object_name != expected_name
                or artwork.object_name != expected_name
            ):
                msg = "content route, artwork order, room and object identity must agree"
                raise ValueError(msg)
        return self


class CompleteObjectCounts(BlenderContractModel):
    room_collections: int = Field(ge=1, le=2)
    room_floors: int = Field(ge=1, le=2)
    wall_segments: int = Field(ge=4, le=12)
    corridor_segments: int = Field(ge=0, le=4)
    paintings: int = Field(ge=1, le=24)
    frames: int = Field(ge=1, le=24)
    label_anchors: int = Field(ge=1, le=24)
    route_stops: int = Field(ge=1, le=24)
    painting_lights: int = Field(ge=1, le=24)
    room_fills: int = Field(ge=1, le=2)
    visitor_spawns: Literal[1] = 1
    exported_cameras: Literal[1] = 1


class CompleteSourceHashes(BlenderContractModel):
    plan: Sha256
    catalog: Sha256
    build_spec: Sha256
    content: Sha256
    staged_plan: Sha256


class CompleteArtifact(BlenderArtifact):
    path: str  # type: ignore[assignment]

    @field_validator("path")
    @classmethod
    def artifact_path_is_supported(cls, value: str) -> str:
        allowed = {
            "museum.blend",
            "museum.glb",
            "museum-content.json",
            "museum-plan.v1.json",
            "preview.png",
            "preview-room2.png",
            "preview-final.png",
        }
        if value not in allowed:
            msg = f"unsupported complete artifact path: {value}"
            raise ValueError(msg)
        return value


class CompleteBuildReport(BlenderContractModel):
    schema_version: Literal["2.0"] = "2.0"
    exhibition_slug: Slug
    status: Literal["success"] = "success"
    blender_version: str = Field(min_length=1)
    room_count: int = Field(ge=1, le=2)
    connection_count: int = Field(ge=0, le=1)
    artwork_ids: list[ArtworkId] = Field(min_length=1, max_length=24)
    object_counts: CompleteObjectCounts
    source_hashes: CompleteSourceHashes
    semantic_scene_sha256: Sha256
    artifacts: list[CompleteArtifact] = Field(min_length=6, max_length=7)
    warnings: list[str] = Field(default_factory=list)
    errors: list[str] = Field(default_factory=list, max_length=0)

    @model_validator(mode="after")
    def complete_report_is_ordered(self) -> Self:
        if len(self.artwork_ids) != len(set(self.artwork_ids)):
            msg = "report artwork IDs must be unique"
            raise ValueError(msg)
        if self.connection_count != (0 if self.room_count == 1 else 1):
            msg = "report connection count must match room count"
            raise ValueError(msg)
        expected = [
            "museum.blend",
            "museum.glb",
            "museum-content.json",
            "museum-plan.v1.json",
            "preview.png",
        ]
        if self.room_count == 2:
            expected.append("preview-room2.png")
        expected.append("preview-final.png")
        if [artifact.path for artifact in self.artifacts] != expected:
            msg = "complete artifacts must use stable documented order"
            raise ValueError(msg)
        counts = self.object_counts
        artwork_count = len(self.artwork_ids)
        if (
            counts.room_collections != self.room_count
            or counts.room_floors != self.room_count
            or counts.corridor_segments != self.connection_count * 4
            or any(
                count != artwork_count
                for count in (
                    counts.paintings,
                    counts.frames,
                    counts.label_anchors,
                    counts.route_stops,
                    counts.painting_lights,
                )
            )
            or counts.room_fills != self.room_count
        ):
            msg = "report semantic counts must match rooms, connections and artworks"
            raise ValueError(msg)
        return self


class PreparedCompleteMuseum(BaseModel):
    model_config = ConfigDict(extra="forbid", arbitrary_types_allowed=True)

    build_spec: CompleteMuseumBuildSpec
    content: MuseumContent
    source_textures: dict[str, Path]
    plan_bytes: bytes


class CompleteMuseumResult(BaseModel):
    model_config = ConfigDict(extra="forbid", arbitrary_types_allowed=True)

    output_path: Path
    command: list[str]
    dry_run: bool
    report: CompleteBuildReport | None = None
