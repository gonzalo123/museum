"""Safe registry mutations: deleting an exhibition or changing its status."""

import os
import shutil
import tempfile
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict

from exhibitions.models import AuthoringRegistry, ExhibitionDefinition
from exhibitions.publish import publish_exhibitions
from exhibitions.repository import find_definition, load_authoring_registry
from exhibitions.serialization import write_model
from settings import DEFAULT_SETTINGS


class ExhibitionDeletionResult(BaseModel):
    model_config = ConfigDict(extra="forbid", arbitrary_types_allowed=True)

    slug: str
    dry_run: bool
    removed_paths: list[Path]


def list_registered_exhibitions(registry_path: Path) -> list[ExhibitionDefinition]:
    return load_authoring_registry(registry_path).exhibitions


def delete_exhibition(
    registry_path: Path,
    slug: str,
    *,
    output_root: Path = DEFAULT_SETTINGS.exhibition_output_root,
    public_root: Path = DEFAULT_SETTINGS.exhibition_public_root,
    proposal_output_root: Path = DEFAULT_SETTINGS.proposal_output_root,
    repository_root: Path | None = None,
    dry_run: bool = True,
) -> ExhibitionDeletionResult:
    """Preview or perform the complete removal of one registered exhibition."""
    root = (repository_root or Path.cwd()).resolve()
    registry = load_authoring_registry(registry_path)
    definition = find_definition(registry, slug)

    candidates = [
        _history_root(root, definition.plan_path),
        _cover_root(root, definition.cover_source),
        output_root / slug,
        proposal_output_root / slug,
        *_orphaned_staging(root, output_root, slug),
    ]
    removed_paths = sorted({path.resolve() for path in candidates if _is_removable(path)})

    if dry_run:
        return ExhibitionDeletionResult(slug=slug, dry_run=True, removed_paths=removed_paths)

    remaining = [item for item in registry.exhibitions if item.slug != slug]
    updated_registry = AuthoringRegistry(exhibitions=remaining)
    _replace_registry(registry_path, updated_registry)
    publish_exhibitions(registry_path, output_root=output_root, public_root=public_root)

    for path in removed_paths:
        if _is_removable(path):
            shutil.rmtree(path)

    return ExhibitionDeletionResult(slug=slug, dry_run=False, removed_paths=removed_paths)


def set_exhibition_status(
    registry_path: Path,
    slug: str,
    status: Literal["draft", "published"],
) -> ExhibitionDefinition:
    """Flip one exhibition's draft/published status in the registry."""
    registry = load_authoring_registry(registry_path)
    definition = find_definition(registry, slug)
    updated = definition.model_copy(update={"status": status})
    remaining = [updated if item.slug == slug else item for item in registry.exhibitions]
    _replace_registry(registry_path, AuthoringRegistry(exhibitions=remaining))
    return updated


def _history_root(root: Path, plan_path: str) -> Path:
    # plan_path is always "<history>/revisions/museum-plan.vNNNN.json"
    return (root / plan_path).parents[1]


def _cover_root(root: Path, cover_source: str) -> Path:
    return (root / cover_source).parent


def _orphaned_staging(root: Path, output_root: Path, slug: str) -> list[Path]:
    # ponytail: fixed known prefixes left behind by an interrupted accept/build,
    # not a generic sweep of every dotfile. Nested staging under these is removed
    # together with its parent.
    return [
        *output_root.parent.glob(f".{slug}.exhibition-*"),
        *root.glob(f".{slug}.accept-*"),
    ]


def _is_removable(path: Path) -> bool:
    return path.is_dir() and not path.is_symlink()


def _replace_registry(registry_path: Path, registry: AuthoringRegistry) -> None:
    staging = Path(
        tempfile.mkdtemp(prefix=f".{registry_path.name}.delete-", dir=registry_path.parent)
    )
    try:
        staged_registry = staging / registry_path.name
        write_model(registry, staged_registry)
        load_authoring_registry(staged_registry)
        os.replace(staged_registry, registry_path)
    finally:
        if staging.exists() and not staging.is_symlink():
            shutil.rmtree(staging)
