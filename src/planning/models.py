"""Strict, Blender-independent contracts for declarative museum plans."""

from typing import Annotated, Literal, Self

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
)

ArtworkId = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{32}$")]
Slug = Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9-]{0,62}$")]
Wall = Literal["north", "east", "south", "west"]


class PlanContractModel(BaseModel):
    """Strict base model for every MuseumPlan contract."""

    model_config = ConfigDict(extra="forbid")


class ExhibitionRequest(PlanContractModel):
    """Normalized curatorial constraints that a plan must satisfy."""

    prompt: str = Field(min_length=1)
    century: str = "XIX"
    artwork_count: int = Field(ge=1, le=24)
    room_count: int = Field(ge=1, le=2)
    required_artwork_ids: list[ArtworkId] = Field(default_factory=list)
    excluded_artwork_ids: list[ArtworkId] = Field(default_factory=list)
    final_artwork_id: ArtworkId | None = None

    @field_validator("prompt")
    @classmethod
    def normalize_prompt(cls, value: str) -> str:
        """Trim the user request while rejecting whitespace-only prompts."""
        normalized = value.strip()
        if not normalized:
            msg = "prompt must not be blank"
            raise ValueError(msg)
        return normalized

    @field_validator("century")
    @classmethod
    def normalize_century(cls, value: str) -> str:
        """Normalize Roman-numeral century constraints."""
        normalized = value.strip().upper()
        if not normalized:
            msg = "century must not be blank"
            raise ValueError(msg)
        return normalized

    @model_validator(mode="after")
    def normalize_artwork_constraints(self) -> Self:
        """Enforce unique, compatible required and excluded artwork sets."""
        if len(self.required_artwork_ids) != len(set(self.required_artwork_ids)):
            msg = "required_artwork_ids must not contain duplicates"
            raise ValueError(msg)
        if len(self.excluded_artwork_ids) != len(set(self.excluded_artwork_ids)):
            msg = "excluded_artwork_ids must not contain duplicates"
            raise ValueError(msg)

        required = list(self.required_artwork_ids)
        if self.final_artwork_id is not None and self.final_artwork_id not in required:
            required.append(self.final_artwork_id)
            self.required_artwork_ids = required

        overlap = set(self.required_artwork_ids) & set(self.excluded_artwork_ids)
        if overlap:
            msg = f"required and excluded artwork IDs must be disjoint: {sorted(overlap)}"
            raise ValueError(msg)
        if len(self.required_artwork_ids) > self.artwork_count:
            msg = "required artwork count exceeds artwork_count"
            raise ValueError(msg)
        return self


class RoomDimensions(PlanContractModel):
    """Interior room dimensions in metres."""

    width: float = Field(ge=6, le=30)
    depth: float = Field(ge=6, le=30)
    height: float = Field(ge=3, le=8)


class AtmosphereIntent(PlanContractModel):
    """Semantic room atmosphere independent from rendering units."""

    mood: Literal["open_daylight", "neutral", "subdued", "dramatic"] = "neutral"
    ambient_brightness: float = Field(ge=0, le=1)
    light_temperature: Literal["cool", "neutral", "warm"] = "neutral"


class ArtworkPlacement(PlanContractModel):
    """Declarative placement of one catalog artwork on one wall."""

    artwork_id: ArtworkId
    wall: Wall
    position: float = Field(ge=0, le=1)
    display_width: float = Field(ge=0.4, le=4)
    center_height: float = Field(default=1.55, ge=1, le=2.2)
    lighting: Literal["soft", "standard", "focal"] = "standard"
    show_label: bool = True
    focal_point: bool = False


class RoomPlan(PlanContractModel):
    """One rectangular exhibition room."""

    id: Slug
    title: str = Field(min_length=1)
    dimensions: RoomDimensions
    atmosphere: AtmosphereIntent
    artworks: list[ArtworkPlacement] = Field(min_length=1)

    @field_validator("title")
    @classmethod
    def title_is_not_blank(cls, value: str) -> str:
        """Normalize room titles."""
        normalized = value.strip()
        if not normalized:
            msg = "room title must not be blank"
            raise ValueError(msg)
        return normalized


class DoorwayEndpoint(PlanContractModel):
    """Local doorway intent on one room wall."""

    room_id: Slug
    wall: Wall
    position: float = Field(ge=0, le=1)


class RoomConnection(PlanContractModel):
    """Topological connection between two room doorway endpoints."""

    id: Slug
    from_endpoint: DoorwayEndpoint
    to_endpoint: DoorwayEndpoint
    doorway_width: float = Field(ge=1, le=3)

    @model_validator(mode="after")
    def endpoints_are_in_distinct_rooms(self) -> Self:
        """Reject self-referential room connections."""
        if self.from_endpoint.room_id == self.to_endpoint.room_id:
            msg = "a room connection cannot link a room to itself"
            raise ValueError(msg)
        return self


class RouteStop(PlanContractModel):
    """One artwork encounter in the explicit visitor route."""

    room_id: Slug
    artwork_id: ArtworkId


class MuseumPlan(PlanContractModel):
    """Complete declarative exhibition plan ready for contextual validation."""

    schema_version: Literal["1.0"] = "1.0"
    plan_version: int = Field(default=1, ge=1)
    title: str = Field(min_length=1)
    thesis: str = Field(min_length=1)
    request: ExhibitionRequest
    entrance_room_id: Slug
    rooms: list[RoomPlan] = Field(min_length=1, max_length=2)
    connections: list[RoomConnection] = Field(default_factory=list)
    route: list[RouteStop] = Field(min_length=1)

    @field_validator("title", "thesis")
    @classmethod
    def narrative_fields_are_not_blank(cls, value: str) -> str:
        """Normalize the plan's human-readable narrative fields."""
        normalized = value.strip()
        if not normalized:
            msg = "plan narrative fields must not be blank"
            raise ValueError(msg)
        return normalized

    @model_validator(mode="after")
    def plan_is_intrinsically_coherent(self) -> Self:
        """Validate identity, counts, topology and route without a catalog."""
        errors: list[str] = []
        room_ids = [room.id for room in self.rooms]
        room_id_set = set(room_ids)
        if len(room_ids) != len(room_id_set):
            errors.append("room IDs must be unique")
        if self.entrance_room_id not in room_id_set:
            errors.append("entrance_room_id must reference an existing room")
        if self.request.room_count != len(self.rooms):
            errors.append("request.room_count must equal the number of rooms")

        placements: dict[str, str] = {}
        duplicate_placements: set[str] = set()
        for room in self.rooms:
            for placement in room.artworks:
                if placement.artwork_id in placements:
                    duplicate_placements.add(placement.artwork_id)
                else:
                    placements[placement.artwork_id] = room.id
        if duplicate_placements:
            errors.append(f"artwork placements must be unique: {sorted(duplicate_placements)}")
        if self.request.artwork_count != len(placements):
            errors.append("request.artwork_count must equal the number of unique placements")

        placed_ids = set(placements)
        missing_required = set(self.request.required_artwork_ids) - placed_ids
        if missing_required:
            errors.append(f"required artworks are not placed: {sorted(missing_required)}")
        included_excluded = set(self.request.excluded_artwork_ids) & placed_ids
        if included_excluded:
            errors.append(f"excluded artworks are placed: {sorted(included_excluded)}")

        connection_ids = [connection.id for connection in self.connections]
        if len(connection_ids) != len(set(connection_ids)):
            errors.append("connection IDs must be unique")
        room_pairs: list[frozenset[str]] = []
        adjacency = {room_id: set[str]() for room_id in room_id_set}
        for connection in self.connections:
            from_room = connection.from_endpoint.room_id
            to_room = connection.to_endpoint.room_id
            if from_room not in room_id_set or to_room not in room_id_set:
                errors.append(f"connection {connection.id} references an unknown room")
                continue
            pair = frozenset((from_room, to_room))
            room_pairs.append(pair)
            adjacency[from_room].add(to_room)
            adjacency[to_room].add(from_room)
        if len(room_pairs) != len(set(room_pairs)):
            errors.append("unordered room connection pairs must be unique")

        expected_connection_count = 0 if len(self.rooms) == 1 else 1
        if len(self.connections) != expected_connection_count:
            errors.append(
                f"a {len(self.rooms)}-room plan requires {expected_connection_count} connection(s)"
            )
        if self.entrance_room_id in adjacency:
            reachable = _reachable_rooms(self.entrance_room_id, adjacency)
            if reachable != room_id_set:
                errors.append("every room must be reachable from entrance_room_id")

        route_ids = [stop.artwork_id for stop in self.route]
        if len(route_ids) != len(set(route_ids)):
            errors.append("route artwork IDs must be unique")
        if set(route_ids) != placed_ids:
            errors.append("route must contain every placed artwork exactly once")
        for stop in self.route:
            if stop.room_id not in room_id_set:
                errors.append(f"route references unknown room: {stop.room_id}")
            elif placements.get(stop.artwork_id) != stop.room_id:
                errors.append(
                    f"route artwork {stop.artwork_id} is not placed in room {stop.room_id}"
                )
        if self.route and self.route[0].room_id != self.entrance_room_id:
            errors.append("the first route stop must be in entrance_room_id")
        errors.extend(_validate_route_transitions(self.route, adjacency))

        if (
            self.request.final_artwork_id is not None
            and self.route
            and self.route[-1].artwork_id != self.request.final_artwork_id
        ):
            errors.append("the final route artwork must match request.final_artwork_id")

        if errors:
            raise ValueError("; ".join(dict.fromkeys(errors)))
        return self


def _reachable_rooms(start: str, adjacency: dict[str, set[str]]) -> set[str]:
    visited: set[str] = set()
    pending = [start]
    while pending:
        room_id = pending.pop()
        if room_id in visited:
            continue
        visited.add(room_id)
        pending.extend(adjacency.get(room_id, set()) - visited)
    return visited


def _validate_route_transitions(
    route: list[RouteStop], adjacency: dict[str, set[str]]
) -> list[str]:
    errors: list[str] = []
    if not route:
        return errors
    current_room = route[0].room_id
    departed_rooms: set[str] = set()
    for stop in route[1:]:
        if stop.room_id == current_room:
            continue
        if stop.room_id not in adjacency.get(current_room, set()):
            errors.append(f"route transition {current_room} -> {stop.room_id} is not connected")
        departed_rooms.add(current_room)
        if stop.room_id in departed_rooms:
            errors.append(f"route cannot re-enter room {stop.room_id}")
        current_room = stop.room_id
    return errors
