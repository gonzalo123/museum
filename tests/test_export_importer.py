"""Integration tests for local export catalog generation."""

import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from virtual_museum.catalog.export_importer import import_notion_export
from virtual_museum.catalog.models import Catalog
from virtual_museum.catalog.repository import CatalogRepository

from .catalog_fixture import ARETUSA_ID, GROUP_ID, SECOND_ARETUSA_ID, build_synthetic_export


def test_imports_normalized_catalog_and_reports_warnings(tmp_path: Path) -> None:
    source = build_synthetic_export(tmp_path)
    output = tmp_path / "output"

    result = import_notion_export(source, output)

    assert result.report.summary.markdown_discovered == 3
    assert result.report.summary.artworks_imported == 3
    assert result.report.summary.eligible_xix == 2
    assert result.report.summary.errors == 0
    assert result.catalog_path is not None
    assert result.report.csv_audits[0].row_count == 3

    repository = CatalogRepository.from_json(output / "catalog.json")
    assert [artwork.id for artwork in repository.catalog.artworks] == sorted(
        [ARETUSA_ID, SECOND_ARETUSA_ID, GROUP_ID]
    )
    aretusa = next(artwork for artwork in repository.catalog.artworks if artwork.id == ARETUSA_ID)
    assert aretusa.century == "XIX"
    assert aretusa.styles == ["Neoclasicismo", "romanticismo"]
    assert aretusa.deities == ["Aretusa", "Náyade"]
    assert aretusa.source_metadata == {"Clave futura": "preservada"}
    assert aretusa.review_markdown == "Una náyade vinculada a un manantial."
    assert aretusa.images[0].source_path == "Cuadros/Aretusa (Estudio)/image.png"
    assert aretusa.images[0].aspect_ratio == 2
    assert aretusa.images[0].mean_luminance == 142.98

    group = next(artwork for artwork in repository.catalog.artworks if artwork.id == GROUP_ID)
    assert len(group.images) == 2
    assert [image.display_image for image in group.images] == [True, False]
    assert group.images[1].mean_luminance == 128

    issue_codes = [issue.code for issue in result.report.issues]
    assert issue_codes.count("DUPLICATE_TITLE") == 2
    assert "MISSING_AUTHOR" in issue_codes
    assert "MISSING_CENTURY" in issue_codes
    assert "MISSING_IMAGE" in issue_codes
    assert "MULTIPLE_IMAGES" in issue_codes
    assert "UNKNOWN_METADATA_KEY" in issue_codes


def test_repeated_import_is_byte_stable(tmp_path: Path) -> None:
    source = build_synthetic_export(tmp_path)
    output = tmp_path / "output"

    import_notion_export(source, output)
    first_catalog = (output / "catalog.json").read_bytes()
    first_report = (output / "import-report.json").read_bytes()
    import_notion_export(source, output)

    assert (output / "catalog.json").read_bytes() == first_catalog
    assert (output / "import-report.json").read_bytes() == first_report
    assert not list(output.glob("*.tmp"))


def test_unsafe_image_path_removes_stale_catalog_and_writes_report(tmp_path: Path) -> None:
    source = build_synthetic_export(tmp_path)
    output = tmp_path / "output"
    import_notion_export(source, output)
    assert (output / "catalog.json").exists()

    unsafe_id = "d" * 32
    (tmp_path / "outside.png").write_bytes(b"outside")
    (source / "Cuadros" / f"Unsafe {unsafe_id}.md").write_text(
        "# Unsafe\n\nAutor: Test\nSiglo: XIX\n\nReview.\n\n![Unsafe](../../outside.png)\n",
        encoding="utf-8",
    )

    result = import_notion_export(source, output)

    assert result.catalog_path is None
    assert result.report.summary.errors == 1
    assert "UNSAFE_IMAGE_PATH" in [issue.code for issue in result.report.issues]
    assert not (output / "catalog.json").exists()
    assert (output / "import-report.json").exists()


def test_invalid_and_duplicate_ids_are_reported_without_silent_skips(tmp_path: Path) -> None:
    source = build_synthetic_export(tmp_path)
    pages = source / "Cuadros"
    duplicate_id = "e" * 32
    (pages / "Invalid.md").write_text("# Invalid\n", encoding="utf-8")
    (pages / f"First {duplicate_id}.md").write_text("# First\n", encoding="utf-8")
    (pages / f"Second {duplicate_id}.md").write_text("# Second\n", encoding="utf-8")

    result = import_notion_export(source, tmp_path / "output")

    codes = [issue.code for issue in result.report.issues]
    assert result.report.summary.markdown_discovered == 6
    assert codes.count("INVALID_ARTWORK_ID") == 1
    assert codes.count("DUPLICATE_ARTWORK_ID") == 2
    assert result.report.summary.errors == 3


def test_invalid_utf8_is_reported_and_prevents_catalog(tmp_path: Path) -> None:
    source = build_synthetic_export(tmp_path)
    invalid_id = "f" * 32
    (source / "Cuadros" / f"Invalid UTF8 {invalid_id}.md").write_bytes(b"# \xff")

    result = import_notion_export(source, tmp_path / "output")

    assert "INVALID_UTF8" in [issue.code for issue in result.report.issues]
    assert result.catalog_path is None


def test_broken_unsupported_and_unreadable_images_are_reported(tmp_path: Path) -> None:
    source = build_synthetic_export(tmp_path)
    page_id = "1" * 32
    assets = source / "Cuadros" / "Invalid assets"
    assets.mkdir()
    (assets / "notes.txt").write_text("not an image", encoding="utf-8")
    (assets / "broken.png").write_bytes(b"not a PNG")
    (source / "Cuadros" / f"Invalid assets {page_id}.md").write_text(
        """# Invalid assets

Autor: Test
Siglo: XIX

Review.

![Missing](Invalid%20assets/missing.png)
![Unsupported](Invalid%20assets/notes.txt)
![Unreadable](Invalid%20assets/broken.png)
""",
        encoding="utf-8",
    )

    result = import_notion_export(source, tmp_path / "output")

    codes = [issue.code for issue in result.report.issues]
    assert "BROKEN_IMAGE_REFERENCE" in codes
    assert "UNSUPPORTED_IMAGE" in codes
    assert "UNREADABLE_IMAGE" in codes
    assert "MISSING_IMAGE" in codes
    assert result.report.summary.errors == 0


def test_missing_source_writes_report_and_no_catalog(tmp_path: Path) -> None:
    output = tmp_path / "output"

    result = import_notion_export(tmp_path / "missing", output)

    assert result.report.summary.errors == 1
    assert result.report.issues[0].code == "SOURCE_NOT_FOUND"
    assert (output / "import-report.json").exists()
    assert not (output / "catalog.json").exists()


def test_generated_catalog_rejects_schema_drift(tmp_path: Path) -> None:
    source = build_synthetic_export(tmp_path)
    output = tmp_path / "output"
    import_notion_export(source, output)
    payload = json.loads((output / "catalog.json").read_text(encoding="utf-8"))

    assert Catalog.model_validate(payload).schema_version == "1.0"
    payload["unexpected"] = True
    with pytest.raises(ValidationError):
        Catalog.model_validate(payload)
