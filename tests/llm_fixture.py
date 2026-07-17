"""Shared fixtures for provider-neutral LLM curation tests."""

from pathlib import Path

from virtual_museum.curator.llm.errors import CurationError
from virtual_museum.curator.llm.models import (
    CompletionRequest,
    CompletionResponse,
    TokenUsage,
)
from virtual_museum.curator.nymphs import NymphExhibitionCurator
from virtual_museum.planning.models import MuseumPlan
from virtual_museum.planning.revisions.serialization import canonical_json_bytes
from virtual_museum.planning.revisions.service import initialize_history

from .nymph_fixture import build_nymph_catalog, build_nymph_request

INSTRUCTION = "Intensifica el contraste entre deseo y agencia colectiva."


class FakeCompletionProvider:
    """Return queued completions and retain exact requests."""

    def __init__(self, *responses: CompletionResponse | CurationError) -> None:
        self.responses = list(responses)
        self.requests: list[CompletionRequest] = []

    def complete(self, request: CompletionRequest) -> CompletionResponse:
        self.requests.append(request)
        response = self.responses.pop(0)
        if isinstance(response, CurationError):
            raise response
        return response


def write_nymph_history(root: Path) -> tuple[Path, Path, MuseumPlan]:
    """Create one verified fixed-corpus nymph history and catalog."""
    catalog = build_nymph_catalog()
    plan = NymphExhibitionCurator().create_plan(build_nymph_request(), catalog.artworks)
    plan_path = root / "museum-plan.v1.json"
    catalog_path = root / "catalog.json"
    history_path = root / "history"
    plan_path.write_bytes(canonical_json_bytes(plan))
    catalog_path.write_bytes(canonical_json_bytes(catalog))
    initialize_history(history_path, "nymphs", plan_path, catalog_path)
    return history_path, catalog_path, plan


def candidate_plan(base: MuseumPlan, *, instruction: str = INSTRUCTION) -> MuseumPlan:
    """Create one valid substantive next-version response."""
    payload = base.model_dump(mode="json")
    payload["plan_version"] = base.plan_version + 1
    payload["request"]["prompt"] = instruction
    payload["thesis"] = "Una nueva lectura del deseo y la agencia colectiva."
    payload["rooms"][1]["atmosphere"]["mood"] = "dramatic"
    return MuseumPlan.model_validate(payload, strict=True)


def instruction_only_plan(base: MuseumPlan, *, instruction: str = INSTRUCTION) -> MuseumPlan:
    """Create a next-version plan with no substantive curatorial change."""
    payload = base.model_dump(mode="json")
    payload["plan_version"] = base.plan_version + 1
    payload["request"]["prompt"] = instruction
    return MuseumPlan.model_validate(payload, strict=True)


def completion(plan: MuseumPlan, *, model: str = "fake/model") -> CompletionResponse:
    """Serialize one plan as a provider response."""
    return CompletionResponse(
        content=canonical_json_bytes(plan).decode("utf-8"),
        returned_model=model,
        usage=TokenUsage(prompt_tokens=100, completion_tokens=50, total_tokens=150),
    )
