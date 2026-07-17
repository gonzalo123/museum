"""CLI coverage for immutable MuseumPlan revision histories."""

import json
from pathlib import Path

import pytest

from virtual_museum.cli import main
from virtual_museum.planning.revisions.serialization import canonical_json_bytes

from .revision_fixture import revised_plan, write_revision_inputs


def test_revisions_cli_init_add_list_and_diff(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    plan_path, catalog_path, plan = write_revision_inputs(tmp_path)
    history = tmp_path / "history"

    assert (
        main(
            [
                "revisions",
                "init",
                "--history",
                str(history),
                "--history-id",
                "synthetic",
                "--plan",
                str(plan_path),
                "--catalog",
                str(catalog_path),
            ]
        )
        == 0
    )
    init_output = capsys.readouterr().out
    assert 'Initialized plan history "synthetic" at revision 1.' in init_output
    assert "Blender adapter compatibility was not evaluated." in init_output

    candidate = tmp_path / "candidate.json"
    candidate.write_bytes(canonical_json_bytes(revised_plan(plan)))
    assert (
        main(
            [
                "revisions",
                "add",
                "--history",
                str(history),
                "--candidate",
                str(candidate),
                "--catalog",
                str(catalog_path),
                "--message",
                "Refine room one",
            ]
        )
        == 0
    )
    add_output = capsys.readouterr().out
    assert "Accepted plan revision v0002." in add_output
    assert "diffs/v0001-to-v0002.json" in add_output
    assert "diffs/v0001-to-v0002.md" in add_output

    assert main(["revisions", "list", "--history", str(history)]) == 0
    list_output = capsys.readouterr().out.splitlines()
    assert len(list_output) == 2
    assert list_output[0].startswith("v0001 ")
    assert list_output[0].endswith(" Initial accepted plan")
    assert list_output[1].startswith("v0002 ")
    assert list_output[1].endswith(" Refine room one")

    assert (
        main(
            [
                "revisions",
                "diff",
                "--history",
                str(history),
                "--from",
                "1",
                "--to",
                "2",
                "--format",
                "json",
            ]
        )
        == 0
    )
    diff_json = json.loads(capsys.readouterr().out)
    assert diff_json["history_id"] == "synthetic"
    assert diff_json["from_revision"]["version"] == 1
    assert diff_json["to_revision"]["version"] == 2
    assert diff_json["summary"]["total"] == 3

    assert (
        main(
            [
                "revisions",
                "diff",
                "--history",
                str(history),
                "--from",
                "2",
                "--to",
                "1",
            ]
        )
        == 0
    )
    assert capsys.readouterr().out.startswith("# Plan diff v0002 → v0001\n")


def test_revisions_cli_reports_expected_failure_on_stderr(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    history = tmp_path / "missing"

    assert main(["revisions", "list", "--history", str(history)]) == 1

    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err.startswith("Plan revision failed:\n")
    assert "- HISTORY_NOT_FOUND:" in captured.err
