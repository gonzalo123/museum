"""Strict contract tests for the Blender JSON process boundary."""

from pathlib import Path

import pytest
from pydantic import ValidationError

from virtual_museum.blender.models import BlenderBuildSpec, BlenderPaintingSpec
from virtual_museum.blender.prepare import prepare_blender_slice

from .blender_fixture import build_blender_slice_inputs


def test_build_spec_round_trips_with_exact_fixed_identity(tmp_path: Path) -> None:
    plan_path, catalog_path = build_blender_slice_inputs(tmp_path)
    prepared = prepare_blender_slice(plan_path, catalog_path, source_base=tmp_path)

    payload = prepared.build_spec.model_dump_json()
    restored = BlenderBuildSpec.model_validate_json(payload)

    assert restored == prepared.build_spec
    assert restored.schema_version == "1.0"
    assert restored.room.id == "bodies-of-nature"
    assert [item.artwork_id for item in restored.paintings] == [
        "242071c1640a803bba34c7829e4cb2d7",
        "53be594f9baa45aeaed520524097bcd4",
    ]


def test_build_spec_rejects_unknown_fields(tmp_path: Path) -> None:
    plan_path, catalog_path = build_blender_slice_inputs(tmp_path)
    payload = prepare_blender_slice(
        plan_path, catalog_path, source_base=tmp_path
    ).build_spec.model_dump()
    payload["invented"] = True

    with pytest.raises(ValidationError, match="Extra inputs are not permitted"):
        BlenderBuildSpec.model_validate(payload)


def test_painting_rejects_unsafe_texture_path_and_drifted_height(
    tmp_path: Path,
) -> None:
    plan_path, catalog_path = build_blender_slice_inputs(tmp_path)
    painting = prepare_blender_slice(
        plan_path, catalog_path, source_base=tmp_path
    ).build_spec.paintings[0]

    with pytest.raises(ValidationError, match="safe path below textures"):
        BlenderPaintingSpec.model_validate(
            painting.model_dump() | {"texture_path": "../source.png"}
        )
    with pytest.raises(ValidationError, match="display_height"):
        BlenderPaintingSpec.model_validate(
            painting.model_dump() | {"display_height": painting.display_height + 0.01}
        )
