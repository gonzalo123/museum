"""Transactional proposal publication and exhaustive verification."""

import os
import shutil
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from pydantic import ValidationError

from virtual_museum.catalog.models import Catalog
from virtual_museum.curator.llm.context import build_curation_context
from virtual_museum.curator.llm.errors import CurationError, curation_error
from virtual_museum.curator.llm.models import (
    CurationReport,
    ProposalArtifacts,
)
from virtual_museum.curator.llm.policy import policy_issues
from virtual_museum.curator.llm.prompt import build_initial_messages, messages_sha256
from virtual_museum.planning.models import MuseumPlan
from virtual_museum.planning.revisions.diff import create_plan_diff
from virtual_museum.planning.revisions.markdown import render_plan_diff_markdown
from virtual_museum.planning.revisions.models import ArtifactDescriptor, PlanDiff
from virtual_museum.planning.revisions.repository import descriptor_for
from virtual_museum.planning.revisions.serialization import canonical_json_bytes, sha256_bytes
from virtual_museum.planning.validation import PlanValidator

PROPOSAL_FILES = {
    "museum-plan.json",
    "candidate-diff.json",
    "candidate-diff.md",
    "curation-report.json",
}


def proposal_artifacts(
    plan_bytes: bytes,
    diff_bytes: bytes,
    markdown_bytes: bytes,
) -> ProposalArtifacts:
    """Describe the three proposal artifacts referenced by the report."""
    return ProposalArtifacts(
        plan=descriptor_for("museum-plan.json", plan_bytes),
        json_diff=descriptor_for("candidate-diff.json", diff_bytes),
        markdown_diff=descriptor_for("candidate-diff.md", markdown_bytes),
    )


def report_payload_bytes(report: CurationReport) -> bytes:
    """Serialize a report without its self-hash."""
    payload = report.model_dump(mode="json")
    del payload["report_sha256"]
    return canonical_json_bytes(payload)


def finalize_report(report: CurationReport) -> CurationReport:
    """Set the canonical report self-hash."""
    return report.model_copy(update={"report_sha256": sha256_bytes(report_payload_bytes(report))})


@contextmanager
def proposal_lock(output_path: Path) -> Iterator[None]:
    """Hold one exclusive sibling lock for the complete generation."""
    try:
        output_path.parent.mkdir(parents=True, exist_ok=True)
    except OSError as error:
        raise curation_error(
            "CURATION_TRANSACTION_ERROR", "proposal parent cannot be prepared"
        ) from error
    lock_path = output_path.parent / f".{output_path.name}.lock"
    descriptor: int | None = None
    acquired = False
    try:
        try:
            descriptor = os.open(lock_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        except FileExistsError as error:
            raise curation_error("CURATION_BUSY", "proposal writer lock already exists") from error
        except OSError as error:
            raise curation_error(
                "CURATION_TRANSACTION_ERROR", "proposal writer lock cannot be created"
            ) from error
        os.close(descriptor)
        descriptor = None
        acquired = True
        yield
    finally:
        if descriptor is not None:
            os.close(descriptor)
        if acquired and lock_path.exists() and not lock_path.is_symlink():
            try:
                lock_path.unlink()
            except OSError as error:
                raise curation_error(
                    "CURATION_TRANSACTION_ERROR", "proposal writer lock cannot be removed"
                ) from error


def path_exists(path: Path) -> bool:
    """Return true for regular entries, directories and broken symlinks."""
    return os.path.lexists(path)


def publish_proposal(
    output_path: Path,
    *,
    plan_bytes: bytes,
    diff_bytes: bytes,
    markdown_bytes: bytes,
    report: CurationReport,
    base_plan: MuseumPlan,
    base_plan_sha256: str,
    catalog: Catalog,
    catalog_bytes: bytes,
) -> None:
    """Stage, verify and atomically publish a new proposal directory."""
    if path_exists(output_path):
        raise curation_error("CURATION_OUTPUT_EXISTS", "proposal destination already exists")
    staging: Path | None = None
    try:
        staging = Path(
            tempfile.mkdtemp(
                prefix=f".{output_path.name}.staging-",
                dir=output_path.parent,
            )
        )
        _write_file(staging / "museum-plan.json", plan_bytes)
        _write_file(staging / "candidate-diff.json", diff_bytes)
        _write_file(staging / "candidate-diff.md", markdown_bytes)
        _write_file(staging / "curation-report.json", canonical_json_bytes(report))
        verify_proposal(
            staging,
            base_plan=base_plan,
            base_plan_sha256=base_plan_sha256,
            catalog=catalog,
            catalog_bytes=catalog_bytes,
        )
        if path_exists(output_path):
            raise curation_error("CURATION_OUTPUT_EXISTS", "proposal destination already exists")
        os.replace(staging, output_path)
        staging = None
    except CurationError:
        raise
    except OSError as error:
        raise curation_error("CURATION_TRANSACTION_ERROR", "proposal publication failed") from error
    finally:
        if staging is not None and staging.exists() and not staging.is_symlink():
            shutil.rmtree(staging)


def verify_proposal(
    root: Path,
    *,
    base_plan: MuseumPlan,
    base_plan_sha256: str,
    catalog: Catalog,
    catalog_bytes: bytes,
) -> CurationReport:
    """Exhaustively verify one staged or published proposal."""
    if root.is_symlink() or not root.is_dir():
        raise curation_error("CURATION_TRANSACTION_ERROR", "proposal directory is invalid")
    entries = list(root.iterdir())
    if {entry.name for entry in entries} != PROPOSAL_FILES or any(
        entry.is_symlink() or not entry.is_file() for entry in entries
    ):
        raise curation_error("CURATION_TRANSACTION_ERROR", "proposal contains unexpected entries")

    report_bytes = _read_file(root / "curation-report.json")
    try:
        report = CurationReport.model_validate_json(report_bytes, strict=True)
    except ValidationError as error:
        raise curation_error(
            "CURATION_TRANSACTION_ERROR", "curation report schema is invalid"
        ) from error
    if canonical_json_bytes(report) != report_bytes:
        raise curation_error("CURATION_TRANSACTION_ERROR", "curation report is not canonical")
    if report.report_sha256 != sha256_bytes(report_payload_bytes(report)):
        raise curation_error("CURATION_TRANSACTION_ERROR", "curation report self-hash differs")

    plan_bytes = _read_descriptor(root, report.artifacts.plan)
    diff_bytes = _read_descriptor(root, report.artifacts.json_diff)
    markdown_bytes = _read_descriptor(root, report.artifacts.markdown_diff)
    try:
        plan = MuseumPlan.model_validate_json(plan_bytes, strict=True)
        diff = PlanDiff.model_validate_json(diff_bytes, strict=True)
    except ValidationError as error:
        raise curation_error(
            "CURATION_TRANSACTION_ERROR", "proposal plan or diff schema is invalid"
        ) from error
    if canonical_json_bytes(plan) != plan_bytes or canonical_json_bytes(diff) != diff_bytes:
        raise curation_error(
            "CURATION_TRANSACTION_ERROR", "proposal JSON artifacts are not canonical"
        )

    catalog_sha256 = sha256_bytes(catalog_bytes)
    if (
        report.history.base_version != base_plan.plan_version
        or report.history.base_plan_sha256 != base_plan_sha256
        or report.history.candidate_version != plan.plan_version
        or report.catalog.size != len(catalog_bytes)
        or report.catalog.sha256 != catalog_sha256
        or report.artifacts.plan.sha256 != sha256_bytes(plan_bytes)
    ):
        raise curation_error("CURATION_TRANSACTION_ERROR", "proposal identities are inconsistent")
    if report.instruction_sha256 != sha256_bytes(plan.request.prompt.encode("utf-8")):
        raise curation_error("CURATION_TRANSACTION_ERROR", "proposal instruction hash differs")
    context, context_bytes = build_curation_context(
        history_id=report.history.history_id,
        base_plan=base_plan,
        base_plan_sha256=base_plan_sha256,
        catalog=catalog,
        instruction=plan.request.prompt,
    )
    initial_messages = build_initial_messages(context, context_bytes)
    if report.context_sha256 != sha256_bytes(
        context_bytes
    ) or report.initial_messages_sha256 != messages_sha256(initial_messages):
        raise curation_error("CURATION_TRANSACTION_ERROR", "proposal prompt hashes differ")
    issues = policy_issues(base_plan, plan, instruction=plan.request.prompt)
    if issues:
        raise curation_error("CURATION_TRANSACTION_ERROR", "proposal policy verification failed")
    validation = PlanValidator().validate(plan, catalog)
    if not validation.valid:
        raise curation_error("CURATION_TRANSACTION_ERROR", "proposal plan validation failed")

    expected_diff = create_plan_diff(
        base_plan,
        plan,
        history_id=report.history.history_id,
        before_sha256=base_plan_sha256,
        after_sha256=sha256_bytes(plan_bytes),
    )
    if diff != expected_diff or not _has_substantive_change(diff):
        raise curation_error("CURATION_TRANSACTION_ERROR", "proposal diff differs or is empty")
    if markdown_bytes != render_plan_diff_markdown(expected_diff).encode("utf-8"):
        raise curation_error("CURATION_TRANSACTION_ERROR", "proposal Markdown diff differs")
    return report


def _has_substantive_change(diff: PlanDiff) -> bool:
    return any(
        not (change.category == "request" and change.field == "prompt") for change in diff.changes
    )


def _write_file(path: Path, content: bytes) -> None:
    with path.open("wb") as handle:
        handle.write(content)
        handle.flush()
        os.fsync(handle.fileno())


def _read_file(path: Path) -> bytes:
    if path.is_symlink() or not path.is_file():
        raise curation_error("CURATION_TRANSACTION_ERROR", "proposal regular file required")
    try:
        return path.read_bytes()
    except OSError as error:
        raise curation_error(
            "CURATION_TRANSACTION_ERROR", "proposal artifact cannot be read"
        ) from error


def _read_descriptor(root: Path, descriptor: ArtifactDescriptor) -> bytes:
    content = _read_file(root / descriptor.path)
    if len(content) != descriptor.size or sha256_bytes(content) != descriptor.sha256:
        raise curation_error("CURATION_TRANSACTION_ERROR", "proposal artifact digest differs")
    return content
