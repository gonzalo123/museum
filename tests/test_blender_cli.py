"""CLI behavior for Blender vertical-slice dry runs and failures."""

from pathlib import Path

import pytest

from virtual_museum.cli import main

from .blender_fixture import build_blender_slice_inputs


def test_build_slice_dry_run_succeeds_without_blender(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    plan_path, catalog_path = build_blender_slice_inputs(tmp_path)
    output = tmp_path / "slice"

    exit_code = main(
        [
            "build-slice",
            "--plan",
            str(plan_path),
            "--catalog",
            str(catalog_path),
            "--output",
            str(output),
            "--dry-run",
        ]
    )

    assert exit_code == 0
    stdout = capsys.readouterr().out
    assert stdout.startswith("Valid Blender slice dry run: 1 room(s), 2 artwork(s).")
    assert " -- " in stdout
    assert not output.exists()


def test_build_slice_missing_binary_reports_failure_and_preserves_output(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    plan_path, catalog_path = build_blender_slice_inputs(tmp_path)
    output = tmp_path / "slice"
    output.mkdir()
    marker = output / "accepted.txt"
    marker.write_bytes(b"keep")

    exit_code = main(
        [
            "build-slice",
            "--plan",
            str(plan_path),
            "--catalog",
            str(catalog_path),
            "--output",
            str(output),
            "--blender-bin",
            str(tmp_path / "missing-blender"),
        ]
    )

    assert exit_code == 1
    assert "Blender executable not found" in capsys.readouterr().err
    assert marker.read_bytes() == b"keep"


def test_timeout_bounds_are_argparse_usage_errors(
    capsys: pytest.CaptureFixture[str],
) -> None:
    with pytest.raises(SystemExit) as caught:
        main(
            [
                "build-slice",
                "--plan",
                "plan.json",
                "--catalog",
                "catalog.json",
                "--timeout-seconds",
                "0",
            ]
        )

    assert caught.value.code == 2
    assert "between 1 and 3600" in capsys.readouterr().err
