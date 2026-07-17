"""Nymph exhibition smoke checks against local repository artifacts."""

import re
from pathlib import Path

import pytest

from virtual_museum.catalog.repository import CatalogRepository
from virtual_museum.curator.nymphs import ROUTE_ARTWORK_IDS
from virtual_museum.planning.generate import generate_nymph_exhibition
from virtual_museum.planning.models import MuseumPlan
from virtual_museum.planning.validation import PlanValidator


@pytest.mark.repository_data
def test_generated_nymph_plan_matches_brief_and_real_catalog() -> None:
    catalog_path = Path("output/catalog.json")
    brief_path = Path("doc/exhibitions/nymphs.md")
    if not catalog_path.is_file():
        pytest.skip("generated output/catalog.json is not available")
    before = (catalog_path.read_bytes(), brief_path.read_bytes())
    catalog = CatalogRepository.from_json(catalog_path).catalog

    plan = generate_nymph_exhibition(catalog, dry_run=True)
    brief_ids = set(re.findall(r"`([0-9a-f]{32})`", brief_path.read_text(encoding="utf-8")))

    assert set(ROUTE_ARTWORK_IDS) == brief_ids
    assert [stop.artwork_id for stop in plan.route] == list(ROUTE_ARTWORK_IDS)
    assert PlanValidator().validate(plan, catalog).valid
    assert (catalog_path.read_bytes(), brief_path.read_bytes()) == before


@pytest.mark.repository_data
def test_checked_generated_artifact_is_valid_when_present() -> None:
    catalog_path = Path("output/catalog.json")
    plan_path = Path("output/museum-plan.v1.json")
    if not catalog_path.is_file() or not plan_path.is_file():
        pytest.skip("generated catalog and nymph plan artifacts are not both available")

    catalog = CatalogRepository.from_json(catalog_path).catalog
    plan = MuseumPlan.model_validate_json(plan_path.read_text(encoding="utf-8"))

    assert PlanValidator().validate(plan, catalog).valid
    assert [stop.artwork_id for stop in plan.route] == list(ROUTE_ARTWORK_IDS)
