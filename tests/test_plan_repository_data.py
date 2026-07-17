"""MuseumPlan smoke checks against generated local catalog artifacts."""

from pathlib import Path

import pytest

from virtual_museum.catalog.repository import CatalogRepository
from virtual_museum.planning.models import (
    ArtworkPlacement,
    AtmosphereIntent,
    DoorwayEndpoint,
    ExhibitionRequest,
    MuseumPlan,
    RoomConnection,
    RoomDimensions,
    RoomPlan,
    RouteStop,
)
from virtual_museum.planning.validation import PlanValidator

ARETUSA = "242071c1640a803bba34c7829e4cb2d7"
DRYAD = "53be594f9baa45aeaed520524097bcd4"
OCEANID = "34c071c1640a8075ae37fb25cf8e6c73"
NEREIDS = "24a071c1640a809cbd72ef7b265147af"
HYLAS = "f6a1f95c4a144aa893febcc1f365ef4f"
NYMPHS_AND_SATYR = "15b071c1640a80babb88e94d9622e2fc"
ABDUCTED_NYMPH = "2eb071c1640a80b1acfcca4b11bd756b"
OCEANIDS = "314071c1640a802e8db1eea183048bdc"


@pytest.mark.repository_data
def test_example_plan_validates_against_generated_catalog() -> None:
    catalog_path = Path("output/catalog.json")
    plan_path = Path("doc/museum-plan.example.json")
    if not catalog_path.is_file():
        pytest.skip("generated output/catalog.json is not available")
    before = (catalog_path.read_bytes(), plan_path.read_bytes())

    catalog = CatalogRepository.from_json(catalog_path).catalog
    plan = MuseumPlan.model_validate_json(plan_path.read_text(encoding="utf-8"))

    assert PlanValidator().validate(plan, catalog).valid
    assert (catalog_path.read_bytes(), plan_path.read_bytes()) == before


@pytest.mark.repository_data
def test_contract_represents_all_eight_nymph_artworks() -> None:
    catalog_path = Path("output/catalog.json")
    if not catalog_path.is_file():
        pytest.skip("generated output/catalog.json is not available")
    catalog = CatalogRepository.from_json(catalog_path).catalog
    plan = _nymph_contract_proof()

    report = PlanValidator().validate(plan, catalog)

    assert report.valid, report.errors
    assert len(plan.route) == 8
    assert plan.route[-1].artwork_id == OCEANIDS


def _nymph_contract_proof() -> MuseumPlan:
    room_one_artworks = [
        _placement(ARETUSA, "north", 0.20, 1.35),
        _placement(DRYAD, "north", 0.65, 0.90),
        _placement(OCEANID, "east", 0.25, 1.65),
        _placement(NEREIDS, "east", 0.72, 2.80, focal=True),
    ]
    room_two_artworks = [
        _placement(HYLAS, "north", 0.20, 2.30),
        _placement(ABDUCTED_NYMPH, "north", 0.75, 1.20),
        _placement(NYMPHS_AND_SATYR, "east", 0.25, 1.30),
        _placement(OCEANIDS, "east", 0.72, 2.50, focal=True),
    ]
    route_ids = [
        ARETUSA,
        DRYAD,
        OCEANID,
        NEREIDS,
        HYLAS,
        NYMPHS_AND_SATYR,
        ABDUCTED_NYMPH,
        OCEANIDS,
    ]
    return MuseumPlan(
        title="Nymph contract proof",
        thesis="Proves that the contract can represent the documented exhibition envelope.",
        request=ExhibitionRequest(
            prompt="Represent the eight-work nymph exhibition.",
            artwork_count=8,
            room_count=2,
            final_artwork_id=OCEANIDS,
        ),
        entrance_room_id="bodies-of-nature",
        rooms=[
            _room("bodies-of-nature", "Bodies of nature", 11, room_one_artworks),
            _room("desire-and-response", "Desire and response", 12, room_two_artworks),
        ],
        connections=[
            RoomConnection(
                id="nature-to-desire",
                from_endpoint=DoorwayEndpoint(
                    room_id="bodies-of-nature", wall="south", position=0.5
                ),
                to_endpoint=DoorwayEndpoint(
                    room_id="desire-and-response", wall="south", position=0.5
                ),
                doorway_width=1.8,
            )
        ],
        route=[
            RouteStop(
                room_id="bodies-of-nature" if index < 4 else "desire-and-response",
                artwork_id=artwork_id,
            )
            for index, artwork_id in enumerate(route_ids)
        ],
    )


def _room(
    room_id: str,
    title: str,
    width: float,
    artworks: list[ArtworkPlacement],
) -> RoomPlan:
    return RoomPlan(
        id=room_id,
        title=title,
        dimensions=RoomDimensions(width=width, depth=8, height=4.2),
        atmosphere=AtmosphereIntent(
            mood="open_daylight" if room_id == "bodies-of-nature" else "subdued",
            ambient_brightness=0.75 if room_id == "bodies-of-nature" else 0.35,
            light_temperature="neutral" if room_id == "bodies-of-nature" else "cool",
        ),
        artworks=artworks,
    )


def _placement(
    artwork_id: str,
    wall: str,
    position: float,
    display_width: float,
    *,
    focal: bool = False,
) -> ArtworkPlacement:
    return ArtworkPlacement(
        artwork_id=artwork_id,
        wall=wall,  # type: ignore[arg-type]
        position=position,
        display_width=display_width,
        lighting="focal" if focal else "standard",
        focal_point=focal,
    )
