"""Contract and failure tests for the deterministic nymph curator."""

from collections.abc import Callable

import pytest

from virtual_museum.catalog.models import Artwork
from virtual_museum.curator.interface import Curator
from virtual_museum.curator.nymphs import (
    ABDUCTED_NYMPH,
    ARETUSA,
    CANONICAL_REQUEST,
    DRYAD,
    EXHIBITION_THESIS,
    EXHIBITION_TITLE,
    HYLAS,
    NEREIDS,
    NYMPHS_AND_SATYR,
    OCEANID,
    OCEANIDS,
    ROUTE_ARTWORK_IDS,
    NymphExhibitionCurator,
    NymphExhibitionError,
)
from virtual_museum.planning.validation import PlanValidator

from .nymph_fixture import (
    build_nymph_artwork,
    build_nymph_catalog,
    build_nymph_request,
)


def test_curator_satisfies_protocol_and_builds_exact_blueprint() -> None:
    curator: Curator = NymphExhibitionCurator()
    catalog = build_nymph_catalog()

    plan = curator.create_plan(build_nymph_request(CANONICAL_REQUEST), catalog.artworks)

    assert plan.schema_version == "1.0"
    assert plan.plan_version == 1
    assert plan.title == EXHIBITION_TITLE
    assert plan.thesis == EXHIBITION_THESIS
    assert plan.entrance_room_id == "bodies-of-nature"
    assert [(room.id, room.title) for room in plan.rooms] == [
        ("bodies-of-nature", "El cuerpo de la naturaleza"),
        ("desire-and-response", "Deseo, captura y respuesta"),
    ]
    assert [room.dimensions.model_dump() for room in plan.rooms] == [
        {"width": 11.0, "depth": 8.0, "height": 4.2},
        {"width": 12.0, "depth": 8.0, "height": 4.2},
    ]
    assert [room.atmosphere.model_dump() for room in plan.rooms] == [
        {
            "mood": "open_daylight",
            "ambient_brightness": 0.75,
            "light_temperature": "neutral",
        },
        {
            "mood": "subdued",
            "ambient_brightness": 0.35,
            "light_temperature": "cool",
        },
    ]
    assert [_placement_tuple(item) for item in plan.rooms[0].artworks] == [
        (ARETUSA, "north", 0.11, 1.35, 1.55, "soft", True, False),
        (DRYAD, "north", 0.25, 0.90, 1.55, "standard", True, False),
        (OCEANID, "north", 0.43, 1.65, 1.55, "standard", True, False),
        (NEREIDS, "north", 0.70, 2.80, 1.55, "focal", True, True),
    ]
    assert [_placement_tuple(item) for item in plan.rooms[1].artworks] == [
        (HYLAS, "north", 0.15, 2.30, 1.55, "soft", True, False),
        (NYMPHS_AND_SATYR, "north", 0.33, 1.30, 1.55, "standard", True, False),
        (ABDUCTED_NYMPH, "north", 0.48, 1.20, 1.55, "standard", True, False),
        (OCEANIDS, "east", 0.50, 2.50, 1.55, "focal", True, True),
    ]
    assert plan.connections[0].model_dump() == {
        "id": "nature-to-desire",
        "from_endpoint": {
            "room_id": "bodies-of-nature",
            "wall": "east",
            "position": 0.5,
        },
        "to_endpoint": {
            "room_id": "desire-and-response",
            "wall": "west",
            "position": 0.5,
        },
        "doorway_width": 1.8,
    }
    assert [stop.artwork_id for stop in plan.route] == list(ROUTE_ARTWORK_IDS)
    assert [stop.room_id for stop in plan.route] == [
        *("bodies-of-nature" for _ in range(4)),
        *("desire-and-response" for _ in range(4)),
    ]
    assert PlanValidator().validate(plan, catalog).valid


def test_caller_prompt_is_trimmed_without_changing_blueprint() -> None:
    curator = NymphExhibitionCurator()
    catalog = build_nymph_catalog()
    canonical = curator.create_plan(build_nymph_request(), catalog.artworks)

    custom = curator.create_plan(
        build_nymph_request("  Una mirada propia a las ninfas.  "), catalog.artworks
    )

    assert custom.request.prompt == "Una mirada propia a las ninfas."
    assert custom.model_dump(exclude={"request"}) == canonical.model_dump(exclude={"request"})


@pytest.mark.parametrize(
    ("mutate", "expected_code"),
    [
        (lambda artwork: artwork.model_copy(update={"century": "XVIII"}), "WRONG_CENTURY"),
        (lambda artwork: artwork.model_copy(update={"review_markdown": "  "}), "MISSING_REVIEW"),
        (lambda artwork: artwork.model_copy(update={"images": []}), "MISSING_DISPLAY_IMAGE"),
        (
            lambda artwork: build_nymph_artwork(artwork.id, display_images=2),
            "MISSING_DISPLAY_IMAGE",
        ),
    ],
)
def test_invalid_selected_record_is_rejected(
    mutate: Callable[[Artwork], Artwork], expected_code: str
) -> None:
    artworks = [build_nymph_artwork(artwork_id) for artwork_id in ROUTE_ARTWORK_IDS]
    artworks[0] = mutate(artworks[0])

    with pytest.raises(NymphExhibitionError) as caught:
        NymphExhibitionCurator().create_plan(build_nymph_request(), artworks)

    assert [issue.code for issue in caught.value.issues] == [expected_code]
    assert caught.value.issues[0].artwork_id == ARETUSA


def test_missing_duplicate_and_invalid_records_report_all_issues_in_stable_order() -> None:
    artworks = [
        build_nymph_artwork(artwork_id)
        for artwork_id in ROUTE_ARTWORK_IDS
        if artwork_id not in {ARETUSA, DRYAD}
    ]
    bad_oceanid = build_nymph_artwork(OCEANID).model_copy(
        update={"century": "XVIII", "review_markdown": None, "images": []}
    )
    artworks = [artwork for artwork in artworks if artwork.id != OCEANID]
    artworks.extend([bad_oceanid, bad_oceanid])

    with pytest.raises(NymphExhibitionError) as caught:
        NymphExhibitionCurator().create_plan(build_nymph_request(), artworks)

    diagnostics = [(issue.artwork_id, issue.code) for issue in caught.value.issues]
    assert diagnostics == sorted(diagnostics)
    assert diagnostics == [
        (ARETUSA, "MISSING_ARTWORK"),
        (OCEANID, "DUPLICATE_ARTWORK"),
        (OCEANID, "MISSING_DISPLAY_IMAGE"),
        (OCEANID, "MISSING_REVIEW"),
        (OCEANID, "WRONG_CENTURY"),
        (DRYAD, "MISSING_ARTWORK"),
    ]


def test_duplicate_selected_record_is_rejected() -> None:
    artworks = [build_nymph_artwork(artwork_id) for artwork_id in ROUTE_ARTWORK_IDS]
    artworks.append(artworks[0])

    with pytest.raises(NymphExhibitionError, match="DUPLICATE_ARTWORK"):
        NymphExhibitionCurator().create_plan(build_nymph_request(), artworks)


def _placement_tuple(placement: object) -> tuple[object, ...]:
    fields = placement.model_dump()  # type: ignore[attr-defined]
    return (
        fields["artwork_id"],
        fields["wall"],
        fields["position"],
        fields["display_width"],
        fields["center_height"],
        fields["lighting"],
        fields["show_label"],
        fields["focal_point"],
    )
