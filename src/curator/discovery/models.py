"""Strict contracts for AI-assisted exhibition discovery."""

from pathlib import Path
from typing import Literal, Self

from pydantic import Field, field_validator, model_validator

from curator.llm.models import (
    CatalogIdentity,
    CurationContractModel,
    TokenUsage,
)
from planning.models import MuseumPlan, Slug


class DiscoveryConstraints(CurationContractModel):
    """User-selected bounds for one discovery chain."""

    century: str = Field(min_length=1, max_length=20)
    artwork_count: int = Field(ge=1, le=24)
    room_count: int = Field(ge=1, le=2)
    candidate_count: int = Field(ge=1, le=40)

    @field_validator("century")
    @classmethod
    def normalize_century(cls, value: str) -> str:
        normalized = value.strip().upper()
        if not normalized:
            raise ValueError("century must not be blank")
        return normalized

    @model_validator(mode="after")
    def enough_candidates(self) -> Self:
        if self.candidate_count < self.artwork_count:
            raise ValueError("candidate_count must be at least artwork_count")
        return self


class CandidateResearch(CurationContractModel):
    """Bedrock's catalog-grounded research result."""

    schema_version: Literal["1.0"] = "1.0"
    working_title: str = Field(min_length=1, max_length=160)
    thesis_direction: str = Field(min_length=1, max_length=1200)
    candidate_artwork_ids: list[str] = Field(min_length=1, max_length=40)

    @model_validator(mode="after")
    def candidate_ids_are_unique(self) -> Self:
        if len(self.candidate_artwork_ids) != len(set(self.candidate_artwork_ids)):
            raise ValueError("candidate artwork IDs must be unique")
        return self


class ProposedExhibition(CurationContractModel):
    """Model response for the human-reviewable exhibition proposal."""

    schema_version: Literal["1.0"] = "1.0"
    slug: Slug
    theme: str = Field(min_length=1, max_length=2000)
    summary: str = Field(min_length=1, max_length=280)
    curatorial_rationale: str = Field(min_length=1, max_length=4000)
    plan: MuseumPlan


class ExhibitionProposal(CurationContractModel):
    """Complete immutable proposal stored on disk."""

    schema_version: Literal["1.0"] = "1.0"
    iteration: int = Field(ge=1, le=9999)
    slug: Slug
    theme: str = Field(min_length=1, max_length=2000)
    instruction: str = Field(min_length=1, max_length=2000)
    summary: str = Field(min_length=1, max_length=280)
    curatorial_rationale: str = Field(min_length=1, max_length=4000)
    research: CandidateResearch
    plan: MuseumPlan


class ProposalArtifact(CurationContractModel):
    """Digest of one proposal artifact."""

    path: str = Field(pattern=r"^[a-z0-9][a-z0-9.-]*$")
    size: int = Field(gt=0)
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")


class DiscoveryAttempt(CurationContractModel):
    """Safe audit metadata for one Bedrock completion attempt."""

    stage: Literal["research", "proposal", "refinement"]
    number: int = Field(ge=1, le=5)
    outcome: Literal["success", "schema_error", "policy_error", "validation_error"]
    response_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    returned_model: str | None = Field(default=None, min_length=1, max_length=200)
    usage: TokenUsage = Field(default_factory=TokenUsage)
    issue_codes: list[str] = Field(default_factory=list)


class DiscoveryReport(CurationContractModel):
    """Integrity and provenance record for one proposal iteration."""

    schema_version: Literal["1.0"] = "1.0"
    report_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    slug: Slug
    iteration: int = Field(ge=1, le=9999)
    theme_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    instruction_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    parent_proposal_sha256: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    catalog: CatalogIdentity
    constraints: DiscoveryConstraints
    requested_model: str = Field(min_length=1, max_length=200)
    attempts: list[DiscoveryAttempt] = Field(min_length=1)
    proposal: ProposalArtifact
    markdown: ProposalArtifact


class DiscoveryResult(CurationContractModel):
    """Published proposal returned by discover/refine."""

    output_path: Path
    proposal: ExhibitionProposal
    report: DiscoveryReport


class DiscoveryDryRun(CurationContractModel):
    """Local validation result that performs no provider call or write."""

    output_path: Path
    slug: Slug
    theme: str
    requested_model: str | None
    eligible_artworks: int = Field(ge=0)
    constraints: DiscoveryConstraints


class AcceptedExhibition(CurationContractModel):
    """Paths created by accepting a discovery proposal."""

    slug: Slug
    history_path: Path
    plan_path: Path
    cover_path: Path
    registry_path: Path
