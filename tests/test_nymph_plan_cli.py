"""CLI tests for deterministic nymph plan generation."""

from pathlib import Path

import pytest

from virtual_museum.catalog.json_io import write_json_atomic
from virtual_museum.cli import main
from virtual_museum.curator.nymphs import ARETUSA

from .nymph_fixture import build_nymph_artwork, build_nymph_catalog


def test_plan_command_generates_expected_artifact(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    catalog_path = tmp_path / "catalog.json"
    output_path = tmp_path / "plan.json"
    write_json_atomic(build_nymph_catalog(), catalog_path)

    exit_code = main(["plan", "--catalog", str(catalog_path), "--output", str(output_path)])

    assert exit_code == 0
    assert capsys.readouterr().out == (
        'Planned "Ninfas: cuerpo, paisaje y deseo": 2 room(s), 8 artwork(s).\n'
        f"Plan: {output_path}\n"
    )
    assert output_path.is_file()


def test_plan_command_dry_run_preserves_output(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    catalog_path = tmp_path / "catalog.json"
    output_path = tmp_path / "plan.json"
    write_json_atomic(build_nymph_catalog(), catalog_path)
    output_path.write_bytes(b"keep me")

    exit_code = main(
        [
            "plan",
            "--catalog",
            str(catalog_path),
            "--output",
            str(output_path),
            "--dry-run",
        ]
    )

    assert exit_code == 0
    assert capsys.readouterr().out == (
        'Valid dry run: "Ninfas: cuerpo, paisaje y deseo", 2 room(s), 8 artwork(s).\n'
    )
    assert output_path.read_bytes() == b"keep me"


def test_plan_command_reports_catalog_schema_failure(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    catalog_path = tmp_path / "catalog.json"
    catalog_path.write_text("not JSON", encoding="utf-8")

    exit_code = main(["plan", "--catalog", str(catalog_path)])

    assert exit_code == 1
    error = capsys.readouterr().err
    assert error.startswith("Plan generation failed:")
    assert "PLAN_SCHEMA_ERROR" in error


def test_plan_command_reports_selected_record_failure_without_writing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    catalog_path = tmp_path / "catalog.json"
    output_path = tmp_path / "plan.json"
    write_json_atomic(build_nymph_catalog(build_nymph_artwork(ARETUSA)), catalog_path)

    exit_code = main(["plan", "--catalog", str(catalog_path), "--output", str(output_path)])

    assert exit_code == 1
    error = capsys.readouterr().err
    assert error.startswith("Plan generation failed:")
    assert "MISSING_ARTWORK" in error
    assert not output_path.exists()
