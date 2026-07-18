"""Safe Blender executable resolution and subprocess invocation."""

import os
import re
import shutil
import subprocess
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path

RunProcess = Callable[..., subprocess.CompletedProcess[str]]


class BlenderCommandError(RuntimeError):
    """Expected executable, version, timeout or process failure."""


def resolve_blender_executable(
    explicit: Path | None,
    *,
    environment: Mapping[str, str] | None = None,
    which: Callable[[str], str | None] = shutil.which,
) -> str:
    """Resolve CLI, environment and PATH precedence without executing Blender."""
    if explicit is not None:
        return str(explicit)
    env = os.environ if environment is None else environment
    configured = env.get("BLENDER_BIN", "").strip()
    if configured:
        return configured
    return which("blender") or "blender"


def build_blender_command(
    executable: str,
    *,
    entrypoint: Path,
    build_spec: Path,
    output: Path,
) -> list[str]:
    """Construct Blender's argument boundary as a list, never shell text."""
    return [
        executable,
        "--factory-startup",
        "--background",
        "--python",
        str(entrypoint.resolve()),
        "--",
        "--build-spec",
        str(build_spec.resolve()),
        "--output",
        str(output.resolve()),
    ]


def probe_blender_version(
    executable: str,
    *,
    run_process: RunProcess = subprocess.run,
) -> tuple[int, int, int]:
    """Require a working Blender 4.5-or-later executable."""
    try:
        result = run_process(
            [executable, "--version"],
            check=False,
            capture_output=True,
            text=True,
            timeout=30,
            shell=False,
        )
    except FileNotFoundError as error:
        msg = f"Blender executable not found: {executable}. Configure --blender-bin or BLENDER_BIN."
        raise BlenderCommandError(msg) from error
    except PermissionError as error:
        msg = f"Blender executable is not executable: {executable}"
        raise BlenderCommandError(msg) from error
    except subprocess.TimeoutExpired as error:
        msg = f"Timed out while checking Blender executable: {executable}"
        raise BlenderCommandError(msg) from error
    if result.returncode != 0:
        detail = _bounded_output(result.stdout, result.stderr)
        msg = f"Blender version check exited {result.returncode}.{detail}"
        raise BlenderCommandError(msg)
    match = re.search(r"Blender\s+(\d+)\.(\d+)\.(\d+)", result.stdout)
    if match is None:
        msg = "Blender version output did not contain a semantic version."
        raise BlenderCommandError(msg)
    version = (int(match.group(1)), int(match.group(2)), int(match.group(3)))
    if version < (4, 5, 0):
        msg = f"Blender 4.5 or later is required; found {'.'.join(map(str, version))}."
        raise BlenderCommandError(msg)
    return version


def run_blender(
    command: Sequence[str],
    *,
    timeout_seconds: int,
    working_directory: Path,
    run_process: RunProcess = subprocess.run,
) -> subprocess.CompletedProcess[str]:
    """Execute Blender with bounded diagnostics and strict exit handling."""
    try:
        result = run_process(
            list(command),
            check=False,
            capture_output=True,
            text=True,
            timeout=timeout_seconds,
            cwd=working_directory,
            shell=False,
        )
    except FileNotFoundError as error:
        msg = f"Blender executable not found: {command[0]}"
        raise BlenderCommandError(msg) from error
    except PermissionError as error:
        msg = f"Blender executable is not executable: {command[0]}"
        raise BlenderCommandError(msg) from error
    except subprocess.TimeoutExpired as error:
        output = error.stdout if isinstance(error.stdout, str) else ""
        stderr = error.stderr if isinstance(error.stderr, str) else ""
        detail = _bounded_output(output, stderr)
        msg = f"Blender build timed out after {timeout_seconds} seconds.{detail}"
        raise BlenderCommandError(msg) from error
    if result.returncode != 0:
        detail = _bounded_output(result.stdout, result.stderr)
        msg = f"Blender build exited {result.returncode}.{detail}"
        raise BlenderCommandError(msg)
    return result


def _bounded_output(stdout: str, stderr: str, *, line_limit: int = 20) -> str:
    combined = [line for line in f"{stdout}\n{stderr}".splitlines() if line.strip()]
    if not combined:
        return ""
    return "\n" + "\n".join(combined[-line_limit:])
