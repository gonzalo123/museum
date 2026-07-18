"""Registry-driven generic exhibition build orchestration."""

import shutil
import tempfile
from pathlib import Path

from PIL import Image, UnidentifiedImageError
from pydantic import BaseModel, ConfigDict, ValidationError

from blender.artifacts import publish_staged_build
from blender.complete_models import MuseumContent
from blender.complete_pipeline import build_complete_museum
from catalog.models import Catalog
from exhibitions.errors import ExhibitionError
from exhibitions.models import (
    ExhibitionDefinition,
    ExhibitionLocalization,
    ExhibitionManifest,
)
from exhibitions.repository import (
    find_definition,
    load_authoring_registry,
    resolve_repository_path,
)
from exhibitions.serialization import describe, write_model
from exhibitions.verify import validate_localization, verify_exhibition_bundle
from planning.models import MuseumPlan
from planning.validation import PlanValidator
from settings import DEFAULT_SETTINGS


class ExhibitionBuildResult(BaseModel):
    model_config = ConfigDict(extra="forbid", arbitrary_types_allowed=True)

    slug: str
    output_path: Path
    dry_run: bool
    command: list[str]
    manifest: ExhibitionManifest | None = None


def validate_registered_exhibitions(
    registry_path: Path,
    catalog_path: Path,
    *,
    repository_root: Path | None = None,
) -> int:
    root = (repository_root or Path.cwd()).resolve()
    registry = load_authoring_registry(registry_path)
    catalog = _load_catalog(catalog_path)
    for definition in registry.exhibitions:
        _validated_inputs(definition, catalog, root)
    return len(registry.exhibitions)


def build_registered_exhibition(
    registry_path: Path,
    catalog_path: Path,
    slug: str,
    *,
    output_root: Path = DEFAULT_SETTINGS.exhibition_output_root,
    repository_root: Path | None = None,
    blender_bin: Path | None = None,
    timeout_seconds: int = DEFAULT_SETTINGS.blender_timeout_seconds,
    replace: bool = False,
    dry_run: bool = False,
) -> ExhibitionBuildResult:
    root = (repository_root or Path.cwd()).resolve()
    registry = load_authoring_registry(registry_path)
    definition = find_definition(registry, slug)
    catalog = _load_catalog(catalog_path)
    plan_path, cover_path, localization_paths = _validated_inputs(definition, catalog, root)
    target = output_root / definition.slug
    if target.exists() and not replace:
        raise ExhibitionError(
            "EXHIBITION_OUTPUT_EXISTS",
            f"bundle already exists; pass --replace: {target}",
        )

    if dry_run:
        result = build_complete_museum(
            plan_path,
            catalog_path,
            exhibition_slug=definition.slug,
            output_path=target,
            blender_bin=blender_bin,
            timeout_seconds=timeout_seconds,
            dry_run=True,
            source_base=root,
        )
        return ExhibitionBuildResult(
            slug=definition.slug,
            output_path=target,
            dry_run=True,
            command=result.command,
        )

    output_root.parent.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix=f".{definition.slug}.exhibition-", dir=output_root.parent))
    try:
        complete = work / "complete"
        result = build_complete_museum(
            plan_path,
            catalog_path,
            exhibition_slug=definition.slug,
            output_path=complete,
            blender_bin=blender_bin,
            timeout_seconds=timeout_seconds,
            source_base=root,
        )
        if result.report is None:
            raise ExhibitionError("EXHIBITION_BUILD_FAILED", "complete build produced no report")
        bundle = work / "bundle"
        bundle.mkdir()
        for filename in ("museum.glb", "museum-content.json", "complete-build-report.json"):
            shutil.copyfile(complete / filename, bundle / filename)
        cover_name = f"cover{cover_path.suffix}"
        shutil.copyfile(cover_path, bundle / cover_name)
        content = MuseumContent.model_validate_json(
            (bundle / "museum-content.json").read_text(encoding="utf-8")
        )
        localization_descriptors = {}
        for language, source in localization_paths.items():
            localization = ExhibitionLocalization.model_validate_json(
                source.read_text(encoding="utf-8")
            )
            validate_localization(localization, content, language)
            destination = bundle / f"museum-content.{language}.json"
            shutil.copyfile(source, destination)
            localization_descriptors[language] = describe(destination)
        manifest = ExhibitionManifest(
            exhibition_slug=definition.slug,
            plan_version=content.plan_version,
            title=content.title,
            thesis=content.thesis,
            room_ids=[room.id for room in content.rooms],
            artwork_ids=[stop.artwork_id for stop in content.route],
            semantic_scene_sha256=result.report.semantic_scene_sha256,
            scene=describe(bundle / "museum.glb"),
            content=describe(bundle / "museum-content.json"),
            report=describe(bundle / "complete-build-report.json"),
            cover=describe(bundle / cover_name),
            localizations=localization_descriptors,
        )
        write_model(manifest, bundle / "exhibition-manifest.json")
        verified = verify_exhibition_bundle(bundle)
        publish_staged_build(bundle, target)
        return ExhibitionBuildResult(
            slug=definition.slug,
            output_path=target,
            dry_run=False,
            command=result.command,
            manifest=verified,
        )
    finally:
        if work.exists():
            shutil.rmtree(work)


def _load_catalog(path: Path) -> Catalog:
    try:
        return Catalog.model_validate_json(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, ValidationError) as error:
        raise ExhibitionError("EXHIBITION_CATALOG_INVALID", str(error)) from error


def _validated_inputs(
    definition: ExhibitionDefinition,
    catalog: Catalog,
    root: Path,
) -> tuple[Path, Path, dict[str, Path]]:
    plan_path = resolve_repository_path(root, definition.plan_path)
    cover_path = resolve_repository_path(root, definition.cover_source)
    try:
        plan = MuseumPlan.model_validate_json(plan_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, ValidationError) as error:
        raise ExhibitionError("EXHIBITION_PLAN_INVALID", str(error)) from error
    report = PlanValidator().validate(plan, catalog)
    if not report.valid:
        detail = "; ".join(f"{issue.code}: {issue.message}" for issue in report.errors)
        raise ExhibitionError("EXHIBITION_PLAN_INVALID", detail)
    _validate_cover(cover_path)
    localization_paths = {
        language: resolve_repository_path(root, localized.content_path)
        for language, localized in definition.localizations.items()
    }
    for language, path in localization_paths.items():
        try:
            localization = ExhibitionLocalization.model_validate_json(
                path.read_text(encoding="utf-8")
            )
        except (OSError, UnicodeError, ValidationError) as error:
            raise ExhibitionError("EXHIBITION_LOCALIZATION_INVALID", str(error)) from error
        if localization.exhibition_slug != definition.slug or localization.language != language:
            raise ExhibitionError(
                "EXHIBITION_LOCALIZATION_IDENTITY_MISMATCH",
                f"localization identity differs for language {language}",
            )
    return plan_path, cover_path, localization_paths


def _validate_cover(path: Path) -> None:
    try:
        if not path.is_file() or path.suffix not in {".png", ".jpg", ".jpeg", ".webp"}:
            raise ExhibitionError("EXHIBITION_COVER_INVALID", f"unsupported cover: {path.name}")
        with Image.open(path) as image:
            image.verify()
    except (OSError, UnidentifiedImageError) as error:
        raise ExhibitionError("EXHIBITION_COVER_INVALID", path.name) from error
