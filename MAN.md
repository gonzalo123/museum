# Virtual Museum

**PoC status: complete.** The accepted exhibition is LLM-curated revision `v0002`; live Notion integration is deliberately excluded.

This repository is a proof of concept for an AI-curated virtual museum of nineteenth-century mythological painting. The AI decides what exhibition to create, deterministic code constructs it in Blender, and Three.js provides the browser runtime.

The Python foundation, local export catalog, declarative [MuseumPlan contract](doc/spec/003-museum-plan.md), deterministic [nymph exhibition](doc/spec/004-nymph-exhibition.md), external [Blender vertical slice](doc/spec/005-blender-vertical-slice.md), [complete Blender museum](doc/spec/006-complete-blender-museum.md), static [Three.js museum viewer](doc/spec/007-threejs-viewer.md), immutable [plan revision history](doc/spec/008-plan-revisions.md), provider-neutral [LLM curator](doc/spec/009-llm-curator.md), [multi-exhibition platform](doc/spec/011-multi-exhibition-platform.md) and [AI discovery CLI](doc/spec/012-ai-exhibition-discovery-cli.md) are implemented.

## Requirements

- Python 3.13;
- [uv](https://docs.astral.sh/uv/);
- Make (optional convenience wrapper).
- Blender 4.5 or later, only for generating and inspecting 3D artifacts.
- Node.js 22.12 or later and npm, for the Three.js visitor application.

Blender is not required for import, planning, curation, exhibition discovery or `make check`. An LLM provider is required only for real `museum curate` and `museum exhibitions discover/refine` generations; dry-run and ordinary checks remain offline and credential-free. Notion credentials are not required. Node.js is required only for visitor development and the web portion of `make check`.

## Setup

```bash
uv sync --dev
uv run museum --help
uv run museum --version
uv run museum import --source notion-export --path db
uv run museum plan --catalog output/catalog.json
```

The import writes `output/catalog.json` and `output/import-report.json`; planning writes `output/museum-plan.v1.json`. The equivalent convenience commands are `make import` and `make plan`.

Validate the generated MuseumPlan against that catalog with:

```bash
make validate-plan
```

## Plan revision history

Initialize the immutable history for **Ninfas** from the accepted version-1 plan:

```bash
uv run museum revisions init \
  --history output/plans/nymphs \
  --history-id nymphs \
  --plan output/museum-plan.v1.json \
  --catalog output/catalog.json
```

Each candidate must retain MuseumPlan schema `1.0`, set `plan_version` to the next contiguous integer and contain a semantic change. Accept version 2 with:

```bash
uv run museum revisions add \
  --history output/plans/nymphs \
  --candidate proposals/museum-plan.v2.json \
  --catalog output/catalog.json \
  --message "Clarify the transition into the second room"
```

Inspect the verified history or render a deterministic semantic diff:

```bash
uv run museum revisions list --history output/plans/nymphs
uv run museum revisions diff --history output/plans/nymphs --from 1 --to 2
```

Accepted plans and their JSON/Markdown diffs are immutable and integrity-checked on every operation. A history pins the exact catalog bytes supplied at initialization; use a new history for a changed catalog. Acceptance validates the generic MuseumPlan contract and catalog-aware geometry but does not rebuild automatically. Valid revisions of the fixed two-room nymph corpus can be passed explicitly to `museum build` and then synchronized into the viewer.

## LLM curator

The first LLM vertical slice revises the accepted eight-work nymph exhibition. It may change narrative, room atmosphere, artwork placement and route, while deterministic policy preserves the selected works, room dimensions/topology, entrance and mandatory final artwork.

Inspect the exact local scope without installing an SDK, loading credentials, writing or using the network:

```bash
make curator-dry-run
```

For real generation, install the direct AWS SDK adapter. The defaults are the local `sandbox` AWS profile, `eu-central-1` and the EU Claude Sonnet 5 inference profile:

```bash
uv sync --extra llm

uv run --extra llm museum curate \
  --history output/plans/nymphs \
  --catalog output/catalog.json \
  --instruction "Intensifica el contraste entre deseo y agencia colectiva."
```

The remote provider receives the complete current MuseumPlan, the instruction and only these fields for the eight selected works: stable ID, title, author, century, styles, deities, mortals, museum, display aspect ratio and complete local review. It receives no images, paths, import diagnostics, other catalog records or files from `db/`.

A successful run writes an unaccepted aggregate below `output/proposals/nymphs/vNNNN/`:

```text
candidate-diff.json
candidate-diff.md
curation-report.json
museum-plan.json
```

The service validates strict JSON, fixed-corpus policy, catalog/geometry rules and a substantive semantic change, with at most three repair attempts. Review `candidate-diff.md`; only then accept explicitly with `museum revisions add`. Curation never writes history, runs Blender or rebuilds the viewer.

## Multi-exhibition authoring

The authoring registry at `exhibitions/index.json` can contain any number of independent `draft` or `published` exhibitions. Each definition references a validated MuseumPlan, a repository-owned cover and optional localization data. Build one registered exhibition with:

```bash
uv run museum exhibitions build \
  --slug ninfas \
  --catalog output/catalog.json
```

This writes the self-contained browser bundle to `output/exhibitions/<slug>/`. Validate every registered definition without Blender or network access with:

```bash
uv run museum exhibitions validate --catalog output/catalog.json
```

To research a new exhibition with Bedrock, first inspect the exact local scope without AWS calls or writes:

```bash
uv run museum exhibitions discover \
  --theme "Una exposición sobre la figura de Ariadna" \
  --dry-run
```

Generate and review a real proposal after installing the optional LLM dependency:

```bash
uv run --extra llm museum exhibitions discover \
  --theme "Una exposición sobre la figura de Ariadna"

uv run --extra llm museum exhibitions refine \
  --proposal output/proposals/exhibitions/ariadna/v0001 \
  --instruction "Da más agencia a Ariadna y reduce el peso de Teseo."
```

`discover` and `refine` create immutable, catalog-pinned alternatives without changing accepted state. Accept only the chosen iteration:

```bash
uv run museum exhibitions accept \
  --proposal output/proposals/exhibitions/ariadna/v0002
```

Acceptance creates the version-1 plan history, a repository-owned cover and a `draft` registry entry. It does not invoke Blender or publish. After editorial review, build the draft, change its registry status to `published`, and publish all verified bundles for the web application:

```bash
uv run museum exhibitions build --slug ariadna --catalog output/catalog.json
uv run museum exhibitions publish
```

The current MuseumPlan contract supports one or two rooms and one through 24 artworks per exhibition. See [spec 012](doc/spec/012-ai-exhibition-discovery-cli.md) for proposal integrity and Bedrock boundaries.

All runtime defaults live in `src/settings.py`. To override them locally, copy `.env.example` to `.env` and edit only the required entries. Precedence is CLI argument, process environment, `.env`, then the built-in default. AWS credentials remain in the selected AWS profile and must not be copied into `.env`.

## Blender vertical slice

Validate the complete Blender input boundary without installing or opening Blender:

```bash
make blender-slice-dry-run
```

The build command discovers `blender` on `PATH`; the Makefile also detects the standard macOS application path. Configure a different executable explicitly when needed:

```bash
export BLENDER_BIN=/Applications/Blender.app/Contents/MacOS/Blender
make blender-slice
```

The command drives Blender in background mode and writes:

```text
output/blender-slice/
├── blender-build-spec.json
├── build-report.json
├── museum.blend
├── museum.glb
├── preview.png
└── textures/
```

Run the explicit Blender-required integration gate with `make blender-integration`. It builds twice, reopens the `.blend` and inspects GLB metadata. Ordinary tests never invoke Blender.

## Complete Blender museum

Validate the complete two-room adapter without writing artifacts or invoking Blender:

```bash
make museum-dry-run
```

Build the complete exhibition from the accepted LLM-curated revision and catalog:

```bash
make museum
```

`MUSEUM_PLAN` defaults to `output/plans/nymphs/revisions/museum-plan.v0002.json`. To build a later accepted revision explicitly, use `make museum MUSEUM_PLAN=output/plans/nymphs/revisions/museum-plan.vNNNN.json`.

This compatibility command publishes `output/generated/` with the Blender source, browser-ready GLB, full accessible artwork content, exact staged plan, three previews, build spec, report and eight byte-preserved textures. The directory is rebuildable and is not an input to the multi-exhibition registry. New authoring should use `museum exhibitions build`. Run `make museum-integration` to build twice with Blender, reopen the `.blend`, inspect GLB semantics and verify deterministic content/build contracts. The accepted one-room slice under `output/blender-slice/` remains independent.

## Three.js visitor

Synchronize the accepted browser assets and start the local viewer:

```bash
make web-install
make web-assets
make web-dev
```

The viewer validates the report, content and GLB hashes before enabling entry. Browser assets under `web/public/generated/` are generated and ignored; rebuild them with `make web-assets` after running `make museum`.

Desktop controls use mouse look, `WASD`/arrows to walk, `E` or click to inspect, `[`/`]` for route navigation, `O` for the ordered artwork drawer, `R` to return to the entrance and `?` for help. Coarse-pointer devices receive a virtual joystick, drag-to-look and a contextual **Ver obra** button. When the active work is in the other room, the HUD explicitly guides the visitor through the doorway and passage. The ordered drawer and complete review dialogs remain keyboard accessible without navigating the 3D scene.

Build and inspect the deployable static application with:

```bash
make web-build
npm --prefix web run preview
```

Host the contents of `web/dist/` through HTTP at `/` or build with `VITE_BASE_PATH=/museum/` for a nested static path. `file://` is unsupported. The explicit `make web-e2e` gate runs Chromium against the real GLB in desktop, 360 × 640 touch and nested-base configurations.

## Quality checks

```bash
make check
```

The equivalent commands are:

```bash
uv run pytest
uv run ruff check .
uv run ruff format --check .
uv run mypy src tests
```

## Repository inputs and outputs

- `db/` is read-only source material exported from Notion.
- `doc/` contains the project vision, exhibition definition and implementation specs.
- `output/` is reserved for generated artifacts and is ignored by Git.
