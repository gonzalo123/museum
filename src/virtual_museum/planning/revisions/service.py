"""Application service for validated immutable MuseumPlan revisions."""

from dataclasses import dataclass
from pathlib import Path

from pydantic import ValidationError

from virtual_museum.catalog.models import Catalog
from virtual_museum.planning.models import MuseumPlan
from virtual_museum.planning.revisions.diff import create_plan_diff
from virtual_museum.planning.revisions.errors import (
    PlanRevisionError,
    RevisionIssue,
    revision_error,
)
from virtual_museum.planning.revisions.markdown import render_plan_diff_markdown
from virtual_museum.planning.revisions.models import (
    AdjacentDiffDescriptor,
    ExternalArtifactDigest,
    PlanDiff,
    RevisionEntry,
    RevisionHistoryManifest,
    normalize_revision_message,
)
from virtual_museum.planning.revisions.repository import (
    cleanup_staging,
    copy_verified_history,
    create_staging,
    descriptor_for,
    load_history,
    path_exists,
    publish_staging,
    write_staged_file,
    writer_lock,
)
from virtual_museum.planning.revisions.serialization import (
    ZERO_SHA256,
    canonical_json_bytes,
    finalize_manifest,
    sha256_bytes,
)
from virtual_museum.planning.validation import PlanValidator

DEFAULT_HISTORY_PATH = Path("output/plans/nymphs")
DEFAULT_HISTORY_ID = "nymphs"
DEFAULT_INITIAL_MESSAGE = "Initial accepted plan"


@dataclass(frozen=True)
class InitializedHistory:
    """Observable initialization result."""

    history_path: Path
    manifest: RevisionHistoryManifest
    revision: RevisionEntry


@dataclass(frozen=True)
class AcceptedRevision:
    """Observable accepted append result."""

    history_path: Path
    manifest: RevisionHistoryManifest
    revision: RevisionEntry


def initialize_history(
    history_path: Path,
    history_id: str,
    plan_path: Path,
    catalog_path: Path,
    *,
    message: str = DEFAULT_INITIAL_MESSAGE,
) -> InitializedHistory:
    """Create a version-1 history from a fully validated plan and catalog."""
    normalized_message = _message(message)
    plan = _load_plan(plan_path)
    catalog, catalog_bytes = _load_catalog(catalog_path)
    if plan.plan_version != 1:
        raise revision_error("REVISION_VERSION_ERROR", "initial plan_version must be 1")
    _validate_plan(plan, catalog)
    plan_bytes = canonical_json_bytes(plan)
    plan_descriptor = descriptor_for("revisions/museum-plan.v0001.json", plan_bytes)
    revision = RevisionEntry(
        version=1,
        message=normalized_message,
        plan=plan_descriptor,
    )
    try:
        manifest = RevisionHistoryManifest(
            manifest_sha256=ZERO_SHA256,
            history_id=history_id,
            catalog=ExternalArtifactDigest(
                size=len(catalog_bytes),
                sha256=sha256_bytes(catalog_bytes),
            ),
            latest_version=1,
            revisions=[revision],
        )
    except ValidationError as error:
        raise revision_error("HISTORY_SCHEMA_ERROR", _schema_message(error)) from error
    manifest = finalize_manifest(manifest)

    staging: Path | None = None
    with writer_lock(history_path):
        if path_exists(history_path):
            raise revision_error("HISTORY_ALREADY_EXISTS", "history destination already exists")
        try:
            staging = create_staging(history_path)
            (staging / "revisions").mkdir()
            (staging / "diffs").mkdir()
            write_staged_file(staging, plan_descriptor.path, plan_bytes)
            write_staged_file(staging, "manifest.json", canonical_json_bytes(manifest))
            load_history(staging)
            publish_staging(staging, history_path, replace_existing=False)
            staging = None
        except PlanRevisionError:
            raise
        except OSError as error:
            raise revision_error(
                "REVISION_TRANSACTION_ERROR", "history initialization failed"
            ) from error
        finally:
            cleanup_staging(staging)
    return InitializedHistory(history_path=history_path, manifest=manifest, revision=revision)


def accept_revision(
    history_path: Path,
    candidate_path: Path,
    catalog_path: Path,
    *,
    message: str,
) -> AcceptedRevision:
    """Validate and transactionally append the next plan revision."""
    normalized_message = _message(message)
    staging: Path | None = None
    with writer_lock(history_path):
        loaded = load_history(history_path)
        catalog, catalog_bytes = _load_catalog(catalog_path)
        if (
            len(catalog_bytes) != loaded.manifest.catalog.size
            or sha256_bytes(catalog_bytes) != loaded.manifest.catalog.sha256
        ):
            raise revision_error("CATALOG_MISMATCH", "catalog bytes differ from history")
        candidate = _load_plan(candidate_path)
        expected_version = loaded.manifest.latest_version + 1
        if expected_version > 9999 or candidate.plan_version != expected_version:
            raise revision_error(
                "REVISION_VERSION_ERROR",
                f"candidate plan_version must be {expected_version}",
            )
        _validate_plan(candidate, catalog)
        parent_entry = loaded.manifest.revisions[-1]
        parent = loaded.plans[parent_entry.version]
        candidate_bytes = canonical_json_bytes(candidate)
        candidate_path_relative = f"revisions/museum-plan.v{expected_version:04d}.json"
        candidate_descriptor = descriptor_for(candidate_path_relative, candidate_bytes)
        diff = create_plan_diff(
            parent,
            candidate,
            history_id=loaded.manifest.history_id,
            before_sha256=parent_entry.plan.sha256,
            after_sha256=candidate_descriptor.sha256,
        )
        if not diff.changes:
            raise revision_error(
                "REVISION_NO_CHANGES",
                "candidate changes only revision metadata or non-semantic ordering",
            )
        json_path = f"diffs/v{parent_entry.version:04d}-to-v{expected_version:04d}.json"
        markdown_path = f"diffs/v{parent_entry.version:04d}-to-v{expected_version:04d}.md"
        diff_bytes = canonical_json_bytes(diff)
        markdown_bytes = render_plan_diff_markdown(diff).encode()
        adjacent = AdjacentDiffDescriptor(
            from_version=parent_entry.version,
            to_version=expected_version,
            json=descriptor_for(json_path, diff_bytes),
            markdown=descriptor_for(markdown_path, markdown_bytes),
        )
        revision = RevisionEntry(
            version=expected_version,
            parent_version=parent_entry.version,
            parent_plan_sha256=parent_entry.plan.sha256,
            message=normalized_message,
            plan=candidate_descriptor,
            diff_from_parent=adjacent,
        )
        try:
            manifest = RevisionHistoryManifest.model_validate(
                {
                    **loaded.manifest.model_dump(mode="json", by_alias=True),
                    "manifest_sha256": ZERO_SHA256,
                    "latest_version": expected_version,
                    "revisions": [
                        *loaded.manifest.model_dump(mode="json", by_alias=True)["revisions"],
                        revision.model_dump(mode="json", by_alias=True),
                    ],
                }
            )
        except ValidationError as error:
            raise revision_error("HISTORY_SCHEMA_ERROR", _schema_message(error)) from error
        manifest = finalize_manifest(manifest)
        try:
            staging = create_staging(history_path)
            copy_verified_history(history_path, staging)
            write_staged_file(staging, candidate_descriptor.path, candidate_bytes)
            write_staged_file(staging, adjacent.json_artifact.path, diff_bytes)
            write_staged_file(staging, adjacent.markdown.path, markdown_bytes)
            write_staged_file(staging, "manifest.json", canonical_json_bytes(manifest))
            load_history(staging)
            publish_staging(staging, history_path, replace_existing=True)
            staging = None
        except PlanRevisionError:
            raise
        except OSError as error:
            raise revision_error("REVISION_TRANSACTION_ERROR", "revision append failed") from error
        finally:
            cleanup_staging(staging)
    return AcceptedRevision(history_path=history_path, manifest=manifest, revision=revision)


def list_revisions(history_path: Path) -> RevisionHistoryManifest:
    """Return the manifest only after complete integrity verification."""
    return load_history(history_path).manifest


def diff_revisions(history_path: Path, from_version: int, to_version: int) -> PlanDiff:
    """Compute a verified adjacent, non-adjacent or reverse semantic diff."""
    loaded = load_history(history_path)
    if (
        from_version == to_version
        or from_version not in loaded.plans
        or to_version not in loaded.plans
    ):
        raise revision_error("REVISION_RANGE_ERROR", "diff revisions must exist and be distinct")
    before_entry = loaded.manifest.revisions[from_version - 1]
    after_entry = loaded.manifest.revisions[to_version - 1]
    return create_plan_diff(
        loaded.plans[from_version],
        loaded.plans[to_version],
        history_id=loaded.manifest.history_id,
        before_sha256=before_entry.plan.sha256,
        after_sha256=after_entry.plan.sha256,
    )


def _load_plan(path: Path) -> MuseumPlan:
    try:
        return MuseumPlan.model_validate_json(path.read_bytes())
    except (OSError, ValidationError) as error:
        message = (
            _schema_message(error) if isinstance(error, ValidationError) else "plan cannot be read"
        )
        raise revision_error("PLAN_SCHEMA_ERROR", message) from error


def _load_catalog(path: Path) -> tuple[Catalog, bytes]:
    try:
        content = path.read_bytes()
        return Catalog.model_validate_json(content), content
    except (OSError, ValidationError) as error:
        message = (
            _schema_message(error)
            if isinstance(error, ValidationError)
            else "catalog cannot be read"
        )
        raise revision_error("CATALOG_MISMATCH", message) from error


def _validate_plan(plan: MuseumPlan, catalog: Catalog) -> None:
    report = PlanValidator().validate(plan, catalog)
    if report.valid:
        return
    issues = [
        RevisionIssue(
            code="PLAN_VALIDATION_ERROR",
            message=(
                f"{error.code}"
                f"{f' room={error.room_id}' if error.room_id else ''}"
                f"{f' artwork={error.artwork_id}' if error.artwork_id else ''}: {error.message}"
            ),
        )
        for error in report.errors
    ]
    raise PlanRevisionError(issues)


def _message(value: str) -> str:
    try:
        return normalize_revision_message(value)
    except ValueError as error:
        raise revision_error("REVISION_MESSAGE_ERROR", str(error)) from error


def _schema_message(error: ValidationError) -> str:
    return "; ".join(
        f"{'.'.join(str(part) for part in item['loc'])}: {item['msg']}"
        for item in error.errors(include_url=False)
    )
