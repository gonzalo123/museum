"""Application service for validated, atomic museum plan generation."""

from pathlib import Path

from virtual_museum.catalog.json_io import write_json_atomic
from virtual_museum.catalog.models import Catalog
from virtual_museum.curator.interface import Curator
from virtual_museum.curator.nymphs import (
    CANONICAL_REQUEST,
    OCEANIDS,
    ROUTE_ARTWORK_IDS,
    NymphExhibitionCurator,
)
from virtual_museum.planning.models import ExhibitionRequest, MuseumPlan
from virtual_museum.planning.validation import PlanValidationError, PlanValidator

DEFAULT_PLAN_PATH = Path("output/museum-plan.v1.json")


class PlanGenerationError(ValueError):
    """Contextual validation errors that prevent plan persistence."""

    def __init__(self, errors: list[PlanValidationError]) -> None:
        self.errors = tuple(errors)
        super().__init__("; ".join(_format_validation_error(error) for error in self.errors))


def generate_nymph_exhibition(
    catalog: Catalog,
    *,
    prompt: str = CANONICAL_REQUEST,
    output_path: Path = DEFAULT_PLAN_PATH,
    dry_run: bool = False,
    curator: Curator | None = None,
) -> MuseumPlan:
    """Construct, fully validate and optionally persist the nymph exhibition."""
    request = ExhibitionRequest(
        prompt=prompt,
        century="XIX",
        artwork_count=8,
        room_count=2,
        required_artwork_ids=list(ROUTE_ARTWORK_IDS),
        final_artwork_id=OCEANIDS,
    )
    plan = (curator or NymphExhibitionCurator()).create_plan(request, catalog.artworks)
    report = PlanValidator().validate(plan, catalog)
    if not report.valid:
        raise PlanGenerationError(report.errors)
    if not dry_run:
        write_json_atomic(plan, output_path)
    return plan


def _format_validation_error(error: PlanValidationError) -> str:
    context = " ".join(
        part
        for part in (
            f"room={error.room_id}" if error.room_id else "",
            f"artwork={error.artwork_id}" if error.artwork_id else "",
        )
        if part
    )
    suffix = f" [{context}]" if context else ""
    return f"{error.code}{suffix}: {error.message}"
