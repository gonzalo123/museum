"""Deterministic curator for the first nymph exhibition."""

from collections import Counter, defaultdict
from typing import Literal

from pydantic import BaseModel, ConfigDict

from virtual_museum.catalog.models import Artwork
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

EXHIBITION_TITLE = "Ninfas: cuerpo, paisaje y deseo"
EXHIBITION_THESIS = (
    "La pintura del siglo XIX convirtió a la ninfa antigua —espíritu local de un árbol, "
    "un manantial o el mar— en una imagen mutable con la que representar la continuidad "
    "entre cuerpo y paisaje, pero también el deseo, el peligro y la capacidad de actuar "
    "colectivamente."
)
CANONICAL_REQUEST = "Crea una exposición sobre las ninfas como paisaje, deseo y agencia."

ARETUSA = "242071c1640a803bba34c7829e4cb2d7"
DRYAD = "53be594f9baa45aeaed520524097bcd4"
OCEANID = "34c071c1640a8075ae37fb25cf8e6c73"
NEREIDS = "24a071c1640a809cbd72ef7b265147af"
HYLAS = "f6a1f95c4a144aa893febcc1f365ef4f"
NYMPHS_AND_SATYR = "15b071c1640a80babb88e94d9622e2fc"
ABDUCTED_NYMPH = "2eb071c1640a80b1acfcca4b11bd756b"
OCEANIDS = "314071c1640a802e8db1eea183048bdc"

ROUTE_ARTWORK_IDS = (
    ARETUSA,
    DRYAD,
    OCEANID,
    NEREIDS,
    HYLAS,
    NYMPHS_AND_SATYR,
    ABDUCTED_NYMPH,
    OCEANIDS,
)

CuratorIssueCode = Literal[
    "DUPLICATE_ARTWORK",
    "MISSING_ARTWORK",
    "MISSING_DISPLAY_IMAGE",
    "MISSING_REVIEW",
    "WRONG_CENTURY",
]


class CuratorIssue(BaseModel):
    """One stable problem with a selected catalog record."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    artwork_id: str
    code: CuratorIssueCode
    message: str


class NymphExhibitionError(ValueError):
    """All catalog problems that prevent deterministic nymph curation."""

    def __init__(self, issues: list[CuratorIssue]) -> None:
        self.issues = tuple(issues)
        super().__init__("; ".join(_format_issue(issue) for issue in self.issues))


class NymphExhibitionCurator:
    """Build the fixed two-room nymph exhibition from stable artwork IDs."""

    def create_plan(self, request: ExhibitionRequest, artworks: list[Artwork]) -> MuseumPlan:
        """Validate the selected records and construct the documented blueprint."""
        _validate_request(request)
        issues = _catalog_issues(artworks)
        if issues:
            raise NymphExhibitionError(issues)

        return MuseumPlan(
            schema_version="1.0",
            plan_version=1,
            title=EXHIBITION_TITLE,
            thesis=EXHIBITION_THESIS,
            request=request,
            entrance_room_id="bodies-of-nature",
            rooms=[_bodies_of_nature(), _desire_and_response()],
            connections=[
                RoomConnection(
                    id="nature-to-desire",
                    from_endpoint=DoorwayEndpoint(
                        room_id="bodies-of-nature", wall="east", position=0.5
                    ),
                    to_endpoint=DoorwayEndpoint(
                        room_id="desire-and-response", wall="west", position=0.5
                    ),
                    doorway_width=1.8,
                )
            ],
            route=[
                RouteStop(
                    room_id=("bodies-of-nature" if index < 4 else "desire-and-response"),
                    artwork_id=artwork_id,
                )
                for index, artwork_id in enumerate(ROUTE_ARTWORK_IDS)
            ],
        )


def _validate_request(request: ExhibitionRequest) -> None:
    expected = {
        "century": "XIX",
        "artwork_count": 8,
        "room_count": 2,
        "final_artwork_id": OCEANIDS,
    }
    actual = {
        "century": request.century,
        "artwork_count": request.artwork_count,
        "room_count": request.room_count,
        "final_artwork_id": request.final_artwork_id,
    }
    mismatches = [
        f"{field} must be {value!r}" for field, value in expected.items() if actual[field] != value
    ]
    if mismatches:
        raise ValueError("Invalid nymph exhibition request: " + "; ".join(mismatches))


def _catalog_issues(artworks: list[Artwork]) -> list[CuratorIssue]:
    selected = set(ROUTE_ARTWORK_IDS)
    by_id: dict[str, list[Artwork]] = defaultdict(list)
    for artwork in artworks:
        if artwork.id in selected:
            by_id[artwork.id].append(artwork)

    issues: list[CuratorIssue] = []
    counts = Counter(artwork.id for artwork in artworks if artwork.id in selected)
    for artwork_id in ROUTE_ARTWORK_IDS:
        matches = by_id[artwork_id]
        if not matches:
            issues.append(
                CuratorIssue(
                    artwork_id=artwork_id,
                    code="MISSING_ARTWORK",
                    message="Selected artwork does not exist in the supplied catalog.",
                )
            )
            continue
        if counts[artwork_id] > 1:
            issues.append(
                CuratorIssue(
                    artwork_id=artwork_id,
                    code="DUPLICATE_ARTWORK",
                    message=f"Selected artwork appears {counts[artwork_id]} times.",
                )
            )
        if any(artwork.century != "XIX" for artwork in matches):
            issues.append(
                CuratorIssue(
                    artwork_id=artwork_id,
                    code="WRONG_CENTURY",
                    message="Selected artwork must belong to century 'XIX'.",
                )
            )
        if any(
            artwork.review_markdown is None or not artwork.review_markdown.strip()
            for artwork in matches
        ):
            issues.append(
                CuratorIssue(
                    artwork_id=artwork_id,
                    code="MISSING_REVIEW",
                    message="Selected artwork must have a non-empty review.",
                )
            )
        if any(sum(image.display_image for image in artwork.images) != 1 for artwork in matches):
            issues.append(
                CuratorIssue(
                    artwork_id=artwork_id,
                    code="MISSING_DISPLAY_IMAGE",
                    message="Selected artwork must have exactly one display image.",
                )
            )

    return sorted(issues, key=lambda issue: (issue.artwork_id, issue.code, issue.message))


def _bodies_of_nature() -> RoomPlan:
    return RoomPlan(
        id="bodies-of-nature",
        title="El cuerpo de la naturaleza",
        dimensions=RoomDimensions(width=11.0, depth=8.0, height=4.2),
        atmosphere=AtmosphereIntent(
            mood="open_daylight", ambient_brightness=0.75, light_temperature="neutral"
        ),
        artworks=[
            _placement(ARETUSA, "north", 0.11, 1.35, "soft"),
            _placement(DRYAD, "north", 0.25, 0.90, "standard"),
            _placement(OCEANID, "north", 0.43, 1.65, "standard"),
            _placement(NEREIDS, "north", 0.70, 2.80, "focal", focal=True),
        ],
    )


def _desire_and_response() -> RoomPlan:
    return RoomPlan(
        id="desire-and-response",
        title="Deseo, captura y respuesta",
        dimensions=RoomDimensions(width=12.0, depth=8.0, height=4.2),
        atmosphere=AtmosphereIntent(
            mood="subdued", ambient_brightness=0.35, light_temperature="cool"
        ),
        artworks=[
            _placement(HYLAS, "north", 0.15, 2.30, "soft"),
            _placement(NYMPHS_AND_SATYR, "north", 0.33, 1.30, "standard"),
            _placement(ABDUCTED_NYMPH, "north", 0.48, 1.20, "standard"),
            _placement(OCEANIDS, "east", 0.50, 2.50, "focal", focal=True),
        ],
    )


def _placement(
    artwork_id: str,
    wall: Literal["north", "east", "south", "west"],
    position: float,
    display_width: float,
    lighting: Literal["soft", "standard", "focal"],
    *,
    focal: bool = False,
) -> ArtworkPlacement:
    return ArtworkPlacement(
        artwork_id=artwork_id,
        wall=wall,
        position=position,
        display_width=display_width,
        center_height=1.55,
        lighting=lighting,
        show_label=True,
        focal_point=focal,
    )


def _format_issue(issue: CuratorIssue) -> str:
    return f"{issue.code} [artwork={issue.artwork_id}]: {issue.message}"
