"""Strict contracts for the complete two-room Blender museum."""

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

from virtual_museum.blender.models import BlenderArtifact, BlenderContractModel, Sha256
from virtual_museum.planning.models import AtmosphereIntent, DoorwayEndpoint, RoomDimensions, Wall

ArtworkId = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{32}$")]
Vector3 = tuple[float, float, float]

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
    id: Literal["bodies-of-nature", "desire-and-response"]
    title: str = Field(min_length=1)
    dimensions: RoomDimensions
    atmosphere: AtmosphereIntent
    origin: Vector3


class CompleteConnectionSpec(BlenderContractModel):
    id: Literal["nature-to-desire"]
    from_endpoint: DoorwayEndpoint
    to_endpoint: DoorwayEndpoint
    doorway_width: float
    doorway_height: float = Field(default=2.4, gt=0)
    corridor_length: float = Field(default=2.0, gt=0)
    corridor_origin: Vector3

    @model_validator(mode="after")
    def adapter_geometry_is_fixed(self) -> Self:
        if self.doorway_height != 2.4 or self.corridor_length != 2.0:
            msg = "complete connection requires a 2.4 m doorway and 2.0 m corridor"
            raise ValueError(msg)
        return self


class CompletePaintingSpec(BlenderContractModel):
    artwork_id: ArtworkId
    title: str = Field(min_length=1)
    author: str = Field(min_length=1)
    room_id: Literal["bodies-of-nature", "desire-and-response"]
    room_origin: Vector3
    route_order: int = Field(ge=1, le=8)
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
    order: int = Field(ge=1, le=8)
    room_id: Literal["bodies-of-nature", "desire-and-response"]
    artwork_id: ArtworkId


class CompletePreviewSpec(BlenderContractModel):
    filename: Literal["preview.png", "preview-room2.png", "preview-final.png"]
    kind: Literal["room1", "room2", "final"]
    artwork_ids: list[ArtworkId] = Field(min_length=1)


class CompleteRenderSpec(BlenderContractModel):
    width: Literal[960] = 960
    height: Literal[540] = 540
    engine: Literal["EEVEE"] = "EEVEE"
    samples: Literal[64] = 64
    view_transform: Literal["AgX"] = "AgX"


class CompleteMuseumBuildSpec(BlenderContractModel):
    schema_version: Literal["1.0"] = "1.0"
    build_kind: Literal["complete_nymph_museum"] = "complete_nymph_museum"
    title: str = Field(min_length=1)
    thesis: str = Field(min_length=1)
    source: CompleteBuildSource
    rooms: list[CompleteRoomSpec] = Field(min_length=2, max_length=2)
    connections: list[CompleteConnectionSpec] = Field(min_length=1, max_length=1)
    paintings: list[CompletePaintingSpec] = Field(min_length=8, max_length=8)
    route: list[CompleteRouteStop] = Field(min_length=8, max_length=8)
    previews: list[CompletePreviewSpec] = Field(min_length=3, max_length=3)
    render: CompleteRenderSpec = Field(default_factory=CompleteRenderSpec)

    @model_validator(mode="after")
    def complete_identity_is_exact(self) -> Self:
        if [room.id for room in self.rooms] != ["bodies-of-nature", "desire-and-response"]:
            msg = "complete build rooms must use the documented order"
            raise ValueError(msg)
        ids = [painting.artwork_id for painting in self.paintings]
        route_ids = [stop.artwork_id for stop in self.route]
        if (
            route_ids != ids
            or len(set(ids)) != len(COMPLETE_ROUTE_IDS)
            or set(ids) != set(COMPLETE_ROUTE_IDS)
        ):
            msg = "complete paintings and route must contain the fixed nymph corpus"
            raise ValueError(msg)
        if [stop.order for stop in self.route] != list(range(1, 9)):
            msg = "route orders must be contiguous from 1 through 8"
            raise ValueError(msg)
        expected_origins = [(0.0, 0.0, 0.0), (13.5, 0.0, 0.0)]
        expected_dimensions = [(11.0, 8.0, 4.2), (12.0, 8.0, 4.2)]
        if [room.origin for room in self.rooms] != expected_origins or [
            (room.dimensions.width, room.dimensions.depth, room.dimensions.height)
            for room in self.rooms
        ] != expected_dimensions:
            msg = "complete rooms must equal the fixed documented world layout"
            raise ValueError(msg)
        connection = self.connections[0]
        if (
            connection.from_endpoint.model_dump()
            != {"room_id": "bodies-of-nature", "wall": "east", "position": 0.5}
            or connection.to_endpoint.model_dump()
            != {"room_id": "desire-and-response", "wall": "west", "position": 0.5}
            or connection.doorway_width != 1.8
            or connection.corridor_origin != (6.5, 0.0, 0.0)
        ):
            msg = "complete connection must equal the documented aligned corridor"
            raise ValueError(msg)
        for order, (painting, stop) in enumerate(zip(self.paintings, self.route, strict=True), 1):
            room = self.rooms[0] if painting.room_id == self.rooms[0].id else self.rooms[1]
            if (
                painting.route_order != order
                or stop.order != order
                or stop.room_id != painting.room_id
                or painting.room_origin != room.origin
            ):
                msg = "painting and route identity, order, room and origin must agree"
                raise ValueError(msg)
        focal_rooms = [painting.room_id for painting in self.paintings if painting.focal_point]
        if sorted(focal_rooms) != ["bodies-of-nature", "desire-and-response"] or any(
            (painting.lighting == "focal") != painting.focal_point for painting in self.paintings
        ):
            msg = "each room must have exactly one focal painting with focal lighting"
            raise ValueError(msg)
        final = self.paintings[-1]
        if final.room_id != "desire-and-response" or final.wall != "east":
            msg = "Las Oceánides must remain the final route stop on room 2 east wall"
            raise ValueError(msg)
        room1_ids = [stop.artwork_id for stop in self.route if stop.room_id == self.rooms[0].id]
        room2_ids = [stop.artwork_id for stop in self.route if stop.room_id == self.rooms[1].id]
        expected_previews = [
            ("preview.png", "room1", room1_ids),
            ("preview-room2.png", "room2", room2_ids[:-1]),
            ("preview-final.png", "final", [room2_ids[-1]]),
        ]
        if [
            (preview.filename, preview.kind, preview.artwork_ids) for preview in self.previews
        ] != expected_previews:
            msg = "complete previews must partition the documented route"
            raise ValueError(msg)
        return self


class MuseumContentRoom(BlenderContractModel):
    id: Literal["bodies-of-nature", "desire-and-response"]
    title: str


class MuseumContentRouteStop(BlenderContractModel):
    order: int = Field(ge=1, le=8)
    room_id: Literal["bodies-of-nature", "desire-and-response"]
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
    route_order: int = Field(ge=1, le=8)
    room_id: Literal["bodies-of-nature", "desire-and-response"]
    title: str = Field(min_length=1)
    author: str = Field(min_length=1)
    century: Literal["XIX"]
    styles: list[str] = Field(default_factory=list)
    deities: list[str] = Field(default_factory=list)
    mortals: list[str] = Field(default_factory=list)
    museum: str | None = None
    review_markdown: str = Field(min_length=1)
    display_image: MuseumContentImage


class MuseumContent(BlenderContractModel):
    schema_version: Literal["1.0"] = "1.0"
    plan_version: int = Field(ge=1, le=9999)
    title: str = Field(min_length=1)
    thesis: str = Field(min_length=1)
    entrance_room_id: Literal["bodies-of-nature"]
    rooms: list[MuseumContentRoom] = Field(min_length=2, max_length=2)
    connection_id: Literal["nature-to-desire"]
    route: list[MuseumContentRouteStop] = Field(min_length=8, max_length=8)
    artworks: list[MuseumContentArtwork] = Field(min_length=8, max_length=8)

    @model_validator(mode="after")
    def content_identity_matches_route(self) -> Self:
        route_ids = [stop.artwork_id for stop in self.route]
        artwork_ids = [artwork.id for artwork in self.artworks]
        if (
            artwork_ids != route_ids
            or len(set(route_ids)) != len(COMPLETE_ROUTE_IDS)
            or set(route_ids) != set(COMPLETE_ROUTE_IDS)
        ):
            msg = "content route and artworks must contain the fixed nymph corpus"
            raise ValueError(msg)
        return self


class CompleteObjectCounts(BlenderContractModel):
    room_collections: Literal[2] = 2
    room_floors: Literal[2] = 2
    wall_segments: Literal[12] = 12
    corridor_segments: Literal[4] = 4
    paintings: Literal[8] = 8
    frames: Literal[8] = 8
    label_anchors: Literal[8] = 8
    route_stops: Literal[8] = 8
    painting_lights: Literal[8] = 8
    room_fills: Literal[2] = 2
    visitor_spawns: Literal[1] = 1
    exported_cameras: Literal[1] = 1


class CompleteSourceHashes(BlenderContractModel):
    plan: Sha256
    catalog: Sha256
    build_spec: Sha256
    content: Sha256
    staged_plan: Sha256


CompleteArtifactPath = Literal[
    "museum.blend",
    "museum.glb",
    "museum-content.json",
    "museum-plan.v1.json",
    "preview.png",
    "preview-room2.png",
    "preview-final.png",
]


class CompleteArtifact(BlenderArtifact):
    path: CompleteArtifactPath  # type: ignore[assignment]


class CompleteBuildReport(BlenderContractModel):
    schema_version: Literal["1.0"] = "1.0"
    status: Literal["success"] = "success"
    blender_version: str = Field(min_length=1)
    room_count: Literal[2] = 2
    connection_count: Literal[1] = 1
    artwork_ids: list[ArtworkId] = Field(min_length=8, max_length=8)
    object_counts: CompleteObjectCounts
    source_hashes: CompleteSourceHashes
    semantic_scene_sha256: Sha256
    artifacts: list[CompleteArtifact] = Field(min_length=7, max_length=7)
    warnings: list[str] = Field(default_factory=list)
    errors: list[str] = Field(default_factory=list, max_length=0)

    @model_validator(mode="after")
    def complete_report_is_ordered(self) -> Self:
        if len(set(self.artwork_ids)) != len(COMPLETE_ROUTE_IDS) or set(self.artwork_ids) != set(
            COMPLETE_ROUTE_IDS
        ):
            msg = "report artwork IDs must contain the fixed nymph corpus"
            raise ValueError(msg)
        expected = [
            "museum.blend",
            "museum.glb",
            "museum-content.json",
            "museum-plan.v1.json",
            "preview.png",
            "preview-room2.png",
            "preview-final.png",
        ]
        if [artifact.path for artifact in self.artifacts] != expected:
            msg = "complete artifacts must use stable documented order"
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
