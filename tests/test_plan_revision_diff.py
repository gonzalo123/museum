"""Pure semantic JSON and Markdown plan diff tests."""

from virtual_museum.planning.models import MuseumPlan
from virtual_museum.planning.revisions.diff import create_plan_diff
from virtual_museum.planning.revisions.markdown import render_plan_diff_markdown

from .plan_fixture import build_two_room_plan
from .revision_fixture import metadata_only_revision, revised_plan


def test_diff_uses_stable_entities_and_fixed_category_order() -> None:
    before = build_two_room_plan()
    after = revised_plan(before)

    diff = create_plan_diff(
        before,
        after,
        history_id="synthetic",
        before_sha256="1" * 64,
        after_sha256="2" * 64,
    )

    assert [
        (change.category, change.entity_id, change.field, change.kind) for change in diff.changes
    ] == [
        ("plan", "museum", "thesis", "replace"),
        ("room", "room-one", "title", "replace"),
        ("artwork", "a" * 32, "position", "move"),
    ]
    assert diff.summary.total == 3
    assert diff.summary.plan == diff.summary.room == diff.summary.artwork == 1
    assert diff.summary.request == diff.summary.connection == diff.summary.route == 0


def test_nonsemantic_set_order_and_version_are_ignored() -> None:
    before = build_two_room_plan()
    after = metadata_only_revision(before)

    diff = create_plan_diff(
        before,
        after,
        history_id="synthetic",
        before_sha256="1" * 64,
        after_sha256="2" * 64,
    )

    assert diff.changes == []
    assert diff.summary.total == 0


def test_reverse_diff_swaps_values() -> None:
    before = build_two_room_plan()
    after = revised_plan(before)

    reverse = create_plan_diff(
        after,
        before,
        history_id="synthetic",
        before_sha256="2" * 64,
        after_sha256="1" * 64,
    )

    thesis = next(change for change in reverse.changes if change.field == "thesis")
    assert thesis.before == after.thesis
    assert thesis.after == before.thesis


def test_markdown_escapes_plan_text_and_is_deterministic() -> None:
    before = build_two_room_plan()
    payload = revised_plan(before).model_dump(mode="json")
    payload["thesis"] = "Cambio | <script> `code`\\line"
    after = MuseumPlan.model_validate(payload)
    diff = create_plan_diff(
        before,
        after,
        history_id="synthetic",
        before_sha256="1" * 64,
        after_sha256="2" * 64,
    )

    first = render_plan_diff_markdown(diff)

    assert first == render_plan_diff_markdown(diff)
    assert first.endswith("\n")
    assert "<script>" not in first
    assert "&lt;script&gt;" in first
    assert "\\|" in first
