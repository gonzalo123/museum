"""End-to-end host orchestration for the Blender vertical slice."""

import shutil
import subprocess
import tempfile
from collections.abc import Mapping
from pathlib import Path

from blender.artifacts import (
    publish_staged_build,
    validate_blender_artifacts,
)
from blender.command import (
    RunProcess,
    build_blender_command,
    probe_blender_version,
    resolve_blender_executable,
    run_blender,
)
from blender.models import BlenderSliceResult
from blender.prepare import prepare_blender_slice, stage_blender_slice
from settings import DEFAULT_SETTINGS

DEFAULT_SLICE_OUTPUT = DEFAULT_SETTINGS.blender_slice_output_path
DEFAULT_TIMEOUT_SECONDS = DEFAULT_SETTINGS.blender_timeout_seconds
PROJECT_ROOT = Path(__file__).resolve().parents[3]
BLENDER_ENTRYPOINT = PROJECT_ROOT / "scripts" / "blender_entrypoint.py"


def build_blender_slice(
    plan_path: Path,
    catalog_path: Path,
    *,
    output_path: Path = DEFAULT_SLICE_OUTPUT,
    blender_bin: Path | None = None,
    timeout_seconds: int = DEFAULT_TIMEOUT_SECONDS,
    dry_run: bool = False,
    environment: Mapping[str, str] | None = None,
    run_process: RunProcess = subprocess.run,
    source_base: Path | None = None,
) -> BlenderSliceResult:
    """Prepare, execute, validate and transactionally publish the vertical slice."""
    if not 1 <= timeout_seconds <= 3600:
        msg = "timeout_seconds must be between 1 and 3600"
        raise ValueError(msg)
    prepared = prepare_blender_slice(
        plan_path,
        catalog_path,
        source_base=source_base,
    )
    executable = resolve_blender_executable(blender_bin, environment=environment)
    placeholder = output_path.parent / f".{output_path.name}.staging"
    dry_command = build_blender_command(
        executable,
        entrypoint=BLENDER_ENTRYPOINT,
        build_spec=placeholder / "blender-build-spec.json",
        output=placeholder,
    )
    if dry_run:
        return BlenderSliceResult(
            output_path=output_path,
            command=dry_command,
            dry_run=True,
        )

    output_path.parent.mkdir(parents=True, exist_ok=True)
    staging_path = Path(
        tempfile.mkdtemp(prefix=f".{output_path.name}.staging-", dir=output_path.parent)
    )
    try:
        build_spec_path = stage_blender_slice(prepared, staging_path)
        probe_blender_version(executable, run_process=run_process)
        command = build_blender_command(
            executable,
            entrypoint=BLENDER_ENTRYPOINT,
            build_spec=build_spec_path,
            output=staging_path,
        )
        run_blender(
            command,
            timeout_seconds=timeout_seconds,
            working_directory=PROJECT_ROOT,
            run_process=run_process,
        )
        report = validate_blender_artifacts(staging_path, prepared)
        publish_staged_build(staging_path, output_path)
        return BlenderSliceResult(
            output_path=output_path,
            command=command,
            dry_run=False,
            report=report,
        )
    finally:
        if staging_path.exists():
            shutil.rmtree(staging_path)
