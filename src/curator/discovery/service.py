"""Bounded Bedrock orchestration for new exhibition discovery and refinement."""

import json
import logging
import re
import unicodedata
from pathlib import Path
from typing import Any, Literal

from pydantic import TypeAdapter, ValidationError

from catalog.models import Artwork, Catalog
from curator.discovery.models import (
    AcceptedExhibition,
    CandidateResearch,
    DiscoveryAttempt,
    DiscoveryConstraints,
    DiscoveryDryRun,
    DiscoveryReport,
    DiscoveryResult,
    ExhibitionProposal,
    ProposedExhibition,
)
from curator.discovery.repository import (
    PROPOSAL_JSON,
    PROPOSAL_MARKDOWN,
    describe_artifact,
    finalize_report,
    publish_proposal,
    render_proposal_markdown,
    verify_proposal,
)
from curator.llm.bedrock_provider import BedrockCompletionProvider
from curator.llm.errors import CurationError, CurationIssue, curation_error
from curator.llm.models import (
    ZERO_SHA256,
    CatalogIdentity,
    CompletionMessage,
    CompletionRequest,
)
from curator.llm.provider import CompletionProvider
from planning.models import Slug
from planning.revisions.serialization import canonical_json_bytes, sha256_bytes
from planning.validation import PlanValidator
from settings import DEFAULT_SETTINGS, SettingsError, load_settings

logger = logging.getLogger("museum.discovery")

DEFAULT_CATALOG_PATH = DEFAULT_SETTINGS.catalog_path
DEFAULT_PROPOSALS_ROOT = DEFAULT_SETTINGS.proposal_output_root
DEFAULT_MAX_ATTEMPTS = DEFAULT_SETTINGS.llm_max_attempts
DEFAULT_TIMEOUT_SECONDS = DEFAULT_SETTINGS.llm_timeout_seconds
DEFAULT_MAX_OUTPUT_TOKENS = DEFAULT_SETTINGS.discovery_max_output_tokens
DEFAULT_ARTWORK_COUNT = DEFAULT_SETTINGS.discovery_artwork_count
DEFAULT_ROOM_COUNT = DEFAULT_SETTINGS.discovery_room_count
DEFAULT_CANDIDATE_COUNT = DEFAULT_SETTINGS.discovery_candidate_count
DEFAULT_CENTURY = DEFAULT_SETTINGS.discovery_century

DiscoveryOutcome = Literal["success", "schema_error", "policy_error", "validation_error"]

_SLUG_STOP_WORDS = {
    "una",
    "uno",
    "unos",
    "unas",
    "exposicion",
    "muestra",
    "sobre",
    "figura",
    "tema",
    "del",
    "las",
    "los",
    "por",
    "para",
    "con",
    "que",
    "de",
    "la",
    "el",
    "en",
}


def prepare_exhibition_discovery(
    *,
    theme: str,
    catalog_path: Path = DEFAULT_CATALOG_PATH,
    slug: str | None = None,
    century: str = DEFAULT_CENTURY,
    artwork_count: int = DEFAULT_ARTWORK_COUNT,
    room_count: int = DEFAULT_ROOM_COUNT,
    candidate_count: int = DEFAULT_CANDIDATE_COUNT,
    model: str | None = None,
    output_path: Path | None = None,
) -> DiscoveryDryRun:
    """Validate local discovery inputs without calling Bedrock or writing files."""
    prepared = _prepare_discovery(
        theme=theme,
        catalog_path=catalog_path,
        slug=slug,
        century=century,
        artwork_count=artwork_count,
        room_count=room_count,
        candidate_count=candidate_count,
        model=model,
        output_path=output_path,
    )
    return DiscoveryDryRun(
        output_path=prepared[5],
        slug=prepared[0],
        theme=prepared[1],
        requested_model=prepared[6],
        eligible_artworks=len(prepared[4]),
        constraints=prepared[2],
    )


def discover_exhibition(
    *,
    theme: str,
    catalog_path: Path = DEFAULT_CATALOG_PATH,
    slug: str | None = None,
    century: str = DEFAULT_CENTURY,
    artwork_count: int = DEFAULT_ARTWORK_COUNT,
    room_count: int = DEFAULT_ROOM_COUNT,
    candidate_count: int = DEFAULT_CANDIDATE_COUNT,
    model: str | None = None,
    output_path: Path | None = None,
    max_attempts: int = DEFAULT_MAX_ATTEMPTS,
    timeout_seconds: int = DEFAULT_TIMEOUT_SECONDS,
    max_output_tokens: int = DEFAULT_MAX_OUTPUT_TOKENS,
    provider: CompletionProvider | None = None,
) -> DiscoveryResult:
    """Research the catalog, generate a plan and publish proposal iteration one."""
    _validate_runtime(max_attempts, timeout_seconds, max_output_tokens)
    (
        normalized_slug,
        normalized_theme,
        constraints,
        catalog,
        eligible,
        destination,
        requested_model,
        catalog_bytes,
    ) = _prepare_discovery(
        theme=theme,
        catalog_path=catalog_path,
        slug=slug,
        century=century,
        artwork_count=artwork_count,
        room_count=room_count,
        candidate_count=candidate_count,
        model=model,
        output_path=output_path,
    )
    if requested_model is None:
        raise curation_error("CURATION_CONFIG_ERROR", "a non-empty model identifier is required")
    completion_provider = provider or BedrockCompletionProvider()
    research, research_attempts = _generate_research(
        theme=normalized_theme,
        constraints=constraints,
        eligible=eligible,
        model=requested_model,
        provider=completion_provider,
        max_attempts=max_attempts,
        timeout_seconds=timeout_seconds,
        max_output_tokens=max_output_tokens,
    )
    proposed, proposal_attempts = _generate_proposal(
        slug=normalized_slug,
        theme=normalized_theme,
        constraints=constraints,
        research=research,
        catalog=catalog,
        model=requested_model,
        provider=completion_provider,
        max_attempts=max_attempts,
        timeout_seconds=timeout_seconds,
        max_output_tokens=max_output_tokens,
        prior=None,
        instruction=normalized_theme,
    )
    proposal = ExhibitionProposal(
        iteration=1,
        slug=proposed.slug,
        theme=proposed.theme,
        instruction=normalized_theme,
        summary=proposed.summary,
        curatorial_rationale=proposed.curatorial_rationale,
        research=research,
        plan=proposed.plan,
    )
    _require_catalog_fresh(catalog_path, catalog_bytes)
    report = _make_report(
        proposal=proposal,
        catalog=catalog,
        catalog_bytes=catalog_bytes,
        constraints=constraints,
        requested_model=requested_model,
        instruction=normalized_theme,
        attempts=[*research_attempts, *proposal_attempts],
        parent_proposal_sha256=None,
    )
    publish_proposal(
        destination,
        proposal=proposal,
        report=report,
        catalog=catalog,
        catalog_path=catalog_path,
    )
    return DiscoveryResult(output_path=destination, proposal=proposal, report=report)


def refine_exhibition(
    *,
    proposal_path: Path,
    instruction: str,
    catalog_path: Path = DEFAULT_CATALOG_PATH,
    model: str | None = None,
    output_path: Path | None = None,
    max_attempts: int = DEFAULT_MAX_ATTEMPTS,
    timeout_seconds: int = DEFAULT_TIMEOUT_SECONDS,
    max_output_tokens: int = DEFAULT_MAX_OUTPUT_TOKENS,
    provider: CompletionProvider | None = None,
) -> DiscoveryResult:
    """Create the next immutable alternative from an existing verified proposal."""
    _validate_runtime(max_attempts, timeout_seconds, max_output_tokens)
    normalized_instruction = _normalize_text(instruction, name="instruction")
    loaded = verify_proposal(proposal_path, catalog_path=catalog_path)
    requested_model = _resolve_model(model)
    if requested_model is None:
        raise curation_error("CURATION_CONFIG_ERROR", "a non-empty model identifier is required")
    if loaded.proposal.iteration >= 9999:
        raise curation_error("CURATION_SCOPE_ERROR", "proposal has reached iteration 9999")
    destination = output_path or proposal_path.parent / f"v{loaded.proposal.iteration + 1:04d}"
    if destination.exists() or destination.is_symlink():
        raise curation_error("CURATION_OUTPUT_EXISTS", "proposal destination already exists")

    proposed, attempts = _generate_proposal(
        slug=loaded.proposal.slug,
        theme=loaded.proposal.theme,
        constraints=loaded.report.constraints,
        research=loaded.proposal.research,
        catalog=loaded.catalog,
        model=requested_model,
        provider=provider or BedrockCompletionProvider(),
        max_attempts=max_attempts,
        timeout_seconds=timeout_seconds,
        max_output_tokens=max_output_tokens,
        prior=loaded.proposal,
        instruction=normalized_instruction,
    )
    proposal = ExhibitionProposal(
        iteration=loaded.proposal.iteration + 1,
        slug=proposed.slug,
        theme=proposed.theme,
        instruction=normalized_instruction,
        summary=proposed.summary,
        curatorial_rationale=proposed.curatorial_rationale,
        research=loaded.proposal.research,
        plan=proposed.plan,
    )
    _require_catalog_fresh(catalog_path, loaded.catalog_bytes)
    report = _make_report(
        proposal=proposal,
        catalog=loaded.catalog,
        catalog_bytes=loaded.catalog_bytes,
        constraints=loaded.report.constraints,
        requested_model=requested_model,
        instruction=normalized_instruction,
        attempts=attempts,
        parent_proposal_sha256=sha256_bytes(loaded.proposal_bytes),
    )
    publish_proposal(
        destination,
        proposal=proposal,
        report=report,
        catalog=loaded.catalog,
        catalog_path=catalog_path,
    )
    return DiscoveryResult(output_path=destination, proposal=proposal, report=report)


def accept_exhibition_proposal(
    *,
    proposal_path: Path,
    catalog_path: Path = DEFAULT_CATALOG_PATH,
    registry_path: Path = DEFAULT_SETTINGS.exhibition_registry_path,
    repository_root: Path | None = None,
    cover_path: Path | None = None,
) -> AcceptedExhibition:
    """Materialize the selected proposal as a draft authoring exhibition."""
    from curator.discovery.accept import accept_proposal

    return accept_proposal(
        proposal_path=proposal_path,
        catalog_path=catalog_path,
        registry_path=registry_path,
        repository_root=repository_root,
        cover_path=cover_path,
    )


def suggest_slug(theme: str) -> str:
    """Derive a deterministic, human-readable slug from a Spanish brief."""
    normalized = unicodedata.normalize("NFKD", theme).encode("ascii", "ignore").decode("ascii")
    tokens = [
        token
        for token in re.findall(r"[a-z0-9]+", normalized.casefold())
        if token not in _SLUG_STOP_WORDS and len(token) > 1
    ]
    selected = tokens[-4:] if tokens else ["nueva-exposicion"]
    candidate = "-".join(selected)[:63].strip("-")
    return candidate or "nueva-exposicion"


def _prepare_discovery(
    *,
    theme: str,
    catalog_path: Path,
    slug: str | None,
    century: str,
    artwork_count: int,
    room_count: int,
    candidate_count: int,
    model: str | None,
    output_path: Path | None,
) -> tuple[str, str, DiscoveryConstraints, Catalog, list[Artwork], Path, str | None, bytes]:
    normalized_theme = _normalize_text(theme, name="theme")
    raw_slug = slug.strip() if slug is not None else suggest_slug(normalized_theme)
    try:
        normalized_slug = TypeAdapter(Slug).validate_python(raw_slug, strict=True)
        constraints = DiscoveryConstraints(
            century=century,
            artwork_count=artwork_count,
            room_count=room_count,
            candidate_count=candidate_count,
        )
        catalog_bytes = catalog_path.read_bytes()
        catalog = Catalog.model_validate_json(catalog_bytes, strict=True)
    except (OSError, ValidationError, ValueError) as error:
        raise curation_error("CURATION_CONTEXT_ERROR", _safe_validation_message(error)) from error
    eligible = sorted(
        (
            artwork
            for artwork in catalog.artworks
            if artwork.century == constraints.century
            and artwork.author is not None
            and bool(artwork.author.strip())
            and artwork.review_markdown is not None
            and bool(artwork.review_markdown.strip())
            and sum(image.display_image for image in artwork.images) == 1
        ),
        key=lambda artwork: (artwork.title.casefold(), artwork.id),
    )
    if len(eligible) < constraints.candidate_count:
        raise curation_error(
            "CURATION_SCOPE_ERROR",
            f"catalog has {len(eligible)} eligible {constraints.century} artworks; "
            f"{constraints.candidate_count} candidates were requested",
        )
    try:
        proposals_root = load_settings().proposal_output_root
    except SettingsError as error:
        raise curation_error("CURATION_CONFIG_ERROR", str(error)) from error
    destination = output_path or proposals_root / normalized_slug / "v0001"
    if destination.exists() or destination.is_symlink():
        raise curation_error("CURATION_OUTPUT_EXISTS", "proposal destination already exists")
    return (
        normalized_slug,
        normalized_theme,
        constraints,
        catalog,
        eligible,
        destination,
        _resolve_model(model),
        catalog_bytes,
    )


def _generate_research(
    *,
    theme: str,
    constraints: DiscoveryConstraints,
    eligible: list[Artwork],
    model: str,
    provider: CompletionProvider,
    max_attempts: int,
    timeout_seconds: int,
    max_output_tokens: int,
) -> tuple[CandidateResearch, list[DiscoveryAttempt]]:
    index = [_research_projection(artwork) for artwork in eligible]
    context = {
        "task": "research_catalog_for_new_exhibition",
        "theme": theme,
        "constraints": constraints.model_dump(mode="json"),
        "catalog_index": index,
    }
    messages = [
        CompletionMessage(
            role="system",
            content=(
                "Eres un investigador y comisario de arte. Trabaja únicamente con las obras "
                "del índice suministrado. Selecciona exactamente candidate_count IDs distintos, "
                "todos pertinentes al tema. Devuelve solo el objeto JSON solicitado."
            ),
        ),
        CompletionMessage(
            role="user",
            content=json.dumps(context, ensure_ascii=False, separators=(",", ":")),
        ),
    ]
    allowed = {artwork.id for artwork in eligible}
    attempts: list[DiscoveryAttempt] = []
    final_issues: list[CurationIssue] = []
    for number in range(1, max_attempts + 1):
        logger.info("research: intento %d/%d", number, max_attempts)
        response = provider.complete(
            CompletionRequest(
                model=model,
                messages=messages,
                response_schema=CandidateResearch.model_json_schema(),
                timeout_seconds=timeout_seconds,
                max_output_tokens=max_output_tokens,
            )
        )
        research, outcome, issues = _validate_research_response(
            response.content, allowed=allowed, expected_count=constraints.candidate_count
        )
        logger.info("research: intento %d resultado=%s", number, outcome)
        if research is None:
            for issue in issues:
                logger.warning(
                    "research intento %d: %s%s %s",
                    number,
                    issue.code,
                    f" ({issue.location})" if issue.location else "",
                    issue.message,
                )
        attempts.append(
            DiscoveryAttempt(
                stage="research",
                number=number,
                outcome=outcome,
                response_sha256=sha256_bytes(response.content.encode("utf-8")),
                returned_model=response.returned_model,
                usage=response.usage,
                issue_codes=sorted({issue.code for issue in issues}),
            )
        )
        if research is not None:
            return research, attempts
        final_issues = issues
        if number < max_attempts:
            messages.extend(_repair_messages(response.content, issues))
    raise _exhausted(max_attempts, final_issues)


def _generate_proposal(
    *,
    slug: str,
    theme: str,
    constraints: DiscoveryConstraints,
    research: CandidateResearch,
    catalog: Catalog,
    model: str,
    provider: CompletionProvider,
    max_attempts: int,
    timeout_seconds: int,
    max_output_tokens: int,
    prior: ExhibitionProposal | None,
    instruction: str,
) -> tuple[ProposedExhibition, list[DiscoveryAttempt]]:
    by_id = {artwork.id: artwork for artwork in catalog.artworks}
    artworks = [
        _proposal_projection(by_id[artwork_id]) for artwork_id in research.candidate_artwork_ids
    ]
    context: dict[str, Any] = {
        "task": "refine_exhibition" if prior is not None else "propose_new_exhibition",
        "slug": slug,
        "theme": theme,
        "instruction": instruction,
        "constraints": constraints.model_dump(mode="json"),
        "research": research.model_dump(mode="json"),
        "candidate_artworks": artworks,
    }
    if prior is not None:
        context["current_proposal"] = prior.model_dump(mode="json")
    messages = [
        CompletionMessage(role="system", content=_proposal_system_prompt()),
        CompletionMessage(
            role="user",
            content=json.dumps(context, ensure_ascii=False, separators=(",", ":")),
        ),
    ]
    attempts: list[DiscoveryAttempt] = []
    final_issues: list[CurationIssue] = []
    stage: Literal["proposal", "refinement"] = "refinement" if prior is not None else "proposal"
    for number in range(1, max_attempts + 1):
        logger.info("%s: intento %d/%d", stage, number, max_attempts)
        response = provider.complete(
            CompletionRequest(
                model=model,
                messages=messages,
                response_schema=ProposedExhibition.model_json_schema(),
                timeout_seconds=timeout_seconds,
                max_output_tokens=max_output_tokens,
            )
        )
        proposed, outcome, issues = _validate_proposal_response(
            response.content,
            slug=slug,
            theme=theme,
            constraints=constraints,
            research=research,
            catalog=catalog,
            prior=prior,
        )
        logger.info("%s: intento %d resultado=%s", stage, number, outcome)
        if proposed is None:
            for issue in issues:
                logger.warning(
                    "%s intento %d: %s%s %s",
                    stage,
                    number,
                    issue.code,
                    f" ({issue.location})" if issue.location else "",
                    issue.message,
                )
        attempts.append(
            DiscoveryAttempt(
                stage=stage,
                number=number,
                outcome=outcome,
                response_sha256=sha256_bytes(response.content.encode("utf-8")),
                returned_model=response.returned_model,
                usage=response.usage,
                issue_codes=sorted({issue.code for issue in issues}),
            )
        )
        if proposed is not None:
            return proposed, attempts
        final_issues = issues
        if number < max_attempts:
            messages.extend(_repair_messages(response.content, issues))
    raise _exhausted(max_attempts, final_issues)


def _validate_research_response(
    content: str, *, allowed: set[str], expected_count: int
) -> tuple[CandidateResearch | None, DiscoveryOutcome, list[CurationIssue]]:
    try:
        research = CandidateResearch.model_validate(_parse_object(content), strict=True)
    except (ValidationError, ValueError, json.JSONDecodeError) as error:
        return None, "schema_error", _response_issues(error)
    ids = research.candidate_artwork_ids
    issues: list[CurationIssue] = []
    if len(ids) != expected_count:
        issues.append(
            CurationIssue(
                code="CANDIDATE_COUNT_MISMATCH",
                location="candidate_artwork_ids",
                message=f"exactly {expected_count} candidates are required",
            )
        )
    unknown = sorted(set(ids) - allowed)
    if unknown:
        issues.append(
            CurationIssue(
                code="UNKNOWN_CANDIDATE",
                location="candidate_artwork_ids",
                message="candidate IDs must come from the supplied catalog index",
            )
        )
    return (None, "policy_error", issues) if issues else (research, "success", [])


def _validate_proposal_response(
    content: str,
    *,
    slug: str,
    theme: str,
    constraints: DiscoveryConstraints,
    research: CandidateResearch,
    catalog: Catalog,
    prior: ExhibitionProposal | None,
) -> tuple[ProposedExhibition | None, DiscoveryOutcome, list[CurationIssue]]:
    try:
        proposed = ProposedExhibition.model_validate(_parse_object(content), strict=True)
    except (ValidationError, ValueError, json.JSONDecodeError) as error:
        return None, "schema_error", _response_issues(error)
    plan = proposed.plan
    route_ids = [stop.artwork_id for stop in plan.route]
    issues: list[CurationIssue] = []
    if proposed.slug != slug or proposed.theme != theme:
        issues.append(
            CurationIssue(code="PROPOSAL_IDENTITY_MISMATCH", message="slug or theme differs")
        )
    if (
        plan.plan_version != 1
        or plan.request.prompt != theme
        or plan.request.century != constraints.century
        or plan.request.artwork_count != constraints.artwork_count
        or plan.request.room_count != constraints.room_count
    ):
        issues.append(
            CurationIssue(
                code="PROPOSAL_CONSTRAINT_MISMATCH", message="MuseumPlan constraints differ"
            )
        )
    if plan.request.required_artwork_ids != route_ids:
        issues.append(
            CurationIssue(
                code="REQUIRED_ROUTE_MISMATCH",
                location="plan.request.required_artwork_ids",
                message="required_artwork_ids must equal route IDs in order",
            )
        )
    if not set(route_ids).issubset(set(research.candidate_artwork_ids)):
        issues.append(
            CurationIssue(code="OUTSIDE_RESEARCH_SET", message="plan uses an unresearched artwork")
        )
    validation = PlanValidator().validate(plan, catalog)
    issues.extend(
        CurationIssue(
            code=item.code,
            location=f"rooms.{item.room_id}" if item.room_id is not None else None,
            entity_id=item.artwork_id,
            message=item.message,
        )
        for item in validation.errors
    )
    if prior is not None:
        prior_semantic = (
            prior.summary,
            prior.curatorial_rationale,
            canonical_json_bytes(prior.plan),
        )
        current_semantic = (
            proposed.summary,
            proposed.curatorial_rationale,
            canonical_json_bytes(proposed.plan),
        )
        if current_semantic == prior_semantic:
            issues.append(
                CurationIssue(code="NO_SUBSTANTIVE_CHANGES", message="proposal is unchanged")
            )
    if issues:
        outcome: DiscoveryOutcome = (
            "validation_error"
            if any(issue.code in {item.code for item in validation.errors} for issue in issues)
            else "policy_error"
        )
        return None, outcome, issues
    return proposed, "success", []


def _make_report(
    *,
    proposal: ExhibitionProposal,
    catalog: Catalog,
    catalog_bytes: bytes,
    constraints: DiscoveryConstraints,
    requested_model: str,
    instruction: str,
    attempts: list[DiscoveryAttempt],
    parent_proposal_sha256: str | None,
) -> DiscoveryReport:
    proposal_bytes = canonical_json_bytes(proposal)
    markdown_bytes = render_proposal_markdown(proposal, catalog).encode("utf-8")
    return finalize_report(
        DiscoveryReport(
            report_sha256=ZERO_SHA256,
            slug=proposal.slug,
            iteration=proposal.iteration,
            theme_sha256=sha256_bytes(proposal.theme.encode("utf-8")),
            instruction_sha256=sha256_bytes(instruction.encode("utf-8")),
            parent_proposal_sha256=parent_proposal_sha256,
            catalog=CatalogIdentity(size=len(catalog_bytes), sha256=sha256_bytes(catalog_bytes)),
            constraints=constraints,
            requested_model=requested_model,
            attempts=attempts,
            proposal=describe_artifact(PROPOSAL_JSON, proposal_bytes),
            markdown=describe_artifact(PROPOSAL_MARKDOWN, markdown_bytes),
        )
    )


def _research_projection(artwork: Artwork) -> dict[str, Any]:
    review = " ".join((artwork.review_markdown or "").split())[:500]
    return {
        "id": artwork.id,
        "title": artwork.title,
        "author": artwork.author,
        "century": artwork.century,
        "styles": artwork.styles,
        "deities": artwork.deities,
        "mortals": artwork.mortals,
        "museum": artwork.museum,
        "review_excerpt": review,
    }


def _proposal_projection(artwork: Artwork) -> dict[str, Any]:
    display = next(image for image in artwork.images if image.display_image)
    return {
        "id": artwork.id,
        "title": artwork.title,
        "author": artwork.author,
        "century": artwork.century,
        "styles": artwork.styles,
        "deities": artwork.deities,
        "mortals": artwork.mortals,
        "museum": artwork.museum,
        "display_aspect_ratio": display.aspect_ratio,
        "review_markdown": (artwork.review_markdown or "")[:4000],
    }


def _proposal_system_prompt() -> str:
    return (
        "Eres comisario y diseñador de una exposición virtual. Usa exclusivamente los IDs de "
        "candidate_artworks. Devuelve solo ProposedExhibition JSON. Conserva slug y theme exactos. "
        "El plan debe tener plan_version=1 y request.prompt=theme; copia century, artwork_count y "
        "room_count exactos. required_artwork_ids debe contener todos los IDs elegidos en el mismo "
        "orden que route, excluded_artwork_ids debe ser [], y final_artwork_id debe ser el "
        "último ID "
        "de route. Usa cada obra una sola vez. Diseña 1 o 2 salas rectangulares de 12x8x4.2 m. "
        "Para dos salas, usa una sola conexión centrada entre east de la primera y west de la "
        "segunda, de 1.8 m; no coloques obras en esas paredes. Reparte las obras entre "
        "north y south "
        "con posiciones suficientemente espaciadas; si hacen falta más paredes, usa west en la "
        "primera y east en la segunda. Mantén al menos 0.5 m de las esquinas y 0.35 m "
        "entre marcos. Calcula display_width entre 0.8 y 2.0 según el aspect ratio, "
        "center_height=1.55, y asegura "
        "que la obra cabe verticalmente. La ruta visita toda la primera sala y después toda la "
        "segunda sin regresar. El título, tesis, resumen y argumento deben responder al "
        "tema y a la "
        "instruction; no inventes datos históricos que no estén en las fichas."
    )


def _repair_messages(content: str, issues: list[CurationIssue]) -> tuple[CompletionMessage, ...]:
    safe = [
        {"code": issue.code, "location": issue.location, "message": issue.message}
        for issue in issues
    ]
    return (
        CompletionMessage(role="assistant", content=content),
        CompletionMessage(
            role="user",
            content=(
                "Corrige todos estos errores y devuelve de nuevo solamente el objeto JSON: "
                + json.dumps(safe, ensure_ascii=False, separators=(",", ":"))
            ),
        ),
    )


def _parse_object(content: str) -> dict[str, Any]:
    payload = json.loads(content, parse_constant=_reject_nonfinite)
    if not isinstance(payload, dict):
        raise ValueError("top-level JSON value must be an object")
    return payload


def _response_issues(error: Exception) -> list[CurationIssue]:
    if isinstance(error, ValidationError):
        return [
            CurationIssue(
                code="DISCOVERY_SCHEMA_ERROR",
                location=".".join(str(part) for part in item["loc"]) or None,
                message=item["msg"],
            )
            for item in error.errors(include_url=False, include_input=False)
        ]
    return [
        CurationIssue(
            code="DISCOVERY_SCHEMA_ERROR", message="response is not the required strict JSON object"
        )
    ]


def _exhausted(max_attempts: int, issues: list[CurationIssue]) -> CurationError:
    return CurationError(
        [
            CurationIssue(
                code="CURATION_EXHAUSTED",
                message=f"all {max_attempts} completion attempt(s) were invalid",
            ),
            *issues,
        ]
    )


def _normalize_text(value: str, *, name: str) -> str:
    normalized = value.strip()
    if not normalized:
        raise curation_error("CURATION_CONFIG_ERROR", f"{name} must not be blank")
    if len(normalized) > 2000 or any(
        unicodedata.category(character).startswith("C") and character not in "\n\t"
        for character in normalized
    ):
        raise curation_error("CURATION_CONFIG_ERROR", f"{name} is invalid")
    return normalized


def _resolve_model(value: str | None) -> str | None:
    try:
        selected = value if value is not None else load_settings().llm_model
    except SettingsError as error:
        raise curation_error("CURATION_CONFIG_ERROR", str(error)) from error
    if selected is None:
        return None
    normalized = selected.strip()
    if not normalized:
        return None
    if len(normalized) > 200 or any(
        unicodedata.category(character).startswith("C") for character in normalized
    ):
        raise curation_error("CURATION_CONFIG_ERROR", "model identifier is invalid")
    return normalized


def _validate_runtime(max_attempts: int, timeout_seconds: int, max_output_tokens: int) -> None:
    if not 1 <= max_attempts <= 5:
        raise curation_error("CURATION_CONFIG_ERROR", "max_attempts must be between 1 and 5")
    if not 1 <= timeout_seconds <= 600:
        raise curation_error("CURATION_CONFIG_ERROR", "timeout_seconds must be between 1 and 600")
    if not 1000 <= max_output_tokens <= 32000:
        raise curation_error(
            "CURATION_CONFIG_ERROR", "max_output_tokens must be between 1000 and 32000"
        )


def _require_catalog_fresh(catalog_path: Path, expected: bytes) -> None:
    try:
        current = catalog_path.read_bytes()
    except OSError as error:
        raise curation_error("CURATION_STALE_BASE", "catalog changed during discovery") from error
    if current != expected:
        raise curation_error("CURATION_STALE_BASE", "catalog changed during discovery")


def _safe_validation_message(error: Exception) -> str:
    if isinstance(error, ValidationError):
        return "; ".join(
            f"{'.'.join(str(part) for part in item['loc'])}: {item['msg']}"
            for item in error.errors(include_url=False, include_input=False)
        )
    if isinstance(error, OSError):
        return "catalog cannot be read strictly"
    return str(error)


def _reject_nonfinite(value: str) -> Any:
    raise ValueError(f"non-finite JSON number rejected: {value}")
