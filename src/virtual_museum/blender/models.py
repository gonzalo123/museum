"""Strict host-side contracts for the Blender process boundary."""

from pathlib import Path, PurePosixPath
from typing import Annotated, Literal, Self

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
)

from virtual_museum.planning.models import AtmosphereIntent, RoomDimensions, Wall

Sha256 = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]
ArtworkId = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{32}$")]


class BlenderContractModel(BaseModel):
    """Strict base for serialized Blender build contracts."""

    model_config = ConfigDict(extra="forbid")


class BlenderBuildSource(BlenderContractModel):
    """Immutable identity of the plan and catalog used to derive a build."""

    plan_schema_version: Literal["1.0"] = "1.0"
    plan_version: Literal[1] = 1
    plan_sha256: Sha256
    catalog_sha256: Sha256


class BlenderRoomSpec(BlenderContractModel):
    """The standalone room envelope translated by this vertical slice."""

    id: Literal["bodies-of-nature"]
    title: str = Field(min_length=1)
    dimensions: RoomDimensions
    atmosphere: AtmosphereIntent


class BlenderPaintingSpec(BlenderContractModel):
    """One resolved, texture-backed painting instruction for Blender."""

    artwork_id: ArtworkId
    title: str = Field(min_length=1)
    author: str = Field(min_length=1)
    texture_path: str
    texture_sha256: Sha256
    source_width: int = Field(gt=0)
    source_height: int = Field(gt=0)
    aspect_ratio: float = Field(gt=0)
    wall: Wall
    position: float = Field(ge=0, le=1)
    display_width: float = Field(gt=0)
    display_height: float = Field(gt=0)
    center_height: float = Field(gt=0)
    lighting: Literal["soft", "standard", "focal"]
    show_label: bool
    focal_point: bool

    @field_validator("title", "author")
    @classmethod
    def narrative_fields_are_not_blank(cls, value: str) -> str:
        """Trim metadata copied specifically for Blender custom properties."""
        normalized = value.strip()
        if not normalized:
            msg = "painting title and author must not be blank"
            raise ValueError(msg)
        return normalized

    @field_validator("texture_path")
    @classmethod
    def texture_path_is_safe(cls, value: str) -> str:
        """Keep staged textures relative to the build-spec directory."""
        path = PurePosixPath(value)
        if path.is_absolute() or ".." in path.parts or not value.startswith("textures/"):
            msg = "texture_path must be a safe path below textures/"
            raise ValueError(msg)
        return path.as_posix()

    @model_validator(mode="after")
    def display_height_matches_aspect_ratio(self) -> Self:
        """Reject drift between host geometry and measured image ratio."""
        expected = self.display_width / self.aspect_ratio
        if abs(self.display_height - expected) > 1e-6:
            msg = "display_height must equal display_width / aspect_ratio"
            raise ValueError(msg)
        return self


class BlenderRenderSpec(BlenderContractModel):
    """Small deterministic preview-render envelope."""

    width: Literal[960] = 960
    height: Literal[540] = 540
    engine: Literal["BLENDER_EEVEE_NEXT"] = "BLENDER_EEVEE_NEXT"
    samples: Literal[64] = 64


class BlenderBuildSpec(BlenderContractModel):
    """Complete non-executable input consumed by Blender's Python runtime."""

    schema_version: Literal["1.0"] = "1.0"
    source: BlenderBuildSource
    room: BlenderRoomSpec
    paintings: list[BlenderPaintingSpec] = Field(min_length=2, max_length=2)
    render: BlenderRenderSpec = Field(default_factory=BlenderRenderSpec)

    @model_validator(mode="after")
    def slice_identity_is_exact(self) -> Self:
        """Keep the vertical slice deliberately fixed and ordered."""
        expected = [
            "242071c1640a803bba34c7829e4cb2d7",
            "53be594f9baa45aeaed520524097bcd4",
        ]
        actual = [painting.artwork_id for painting in self.paintings]
        if actual != expected:
            msg = f"paintings must equal the fixed ordered slice IDs: {expected}"
            raise ValueError(msg)
        return self


class BlenderObjectCounts(BlenderContractModel):
    """Semantic scene counts emitted after Blender validation."""

    rooms: Literal[1] = 1
    walls: Literal[4] = 4
    floors: Literal[1] = 1
    paintings: Literal[2] = 2
    frames: Literal[2] = 2
    label_anchors: Literal[2] = 2
    lights: Literal[2] = 2
    cameras: Literal[1] = 1


ArtifactPath = Literal["museum.blend", "museum.glb", "preview.png"]


class BlenderArtifact(BlenderContractModel):
    """One generated binary with inspectable size and digest."""

    path: ArtifactPath
    size: int = Field(gt=0)
    sha256: Sha256


class BlenderBuildReport(BlenderContractModel):
    """Successful, deterministic semantic report from Blender."""

    schema_version: Literal["1.0"] = "1.0"
    status: Literal["success"] = "success"
    blender_version: str = Field(min_length=1)
    source_plan_sha256: Sha256
    build_spec_sha256: Sha256
    room_count: Literal[1] = 1
    artwork_ids: list[ArtworkId] = Field(min_length=2, max_length=2)
    object_counts: BlenderObjectCounts
    artifacts: list[BlenderArtifact] = Field(min_length=3, max_length=3)
    warnings: list[str] = Field(default_factory=list)
    errors: list[str] = Field(default_factory=list, max_length=0)

    @model_validator(mode="after")
    def report_is_complete(self) -> Self:
        """Require stable artwork and artifact order in a success report."""
        expected_ids = [
            "242071c1640a803bba34c7829e4cb2d7",
            "53be594f9baa45aeaed520524097bcd4",
        ]
        if self.artwork_ids != expected_ids:
            msg = "build report artwork IDs do not match the fixed slice"
            raise ValueError(msg)
        expected_artifacts = ["museum.blend", "museum.glb", "preview.png"]
        if [artifact.path for artifact in self.artifacts] != expected_artifacts:
            msg = "build report artifacts must use the required stable order"
            raise ValueError(msg)
        return self


class PreparedBlenderSlice(BaseModel):
    """Validated build spec plus host-only source paths."""

    model_config = ConfigDict(extra="forbid", arbitrary_types_allowed=True)

    build_spec: BlenderBuildSpec
    source_textures: dict[str, Path]


class BlenderSliceResult(BaseModel):
    """Outcome returned to the CLI for a build or dry run."""

    model_config = ConfigDict(extra="forbid", arbitrary_types_allowed=True)

    output_path: Path
    command: list[str]
    dry_run: bool
    report: BlenderBuildReport | None = None
