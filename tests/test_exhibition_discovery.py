"""Provider-neutral tests for exhibition discovery, iteration and acceptance."""

from pathlib import Path

import pytest
from PIL import Image

from cli import main
from curator.discovery.models import CandidateResearch, ProposedExhibition
from curator.discovery.repository import verify_proposal
from curator.discovery.service import (
    accept_exhibition_proposal,
    discover_exhibition,
    prepare_exhibition_discovery,
    refine_exhibition,
    suggest_slug,
)
from curator.llm.models import CompletionResponse
from exhibitions.models import AuthoringRegistry
from exhibitions.repository import load_authoring_registry
from exhibitions.serialization import write_model
from planning.models import MuseumPlan
from planning.revisions.serialization import canonical_json_bytes

from .llm_fixture import FakeCompletionProvider
from .plan_fixture import ARTWORK_A, ARTWORK_B, build_catalog, build_two_room_plan

THEME = "Una exposición sobre la figura de Ariadna"


def test_discovery_dry_run_derives_slug_without_provider_or_writes(tmp_path: Path) -> None:
    catalog_path = _write_catalog(tmp_path)
    output = tmp_path / "proposal"

    result = prepare_exhibition_discovery(
        theme=THEME,
        catalog_path=catalog_path,
        candidate_count=2,
        artwork_count=2,
        room_count=2,
        output_path=output,
    )

    assert suggest_slug(THEME) == "ariadna"
    assert result.slug == "ariadna"
    assert result.eligible_artworks == 2
    assert not result.output_path.exists()


def test_discovery_cli_dry_run_uses_uv_entrypoint_contract(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    catalog_path = _write_catalog(tmp_path)
    output = tmp_path / "proposal"

    exit_code = main(
        [
            "exhibitions",
            "discover",
            "--theme",
            THEME,
            "--catalog",
            str(catalog_path),
            "--artwork-count",
            "2",
            "--room-count",
            "2",
            "--candidate-count",
            "2",
            "--output",
            str(output),
            "--dry-run",
        ]
    )

    assert exit_code == 0
    assert "2 eligible artwork(s)" in capsys.readouterr().out


def test_discover_refine_and_accept_materializes_only_selected_iteration(tmp_path: Path) -> None:
    catalog_path = _write_catalog(tmp_path)
    first = _proposed("Ariadna: hilo y abandono", "Una lectura del abandono y la agencia.")
    research = CandidateResearch(
        working_title="Ariadna: hilo y abandono",
        thesis_direction="Contrastar ayuda, abandono y agencia en las imágenes del mito.",
        candidate_artwork_ids=[ARTWORK_A, ARTWORK_B],
    )
    provider = FakeCompletionProvider(_completion(research), _completion(first))
    output = tmp_path / "proposals" / "ariadna" / "v0001"

    discovered = discover_exhibition(
        theme=THEME,
        catalog_path=catalog_path,
        artwork_count=2,
        room_count=2,
        candidate_count=2,
        model="fake/model",
        output_path=output,
        provider=provider,
    )

    assert discovered.output_path == output
    assert {item.name for item in output.iterdir()} == {
        "exhibition-proposal.json",
        "proposal.md",
        "discovery-report.json",
    }
    assert len(provider.requests) == 2
    assert verify_proposal(output, catalog_path=catalog_path).proposal == discovered.proposal

    alternative = _proposed(
        "Ariadna: el hilo propio",
        "La revisión desplaza el centro desde el abandono hacia la capacidad de decidir.",
    )
    refined = refine_exhibition(
        proposal_path=output,
        instruction="Da más agencia a Ariadna y reduce el peso de Teseo.",
        catalog_path=catalog_path,
        model="fake/model",
        provider=FakeCompletionProvider(_completion(alternative)),
    )
    assert refined.output_path.name == "v0002"
    assert refined.report.parent_proposal_sha256 is not None
    assert discovered.proposal.plan.title == "Ariadna: hilo y abandono"

    repository = tmp_path / "repository"
    (repository / "exhibitions").mkdir(parents=True)
    registry_path = repository / "exhibitions" / "index.json"
    write_model(AuthoringRegistry(), registry_path)
    _write_cover_images(repository)
    accepted = accept_exhibition_proposal(
        proposal_path=refined.output_path,
        catalog_path=catalog_path,
        registry_path=Path("exhibitions/index.json"),
        repository_root=repository,
    )

    registry = load_authoring_registry(registry_path)
    assert accepted.slug == "ariadna"
    assert accepted.plan_path.is_file()
    assert accepted.cover_path.is_file()
    assert registry.exhibitions[0].slug == "ariadna"
    assert registry.exhibitions[0].status == "draft"
    accepted_plan = MuseumPlan.model_validate_json(accepted.plan_path.read_bytes())
    assert accepted_plan.title == "Ariadna: el hilo propio"


def _write_catalog(root: Path) -> Path:
    path = root / "catalog.json"
    path.write_bytes(canonical_json_bytes(build_catalog()))
    return path


def _write_cover_images(root: Path) -> None:
    directory = root / "fixture" / "Cuadros"
    directory.mkdir(parents=True)
    for artwork_id, color in ((ARTWORK_A, "red"), (ARTWORK_B, "blue")):
        Image.new("RGB", (64, 64), color=color).save(directory / f"{artwork_id}.png")


def _proposed(title: str, rationale: str) -> ProposedExhibition:
    payload = build_two_room_plan().model_dump(mode="json")
    payload["title"] = title
    payload["thesis"] = rationale
    payload["request"]["prompt"] = THEME
    payload["request"]["required_artwork_ids"] = [ARTWORK_A, ARTWORK_B]
    plan = MuseumPlan.model_validate(payload, strict=True)
    return ProposedExhibition(
        slug="ariadna",
        theme=THEME,
        summary="Una propuesta sobre el hilo, el abandono y la agencia de Ariadna.",
        curatorial_rationale=rationale,
        plan=plan,
    )


def _completion(value: CandidateResearch | ProposedExhibition) -> CompletionResponse:
    return CompletionResponse(
        content=canonical_json_bytes(value).decode("utf-8"),
        returned_model="fake/model",
    )
