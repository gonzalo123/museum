"""Strict reads and safe path resolution for exhibition authoring data."""

from pathlib import Path

from pydantic import ValidationError

from exhibitions.errors import ExhibitionError
from exhibitions.models import AuthoringRegistry, ExhibitionDefinition


def load_authoring_registry(path: Path) -> AuthoringRegistry:
    try:
        return AuthoringRegistry.model_validate_json(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, ValidationError) as error:
        raise ExhibitionError("EXHIBITION_REGISTRY_INVALID", str(error)) from error


def find_definition(registry: AuthoringRegistry, slug: str) -> ExhibitionDefinition:
    definition = next((item for item in registry.exhibitions if item.slug == slug), None)
    if definition is None:
        raise ExhibitionError("EXHIBITION_NOT_FOUND", f"exhibition is not registered: {slug}")
    return definition


def resolve_repository_path(root: Path, relative: str) -> Path:
    resolved_root = root.resolve()
    resolved = (resolved_root / relative).resolve()
    try:
        resolved.relative_to(resolved_root)
    except ValueError as error:
        raise ExhibitionError(
            "EXHIBITION_PATH_UNSAFE", f"path escapes repository: {relative}"
        ) from error
    return resolved
