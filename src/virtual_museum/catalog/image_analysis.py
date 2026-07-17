"""Deterministic inspection of local artwork images."""

from pathlib import Path

from PIL import Image, ImageStat

from virtual_museum.catalog.models import ArtworkImage


def analyze_image(path: Path, source_path: str, *, display_image: bool) -> ArtworkImage:
    """Read dimensions, aspect ratio and mean RGB luminance from a raster image."""
    with Image.open(path) as image:
        width, height = image.size
        if width <= 0 or height <= 0:
            msg = "image dimensions must be positive"
            raise ValueError(msg)
        rgb_image = image.convert("RGB")
        red, green, blue = ImageStat.Stat(rgb_image).mean

    luminance = round((0.2126 * red) + (0.7152 * green) + (0.0722 * blue), 4)
    return ArtworkImage(
        source_path=source_path,
        width=width,
        height=height,
        aspect_ratio=round(width / height, 4),
        mean_luminance=luminance,
        display_image=display_image,
    )
