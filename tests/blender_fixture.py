"""Synthetic complete nymph inputs with real local texture files."""

from pathlib import Path

from PIL import Image

from virtual_museum.catalog.json_io import write_json_atomic
from virtual_museum.catalog.models import CatalogSource
from virtual_museum.planning.generate import generate_nymph_exhibition

from .nymph_fixture import build_nymph_catalog


def build_blender_slice_inputs(tmp_path: Path) -> tuple[Path, Path]:
    """Write a complete valid plan/catalog pair and matching local images."""
    source_root = tmp_path / "db"
    catalog = build_nymph_catalog().model_copy(update={"source": CatalogSource(root="db")})
    for index, artwork in enumerate(catalog.artworks):
        image = artwork.images[0]
        path = source_root / image.source_path
        path.parent.mkdir(parents=True, exist_ok=True)
        Image.new(
            "RGB",
            (image.width, image.height),
            (40 + index * 10, 80, 120),
        ).save(path)

    artifact_root = tmp_path / "output"
    plan_path = artifact_root / "museum-plan.v1.json"
    catalog_path = artifact_root / "catalog.json"
    write_json_atomic(catalog, catalog_path)
    plan = generate_nymph_exhibition(catalog, dry_run=True)
    write_json_atomic(plan, plan_path)
    return plan_path, catalog_path
