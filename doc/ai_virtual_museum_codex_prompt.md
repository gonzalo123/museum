# Prompt for Codex — AI-curated museum of nineteenth-century mythological painting

Status: project vision  
Implementation contracts: [doc/spec/README.md](spec/README.md)

Act as a senior software architect and Python/TypeScript developer. Build a small but complete proof of concept suitable for a technical blog post.

The project must demonstrate how an AI agent can interact with and control existing creative software. The central idea is not merely to render a 3D museum in the browser. The experiment must show an agent using **Blender as an external application** to construct and iteratively modify a virtual exhibition.

The subject of the POC is a personal collection of **nineteenth-century mythological painting**. The initial data source is a local export of a Notion database, already available under `db/`. Reading from the live Notion API is a possible later extension, not an MVP dependency.

## Project idea

I have exported a Notion database called **Cuadros** into `db/`. The export contains:

- two equivalent CSV files with database properties;
- one Markdown page per artwork;
- local PNG images referenced from those Markdown pages;
- stable Notion page IDs embedded in Markdown filenames;
- title, author, century, style, museum, deity and mortal metadata;
- a written review or analysis in the Markdown body.

The complete export contains 270 records. The POC must restrict the eligible curatorial corpus to the 190 records whose normalized century is `XIX`. Import all records so data-quality issues remain visible, but only expose nineteenth-century works to the curator by default.

The user should be able to request an exhibition such as:

> Create an exhibition about nymphs in nineteenth-century painting. Begin with nymphs as embodiments of forests and water, then explore desire, capture and collective agency. Use eight paintings in two rooms and make *The Oceanids* by Gustave Doré the final work.

The system must:

1. Import and validate the local Notion export without modifying `db/`.
2. Generate a normalized catalog and an explicit import report.
3. Restrict eligible artworks to the nineteenth century.
4. Select only a small subset of eligible works.
5. Generate a curatorial plan.
6. Translate that plan into deterministic Blender operations.
7. Create the museum in Blender using Blender's Python API.
8. Save the `.blend` source file and export the scene to `.glb`.
9. Generate complementary JSON containing complete artwork metadata and reviews.
10. Serve a web viewer built with Three.js where visitors can walk through the museum and open artwork information cards.
11. Support revising a previous plan from a new curatorial instruction and preserve inspectable plan versions.

## Core principle

Do not bypass Blender by generating the whole museum directly in Three.js.

Blender is a core part of the experiment. The intended architecture is:

```text
Local Notion export: db/
        |
        v
Export importer and validation report
        |
        +--> catalog.json
        |
        v
Nineteenth-century collection filter
        |
        v
AI curator / planner
        |
        +--> museum-plan.v1.json
        |
        +--> museum-plan.v2.json + plan diff
        |
        v
Deterministic Blender adapter
        |
        v
Blender Python API
        |
        +--> museum.blend
        |
        +--> museum.glb
        |
        +--> preview renders
        |
        v
Three.js web viewer
        |
        v
Interactive museum visit
```

The AI must decide **what exhibition to create**. Deterministic code must decide **how to create valid Blender geometry**.

Do not let the language model emit arbitrary Blender Python code as the primary execution mechanism. Instead, define a typed, validated intermediate representation and a limited Blender tool API.

## Technology constraints

Use only free or open-source software for the project runtime.

Use:

- Python 3.13;
- Pydantic v2, not dataclasses;
- `uv` for dependency and virtual-environment management;
- Pillow for deterministic image dimensions and luminance analysis;
- Blender and its `bpy` Python API;
- an agent layer that can initially be implemented behind a small interface;
- LiteLLM or a similarly provider-neutral abstraction if an LLM is needed;
- TypeScript;
- Vite;
- Three.js directly, without React unless there is a strong technical reason;
- Vitest for web tests;
- pytest for Python tests;
- Ruff and mypy;
- Docker only where it is genuinely useful. Do not try to run Blender inside Docker for the first version unless it clearly simplifies the setup.

Keep the architecture small and understandable. This is a blog-style POC, not a SaaS product.

## Repository structure

Use a monorepo with a structure similar to:

```text
ai-virtual-museum/
├── README.md
├── pyproject.toml
├── .env.example
├── Makefile
├── doc/
│   ├── architecture.md
│   ├── exhibitions/
│   │   └── nymphs.md
│   └── museum-plan.example.json
├── src/
│   └── virtual_museum/
│       ├── __init__.py
│       ├── cli.py
│       ├── config.py
│       ├── models/
│       │   ├── artwork.py
│       │   ├── museum_plan.py
│       │   └── build_result.py
│       ├── catalog/
│       │   ├── export_importer.py
│       │   ├── markdown_parser.py
│       │   ├── image_analysis.py
│       │   ├── repository.py
│       │   └── report.py
│       ├── curator/
│       │   ├── interface.py
│       │   ├── deterministic.py
│       │   └── llm_curator.py
│       ├── blender/
│       │   ├── builder.py
│       │   ├── geometry.py
│       │   ├── materials.py
│       │   ├── lighting.py
│       │   ├── paintings.py
│       │   ├── validation.py
│       │   └── export.py
│       ├── pipeline/
│       │   └── build_museum.py
│       └── assets/
├── scripts/
│   └── blender_entrypoint.py
├── tests/
│   ├── fixtures/
│   ├── test_export_importer.py
│   ├── test_markdown_parser.py
│   ├── test_museum_plan.py
│   ├── test_curator.py
│   └── test_pipeline.py
├── db/                         # read-only input export
├── web/
│   ├── package.json
│   ├── vite.config.ts
│   ├── src/
│   │   ├── main.ts
│   │   ├── museum.ts
│   │   ├── navigation.ts
│   │   ├── interaction.ts
│   │   ├── artwork-panel.ts
│   │   └── styles.css
│   ├── public/
│   │   └── generated/
│   └── tests/
└── output/
```

You may adjust this structure, but preserve the separation between catalog ingestion, collection filtering, curatorial planning, Blender construction and web rendering.

## Data models

Use Pydantic models throughout.

At minimum, define:

### Artwork

```python
class Artwork(BaseModel):
    id: str
    title: str
    author: str | None = None
    century: str | None = None
    styles: list[str] = Field(default_factory=list)
    deities: list[str] = Field(default_factory=list)
    mortals: list[str] = Field(default_factory=list)
    museum: str | None = None
    images: list[ArtworkImage] = Field(default_factory=list)
    review_markdown: str | None = None
    source: Literal["notion_export"] = "notion_export"
```

Do not use mutable defaults incorrectly. Use `Field(default_factory=list)`.

Each `ArtworkImage` should contain its source-relative path, normalized build path, width, height, aspect ratio and mean luminance. Preserve multiple images when they exist and record which one was selected as the display image.

### MuseumPlan

The plan must be declarative and independent of Blender implementation details.

It should contain concepts such as:

- exhibition title;
- curatorial thesis;
- rooms;
- room dimensions;
- room atmosphere;
- ordered route;
- selected artworks;
- wall assignment;
- relative placement;
- desired display width;
- lighting intent;
- optional benches, labels or focal points.

Example shape:

```json
{
  "title": "Nymphs: Body, Landscape and Desire",
  "thesis": "A route from nymphs as local spirits of nature to images of desire, danger and collective response.",
  "rooms": [
    {
      "id": "bodies-of-nature",
      "title": "Bodies of nature",
      "width": 11,
      "depth": 8,
      "height": 4.2,
      "atmosphere": "open-daylight",
      "artworks": [
        {
          "artwork_id": "242071c1640a803bba34c7829e4cb2d7",
          "wall": "north",
          "position": 0.35,
          "display_width": 1.35,
          "spotlight_intensity": 850
        }
      ]
    }
  ]
}
```

Validate:

- unique room IDs;
- unique artwork placement;
- existing artwork references;
- valid walls;
- normalized wall positions between `0` and `1`;
- sensible room dimensions;
- sufficient spacing between paintings;
- an explicit visitor route.

## Local export ingestion

Treat `db/` as a read-only input source and a first-class `notion-export` repository, not as a test fixture. Do not rename, rewrite or reorganize exported files in place.

The Markdown pages are the canonical per-artwork source because they retain the stable page ID, metadata, review and image references together. The CSV is useful for whole-database auditing, but it must not be joined to Markdown records by title because titles are not unique.

The importer must:

1. discover Markdown pages below `db/Cuadros/`;
2. derive the stable artwork ID from the final 32 hexadecimal characters in each filename;
3. parse the H1 title and the metadata block following it;
4. preserve the remaining body as Markdown review content;
5. resolve URL-encoded local image references safely;
6. support zero, one or several images per page;
7. normalize comma-separated styles, deities and mortals;
8. calculate image dimensions, aspect ratio and mean luminance;
9. write `output/catalog.json` and `output/import-report.json`;
10. copy selected display images into a sanitized build directory before invoking Blender.

The importer must report rather than hide malformed or incomplete data. The known export includes duplicate titles, three untitled CSV rows, several pages without images, multiple-image pages and paths containing parentheses. Never use a naive regular expression as the only Markdown image parser.

Add a deterministic collection filter whose default is `century == "XIX"`. Century values should be normalized during import. The curator must receive only eligible works, while `catalog.json` may retain the complete imported collection.

Keep a future `notion-api` source behind the same repository interface, but do not implement it in the MVP.

## Curator agent

Create a `Curator` protocol or abstract interface:

```python
class Curator(Protocol):
    def create_plan(
        self,
        request: ExhibitionRequest,
        artworks: list[Artwork],
    ) -> MuseumPlan:
        ...
```

Implement two versions:

### DeterministicCurator

Used for tests and offline demos. Its first demonstrator must be able to reproduce the documented nymph exhibition from stable artwork IDs.

It should select paintings using normalized subjects and simple rules and generate one or two rectangular rooms. It must use measured image luminance when a request refers to lighter or darker works.

### LlmCurator

Uses structured output to return a `MuseumPlan` validated by Pydantic.

The LLM should receive only normalized nineteenth-century artwork metadata, not raw Markdown, CSV rows or source-system payloads. Reviews may be supplied as curated source material within an explicit context limit.

The prompt given to the curator must instruct it to:

- select a subset rather than all records;
- explain a coherent curatorial thesis;
- arrange a meaningful route;
- avoid overcrowding;
- use only artwork IDs supplied to it;
- respect the requested number of works;
- avoid inventing authors, dates or descriptions;
- treat the written reviews as source material;
- return only the structured plan.

If validation fails, retry with the validation errors. Limit retries.

### Plan revision

Support revising an existing validated plan with a new instruction. A revision must produce a new immutable plan version and a machine-readable diff that explains changes to selection, order, placement and atmosphere. Rebuild Blender deterministically from the revised plan; do not ask the LLM to patch arbitrary Blender Python.

## First exhibition — Nymphs

The first vertical slice is an eight-work exhibition about the transformation of the nymph in nineteenth-century painting. Its working title is **Nymphs: Body, Landscape and Desire**.

The curatorial thesis is:

> Nineteenth-century painters turned the ancient nymph from a local spirit of water or forest into a mutable image through which nature, desire, danger and female agency could be staged. The route moves from bodies continuous with the landscape to scenes of looking, capture and collective response.

Use two rooms and this initial deterministic selection:

### Room 1 — Bodies of nature

1. `242071c1640a803bba34c7829e4cb2d7` — *Aretusa*, Benjamin West;
2. `53be594f9baa45aeaed520524097bcd4` — *La dríade*, Evelyn De Morgan;
3. `34c071c1640a8075ae37fb25cf8e6c73` — *Oceánide*, Annie Louisa Swynnerton;
4. `24a071c1640a809cbd72ef7b265147af` — *Las Nereidas*, Joaquín Sorolla.

This room should progress from the solitary figure attached to a spring or tree toward a luminous collective embodiment of the sea. Use a light, open atmosphere. Respect the strong variation in aspect ratios, especially the narrow *La dríade* and panoramic *Las Nereidas*.

### Room 2 — Desire, capture and response

1. `f6a1f95c4a144aa893febcc1f365ef4f` — *Hylas y las ninfas*, John William Waterhouse;
2. `15b071c1640a80babb88e94d9622e2fc` — *Ninfas y sátiro*, William-Adolphe Bouguereau;
3. `2eb071c1640a80b1acfcca4b11bd756b` — *Ninfa Abducida por un Fauno*, Alexandre Cabanel;
4. `314071c1640a802e8db1eea183048bdc` — *Las Oceánides*, Gustave Doré.

Begin this room with lower ambient light and works centered on attraction, pursuit and violence. End with *Las Oceánides* as a wide, brighter focal work: the isolated body gives way to a collective that witnesses and responds to suffering.

Treat this selection as a versioned curatorial hypothesis, not a hard-coded property of the domain. It should be expressible as an `ExhibitionRequest` plus a deterministic seed fixture, and replaceable by a validated LLM-generated plan later.

## Blender adapter

Create a deterministic Blender construction layer.

Expose high-level operations such as:

```python
create_room(...)
connect_rooms(...)
add_painting(...)
add_frame(...)
add_spotlight(...)
add_label_anchor(...)
add_bench(...)
add_navigation_marker(...)
validate_scene(...)
render_preview(...)
export_glb(...)
save_blend(...)
```

These functions should be regular Python functions invoked from a Blender entrypoint script. They may internally use `bpy`.

The agent must never need to know low-level mesh operations.

### Museum geometry

For the first version:

- rectangular rooms only;
- one floor;
- walls, floor and optional ceiling;
- door openings or simple connected corridors;
- physically reasonable proportions;
- no elaborate architectural modeling;
- neutral materials;
- automatic spacing between paintings;
- image planes with a shallow frame;
- simple spotlights;
- one camera used for preview rendering.

A painting should be represented by:

- a plane or shallow box with the image texture;
- a separate frame object;
- a stable object name such as `artwork_<safe_id>`;
- custom Blender properties containing at least `artwork_id`, `title` and `author`;
- a consistent orientation so raycasting works in Three.js.

Preserve aspect ratio using the measured dimensions of the imported local image.

### Blender execution

The normal CLI should invoke Blender in background mode, for example:

```bash
blender --background --python scripts/blender_entrypoint.py -- \
  --plan output/museum-plan.v1.json \
  --catalog output/catalog.json \
  --output output/generated
```

The Blender entrypoint must:

1. parse arguments after `--`;
2. load validated JSON files;
3. reset the scene;
4. construct the museum;
5. validate the scene;
6. save `museum.blend`;
7. render at least one preview PNG;
8. export `museum.glb`.

Make the Blender executable path configurable with `BLENDER_BIN`.

## Scene validation

Add deterministic validation before export.

At minimum, detect:

- missing texture files;
- paintings outside room bounds;
- paintings intersecting one another;
- paintings placed too close to corners or doors;
- invalid room dimensions;
- duplicate artwork IDs;
- missing custom properties;
- missing camera;
- missing lights;
- no route between rooms.

Return clear errors and fail the build instead of silently exporting a broken scene.

Optionally create a low-resolution preview render and expose a future extension point for visual review by a multimodal model. Do not make visual AI review mandatory in the MVP.

## GLB and metadata output

Generate on the first build:

```text
output/
├── catalog.json
├── import-report.json
├── museum-plan.v1.json
└── generated/
    ├── museum.blend
    ├── museum.glb
    ├── museum-content.json
    ├── museum-plan.v1.json
    ├── preview.png
    └── build-report.json
```

A revision adds `museum-plan.v2.json` and `plan-diff.v1-v2.json` without overwriting the first plan.

`museum-content.json` must contain the complete artwork information used by the web UI.

Keep long reviews out of the GLB. Use stable IDs to join Three.js objects with the metadata file.

Include useful metadata in glTF custom properties when practical, but do not depend exclusively on them.

## Three.js viewer

Build a small web application that loads:

- `/generated/museum.glb`;
- `/generated/museum-content.json`.

Required features:

- first-person navigation;
- pointer-lock controls on desktop;
- basic keyboard movement with `WASD` and arrow keys;
- collision detection so the visitor cannot walk through walls;
- raycasting toward paintings;
- highlight or cursor indication when a painting is interactable;
- click or keyboard action to open an artwork panel;
- panel with title, author, century, styles, subjects, museum, full image and review;
- close panel and resume navigation;
- loading state;
- useful error messages;
- responsive layout;
- a small minimap is optional and not required for the MVP.

Do not embed the review as a texture inside the 3D scene. Render it as accessible HTML.

The viewer should identify paintings using their stable object names or exported custom metadata.

## CLI

Create a CLI with commands similar to:

```bash
uv run museum import \
  --source notion-export \
  --path db

uv run museum plan \
  --catalog output/catalog.json \
  --century XIX \
  --request "Create an eight-work exhibition about nymphs in two rooms"

uv run museum build \
  --plan output/museum-plan.v1.json

uv run museum create \
  --source notion-export \
  --path db \
  --century XIX \
  --request "Create an exhibition about nymphs as landscape, desire and agency" \
  --artworks 8

uv run museum revise \
  --plan output/museum-plan.v1.json \
  --request "Make the second room darker and keep Las Oceánides as the final work"

uv run museum serve
```

`museum create` should run the complete pipeline.

Add a `--dry-run` option that stops after generating and validating the `MuseumPlan`.

Add a `--curator deterministic|llm` option.

## Test fixture

Include a small synthetic or clearly public-domain fixture, enough to test:

- multiple authors;
- different aspect ratios;
- at least two themes;
- non-empty reviews;
- grouping into two rooms.

The fixture exists for automated tests and must not replace the real `db/`-backed demo. Document image provenance and license before publishing or redistributing any exported artwork image.

## Testing

Write meaningful tests.

Python tests should cover:

- export discovery and stable ID extraction;
- Markdown metadata and review parsing;
- URL-decoded image path resolution, including spaces, accents and parentheses;
- zero-image and multiple-image records;
- import warnings and errors;
- nineteenth-century collection filtering;
- artwork validation;
- MuseumPlan validation;
- duplicate IDs;
- invalid wall positions;
- deterministic curator output;
- image aspect-ratio and luminance calculations;
- preservation of the final work during plan revision;
- Blender command construction;
- metadata generation;
- pipeline behavior with mocked Blender execution.

The test suite must not require Blender for every unit test.

Add one optional integration test that runs only when `BLENDER_BIN` is available and verifies that Blender exports a non-empty GLB.

Web tests should cover:

- metadata loading;
- object-to-artwork ID resolution;
- artwork panel rendering;
- missing metadata handling.

## Developer experience

Provide:

- `.env.example`;
- `Makefile` commands;
- setup instructions for macOS and Linux;
- instructions for finding the Blender executable on macOS;
- commands for linting, typing and tests;
- a local-export quick start using `db/`;
- an explanation of the generated import report;
- architecture diagram in Mermaid;
- screenshots or placeholders explaining where generated previews appear.

Suggested commands:

```bash
make install
make test
make lint
make import
make museum
make web
```

## README style

Write the README in English.

The tone should resemble a concise technical POC intended for a personal engineering blog:

1. start with the problem and the experiment;
2. explain why Blender is intentionally part of the architecture;
3. show the architecture;
4. provide a five-minute local demo;
5. explain the intermediate `MuseumPlan` artifact;
6. show how the AI controls Blender through deterministic tools;
7. show the generated `.blend`, `.glb` and web viewer;
8. include limitations and possible next steps.

Avoid marketing language.

Be explicit that:

- the AI is the curator and planner;
- Blender is the authoring application controlled by code;
- Three.js is only the web runtime;
- the source is a local export and the MVP requires no Notion credentials;
- the eligible collection is restricted to nineteenth-century paintings;
- the first exhibition concerns nymphs and selects eight works from a 190-work eligible corpus;
- the first version uses simple rectangular rooms;
- the design favors inspectable intermediate artifacts over hidden automation.

## Scope boundaries

Do not build:

- authentication;
- a multi-user SaaS;
- a general-purpose CMS;
- a visual museum editor;
- real-time collaborative editing;
- multiple floors;
- VR support;
- photorealistic rendering;
- complex procedural architecture;
- arbitrary LLM-generated Blender scripts;
- a production deployment platform.

Keep extension points for these features, but do not implement them in the MVP.

## Implementation order

Work incrementally and keep the repository runnable after each phase.

### Phase 1 — Local catalog

- Pydantic models;
- local export discovery and Markdown parsing;
- image path resolution and feature extraction;
- complete catalog and import report;
- nineteenth-century collection filter;
- small test fixtures;
- tests.

### Phase 2 — Curatorial plan

- deterministic curator;
- initial nymph exhibition;
- MuseumPlan validation;
- plan versioning and diff;
- tests.

### Phase 3 — Blender construction

- Blender entrypoint;
- rectangular room geometry;
- painting textures and frames;
- lights;
- preview render;
- `.blend` and `.glb` export;
- optional Blender integration test.

### Phase 4 — Web viewer

- load GLB;
- first-person movement;
- collisions;
- painting interaction;
- HTML information panel.

### Phase 5 — LLM curator

- structured output;
- validation retries;
- provider-neutral configuration;
- `--dry-run` inspection.

### Future — Live Notion source

- Notion API repository implementing the existing catalog interface;
- configurable property mapping;
- remote image download and caching;
- page-block review extraction.

## Acceptance criteria

The POC is complete when this flow works:

```bash
uv run museum create \
  --source notion-export \
  --path db \
  --century XIX \
  --curator deterministic \
  --request "Create an exhibition about nymphs as landscape, desire and agency" \
  --artworks 8
```

It must produce:

- a validated museum plan;
- a Blender `.blend` file;
- a preview image;
- a GLB file;
- metadata JSON;
- a web viewer where I can walk through the rooms, click a painting and read its review.

The generated route must contain the documented eight-work nymph selection in two rooms and end with *Las Oceánides* by Gustave Doré. A plan revision must preserve the original plan and emit a second version plus a readable diff.

## Working instructions for Codex

Before coding:

1. inspect the repository if it already exists;
2. write a concise implementation plan;
3. identify assumptions explicitly;
4. start with the smallest vertical slice;
5. do not ask unnecessary questions;
6. treat `db/` as read-only input and surface assumptions in the import report;
7. keep commits or logical changes small and coherent;
8. run tests and linters after meaningful changes;
9. update the README as the implementation evolves;
10. favor working code over speculative abstractions.

At the end:

- summarize the architecture;
- list generated files;
- show exact commands to run the local-export demo;
- report how many complete and eligible nineteenth-century artworks were imported;
- report tests and lint results;
- state clearly which parts require Blender to be installed locally;
- list known limitations.
