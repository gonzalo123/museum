"""Stable expected failures for plan revision workflows."""

from dataclasses import dataclass
from typing import Literal

RevisionErrorCode = Literal[
    "HISTORY_NOT_FOUND",
    "HISTORY_ALREADY_EXISTS",
    "HISTORY_BUSY",
    "HISTORY_SCHEMA_ERROR",
    "HISTORY_INTEGRITY_ERROR",
    "HISTORY_PATH_ERROR",
    "CATALOG_MISMATCH",
    "PLAN_SCHEMA_ERROR",
    "PLAN_VALIDATION_ERROR",
    "REVISION_MESSAGE_ERROR",
    "REVISION_VERSION_ERROR",
    "REVISION_NO_CHANGES",
    "REVISION_RANGE_ERROR",
    "REVISION_TRANSACTION_ERROR",
]


@dataclass(frozen=True)
class RevisionIssue:
    """One deterministic user-facing revision failure."""

    code: RevisionErrorCode
    message: str


class PlanRevisionError(ValueError):
    """One or more expected issues that prevent a revision operation."""

    def __init__(self, issues: RevisionIssue | list[RevisionIssue]) -> None:
        values = [issues] if isinstance(issues, RevisionIssue) else issues
        self.issues = tuple(values)
        super().__init__("; ".join(f"{issue.code}: {issue.message}" for issue in self.issues))


def revision_error(code: RevisionErrorCode, message: str) -> PlanRevisionError:
    """Construct a single-issue expected error."""
    return PlanRevisionError(RevisionIssue(code=code, message=message))
