"""Builders for valid synthetic catalogs and MuseumPlan instances."""

from virtual_museum.catalog.models import Artwork, ArtworkImage, Catalog, CatalogSource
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

ARTWORK_A = "a" * 32
ARTWORK_B = "b" * 32
ARTWORK_C = "c" * 32


def build_artwork(
    artwork_id: str,
    *,
    century: str = "XIX",
    aspect_ratio: float = 1.0,
    display_image: bool = True,
) -> Artwork:
    """Create one minimal catalog artwork suitable for plan validation."""
    images = []
    if display_image:
        images.append(
            ArtworkImage(
                source_path=f"Cuadros/{artwork_id}.png",
                width=max(1, round(100 * aspect_ratio)),
                height=100,
                aspect_ratio=aspect_ratio,
                mean_luminance=100,
                display_image=True,
            )
        )
    return Artwork(
        id=artwork_id,
        title=f"Artwork {artwork_id[0]}",
        author="Synthetic artist",
        century=century,
        images=images,
        review_markdown="Synthetic review.",
        source_page=f"Cuadros/Artwork {artwork_id}.md",
    )


def build_catalog(*artworks: Artwork) -> Catalog:
    """Create a deterministic synthetic catalog."""
    selected = list(artworks) or [build_artwork(ARTWORK_A), build_artwork(ARTWORK_B)]
    return Catalog(source=CatalogSource(root="fixture"), artworks=selected)


def build_one_room_plan(
    *,
    artwork_id: str = ARTWORK_A,
    wall: str = "north",
    position: float = 0.5,
    display_width: float = 1.0,
    center_height: float = 1.55,
    width: float = 8.0,
    depth: float = 8.0,
    height: float = 4.0,
) -> MuseumPlan:
    """Create a valid one-room, one-artwork plan."""
    placement = ArtworkPlacement(
        artwork_id=artwork_id,
        wall=wall,  # type: ignore[arg-type]
        position=position,
        display_width=display_width,
        center_height=center_height,
    )
    return MuseumPlan(
        title="Synthetic exhibition",
        thesis="A synthetic plan used for deterministic tests.",
        request=ExhibitionRequest(
            prompt="Create a synthetic exhibition.",
            artwork_count=1,
            room_count=1,
            final_artwork_id=artwork_id,
        ),
        entrance_room_id="room-one",
        rooms=[
            RoomPlan(
                id="room-one",
                title="Room one",
                dimensions=RoomDimensions(width=width, depth=depth, height=height),
                atmosphere=AtmosphereIntent(
                    mood="neutral",
                    ambient_brightness=0.5,
                    light_temperature="neutral",
                ),
                artworks=[placement],
            )
        ],
        route=[RouteStop(room_id="room-one", artwork_id=artwork_id)],
    )


def build_two_room_plan() -> MuseumPlan:
    """Create a valid connected two-room plan."""
    return MuseumPlan(
        title="Two-room exhibition",
        thesis="A connected synthetic route.",
        request=ExhibitionRequest(
            prompt="Create a connected two-room exhibition.",
            artwork_count=2,
            room_count=2,
            required_artwork_ids=[ARTWORK_A],
            final_artwork_id=ARTWORK_B,
        ),
        entrance_room_id="room-one",
        rooms=[
            _room("room-one", ARTWORK_A),
            _room("room-two", ARTWORK_B),
        ],
        connections=[
            RoomConnection(
                id="room-one-to-two",
                from_endpoint=DoorwayEndpoint(room_id="room-one", wall="east", position=0.5),
                to_endpoint=DoorwayEndpoint(room_id="room-two", wall="west", position=0.5),
                doorway_width=1.5,
            )
        ],
        route=[
            RouteStop(room_id="room-one", artwork_id=ARTWORK_A),
            RouteStop(room_id="room-two", artwork_id=ARTWORK_B),
        ],
    )


def _room(room_id: str, artwork_id: str) -> RoomPlan:
    return RoomPlan(
        id=room_id,
        title=room_id.replace("-", " ").title(),
        dimensions=RoomDimensions(width=8, depth=8, height=4),
        atmosphere=AtmosphereIntent(
            mood="neutral",
            ambient_brightness=0.5,
            light_temperature="neutral",
        ),
        artworks=[
            ArtworkPlacement(
                artwork_id=artwork_id,
                wall="north",
                position=0.25,
                display_width=1,
            )
        ],
    )
