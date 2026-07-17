"""Contract, context and policy tests for spec 009."""

import json

import pytest
from pydantic import ValidationError

from virtual_museum.curator.llm.context import build_curation_context
from virtual_museum.curator.llm.errors import CurationError
from virtual_museum.curator.llm.models import (
    CompletionRequest,
    TokenUsage,
    normalize_instruction,
)
from virtual_museum.curator.llm.policy import normalize_candidate, policy_issues
from virtual_museum.curator.llm.prompt import build_initial_messages
from virtual_museum.curator.nymphs import NymphExhibitionCurator
from virtual_museum.planning.revisions.serialization import sha256_bytes

from .llm_fixture import INSTRUCTION, candidate_plan
from .nymph_fixture import build_nymph_catalog, build_nymph_request


def test_instruction_normalization_and_boundaries() -> None:
    assert normalize_instruction("  línea uno\r\nlínea dos  ") == "línea uno\nlínea dos"
    assert normalize_instruction("x" * 4000) == "x" * 4000
    for invalid in ("  ", "bad\x00value", "bad\u200bvalue", "x" * 4001):
        with pytest.raises(ValueError):
            normalize_instruction(invalid)


def test_provider_contracts_are_strict_and_usage_is_coherent() -> None:
    with pytest.raises(ValidationError, match="valid integer"):
        CompletionRequest.model_validate(
            {
                "model": "fake/model",
                "messages": [
                    {"role": "system", "content": "system"},
                    {"role": "user", "content": "user"},
                ],
                "response_schema": {},
                "timeout_seconds": "120",
                "max_output_tokens": 8000,
            }
        )
    with pytest.raises(ValidationError, match="total_tokens"):
        TokenUsage(prompt_tokens=2, completion_tokens=3, total_tokens=6)


def test_context_contains_only_route_ordered_allowed_projection() -> None:
    catalog = build_nymph_catalog()
    base = NymphExhibitionCurator().create_plan(build_nymph_request(), catalog.artworks)

    context, content = build_curation_context(
        history_id="nymphs",
        base_plan=base,
        base_plan_sha256="1" * 64,
        catalog=catalog,
        instruction=INSTRUCTION,
    )
    payload = json.loads(content)

    assert [artwork.id for artwork in context.artworks] == [stop.artwork_id for stop in base.route]
    assert set(payload["artworks"][0]) == {
        "id",
        "title",
        "author",
        "century",
        "styles",
        "deities",
        "mortals",
        "museum",
        "display_aspect_ratio",
        "review_markdown",
    }
    assert "source_path" not in content.decode()
    assert "source_page" not in content.decode()
    messages = build_initial_messages(context, content)
    assert messages[1].content.encode() == content
    assert sha256_bytes(content) == sha256_bytes(content)


def test_context_reports_missing_review_before_provider_use() -> None:
    catalog = build_nymph_catalog()
    artworks = list(catalog.artworks)
    artworks[0] = artworks[0].model_copy(update={"review_markdown": "  "})
    invalid_catalog = catalog.model_copy(update={"artworks": artworks})
    base = NymphExhibitionCurator().create_plan(build_nymph_request(), catalog.artworks)

    with pytest.raises(CurationError, match="MISSING_REVIEW"):
        build_curation_context(
            history_id="nymphs",
            base_plan=base,
            base_plan_sha256="1" * 64,
            catalog=invalid_catalog,
            instruction=INSTRUCTION,
        )


def test_policy_rejects_immutable_fields_and_normalizes_placement_order() -> None:
    catalog = build_nymph_catalog()
    base = NymphExhibitionCurator().create_plan(build_nymph_request(), catalog.artworks)
    candidate = candidate_plan(base)
    payload = candidate.model_dump(mode="json")
    payload["rooms"][0]["dimensions"]["width"] = 12.0
    changed = type(base).model_validate(payload, strict=True)

    assert [issue.code for issue in policy_issues(base, changed, instruction=INSTRUCTION)] == [
        "ROOM_DIMENSIONS_CHANGED"
    ]

    reordered_payload = candidate.model_dump(mode="json")
    reordered_payload["request"]["required_artwork_ids"].reverse()
    reordered_payload["rooms"][0]["artworks"].reverse()
    reordered = type(base).model_validate(reordered_payload, strict=True)
    assert policy_issues(base, reordered, instruction=INSTRUCTION) == []
    normalized = normalize_candidate(base, reordered)
    assert normalized.request.required_artwork_ids == base.request.required_artwork_ids
    assert [item.artwork_id for item in normalized.rooms[0].artworks] == [
        stop.artwork_id for stop in normalized.route[:4]
    ]
