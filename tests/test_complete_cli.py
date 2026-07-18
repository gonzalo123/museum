"""CLI behavior for the complete museum command."""

from pathlib import Path

import pytest

from cli import main

from .blender_fixture import build_blender_slice_inputs


def test_complete_build_dry_run_reports_derived_scope(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    plan_path, catalog_path = build_blender_slice_inputs(tmp_path)
    output = tmp_path / "generated"

    result = main(
        [
            "build",
            "--plan",
            str(plan_path),
            "--catalog",
            str(catalog_path),
            "--output",
            str(output),
            "--dry-run",
        ]
    )

    assert result == 0
    stdout = capsys.readouterr().out
    assert "museum exhibitions build --slug ninfas" in stdout
    assert "Valid complete museum dry run: 2 room(s), 8 artwork(s)" in stdout
    assert "blender_museum_entrypoint.py" in stdout
    assert not output.exists()


def test_complete_timeout_bound_is_usage_error(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as caught:
        main(
            [
                "build",
                "--plan",
                "plan.json",
                "--catalog",
                "catalog.json",
                "--timeout-seconds",
                "3601",
            ]
        )

    assert caught.value.code == 2
    assert "between 1 and 3600" in capsys.readouterr().err
