"""Registry-driven exhibition build and publication tests."""

import json
from pathlib import Path
from typing import Any

import pytest
from PIL import Image
from pydantic import ValidationError

import exhibitions.build as exhibition_build
from blender.complete_models import CompleteMuseumResult
from blender.complete_pipeline import build_complete_museum
from exhibitions.errors import ExhibitionError
from exhibitions.models import AuthoringRegistry
from exhibitions.publish import publish_exhibitions
from exhibitions.verify import verify_exhibition_bundle

from .blender_fixture import build_blender_slice_inputs
from .test_complete_pipeline import _fake_complete_blender


def test_registry_rejects_duplicate_identity_unsafe_paths_and_unknown_fields() -> None:
    definition = {
        "slug": "primera",
        "status": "published",
        "summary": "Primera exposición.",
        "plan_path": "plans/primera.json",
        "cover_source": "covers/primera.png",
    }
    with pytest.raises(ValidationError, match="slugs must be unique"):
        AuthoringRegistry.model_validate(
            {"schema_version": "1.0", "exhibitions": [definition, definition]}
        )
    with pytest.raises(ValidationError, match="safe repository-relative"):
        AuthoringRegistry.model_validate(
            {
                "schema_version": "1.0",
                "exhibitions": [definition | {"plan_path": "../outside.json"}],
            }
        )
    with pytest.raises(ValidationError, match="Extra inputs"):
        AuthoringRegistry.model_validate(
            {"schema_version": "1.0", "exhibitions": [], "invented": True}
        )


def test_two_exhibitions_build_isolated_bundles_and_publish_only_public_entries(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    plan_path, catalog_path = build_blender_slice_inputs(tmp_path)
    second_plan = _one_room_plan(plan_path, tmp_path / "output/one-room-plan.json")
    cover = tmp_path / "cover.png"
    Image.new("RGB", (320, 180), "navy").save(cover)
    registry_path = tmp_path / "exhibitions/index.json"
    registry_path.parent.mkdir(parents=True)
    registry_path.write_text(
        json.dumps(
            {
                "schema_version": "1.0",
                "exhibitions": [
                    _definition("primera", "published", plan_path, cover, tmp_path),
                    _definition("segunda", "draft", second_plan, cover, tmp_path),
                ],
            }
        ),
        encoding="utf-8",
    )

    real_build = build_complete_museum

    def mocked_build(plan: Path, catalog: Path, **kwargs: Any) -> CompleteMuseumResult:
        options = kwargs | {
            "blender_bin": Path("/fake/blender"),
            "run_process": _fake_complete_blender(),
        }
        return real_build(
            plan,
            catalog,
            **options,
        )

    monkeypatch.setattr(exhibition_build, "build_complete_museum", mocked_build)
    output_root = tmp_path / "output/exhibitions"
    first = exhibition_build.build_registered_exhibition(
        registry_path,
        catalog_path,
        "primera",
        output_root=output_root,
        repository_root=tmp_path,
    )
    second = exhibition_build.build_registered_exhibition(
        registry_path,
        catalog_path,
        "segunda",
        output_root=output_root,
        repository_root=tmp_path,
    )

    assert first.manifest is not None and len(first.manifest.room_ids) == 2
    assert second.manifest is not None and len(second.manifest.room_ids) == 1
    assert len(second.manifest.artwork_ids) == 1
    assert verify_exhibition_bundle(first.output_path).exhibition_slug == "primera"
    assert verify_exhibition_bundle(second.output_path).exhibition_slug == "segunda"
    with pytest.raises(ExhibitionError, match="EXHIBITION_OUTPUT_EXISTS"):
        exhibition_build.build_registered_exhibition(
            registry_path,
            catalog_path,
            "primera",
            output_root=output_root,
            repository_root=tmp_path,
        )

    public_root = tmp_path / "public/exhibitions"
    public = publish_exhibitions(
        registry_path,
        output_root=output_root,
        public_root=public_root,
    )
    assert [entry.slug for entry in public.exhibitions] == ["primera"]
    assert (public_root / "primera/exhibition-manifest.json").is_file()
    assert not (public_root / "segunda").exists()
    assert (
        json.loads((public_root / "index.json").read_text(encoding="utf-8"))["exhibitions"][0][
            "slug"
        ]
        == "primera"
    )


def _definition(
    slug: str,
    status: str,
    plan: Path,
    cover: Path,
    root: Path,
) -> dict[str, object]:
    return {
        "slug": slug,
        "status": status,
        "summary": f"Resumen de {slug}.",
        "plan_path": plan.relative_to(root).as_posix(),
        "cover_source": cover.relative_to(root).as_posix(),
    }


def _one_room_plan(source: Path, destination: Path) -> Path:
    payload = json.loads(source.read_text(encoding="utf-8"))
    room = payload["rooms"][0]
    room["id"] = "single-gallery"
    room["title"] = "Una sala independiente"
    room["artworks"] = room["artworks"][:1]
    artwork_id = room["artworks"][0]["artwork_id"]
    payload["request"].update(
        {
            "artwork_count": 1,
            "room_count": 1,
            "required_artwork_ids": [artwork_id],
            "final_artwork_id": artwork_id,
        }
    )
    payload.update(
        {
            "plan_version": 2,
            "title": "Segunda exposición",
            "thesis": "Una obra basta para demostrar un recorrido independiente.",
            "entrance_room_id": "single-gallery",
            "rooms": [room],
            "connections": [],
            "route": [
                {
                    "room_id": "single-gallery",
                    "artwork_id": artwork_id,
                }
            ],
        }
    )
    destination.write_text(json.dumps(payload), encoding="utf-8")
    return destination
