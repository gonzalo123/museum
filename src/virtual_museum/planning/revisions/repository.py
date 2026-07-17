"""Integrity reads, writer locks and transactional history publication."""

import os
import shutil
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from pydantic import ValidationError

from virtual_museum.planning.models import MuseumPlan
from virtual_museum.planning.revisions.diff import create_plan_diff
from virtual_museum.planning.revisions.errors import PlanRevisionError, revision_error
from virtual_museum.planning.revisions.markdown import render_plan_diff_markdown
from virtual_museum.planning.revisions.models import (
    ArtifactDescriptor,
    PlanDiff,
    RevisionHistoryManifest,
)
from virtual_museum.planning.revisions.serialization import (
    canonical_json_bytes,
    manifest_payload_bytes,
    sha256_bytes,
)


@dataclass(frozen=True)
class LoadedHistory:
    """A completely verified history snapshot."""

    root: Path
    manifest: RevisionHistoryManifest
    plans: dict[int, MuseumPlan]


def load_history(root: Path) -> LoadedHistory:
    """Load and exhaustively verify one immutable history."""
    _require_directory(root, "history root")
    revisions_dir = root / "revisions"
    diffs_dir = root / "diffs"
    _require_directory(revisions_dir, "revisions directory")
    _require_directory(diffs_dir, "diffs directory")
    manifest_path = root / "manifest.json"
    if not _lexists(manifest_path):
        raise revision_error("HISTORY_NOT_FOUND", "missing manifest.json")
    manifest_bytes = _read_regular_file(manifest_path, "manifest.json")
    try:
        manifest = RevisionHistoryManifest.model_validate_json(manifest_bytes)
    except ValidationError as error:
        raise revision_error("HISTORY_SCHEMA_ERROR", _validation_message(error)) from error
    if canonical_json_bytes(manifest) != manifest_bytes:
        raise revision_error("HISTORY_INTEGRITY_ERROR", "manifest.json is not canonical")
    if sha256_bytes(manifest_payload_bytes(manifest)) != manifest.manifest_sha256:
        raise revision_error("HISTORY_INTEGRITY_ERROR", "manifest self-hash differs")

    expected_root = {"manifest.json", "revisions", "diffs"}
    actual_root = {item.name for item in root.iterdir()}
    if actual_root != expected_root:
        raise revision_error("HISTORY_PATH_ERROR", "history root contains unexpected entries")

    expected_revision_files: set[str] = set()
    expected_diff_files: set[str] = set()
    plans: dict[int, MuseumPlan] = {}
    plan_bytes: dict[int, bytes] = {}
    for entry in manifest.revisions:
        expected_revision_files.add(PurePosixPath(entry.plan.path).name)
        stored = _read_descriptor(root, entry.plan)
        try:
            plan = MuseumPlan.model_validate_json(stored)
        except ValidationError as error:
            raise revision_error(
                "HISTORY_INTEGRITY_ERROR",
                f"revision v{entry.version:04d} is not a MuseumPlan",
            ) from error
        if (
            plan.plan_version != entry.version
            or plan.schema_version != manifest.plan_schema_version
        ):
            raise revision_error(
                "HISTORY_INTEGRITY_ERROR",
                f"revision v{entry.version:04d} identity differs",
            )
        if canonical_json_bytes(plan) != stored:
            raise revision_error(
                "HISTORY_INTEGRITY_ERROR",
                f"revision v{entry.version:04d} is not canonical",
            )
        plans[entry.version] = plan
        plan_bytes[entry.version] = stored
        if entry.diff_from_parent is not None:
            expected_diff_files.add(PurePosixPath(entry.diff_from_parent.json_artifact.path).name)
            expected_diff_files.add(PurePosixPath(entry.diff_from_parent.markdown.path).name)

    _require_exact_children(revisions_dir, expected_revision_files)
    _require_exact_children(diffs_dir, expected_diff_files)

    for entry in manifest.revisions[1:]:
        assert entry.diff_from_parent is not None
        parent_version = entry.version - 1
        json_bytes = _read_descriptor(root, entry.diff_from_parent.json_artifact)
        markdown_bytes = _read_descriptor(root, entry.diff_from_parent.markdown)
        try:
            stored_diff = PlanDiff.model_validate_json(json_bytes)
        except ValidationError as error:
            raise revision_error(
                "HISTORY_SCHEMA_ERROR",
                f"diff v{parent_version:04d}-to-v{entry.version:04d} is invalid",
            ) from error
        if canonical_json_bytes(stored_diff) != json_bytes:
            raise revision_error("HISTORY_INTEGRITY_ERROR", "stored JSON diff is not canonical")
        expected_diff = create_plan_diff(
            plans[parent_version],
            plans[entry.version],
            history_id=manifest.history_id,
            before_sha256=sha256_bytes(plan_bytes[parent_version]),
            after_sha256=sha256_bytes(plan_bytes[entry.version]),
        )
        if stored_diff != expected_diff:
            raise revision_error("HISTORY_INTEGRITY_ERROR", "stored JSON diff differs")
        expected_markdown = render_plan_diff_markdown(expected_diff).encode()
        if markdown_bytes != expected_markdown:
            raise revision_error("HISTORY_INTEGRITY_ERROR", "stored Markdown diff differs")
    return LoadedHistory(root=root, manifest=manifest, plans=plans)


def descriptor_for(path: str, content: bytes) -> ArtifactDescriptor:
    """Describe exact prospective artifact bytes."""
    return ArtifactDescriptor(path=path, size=len(content), sha256=sha256_bytes(content))


def write_staged_file(root: Path, relative: str, content: bytes) -> None:
    """Write and fsync one file below a private staging history."""
    target = root.joinpath(*PurePosixPath(relative).parts)
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("wb") as handle:
        handle.write(content)
        handle.flush()
        os.fsync(handle.fileno())


def create_staging(root: Path) -> Path:
    """Create an empty sibling staging directory on the publication filesystem."""
    root.parent.mkdir(parents=True, exist_ok=True)
    return Path(tempfile.mkdtemp(prefix=f".{root.name}.staging-", dir=root.parent))


def copy_verified_history(source: Path, staging: Path) -> None:
    """Copy a previously verified history into an empty staging directory."""
    shutil.copytree(source, staging, dirs_exist_ok=True, copy_function=shutil.copy2)


def publish_staging(staging: Path, destination: Path, *, replace_existing: bool) -> None:
    """Publish a staged aggregate, rolling back an existing directory on failure."""
    if not replace_existing:
        if _lexists(destination):
            raise revision_error("HISTORY_ALREADY_EXISTS", "history destination already exists")
        try:
            os.replace(staging, destination)
        except OSError as error:
            raise revision_error(
                "REVISION_TRANSACTION_ERROR", "history publication failed"
            ) from error
        return

    backup = destination.parent / f".{destination.name}.backup"
    if _lexists(backup):
        raise revision_error("REVISION_TRANSACTION_ERROR", "history backup path already exists")
    try:
        os.replace(destination, backup)
        try:
            os.replace(staging, destination)
        except OSError:
            os.replace(backup, destination)
            raise
        shutil.rmtree(backup)
    except PlanRevisionError:
        raise
    except OSError as error:
        if not _lexists(destination) and _lexists(backup):
            os.replace(backup, destination)
        raise revision_error("REVISION_TRANSACTION_ERROR", "history publication failed") from error


@contextmanager
def writer_lock(root: Path) -> Iterator[None]:
    """Acquire an exclusive empty sibling lock for one history writer."""
    root.parent.mkdir(parents=True, exist_ok=True)
    lock = root.parent / f".{root.name}.lock"
    descriptor: int | None = None
    acquired = False
    try:
        try:
            descriptor = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        except FileExistsError as error:
            raise revision_error("HISTORY_BUSY", "history writer lock already exists") from error
        os.close(descriptor)
        descriptor = None
        acquired = True
        yield
    finally:
        if descriptor is not None:
            os.close(descriptor)
        if acquired and lock.exists() and not lock.is_symlink():
            lock.unlink()


def cleanup_staging(staging: Path | None) -> None:
    """Remove a private staging directory left before publication."""
    if staging is not None and staging.exists() and not staging.is_symlink():
        shutil.rmtree(staging)


def path_exists(path: Path) -> bool:
    """Return true for files, directories and broken symbolic links."""
    return _lexists(path)


def _read_descriptor(root: Path, descriptor: ArtifactDescriptor) -> bytes:
    target = root.joinpath(*PurePosixPath(descriptor.path).parts)
    content = _read_regular_file(target, descriptor.path)
    if len(content) != descriptor.size or sha256_bytes(content) != descriptor.sha256:
        raise revision_error("HISTORY_INTEGRITY_ERROR", f"artifact differs: {descriptor.path}")
    return content


def _read_regular_file(path: Path, label: str) -> bytes:
    if path.is_symlink() or not path.is_file():
        raise revision_error("HISTORY_PATH_ERROR", f"regular file required: {label}")
    try:
        return path.read_bytes()
    except OSError as error:
        raise revision_error(
            "HISTORY_INTEGRITY_ERROR", f"artifact cannot be read: {label}"
        ) from error


def _require_directory(path: Path, label: str) -> None:
    if path.is_symlink():
        raise revision_error("HISTORY_PATH_ERROR", f"symbolic link rejected: {label}")
    if not path.exists():
        raise revision_error("HISTORY_NOT_FOUND", f"missing {label}")
    if not path.is_dir():
        raise revision_error("HISTORY_PATH_ERROR", f"directory required: {label}")


def _require_exact_children(path: Path, expected: set[str]) -> None:
    actual: set[str] = set()
    for item in path.iterdir():
        if item.is_symlink() or not item.is_file():
            raise revision_error("HISTORY_PATH_ERROR", f"unexpected history entry: {item.name}")
        actual.add(item.name)
    if actual != expected:
        raise revision_error("HISTORY_PATH_ERROR", f"unexpected artifacts below {path.name}")


def _validation_message(error: ValidationError) -> str:
    return "; ".join(
        f"{'.'.join(str(part) for part in item['loc'])}: {item['msg']}"
        for item in error.errors(include_url=False)
    )


def _lexists(path: Path) -> bool:
    return os.path.lexists(path)
