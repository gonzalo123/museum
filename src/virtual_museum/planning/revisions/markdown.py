"""Deterministic safe Markdown rendering for semantic plan diffs."""

import json

from virtual_museum.planning.revisions.models import CATEGORY_ORDER, JsonValue, PlanDiff

_HEADINGS = {
    "plan": "Plan",
    "request": "Request",
    "room": "Rooms",
    "artwork": "Artworks",
    "connection": "Connections",
    "route": "Route",
}


def render_plan_diff_markdown(diff: PlanDiff) -> str:
    """Render a complete diff without raw HTML or locale-dependent formatting."""
    lines = [
        f"# Plan diff v{diff.from_revision.version:04d} → v{diff.to_revision.version:04d}",
        "",
        f"History: `{_escape_code(diff.history_id)}`",
        (f"From: `v{diff.from_revision.version:04d}` (`{diff.from_revision.plan_sha256}`)"),
        f"To: `v{diff.to_revision.version:04d}` (`{diff.to_revision.plan_sha256}`)",
        "",
        "## Summary",
        "",
        "| Category | Changes |",
        "|---|---:|",
        f"| Total | {diff.summary.total} |",
    ]
    for category in CATEGORY_ORDER:
        lines.append(f"| {_HEADINGS[category]} | {getattr(diff.summary, category)} |")
    for category in CATEGORY_ORDER:
        changes = [change for change in diff.changes if change.category == category]
        if not changes:
            continue
        lines.extend(
            (
                "",
                f"## {_HEADINGS[category]}",
                "",
                "| Change | Identity | Field | Before | After |",
                "|---|---|---|---|---|",
            )
        )
        for change in changes:
            lines.append(
                "| "
                + " | ".join(
                    (
                        _escape_table(change.kind),
                        _escape_table(change.entity_id),
                        _escape_table(change.field),
                        _format_value(change.before),
                        _format_value(change.after),
                    )
                )
                + " |"
            )
    return "\n".join(lines) + "\n"


def _format_value(value: JsonValue) -> str:
    serialized = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return _escape_table(serialized)


def _escape_code(value: str) -> str:
    return value.replace("\\", "\\\\").replace("`", "\\`")


def _escape_table(value: str) -> str:
    return (
        value.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace("\\", "\\\\")
        .replace("|", "\\|")
        .replace("`", "\\`")
        .replace("\r", "\\r")
        .replace("\n", "\\n")
    )
