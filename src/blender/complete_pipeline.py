"""Transactional host pipeline for the complete Blender museum."""

import shutil
import subprocess
import tempfile
from collections.abc import Mapping
from pathlib import Path

from blender.artifacts import publish_staged_build
from blender.command import (
    RunProcess,
    build_blender_command,
    probe_blender_version,
    resolve_blender_executable,
    run_blender,
)
from blender.complete_artifacts import validate_complete_artifacts
from blender.complete_models import CompleteMuseumResult
from blender.complete_prepare import (
    prepare_complete_museum,
    stage_complete_museum,
)
from blender.pipeline import DEFAULT_TIMEOUT_SECONDS, PROJECT_ROOT
from settings import DEFAULT_SETTINGS

DEFAULT_COMPLETE_OUTPUT = DEFAULT_SETTINGS.blender_complete_output_path
COMPLETE_ENTRYPOINT = PROJECT_ROOT / "scripts" / "blender_museum_entrypoint.py"


def build_complete_museum(
    plan_path: Path,
    catalog_path: Path,
    *,
    exhibition_slug: str = "ninfas",
    output_path: Path = DEFAULT_COMPLETE_OUTPUT,
    blender_bin: Path | None = None,
    timeout_seconds: int = DEFAULT_TIMEOUT_SECONDS,
    dry_run: bool = False,
    environment: Mapping[str, str] | None = None,
    run_process: RunProcess = subprocess.run,
    source_base: Path | None = None,
) -> CompleteMuseumResult:
    """Prepare, build, validate and publish the complete museum."""
    if not 1 <= timeout_seconds <= 3600:
        msg = "timeout_seconds must be between 1 and 3600"
        raise ValueError(msg)
    prepared = prepare_complete_museum(
        plan_path,
        catalog_path,
        exhibition_slug=exhibition_slug,
        source_base=source_base,
    )
    executable = resolve_blender_executable(blender_bin, environment=environment)
    placeholder = output_path.parent / f".{output_path.name}.staging"
    dry_command = build_blender_command(
        executable,
        entrypoint=COMPLETE_ENTRYPOINT,
        build_spec=placeholder / "complete-museum-build-spec.json",
        output=placeholder,
    )
    if dry_run:
        return CompleteMuseumResult(
            output_path=output_path,
            command=dry_command,
            dry_run=True,
        )

    output_path.parent.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=f".{output_path.name}.staging-", dir=output_path.parent))
    try:
        build_spec_path = stage_complete_museum(prepared, staging)
        probe_blender_version(executable, run_process=run_process)
        command = build_blender_command(
            executable,
            entrypoint=COMPLETE_ENTRYPOINT,
            build_spec=build_spec_path,
            output=staging,
        )
        run_blender(
            command,
            timeout_seconds=timeout_seconds,
            working_directory=PROJECT_ROOT,
            run_process=run_process,
        )
        report = validate_complete_artifacts(staging, prepared)
        publish_staged_build(staging, output_path)
        return CompleteMuseumResult(
            output_path=output_path,
            command=command,
            dry_run=False,
            report=report,
        )
    finally:
        if staging.exists():
            shutil.rmtree(staging)
