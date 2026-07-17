"""Tests for generated catalog data contracts."""

import pytest
from pydantic import ValidationError

from virtual_museum.catalog.models import Artwork, ArtworkImage


def test_artwork_rejects_unknown_fields() -> None:
    with pytest.raises(ValidationError):
        Artwork(
            id="a" * 32,
            title="Aretusa",
            source_page="Cuadros/Aretusa.md",
            unexpected=True,  # type: ignore[call-arg]
        )


def test_artwork_rejects_unsafe_source_path() -> None:
    with pytest.raises(ValidationError):
        Artwork(id="a" * 32, title="Aretusa", source_page="../Aretusa.md")


def test_artwork_rejects_multiple_display_images() -> None:
    image = ArtworkImage(
        source_path="Cuadros/image.png",
        width=10,
        height=10,
        aspect_ratio=1,
        mean_luminance=100,
        display_image=True,
    )
    with pytest.raises(ValidationError):
        Artwork(
            id="a" * 32,
            title="Aretusa",
            source_page="Cuadros/Aretusa.md",
            images=[image, image],
        )
