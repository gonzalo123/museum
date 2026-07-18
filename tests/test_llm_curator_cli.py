"""CLI tests for local LLM curation preparation and presentation."""

import sys
from pathlib import Path

import pytest

from cli import build_parser, main
from curator.llm.service import curate_nymph_revision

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
) -> None:
    history, catalog, _ = write_nymph_history(tmp_path)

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
    assert "Model: eu.anthropic.claude-sonnet-5" in output
    assert "boto3" not in sys.modules


def test_curate_without_model_uses_sonnet_default() -> None:
    arguments = build_parser().parse_args(
        [
            "curate",
            "--instruction",
            INSTRUCTION,
        ]
    )

    assert arguments.model == "eu.anthropic.claude-sonnet-5"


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
    monkeypatch.setattr("cli.curate_nymph_revision", lambda **kwargs: result)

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
