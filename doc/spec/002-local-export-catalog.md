# 002 — Local export catalog

Status: Done  
Depends on: 001  
Owns: importing the local Notion export, normalizing artwork records, analyzing images and reporting data quality

## Outcome

Running one offline command against `db/` produces a deterministic, validated catalog of artwork records plus a separate report of source-data problems. The catalog retains all importable records; its repository interface returns only nineteenth-century works by default for later curatorial use.

For the current export, the command should import 270 Markdown records and identify 190 as eligible century `XIX`. It must not require Notion credentials or modify the source export.

## Context

- The local export is the MVP's real source, not a fixture.
- Markdown pages are canonical because each page keeps its stable ID, metadata, review and image references together.
- CSV files are database-level audit inputs only. Titles are not unique, so CSV and Markdown records must never be joined by title.
- Exported paths contain spaces, percent encoding, accents and parentheses.
- Some records have no image; some have several images; repeated titles are valid separate records.
- The [nymph exhibition](../exhibitions/nymphs.md) supplies eight stable IDs that later specs will consume.

## Functional requirements

### Discovery

- `FR-001`: Accept an import root and discover artwork pages matching `Cuadros/*.md` directly beneath it.
- `FR-002`: Discover top-level CSV files for audit reporting, but do not use them to construct or enrich artwork records.
- `FR-003`: Derive `Artwork.id` from the final 32 lowercase or uppercase hexadecimal characters before `.md` and serialize it in lowercase.
- `FR-004`: Make discovery and serialization deterministic: sort source files by normalized relative path, artwork records by stable ID, CSV audits by path and issues by source path, code and message.
- `FR-005`: Never mutate, rename or reorganize a file under the import root.

### Markdown parsing

- `FR-006`: Read Markdown as UTF-8 and require the first non-empty block to be a level-one heading used as the title.
- `FR-007`: Parse the metadata block immediately after the title. Allow blank lines around the block and recognize consecutive `Key: Value` lines until narrative content begins.
- `FR-008`: Recognize `Autor`, `Estilo`, `Siglo`, `Deidad`, `Mortal`, `Museo` and `Created time` case-insensitively while preserving original values.
- `FR-009`: Preserve unrecognized metadata in `source_metadata` and emit a warning rather than dropping it.
- `FR-010`: Preserve narrative content as `review_markdown`, excluding the H1, parsed metadata block and standalone image-only paragraphs.
- `FR-011`: Use a CommonMark-capable parser for image nodes. A regular expression may assist discovery or tests but must not be the sole parser.

### Normalization

- `FR-012`: Normalize all text to Unicode NFC and trim surrounding whitespace.
- `FR-013`: Preserve title and author capitalization; remove neither punctuation nor diacritics.
- `FR-014`: Split `Estilo`, `Deidad` and `Mortal` on commas, trim values, remove empty entries and deduplicate case-insensitively while preserving first-seen order.
- `FR-015`: Normalize recognized Roman-numeral century values to uppercase. In particular, any trimmed case variant of `XIX` becomes `XIX`.
- `FR-016`: Do not merge records with equal normalized titles. Stable ID is the only identity key.
- `FR-017`: Treat an absent value as `null` for scalar optional fields and as an empty list for collection fields.

### Images

- `FR-018`: Percent-decode Markdown image destinations before filesystem resolution.
- `FR-019`: Resolve each destination relative to its Markdown page and reject any destination that escapes the import root after resolution.
- `FR-020`: If direct lookup fails, support filesystem Unicode normalization differences by comparing path segments in NFC form. Do not use fuzzy or title-based matching.
- `FR-021`: Accept PNG, JPEG and WebP raster images. Report unsupported or unreadable files.
- `FR-022`: Retain every valid referenced image in document order.
- `FR-023`: Select the first valid image as `display_image`. Exactly one image is selected when at least one valid image exists; zero are selected otherwise.
- `FR-024`: Read width and height with Pillow and require both to be positive.
- `FR-025`: Calculate `aspect_ratio` as `width / height` from the original image dimensions.
- `FR-026`: Calculate `mean_luminance` by converting the complete image to RGB, taking the arithmetic mean of each channel and applying `0.2126R + 0.7152G + 0.0722B`. Serialize a value from 0 through 255 rounded to four decimal places.
- `FR-027`: Store source-relative POSIX paths in JSON. Do not serialize machine-specific absolute paths.

### Filtering and outputs

- `FR-028`: Provide a catalog repository operation that returns records matching a normalized century.
- `FR-029`: Default the eligible collection query to century `XIX` without removing other records from `catalog.json`.
- `FR-030`: Write UTF-8 JSON with non-ASCII characters preserved, two-space indentation and a final newline.
- `FR-031`: Write outputs atomically so an interrupted import does not leave a truncated JSON file.
- `FR-032`: Write `output/import-report.json` whenever the output directory is writable, including when record errors prevent catalog creation.
- `FR-033`: Write `output/catalog.json` only when there are no import errors. Warnings do not prevent catalog creation.
- `FR-034`: Re-running the import with unchanged inputs replaces outputs with equivalent content rather than appending records or issues.

## Data contracts

All contracts are Pydantic v2 models. Reject unknown fields when reading generated artifacts so schema drift is explicit.

### ArtworkImage

```json
{
  "source_path": "Cuadros/Aretusa/image.png",
  "width": 618,
  "height": 859,
  "aspect_ratio": 0.7194,
  "mean_luminance": 71.9774,
  "display_image": true
}
```

Invariants:

- `source_path` is relative, uses `/` separators and resolves inside the import root;
- dimensions are positive integers;
- `aspect_ratio` is positive;
- `mean_luminance` is between 0 and 255;
- at most one image per artwork has `display_image == true`.

### Artwork

```json
{
  "id": "242071c1640a803bba34c7829e4cb2d7",
  "title": "Aretusa",
  "author": "Benjamin West",
  "century": "XIX",
  "styles": ["Neoclasicismo", "romanticismo"],
  "deities": ["Aretusa", "Náyade"],
  "mortals": [],
  "museum": "High Museum of Art de Atlanta",
  "created_time": "August 1, 2025 9:11 PM",
  "images": [],
  "review_markdown": "...",
  "source_page": "Cuadros/Aretusa 242071c1640a803bba34c7829e4cb2d7.md",
  "source_metadata": {},
  "source": "notion_export"
}
```

Invariants:

- `id` contains exactly 32 lowercase hexadecimal characters;
- `title` is non-empty;
- `styles`, `deities`, `mortals` and `images` use default factories;
- `source_page` is a safe source-relative path;
- `source` is the literal `notion_export`.

### Catalog

```json
{
  "schema_version": "1.0",
  "source": {
    "kind": "notion_export",
    "root": "db"
  },
  "artworks": []
}
```

Do not include a generation timestamp in version 1 because it would make otherwise identical imports differ. `source.root` records the normalized CLI argument, not an absolute resolved path.

### ImportReport

```json
{
  "schema_version": "1.0",
  "summary": {
    "markdown_discovered": 270,
    "artworks_imported": 270,
    "eligible_xix": 190,
    "warnings": 0,
    "errors": 0
  },
  "csv_audits": [],
  "issues": []
}
```

Each issue contains:

- `severity`: `warning` or `error`;
- `code`: stable machine-readable identifier;
- `source_path`: optional source-relative path;
- `artwork_id`: optional stable ID;
- `message`: concise human-readable context.

Initial issue codes:

| Code | Severity | Meaning |
|---|---|---|
| `INVALID_ARTWORK_ID` | error | Filename has no valid final page ID. |
| `DUPLICATE_ARTWORK_ID` | error | More than one page resolves to the same ID. |
| `SOURCE_NOT_FOUND` | error | Import root or its `Cuadros/` directory does not exist. |
| `INVALID_UTF8` | error | Markdown cannot be decoded as UTF-8. |
| `MARKDOWN_READ_ERROR` | error | A discovered Markdown page cannot be read. |
| `MISSING_TITLE` | error | No non-empty H1 title is available. |
| `MISSING_IMAGE` | warning | No valid local image is available. |
| `MULTIPLE_IMAGES` | warning | More than one valid image is retained. |
| `BROKEN_IMAGE_REFERENCE` | warning | A referenced local path does not exist. |
| `UNSAFE_IMAGE_PATH` | error | An image destination escapes the import root. |
| `UNSUPPORTED_IMAGE` | warning | Referenced file is not a supported raster type. |
| `UNREADABLE_IMAGE` | warning | Pillow cannot read dimensions or pixels. |
| `MISSING_AUTHOR` | warning | Author metadata is absent. |
| `MISSING_CENTURY` | warning | Century metadata is absent. |
| `DUPLICATE_TITLE` | warning | Separate stable IDs share a normalized title. |
| `UNKNOWN_METADATA_KEY` | warning | Metadata is preserved but not mapped to a typed field. |
| `CSV_READ_ERROR` | warning | A CSV audit input cannot be read or parsed. |

CSV audits include the source-relative filename, headers and data-row count. They may report blank fields but never change an `Artwork`.

## Interfaces

### CLI

```bash
uv run museum import \
  --source notion-export \
  --path db \
  --output output
```

Defaults:

- `--source`: required and currently accepts only `notion-export`;
- `--path`: required;
- `--output`: `output`.

Successful standard output is a short summary suitable for a terminal:

```text
Imported 270 artworks from db (190 eligible for century XIX).
Report: output/import-report.json
Catalog: output/catalog.json
```

Warnings may add one summary line but must remain fully detailed in the report.

### Python boundary

Expose an importer service that accepts input and output paths explicitly. Do not make the current working directory or global environment variables hidden dependencies. Keep parsing, normalization, image inspection, repository filtering and JSON writing independently testable.

## Failure behaviour

- Exit `0` when the catalog is written, including imports with warnings.
- Exit `1` for source, parsing, validation or write errors.
- Reserve the standard `argparse` usage exit code for invalid CLI syntax.
- If individual record errors occur, finish inspecting other discoverable records so the report is useful, write the report, omit `catalog.json` and exit `1`.
- If the import root or `Cuadros/` directory does not exist, report the error to standard error, write no catalog and exit `1`.
- Never silently skip a discovered Markdown page.
- Do not print complete reviews or absolute source paths in routine terminal output.

## Acceptance criteria

- `AC-001`: Importing the current `db/` discovers 270 Markdown pages.
- `AC-002`: The current export produces 270 valid `Artwork` records and no record-level errors.
- `AC-003`: Filtering the generated catalog by default returns exactly 190 `XIX` records.
- `AC-004`: All eight IDs from the nymph exhibition exist in the eligible collection and have a selected display image plus non-empty review.
- `AC-005`: The two top-level CSV exports are audited but do not alter Markdown-derived artwork values.
- `AC-006`: Two records with the same title and different IDs remain separate and emit a duplicate-title warning.
- `AC-007`: Paths with spaces, percent encoding, decomposed accents and balanced parentheses resolve to the intended local file.
- `AC-008`: A page with several valid images retains all of them and selects only the first.
- `AC-009`: A page without an image remains in the catalog with an empty image list and a warning.
- `AC-010`: A traversal image path is rejected as an error even when the target file exists.
- `AC-011`: Repeating the import without source changes produces byte-identical `catalog.json` and `import-report.json`.
- `AC-012`: The CLI returns the documented exit codes and never writes a partial catalog after an error.
- `AC-013`: Hashes and modification times for files under `db/` are unchanged by an import.
- `AC-014`: Unit and integration tests, Ruff and mypy pass without Blender, Node.js, network access or credentials.

## Test cases

Create a minimal export fixture under `tests/fixtures/notion_export/` with synthetic text and tiny generated or explicitly licensed images. Cover:

- one complete nineteenth-century record;
- metadata separated from the H1 by a blank line;
- multiple comma-separated and repeated subjects;
- lowercase Roman-numeral century normalization;
- duplicate titles with distinct IDs;
- missing author and missing century;
- missing, broken, unsupported and multiple images;
- URL-encoded spaces and parentheses;
- composed versus decomposed Unicode filenames;
- an unsafe `../` image destination;
- an invalid ID and a duplicate ID;
- an unknown metadata key preserved in `source_metadata`;
- an RGBA or grayscale image converted deterministically to RGB;
- atomic replacement of existing output files;
- repeated-import byte stability.

Add one repository-data smoke test, marked separately from the synthetic suite, that verifies the current 270/190 counts and the eight nymph IDs. The normal unit suite must remain useful if the private export is unavailable in another checkout.

## Out of scope

- Joining CSV and Markdown rows;
- correcting spelling, attribution or museum metadata;
- inferring a century when it is absent;
- OCR or visual subject classification;
- semantic embeddings or search;
- copying selected images into Blender's build directory;
- MuseumPlan generation;
- Blender or web output;
- live Notion API access.

## Open questions

None.

## Implementation evidence

Completed on 2026-07-16 against the current local export.

- Markdown pages discovered and imported: 270 of 270;
- eligible nineteenth-century artworks: 190;
- import errors: 0;
- import warnings: 88;
- warning breakdown: 59 duplicate-title records, 5 missing authors, 7 missing centuries, 9 missing images and 8 multiple-image records;
- both CSV files audited with 270 data rows each;
- all eight nymph exhibition IDs have a non-empty review and exactly one display image;
- repeated imports produced byte-identical `catalog.json` and `import-report.json`;
- aggregate content hashes and modification-time snapshots under `db/` remained unchanged;
- pytest: 22 passed;
- Ruff lint and format check: passed;
- mypy strict check: passed;
- `make check`: passed.
