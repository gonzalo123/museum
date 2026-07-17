"""Import a local Notion export into deterministic catalog artifacts."""

import csv
import re
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path, PurePosixPath
from typing import Literal
from urllib.parse import unquote, urlsplit

from virtual_museum.catalog.image_analysis import analyze_image
from virtual_museum.catalog.json_io import write_json_atomic
from virtual_museum.catalog.markdown_parser import (
    MarkdownPageError,
    normalize_text,
    parse_markdown_page,
)
from virtual_museum.catalog.models import (
    Artwork,
    ArtworkImage,
    Catalog,
    CatalogSource,
    CsvAudit,
    ImportIssue,
    ImportReport,
    ImportResult,
    ImportSummary,
)
from virtual_museum.catalog.repository import CatalogRepository, normalize_century

_ARTWORK_ID = re.compile(r"([0-9a-fA-F]{32})\.md$")
_SUPPORTED_IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp"}
_KNOWN_METADATA = {
    "autor": "author",
    "estilo": "styles",
    "siglo": "century",
    "deidad": "deities",
    "mortal": "mortals",
    "museo": "museum",
    "created time": "created_time",
}


class UnsafeImagePathError(ValueError):
    """Raised when an image reference leaves the configured import root."""


def import_notion_export(source_root: Path, output_dir: Path) -> ImportResult:
    """Import all discoverable artwork pages and write report/catalog artifacts."""
    report_path = output_dir / "import-report.json"
    catalog_path = output_dir / "catalog.json"
    issues: list[ImportIssue] = []
    csv_audits: list[CsvAudit] = []
    artworks: list[Artwork] = []

    root_argument = _portable_root_label(source_root)
    root = source_root.resolve()
    pages_dir = root / "Cuadros"
    if not root.is_dir() or not pages_dir.is_dir():
        issues.append(
            _issue(
                "error",
                "SOURCE_NOT_FOUND",
                f"Expected an import root containing Cuadros/: {source_root}",
            )
        )
        report = _build_report(0, artworks, csv_audits, issues)
        _remove_stale_catalog(catalog_path)
        write_json_atomic(report, report_path)
        return ImportResult(report=report, report_path=report_path.as_posix())

    markdown_paths = sorted(
        pages_dir.glob("*.md"),
        key=lambda path: _normalized_relative_path(path, root),
    )
    csv_audits.extend(_audit_csv_files(root, issues))

    id_counts = Counter(
        match.group(1).lower()
        for path in markdown_paths
        if (match := _ARTWORK_ID.search(path.name)) is not None
    )

    for page_path in markdown_paths:
        source_page = _normalized_relative_path(page_path, root)
        id_match = _ARTWORK_ID.search(page_path.name)
        if id_match is None:
            issues.append(
                _issue(
                    "error",
                    "INVALID_ARTWORK_ID",
                    "Filename must end with a 32-character hexadecimal page ID.",
                    source_path=source_page,
                )
            )
            continue

        artwork_id = id_match.group(1).lower()
        if id_counts[artwork_id] > 1:
            issues.append(
                _issue(
                    "error",
                    "DUPLICATE_ARTWORK_ID",
                    f"Artwork ID occurs in {id_counts[artwork_id]} Markdown filenames.",
                    source_path=source_page,
                    artwork_id=artwork_id,
                )
            )
            continue

        try:
            raw_text = page_path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            issues.append(
                _issue(
                    "error",
                    "INVALID_UTF8",
                    "Markdown page is not valid UTF-8.",
                    source_path=source_page,
                    artwork_id=artwork_id,
                )
            )
            continue
        except OSError as error:
            issues.append(
                _issue(
                    "error",
                    "MARKDOWN_READ_ERROR",
                    f"Markdown page could not be read: {error}",
                    source_path=source_page,
                    artwork_id=artwork_id,
                )
            )
            continue

        try:
            parsed = parse_markdown_page(raw_text)
        except MarkdownPageError as error:
            issues.append(
                _issue(
                    "error",
                    "MISSING_TITLE",
                    str(error),
                    source_path=source_page,
                    artwork_id=artwork_id,
                )
            )
            continue

        mapped_metadata, source_metadata = _map_metadata(
            parsed.metadata,
            source_page,
            artwork_id,
            issues,
        )
        images = _import_images(
            parsed.image_destinations,
            page_path,
            root,
            source_page,
            artwork_id,
            issues,
        )
        author = _optional_scalar(mapped_metadata.get("author"))
        century = _optional_scalar(mapped_metadata.get("century"))
        if author is None:
            issues.append(
                _issue(
                    "warning",
                    "MISSING_AUTHOR",
                    "Author metadata is absent.",
                    source_path=source_page,
                    artwork_id=artwork_id,
                )
            )
        if century is None:
            issues.append(
                _issue(
                    "warning",
                    "MISSING_CENTURY",
                    "Century metadata is absent.",
                    source_path=source_page,
                    artwork_id=artwork_id,
                )
            )

        artworks.append(
            Artwork(
                id=artwork_id,
                title=parsed.title,
                author=author,
                century=normalize_century(century) if century is not None else None,
                styles=_split_metadata_list(mapped_metadata.get("styles")),
                deities=_split_metadata_list(mapped_metadata.get("deities")),
                mortals=_split_metadata_list(mapped_metadata.get("mortals")),
                museum=_optional_scalar(mapped_metadata.get("museum")),
                created_time=_optional_scalar(mapped_metadata.get("created_time")),
                images=images,
                review_markdown=parsed.review_markdown,
                source_page=source_page,
                source_metadata=source_metadata,
            )
        )

    artworks.sort(key=lambda artwork: artwork.id)
    _report_duplicate_titles(artworks, issues)
    issues.sort(key=_issue_sort_key)
    report = _build_report(len(markdown_paths), artworks, csv_audits, issues)

    if report.summary.errors:
        _remove_stale_catalog(catalog_path)
        write_json_atomic(report, report_path)
        return ImportResult(report=report, report_path=report_path.as_posix())

    catalog = Catalog(
        source=CatalogSource(root=root_argument),
        artworks=artworks,
    )
    write_json_atomic(catalog, catalog_path)
    write_json_atomic(report, report_path)
    return ImportResult(
        report=report,
        report_path=report_path.as_posix(),
        catalog_path=catalog_path.as_posix(),
    )


def _audit_csv_files(root: Path, issues: list[ImportIssue]) -> list[CsvAudit]:
    audits: list[CsvAudit] = []
    for csv_path in sorted(
        root.glob("*.csv"), key=lambda path: _normalized_relative_path(path, root)
    ):
        source_path = _normalized_relative_path(csv_path, root)
        try:
            with csv_path.open(encoding="utf-8-sig", newline="") as handle:
                reader = csv.reader(handle)
                headers = next(reader, [])
                row_count = sum(1 for _ in reader)
        except (OSError, UnicodeError, csv.Error) as error:
            issues.append(
                _issue(
                    "warning",
                    "CSV_READ_ERROR",
                    f"CSV could not be audited: {error}",
                    source_path=source_path,
                )
            )
            continue
        audits.append(CsvAudit(source_path=source_path, headers=headers, row_count=row_count))
    return audits


def _map_metadata(
    metadata: dict[str, str],
    source_page: str,
    artwork_id: str,
    issues: list[ImportIssue],
) -> tuple[dict[str, str], dict[str, str]]:
    mapped: dict[str, str] = {}
    unknown: dict[str, str] = {}
    for raw_key, raw_value in metadata.items():
        key = normalize_text(raw_key).strip()
        value = normalize_text(raw_value).strip()
        field = _KNOWN_METADATA.get(key.casefold())
        if field is None:
            unknown[key] = value
            issues.append(
                _issue(
                    "warning",
                    "UNKNOWN_METADATA_KEY",
                    f"Metadata key is preserved but not mapped: {key}",
                    source_path=source_page,
                    artwork_id=artwork_id,
                )
            )
        else:
            mapped[field] = value
    return mapped, unknown


def _import_images(
    destinations: list[str],
    page_path: Path,
    root: Path,
    source_page: str,
    artwork_id: str,
    issues: list[ImportIssue],
) -> list[ArtworkImage]:
    images: list[ArtworkImage] = []
    for destination in destinations:
        try:
            image_path = _resolve_image_path(destination, page_path.parent, root)
        except UnsafeImagePathError:
            issues.append(
                _issue(
                    "error",
                    "UNSAFE_IMAGE_PATH",
                    f"Image destination escapes the import root: {destination}",
                    source_path=source_page,
                    artwork_id=artwork_id,
                )
            )
            continue

        if image_path is None or not image_path.is_file():
            issues.append(
                _issue(
                    "warning",
                    "BROKEN_IMAGE_REFERENCE",
                    f"Image destination does not exist: {destination}",
                    source_path=source_page,
                    artwork_id=artwork_id,
                )
            )
            continue
        if image_path.suffix.casefold() not in _SUPPORTED_IMAGE_SUFFIXES:
            issues.append(
                _issue(
                    "warning",
                    "UNSUPPORTED_IMAGE",
                    f"Unsupported image type: {destination}",
                    source_path=source_page,
                    artwork_id=artwork_id,
                )
            )
            continue

        image_source_path = _normalized_relative_path(image_path, root)
        try:
            image = analyze_image(
                image_path,
                image_source_path,
                display_image=not images,
            )
        except (OSError, ValueError) as error:
            issues.append(
                _issue(
                    "warning",
                    "UNREADABLE_IMAGE",
                    f"Image could not be analyzed: {destination} ({error})",
                    source_path=source_page,
                    artwork_id=artwork_id,
                )
            )
            continue
        images.append(image)

    if len(images) > 1:
        issues.append(
            _issue(
                "warning",
                "MULTIPLE_IMAGES",
                f"Artwork retains {len(images)} valid images; the first is selected for display.",
                source_path=source_page,
                artwork_id=artwork_id,
            )
        )
    if not images:
        issues.append(
            _issue(
                "warning",
                "MISSING_IMAGE",
                "Artwork has no valid local display image.",
                source_path=source_page,
                artwork_id=artwork_id,
            )
        )
    return images


def _resolve_image_path(destination: str, page_directory: Path, root: Path) -> Path | None:
    parsed = urlsplit(destination)
    if parsed.scheme or parsed.netloc:
        return None
    decoded = unquote(parsed.path)
    relative = Path(decoded)
    direct = page_directory / relative
    resolved_direct = direct.resolve(strict=False)
    if not resolved_direct.is_relative_to(root):
        raise UnsafeImagePathError(destination)
    if direct.exists():
        return direct.resolve()
    return _resolve_with_unicode_normalization(page_directory, relative, root)


def _resolve_with_unicode_normalization(base: Path, relative: Path, root: Path) -> Path | None:
    current = base
    for part in relative.parts:
        if part in {"", "."}:
            continue
        if part == "..":
            current = current.parent
            if not current.resolve(strict=False).is_relative_to(root):
                raise UnsafeImagePathError(relative.as_posix())
            continue
        candidate = current / part
        if candidate.exists():
            current = candidate
            continue
        if not current.is_dir():
            return None
        normalized_part = unicodedata.normalize("NFC", part)
        matches = [
            child
            for child in current.iterdir()
            if unicodedata.normalize("NFC", child.name) == normalized_part
        ]
        if len(matches) != 1:
            return None
        current = matches[0]
    resolved = current.resolve(strict=False)
    if not resolved.is_relative_to(root):
        raise UnsafeImagePathError(relative.as_posix())
    return resolved if resolved.exists() else None


def _report_duplicate_titles(artworks: list[Artwork], issues: list[ImportIssue]) -> None:
    grouped: dict[str, list[Artwork]] = defaultdict(list)
    for artwork in artworks:
        grouped[unicodedata.normalize("NFC", artwork.title).strip().casefold()].append(artwork)
    for matching_artworks in grouped.values():
        if len(matching_artworks) < 2:
            continue
        ids = ", ".join(artwork.id for artwork in matching_artworks)
        for artwork in matching_artworks:
            issues.append(
                _issue(
                    "warning",
                    "DUPLICATE_TITLE",
                    f"Normalized title is shared by stable IDs: {ids}",
                    source_path=artwork.source_page,
                    artwork_id=artwork.id,
                )
            )


def _build_report(
    markdown_discovered: int,
    artworks: list[Artwork],
    csv_audits: list[CsvAudit],
    issues: list[ImportIssue],
) -> ImportReport:
    repository = CatalogRepository(Catalog(source=CatalogSource(root="db"), artworks=artworks))
    return ImportReport(
        summary=ImportSummary(
            markdown_discovered=markdown_discovered,
            artworks_imported=len(artworks),
            eligible_xix=len(repository.eligible()),
            warnings=sum(issue.severity == "warning" for issue in issues),
            errors=sum(issue.severity == "error" for issue in issues),
        ),
        csv_audits=sorted(csv_audits, key=lambda audit: audit.source_path),
        issues=issues,
    )


def _split_metadata_list(value: str | None) -> list[str]:
    if value is None:
        return []
    result: list[str] = []
    seen: set[str] = set()
    for item in value.split(","):
        normalized = normalize_text(item).strip()
        identity = normalized.casefold()
        if normalized and identity not in seen:
            result.append(normalized)
            seen.add(identity)
    return result


def _optional_scalar(value: str | None) -> str | None:
    if value is None:
        return None
    normalized = normalize_text(value).strip()
    return normalized or None


def _normalized_relative_path(path: Path, root: Path) -> str:
    relative = path.resolve().relative_to(root.resolve()).as_posix()
    return unicodedata.normalize("NFC", relative)


def _portable_root_label(source_root: Path) -> str:
    if source_root.is_absolute():
        return unicodedata.normalize("NFC", source_root.name)
    normalized = unicodedata.normalize("NFC", PurePosixPath(source_root).as_posix()).rstrip("/")
    return normalized or "."


def _issue(
    severity: Literal["warning", "error"],
    code: str,
    message: str,
    *,
    source_path: str | None = None,
    artwork_id: str | None = None,
) -> ImportIssue:
    return ImportIssue(
        severity=severity,
        code=code,
        source_path=source_path,
        artwork_id=artwork_id,
        message=message,
    )


def _issue_sort_key(issue: ImportIssue) -> tuple[str, str, str]:
    return (issue.source_path or "", issue.code, issue.message)


def _remove_stale_catalog(catalog_path: Path) -> None:
    catalog_path.unlink(missing_ok=True)
