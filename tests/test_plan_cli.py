"""Command-line tests for MuseumPlan validation."""

import json
from pathlib import Path

import pytest

from virtual_museum.catalog.json_io import write_json_atomic
from virtual_museum.cli import main

from .plan_fixture import ARTWORK_B, build_artwork, build_catalog, build_one_room_plan


def _write_plan(path: Path) -> None:
    path.write_text(build_one_room_plan().model_dump_json(indent=2), encoding="utf-8")


def test_validate_plan_command_succeeds_without_modifying_inputs(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    catalog_path = tmp_path / "catalog.json"
    plan_path = tmp_path / "plan.json"
    write_json_atomic(build_catalog(), catalog_path)
    _write_plan(plan_path)
    before = (catalog_path.read_bytes(), plan_path.read_bytes())

    exit_code = main(["validate-plan", "--catalog", str(catalog_path), "--plan", str(plan_path)])

    assert exit_code == 0
    assert "Valid museum plan: 1 room(s), 1 artwork(s), 1 route stop(s)." in capsys.readouterr().out
    assert (catalog_path.read_bytes(), plan_path.read_bytes()) == before


def test_validate_plan_command_reports_schema_failure(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    catalog_path = tmp_path / "catalog.json"
    plan_path = tmp_path / "plan.json"
    write_json_atomic(build_catalog(), catalog_path)
    plan_path.write_text(json.dumps({"schema_version": "2.0"}), encoding="utf-8")

    exit_code = main(["validate-plan", "--catalog", str(catalog_path), "--plan", str(plan_path)])

    assert exit_code == 1
    error = capsys.readouterr().err
    assert error.startswith("Invalid museum plan:")
    assert "PLAN_SCHEMA_ERROR" in error


def test_validate_plan_command_reports_context_failure(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    catalog_path = tmp_path / "catalog.json"
    plan_path = tmp_path / "plan.json"
    write_json_atomic(build_catalog(build_artwork(ARTWORK_B)), catalog_path)
    _write_plan(plan_path)

    exit_code = main(["validate-plan", "--catalog", str(catalog_path), "--plan", str(plan_path)])

    assert exit_code == 1
    error = capsys.readouterr().err
    assert error.startswith("Invalid museum plan:")
    assert "UNKNOWN_ARTWORK" in error
