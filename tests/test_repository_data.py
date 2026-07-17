"""Smoke checks against the local exported collection when it is available."""

import hashlib
from pathlib import Path

import pytest

from virtual_museum.catalog.export_importer import import_notion_export
from virtual_museum.catalog.repository import CatalogRepository

NYMPH_IDS = {
    "242071c1640a803bba34c7829e4cb2d7",
    "53be594f9baa45aeaed520524097bcd4",
    "34c071c1640a8075ae37fb25cf8e6c73",
    "24a071c1640a809cbd72ef7b265147af",
    "f6a1f95c4a144aa893febcc1f365ef4f",
    "15b071c1640a80babb88e94d9622e2fc",
    "2eb071c1640a80b1acfcca4b11bd756b",
    "314071c1640a802e8db1eea183048bdc",
}


def _source_snapshot(root: Path) -> dict[str, tuple[int, str]]:
    return {
        path.relative_to(root).as_posix(): (
            path.stat().st_mtime_ns,
            hashlib.sha256(path.read_bytes()).hexdigest(),
        )
        for path in root.rglob("*")
        if path.is_file()
    }


@pytest.mark.repository_data
def test_current_export_snapshot_and_nymph_records(tmp_path: Path) -> None:
    source = Path("db")
    if not (source / "Cuadros").is_dir():
        pytest.skip("local db/ export is not available")
    before = _source_snapshot(source)

    result = import_notion_export(source, tmp_path / "output")

    assert result.report.summary.markdown_discovered == 270
    assert result.report.summary.artworks_imported == 270
    assert result.report.summary.eligible_xix == 190
    assert result.report.summary.errors == 0
    assert [(audit.row_count) for audit in result.report.csv_audits] == [270, 270]
    repository = CatalogRepository.from_json(tmp_path / "output" / "catalog.json")
    eligible = {artwork.id: artwork for artwork in repository.eligible()}
    assert eligible.keys() >= NYMPH_IDS
    for artwork_id in NYMPH_IDS:
        artwork = eligible[artwork_id]
        assert artwork.review_markdown
        assert sum(image.display_image for image in artwork.images) == 1
    assert _source_snapshot(source) == before
