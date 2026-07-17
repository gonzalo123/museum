"""Opt-in live-provider acceptance for spec 009."""

import os
from pathlib import Path

import pytest

from virtual_museum.curator.llm.service import curate_nymph_revision
from virtual_museum.planning.revisions.repository import load_history


@pytest.mark.llm_integration
def test_real_provider_generates_unaccepted_nymph_proposal(tmp_path: Path) -> None:
    if os.environ.get("RUN_LLM_INTEGRATION") != "1":
        pytest.skip("set RUN_LLM_INTEGRATION=1 and Bedrock configuration")
    model = os.environ.get("MUSEUM_LLM_MODEL")
    if not model:
        pytest.skip("set MUSEUM_LLM_MODEL, AWS_PROFILE and AWS_REGION")
    history = Path("output/plans/nymphs")
    catalog = Path("output/catalog.json")
    if not history.is_dir() or not catalog.is_file():
        pytest.skip("generate the accepted nymph history and catalog first")
    before = {
        path.relative_to(history): path.read_bytes()
        for path in history.rglob("*")
        if path.is_file()
    }
    base_version = load_history(history).manifest.latest_version

    result = curate_nymph_revision(
        history_path=history,
        catalog_path=catalog,
        instruction=(
            "Reformula la tesis para destacar la agencia colectiva y crea un contraste "
            "atmosférico más claro entre ambas salas sin cambiar las obras."
        ),
        model=model,
        output_path=tmp_path / "proposal",
    )

    assert result.diff.summary.total >= 2
    assert (tmp_path / "proposal/curation-report.json").is_file()
    assert result.plan.plan_version == base_version + 1
    assert before == {
        path.relative_to(history): path.read_bytes()
        for path in history.rglob("*")
        if path.is_file()
    }
