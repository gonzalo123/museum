"""Strict contracts for authoring registries and published exhibition bundles."""

from pathlib import PurePosixPath
from typing import Annotated, Literal, Self

from pydantic import Field, StringConstraints, field_validator, model_validator

from blender.models import BlenderContractModel, Sha256
from planning.models import Slug

ArtworkId = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{32}$")]
Language = Annotated[str, StringConstraints(pattern=r"^[a-z]{2}(?:-[a-z0-9]+)*$")]


def safe_repository_path(value: str) -> str:
    path = PurePosixPath(value)
    if not value or path.is_absolute() or any(part in {"", ".", ".."} for part in path.parts):
        msg = "path must be a safe repository-relative POSIX path"
        raise ValueError(msg)
    return path.as_posix()


def safe_filename(value: str) -> str:
    path = PurePosixPath(value)
    if not value or path.name != value or value in {".", ".."}:
        msg = "artifact path must be one safe filename"
        raise ValueError(msg)
    return value


class LocalizationDefinition(BlenderContractModel):
    summary: str = Field(min_length=1, max_length=280)
    content_path: str

    _content_path_is_safe = field_validator("content_path")(safe_repository_path)


class ExhibitionDefinition(BlenderContractModel):
    slug: Slug
    status: Literal["draft", "published"]
    summary: str = Field(min_length=1, max_length=280)
    plan_path: str
    cover_source: str
    localizations: dict[Language, LocalizationDefinition] = Field(default_factory=dict)

    _plan_path_is_safe = field_validator("plan_path")(safe_repository_path)
    _cover_source_is_safe = field_validator("cover_source")(safe_repository_path)

    @field_validator("summary")
    @classmethod
    def summary_is_normalized(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            msg = "summary must not be blank"
            raise ValueError(msg)
        return normalized

    @field_validator("cover_source")
    @classmethod
    def cover_extension_is_supported(cls, value: str) -> str:
        if PurePosixPath(value).suffix not in {".png", ".jpg", ".jpeg", ".webp"}:
            msg = "cover_source must be a PNG, JPEG or WebP raster"
            raise ValueError(msg)
        return value


class AuthoringRegistry(BlenderContractModel):
    schema_version: Literal["1.0"] = "1.0"
    exhibitions: list[ExhibitionDefinition] = Field(default_factory=list)

    @model_validator(mode="after")
    def definitions_are_unique(self) -> Self:
        slugs = [definition.slug for definition in self.exhibitions]
        plans = [definition.plan_path for definition in self.exhibitions]
        if len(slugs) != len(set(slugs)):
            msg = "exhibition slugs must be unique"
            raise ValueError(msg)
        if len(plans) != len(set(plans)):
            msg = "exhibition plan paths must be unique"
            raise ValueError(msg)
        localization_paths = [
            localized.content_path
            for definition in self.exhibitions
            for localized in definition.localizations.values()
        ]
        if len(localization_paths) != len(set(localization_paths)):
            msg = "exhibition localization paths must be unique"
            raise ValueError(msg)
        return self


class ArtifactDescriptor(BlenderContractModel):
    path: str
    size: int = Field(gt=0)
    sha256: Sha256

    _path_is_safe = field_validator("path")(safe_filename)


class ExhibitionManifest(BlenderContractModel):
    schema_version: Literal["1.0"] = "1.0"
    exhibition_slug: Slug
    plan_version: int = Field(ge=1, le=9999)
    title: str = Field(min_length=1)
    thesis: str = Field(min_length=1)
    room_ids: list[Slug] = Field(min_length=1, max_length=2)
    artwork_ids: list[ArtworkId] = Field(min_length=1, max_length=24)
    semantic_scene_sha256: Sha256
    scene: ArtifactDescriptor
    content: ArtifactDescriptor
    report: ArtifactDescriptor
    cover: ArtifactDescriptor
    localizations: dict[Language, ArtifactDescriptor] = Field(default_factory=dict)

    @model_validator(mode="after")
    def identities_and_paths_are_unique(self) -> Self:
        if len(self.room_ids) != len(set(self.room_ids)):
            msg = "manifest room IDs must be unique"
            raise ValueError(msg)
        if len(self.artwork_ids) != len(set(self.artwork_ids)):
            msg = "manifest artwork IDs must be unique"
            raise ValueError(msg)
        descriptors = [
            self.scene,
            self.content,
            self.report,
            self.cover,
            *self.localizations.values(),
        ]
        paths = [descriptor.path for descriptor in descriptors]
        if len(paths) != len(set(paths)):
            msg = "manifest artifact paths must be unique"
            raise ValueError(msg)
        if self.scene.path != "museum.glb" or self.content.path != "museum-content.json":
            msg = "manifest scene and content paths are fixed"
            raise ValueError(msg)
        if self.report.path != "complete-build-report.json" or not self.cover.path.startswith(
            "cover."
        ):
            msg = "manifest report or cover path is invalid"
            raise ValueError(msg)
        for language, descriptor in self.localizations.items():
            if descriptor.path != f"museum-content.{language}.json":
                msg = "manifest localization path must match its language"
                raise ValueError(msg)
        return self


class LocalizedRoom(BlenderContractModel):
    id: Slug
    title: str = Field(min_length=1)


class LocalizedArtwork(BlenderContractModel):
    id: ArtworkId
    title: str = Field(min_length=1)
    author: str = Field(min_length=1)
    styles: list[str] = Field(default_factory=list)
    deities: list[str] = Field(default_factory=list)
    mortals: list[str] = Field(default_factory=list)
    museum: str | None = None
    review_markdown: str = Field(min_length=1)


class ExhibitionLocalization(BlenderContractModel):
    schema_version: Literal["1.0"] = "1.0"
    exhibition_slug: Slug
    language: Language
    title: str = Field(min_length=1)
    thesis: str = Field(min_length=1)
    rooms: list[LocalizedRoom] = Field(min_length=1, max_length=2)
    artworks: list[LocalizedArtwork] = Field(min_length=1, max_length=24)


class PublicPathDescriptor(BlenderContractModel):
    path: str
    size: int = Field(gt=0)
    sha256: Sha256

    @field_validator("path")
    @classmethod
    def path_is_slug_scoped(cls, value: str) -> str:
        path = PurePosixPath(value)
        if (
            path.is_absolute()
            or len(path.parts) != 2
            or any(part in {".", ".."} for part in path.parts)
        ):
            msg = "public artifact path must contain one slug directory and filename"
            raise ValueError(msg)
        return path.as_posix()


class PublicMenuLocalization(BlenderContractModel):
    title: str = Field(min_length=1)
    summary: str = Field(min_length=1, max_length=280)


class PublicExhibition(BlenderContractModel):
    slug: Slug
    title: str = Field(min_length=1)
    summary: str = Field(min_length=1, max_length=280)
    room_count: int = Field(ge=1, le=2)
    artwork_count: int = Field(ge=1, le=24)
    manifest: PublicPathDescriptor
    cover: PublicPathDescriptor
    localizations: dict[Language, PublicMenuLocalization] = Field(default_factory=dict)


class PublicRegistry(BlenderContractModel):
    schema_version: Literal["1.0"] = "1.0"
    exhibitions: list[PublicExhibition] = Field(default_factory=list)

    @model_validator(mode="after")
    def slugs_are_unique(self) -> Self:
        slugs = [exhibition.slug for exhibition in self.exhibitions]
        if len(slugs) != len(set(slugs)):
            msg = "public exhibition slugs must be unique"
            raise ValueError(msg)
        return self
