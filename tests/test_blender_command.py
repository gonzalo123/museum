"""Blender executable resolution and safe process behavior."""

import subprocess
from pathlib import Path

import pytest

from virtual_museum.blender.command import (
    BlenderCommandError,
    build_blender_command,
    probe_blender_version,
    resolve_blender_executable,
    run_blender,
)


def test_executable_resolution_precedence() -> None:
    assert (
        resolve_blender_executable(
            Path("/cli/blender"),
            environment={"BLENDER_BIN": "/env/blender"},
            which=lambda _: "/path/blender",
        )
        == "/cli/blender"
    )
    assert (
        resolve_blender_executable(
            None,
            environment={"BLENDER_BIN": " /env/blender "},
            which=lambda _: "/path/blender",
        )
        == "/env/blender"
    )
    assert resolve_blender_executable(None, environment={}, which=lambda _: None) == "blender"


def test_command_uses_exact_separator_and_argument_list(tmp_path: Path) -> None:
    command = build_blender_command(
        "/Applications/Blender",
        entrypoint=tmp_path / "entry.py",
        build_spec=tmp_path / "spec.json",
        output=tmp_path,
    )

    assert command[:5] == [
        "/Applications/Blender",
        "--factory-startup",
        "--background",
        "--python",
        str((tmp_path / "entry.py").resolve()),
    ]
    assert command[5:] == [
        "--",
        "--build-spec",
        str((tmp_path / "spec.json").resolve()),
        "--output",
        str(tmp_path.resolve()),
    ]


@pytest.mark.parametrize(
    ("text", "accepted"),
    [("Blender 4.5.3\n", True), ("Blender 5.2.0 LTS\n", True), ("Blender 4.4.0\n", False)],
)
def test_version_probe_enforces_baseline(text: str, accepted: bool) -> None:
    def fake_run(command: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        return subprocess.CompletedProcess(command, 0, text, "")

    if accepted:
        assert probe_blender_version("blender", run_process=fake_run) >= (4, 5, 0)
    else:
        with pytest.raises(BlenderCommandError, match=r"4\.5 or later"):
            probe_blender_version("blender", run_process=fake_run)


def test_timeout_and_nonzero_process_have_bounded_failures(tmp_path: Path) -> None:
    def timeout(command: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        raise subprocess.TimeoutExpired("blender", 3, output="partial")

    with pytest.raises(BlenderCommandError, match="timed out after 3"):
        run_blender(
            ["blender"],
            timeout_seconds=3,
            working_directory=tmp_path,
            run_process=timeout,
        )

    def nonzero(command: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        return subprocess.CompletedProcess(command, 7, "", "last error")

    with pytest.raises(BlenderCommandError, match="exited 7"):
        run_blender(
            ["blender"],
            timeout_seconds=3,
            working_directory=tmp_path,
            run_process=nonzero,
        )
