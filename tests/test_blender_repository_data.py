"""Read-only Blender preparation smoke test against real repository data."""

from pathlib import Path

import pytest

from virtual_museum.blender.prepare import prepare_blender_slice, sha256_file


@pytest.mark.repository_data
def test_real_catalog_prepares_fixed_slice_without_modifying_inputs() -> None:
    plan_path = Path("output/museum-plan.v1.json")
    catalog_path = Path("output/catalog.json")
    if not plan_path.is_file() or not catalog_path.is_file():
        pytest.skip("generated plan and catalog are not available")
    before = {path: sha256_file(path) for path in (plan_path, catalog_path)}

    prepared = prepare_blender_slice(plan_path, catalog_path)

    assert [item.title for item in prepared.build_spec.paintings] == ["Aretusa", "La dríade"]
    assert [item.author for item in prepared.build_spec.paintings] == [
        "Benjamin West",
        "Evelyn De Morgan",
    ]
    assert {path: sha256_file(path) for path in before} == before
