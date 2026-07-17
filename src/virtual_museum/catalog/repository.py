"""In-memory and JSON-backed access to normalized artwork catalogs."""

import json
import unicodedata
from pathlib import Path

from virtual_museum.catalog.models import Artwork, Catalog


def normalize_century(value: str) -> str:
    """Normalize century queries consistently with imported values."""
    return unicodedata.normalize("NFC", value).strip().upper()


class CatalogRepository:
    """Query a validated catalog without exposing source-system payloads."""

    def __init__(self, catalog: Catalog) -> None:
        self._catalog = catalog

    @classmethod
    def from_json(cls, path: Path) -> "CatalogRepository":
        """Load a catalog artifact and reject schema drift."""
        payload = json.loads(path.read_text(encoding="utf-8"))
        return cls(Catalog.model_validate(payload))

    @property
    def catalog(self) -> Catalog:
        """Return the validated source catalog."""
        return self._catalog

    def eligible(self, century: str = "XIX") -> list[Artwork]:
        """Return artworks for a normalized century, defaulting to the POC corpus."""
        normalized = normalize_century(century)
        return [artwork for artwork in self._catalog.artworks if artwork.century == normalized]
