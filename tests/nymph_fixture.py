"""Synthetic records for the deterministic nymph exhibition tests."""

from virtual_museum.catalog.models import Artwork, ArtworkImage, Catalog, CatalogSource
from virtual_museum.curator.nymphs import ROUTE_ARTWORK_IDS
from virtual_museum.planning.models import ExhibitionRequest

ASPECT_RATIOS = (0.72, 0.40, 1.11, 2.06, 1.66, 0.69, 0.59, 1.47)


def build_nymph_artwork(
    artwork_id: str,
    *,
    century: str = "XIX",
    review: str | None = "Synthetic curatorial review.",
    display_images: int = 1,
) -> Artwork:
    """Create a selected artwork with geometry compatible with the blueprint."""
    aspect_ratio = ASPECT_RATIOS[ROUTE_ARTWORK_IDS.index(artwork_id)]
    images = [
        ArtworkImage(
            source_path=f"Cuadros/{artwork_id}-{index}.png",
            width=max(1, round(100 * aspect_ratio)),
            height=100,
            aspect_ratio=aspect_ratio,
            mean_luminance=100,
            display_image=True,
        )
        for index in range(display_images)
    ]
    if display_images > 1:
        valid = build_nymph_artwork(
            artwork_id,
            century=century,
            review=review,
            display_images=1,
        )
        return valid.model_copy(update={"images": images})
    return Artwork(
        id=artwork_id,
        title=f"Synthetic nymph work {artwork_id[:4]}",
        author="Synthetic artist",
        century=century,
        images=images,
        review_markdown=review,
        source_page=f"Cuadros/{artwork_id}.md",
    )


def build_nymph_catalog(*artworks: Artwork) -> Catalog:
    """Create a valid complete selected catalog unless records are supplied."""
    selected = list(artworks) or [
        build_nymph_artwork(artwork_id) for artwork_id in ROUTE_ARTWORK_IDS
    ]
    return Catalog(source=CatalogSource(root="fixture"), artworks=selected)


def build_nymph_request(prompt: str = "Create a nymph exhibition.") -> ExhibitionRequest:
    """Create the fixed request envelope required by the deterministic curator."""
    return ExhibitionRequest(
        prompt=prompt,
        century="XIX",
        artwork_count=8,
        room_count=2,
        required_artwork_ids=list(ROUTE_ARTWORK_IDS),
        final_artwork_id=ROUTE_ARTWORK_IDS[-1],
    )
