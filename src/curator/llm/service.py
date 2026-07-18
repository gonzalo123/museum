"""Validated bounded LLM orchestration for nymph revision proposals."""

import json
import unicodedata
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from catalog.models import Catalog
from curator.llm.bedrock_provider import BedrockCompletionProvider
from curator.llm.context import build_curation_context
from curator.llm.errors import CurationError, CurationIssue, curation_error
from curator.llm.models import (
    ZERO_SHA256,
    AttemptOutcome,
    CatalogIdentity,
    CompletionMessage,
    CompletionRequest,
    CurationAttempt,
    CurationContext,
    CurationContractModel,
    CurationDryRun,
    CurationReport,
    CurationResult,
    ReportHistoryIdentity,
    normalize_instruction,
)
from curator.llm.policy import normalize_candidate, policy_issues
from curator.llm.prompt import (
    build_initial_messages,
    build_repair_message,
    messages_sha256,
)
from curator.llm.provider import CompletionProvider
from curator.llm.repository import (
    finalize_report,
    path_exists,
    proposal_artifacts,
    proposal_lock,
    publish_proposal,
)
from planning.models import MuseumPlan
from planning.revisions.diff import create_plan_diff
from planning.revisions.markdown import render_plan_diff_markdown
from planning.revisions.models import PlanDiff
from planning.revisions.repository import load_history
from planning.revisions.serialization import canonical_json_bytes, sha256_bytes
from planning.validation import PlanValidator
from settings import DEFAULT_SETTINGS, SettingsError, load_settings

DEFAULT_CATALOG_PATH = DEFAULT_SETTINGS.catalog_path
DEFAULT_MAX_ATTEMPTS = DEFAULT_SETTINGS.llm_max_attempts
DEFAULT_TIMEOUT_SECONDS = DEFAULT_SETTINGS.llm_timeout_seconds
DEFAULT_MAX_OUTPUT_TOKENS = DEFAULT_SETTINGS.curation_max_output_tokens


class PreparedCuration(CurationContractModel):
    """Complete local state pinned before a provider call."""

    history_path: Path
    catalog_path: Path
    output_path: Path
    history_id: str
    base_plan: MuseumPlan
    base_plan_sha256: str
    catalog: Catalog
    catalog_bytes: bytes
    instruction: str
    context: CurationContext
    context_bytes: bytes
    initial_messages: list[CompletionMessage]
    requested_model: str | None


def prepare_nymph_revision(
    *,
    history_path: Path,
    catalog_path: Path = DEFAULT_CATALOG_PATH,
    instruction: str,
    model: str | None = None,
    output_path: Path | None = None,
) -> CurationDryRun:
    """Verify all local inputs without importing or calling a provider."""
    prepared = _prepare(
        history_path=history_path,
        catalog_path=catalog_path,
        instruction=instruction,
        model=model,
        output_path=output_path,
    )
    return _dry_run_result(prepared)


def curate_nymph_revision(
    *,
    history_path: Path,
    catalog_path: Path = DEFAULT_CATALOG_PATH,
    instruction: str,
    model: str | None = None,
    output_path: Path | None = None,
    max_attempts: int = DEFAULT_MAX_ATTEMPTS,
    timeout_seconds: int = DEFAULT_TIMEOUT_SECONDS,
    max_output_tokens: int = DEFAULT_MAX_OUTPUT_TOKENS,
    provider: CompletionProvider | None = None,
) -> CurationResult:
    """Generate, repair, validate and transactionally publish one proposal."""
    prepared = _prepare(
        history_path=history_path,
        catalog_path=catalog_path,
        instruction=instruction,
        model=model,
        output_path=output_path,
    )
    requested_model = prepared.requested_model
    if requested_model is None:
        raise curation_error(
            "CURATION_CONFIG_ERROR",
            "a non-empty model identifier is required",
        )
    try:
        request = CompletionRequest(
            model=requested_model,
            messages=prepared.initial_messages,
            response_schema=MuseumPlan.model_json_schema(),
            timeout_seconds=timeout_seconds,
            max_output_tokens=max_output_tokens,
        )
    except ValidationError as error:
        raise curation_error("CURATION_CONFIG_ERROR", _validation_message(error)) from error
    if not 1 <= max_attempts <= 5:
        raise curation_error("CURATION_CONFIG_ERROR", "max_attempts must be between 1 and 5")

    completion_provider = provider or BedrockCompletionProvider()
    with proposal_lock(prepared.output_path):
        if path_exists(prepared.output_path):
            raise curation_error("CURATION_OUTPUT_EXISTS", "proposal destination already exists")
        candidate, diff, attempts = _generate_candidate(
            prepared,
            completion_provider,
            request,
            max_attempts=max_attempts,
        )
        plan_bytes = canonical_json_bytes(candidate)
        diff_bytes = canonical_json_bytes(diff)
        markdown_bytes = render_plan_diff_markdown(diff).encode("utf-8")
        artifacts = proposal_artifacts(plan_bytes, diff_bytes, markdown_bytes)
        report = finalize_report(
            CurationReport(
                report_sha256=ZERO_SHA256,
                history=ReportHistoryIdentity(
                    base_version=prepared.base_plan.plan_version,
                    base_plan_sha256=prepared.base_plan_sha256,
                    candidate_version=candidate.plan_version,
                ),
                catalog=CatalogIdentity(
                    size=len(prepared.catalog_bytes),
                    sha256=sha256_bytes(prepared.catalog_bytes),
                ),
                instruction_sha256=sha256_bytes(prepared.instruction.encode("utf-8")),
                context_sha256=sha256_bytes(prepared.context_bytes),
                initial_messages_sha256=messages_sha256(prepared.initial_messages),
                requested_model=request.model,
                attempts=attempts,
                artifacts=artifacts,
            )
        )
        _require_fresh_inputs(prepared)
        publish_proposal(
            prepared.output_path,
            plan_bytes=plan_bytes,
            diff_bytes=diff_bytes,
            markdown_bytes=markdown_bytes,
            report=report,
            base_plan=prepared.base_plan,
            base_plan_sha256=prepared.base_plan_sha256,
            catalog=prepared.catalog,
            catalog_bytes=prepared.catalog_bytes,
        )
    return CurationResult(
        output_path=prepared.output_path,
        plan=candidate,
        diff=diff,
        report=report,
    )


def _prepare(
    *,
    history_path: Path,
    catalog_path: Path,
    instruction: str,
    model: str | None,
    output_path: Path | None,
) -> PreparedCuration:
    try:
        normalized_instruction = normalize_instruction(instruction)
    except ValueError as error:
        raise curation_error("CURATION_CONFIG_ERROR", str(error)) from error
    loaded = load_history(history_path)
    base_entry = loaded.manifest.revisions[-1]
    base_plan = loaded.plans[loaded.manifest.latest_version]
    if base_plan.plan_version >= 9999:
        raise curation_error("CURATION_SCOPE_ERROR", "history has reached version 9999")
    try:
        catalog_bytes = catalog_path.read_bytes()
        catalog = Catalog.model_validate_json(catalog_bytes, strict=True)
    except (OSError, ValidationError) as error:
        raise curation_error("CURATION_CONTEXT_ERROR", "catalog cannot be read strictly") from error
    if (
        len(catalog_bytes) != loaded.manifest.catalog.size
        or sha256_bytes(catalog_bytes) != loaded.manifest.catalog.sha256
    ):
        raise curation_error("CURATION_CONTEXT_ERROR", "catalog bytes differ from history")
    context, context_bytes = build_curation_context(
        history_id=loaded.manifest.history_id,
        base_plan=base_plan,
        base_plan_sha256=base_entry.plan.sha256,
        catalog=catalog,
        instruction=normalized_instruction,
    )
    messages = build_initial_messages(context, context_bytes)
    destination = output_path or Path(
        f"output/proposals/{loaded.manifest.history_id}/v{base_plan.plan_version + 1:04d}"
    )
    if path_exists(destination):
        raise curation_error("CURATION_OUTPUT_EXISTS", "proposal destination already exists")
    requested_model = _resolve_model(model)
    return PreparedCuration(
        history_path=history_path,
        catalog_path=catalog_path,
        output_path=destination,
        history_id=loaded.manifest.history_id,
        base_plan=base_plan,
        base_plan_sha256=base_entry.plan.sha256,
        catalog=catalog,
        catalog_bytes=catalog_bytes,
        instruction=normalized_instruction,
        context=context,
        context_bytes=context_bytes,
        initial_messages=messages,
        requested_model=requested_model,
    )


def _generate_candidate(
    prepared: PreparedCuration,
    provider: CompletionProvider,
    initial_request: CompletionRequest,
    *,
    max_attempts: int,
) -> tuple[MuseumPlan, PlanDiff, list[CurationAttempt]]:
    messages = list(initial_request.messages)
    attempts: list[CurationAttempt] = []
    final_issues: list[CurationIssue] = []
    for number in range(1, max_attempts + 1):
        request = initial_request.model_copy(update={"messages": messages})
        response = provider.complete(request)
        response_sha256 = sha256_bytes(response.content.encode("utf-8"))
        candidate, outcome, issues = _validate_response(prepared, response.content)
        issue_codes = sorted({issue.code for issue in issues})
        attempts.append(
            CurationAttempt(
                number=number,
                outcome=outcome,
                response_sha256=response_sha256,
                returned_model=response.returned_model,
                usage=response.usage,
                issue_codes=issue_codes,
            )
        )
        if candidate is not None:
            candidate_bytes = canonical_json_bytes(candidate)
            diff = create_plan_diff(
                prepared.base_plan,
                candidate,
                history_id=prepared.history_id,
                before_sha256=prepared.base_plan_sha256,
                after_sha256=sha256_bytes(candidate_bytes),
            )
            return candidate, diff, attempts
        final_issues = issues
        if number < max_attempts:
            messages.extend(
                (
                    CompletionMessage(role="assistant", content=response.content),
                    build_repair_message(
                        [(issue.code, issue.location, issue.message) for issue in final_issues]
                    ),
                )
            )
    exhaustion = CurationIssue(
        code="CURATION_EXHAUSTED",
        message=f"all {max_attempts} completion attempt(s) were invalid",
    )
    raise CurationError([exhaustion, *final_issues])


def _validate_response(
    prepared: PreparedCuration,
    content: str,
) -> tuple[MuseumPlan | None, AttemptOutcome, list[CurationIssue]]:
    try:
        payload = json.loads(content, parse_constant=_reject_nonfinite)
        if not isinstance(payload, dict):
            raise ValueError("top-level JSON value must be an object")
        candidate = MuseumPlan.model_validate(payload, strict=True)
    except (json.JSONDecodeError, ValidationError, ValueError) as error:
        issues = _response_issues(error)
        return None, "schema_error", issues

    issues = policy_issues(prepared.base_plan, candidate, instruction=prepared.instruction)
    if issues:
        return None, "policy_error", issues
    try:
        candidate = normalize_candidate(prepared.base_plan, candidate)
    except ValidationError as error:
        return None, "schema_error", _response_issues(error)
    validation = PlanValidator().validate(candidate, prepared.catalog)
    if not validation.valid:
        issues = [
            CurationIssue(
                code=error.code,
                location=(f"rooms.{error.room_id}" if error.room_id is not None else None),
                entity_id=error.artwork_id,
                message=error.message,
            )
            for error in validation.errors
        ]
        return None, "validation_error", issues
    candidate_bytes = canonical_json_bytes(candidate)
    diff = create_plan_diff(
        prepared.base_plan,
        candidate,
        history_id=prepared.history_id,
        before_sha256=prepared.base_plan_sha256,
        after_sha256=sha256_bytes(candidate_bytes),
    )
    if not _has_substantive_change(diff):
        return (
            None,
            "no_changes",
            [
                CurationIssue(
                    code="NO_SUBSTANTIVE_CHANGES",
                    message="candidate changes only instruction or non-semantic metadata",
                )
            ],
        )
    return candidate, "success", []


def _response_issues(error: Exception) -> list[CurationIssue]:
    if isinstance(error, ValidationError):
        return [
            CurationIssue(
                code="PLAN_SCHEMA_ERROR",
                location=".".join(str(part) for part in item["loc"]) or None,
                message=item["msg"],
            )
            for item in error.errors(include_url=False, include_input=False)
        ]
    return [
        CurationIssue(
            code="PLAN_SCHEMA_ERROR",
            message="response is not one strict MuseumPlan JSON object",
        )
    ]


def _has_substantive_change(diff: PlanDiff) -> bool:
    return any(
        not (change.category == "request" and change.field == "prompt") for change in diff.changes
    )


def _require_fresh_inputs(prepared: PreparedCuration) -> None:
    loaded = load_history(prepared.history_path)
    latest = loaded.manifest.revisions[-1]
    try:
        catalog_bytes = prepared.catalog_path.read_bytes()
    except OSError as error:
        raise curation_error("CURATION_STALE_BASE", "catalog changed during curation") from error
    if (
        loaded.manifest.history_id != prepared.history_id
        or loaded.manifest.latest_version != prepared.base_plan.plan_version
        or latest.plan.sha256 != prepared.base_plan_sha256
        or catalog_bytes != prepared.catalog_bytes
    ):
        raise curation_error("CURATION_STALE_BASE", "history or catalog changed during curation")


def _dry_run_result(prepared: PreparedCuration) -> CurationDryRun:
    return CurationDryRun(
        history_id="nymphs",
        base_version=prepared.base_plan.plan_version,
        base_plan_sha256=prepared.base_plan_sha256,
        candidate_version=prepared.base_plan.plan_version + 1,
        artwork_count=8,
        context_size=len(prepared.context_bytes),
        requested_model=prepared.requested_model,
        output_path=prepared.output_path,
    )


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


def _reject_nonfinite(value: str) -> Any:
    raise ValueError(f"non-finite JSON number rejected: {value}")


def _validation_message(error: ValidationError) -> str:
    return "; ".join(
        f"{'.'.join(str(part) for part in item['loc'])}: {item['msg']}"
        for item in error.errors(include_url=False, include_input=False)
    )
