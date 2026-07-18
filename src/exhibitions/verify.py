"""Offline verification for one self-contained public exhibition bundle."""

from pathlib import Path

from pydantic import ValidationError

from blender.complete_artifacts import validate_complete_glb
from blender.complete_models import CompleteBuildReport, MuseumContent
from blender.prepare import sha256_file
from exhibitions.errors import ExhibitionError
from exhibitions.models import ExhibitionLocalization, ExhibitionManifest

MAX_BUNDLE_BYTES = 25 * 1024 * 1024


def verify_exhibition_bundle(path: Path) -> ExhibitionManifest:
    """Verify every public byte and all cross-contract identities without Blender."""
    manifest_path = path / "exhibition-manifest.json"
    try:
        manifest = ExhibitionManifest.model_validate_json(manifest_path.read_text(encoding="utf-8"))
        content = MuseumContent.model_validate_json(
            (path / manifest.content.path).read_text(encoding="utf-8")
        )
        report = CompleteBuildReport.model_validate_json(
            (path / manifest.report.path).read_text(encoding="utf-8")
        )
    except (OSError, UnicodeError, ValidationError) as error:
        raise ExhibitionError("EXHIBITION_BUNDLE_INVALID", str(error)) from error

    expected_files = {
        "exhibition-manifest.json",
        manifest.scene.path,
        manifest.content.path,
        manifest.report.path,
        manifest.cover.path,
        *(descriptor.path for descriptor in manifest.localizations.values()),
    }
    actual_files = {item.name for item in path.iterdir() if item.is_file()}
    if actual_files != expected_files or any(item.is_dir() for item in path.iterdir()):
        raise ExhibitionError(
            "EXHIBITION_BUNDLE_FILES_INVALID",
            "bundle filenames differ from its manifest",
        )

    descriptors = [
        manifest.scene,
        manifest.content,
        manifest.report,
        manifest.cover,
        *manifest.localizations.values(),
    ]
    for descriptor in descriptors:
        artifact = path / descriptor.path
        if (
            not artifact.is_file()
            or artifact.stat().st_size != descriptor.size
            or sha256_file(artifact) != descriptor.sha256
        ):
            raise ExhibitionError(
                "EXHIBITION_BUNDLE_HASH_MISMATCH",
                descriptor.path,
            )
    if sum(descriptor.size for descriptor in descriptors) > MAX_BUNDLE_BYTES:
        raise ExhibitionError(
            "EXHIBITION_BUNDLE_TOO_LARGE",
            "public exhibition bundle exceeds 25 MiB",
        )

    room_ids = [room.id for room in content.rooms]
    artwork_ids = [stop.artwork_id for stop in content.route]
    if (
        manifest.exhibition_slug != content.exhibition_slug
        or manifest.exhibition_slug != report.exhibition_slug
        or manifest.plan_version != content.plan_version
        or manifest.title != content.title
        or manifest.thesis != content.thesis
        or manifest.room_ids != room_ids
        or manifest.artwork_ids != artwork_ids
        or report.room_count != len(room_ids)
        or report.artwork_ids != artwork_ids
        or manifest.semantic_scene_sha256 != report.semantic_scene_sha256
    ):
        raise ExhibitionError(
            "EXHIBITION_BUNDLE_IDENTITY_MISMATCH",
            "manifest, report and content identities differ",
        )
    scene_report = next(
        (artifact for artifact in report.artifacts if artifact.path == manifest.scene.path), None
    )
    content_report = next(
        (artifact for artifact in report.artifacts if artifact.path == manifest.content.path), None
    )
    if (
        scene_report is None
        or scene_report.size != manifest.scene.size
        or scene_report.sha256 != manifest.scene.sha256
        or content_report is None
        or content_report.size != manifest.content.size
        or content_report.sha256 != manifest.content.sha256
        or report.source_hashes.content != manifest.content.sha256
    ):
        raise ExhibitionError(
            "EXHIBITION_BUNDLE_REPORT_MISMATCH",
            "report artifact descriptors differ from the manifest",
        )

    validate_complete_glb(path / manifest.scene.path, content)
    for language, descriptor in manifest.localizations.items():
        try:
            localization = ExhibitionLocalization.model_validate_json(
                (path / descriptor.path).read_text(encoding="utf-8")
            )
        except (OSError, UnicodeError, ValidationError) as error:
            raise ExhibitionError("EXHIBITION_LOCALIZATION_INVALID", str(error)) from error
        validate_localization(localization, content, language)
    return manifest


def validate_localization(
    localization: ExhibitionLocalization,
    content: MuseumContent,
    language: str,
) -> None:
    if (
        localization.exhibition_slug != content.exhibition_slug
        or localization.language != language
        or [room.id for room in localization.rooms] != [room.id for room in content.rooms]
        or [artwork.id for artwork in localization.artworks]
        != [artwork.id for artwork in content.artworks]
    ):
        raise ExhibitionError(
            "EXHIBITION_LOCALIZATION_IDENTITY_MISMATCH",
            f"localization identities differ for language {language}",
        )
