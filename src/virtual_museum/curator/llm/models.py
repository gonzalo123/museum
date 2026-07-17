"""Strict contracts for provider requests and curation proposal artifacts."""

import unicodedata
from pathlib import Path
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from virtual_museum.planning.models import MuseumPlan
from virtual_museum.planning.revisions.models import (
    ArtifactDescriptor,
    JsonValue,
    PlanDiff,
    Sha256,
)

PROMPT_TEMPLATE_VERSION = "nymph-revision-v1"
POLICY_VERSION = "nymph-fixed-corpus-v1"
ZERO_SHA256 = "0" * 64


def _printable_identifier(value: str) -> str:
    normalized = value.strip()
    if not normalized or any(
        unicodedata.category(character).startswith("C") for character in normalized
    ):
        raise ValueError("identifier must be non-empty printable text")
    return normalized


class CurationContractModel(BaseModel):
    """Strict immutable base for serialized curation values."""

    model_config = ConfigDict(
        extra="forbid",
        frozen=True,
        strict=True,
        allow_inf_nan=False,
    )


class CompletionMessage(CurationContractModel):
    """One provider-neutral chat message."""

    role: Literal["system", "user", "assistant"]
    content: str = Field(min_length=1)


class CompletionRequest(CurationContractModel):
    """One bounded structured completion request."""

    model: str = Field(min_length=1, max_length=200)
    messages: list[CompletionMessage] = Field(min_length=2)
    response_schema: dict[str, JsonValue]
    timeout_seconds: int = Field(ge=1, le=600)
    max_output_tokens: int = Field(ge=1000, le=32000)

    _model_is_safe = field_validator("model")(_printable_identifier)


class TokenUsage(CurationContractModel):
    """Nullable provider token counters."""

    prompt_tokens: int | None = Field(default=None, ge=0)
    completion_tokens: int | None = Field(default=None, ge=0)
    total_tokens: int | None = Field(default=None, ge=0)

    @model_validator(mode="after")
    def total_is_coherent(self) -> Self:
        """Require the advertised total to equal both known components."""
        if (
            self.prompt_tokens is not None
            and self.completion_tokens is not None
            and self.total_tokens is not None
            and self.prompt_tokens + self.completion_tokens != self.total_tokens
        ):
            raise ValueError("total_tokens must equal prompt_tokens + completion_tokens")
        return self


class CompletionResponse(CurationContractModel):
    """Provider-neutral completion content."""

    content: str = Field(min_length=1)
    returned_model: str | None = Field(default=None, min_length=1, max_length=200)
    usage: TokenUsage = Field(default_factory=TokenUsage)

    @field_validator("returned_model")
    @classmethod
    def returned_model_is_safe(cls, value: str | None) -> str | None:
        """Reject controls from provider model identifiers."""
        return _printable_identifier(value) if value is not None else None


class CuratorArtwork(CurationContractModel):
    """Allowed catalog projection sent to a model."""

    id: str = Field(pattern=r"^[0-9a-f]{32}$")
    title: str
    author: str | None
    century: str
    styles: list[str]
    deities: list[str]
    mortals: list[str]
    museum: str | None
    display_aspect_ratio: float = Field(gt=0)
    review_markdown: str = Field(min_length=1)


class ImmutablePolicyContext(CurationContractModel):
    """Compact fixed identities emphasized to the model."""

    artwork_ids: list[str] = Field(min_length=8, max_length=8)
    room_ids: list[str] = Field(min_length=2, max_length=2)
    final_artwork_id: str = Field(pattern=r"^[0-9a-f]{32}$")


class BaseRevisionContext(CurationContractModel):
    """Verified base identity included in model context."""

    version: int = Field(ge=1, le=9999)
    plan_sha256: Sha256


class CurationContext(CurationContractModel):
    """Complete deterministic user data for the first completion."""

    task: Literal["revise_latest_nymph_plan"] = "revise_latest_nymph_plan"
    history_id: Literal["nymphs"] = "nymphs"
    base_revision: BaseRevisionContext
    candidate_version: int = Field(ge=2, le=9999)
    instruction: str
    immutable_policy: ImmutablePolicyContext
    base_plan: MuseumPlan
    artworks: list[CuratorArtwork] = Field(min_length=8, max_length=8)


class ReportHistoryIdentity(CurationContractModel):
    """History identities pinned by one proposal."""

    history_id: Literal["nymphs"] = "nymphs"
    base_version: int = Field(ge=1, le=9998)
    base_plan_sha256: Sha256
    candidate_version: int = Field(ge=2, le=9999)


class CatalogIdentity(CurationContractModel):
    """Exact catalog bytes used to validate and prompt."""

    size: int = Field(ge=0)
    sha256: Sha256


AttemptOutcome = Literal[
    "schema_error",
    "policy_error",
    "validation_error",
    "no_changes",
    "success",
]


class CurationAttempt(CurationContractModel):
    """Safe audit data for one returned completion."""

    number: int = Field(ge=1, le=5)
    outcome: AttemptOutcome
    response_sha256: Sha256
    returned_model: str | None = Field(default=None, min_length=1, max_length=200)
    usage: TokenUsage
    issue_codes: list[str]

    @field_validator("returned_model")
    @classmethod
    def attempt_model_is_safe(cls, value: str | None) -> str | None:
        """Reject controls from provider model identifiers."""
        return _printable_identifier(value) if value is not None else None

    @model_validator(mode="after")
    def issue_codes_match_outcome(self) -> Self:
        """Keep audit issues sorted, unique and absent on success."""
        if self.issue_codes != sorted(set(self.issue_codes)):
            raise ValueError("issue_codes must be sorted and unique")
        if (self.outcome == "success") == bool(self.issue_codes):
            raise ValueError("success must have no issue codes and failures must have issues")
        return self


class ProposalArtifacts(CurationContractModel):
    """Descriptors for proposal files other than the report."""

    plan: ArtifactDescriptor
    json_diff: ArtifactDescriptor
    markdown_diff: ArtifactDescriptor

    @model_validator(mode="after")
    def exact_paths(self) -> Self:
        """Pin the proposal aggregate filenames."""
        if (
            self.plan.path != "museum-plan.json"
            or self.json_diff.path != "candidate-diff.json"
            or self.markdown_diff.path != "candidate-diff.md"
        ):
            raise ValueError("proposal artifact paths are not canonical")
        return self


class CurationReport(CurationContractModel):
    """Self-hashed audit report for one successful proposal."""

    schema_version: Literal["1.0"] = "1.0"
    report_sha256: Sha256
    prompt_template_version: Literal["nymph-revision-v1"] = "nymph-revision-v1"
    policy_version: Literal["nymph-fixed-corpus-v1"] = "nymph-fixed-corpus-v1"
    history: ReportHistoryIdentity
    catalog: CatalogIdentity
    instruction_sha256: Sha256
    context_sha256: Sha256
    initial_messages_sha256: Sha256
    requested_model: str = Field(min_length=1, max_length=200)
    attempts: list[CurationAttempt] = Field(min_length=1, max_length=5)
    artifacts: ProposalArtifacts

    _model_is_safe = field_validator("requested_model")(_printable_identifier)

    @model_validator(mode="after")
    def attempts_are_contiguous_and_finish_successfully(self) -> Self:
        """Require one contiguous attempt sequence ending in success."""
        expected = list(range(1, len(self.attempts) + 1))
        if [attempt.number for attempt in self.attempts] != expected:
            raise ValueError("attempt numbers must be contiguous")
        if self.attempts[-1].outcome != "success" or any(
            attempt.outcome == "success" for attempt in self.attempts[:-1]
        ):
            raise ValueError("only the final attempt may be successful")
        return self


class CurationDryRun(CurationContractModel):
    """Observable result from local-only proposal preparation."""

    history_id: Literal["nymphs"]
    base_version: int
    base_plan_sha256: Sha256
    candidate_version: int
    artwork_count: Literal[8]
    context_size: int = Field(ge=0)
    requested_model: str | None
    output_path: Path


class CurationResult(CurationContractModel):
    """Observable successful proposal result."""

    output_path: Path
    plan: MuseumPlan
    diff: PlanDiff
    report: CurationReport


def normalize_instruction(value: str) -> str:
    """Normalize line endings and reject unsafe/oversized instructions."""
    normalized = value.replace("\r\n", "\n").replace("\r", "\n").strip()
    if not normalized:
        raise ValueError("instruction must not be blank")
    if len(normalized) > 4000:
        raise ValueError("instruction must contain at most 4000 code points")
    for character in normalized:
        if character in {"\n", "\t"}:
            continue
        if unicodedata.category(character).startswith("C"):
            raise ValueError("instruction contains a forbidden control character")
    return normalized
