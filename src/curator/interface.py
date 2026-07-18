"""Provider-neutral boundary for curatorial plan creation."""

from typing import Protocol

from catalog.models import Artwork
from planning.models import ExhibitionRequest, MuseumPlan


class Curator(Protocol):
    """Create a museum plan from normalized request and artwork contracts."""

    def create_plan(self, request: ExhibitionRequest, artworks: list[Artwork]) -> MuseumPlan:
        """Return a complete declarative plan."""
        ...
