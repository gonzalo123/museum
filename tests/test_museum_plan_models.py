"""Intrinsic validation tests for the MuseumPlan contract."""

from typing import Any

import pytest
from pydantic import ValidationError

from virtual_museum.planning.models import ExhibitionRequest, MuseumPlan, RoomDimensions

from .plan_fixture import ARTWORK_A, ARTWORK_B, build_one_room_plan, build_two_room_plan


def _validate_modified(plan: MuseumPlan, modifier: Any) -> MuseumPlan:
    payload = plan.model_dump(mode="json")
    modifier(payload)
    return MuseumPlan.model_validate(payload)


def test_plan_round_trips_without_information_loss() -> None:
    plan = build_two_room_plan()

    assert MuseumPlan.model_validate_json(plan.model_dump_json()) == plan


def test_plan_rejects_unknown_fields_and_schema_versions() -> None:
    payload = build_one_room_plan().model_dump(mode="json")
    payload["unexpected"] = True
    with pytest.raises(ValidationError):
        MuseumPlan.model_validate(payload)

    payload.pop("unexpected")
    payload["schema_version"] = "2.0"
    with pytest.raises(ValidationError):
        MuseumPlan.model_validate(payload)


@pytest.mark.parametrize(
    ("field", "invalid"),
    [("width", 5.99), ("width", 30.01), ("depth", 5.99), ("height", 2.99), ("height", 8.01)],
)
def test_room_dimension_bounds(field: str, invalid: float) -> None:
    values = {"width": 8.0, "depth": 8.0, "height": 4.0}
    values[field] = invalid
    with pytest.raises(ValidationError):
        RoomDimensions.model_validate(values)


def test_room_dimension_minimum_and_maximum_are_allowed() -> None:
    assert RoomDimensions(width=6, depth=6, height=3)
    assert RoomDimensions(width=30, depth=30, height=8)


@pytest.mark.parametrize(
    ("path", "invalid"),
    [
        (("rooms", 0, "id"), "Invalid Room"),
        (("rooms", 0, "artworks", 0, "artwork_id"), "not-an-id"),
        (("rooms", 0, "artworks", 0, "wall"), "ceiling"),
        (("rooms", 0, "atmosphere", "mood"), "mysterious"),
    ],
)
def test_malformed_slugs_ids_and_enums_are_rejected(
    path: tuple[str | int, ...], invalid: str
) -> None:
    payload = build_one_room_plan().model_dump(mode="json")
    target: Any = payload
    for part in path[:-1]:
        target = target[part]
    target[path[-1]] = invalid

    with pytest.raises(ValidationError):
        MuseumPlan.model_validate(payload)


def test_request_defaults_are_isolated_and_final_artwork_becomes_required() -> None:
    first = ExhibitionRequest(
        prompt="First", artwork_count=1, room_count=1, final_artwork_id=ARTWORK_A
    )
    second = ExhibitionRequest(prompt="Second", artwork_count=1, room_count=1)

    assert first.required_artwork_ids == [ARTWORK_A]
    assert second.required_artwork_ids == []


def test_request_rejects_overlapping_required_and_excluded_ids() -> None:
    with pytest.raises(ValidationError, match="disjoint"):
        ExhibitionRequest(
            prompt="Invalid",
            artwork_count=1,
            room_count=1,
            required_artwork_ids=[ARTWORK_A],
            excluded_artwork_ids=[ARTWORK_A],
        )


def test_duplicate_room_and_placement_ids_are_rejected() -> None:
    plan = build_two_room_plan()

    def duplicate(payload: dict[str, Any]) -> None:
        payload["rooms"][1]["id"] = "room-one"
        payload["rooms"][1]["artworks"][0]["artwork_id"] = ARTWORK_A

    with pytest.raises(ValidationError, match="room IDs must be unique"):
        _validate_modified(plan, duplicate)


def test_invalid_connection_identity_and_topology_are_rejected() -> None:
    plan = build_two_room_plan()

    def self_connection(payload: dict[str, Any]) -> None:
        payload["connections"][0]["to_endpoint"]["room_id"] = "room-one"

    with pytest.raises(ValidationError, match="cannot link a room to itself"):
        _validate_modified(plan, self_connection)


@pytest.mark.parametrize(("same_id", "message"), [(True, "connection IDs"), (False, "pairs")])
def test_duplicate_connections_are_rejected(same_id: bool, message: str) -> None:
    plan = build_two_room_plan()

    def duplicate(payload: dict[str, Any]) -> None:
        connection = dict(payload["connections"][0])
        if not same_id:
            connection["id"] = "duplicate-pair"
        payload["connections"].append(connection)

    with pytest.raises(ValidationError, match=message):
        _validate_modified(plan, duplicate)


def test_unknown_rooms_in_connections_and_routes_are_rejected() -> None:
    plan = build_two_room_plan()

    def unknown_connection(payload: dict[str, Any]) -> None:
        payload["connections"][0]["to_endpoint"]["room_id"] = "missing-room"

    with pytest.raises(ValidationError, match="unknown room"):
        _validate_modified(plan, unknown_connection)

    def unknown_route(payload: dict[str, Any]) -> None:
        payload["route"][1]["room_id"] = "missing-room"

    with pytest.raises(ValidationError, match="route references unknown room"):
        _validate_modified(plan, unknown_route)


@pytest.mark.parametrize("failure", ["skip", "duplicate", "wrong-room", "unconnected", "reenter"])
def test_invalid_routes_are_rejected(failure: str) -> None:
    plan = build_two_room_plan()

    def modify(payload: dict[str, Any]) -> None:
        if failure == "skip":
            payload["route"] = payload["route"][:1]
        elif failure == "duplicate":
            payload["route"][1]["artwork_id"] = ARTWORK_A
        elif failure == "wrong-room":
            payload["route"][0]["room_id"] = "room-two"
        elif failure == "unconnected":
            payload["connections"] = []
        else:
            payload["request"]["artwork_count"] = 3
            payload["rooms"][0]["artworks"].append(
                {
                    "artwork_id": "c" * 32,
                    "wall": "south",
                    "position": 0.5,
                    "display_width": 1,
                    "center_height": 1.55,
                    "lighting": "standard",
                    "show_label": True,
                    "focal_point": False,
                }
            )
            payload["route"].append({"room_id": "room-one", "artwork_id": "c" * 32})

    with pytest.raises(ValidationError):
        _validate_modified(plan, modify)


def test_request_counts_required_excluded_and_final_are_enforced() -> None:
    plan = build_two_room_plan()

    def invalid_request(payload: dict[str, Any]) -> None:
        payload["request"]["artwork_count"] = 3
        payload["request"]["excluded_artwork_ids"] = [ARTWORK_A]
        payload["request"]["final_artwork_id"] = ARTWORK_A

    with pytest.raises(ValidationError):
        _validate_modified(plan, invalid_request)


def test_one_room_has_no_connection_and_two_rooms_require_one() -> None:
    assert build_one_room_plan().connections == []

    def remove_connection(payload: dict[str, Any]) -> None:
        payload["connections"] = []

    with pytest.raises(ValidationError, match="requires 1 connection"):
        _validate_modified(build_two_room_plan(), remove_connection)


def test_unknown_entrance_room_is_rejected() -> None:
    def change_entrance(payload: dict[str, Any]) -> None:
        payload["entrance_room_id"] = "missing-room"

    with pytest.raises(ValidationError, match="entrance_room_id"):
        _validate_modified(build_one_room_plan(), change_entrance)


def test_final_route_artwork_must_match_request() -> None:
    def change_final(payload: dict[str, Any]) -> None:
        payload["request"]["final_artwork_id"] = ARTWORK_B
        payload["request"]["required_artwork_ids"] = []

    with pytest.raises(ValidationError):
        _validate_modified(build_one_room_plan(), change_final)
