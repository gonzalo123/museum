"""Service, repair and proposal repository tests for spec 009."""

import os
from pathlib import Path

import pytest

from virtual_museum.catalog.models import Catalog
from virtual_museum.curator.llm.errors import CurationError, curation_error
from virtual_museum.curator.llm.models import (
    CompletionRequest,
    CompletionResponse,
    TokenUsage,
)
from virtual_museum.curator.llm.repository import verify_proposal
from virtual_museum.curator.llm.service import (
    curate_nymph_revision,
    prepare_nymph_revision,
)
from virtual_museum.planning.revisions.service import accept_revision

from .llm_fixture import (
    INSTRUCTION,
    FakeCompletionProvider,
    candidate_plan,
    completion,
    instruction_only_plan,
    write_nymph_history,
)


def test_dry_run_is_local_and_happy_path_publishes_verified_proposal(tmp_path: Path) -> None:
    history, catalog_path, base = write_nymph_history(tmp_path)
    output = tmp_path / "proposal"
    before = _tree_bytes(history)

    dry_run = prepare_nymph_revision(
        history_path=history,
        catalog_path=catalog_path,
        instruction=INSTRUCTION,
        output_path=output,
    )
    provider = FakeCompletionProvider(completion(candidate_plan(base)))
    result = curate_nymph_revision(
        history_path=history,
        catalog_path=catalog_path,
        instruction=INSTRUCTION,
        model="fake/model",
        output_path=output,
        provider=provider,
    )

    assert dry_run.candidate_version == 2
    assert dry_run.requested_model is None
    assert result.plan.plan_version == 2
    assert result.report.report_sha256 != "0" * 64
    assert {path.name for path in output.iterdir()} == {
        "museum-plan.json",
        "candidate-diff.json",
        "candidate-diff.md",
        "curation-report.json",
    }
    assert (
        verify_proposal(
            output,
            base_plan=base,
            base_plan_sha256=result.diff.from_revision.plan_sha256,
            catalog=_load_catalog(catalog_path),
            catalog_bytes=catalog_path.read_bytes(),
        )
        == result.report
    )
    assert _tree_bytes(history) == before
    assert len(provider.requests) == 1


def test_invalid_response_is_repaired_and_preview_matches_acceptance(tmp_path: Path) -> None:
    history, catalog_path, base = write_nymph_history(tmp_path)
    output = tmp_path / "proposal"
    invalid = CompletionResponse(
        content="not json",
        returned_model="fake/model",
        usage=TokenUsage(),
    )
    provider = FakeCompletionProvider(invalid, completion(candidate_plan(base)))

    result = curate_nymph_revision(
        history_path=history,
        catalog_path=catalog_path,
        instruction=INSTRUCTION,
        model="fake/model",
        output_path=output,
        provider=provider,
    )

    assert [attempt.outcome for attempt in result.report.attempts] == [
        "schema_error",
        "success",
    ]
    assert len(provider.requests[1].messages) == 4
    assert "PLAN_SCHEMA_ERROR" in provider.requests[1].messages[-1].content

    accept_revision(
        history,
        output / "museum-plan.json",
        catalog_path,
        message="Accept generated revision",
    )
    assert (history / "diffs/v0001-to-v0002.json").read_bytes() == (
        output / "candidate-diff.json"
    ).read_bytes()
    assert (history / "diffs/v0001-to-v0002.md").read_bytes() == (
        output / "candidate-diff.md"
    ).read_bytes()


def test_instruction_only_responses_exhaust_without_output(tmp_path: Path) -> None:
    history, catalog_path, base = write_nymph_history(tmp_path)
    output = tmp_path / "proposal"
    response = completion(instruction_only_plan(base))
    provider = FakeCompletionProvider(response, response)

    with pytest.raises(CurationError, match="CURATION_EXHAUSTED") as captured:
        curate_nymph_revision(
            history_path=history,
            catalog_path=catalog_path,
            instruction=INSTRUCTION,
            model="fake/model",
            output_path=output,
            max_attempts=2,
            provider=provider,
        )

    assert len(provider.requests) == 2
    assert any(issue.code == "NO_SUBSTANTIVE_CHANGES" for issue in captured.value.issues)
    assert not output.exists()
    assert not (tmp_path / ".proposal.lock").exists()


def test_provider_failure_and_existing_output_do_not_retry(tmp_path: Path) -> None:
    history, catalog_path, base = write_nymph_history(tmp_path)
    provider = FakeCompletionProvider(
        curation_error("CURATION_PROVIDER_ERROR", "provider request failed")
    )
    output = tmp_path / "proposal"

    with pytest.raises(CurationError, match="CURATION_PROVIDER_ERROR"):
        curate_nymph_revision(
            history_path=history,
            catalog_path=catalog_path,
            instruction=INSTRUCTION,
            model="fake/model",
            output_path=output,
            provider=provider,
        )
    assert len(provider.requests) == 1
    assert not output.exists()

    output.mkdir()
    untouched = FakeCompletionProvider(completion(candidate_plan(base)))
    with pytest.raises(CurationError, match="CURATION_OUTPUT_EXISTS"):
        curate_nymph_revision(
            history_path=history,
            catalog_path=catalog_path,
            instruction=INSTRUCTION,
            model="fake/model",
            output_path=output,
            provider=untouched,
        )
    assert untouched.requests == []


def test_environment_model_is_used_when_argument_is_absent(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    history, catalog_path, base = write_nymph_history(tmp_path)
    provider = FakeCompletionProvider(completion(candidate_plan(base)))
    monkeypatch.setenv("MUSEUM_LLM_MODEL", "fake/environment-model")

    curate_nymph_revision(
        history_path=history,
        catalog_path=catalog_path,
        instruction=INSTRUCTION,
        output_path=tmp_path / "proposal",
        provider=provider,
    )

    assert provider.requests[0].model == "fake/environment-model"


def test_catalog_change_during_completion_rejects_stale_proposal(tmp_path: Path) -> None:
    history, catalog_path, base = write_nymph_history(tmp_path)
    output = tmp_path / "proposal"

    class MutatingProvider:
        def complete(self, request: CompletionRequest) -> CompletionResponse:
            catalog_path.write_bytes(catalog_path.read_bytes() + b" ")
            return completion(candidate_plan(base))

    with pytest.raises(CurationError, match="CURATION_STALE_BASE"):
        curate_nymph_revision(
            history_path=history,
            catalog_path=catalog_path,
            instruction=INSTRUCTION,
            model="fake/model",
            output_path=output,
            provider=MutatingProvider(),
        )
    assert not output.exists()


def test_tampering_and_active_lock_are_rejected(tmp_path: Path) -> None:
    history, catalog_path, base = write_nymph_history(tmp_path)
    output = tmp_path / "proposal"
    result = curate_nymph_revision(
        history_path=history,
        catalog_path=catalog_path,
        instruction=INSTRUCTION,
        model="fake/model",
        output_path=output,
        provider=FakeCompletionProvider(completion(candidate_plan(base))),
    )
    markdown = output / "candidate-diff.md"
    markdown.write_bytes(markdown.read_bytes() + b"tampered\n")
    with pytest.raises(CurationError, match="digest differs"):
        verify_proposal(
            output,
            base_plan=base,
            base_plan_sha256=result.diff.from_revision.plan_sha256,
            catalog=_load_catalog(catalog_path),
            catalog_bytes=catalog_path.read_bytes(),
        )

    locked_output = tmp_path / "locked"
    (tmp_path / ".locked.lock").write_bytes(b"")
    untouched = FakeCompletionProvider(completion(candidate_plan(base)))
    with pytest.raises(CurationError, match="CURATION_BUSY"):
        curate_nymph_revision(
            history_path=history,
            catalog_path=catalog_path,
            instruction=INSTRUCTION,
            model="fake/model",
            output_path=locked_output,
            provider=untouched,
        )
    assert untouched.requests == []
    assert (tmp_path / ".locked.lock").exists()


def test_publication_failure_cleans_staging_and_lock(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    history, catalog_path, base = write_nymph_history(tmp_path)
    output = tmp_path / "proposal"

    def fail_replace(source: Path, destination: Path) -> None:
        raise OSError("injected")

    monkeypatch.setattr(os, "replace", fail_replace)
    with pytest.raises(CurationError, match="CURATION_TRANSACTION_ERROR"):
        curate_nymph_revision(
            history_path=history,
            catalog_path=catalog_path,
            instruction=INSTRUCTION,
            model="fake/model",
            output_path=output,
            provider=FakeCompletionProvider(completion(candidate_plan(base))),
        )
    assert not output.exists()
    assert not (tmp_path / ".proposal.lock").exists()
    assert not list(tmp_path.glob(".proposal.staging-*"))


def _load_catalog(path: Path) -> Catalog:
    return Catalog.model_validate_json(path.read_bytes(), strict=True)


def _tree_bytes(root: Path) -> dict[Path, bytes]:
    return {
        path.relative_to(root): path.read_bytes()
        for path in sorted(root.rglob("*"))
        if path.is_file()
    }
