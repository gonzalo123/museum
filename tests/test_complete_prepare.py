"""Complete host preparation, derivation and staging tests."""

import json
from pathlib import Path

import pytest

from virtual_museum.blender.complete_models import COMPLETE_ROUTE_IDS
from virtual_museum.blender.complete_prepare import (
    prepare_complete_museum,
    stage_complete_museum,
)
from virtual_museum.blender.prepare import SlicePreparationError, sha256_file

from .blender_fixture import build_blender_slice_inputs


def test_prepare_derives_complete_layout_and_content_without_writes(tmp_path: Path) -> None:
    plan_path, catalog_path = build_blender_slice_inputs(tmp_path)
    before = {path: path.read_bytes() for path in (plan_path, catalog_path)}

    prepared = prepare_complete_museum(plan_path, catalog_path, source_base=tmp_path)
    spec = prepared.build_spec

    assert (spec.title, spec.thesis) == (prepared.content.title, prepared.content.thesis)
    assert [room.origin for room in spec.rooms] == [(0.0, 0.0, 0.0), (13.5, 0.0, 0.0)]
    assert spec.connections[0].corridor_origin == (6.5, 0.0, 0.0)
    assert (spec.connections[0].corridor_length, spec.connections[0].doorway_width) == (2.0, 1.8)
    assert [painting.route_order for painting in spec.paintings] == list(range(1, 9))
    assert all(artwork.review_markdown for artwork in prepared.content.artworks)
    assert set(prepared.source_textures) == set(COMPLETE_ROUTE_IDS)
    assert {path: path.read_bytes() for path in before} == before


def test_stage_is_deterministic_and_preserves_exact_plan_and_texture_bytes(tmp_path: Path) -> None:
    plan_path, catalog_path = build_blender_slice_inputs(tmp_path)
    prepared = prepare_complete_museum(plan_path, catalog_path, source_base=tmp_path)
    first = tmp_path / "first"
    second = tmp_path / "second"

    stage_complete_museum(prepared, first)
    stage_complete_museum(prepared, second)

    for name in (
        "complete-museum-build-spec.json",
        "museum-content.json",
        "museum-plan.v1.json",
    ):
        assert (first / name).read_bytes() == (second / name).read_bytes()
    assert (first / "museum-plan.v1.json").read_bytes() == plan_path.read_bytes()
    for painting in prepared.build_spec.paintings:
        staged = first / painting.texture_path
        assert staged.read_bytes() == prepared.source_textures[painting.artwork_id].read_bytes()
        assert sha256_file(staged) == painting.texture_sha256
    public_json = (first / "museum-content.json").read_text(encoding="utf-8")
    assert "source_page" not in public_json
    assert "source_metadata" not in public_json
    assert str(tmp_path) not in public_json
    assert public_json.endswith("\n")


def test_unaligned_connection_fails_complete_preflight(tmp_path: Path) -> None:
    plan_path, catalog_path = build_blender_slice_inputs(tmp_path)
    payload = json.loads(plan_path.read_text(encoding="utf-8"))
    payload["connections"][0]["from_endpoint"]["position"] = 0.4
    plan_path.write_text(json.dumps(payload), encoding="utf-8")

    with pytest.raises(SlicePreparationError, match="aligned east-to-west"):
        prepare_complete_museum(plan_path, catalog_path, source_base=tmp_path)


def test_prepare_accepts_a_valid_curated_revision_and_uses_its_route(tmp_path: Path) -> None:
    plan_path, catalog_path = build_blender_slice_inputs(tmp_path)
    payload = json.loads(plan_path.read_text(encoding="utf-8"))
    payload["plan_version"] = 2
    payload["title"] = "Ninfas revisadas"
    payload["thesis"] = "Una lectura curatorial revisada del mismo corpus."
    payload["route"][0], payload["route"][1] = payload["route"][1], payload["route"][0]
    plan_path.write_text(json.dumps(payload), encoding="utf-8")

    prepared = prepare_complete_museum(plan_path, catalog_path, source_base=tmp_path)

    expected_route = [stop["artwork_id"] for stop in payload["route"]]
    assert prepared.build_spec.source.plan_version == 2
    assert prepared.build_spec.title == "Ninfas revisadas"
    assert prepared.build_spec.thesis == "Una lectura curatorial revisada del mismo corpus."
    assert [stop.artwork_id for stop in prepared.build_spec.route] == expected_route
    assert [artwork.id for artwork in prepared.content.artworks] == expected_route
    assert prepared.content.title == "Ninfas revisadas"
