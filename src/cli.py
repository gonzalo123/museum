"""Command-line interface for Virtual Museum."""

import argparse
import json
import logging
import shlex
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Literal, cast

from pydantic import ValidationError

from blender.artifacts import BlenderArtifactError
from blender.command import BlenderCommandError
from blender.complete_pipeline import build_complete_museum
from blender.pipeline import build_blender_slice
from blender.prepare import SlicePreparationError
from catalog.export_importer import import_notion_export
from catalog.models import Catalog
from catalog.repository import CatalogRepository
from curator.discovery.service import (
    accept_exhibition_proposal,
    discover_exhibition,
    prepare_exhibition_discovery,
    refine_exhibition,
)
from curator.llm.errors import CurationError
from curator.llm.service import (
    curate_nymph_revision,
    prepare_nymph_revision,
)
from curator.nymphs import CANONICAL_REQUEST, NymphExhibitionError
from exhibitions.build import (
    build_registered_exhibition,
    validate_registered_exhibitions,
)
from exhibitions.delete import (
    delete_exhibition,
    list_registered_exhibitions,
    set_exhibition_status,
)
from exhibitions.errors import ExhibitionError
from exhibitions.publish import publish_exhibitions
from exhibitions.repository import load_authoring_registry
from museum import __version__
from planning.generate import PlanGenerationError, generate_nymph_exhibition
from planning.models import MuseumPlan
from planning.revisions.errors import PlanRevisionError
from planning.revisions.markdown import render_plan_diff_markdown
from planning.revisions.serialization import canonical_json_bytes
from planning.revisions.service import (
    accept_revision,
    diff_revisions,
    initialize_history,
    list_revisions,
)
from planning.validation import PlanValidator
from settings import Settings, SettingsError, load_settings


def build_parser(configuration: Settings | None = None) -> argparse.ArgumentParser:
    """Create the application argument parser."""
    configured = configuration or load_settings()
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
        default=configured.import_output_path,
        help=f"Artifact output directory (default: {configured.import_output_path}).",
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
        default=configured.plan_path,
        help=f"Plan artifact path (default: {configured.plan_path}).",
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
        default=configured.history_path,
        help=f"Verified history directory (default: {configured.history_path}).",
    )
    curate_parser.add_argument(
        "--catalog",
        type=Path,
        default=configured.catalog_path,
        help=f"Pinned catalog JSON (default: {configured.catalog_path}).",
    )
    curate_parser.add_argument(
        "--instruction",
        required=True,
        help="Curatorial revision instruction.",
    )
    curate_parser.add_argument(
        "--model",
        default=configured.llm_model,
        help=f"Bedrock model or inference-profile ID (default: {configured.llm_model}).",
    )
    curate_parser.add_argument(
        "--output",
        type=Path,
        help="Proposal directory; defaults to output/proposals/<history>/vNNNN.",
    )
    curate_parser.add_argument(
        "--max-attempts",
        type=_bounded_curation_attempts,
        default=configured.llm_max_attempts,
        help=(f"Total validation attempts from 1 to 5 (default: {configured.llm_max_attempts})."),
    )
    curate_parser.add_argument(
        "--timeout-seconds",
        type=_bounded_curation_timeout,
        default=configured.llm_timeout_seconds,
        help=(
            f"Provider timeout from 1 to 600 seconds (default: {configured.llm_timeout_seconds})."
        ),
    )
    curate_parser.add_argument(
        "--max-output-tokens",
        type=_bounded_output_tokens,
        default=configured.curation_max_output_tokens,
        help=(
            "Completion limit from 1000 to 32000 tokens "
            f"(default: {configured.curation_max_output_tokens})."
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
        default=configured.history_path,
        help=f"History directory (default: {configured.history_path}).",
    )
    revision_init.add_argument(
        "--history-id",
        default=configured.history_id,
        help=f"Stable history slug (default: {configured.history_id}).",
    )
    revision_init.add_argument("--plan", type=Path, required=True, help="Accepted version-1 plan.")
    revision_init.add_argument("--catalog", type=Path, required=True, help="Pinned catalog JSON.")
    revision_init.add_argument(
        "--message",
        default=configured.initial_revision_message,
        help=f"Revision message (default: {configured.initial_revision_message!r}).",
    )
    revision_add = revision_subparsers.add_parser("add", help="Accept the next plan revision.")
    revision_add.add_argument(
        "--history", type=Path, default=configured.history_path, help="History directory."
    )
    revision_add.add_argument(
        "--candidate", type=Path, required=True, help="Candidate MuseumPlan JSON."
    )
    revision_add.add_argument("--catalog", type=Path, required=True, help="Pinned catalog JSON.")
    revision_add.add_argument("--message", required=True, help="Revision message.")
    revision_list = revision_subparsers.add_parser("list", help="List a verified plan history.")
    revision_list.add_argument(
        "--history", type=Path, default=configured.history_path, help="History directory."
    )
    revision_diff = revision_subparsers.add_parser("diff", help="Render a verified plan diff.")
    revision_diff.add_argument(
        "--history", type=Path, default=configured.history_path, help="History directory."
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
        default=configured.blender_slice_output_path,
        help=f"Generated directory (default: {configured.blender_slice_output_path}).",
    )
    slice_parser.add_argument(
        "--blender-bin",
        type=Path,
        default=configured.blender_bin,
        help="Blender executable; overrides BLENDER_BIN, .env and PATH discovery.",
    )
    slice_parser.add_argument(
        "--timeout-seconds",
        type=_bounded_timeout,
        default=configured.blender_timeout_seconds,
        help=(
            f"Build timeout from 1 to 3600 seconds (default: {configured.blender_timeout_seconds})."
        ),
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
        default=configured.blender_complete_output_path,
        help=f"Generated directory (default: {configured.blender_complete_output_path}).",
    )
    build_parser.add_argument(
        "--blender-bin",
        type=Path,
        default=configured.blender_bin,
        help="Blender executable; overrides BLENDER_BIN, .env and PATH discovery.",
    )
    build_parser.add_argument(
        "--timeout-seconds",
        type=_bounded_timeout,
        default=configured.blender_timeout_seconds,
        help=(
            f"Build timeout from 1 to 3600 seconds (default: {configured.blender_timeout_seconds})."
        ),
    )
    build_parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Validate and print the Blender command without writing or invoking Blender.",
    )
    exhibitions_parser = subparsers.add_parser(
        "exhibitions",
        help="Validate, build and publish registered exhibitions.",
    )
    exhibition_subparsers = exhibitions_parser.add_subparsers(
        dest="exhibitions_command", required=True
    )
    exhibitions_validate = exhibition_subparsers.add_parser(
        "validate", help="Validate all registered definitions without Blender."
    )
    exhibitions_validate.add_argument(
        "--registry", type=Path, default=configured.exhibition_registry_path
    )
    exhibitions_validate.add_argument("--catalog", type=Path, required=True)
    for command in ("build", "build-all"):
        exhibition_build = exhibition_subparsers.add_parser(
            command,
            help="Build one exhibition."
            if command == "build"
            else "Build every registered exhibition.",
        )
        if command == "build":
            exhibition_build.add_argument("--slug", required=True)
        exhibition_build.add_argument(
            "--registry", type=Path, default=configured.exhibition_registry_path
        )
        exhibition_build.add_argument("--catalog", type=Path, required=True)
        exhibition_build.add_argument(
            "--output-root", type=Path, default=configured.exhibition_output_root
        )
        exhibition_build.add_argument("--blender-bin", type=Path, default=configured.blender_bin)
        exhibition_build.add_argument(
            "--timeout-seconds", type=_bounded_timeout, default=configured.blender_timeout_seconds
        )
        exhibition_build.add_argument("--replace", action="store_true")
        exhibition_build.add_argument("--dry-run", action="store_true")
    exhibitions_publish = exhibition_subparsers.add_parser(
        "publish", help="Publish all verified public exhibition bundles."
    )
    exhibitions_publish.add_argument(
        "--registry", type=Path, default=configured.exhibition_registry_path
    )
    exhibitions_publish.add_argument(
        "--output-root", type=Path, default=configured.exhibition_output_root
    )
    exhibitions_publish.add_argument(
        "--public-root", type=Path, default=configured.exhibition_public_root
    )
    exhibitions_list = exhibition_subparsers.add_parser(
        "list", help="List every registered exhibition."
    )
    exhibitions_list.add_argument(
        "--registry", type=Path, default=configured.exhibition_registry_path
    )
    exhibitions_delete = exhibition_subparsers.add_parser(
        "delete", help="Delete one exhibition and every generated artifact."
    )
    exhibitions_delete.add_argument("--slug", required=True)
    exhibitions_delete.add_argument(
        "--registry", type=Path, default=configured.exhibition_registry_path
    )
    exhibitions_delete.add_argument(
        "--output-root", type=Path, default=configured.exhibition_output_root
    )
    exhibitions_delete.add_argument(
        "--public-root", type=Path, default=configured.exhibition_public_root
    )
    exhibitions_delete.add_argument(
        "--proposal-root", type=Path, default=configured.proposal_output_root
    )
    exhibitions_delete.add_argument(
        "--yes", action="store_true", help="Perform the deletion instead of previewing it."
    )
    exhibitions_set_status = exhibition_subparsers.add_parser(
        "set-status", help="Flip one exhibition's draft/published status."
    )
    exhibitions_set_status.add_argument("--slug", required=True)
    exhibitions_set_status.add_argument("--status", required=True, choices=("draft", "published"))
    exhibitions_set_status.add_argument(
        "--registry", type=Path, default=configured.exhibition_registry_path
    )
    exhibitions_discover = exhibition_subparsers.add_parser(
        "discover", help="Research the catalog with Bedrock and propose a new exhibition."
    )
    exhibitions_discover.add_argument("--theme", required=True, help="Free-form curatorial brief.")
    exhibitions_discover.add_argument(
        "--slug", help="Optional stable slug; derived from theme by default."
    )
    exhibitions_discover.add_argument("--catalog", type=Path, default=configured.catalog_path)
    exhibitions_discover.add_argument("--century", default=configured.discovery_century)
    exhibitions_discover.add_argument(
        "--artwork-count", type=int, default=configured.discovery_artwork_count
    )
    exhibitions_discover.add_argument(
        "--room-count", type=int, default=configured.discovery_room_count
    )
    exhibitions_discover.add_argument(
        "--candidate-count", type=int, default=configured.discovery_candidate_count
    )
    exhibitions_discover.add_argument(
        "--model",
        default=configured.llm_model,
        help=f"Bedrock model or inference-profile ID (default: {configured.llm_model}).",
    )
    exhibitions_discover.add_argument("--output", type=Path)
    exhibitions_discover.add_argument(
        "--max-attempts", type=_bounded_curation_attempts, default=configured.llm_max_attempts
    )
    exhibitions_discover.add_argument(
        "--timeout-seconds",
        type=_bounded_curation_timeout,
        default=configured.llm_timeout_seconds,
    )
    exhibitions_discover.add_argument(
        "--max-output-tokens",
        type=_bounded_output_tokens,
        default=configured.discovery_max_output_tokens,
    )
    exhibitions_discover.add_argument(
        "--dry-run", action="store_true", help="Validate local context without Bedrock or writes."
    )

    exhibitions_refine = exhibition_subparsers.add_parser(
        "refine", help="Create the next proposal iteration from review feedback."
    )
    exhibitions_refine.add_argument("--proposal", type=Path, required=True)
    exhibitions_refine.add_argument("--instruction", required=True)
    exhibitions_refine.add_argument("--catalog", type=Path, default=configured.catalog_path)
    exhibitions_refine.add_argument(
        "--model",
        default=configured.llm_model,
        help=f"Bedrock model or inference-profile ID (default: {configured.llm_model}).",
    )
    exhibitions_refine.add_argument("--output", type=Path)
    exhibitions_refine.add_argument(
        "--max-attempts", type=_bounded_curation_attempts, default=configured.llm_max_attempts
    )
    exhibitions_refine.add_argument(
        "--timeout-seconds",
        type=_bounded_curation_timeout,
        default=configured.llm_timeout_seconds,
    )
    exhibitions_refine.add_argument(
        "--max-output-tokens",
        type=_bounded_output_tokens,
        default=configured.discovery_max_output_tokens,
    )

    exhibitions_accept = exhibition_subparsers.add_parser(
        "accept", help="Materialize a verified proposal as a draft exhibition."
    )
    exhibitions_accept.add_argument("--proposal", type=Path, required=True)
    exhibitions_accept.add_argument("--catalog", type=Path, default=configured.catalog_path)
    exhibitions_accept.add_argument(
        "--registry", type=Path, default=configured.exhibition_registry_path
    )
    exhibitions_accept.add_argument(
        "--cover", type=Path, help="Optional PNG/JPEG/WebP cover; defaults to the final artwork."
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Run the command-line interface."""
    logging.basicConfig(
        level=logging.INFO, stream=sys.stderr, format="%(asctime)s %(name)s %(message)s"
    )
    try:
        parser = build_parser(load_settings())
    except SettingsError as error:
        print(f"Invalid application settings: {error}", file=sys.stderr)
        return 2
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
    if arguments.command == "exhibitions":
        return _run_exhibitions(arguments)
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
    print(
        "Compatibility command. Prefer: museum exhibitions build --slug ninfas "
        f"--catalog {shlex.quote(str(catalog_path))}"
    )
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
        plan = MuseumPlan.model_validate_json(plan_path.read_text(encoding="utf-8"))
        print(
            f"Valid complete museum dry run: {len(plan.rooms)} room(s), "
            f"{len(plan.route)} artwork(s), {len(plan.connections)} connection(s)."
        )
        print(f"Blender command: {shlex.join(result.command)}")
    else:
        assert result.report is not None
        print(
            f"Built complete Blender museum: {result.report.room_count} room(s), "
            f"{len(result.report.artwork_ids)} artwork(s), "
            f"{result.report.connection_count} connection(s)."
        )
        print(f"Blend: {output_path / 'museum.blend'}")
        print(f"GLB: {output_path / 'museum.glb'}")
        print(f"Content: {output_path / 'museum-content.json'}")
        print(
            f"Previews: {output_path / 'preview.png'}, "
            f"{output_path / 'preview-room2.png'}, {output_path / 'preview-final.png'}"
        )
        print(f"Report: {output_path / 'complete-build-report.json'}")
    return 0


def _run_exhibitions(arguments: argparse.Namespace) -> int:
    command = cast(str, arguments.exhibitions_command)
    try:
        if command == "discover":
            if cast(bool, arguments.dry_run):
                dry_run = prepare_exhibition_discovery(
                    theme=cast(str, arguments.theme),
                    catalog_path=cast(Path, arguments.catalog),
                    slug=cast(str | None, arguments.slug),
                    century=cast(str, arguments.century),
                    artwork_count=cast(int, arguments.artwork_count),
                    room_count=cast(int, arguments.room_count),
                    candidate_count=cast(int, arguments.candidate_count),
                    model=cast(str | None, arguments.model),
                    output_path=cast(Path | None, arguments.output),
                )
                print(
                    f"Valid discovery dry run: {dry_run.eligible_artworks} eligible artwork(s), "
                    f"proposal {dry_run.output_path}."
                )
                return 0
            discovery_result = discover_exhibition(
                theme=cast(str, arguments.theme),
                catalog_path=cast(Path, arguments.catalog),
                slug=cast(str | None, arguments.slug),
                century=cast(str, arguments.century),
                artwork_count=cast(int, arguments.artwork_count),
                room_count=cast(int, arguments.room_count),
                candidate_count=cast(int, arguments.candidate_count),
                model=cast(str | None, arguments.model),
                output_path=cast(Path | None, arguments.output),
                max_attempts=cast(int, arguments.max_attempts),
                timeout_seconds=cast(int, arguments.timeout_seconds),
                max_output_tokens=cast(int, arguments.max_output_tokens),
            )
            print(
                f'Proposed "{discovery_result.proposal.plan.title}": '
                f"{len(discovery_result.proposal.plan.rooms)} room(s), "
                f"{len(discovery_result.proposal.plan.route)} artwork(s)."
            )
            print(f"Review: {discovery_result.output_path / 'proposal.md'}")
            print(
                "Refine: uv run museum exhibitions refine "
                f"--proposal {shlex.quote(str(discovery_result.output_path))} "
                '--instruction "..."'
            )
            print(
                "Accept: uv run museum exhibitions accept "
                f"--proposal {shlex.quote(str(discovery_result.output_path))}"
            )
            return 0
        if command == "refine":
            refinement_result = refine_exhibition(
                proposal_path=cast(Path, arguments.proposal),
                instruction=cast(str, arguments.instruction),
                catalog_path=cast(Path, arguments.catalog),
                model=cast(str | None, arguments.model),
                output_path=cast(Path | None, arguments.output),
                max_attempts=cast(int, arguments.max_attempts),
                timeout_seconds=cast(int, arguments.timeout_seconds),
                max_output_tokens=cast(int, arguments.max_output_tokens),
            )
            print(
                f"Created proposal v{refinement_result.proposal.iteration:04d}: "
                f'"{refinement_result.proposal.plan.title}".'
            )
            print(f"Review: {refinement_result.output_path / 'proposal.md'}")
            return 0
        if command == "accept":
            accepted = accept_exhibition_proposal(
                proposal_path=cast(Path, arguments.proposal),
                catalog_path=cast(Path, arguments.catalog),
                registry_path=cast(Path, arguments.registry),
                cover_path=cast(Path | None, arguments.cover),
            )
            print(f"Accepted draft exhibition: {accepted.slug}.")
            print(f"Plan: {accepted.plan_path}")
            print(f"Cover: {accepted.cover_path}")
            print(
                "Next: uv run museum exhibitions build "
                f"--slug {accepted.slug} --catalog {shlex.quote(str(arguments.catalog))}"
            )
            return 0

        registry_path = cast(Path, arguments.registry)
        if command == "validate":
            count = validate_registered_exhibitions(
                registry_path,
                cast(Path, arguments.catalog),
            )
            print(f"Valid exhibition registry: {count} definition(s).")
            return 0
        if command == "publish":
            public_registry = publish_exhibitions(
                registry_path,
                output_root=cast(Path, arguments.output_root),
                public_root=cast(Path, arguments.public_root),
            )
            print(f"Published {len(public_registry.exhibitions)} exhibition(s).")
            return 0
        if command == "list":
            definitions = list_registered_exhibitions(registry_path)
            if not definitions:
                print("No exhibitions are registered.")
            for definition in definitions:
                print(f"{definition.slug}\t{definition.status}\t{definition.summary}")
            return 0
        if command == "delete":
            deletion = delete_exhibition(
                registry_path,
                cast(str, arguments.slug),
                output_root=cast(Path, arguments.output_root),
                public_root=cast(Path, arguments.public_root),
                proposal_output_root=cast(Path, arguments.proposal_root),
                dry_run=not cast(bool, arguments.yes),
            )
            if deletion.dry_run:
                print(f"Dry run: would delete exhibition {deletion.slug} and remove:")
                for path in deletion.removed_paths:
                    print(f"- {path}")
                print("Re-run with --yes to delete.")
            else:
                print(f"Deleted exhibition {deletion.slug}. Removed:")
                for path in deletion.removed_paths:
                    print(f"- {path}")
            return 0
        if command == "set-status":
            updated = set_exhibition_status(
                registry_path,
                cast(str, arguments.slug),
                cast(Literal["draft", "published"], arguments.status),
            )
            print(f"{updated.slug} is now {updated.status}.")
            return 0

        authoring_registry = load_authoring_registry(registry_path)
        slugs = (
            [cast(str, arguments.slug)]
            if command == "build"
            else [definition.slug for definition in authoring_registry.exhibitions]
        )
        for slug in slugs:
            build_result = build_registered_exhibition(
                registry_path,
                cast(Path, arguments.catalog),
                slug,
                output_root=cast(Path, arguments.output_root),
                blender_bin=cast(Path | None, arguments.blender_bin),
                timeout_seconds=cast(int, arguments.timeout_seconds),
                replace=cast(bool, arguments.replace),
                dry_run=cast(bool, arguments.dry_run),
            )
            if build_result.dry_run:
                print(f"Valid exhibition dry run: {slug}.")
                print(f"Blender command: {shlex.join(build_result.command)}")
            else:
                assert build_result.manifest is not None
                print(
                    f'Built "{build_result.manifest.title}": '
                    f"{len(build_result.manifest.room_ids)} room(s), "
                    f"{len(build_result.manifest.artwork_ids)} artwork(s)."
                )
                print(f"Bundle: {build_result.output_path}")
        return 0
    except (
        CurationError,
        ExhibitionError,
        PlanRevisionError,
        SlicePreparationError,
        BlenderCommandError,
        BlenderArtifactError,
        OSError,
    ) as error:
        print("Exhibition operation failed:", file=sys.stderr)
        print(f"- {error}", file=sys.stderr)
        return 1
