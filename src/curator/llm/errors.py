"""Stable safe failures for LLM curation."""

from typing import Literal

from pydantic import BaseModel, ConfigDict

CurationErrorCode = Literal[
    "CURATION_CONFIG_ERROR",
    "CURATION_SCOPE_ERROR",
    "CURATION_CONTEXT_ERROR",
    "CURATION_PROVIDER_UNAVAILABLE",
    "CURATION_PROVIDER_ERROR",
    "CURATION_RESPONSE_ERROR",
    "CURATION_POLICY_ERROR",
    "CURATION_EXHAUSTED",
    "CURATION_STALE_BASE",
    "CURATION_OUTPUT_EXISTS",
    "CURATION_BUSY",
    "CURATION_TRANSACTION_ERROR",
]


class CurationIssue(BaseModel):
    """One safe deterministic curation issue."""

    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    code: str
    message: str
    location: str | None = None
    entity_id: str | None = None


class CurationError(ValueError):
    """One or more expected failures from curation."""

    def __init__(self, issues: CurationIssue | list[CurationIssue]) -> None:
        values = [issues] if isinstance(issues, CurationIssue) else issues
        self.issues = tuple(values)
        super().__init__("; ".join(f"{issue.code}: {issue.message}" for issue in self.issues))


def curation_error(code: CurationErrorCode, message: str) -> CurationError:
    """Construct one expected curation error."""
    return CurationError(CurationIssue(code=code, message=message))
