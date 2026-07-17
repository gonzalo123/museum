"""Validated data contracts for the local artwork catalog."""

from pathlib import PurePosixPath
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class ContractModel(BaseModel):
    """Base configuration shared by generated artifact contracts."""

    model_config = ConfigDict(extra="forbid")


def _validate_relative_path(value: str) -> str:
    path = PurePosixPath(value)
    if not value or path.is_absolute() or ".." in path.parts:
        msg = "path must be a non-empty, safe relative POSIX path"
        raise ValueError(msg)
    return value


class ArtworkImage(ContractModel):
    """A local raster image associated with an artwork."""

    source_path: str
    width: int = Field(gt=0)
    height: int = Field(gt=0)
    aspect_ratio: float = Field(gt=0)
    mean_luminance: float = Field(ge=0, le=255)
    display_image: bool = False

    _source_path_is_safe = field_validator("source_path")(_validate_relative_path)


class Artwork(ContractModel):
    """Normalized artwork imported from one Markdown page."""

    id: str = Field(pattern=r"^[0-9a-f]{32}$")
    title: str = Field(min_length=1)
    author: str | None = None
    century: str | None = None
    styles: list[str] = Field(default_factory=list)
    deities: list[str] = Field(default_factory=list)
    mortals: list[str] = Field(default_factory=list)
    museum: str | None = None
    created_time: str | None = None
    images: list[ArtworkImage] = Field(default_factory=list)
    review_markdown: str | None = None
    source_page: str
    source_metadata: dict[str, str] = Field(default_factory=dict)
    source: Literal["notion_export"] = "notion_export"

    _source_page_is_safe = field_validator("source_page")(_validate_relative_path)

    @field_validator("title")
    @classmethod
    def title_is_not_whitespace(cls, value: str) -> str:
        """Reject titles that contain only whitespace."""
        if not value.strip():
            msg = "title must not be blank"
            raise ValueError(msg)
        return value

    @model_validator(mode="after")
    def has_at_most_one_display_image(self) -> Self:
        """Ensure image selection remains unambiguous."""
        if sum(image.display_image for image in self.images) > 1:
            msg = "at most one image may be selected for display"
            raise ValueError(msg)
        return self


class CatalogSource(ContractModel):
    """Description of the catalog's input source."""

    kind: Literal["notion_export"] = "notion_export"
    root: str

    _root_is_safe = field_validator("root")(_validate_relative_path)


class Catalog(ContractModel):
    """Versioned collection of imported artworks."""

    schema_version: Literal["1.0"] = "1.0"
    source: CatalogSource
    artworks: list[Artwork] = Field(default_factory=list)

    @model_validator(mode="after")
    def artwork_ids_are_unique(self) -> Self:
        """Reject ambiguous catalog identities."""
        ids = [artwork.id for artwork in self.artworks]
        if len(ids) != len(set(ids)):
            msg = "catalog artwork IDs must be unique"
            raise ValueError(msg)
        return self


class CsvAudit(ContractModel):
    """Non-authoritative summary of an exported CSV file."""

    source_path: str
    headers: list[str] = Field(default_factory=list)
    row_count: int = Field(ge=0)

    _source_path_is_safe = field_validator("source_path")(_validate_relative_path)


class ImportIssue(ContractModel):
    """One stable, machine-readable import diagnostic."""

    severity: Literal["warning", "error"]
    code: str = Field(min_length=1)
    source_path: str | None = None
    artwork_id: str | None = None
    message: str = Field(min_length=1)

    @field_validator("source_path")
    @classmethod
    def optional_source_path_is_safe(cls, value: str | None) -> str | None:
        """Validate diagnostic paths when a source file is known."""
        return _validate_relative_path(value) if value is not None else None


class ImportSummary(ContractModel):
    """Aggregate counts for an import attempt."""

    markdown_discovered: int = Field(ge=0)
    artworks_imported: int = Field(ge=0)
    eligible_xix: int = Field(ge=0)
    warnings: int = Field(ge=0)
    errors: int = Field(ge=0)


class ImportReport(ContractModel):
    """Versioned audit output written for every inspectable import attempt."""

    schema_version: Literal["1.0"] = "1.0"
    summary: ImportSummary
    csv_audits: list[CsvAudit] = Field(default_factory=list)
    issues: list[ImportIssue] = Field(default_factory=list)


class ImportResult(ContractModel):
    """Paths and validated report produced by one import attempt."""

    report: ImportReport
    report_path: str
    catalog_path: str | None = None


class ParsedMarkdownPage(ContractModel):
    """Internal normalized representation of one parsed Markdown page."""

    title: str
    metadata: dict[str, str] = Field(default_factory=dict)
    review_markdown: str | None = None
    image_destinations: list[str] = Field(default_factory=list)
