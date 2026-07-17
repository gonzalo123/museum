"""Provider-neutral boundary for curatorial plan creation."""

from typing import Protocol

from virtual_museum.catalog.models import Artwork
from virtual_museum.planning.models import ExhibitionRequest, MuseumPlan


class Curator(Protocol):
    """Create a museum plan from normalized request and artwork contracts."""

    def create_plan(self, request: ExhibitionRequest, artworks: list[Artwork]) -> MuseumPlan:
        """Return a complete declarative plan."""
        ...
