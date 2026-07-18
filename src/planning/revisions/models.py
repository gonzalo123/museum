"""Strict serialized contracts for immutable MuseumPlan histories."""

import re
import unicodedata
from pathlib import PurePosixPath
from typing import Annotated, Literal, Self

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
)

Sha256 = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]
HistoryId = Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9-]{0,62}$")]
ChangeCategory = Literal["plan", "request", "room", "artwork", "connection", "route"]
ChangeKind = Literal["add", "remove", "replace", "move", "reorder"]
type JsonValue = None | bool | int | float | str | list[JsonValue] | dict[str, JsonValue]

_ENCODED_UNSAFE = re.compile(r"%(?:00|2e|2f|5c)", re.IGNORECASE)


class RevisionContractModel(BaseModel):
    """Strict immutable base for revision artifacts."""

    model_config = ConfigDict(
        extra="forbid",
        frozen=True,
        populate_by_name=True,
        strict=True,
        allow_inf_nan=False,
    )


class ExternalArtifactDigest(RevisionContractModel):
    """Hash and byte size for an input intentionally stored outside history."""

    size: int = Field(ge=0)
    sha256: Sha256


class ArtifactDescriptor(RevisionContractModel):
    """One immutable file below a history root."""

    path: str = Field(min_length=1)
    size: int = Field(ge=0)
    sha256: Sha256

    @field_validator("path")
    @classmethod
    def path_is_safe_posix(cls, value: str) -> str:
        """Reject ambiguous, escaped and non-canonical artifact paths."""
        if (
            "\\" in value
            or "\x00" in value
            or "//" in value
            or _ENCODED_UNSAFE.search(value) is not None
        ):
            raise ValueError("artifact path must be a safe canonical POSIX path")
        path = PurePosixPath(value)
        if (
            path.is_absolute()
            or value != path.as_posix()
            or any(part in {"", ".", ".."} for part in path.parts)
        ):
            raise ValueError("artifact path must remain below the history root")
        return value


class AdjacentDiffDescriptor(RevisionContractModel):
    """Published JSON and Markdown diff for one parent/child pair."""

    from_version: int = Field(ge=1, le=9999)
    to_version: int = Field(ge=1, le=9999)
    json_artifact: ArtifactDescriptor = Field(alias="json")
    markdown: ArtifactDescriptor


class RevisionEntry(RevisionContractModel):
    """One accepted immutable plan revision."""

    version: int = Field(ge=1, le=9999)
    parent_version: int | None = Field(default=None, ge=1, le=9999)
    parent_plan_sha256: Sha256 | None = None
    message: str = Field(min_length=1, max_length=160)
    plan: ArtifactDescriptor
    diff_from_parent: AdjacentDiffDescriptor | None = None

    @field_validator("message")
    @classmethod
    def message_is_safe_single_line(cls, value: str) -> str:
        """Normalize messages while excluding controls and multiline metadata."""
        return normalize_revision_message(value)


class RevisionHistoryManifest(RevisionContractModel):
    """Complete integrity manifest for one linear plan history."""

    schema_version: Literal["1.0"] = "1.0"
    manifest_sha256: Sha256
    history_id: HistoryId
    plan_schema_version: Literal["1.0"] = "1.0"
    catalog: ExternalArtifactDigest
    latest_version: int = Field(ge=1, le=9999)
    revisions: list[RevisionEntry] = Field(min_length=1, max_length=9999)

    @model_validator(mode="after")
    def chain_is_contiguous(self) -> Self:
        """Enforce the complete parent chain and canonical artifact names."""
        expected_versions = list(range(1, self.latest_version + 1))
        if [revision.version for revision in self.revisions] != expected_versions:
            raise ValueError("revision versions must be contiguous through latest_version")
        paths: list[str] = []
        for index, revision in enumerate(self.revisions):
            version = index + 1
            expected_plan = f"revisions/museum-plan.v{version:04d}.json"
            if revision.plan.path != expected_plan:
                raise ValueError(f"revision {version} plan path is not canonical")
            paths.append(revision.plan.path)
            if version == 1:
                if (
                    revision.parent_version is not None
                    or revision.parent_plan_sha256 is not None
                    or revision.diff_from_parent is not None
                ):
                    raise ValueError("revision 1 must not have a parent or diff")
                continue
            parent = self.revisions[index - 1]
            diff = revision.diff_from_parent
            if (
                revision.parent_version != version - 1
                or revision.parent_plan_sha256 != parent.plan.sha256
                or diff is None
                or diff.from_version != version - 1
                or diff.to_version != version
            ):
                raise ValueError(f"revision {version} parent chain is inconsistent")
            expected_json = f"diffs/v{version - 1:04d}-to-v{version:04d}.json"
            expected_markdown = f"diffs/v{version - 1:04d}-to-v{version:04d}.md"
            if diff.json_artifact.path != expected_json or diff.markdown.path != expected_markdown:
                raise ValueError(f"revision {version} diff paths are not canonical")
            paths.extend((diff.json_artifact.path, diff.markdown.path))
        if len(paths) != len(set(paths)):
            raise ValueError("history artifact paths must be unique")
        return self


class RevisionIdentity(RevisionContractModel):
    """Version and exact plan hash pinned in a diff."""

    version: int = Field(ge=1, le=9999)
    plan_sha256: Sha256


class DiffSummary(RevisionContractModel):
    """Zero-inclusive counts for every semantic category."""

    total: int = Field(ge=0)
    plan: int = Field(ge=0)
    request: int = Field(ge=0)
    room: int = Field(ge=0)
    artwork: int = Field(ge=0)
    connection: int = Field(ge=0)
    route: int = Field(ge=0)


class PlanChange(RevisionContractModel):
    """One stable-ID semantic difference between validated plans."""

    category: ChangeCategory
    kind: ChangeKind
    entity_id: str = Field(min_length=1)
    field: str = Field(min_length=1)
    before: JsonValue
    after: JsonValue

    @model_validator(mode="after")
    def add_remove_sides_are_coherent(self) -> Self:
        """Require the absent side for entity addition and removal."""
        if self.kind == "add" and (self.before is not None or self.after is None):
            raise ValueError("add changes require only an after value")
        if self.kind == "remove" and (self.before is None or self.after is not None):
            raise ValueError("remove changes require only a before value")
        return self


class PlanDiff(RevisionContractModel):
    """Deterministic domain-aware comparison of two plan revisions."""

    schema_version: Literal["1.0"] = "1.0"
    history_id: HistoryId
    from_revision: RevisionIdentity
    to_revision: RevisionIdentity
    summary: DiffSummary
    changes: list[PlanChange] = Field(default_factory=list)

    @model_validator(mode="after")
    def summary_matches_changes(self) -> Self:
        """Reject summaries that disagree with their serialized changes."""
        if self.from_revision.version == self.to_revision.version:
            raise ValueError("diff revisions must be distinct")
        counts = {category: 0 for category in CATEGORY_ORDER}
        for change in self.changes:
            counts[change.category] += 1
        expected = DiffSummary(total=len(self.changes), **counts)
        if self.summary != expected:
            raise ValueError("diff summary does not match changes")
        return self


CATEGORY_ORDER: tuple[ChangeCategory, ...] = (
    "plan",
    "request",
    "room",
    "artwork",
    "connection",
    "route",
)


def normalize_revision_message(value: str) -> str:
    """Return one trimmed printable revision message."""
    normalized = value.strip()
    if not normalized:
        raise ValueError("revision message must not be blank")
    if len(normalized) > 160:
        raise ValueError("revision message must contain at most 160 code points")
    if any(unicodedata.category(character).startswith("C") for character in normalized):
        raise ValueError("revision message must be a printable single line")
    return normalized
