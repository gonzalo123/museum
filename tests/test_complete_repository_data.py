"""Complete preparation smoke test against the real generated repository artifacts."""

from pathlib import Path

import pytest

from virtual_museum.blender.complete_models import COMPLETE_ROUTE_IDS
from virtual_museum.blender.complete_prepare import prepare_complete_museum


@pytest.mark.repository_data
def test_real_repository_prepares_all_eight_complete_artworks_without_writes() -> None:
    plan_path = Path("output/museum-plan.v1.json")
    catalog_path = Path("output/catalog.json")
    if not plan_path.is_file() or not catalog_path.is_file():
        pytest.skip("generated catalog and nymph plan artifacts are not both available")
    before = (plan_path.read_bytes(), catalog_path.read_bytes())

    prepared = prepare_complete_museum(plan_path, catalog_path)

    assert [painting.artwork_id for painting in prepared.build_spec.paintings] == list(
        COMPLETE_ROUTE_IDS
    )
    assert all(path.is_file() for path in prepared.source_textures.values())
    assert all(artwork.review_markdown.strip() for artwork in prepared.content.artworks)
    assert (plan_path.read_bytes(), catalog_path.read_bytes()) == before
