"""Catalog-aware and geometry-aware validation for MuseumPlan."""

from collections import defaultdict
from itertools import pairwise
from typing import Literal, Self

from pydantic import Field, model_validator

from virtual_museum.catalog.models import Artwork, Catalog
from virtual_museum.planning.models import (
    ArtworkId,
    ArtworkPlacement,
    DoorwayEndpoint,
    MuseumPlan,
    PlanContractModel,
    RoomPlan,
    Slug,
    Wall,
)

_CORNER_CLEARANCE = 0.50
_PAINTING_GAP = 0.35
_PAINTING_DOOR_GAP = 0.50
_FLOOR_CLEARANCE = 0.25
_CEILING_CLEARANCE = 0.50
_TOLERANCE = 1e-6

PlanErrorCode = Literal[
    "UNKNOWN_ARTWORK",
    "WRONG_CENTURY",
    "MISSING_DISPLAY_IMAGE",
    "PAINTING_CORNER_CLEARANCE",
    "PAINTING_OVERLAP",
    "PAINTING_HEIGHT_CLEARANCE",
    "DOOR_CORNER_CLEARANCE",
    "PAINTING_DOOR_CLEARANCE",
]


class PlanValidationError(PlanContractModel):
    """One deterministic contextual plan validation error."""

    code: PlanErrorCode
    message: str = Field(min_length=1)
    room_id: Slug | None = None
    artwork_id: ArtworkId | None = None


class PlanValidationReport(PlanContractModel):
    """Complete result of contextual plan validation."""

    valid: bool
    errors: list[PlanValidationError] = Field(default_factory=list)

    @model_validator(mode="after")
    def validity_matches_errors(self) -> Self:
        """Keep the summary flag consistent with error contents."""
        if self.valid == bool(self.errors):
            msg = "valid must be true exactly when errors is empty"
            raise ValueError(msg)
        return self


class PlanValidator:
    """Validate catalog references and deterministic layout arithmetic."""

    def validate(self, plan: MuseumPlan, catalog: Catalog) -> PlanValidationReport:
        """Collect every safely discoverable contextual plan error."""
        errors: list[PlanValidationError] = []
        catalog_by_id = {artwork.id: artwork for artwork in catalog.artworks}
        rooms_by_id = {room.id: room for room in plan.rooms}

        placements_by_wall: dict[tuple[str, Wall], list[ArtworkPlacement]] = defaultdict(list)
        for room in plan.rooms:
            for placement in room.artworks:
                placements_by_wall[(room.id, placement.wall)].append(placement)
                artwork = catalog_by_id.get(placement.artwork_id)
                if artwork is None:
                    errors.append(
                        _error(
                            "UNKNOWN_ARTWORK",
                            "Artwork ID does not exist in the catalog.",
                            room,
                            placement,
                        )
                    )
                    continue
                self._validate_catalog_artwork(plan, room, placement, artwork, errors)
                self._validate_vertical_clearance(room, placement, artwork, errors)

        doorway_by_wall: dict[tuple[str, Wall], list[tuple[float, float, str]]] = defaultdict(list)
        for connection in plan.connections:
            for endpoint in (connection.from_endpoint, connection.to_endpoint):
                room = rooms_by_id[endpoint.room_id]
                interval = _doorway_interval(room, endpoint, connection.doorway_width)
                doorway_by_wall[(room.id, endpoint.wall)].append(
                    (interval[0], interval[1], connection.id)
                )
                self._validate_door_corner(room, endpoint, connection.doorway_width, errors)

        for room in plan.rooms:
            for wall in ("north", "east", "south", "west"):
                placements = placements_by_wall.get((room.id, wall), [])
                doors = doorway_by_wall.get((room.id, wall), [])
                self._validate_horizontal_layout(room, placements, doors, errors)

        errors.sort(
            key=lambda error: (
                error.room_id or "",
                error.artwork_id or "",
                error.code,
                error.message,
            )
        )
        return PlanValidationReport(valid=not errors, errors=errors)

    @staticmethod
    def _validate_catalog_artwork(
        plan: MuseumPlan,
        room: RoomPlan,
        placement: ArtworkPlacement,
        artwork: Artwork,
        errors: list[PlanValidationError],
    ) -> None:
        if artwork.century != plan.request.century:
            errors.append(
                _error(
                    "WRONG_CENTURY",
                    f"Artwork century {artwork.century!r} does not match {plan.request.century!r}.",
                    room,
                    placement,
                )
            )
        display_images = [image for image in artwork.images if image.display_image]
        if len(display_images) != 1:
            errors.append(
                _error(
                    "MISSING_DISPLAY_IMAGE",
                    "Artwork must have exactly one selected display image.",
                    room,
                    placement,
                )
            )

    @staticmethod
    def _validate_vertical_clearance(
        room: RoomPlan,
        placement: ArtworkPlacement,
        artwork: Artwork,
        errors: list[PlanValidationError],
    ) -> None:
        display_images = [image for image in artwork.images if image.display_image]
        if len(display_images) != 1:
            return
        display_height = placement.display_width / display_images[0].aspect_ratio
        bottom = placement.center_height - (display_height / 2)
        top = placement.center_height + (display_height / 2)
        if bottom + _TOLERANCE < _FLOOR_CLEARANCE or (
            room.dimensions.height - top + _TOLERANCE < _CEILING_CLEARANCE
        ):
            errors.append(
                _error(
                    "PAINTING_HEIGHT_CLEARANCE",
                    f"Display vertical interval [{bottom:.6f}, {top:.6f}] violates room clearance.",
                    room,
                    placement,
                )
            )

    @staticmethod
    def _validate_door_corner(
        room: RoomPlan,
        endpoint: DoorwayEndpoint,
        doorway_width: float,
        errors: list[PlanValidationError],
    ) -> None:
        wall_length = _wall_length(room, endpoint.wall)
        left, right = _doorway_interval(room, endpoint, doorway_width)
        if left + _TOLERANCE < _CORNER_CLEARANCE or (
            wall_length - right + _TOLERANCE < _CORNER_CLEARANCE
        ):
            errors.append(
                PlanValidationError(
                    code="DOOR_CORNER_CLEARANCE",
                    message=(
                        f"Doorway interval [{left:.6f}, {right:.6f}] "
                        "violates wall corner clearance."
                    ),
                    room_id=room.id,
                )
            )

    @staticmethod
    def _validate_horizontal_layout(
        room: RoomPlan,
        placements: list[ArtworkPlacement],
        doors: list[tuple[float, float, str]],
        errors: list[PlanValidationError],
    ) -> None:
        intervals = sorted(
            [(*_painting_interval(room, placement), placement) for placement in placements],
            key=lambda value: (value[0], value[2].artwork_id),
        )
        wall_length = _wall_length(room, placements[0].wall) if placements else None
        for left, right, placement in intervals:
            if wall_length is not None and (
                left + _TOLERANCE < _CORNER_CLEARANCE
                or wall_length - right + _TOLERANCE < _CORNER_CLEARANCE
            ):
                errors.append(
                    _error(
                        "PAINTING_CORNER_CLEARANCE",
                        f"Painting interval [{left:.6f}, {right:.6f}] "
                        "violates wall corner clearance.",
                        room,
                        placement,
                    )
                )
            for door_left, door_right, connection_id in doors:
                gap = max(door_left - right, left - door_right)
                if gap + _TOLERANCE < _PAINTING_DOOR_GAP:
                    errors.append(
                        _error(
                            "PAINTING_DOOR_CLEARANCE",
                            f"Painting is {gap:.6f} m from doorway {connection_id}.",
                            room,
                            placement,
                        )
                    )

        for (_, previous_right, previous), (current_left, _, current) in pairwise(intervals):
            gap = current_left - previous_right
            if gap + _TOLERANCE < _PAINTING_GAP:
                errors.append(
                    _error(
                        "PAINTING_OVERLAP",
                        f"Painting gap from {previous.artwork_id} is {gap:.6f} m.",
                        room,
                        current,
                    )
                )


def _wall_length(room: RoomPlan, wall: Wall) -> float:
    return room.dimensions.width if wall in {"north", "south"} else room.dimensions.depth


def _painting_interval(room: RoomPlan, placement: ArtworkPlacement) -> tuple[float, float]:
    center = placement.position * _wall_length(room, placement.wall)
    half_width = placement.display_width / 2
    return center - half_width, center + half_width


def _doorway_interval(
    room: RoomPlan, endpoint: DoorwayEndpoint, doorway_width: float
) -> tuple[float, float]:
    center = endpoint.position * _wall_length(room, endpoint.wall)
    half_width = doorway_width / 2
    return center - half_width, center + half_width


def _error(
    code: PlanErrorCode,
    message: str,
    room: RoomPlan,
    placement: ArtworkPlacement,
) -> PlanValidationError:
    return PlanValidationError(
        code=code,
        message=message,
        room_id=room.id,
        artwork_id=placement.artwork_id,
    )
