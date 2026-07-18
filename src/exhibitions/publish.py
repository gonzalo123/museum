"""Transactional publication of all registered static exhibition bundles."""

import shutil
import tempfile
from pathlib import Path

from blender.artifacts import publish_staged_build
from exhibitions.models import (
    ExhibitionLocalization,
    PublicExhibition,
    PublicMenuLocalization,
    PublicRegistry,
)
from exhibitions.repository import load_authoring_registry
from exhibitions.serialization import describe_public, write_model
from exhibitions.verify import verify_exhibition_bundle
from settings import DEFAULT_SETTINGS


def publish_exhibitions(
    registry_path: Path,
    *,
    output_root: Path = DEFAULT_SETTINGS.exhibition_output_root,
    public_root: Path = DEFAULT_SETTINGS.exhibition_public_root,
) -> PublicRegistry:
    registry = load_authoring_registry(registry_path)
    public_root.parent.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=".exhibitions.publish-", dir=public_root.parent))
    try:
        entries: list[PublicExhibition] = []
        for definition in registry.exhibitions:
            if definition.status != "published":
                continue
            source = output_root / definition.slug
            manifest = verify_exhibition_bundle(source)
            destination = staging / definition.slug
            shutil.copytree(source, destination)
            localizations = {}
            for language, localized_definition in definition.localizations.items():
                descriptor = manifest.localizations.get(language)
                if descriptor is None:
                    continue
                localized = ExhibitionLocalization.model_validate_json(
                    (source / descriptor.path).read_text(encoding="utf-8")
                )
                localizations[language] = PublicMenuLocalization(
                    title=localized.title,
                    summary=localized_definition.summary,
                )
            entries.append(
                PublicExhibition(
                    slug=definition.slug,
                    title=manifest.title,
                    summary=definition.summary,
                    room_count=len(manifest.room_ids),
                    artwork_count=len(manifest.artwork_ids),
                    manifest=describe_public(
                        destination / "exhibition-manifest.json", definition.slug
                    ),
                    cover=describe_public(destination / manifest.cover.path, definition.slug),
                    localizations=localizations,
                )
            )
        public_registry = PublicRegistry(exhibitions=entries)
        write_model(public_registry, staging / "index.json")
        PublicRegistry.model_validate_json((staging / "index.json").read_text(encoding="utf-8"))
        publish_staged_build(staging, public_root)
        return public_registry
    finally:
        if staging.exists():
            shutil.rmtree(staging)
