"""Shared builders for plan revision tests."""

from pathlib import Path

from virtual_museum.planning.models import MuseumPlan
from virtual_museum.planning.revisions.serialization import canonical_json_bytes

from .plan_fixture import build_catalog, build_two_room_plan


def write_revision_inputs(root: Path) -> tuple[Path, Path, MuseumPlan]:
    """Write one valid initial plan and its matching catalog."""
    plan = build_two_room_plan()
    plan_path = root / "museum-plan.v1.json"
    catalog_path = root / "catalog.json"
    plan_path.write_bytes(canonical_json_bytes(plan))
    catalog_path.write_bytes(canonical_json_bytes(build_catalog()))
    return plan_path, catalog_path, plan


def revised_plan(plan: MuseumPlan, *, thesis: str = "A revised connected route.") -> MuseumPlan:
    """Create a valid semantic version-2 candidate."""
    payload = plan.model_dump(mode="json")
    payload["plan_version"] = 2
    payload["thesis"] = thesis
    payload["rooms"][0]["title"] = "Reframed room one"
    payload["rooms"][0]["artworks"][0]["position"] = 0.3
    return MuseumPlan.model_validate(payload)


def metadata_only_revision(plan: MuseumPlan) -> MuseumPlan:
    """Create version 2 without a semantic change."""
    payload = plan.model_dump(mode="json")
    payload["plan_version"] = 2
    payload["request"]["required_artwork_ids"] = list(
        reversed(payload["request"]["required_artwork_ids"])
    )
    return MuseumPlan.model_validate(payload)
