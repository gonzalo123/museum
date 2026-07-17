"""CLI tests for local LLM curation preparation and presentation."""

import sys
from pathlib import Path

import pytest

from virtual_museum.cli import main
from virtual_museum.curator.llm.service import curate_nymph_revision

from .llm_fixture import (
    INSTRUCTION,
    FakeCompletionProvider,
    candidate_plan,
    completion,
    write_nymph_history,
)


def test_curate_dry_run_needs_no_model_or_provider(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    history, catalog, _ = write_nymph_history(tmp_path)
    monkeypatch.delenv("MUSEUM_LLM_MODEL", raising=False)

    exit_code = main(
        [
            "curate",
            "--history",
            str(history),
            "--catalog",
            str(catalog),
            "--instruction",
            INSTRUCTION,
            "--output",
            str(tmp_path / "proposal"),
            "--dry-run",
        ]
    )

    assert exit_code == 0
    output = capsys.readouterr().out
    assert 'Valid curation dry run for history "nymphs": v0001 -> v0002.' in output
    assert "Context: 8 artwork(s)" in output
    assert "Model: not configured" in output
    assert "boto3" not in sys.modules


def test_curate_without_model_fails_safely(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    history, catalog, _ = write_nymph_history(tmp_path)
    monkeypatch.delenv("MUSEUM_LLM_MODEL", raising=False)

    exit_code = main(
        [
            "curate",
            "--history",
            str(history),
            "--catalog",
            str(catalog),
            "--instruction",
            INSTRUCTION,
            "--output",
            str(tmp_path / "proposal"),
        ]
    )

    captured = capsys.readouterr()
    assert exit_code == 1
    assert captured.out == ""
    assert captured.err.startswith("Curation failed:\n- CURATION_CONFIG_ERROR:")


def test_curate_success_output_emphasizes_unaccepted_candidate(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    history, catalog, base = write_nymph_history(tmp_path)
    result = curate_nymph_revision(
        history_path=history,
        catalog_path=catalog,
        instruction=INSTRUCTION,
        model="fake/model",
        output_path=tmp_path / "proposal",
        provider=FakeCompletionProvider(completion(candidate_plan(base))),
    )
    monkeypatch.setattr("virtual_museum.cli.curate_nymph_revision", lambda **kwargs: result)

    assert (
        main(
            [
                "curate",
                "--history",
                str(history),
                "--catalog",
                str(catalog),
                "--instruction",
                INSTRUCTION,
                "--model",
                "fake/model",
                "--output",
                str(tmp_path / "ignored"),
            ]
        )
        == 0
    )
    output = capsys.readouterr().out
    assert "Generated unaccepted candidate v0002" in output
    assert "candidate-diff.md" in output
    assert "accept explicitly with `museum revisions add`" in output
