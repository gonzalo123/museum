"""Tests for the application command-line interface."""

from importlib.metadata import version
from pathlib import Path

import pytest

from virtual_museum import __version__
from virtual_museum.cli import build_parser, main

from .catalog_fixture import build_synthetic_export


def test_package_version_matches_project_metadata() -> None:
    assert __version__ == version("virtual-museum")


def test_parser_uses_museum_program_name() -> None:
    assert build_parser().prog == "museum"


def test_help_exits_successfully(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as error:
        main(["--help"])

    assert error.value.code == 0
    assert "AI-curated virtual exhibitions" in capsys.readouterr().out


def test_version_exits_successfully(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as error:
        main(["--version"])

    assert error.value.code == 0
    assert capsys.readouterr().out.strip() == f"museum {__version__}"


def test_unknown_option_is_a_usage_error(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as error:
        main(["--does-not-exist"])

    assert error.value.code == 2
    assert "unrecognized arguments" in capsys.readouterr().err


def test_empty_arguments_succeed() -> None:
    assert main([]) == 0


def test_import_command_writes_catalog(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    source = build_synthetic_export(tmp_path)
    output = tmp_path / "output"

    exit_code = main(
        [
            "import",
            "--source",
            "notion-export",
            "--path",
            str(source),
            "--output",
            str(output),
        ]
    )

    assert exit_code == 0
    assert (output / "catalog.json").exists()
    assert "Imported 3 artworks" in capsys.readouterr().out


def test_import_command_reports_missing_source(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    exit_code = main(
        [
            "import",
            "--source",
            "notion-export",
            "--path",
            str(tmp_path / "missing"),
            "--output",
            str(tmp_path / "output"),
        ]
    )

    assert exit_code == 1
    assert "Import failed with 1 error" in capsys.readouterr().err
