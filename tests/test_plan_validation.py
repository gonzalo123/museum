"""Catalog-aware geometry validation tests for MuseumPlan."""

from typing import Any

import pytest

from virtual_museum.catalog.models import Artwork, ArtworkImage, Catalog
from virtual_museum.planning.models import MuseumPlan
from virtual_museum.planning.validation import PlanValidator

from .plan_fixture import (
    ARTWORK_A,
    ARTWORK_B,
    build_artwork,
    build_catalog,
    build_one_room_plan,
    build_two_room_plan,
)


def _codes(plan: MuseumPlan, catalog: Catalog) -> list[str]:
    return [error.code for error in PlanValidator().validate(plan, catalog).errors]


def _modified_plan(plan: MuseumPlan, modifier: Any) -> MuseumPlan:
    payload = plan.model_dump(mode="json")
    modifier(payload)
    return MuseumPlan.model_validate(payload)


def test_valid_one_and_two_room_plans_pass() -> None:
    assert PlanValidator().validate(build_one_room_plan(), build_catalog()).valid
    assert PlanValidator().validate(build_two_room_plan(), build_catalog()).valid


def test_unknown_artwork_wrong_century_and_missing_image_are_reported() -> None:
    plan = build_one_room_plan()
    assert _codes(plan, build_catalog(build_artwork(ARTWORK_B))) == ["UNKNOWN_ARTWORK"]
    assert _codes(plan, build_catalog(build_artwork(ARTWORK_A, century="XX"))) == ["WRONG_CENTURY"]
    assert _codes(plan, build_catalog(build_artwork(ARTWORK_A, display_image=False))) == [
        "MISSING_DISPLAY_IMAGE"
    ]


def test_ambiguous_display_image_is_reported_for_untrusted_constructed_catalog() -> None:
    image = ArtworkImage(
        source_path="Cuadros/a.png",
        width=100,
        height=100,
        aspect_ratio=1,
        mean_luminance=100,
        display_image=True,
    )
    artwork = Artwork.model_construct(
        id=ARTWORK_A,
        title="Untrusted",
        century="XIX",
        images=[image, image],
        source_page="Cuadros/a.md",
    )
    catalog = Catalog.model_construct(
        schema_version="1.0",
        source=build_catalog().source,
        artworks=[artwork],
    )

    assert _codes(build_one_room_plan(), catalog) == ["MISSING_DISPLAY_IMAGE"]


@pytest.mark.parametrize("wall", ["north", "east", "south", "west"])
@pytest.mark.parametrize(
    ("offset", "valid"),
    [(-0.000002, False), (0.0, True), (0.000002, True)],
)
def test_painting_corner_clearance_boundary(wall: str, offset: float, valid: bool) -> None:
    wall_length = 10 if wall in {"north", "south"} else 8
    center = 1.0 + offset
    plan = build_one_room_plan(wall=wall, position=center / wall_length, width=10, depth=8)

    assert ("PAINTING_CORNER_CLEARANCE" not in _codes(plan, build_catalog())) is valid


@pytest.mark.parametrize(
    ("offset", "valid"),
    [(-0.000002, False), (0.0, True), (0.000002, True)],
)
def test_inter_painting_gap_boundary(offset: float, valid: bool) -> None:
    plan = _one_room_two_paintings(second_center=3.35 + offset)

    assert ("PAINTING_OVERLAP" not in _codes(plan, build_catalog())) is valid


@pytest.mark.parametrize(
    ("offset", "valid"),
    [(-0.000002, False), (0.0, True), (0.000002, True)],
)
def test_painting_door_gap_boundary(offset: float, valid: bool) -> None:
    plan = _painting_and_door_plan(door_center=3.75 + offset)

    assert ("PAINTING_DOOR_CLEARANCE" not in _codes(plan, build_catalog())) is valid


@pytest.mark.parametrize(
    ("offset", "valid"),
    [(-0.000002, False), (0.0, True), (0.000002, True)],
)
def test_door_corner_clearance_boundary(offset: float, valid: bool) -> None:
    plan = build_two_room_plan()

    def move_door(payload: dict[str, Any]) -> None:
        payload["connections"][0]["from_endpoint"]["position"] = (1.25 + offset) / 8

    plan = _modified_plan(plan, move_door)
    assert ("DOOR_CORNER_CLEARANCE" not in _codes(plan, build_catalog())) is valid


@pytest.mark.parametrize(
    ("center_height", "valid"),
    [(1.249998, False), (1.25, True), (1.250002, True)],
)
def test_floor_clearance_uses_catalog_aspect_ratio(center_height: float, valid: bool) -> None:
    plan = build_one_room_plan(center_height=center_height)
    catalog = build_catalog(build_artwork(ARTWORK_A, aspect_ratio=0.5))

    assert ("PAINTING_HEIGHT_CLEARANCE" not in _codes(plan, catalog)) is valid


@pytest.mark.parametrize(
    ("center_height", "valid"),
    [(2.000002, False), (2.0, True), (1.999998, True)],
)
def test_ceiling_clearance_uses_catalog_aspect_ratio(center_height: float, valid: bool) -> None:
    plan = build_one_room_plan(center_height=center_height, height=3)

    assert ("PAINTING_HEIGHT_CLEARANCE" not in _codes(plan, build_catalog())) is valid


def test_multiple_errors_are_complete_and_deterministically_sorted() -> None:
    report = PlanValidator().validate(build_two_room_plan(), build_catalog(build_artwork("c" * 32)))
    keys = [
        (error.room_id or "", error.artwork_id or "", error.code, error.message)
        for error in report.errors
    ]

    assert len(report.errors) == 2
    assert keys == sorted(keys)


def _one_room_two_paintings(second_center: float) -> MuseumPlan:
    base = build_one_room_plan(position=2 / 8)

    def add_second(payload: dict[str, Any]) -> None:
        payload["request"]["artwork_count"] = 2
        payload["request"]["final_artwork_id"] = ARTWORK_B
        payload["request"]["required_artwork_ids"] = [ARTWORK_A, ARTWORK_B]
        second = dict(payload["rooms"][0]["artworks"][0])
        second["artwork_id"] = ARTWORK_B
        second["position"] = second_center / 8
        payload["rooms"][0]["artworks"].append(second)
        payload["route"].append({"room_id": "room-one", "artwork_id": ARTWORK_B})

    return _modified_plan(base, add_second)


def _painting_and_door_plan(door_center: float) -> MuseumPlan:
    base = build_two_room_plan()

    def align(payload: dict[str, Any]) -> None:
        payload["rooms"][0]["artworks"][0]["wall"] = "east"
        payload["rooms"][0]["artworks"][0]["position"] = 2 / 8
        payload["connections"][0]["from_endpoint"]["position"] = door_center / 8

    return _modified_plan(base, align)
