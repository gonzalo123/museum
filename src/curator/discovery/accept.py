"""Transactional materialization of an accepted exhibition proposal."""

import os
import shutil
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from PIL import Image, UnidentifiedImageError

from catalog.models import Catalog
from curator.discovery.models import AcceptedExhibition, ExhibitionProposal
from curator.discovery.repository import verify_proposal
from curator.llm.errors import CurationError, curation_error
from exhibitions.models import (
    AuthoringRegistry,
    ExhibitionDefinition,
)
from exhibitions.repository import load_authoring_registry
from exhibitions.serialization import write_model
from planning.revisions.errors import PlanRevisionError
from planning.revisions.serialization import canonical_json_bytes
from planning.revisions.service import initialize_history

_COVER_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp"}


def accept_proposal(
    *,
    proposal_path: Path,
    catalog_path: Path,
    registry_path: Path,
    repository_root: Path | None,
    cover_path: Path | None,
) -> AcceptedExhibition:
    """Create plan history, cover and draft registry entry with rollback semantics."""
    root = (repository_root or Path.cwd()).resolve()
    registry = _repository_path(root, registry_path)
    loaded = verify_proposal(proposal_path, catalog_path=catalog_path)
    slug = loaded.proposal.slug
    history_target = root / "output" / "plans" / slug
    source_target = registry.parent / slug
    if source_target.parent.is_symlink() or not source_target.parent.is_dir():
        raise curation_error("CURATION_CONTEXT_ERROR", "exhibition authoring root is invalid")

    current_registry = load_authoring_registry(registry)
    if any(definition.slug == slug for definition in current_registry.exhibitions):
        raise curation_error("CURATION_OUTPUT_EXISTS", "exhibition slug is already registered")
    if _lexists(history_target) or _lexists(source_target):
        raise curation_error("CURATION_OUTPUT_EXISTS", "accepted exhibition destination exists")
    registry_bytes = _read_regular(registry)

    selected_cover = _select_cover_source(
        root=root,
        proposal=loaded.proposal,
        catalog=loaded.catalog,
        explicit=cover_path,
    )
    cover_suffix = selected_cover.suffix.lower()
    plan_relative = (history_target / "revisions" / "museum-plan.v0001.json").relative_to(root)
    cover_relative = (source_target / f"cover{cover_suffix}").relative_to(root)
    definition = ExhibitionDefinition(
        slug=slug,
        status="draft",
        summary=loaded.proposal.summary,
        plan_path=plan_relative.as_posix(),
        cover_source=cover_relative.as_posix(),
        localizations={},
    )
    updated_registry = AuthoringRegistry(exhibitions=[*current_registry.exhibitions, definition])

    staging: Path | None = None
    published_history = False
    published_source = False
    registry_backup = registry.with_name(f".{registry.name}.accept-backup")
    with _accept_lock(registry):
        try:
            if _read_regular(registry) != registry_bytes:
                raise curation_error("CURATION_STALE_BASE", "exhibition registry changed")
            if _lexists(history_target) or _lexists(source_target) or _lexists(registry_backup):
                raise curation_error("CURATION_OUTPUT_EXISTS", "acceptance destination changed")
            verified = verify_proposal(proposal_path, catalog_path=catalog_path)
            if verified.proposal_bytes != loaded.proposal_bytes:
                raise curation_error("CURATION_STALE_BASE", "proposal changed before acceptance")

            staging = Path(tempfile.mkdtemp(prefix=f".{slug}.accept-", dir=root))
            plan_input = staging / "museum-plan.json"
            plan_input.write_bytes(canonical_json_bytes(loaded.proposal.plan))
            staged_history = staging / "history"
            initialize_history(
                staged_history,
                slug,
                plan_input,
                catalog_path,
                message="Initial plan accepted from AI discovery proposal.",
            )
            staged_source = staging / "source"
            staged_source.mkdir()
            shutil.copyfile(selected_cover, staged_source / f"cover{cover_suffix}")
            _validate_cover(staged_source / f"cover{cover_suffix}")
            staged_registry = staging / "index.json"
            write_model(updated_registry, staged_registry)
            load_authoring_registry(staged_registry)

            history_target.parent.mkdir(parents=True, exist_ok=True)
            os.replace(staged_history, history_target)
            published_history = True
            os.replace(staged_source, source_target)
            published_source = True
            os.replace(registry, registry_backup)
            try:
                os.replace(staged_registry, registry)
                registry_backup.unlink()
            except OSError:
                if registry.exists() and registry_backup.exists():
                    os.replace(registry, staging / "failed-index.json")
                if registry_backup.exists() and not registry.exists():
                    os.replace(registry_backup, registry)
                raise
        except CurationError:
            _rollback_new_outputs(
                history_target, source_target, published_history, published_source
            )
            raise
        except PlanRevisionError as error:
            _rollback_new_outputs(
                history_target, source_target, published_history, published_source
            )
            raise curation_error(
                "CURATION_TRANSACTION_ERROR", "initial plan history could not be created"
            ) from error
        except OSError as error:
            if registry_backup.exists() and not registry.exists():
                os.replace(registry_backup, registry)
            _rollback_new_outputs(
                history_target, source_target, published_history, published_source
            )
            raise curation_error(
                "CURATION_TRANSACTION_ERROR", "exhibition acceptance failed"
            ) from error
        finally:
            if staging is not None and staging.exists() and not staging.is_symlink():
                shutil.rmtree(staging)

    plan_path = history_target / "revisions" / "museum-plan.v0001.json"
    return AcceptedExhibition(
        slug=slug,
        history_path=history_target,
        plan_path=plan_path,
        cover_path=source_target / f"cover{cover_suffix}",
        registry_path=registry,
    )


def _select_cover_source(
    *, root: Path, proposal: ExhibitionProposal, catalog: Catalog, explicit: Path | None
) -> Path:
    if explicit is not None:
        selected = (
            _repository_path(root, explicit) if not explicit.is_absolute() else explicit.resolve()
        )
        _validate_cover(selected)
        return selected
    plan = proposal.plan
    artwork_id = plan.request.final_artwork_id or plan.route[-1].artwork_id
    artwork = next(item for item in catalog.artworks if item.id == artwork_id)
    image = next(item for item in artwork.images if item.display_image)
    selected = _repository_path(root, Path(catalog.source.root) / image.source_path)
    _validate_cover(selected)
    return selected


def _validate_cover(path: Path) -> None:
    try:
        if path.is_symlink() or not path.is_file() or path.suffix.lower() not in _COVER_EXTENSIONS:
            raise curation_error("CURATION_CONTEXT_ERROR", "cover must be a regular PNG/JPEG/WebP")
        with Image.open(path) as image:
            image.verify()
    except (OSError, UnidentifiedImageError) as error:
        raise curation_error("CURATION_CONTEXT_ERROR", "cover image is invalid") from error


def _repository_path(root: Path, value: Path) -> Path:
    candidate = value.resolve() if value.is_absolute() else (root / value).resolve()
    try:
        candidate.relative_to(root)
    except ValueError as error:
        raise curation_error("CURATION_CONTEXT_ERROR", "path escapes repository") from error
    return candidate


@contextmanager
def _accept_lock(registry: Path) -> Iterator[None]:
    lock = registry.with_name(f".{registry.name}.accept.lock")
    descriptor: int | None = None
    acquired = False
    try:
        try:
            descriptor = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        except FileExistsError as error:
            raise curation_error("CURATION_BUSY", "exhibition acceptance lock exists") from error
        os.close(descriptor)
        descriptor = None
        acquired = True
        yield
    finally:
        if descriptor is not None:
            os.close(descriptor)
        if acquired and lock.exists() and not lock.is_symlink():
            lock.unlink()


def _rollback_new_outputs(
    history: Path, source: Path, published_history: bool, published_source: bool
) -> None:
    if published_source and source.exists() and not source.is_symlink():
        shutil.rmtree(source)
    if published_history and history.exists() and not history.is_symlink():
        shutil.rmtree(history)


def _read_regular(path: Path) -> bytes:
    try:
        if path.is_symlink() or not path.is_file():
            raise OSError("not a regular file")
        return path.read_bytes()
    except OSError as error:
        raise curation_error("CURATION_CONTEXT_ERROR", "registry cannot be read") from error


def _lexists(path: Path) -> bool:
    return os.path.lexists(path)
