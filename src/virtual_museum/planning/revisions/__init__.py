"""Immutable MuseumPlan histories and semantic diffs."""

from virtual_museum.planning.revisions.diff import create_plan_diff
from virtual_museum.planning.revisions.errors import PlanRevisionError
from virtual_museum.planning.revisions.models import PlanDiff, RevisionHistoryManifest
from virtual_museum.planning.revisions.service import (
    DEFAULT_HISTORY_PATH,
    accept_revision,
    diff_revisions,
    initialize_history,
    list_revisions,
)

__all__ = [
    "DEFAULT_HISTORY_PATH",
    "PlanDiff",
    "PlanRevisionError",
    "RevisionHistoryManifest",
    "accept_revision",
    "create_plan_diff",
    "diff_revisions",
    "initialize_history",
    "list_revisions",
]
