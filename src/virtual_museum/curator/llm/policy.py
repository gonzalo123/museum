"""Fixed-corpus policy for nymph plan revisions."""

from virtual_museum.curator.llm.errors import CurationIssue
from virtual_museum.planning.models import MuseumPlan


def policy_issues(
    base: MuseumPlan,
    candidate: MuseumPlan,
    *,
    instruction: str,
) -> list[CurationIssue]:
    """Return deterministic violations of immutable revision fields."""
    issues: list[CurationIssue] = []
    expected_version = base.plan_version + 1
    if candidate.plan_version != expected_version:
        issues.append(
            _issue("PLAN_VERSION_CHANGED", "plan_version", "candidate version is not next")
        )
    if candidate.request.prompt != instruction:
        issues.append(
            _issue("INSTRUCTION_NOT_PRESERVED", "request.prompt", "prompt must equal instruction")
        )

    request_fields = (
        "century",
        "artwork_count",
        "room_count",
        "final_artwork_id",
    )
    for field in request_fields:
        if getattr(candidate.request, field) != getattr(base.request, field):
            issues.append(
                _issue(
                    "REQUEST_CONSTRAINT_CHANGED",
                    f"request.{field}",
                    "request constraint is immutable",
                )
            )
    if set(candidate.request.required_artwork_ids) != set(base.request.required_artwork_ids):
        issues.append(
            _issue(
                "REQUEST_CONSTRAINT_CHANGED",
                "request.required_artwork_ids",
                "required artwork set is immutable",
            )
        )
    if set(candidate.request.excluded_artwork_ids) != set(base.request.excluded_artwork_ids):
        issues.append(
            _issue(
                "REQUEST_CONSTRAINT_CHANGED",
                "request.excluded_artwork_ids",
                "excluded artwork set is immutable",
            )
        )
    if candidate.entrance_room_id != base.entrance_room_id:
        issues.append(_issue("ENTRANCE_CHANGED", "entrance_room_id", "entrance is immutable"))

    base_room_ids = [room.id for room in base.rooms]
    candidate_room_ids = [room.id for room in candidate.rooms]
    if candidate_room_ids != base_room_ids:
        issues.append(_issue("ROOM_IDENTITY_CHANGED", "rooms", "room IDs and order are immutable"))
    else:
        base_rooms = {room.id: room for room in base.rooms}
        for room in candidate.rooms:
            if room.dimensions != base_rooms[room.id].dimensions:
                issues.append(
                    _issue(
                        "ROOM_DIMENSIONS_CHANGED",
                        f"rooms.{room.id}.dimensions",
                        "room dimensions are immutable",
                        room.id,
                    )
                )
    if candidate.connections != base.connections:
        issues.append(_issue("CONNECTIONS_CHANGED", "connections", "connection graph is immutable"))

    base_artworks = {placement.artwork_id for room in base.rooms for placement in room.artworks}
    candidate_artworks = {
        placement.artwork_id for room in candidate.rooms for placement in room.artworks
    }
    if candidate_artworks != base_artworks:
        issues.append(
            _issue(
                "ARTWORK_SELECTION_CHANGED",
                "rooms.artworks",
                "selected artwork set is immutable",
            )
        )
    issues.sort(key=lambda issue: (issue.location or "", issue.entity_id or "", issue.code))
    return issues


def normalize_candidate(base: MuseumPlan, candidate: MuseumPlan) -> MuseumPlan:
    """Normalize only arrays whose order is explicitly non-semantic."""
    payload = candidate.model_dump(mode="json")
    payload["request"]["required_artwork_ids"] = list(base.request.required_artwork_ids)
    payload["request"]["excluded_artwork_ids"] = list(base.request.excluded_artwork_ids)
    route_order = {stop.artwork_id: index for index, stop in enumerate(candidate.route)}
    for room in payload["rooms"]:
        room["artworks"].sort(key=lambda placement: route_order[placement["artwork_id"]])
    return MuseumPlan.model_validate(payload, strict=True)


def _issue(
    code: str,
    location: str,
    message: str,
    entity_id: str | None = None,
) -> CurationIssue:
    return CurationIssue(
        code=code,
        location=location,
        message=message,
        entity_id=entity_id,
    )
