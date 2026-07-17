"""Pure stable-identity semantic diffs for MuseumPlan revisions."""

from collections.abc import Iterable
from typing import cast

from virtual_museum.planning.models import MuseumPlan
from virtual_museum.planning.revisions.models import (
    CATEGORY_ORDER,
    ChangeCategory,
    ChangeKind,
    DiffSummary,
    JsonValue,
    PlanChange,
    PlanDiff,
    RevisionIdentity,
)

_PLAN_FIELDS = ("title", "thesis", "entrance_room_id")
_REQUEST_FIELDS = (
    "prompt",
    "century",
    "artwork_count",
    "room_count",
    "required_artwork_ids",
    "excluded_artwork_ids",
    "final_artwork_id",
)
_ROOM_FIELDS = (
    "title",
    "dimensions.width",
    "dimensions.depth",
    "dimensions.height",
    "atmosphere.mood",
    "atmosphere.ambient_brightness",
    "atmosphere.light_temperature",
)
_ARTWORK_FIELDS = (
    "room_id",
    "wall",
    "position",
    "display_width",
    "center_height",
    "lighting",
    "show_label",
    "focal_point",
)
_CONNECTION_FIELDS = (
    "from.room_id",
    "from.wall",
    "from.position",
    "to.room_id",
    "to.wall",
    "to.position",
    "doorway_width",
)
_ROUTE_FIELDS = ("room_id", "order")
_FIELD_ORDER = {
    "plan": (*_PLAN_FIELDS, "rooms.order"),
    "request": _REQUEST_FIELDS,
    "room": ("entity", *_ROOM_FIELDS),
    "artwork": ("entity", *_ARTWORK_FIELDS),
    "connection": ("entity", *_CONNECTION_FIELDS),
    "route": ("entity", *_ROUTE_FIELDS),
}
_KIND_ORDER = {"remove": 0, "add": 1, "move": 2, "reorder": 3, "replace": 4}


def create_plan_diff(
    before: MuseumPlan,
    after: MuseumPlan,
    *,
    history_id: str,
    before_sha256: str,
    after_sha256: str,
) -> PlanDiff:
    """Compare two validated plans without reading files or catalog metadata."""
    changes: list[PlanChange] = []
    _compare_plan(before, after, changes)
    _compare_request(before, after, changes)
    _compare_entities(_rooms(before), _rooms(after), "room", _ROOM_FIELDS, changes)
    _compare_entities(
        _artworks(before),
        _artworks(after),
        "artwork",
        _ARTWORK_FIELDS,
        changes,
        move_fields={"room_id", "wall", "position"},
    )
    _compare_entities(
        _connections(before),
        _connections(after),
        "connection",
        _CONNECTION_FIELDS,
        changes,
    )
    _compare_entities(
        _route(before),
        _route(after),
        "route",
        _ROUTE_FIELDS,
        changes,
        move_fields={"room_id"},
        reorder_fields={"order"},
    )
    changes.sort(key=change_sort_key)
    counts = {category: 0 for category in CATEGORY_ORDER}
    for change in changes:
        counts[change.category] += 1
    return PlanDiff(
        history_id=history_id,
        from_revision=RevisionIdentity(
            version=before.plan_version,
            plan_sha256=before_sha256,
        ),
        to_revision=RevisionIdentity(
            version=after.plan_version,
            plan_sha256=after_sha256,
        ),
        summary=DiffSummary(total=len(changes), **counts),
        changes=changes,
    )


def change_sort_key(change: PlanChange) -> tuple[int, str, int, int]:
    """Return the published canonical ordering key for one change."""
    fields = _FIELD_ORDER[change.category]
    try:
        field_index = fields.index(change.field)
    except ValueError:
        field_index = len(fields)
    return (
        CATEGORY_ORDER.index(change.category),
        change.entity_id,
        field_index,
        _KIND_ORDER[change.kind],
    )


def semantic_changes(before: MuseumPlan, after: MuseumPlan) -> bool:
    """Return whether plans differ beyond revision metadata/non-semantic ordering."""
    placeholder = "0" * 64
    return bool(
        create_plan_diff(
            before,
            after,
            history_id="semantic-check",
            before_sha256=placeholder,
            after_sha256=placeholder,
        ).changes
    )


def _compare_plan(before: MuseumPlan, after: MuseumPlan, changes: list[PlanChange]) -> None:
    before_values = before.model_dump(mode="json")
    after_values = after.model_dump(mode="json")
    for field in _PLAN_FIELDS:
        _append_value_change(
            changes, "plan", "museum", field, before_values[field], after_values[field]
        )
    before_order = [room.id for room in before.rooms]
    after_order = [room.id for room in after.rooms]
    if before_order != after_order:
        changes.append(
            PlanChange(
                category="plan",
                kind="reorder",
                entity_id="museum",
                field="rooms.order",
                before=cast(JsonValue, before_order),
                after=cast(JsonValue, after_order),
            )
        )


def _compare_request(before: MuseumPlan, after: MuseumPlan, changes: list[PlanChange]) -> None:
    before_values = before.request.model_dump(mode="json")
    after_values = after.request.model_dump(mode="json")
    for field in _REQUEST_FIELDS:
        left = before_values[field]
        right = after_values[field]
        if field in {"required_artwork_ids", "excluded_artwork_ids"}:
            left = sorted(cast(list[str], left))
            right = sorted(cast(list[str], right))
        _append_value_change(changes, "request", "request", field, left, right)


def _compare_entities(
    before: dict[str, dict[str, JsonValue]],
    after: dict[str, dict[str, JsonValue]],
    category: ChangeCategory,
    fields: Iterable[str],
    changes: list[PlanChange],
    *,
    move_fields: set[str] | None = None,
    reorder_fields: set[str] | None = None,
) -> None:
    for entity_id in sorted(set(before) | set(after)):
        left = before.get(entity_id)
        right = after.get(entity_id)
        if left is None:
            changes.append(
                PlanChange(
                    category=category,
                    kind="add",
                    entity_id=entity_id,
                    field="entity",
                    before=None,
                    after=right,
                )
            )
            continue
        if right is None:
            changes.append(
                PlanChange(
                    category=category,
                    kind="remove",
                    entity_id=entity_id,
                    field="entity",
                    before=left,
                    after=None,
                )
            )
            continue
        for field in fields:
            left_value = left[field]
            right_value = right[field]
            if left_value == right_value:
                continue
            kind: ChangeKind = "replace"
            if move_fields is not None and field in move_fields:
                kind = "move"
            elif reorder_fields is not None and field in reorder_fields:
                kind = "reorder"
            changes.append(
                PlanChange(
                    category=category,
                    kind=kind,
                    entity_id=entity_id,
                    field=field,
                    before=left_value,
                    after=right_value,
                )
            )


def _append_value_change(
    changes: list[PlanChange],
    category: ChangeCategory,
    entity_id: str,
    field: str,
    before: object,
    after: object,
) -> None:
    if before == after:
        return
    changes.append(
        PlanChange(
            category=category,
            kind="replace",
            entity_id=entity_id,
            field=field,
            before=cast(JsonValue, before),
            after=cast(JsonValue, after),
        )
    )


def _rooms(plan: MuseumPlan) -> dict[str, dict[str, JsonValue]]:
    result: dict[str, dict[str, JsonValue]] = {}
    for room in plan.rooms:
        result[room.id] = {
            "title": room.title,
            "dimensions.width": room.dimensions.width,
            "dimensions.depth": room.dimensions.depth,
            "dimensions.height": room.dimensions.height,
            "atmosphere.mood": room.atmosphere.mood,
            "atmosphere.ambient_brightness": room.atmosphere.ambient_brightness,
            "atmosphere.light_temperature": room.atmosphere.light_temperature,
        }
    return result


def _artworks(plan: MuseumPlan) -> dict[str, dict[str, JsonValue]]:
    result: dict[str, dict[str, JsonValue]] = {}
    for room in plan.rooms:
        for artwork in room.artworks:
            result[artwork.artwork_id] = {
                "room_id": room.id,
                "wall": artwork.wall,
                "position": artwork.position,
                "display_width": artwork.display_width,
                "center_height": artwork.center_height,
                "lighting": artwork.lighting,
                "show_label": artwork.show_label,
                "focal_point": artwork.focal_point,
            }
    return result


def _connections(plan: MuseumPlan) -> dict[str, dict[str, JsonValue]]:
    return {
        connection.id: {
            "from.room_id": connection.from_endpoint.room_id,
            "from.wall": connection.from_endpoint.wall,
            "from.position": connection.from_endpoint.position,
            "to.room_id": connection.to_endpoint.room_id,
            "to.wall": connection.to_endpoint.wall,
            "to.position": connection.to_endpoint.position,
            "doorway_width": connection.doorway_width,
        }
        for connection in plan.connections
    }


def _route(plan: MuseumPlan) -> dict[str, dict[str, JsonValue]]:
    return {
        stop.artwork_id: {"room_id": stop.room_id, "order": index}
        for index, stop in enumerate(plan.route, start=1)
    }
