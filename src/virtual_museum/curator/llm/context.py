"""Deterministic fixed-corpus context preparation."""

from virtual_museum.catalog.models import Catalog
from virtual_museum.curator.llm.errors import CurationError, CurationIssue, curation_error
from virtual_museum.curator.llm.models import (
    BaseRevisionContext,
    CurationContext,
    CuratorArtwork,
    ImmutablePolicyContext,
)
from virtual_museum.planning.models import MuseumPlan
from virtual_museum.planning.revisions.serialization import canonical_json_bytes

MAX_CONTEXT_BYTES = 131_072


def build_curation_context(
    *,
    history_id: str,
    base_plan: MuseumPlan,
    base_plan_sha256: str,
    catalog: Catalog,
    instruction: str,
) -> tuple[CurationContext, bytes]:
    """Build and size-check the exact provider context."""
    _validate_scope(history_id, base_plan)
    by_id = {artwork.id: artwork for artwork in catalog.artworks}
    issues: list[CurationIssue] = []
    projected: list[CuratorArtwork] = []
    for artwork_id in (stop.artwork_id for stop in base_plan.route):
        artwork = by_id.get(artwork_id)
        if artwork is None:
            issues.append(
                CurationIssue(
                    code="MISSING_ARTWORK",
                    entity_id=artwork_id,
                    message="Selected artwork does not exist in the pinned catalog.",
                )
            )
            continue
        review = artwork.review_markdown
        if review is None or not review.strip():
            issues.append(
                CurationIssue(
                    code="MISSING_REVIEW",
                    entity_id=artwork_id,
                    message="Selected artwork has no curatorial review.",
                )
            )
        display_images = [image for image in artwork.images if image.display_image]
        if len(display_images) != 1:
            issues.append(
                CurationIssue(
                    code="MISSING_DISPLAY_IMAGE",
                    entity_id=artwork_id,
                    message="Selected artwork must have exactly one display image.",
                )
            )
        if review is None or not review.strip() or len(display_images) != 1:
            continue
        if artwork.century is None:
            issues.append(
                CurationIssue(
                    code="MISSING_CENTURY",
                    entity_id=artwork_id,
                    message="Selected artwork has no normalized century.",
                )
            )
            continue
        projected.append(
            CuratorArtwork(
                id=artwork.id,
                title=artwork.title,
                author=artwork.author,
                century=artwork.century,
                styles=list(artwork.styles),
                deities=list(artwork.deities),
                mortals=list(artwork.mortals),
                museum=artwork.museum,
                display_aspect_ratio=display_images[0].aspect_ratio,
                review_markdown=review,
            )
        )
    if issues:
        issues.sort(key=lambda issue: (issue.entity_id or "", issue.code, issue.message))
        raise CurationError(issues)

    selected_ids = [stop.artwork_id for stop in base_plan.route]
    final_artwork_id = base_plan.request.final_artwork_id
    assert final_artwork_id is not None
    context = CurationContext(
        base_revision=BaseRevisionContext(
            version=base_plan.plan_version,
            plan_sha256=base_plan_sha256,
        ),
        candidate_version=base_plan.plan_version + 1,
        instruction=instruction,
        immutable_policy=ImmutablePolicyContext(
            artwork_ids=selected_ids,
            room_ids=[room.id for room in base_plan.rooms],
            final_artwork_id=final_artwork_id,
        ),
        base_plan=base_plan,
        artworks=projected,
    )
    content = canonical_json_bytes(context)
    if len(content) > MAX_CONTEXT_BYTES:
        raise curation_error(
            "CURATION_CONTEXT_ERROR",
            f"canonical provider context exceeds {MAX_CONTEXT_BYTES} bytes",
        )
    return context, content


def _validate_scope(history_id: str, plan: MuseumPlan) -> None:
    placements = [artwork for room in plan.rooms for artwork in room.artworks]
    selected_ids = [placement.artwork_id for placement in placements]
    if (
        history_id != "nymphs"
        or plan.schema_version != "1.0"
        or len(plan.rooms) != 2
        or len(placements) != 8
        or len(set(selected_ids)) != 8
        or plan.request.century != "XIX"
        or plan.request.room_count != 2
        or plan.request.artwork_count != 8
        or plan.request.final_artwork_id is None
    ):
        raise curation_error(
            "CURATION_SCOPE_ERROR",
            "history is outside the fixed two-room, eight-work nymph revision scope",
        )
