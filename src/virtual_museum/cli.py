"""Command-line interface for Virtual Museum."""

import argparse
import json
import shlex
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import cast

from pydantic import ValidationError

from virtual_museum import __version__
from virtual_museum.blender.artifacts import BlenderArtifactError
from virtual_museum.blender.command import BlenderCommandError
from virtual_museum.blender.complete_pipeline import (
    DEFAULT_COMPLETE_OUTPUT,
    build_complete_museum,
)
from virtual_museum.blender.pipeline import (
    DEFAULT_SLICE_OUTPUT,
    DEFAULT_TIMEOUT_SECONDS,
    build_blender_slice,
)
from virtual_museum.blender.prepare import SlicePreparationError
from virtual_museum.catalog.export_importer import import_notion_export
from virtual_museum.catalog.models import Catalog
from virtual_museum.catalog.repository import CatalogRepository
from virtual_museum.curator.llm.errors import CurationError
from virtual_museum.curator.llm.service import (
    DEFAULT_CATALOG_PATH as DEFAULT_CURATION_CATALOG_PATH,
)
from virtual_museum.curator.llm.service import (
    DEFAULT_MAX_ATTEMPTS,
    DEFAULT_MAX_OUTPUT_TOKENS,
    curate_nymph_revision,
    prepare_nymph_revision,
)
from virtual_museum.curator.llm.service import (
    DEFAULT_TIMEOUT_SECONDS as DEFAULT_CURATION_TIMEOUT_SECONDS,
)
from virtual_museum.curator.nymphs import CANONICAL_REQUEST, NymphExhibitionError
from virtual_museum.planning.generate import (
    DEFAULT_PLAN_PATH,
    PlanGenerationError,
    generate_nymph_exhibition,
)
from virtual_museum.planning.models import MuseumPlan
from virtual_museum.planning.revisions.errors import PlanRevisionError
from virtual_museum.planning.revisions.markdown import render_plan_diff_markdown
from virtual_museum.planning.revisions.serialization import canonical_json_bytes
from virtual_museum.planning.revisions.service import (
    DEFAULT_HISTORY_ID,
    DEFAULT_HISTORY_PATH,
    DEFAULT_INITIAL_MESSAGE,
    accept_revision,
    diff_revisions,
    initialize_history,
    list_revisions,
)
from virtual_museum.planning.validation import PlanValidator


def build_parser() -> argparse.ArgumentParser:
    """Create the application argument parser."""
    parser = argparse.ArgumentParser(
        prog="museum",
        description="Build AI-curated virtual exhibitions from a local artwork catalog.",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )
    subparsers = parser.add_subparsers(dest="command")
    import_parser = subparsers.add_parser(
        "import",
        help="Import a local Notion export into normalized catalog artifacts.",
    )
    import_parser.add_argument(
        "--source",
        choices=("notion-export",),
        required=True,
        help="Catalog source adapter.",
    )
    import_parser.add_argument(
        "--path",
        type=Path,
        required=True,
        help="Path containing the exported Cuadros directory.",
    )
    import_parser.add_argument(
        "--output",
        type=Path,
        default=Path("output"),
        help="Artifact output directory (default: output).",
    )
    validate_parser = subparsers.add_parser(
        "validate-plan",
        help="Validate a declarative museum plan against a normalized catalog.",
    )
    validate_parser.add_argument(
        "--catalog",
        type=Path,
        required=True,
        help="Path to catalog.json.",
    )
    validate_parser.add_argument(
        "--plan",
        type=Path,
        required=True,
        help="Path to a MuseumPlan JSON artifact.",
    )
    plan_parser = subparsers.add_parser(
        "plan",
        help="Generate the deterministic nymph exhibition plan.",
    )
    plan_parser.add_argument(
        "--catalog",
        type=Path,
        required=True,
        help="Path to catalog.json.",
    )
    plan_parser.add_argument(
        "--curator",
        choices=("deterministic",),
        default="deterministic",
        help="Curatorial strategy (default: deterministic).",
    )
    plan_parser.add_argument(
        "--exhibition",
        choices=("nymphs",),
        default="nymphs",
        help="Exhibition blueprint (default: nymphs).",
    )
    plan_parser.add_argument(
        "--request",
        default=CANONICAL_REQUEST,
        help="Curatorial request prompt.",
    )
    plan_parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_PLAN_PATH,
        help=f"Plan artifact path (default: {DEFAULT_PLAN_PATH}).",
    )
    plan_parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Construct and validate without writing the plan artifact.",
    )
    curate_parser = subparsers.add_parser(
        "curate",
        help="Generate an unaccepted LLM proposal for the nymph exhibition.",
    )
    curate_parser.add_argument(
        "--history",
        type=Path,
        default=DEFAULT_HISTORY_PATH,
        help=f"Verified history directory (default: {DEFAULT_HISTORY_PATH}).",
    )
    curate_parser.add_argument(
        "--catalog",
        type=Path,
        default=DEFAULT_CURATION_CATALOG_PATH,
        help=f"Pinned catalog JSON (default: {DEFAULT_CURATION_CATALOG_PATH}).",
    )
    curate_parser.add_argument(
        "--instruction",
        required=True,
        help="Curatorial revision instruction.",
    )
    curate_parser.add_argument(
        "--model",
        help="Bedrock model or inference-profile ID; overrides MUSEUM_LLM_MODEL.",
    )
    curate_parser.add_argument(
        "--output",
        type=Path,
        help="Proposal directory; defaults to output/proposals/<history>/vNNNN.",
    )
    curate_parser.add_argument(
        "--max-attempts",
        type=_bounded_curation_attempts,
        default=DEFAULT_MAX_ATTEMPTS,
        help=f"Total validation attempts from 1 to 5 (default: {DEFAULT_MAX_ATTEMPTS}).",
    )
    curate_parser.add_argument(
        "--timeout-seconds",
        type=_bounded_curation_timeout,
        default=DEFAULT_CURATION_TIMEOUT_SECONDS,
        help=(
            f"Provider timeout from 1 to 600 seconds (default: {DEFAULT_CURATION_TIMEOUT_SECONDS})."
        ),
    )
    curate_parser.add_argument(
        "--max-output-tokens",
        type=_bounded_output_tokens,
        default=DEFAULT_MAX_OUTPUT_TOKENS,
        help=(
            f"Completion limit from 1000 to 32000 tokens (default: {DEFAULT_MAX_OUTPUT_TOKENS})."
        ),
    )
    curate_parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Verify local context without importing boto3, writing or using network.",
    )
    revisions_parser = subparsers.add_parser(
        "revisions",
        help="Manage immutable MuseumPlan revision histories.",
    )
    revision_subparsers = revisions_parser.add_subparsers(dest="revision_command", required=True)
    revision_init = revision_subparsers.add_parser("init", help="Initialize a plan history.")
    revision_init.add_argument(
        "--history",
        type=Path,
        default=DEFAULT_HISTORY_PATH,
        help=f"History directory (default: {DEFAULT_HISTORY_PATH}).",
    )
    revision_init.add_argument(
        "--history-id",
        default=DEFAULT_HISTORY_ID,
        help=f"Stable history slug (default: {DEFAULT_HISTORY_ID}).",
    )
    revision_init.add_argument("--plan", type=Path, required=True, help="Accepted version-1 plan.")
    revision_init.add_argument("--catalog", type=Path, required=True, help="Pinned catalog JSON.")
    revision_init.add_argument(
        "--message",
        default=DEFAULT_INITIAL_MESSAGE,
        help=f"Revision message (default: {DEFAULT_INITIAL_MESSAGE!r}).",
    )
    revision_add = revision_subparsers.add_parser("add", help="Accept the next plan revision.")
    revision_add.add_argument(
        "--history", type=Path, default=DEFAULT_HISTORY_PATH, help="History directory."
    )
    revision_add.add_argument(
        "--candidate", type=Path, required=True, help="Candidate MuseumPlan JSON."
    )
    revision_add.add_argument("--catalog", type=Path, required=True, help="Pinned catalog JSON.")
    revision_add.add_argument("--message", required=True, help="Revision message.")
    revision_list = revision_subparsers.add_parser("list", help="List a verified plan history.")
    revision_list.add_argument(
        "--history", type=Path, default=DEFAULT_HISTORY_PATH, help="History directory."
    )
    revision_diff = revision_subparsers.add_parser("diff", help="Render a verified plan diff.")
    revision_diff.add_argument(
        "--history", type=Path, default=DEFAULT_HISTORY_PATH, help="History directory."
    )
    revision_diff.add_argument("--from", dest="from_version", type=int, required=True)
    revision_diff.add_argument("--to", dest="to_version", type=int, required=True)
    revision_diff.add_argument(
        "--format",
        choices=("markdown", "json"),
        default="markdown",
        help="Output format (default: markdown).",
    )
    slice_parser = subparsers.add_parser(
        "build-slice",
        help="Build the one-room, two-painting Blender vertical slice.",
    )
    slice_parser.add_argument(
        "--plan",
        type=Path,
        required=True,
        help="Path to museum-plan.v1.json.",
    )
    slice_parser.add_argument(
        "--catalog",
        type=Path,
        required=True,
        help="Path to catalog.json.",
    )
    slice_parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_SLICE_OUTPUT,
        help=f"Generated directory (default: {DEFAULT_SLICE_OUTPUT}).",
    )
    slice_parser.add_argument(
        "--blender-bin",
        type=Path,
        help="Blender executable; overrides BLENDER_BIN and PATH discovery.",
    )
    slice_parser.add_argument(
        "--timeout-seconds",
        type=_bounded_timeout,
        default=DEFAULT_TIMEOUT_SECONDS,
        help=f"Build timeout from 1 to 3600 seconds (default: {DEFAULT_TIMEOUT_SECONDS}).",
    )
    slice_parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Validate and print the Blender command without writing or invoking Blender.",
    )
    build_parser = subparsers.add_parser(
        "build",
        help="Build the complete two-room, eight-painting Blender museum.",
    )
    build_parser.add_argument(
        "--plan", type=Path, required=True, help="Path to museum-plan.v1.json."
    )
    build_parser.add_argument("--catalog", type=Path, required=True, help="Path to catalog.json.")
    build_parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_COMPLETE_OUTPUT,
        help=f"Generated directory (default: {DEFAULT_COMPLETE_OUTPUT}).",
    )
    build_parser.add_argument(
        "--blender-bin",
        type=Path,
        help="Blender executable; overrides BLENDER_BIN and PATH discovery.",
    )
    build_parser.add_argument(
        "--timeout-seconds",
        type=_bounded_timeout,
        default=DEFAULT_TIMEOUT_SECONDS,
        help=f"Build timeout from 1 to 3600 seconds (default: {DEFAULT_TIMEOUT_SECONDS}).",
    )
    build_parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Validate and print the Blender command without writing or invoking Blender.",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Run the command-line interface."""
    parser = build_parser()
    arguments = parser.parse_args(argv)
    if arguments.command == "import":
        return _run_import(arguments)
    if arguments.command == "validate-plan":
        return _run_validate_plan(arguments)
    if arguments.command == "plan":
        return _run_plan(arguments)
    if arguments.command == "curate":
        return _run_curate(arguments)
    if arguments.command == "revisions":
        return _run_revisions(arguments)
    if arguments.command == "build-slice":
        return _run_build_slice(arguments)
    if arguments.command == "build":
        return _run_complete_build(arguments)
    return 0


def _run_import(arguments: argparse.Namespace) -> int:
    source_path = cast(Path, arguments.path)
    output_path = cast(Path, arguments.output)
    try:
        result = import_notion_export(source_path, output_path)
    except OSError as error:
        print(f"Import failed: {error}", file=sys.stderr)
        return 1

    summary = result.report.summary
    if summary.errors:
        print(
            f"Import failed with {summary.errors} error(s). Report: {result.report_path}",
            file=sys.stderr,
        )
        return 1

    print(
        f"Imported {summary.artworks_imported} artworks from {source_path} "
        f"({summary.eligible_xix} eligible for century XIX)."
    )
    if summary.warnings:
        print(f"Warnings: {summary.warnings} (see import report).")
    print(f"Report: {result.report_path}")
    print(f"Catalog: {result.catalog_path}")
    return 0


def _run_validate_plan(arguments: argparse.Namespace) -> int:
    catalog_path = cast(Path, arguments.catalog)
    plan_path = cast(Path, arguments.plan)
    try:
        catalog_payload = json.loads(catalog_path.read_text(encoding="utf-8"))
        plan_payload = json.loads(plan_path.read_text(encoding="utf-8"))
        catalog = Catalog.model_validate(catalog_payload)
        plan = MuseumPlan.model_validate(plan_payload)
    except (OSError, UnicodeError, json.JSONDecodeError, ValidationError) as exception:
        print("Invalid museum plan:", file=sys.stderr)
        print(f"- PLAN_SCHEMA_ERROR: {_format_schema_error(exception)}", file=sys.stderr)
        return 1

    report = PlanValidator().validate(plan, catalog)
    if not report.valid:
        print("Invalid museum plan:", file=sys.stderr)
        for validation_error in report.errors:
            context = " ".join(
                part
                for part in (
                    f"room={validation_error.room_id}" if validation_error.room_id else "",
                    (
                        f"artwork={validation_error.artwork_id}"
                        if validation_error.artwork_id
                        else ""
                    ),
                )
                if part
            )
            suffix = f" [{context}]" if context else ""
            print(
                f"- {validation_error.code}{suffix}: {validation_error.message}",
                file=sys.stderr,
            )
        return 1

    artwork_count = sum(len(room.artworks) for room in plan.rooms)
    print(
        f"Valid museum plan: {len(plan.rooms)} room(s), {artwork_count} artwork(s), "
        f"{len(plan.route)} route stop(s)."
    )
    return 0


def _run_plan(arguments: argparse.Namespace) -> int:
    catalog_path = cast(Path, arguments.catalog)
    output_path = cast(Path, arguments.output)
    prompt = cast(str, arguments.request)
    dry_run = cast(bool, arguments.dry_run)
    try:
        catalog = CatalogRepository.from_json(catalog_path).catalog
        plan = generate_nymph_exhibition(
            catalog,
            prompt=prompt,
            output_path=output_path,
            dry_run=dry_run,
        )
    except (OSError, UnicodeError, json.JSONDecodeError, ValidationError) as exception:
        print("Plan generation failed:", file=sys.stderr)
        print(f"- PLAN_SCHEMA_ERROR: {_format_schema_error(exception)}", file=sys.stderr)
        return 1
    except NymphExhibitionError as exception:
        print("Plan generation failed:", file=sys.stderr)
        for issue in exception.issues:
            print(
                f"- {issue.code} [artwork={issue.artwork_id}]: {issue.message}",
                file=sys.stderr,
            )
        return 1
    except PlanGenerationError as exception:
        print("Plan generation failed:", file=sys.stderr)
        for error in exception.errors:
            context = " ".join(
                part
                for part in (
                    f"room={error.room_id}" if error.room_id else "",
                    f"artwork={error.artwork_id}" if error.artwork_id else "",
                )
                if part
            )
            suffix = f" [{context}]" if context else ""
            print(f"- {error.code}{suffix}: {error.message}", file=sys.stderr)
        return 1

    artwork_count = sum(len(room.artworks) for room in plan.rooms)
    if dry_run:
        print(
            f'Valid dry run: "{plan.title}", {len(plan.rooms)} room(s), {artwork_count} artwork(s).'
        )
    else:
        print(f'Planned "{plan.title}": {len(plan.rooms)} room(s), {artwork_count} artwork(s).')
        print(f"Plan: {output_path}")
    return 0


def _run_curate(arguments: argparse.Namespace) -> int:
    history_path = cast(Path, arguments.history)
    catalog_path = cast(Path, arguments.catalog)
    instruction = cast(str, arguments.instruction)
    model = cast(str | None, arguments.model)
    output_path = cast(Path | None, arguments.output)
    dry_run = cast(bool, arguments.dry_run)
    try:
        if dry_run:
            dry_result = prepare_nymph_revision(
                history_path=history_path,
                catalog_path=catalog_path,
                instruction=instruction,
                model=model,
                output_path=output_path,
            )
            configured_model = dry_result.requested_model or "not configured"
            print(
                f'Valid curation dry run for history "{dry_result.history_id}": '
                f"v{dry_result.base_version:04d} -> v{dry_result.candidate_version:04d}."
            )
            print(f"Base plan SHA-256: {dry_result.base_plan_sha256}")
            print(
                f"Context: {dry_result.artwork_count} artwork(s), "
                f"{dry_result.context_size} UTF-8 bytes."
            )
            print(f"Model: {configured_model}")
            print(f"Proposal: {dry_result.output_path}")
            return 0
        result = curate_nymph_revision(
            history_path=history_path,
            catalog_path=catalog_path,
            instruction=instruction,
            model=model,
            output_path=output_path,
            max_attempts=cast(int, arguments.max_attempts),
            timeout_seconds=cast(int, arguments.timeout_seconds),
            max_output_tokens=cast(int, arguments.max_output_tokens),
        )
    except (CurationError, PlanRevisionError) as error:
        print("Curation failed:", file=sys.stderr)
        for issue in error.issues:
            print(f"- {issue.code}: {issue.message}", file=sys.stderr)
        return 1

    print(
        f"Generated unaccepted candidate v{result.plan.plan_version:04d} "
        f"from verified v{result.report.history.base_version:04d} "
        f"in {len(result.report.attempts)} attempt(s)."
    )
    print(f"Plan: {result.output_path / result.report.artifacts.plan.path}")
    print(f"Diff: {result.output_path / result.report.artifacts.markdown_diff.path}")
    print(f"Report: {result.output_path / 'curation-report.json'}")
    print("MuseumPlan validity does not establish fixed Blender adapter compatibility.")
    print("Review the diff, then accept explicitly with `museum revisions add`.")
    return 0


def _format_schema_error(error: Exception) -> str:
    if isinstance(error, ValidationError):
        details = []
        for item in error.errors(include_url=False):
            location = ".".join(str(part) for part in item["loc"])
            prefix = f"{location}: " if location else ""
            details.append(f"{prefix}{item['msg']}")
        return "; ".join(details)
    return str(error)


def _run_revisions(arguments: argparse.Namespace) -> int:
    command = cast(str, arguments.revision_command)
    history_path = cast(Path, arguments.history)
    try:
        if command == "init":
            init_result = initialize_history(
                history_path,
                cast(str, arguments.history_id),
                cast(Path, arguments.plan),
                cast(Path, arguments.catalog),
                message=cast(str, arguments.message),
            )
            print(f'Initialized plan history "{init_result.manifest.history_id}" at revision 1.')
            print(f"Plan SHA-256: {init_result.revision.plan.sha256}")
            print(f"History: {history_path}")
            print("Blender adapter compatibility was not evaluated.")
            return 0
        if command == "add":
            add_result = accept_revision(
                history_path,
                cast(Path, arguments.candidate),
                cast(Path, arguments.catalog),
                message=cast(str, arguments.message),
            )
            stored_diff = add_result.revision.diff_from_parent
            assert stored_diff is not None
            print(f"Accepted plan revision v{add_result.revision.version:04d}.")
            print(f"Plan SHA-256: {add_result.revision.plan.sha256}")
            print(f"JSON diff: {history_path / stored_diff.json_artifact.path}")
            print(f"Markdown diff: {history_path / stored_diff.markdown.path}")
            print("Blender adapter compatibility was not evaluated.")
            return 0
        if command == "list":
            manifest = list_revisions(history_path)
            for revision in manifest.revisions:
                print(f"v{revision.version:04d} {revision.plan.sha256} {revision.message}")
            return 0
        if command == "diff":
            plan_diff = diff_revisions(
                history_path,
                cast(int, arguments.from_version),
                cast(int, arguments.to_version),
            )
            output = (
                canonical_json_bytes(plan_diff).decode()
                if cast(str, arguments.format) == "json"
                else render_plan_diff_markdown(plan_diff)
            )
            sys.stdout.write(output)
            return 0
    except PlanRevisionError as error:
        print("Plan revision failed:", file=sys.stderr)
        for issue in error.issues:
            print(f"- {issue.code}: {issue.message}", file=sys.stderr)
        return 1
    return 0


def _run_build_slice(arguments: argparse.Namespace) -> int:
    plan_path = cast(Path, arguments.plan)
    catalog_path = cast(Path, arguments.catalog)
    output_path = cast(Path, arguments.output)
    blender_bin = cast(Path | None, arguments.blender_bin)
    timeout_seconds = cast(int, arguments.timeout_seconds)
    dry_run = cast(bool, arguments.dry_run)
    try:
        result = build_blender_slice(
            plan_path,
            catalog_path,
            output_path=output_path,
            blender_bin=blender_bin,
            timeout_seconds=timeout_seconds,
            dry_run=dry_run,
        )
    except SlicePreparationError as exception:
        print("Blender slice build failed:", file=sys.stderr)
        for issue in exception.issues:
            context = f" [artwork={issue.artwork_id}]" if issue.artwork_id else ""
            print(f"- {issue.code}{context}: {issue.message}", file=sys.stderr)
        return 1
    except (BlenderCommandError, BlenderArtifactError, OSError) as exception:
        print("Blender slice build failed:", file=sys.stderr)
        print(f"- {exception}", file=sys.stderr)
        return 1

    if result.dry_run:
        print("Valid Blender slice dry run: 1 room(s), 2 artwork(s).")
        print(f"Blender command: {shlex.join(result.command)}")
    else:
        print("Built Blender vertical slice: 1 room(s), 2 artwork(s).")
        print(f"Blend: {output_path / 'museum.blend'}")
        print(f"GLB: {output_path / 'museum.glb'}")
        print(f"Preview: {output_path / 'preview.png'}")
        print(f"Report: {output_path / 'build-report.json'}")
    return 0


def _bounded_timeout(value: str) -> int:
    try:
        timeout = int(value)
    except ValueError as error:
        raise argparse.ArgumentTypeError("timeout must be an integer") from error
    if not 1 <= timeout <= 3600:
        raise argparse.ArgumentTypeError("timeout must be between 1 and 3600 seconds")
    return timeout


def _bounded_curation_attempts(value: str) -> int:
    try:
        attempts = int(value)
    except ValueError as error:
        raise argparse.ArgumentTypeError("attempts must be an integer") from error
    if not 1 <= attempts <= 5:
        raise argparse.ArgumentTypeError("attempts must be between 1 and 5")
    return attempts


def _bounded_curation_timeout(value: str) -> int:
    try:
        timeout = int(value)
    except ValueError as error:
        raise argparse.ArgumentTypeError("curation timeout must be an integer") from error
    if not 1 <= timeout <= 600:
        raise argparse.ArgumentTypeError("curation timeout must be between 1 and 600 seconds")
    return timeout


def _bounded_output_tokens(value: str) -> int:
    try:
        tokens = int(value)
    except ValueError as error:
        raise argparse.ArgumentTypeError("output tokens must be an integer") from error
    if not 1000 <= tokens <= 32000:
        raise argparse.ArgumentTypeError("output tokens must be between 1000 and 32000")
    return tokens


def _run_complete_build(arguments: argparse.Namespace) -> int:
    plan_path = cast(Path, arguments.plan)
    catalog_path = cast(Path, arguments.catalog)
    output_path = cast(Path, arguments.output)
    blender_bin = cast(Path | None, arguments.blender_bin)
    timeout_seconds = cast(int, arguments.timeout_seconds)
    dry_run = cast(bool, arguments.dry_run)
    try:
        result = build_complete_museum(
            plan_path,
            catalog_path,
            output_path=output_path,
            blender_bin=blender_bin,
            timeout_seconds=timeout_seconds,
            dry_run=dry_run,
        )
    except SlicePreparationError as exception:
        print("Complete museum build failed:", file=sys.stderr)
        for issue in exception.issues:
            context = f" [artwork={issue.artwork_id}]" if issue.artwork_id else ""
            print(f"- {issue.code}{context}: {issue.message}", file=sys.stderr)
        return 1
    except (BlenderCommandError, BlenderArtifactError, OSError) as exception:
        print("Complete museum build failed:", file=sys.stderr)
        print(f"- {exception}", file=sys.stderr)
        return 1

    if result.dry_run:
        print("Valid complete museum dry run: 2 room(s), 8 artwork(s), 1 connection(s).")
        print(f"Blender command: {shlex.join(result.command)}")
    else:
        print("Built complete Blender museum: 2 room(s), 8 artwork(s), 1 connection(s).")
        print(f"Blend: {output_path / 'museum.blend'}")
        print(f"GLB: {output_path / 'museum.glb'}")
        print(f"Content: {output_path / 'museum-content.json'}")
        print(
            f"Previews: {output_path / 'preview.png'}, "
            f"{output_path / 'preview-room2.png'}, {output_path / 'preview-final.png'}"
        )
        print(f"Report: {output_path / 'complete-build-report.json'}")
    return 0
