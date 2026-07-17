"""Transactional history service and integrity verification tests."""

import os
from pathlib import Path

import pytest

from virtual_museum.planning.revisions.errors import PlanRevisionError, revision_error
from virtual_museum.planning.revisions.repository import load_history
from virtual_museum.planning.revisions.serialization import canonical_json_bytes
from virtual_museum.planning.revisions.service import (
    accept_revision,
    diff_revisions,
    initialize_history,
    list_revisions,
)

from .plan_fixture import build_catalog
from .revision_fixture import metadata_only_revision, revised_plan, write_revision_inputs


def test_initialize_append_list_and_reverse_diff(tmp_path: Path) -> None:
    plan_path, catalog_path, plan = write_revision_inputs(tmp_path)
    history = tmp_path / "history"

    initialized = initialize_history(history, "synthetic", plan_path, catalog_path)
    previous = {
        path: content
        for path, content in _history_bytes(history).items()
        if path != Path("manifest.json")
    }
    candidate = tmp_path / "museum-plan.v2.json"
    candidate.write_bytes(canonical_json_bytes(revised_plan(plan)))
    accepted = accept_revision(history, candidate, catalog_path, message="  Refine room one  ")

    assert initialized.revision.version == 1
    assert accepted.revision.version == 2
    assert accepted.revision.message == "Refine room one"
    assert list_revisions(history).latest_version == 2
    assert all((history / path).read_bytes() == content for path, content in previous.items())
    assert diff_revisions(history, 1, 2).summary.total == 3
    assert diff_revisions(history, 2, 1).summary.total == 3
    assert not list(history.parent.glob(".history.*"))


def test_noop_and_catalog_mismatch_preserve_history(tmp_path: Path) -> None:
    plan_path, catalog_path, plan = write_revision_inputs(tmp_path)
    history = tmp_path / "history"
    initialize_history(history, "synthetic", plan_path, catalog_path)
    before = _history_bytes(history)
    noop = tmp_path / "noop.json"
    noop.write_bytes(canonical_json_bytes(metadata_only_revision(plan)))

    with pytest.raises(PlanRevisionError, match="REVISION_NO_CHANGES"):
        accept_revision(history, noop, catalog_path, message="No semantic changes")

    reformatted_catalog = tmp_path / "catalog-reformatted.json"
    reformatted_catalog.write_text(
        build_catalog().model_dump_json(indent=4) + "\n", encoding="utf-8", newline="\n"
    )
    candidate = tmp_path / "candidate.json"
    candidate.write_bytes(canonical_json_bytes(revised_plan(plan)))
    with pytest.raises(PlanRevisionError, match="CATALOG_MISMATCH"):
        accept_revision(history, candidate, reformatted_catalog, message="Valid candidate")
    assert _history_bytes(history) == before


def test_tampered_plan_and_markdown_block_reads(tmp_path: Path) -> None:
    plan_path, catalog_path, plan = write_revision_inputs(tmp_path)
    history = tmp_path / "history"
    initialize_history(history, "synthetic", plan_path, catalog_path)
    candidate = tmp_path / "candidate.json"
    candidate.write_bytes(canonical_json_bytes(revised_plan(plan)))
    accept_revision(history, candidate, catalog_path, message="Revision two")

    markdown = history / "diffs/v0001-to-v0002.md"
    original_markdown = markdown.read_bytes()
    markdown.write_bytes(original_markdown + b"tampered\n")
    with pytest.raises(PlanRevisionError, match="HISTORY_INTEGRITY_ERROR"):
        list_revisions(history)

    markdown.write_bytes(original_markdown)
    assert load_history(history).manifest.latest_version == 2
    stored_plan = history / "revisions/museum-plan.v0002.json"
    stored_plan.write_bytes(stored_plan.read_bytes() + b" ")
    with pytest.raises(PlanRevisionError, match="HISTORY_INTEGRITY_ERROR"):
        list_revisions(history)


def test_active_writer_lock_is_not_removed(tmp_path: Path) -> None:
    plan_path, catalog_path, _ = write_revision_inputs(tmp_path)
    history = tmp_path / "history"
    lock = tmp_path / ".history.lock"
    lock.write_bytes(b"")

    with pytest.raises(PlanRevisionError, match="HISTORY_BUSY"):
        initialize_history(history, "synthetic", plan_path, catalog_path)

    assert lock.exists()


def test_missing_manifest_has_stable_not_found_error(tmp_path: Path) -> None:
    history = tmp_path / "history"
    (history / "revisions").mkdir(parents=True)
    (history / "diffs").mkdir()

    with pytest.raises(PlanRevisionError, match="HISTORY_NOT_FOUND"):
        list_revisions(history)


def test_injected_publication_failure_preserves_history(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    plan_path, catalog_path, plan = write_revision_inputs(tmp_path)
    history = tmp_path / "history"
    initialize_history(history, "synthetic", plan_path, catalog_path)
    before = _history_bytes(history)
    candidate = tmp_path / "candidate.json"
    candidate.write_bytes(canonical_json_bytes(revised_plan(plan)))

    def fail_publish(*args: object, **kwargs: object) -> None:
        raise revision_error("REVISION_TRANSACTION_ERROR", "injected failure")

    monkeypatch.setattr(
        "virtual_museum.planning.revisions.service.publish_staging",
        fail_publish,
    )
    with pytest.raises(PlanRevisionError, match="injected failure"):
        accept_revision(history, candidate, catalog_path, message="Revision two")

    assert _history_bytes(history) == before
    assert not list(history.parent.glob(".history.staging-*"))
    assert not (history.parent / ".history.lock").exists()


def test_publication_failure_after_backup_rolls_back_byte_for_byte(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    plan_path, catalog_path, plan = write_revision_inputs(tmp_path)
    history = tmp_path / "history"
    initialize_history(history, "synthetic", plan_path, catalog_path)
    before = _history_bytes(history)
    candidate = tmp_path / "candidate.json"
    candidate.write_bytes(canonical_json_bytes(revised_plan(plan)))
    real_replace = os.replace
    replace_calls = 0

    def fail_staging_publish(source: Path, destination: Path) -> None:
        nonlocal replace_calls
        replace_calls += 1
        if replace_calls == 2:
            raise OSError("injected publish failure")
        real_replace(source, destination)

    monkeypatch.setattr(os, "replace", fail_staging_publish)

    with pytest.raises(PlanRevisionError, match="REVISION_TRANSACTION_ERROR"):
        accept_revision(history, candidate, catalog_path, message="Revision two")

    assert replace_calls == 3
    assert _history_bytes(history) == before
    assert not list(history.parent.glob(".history.staging-*"))
    assert not (history.parent / ".history.backup").exists()
    assert not (history.parent / ".history.lock").exists()


def _history_bytes(history: Path) -> dict[Path, bytes]:
    return {
        path.relative_to(history): path.read_bytes()
        for path in sorted(history.rglob("*"))
        if path.is_file()
    }
