"""Strict complete-museum contract tests."""

from pathlib import Path

import pytest
from pydantic import ValidationError

from virtual_museum.blender.complete_models import (
    COMPLETE_ROUTE_IDS,
    CompleteMuseumBuildSpec,
    MuseumContent,
)
from virtual_museum.blender.complete_prepare import prepare_complete_museum

from .blender_fixture import build_blender_slice_inputs


def test_complete_contracts_round_trip_with_exact_identity(tmp_path: Path) -> None:
    plan_path, catalog_path = build_blender_slice_inputs(tmp_path)
    prepared = prepare_complete_museum(plan_path, catalog_path, source_base=tmp_path)

    spec = CompleteMuseumBuildSpec.model_validate_json(prepared.build_spec.model_dump_json())
    content = MuseumContent.model_validate_json(prepared.content.model_dump_json())

    assert spec == prepared.build_spec
    assert content == prepared.content
    assert [painting.artwork_id for painting in spec.paintings] == list(COMPLETE_ROUTE_IDS)
    assert [artwork.id for artwork in content.artworks] == list(COMPLETE_ROUTE_IDS)
    assert [painting.artwork_id for painting in spec.paintings if painting.focal_point] == [
        COMPLETE_ROUTE_IDS[3],
        COMPLETE_ROUTE_IDS[7],
    ]


def test_complete_contracts_reject_unknown_fields_and_identity_drift(tmp_path: Path) -> None:
    plan_path, catalog_path = build_blender_slice_inputs(tmp_path)
    prepared = prepare_complete_museum(plan_path, catalog_path, source_base=tmp_path)
    payload = prepared.build_spec.model_dump(mode="json")

    with pytest.raises(ValidationError, match="Extra inputs are not permitted"):
        CompleteMuseumBuildSpec.model_validate(payload | {"invented": True})

    drifted = prepared.build_spec.model_dump(mode="json")
    drifted["paintings"][3]["focal_point"] = False
    drifted["paintings"][3]["lighting"] = "standard"
    with pytest.raises(ValidationError, match="each room must have exactly one focal"):
        CompleteMuseumBuildSpec.model_validate(drifted)


def test_complete_content_rejects_unsafe_public_image_path(tmp_path: Path) -> None:
    plan_path, catalog_path = build_blender_slice_inputs(tmp_path)
    payload = prepare_complete_museum(
        plan_path, catalog_path, source_base=tmp_path
    ).content.model_dump(mode="json")
    payload["artworks"][0]["display_image"]["path"] = str(tmp_path / "source.png")

    with pytest.raises(ValidationError, match="safe path below textures"):
        MuseumContent.model_validate(payload)
