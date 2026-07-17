"""Host-side slice extraction, texture and coordinate tests."""

from pathlib import Path

import pytest
from PIL import Image

from virtual_museum.blender.prepare import (
    SlicePreparationError,
    prepare_blender_slice,
    sha256_file,
    stage_blender_slice,
    wall_position,
)

from .blender_fixture import build_blender_slice_inputs


def test_prepare_resolves_real_files_without_writing(tmp_path: Path) -> None:
    plan_path, catalog_path = build_blender_slice_inputs(tmp_path)
    before = {path: path.read_bytes() for path in (plan_path, catalog_path)}

    prepared = prepare_blender_slice(plan_path, catalog_path, source_base=tmp_path)

    assert prepared.build_spec.source.plan_sha256 == sha256_file(plan_path)
    assert prepared.build_spec.source.catalog_sha256 == sha256_file(catalog_path)
    assert all(path.is_file() for path in prepared.source_textures.values())
    assert {path: path.read_bytes() for path in before} == before
    assert not (tmp_path / "staging").exists()


def test_stage_copies_textures_byte_for_byte_and_writes_deterministic_spec(
    tmp_path: Path,
) -> None:
    plan_path, catalog_path = build_blender_slice_inputs(tmp_path)
    prepared = prepare_blender_slice(plan_path, catalog_path, source_base=tmp_path)
    first = tmp_path / "first"
    second = tmp_path / "second"

    first_spec = stage_blender_slice(prepared, first)
    second_spec = stage_blender_slice(prepared, second)

    assert first_spec.read_bytes() == second_spec.read_bytes()
    for painting in prepared.build_spec.paintings:
        assert (first / painting.texture_path).read_bytes() == prepared.source_textures[
            painting.artwork_id
        ].read_bytes()


@pytest.mark.parametrize(
    ("wall", "position", "expected"),
    [
        ("north", 0.0, (-5.5, 4.0)),
        ("north", 0.5, (0.0, 4.0)),
        ("east", 1.0, (5.5, -4.0)),
        ("south", 0.0, (5.5, -4.0)),
        ("west", 1.0, (-5.5, 4.0)),
    ],
)
def test_wall_coordinate_convention(
    wall: str, position: float, expected: tuple[float, float]
) -> None:
    assert wall_position(wall, position, 11.0, 8.0) == expected


def test_real_slice_north_positions_and_display_heights(tmp_path: Path) -> None:
    plan_path, catalog_path = build_blender_slice_inputs(tmp_path)
    paintings = prepare_blender_slice(
        plan_path, catalog_path, source_base=tmp_path
    ).build_spec.paintings

    assert [wall_position(item.wall, item.position, 11, 8)[0] for item in paintings] == [
        pytest.approx(-4.29),
        pytest.approx(-2.75),
    ]
    assert all(
        item.display_height == pytest.approx(item.display_width / item.aspect_ratio)
        for item in paintings
    )


def test_missing_and_changed_texture_fail_before_staging(tmp_path: Path) -> None:
    plan_path, catalog_path = build_blender_slice_inputs(tmp_path)
    prepared = prepare_blender_slice(plan_path, catalog_path, source_base=tmp_path)
    first_source = next(iter(prepared.source_textures.values()))
    first_source.unlink()

    with pytest.raises(SlicePreparationError, match="MISSING_TEXTURE"):
        prepare_blender_slice(plan_path, catalog_path, source_base=tmp_path)

    Image.new("RGB", (3, 7), "red").save(first_source)
    with pytest.raises(SlicePreparationError, match="IMAGE_CATALOG_MISMATCH"):
        prepare_blender_slice(plan_path, catalog_path, source_base=tmp_path)
