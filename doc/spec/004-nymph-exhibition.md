# 004 — Nymph exhibition

Status: Done  
Depends on: 003  
Owns: deterministic generation of the first complete MuseumPlan for the documented nymph exhibition

## Outcome

The application generates `output/museum-plan.v1.json` for **Ninfas: cuerpo, paisaje y deseo** from the normalized local catalog. The plan contains exactly the documented eight nineteenth-century works in two connected rooms, preserves the curatorial route and ends with *Las Oceánides* by Gustave Doré.

Generation is offline, deterministic and inspectable. The resulting artifact passes every intrinsic and contextual rule from [spec 003](003-museum-plan.md) before it is written.

## Context

- The curatorial thesis and source records are documented in [the exhibition brief](../exhibitions/nymphs.md).
- The catalog contains all eight required records with one display image and a non-empty review.
- MuseumPlan schema `1.0`, topology, route and geometry rules belong to spec 003 and are reused without modification.
- This is the first deterministic curator. It proves the complete planning boundary before introducing an LLM.
- The exact blueprint below has been checked against the current `output/catalog.json` with `PlanValidator` and produces no errors.

## Curatorial constants

### Identity

Title:

> Ninfas: cuerpo, paisaje y deseo

Thesis:

> La pintura del siglo XIX convirtió a la ninfa antigua —espíritu local de un árbol, un manantial o el mar— en una imagen mutable con la que representar la continuidad entre cuerpo y paisaje, pero también el deseo, el peligro y la capacidad de actuar colectivamente.

Canonical request prompt:

> Crea una exposición sobre las ninfas como paisaje, deseo y agencia.

The CLI may preserve a caller-provided prompt instead of the canonical text, but prompt wording must not change the deterministic selection, layout or route.

### Selected artworks and route

| Route | Artwork | Artist | Stable ID | Room |
|---:|---|---|---|---|
| 1 | *Aretusa* | Benjamin West | `242071c1640a803bba34c7829e4cb2d7` | `bodies-of-nature` |
| 2 | *La dríade* | Evelyn De Morgan | `53be594f9baa45aeaed520524097bcd4` | `bodies-of-nature` |
| 3 | *Oceánide* | Annie Louisa Swynnerton | `34c071c1640a8075ae37fb25cf8e6c73` | `bodies-of-nature` |
| 4 | *Las Nereidas* | Joaquín Sorolla | `24a071c1640a809cbd72ef7b265147af` | `bodies-of-nature` |
| 5 | *Hylas y las ninfas* | John William Waterhouse | `f6a1f95c4a144aa893febcc1f365ef4f` | `desire-and-response` |
| 6 | *Ninfas y sátiro* | William-Adolphe Bouguereau | `15b071c1640a80babb88e94d9622e2fc` | `desire-and-response` |
| 7 | *Ninfa Abducida por un Fauno* | Alexandre Cabanel | `2eb071c1640a80b1acfcca4b11bd756b` | `desire-and-response` |
| 8 | *Las Oceánides* | Gustave Doré | `314071c1640a802e8db1eea183048bdc` | `desire-and-response` |

No other artwork ID may appear in the generated plan. *Las Oceánides* is both the request's `final_artwork_id` and the final `RouteStop`.

## Spatial blueprint

### Room 1 — El cuerpo de la naturaleza

```json
{
  "id": "bodies-of-nature",
  "title": "El cuerpo de la naturaleza",
  "dimensions": {"width": 11.0, "depth": 8.0, "height": 4.2},
  "atmosphere": {
    "mood": "open_daylight",
    "ambient_brightness": 0.75,
    "light_temperature": "neutral"
  }
}
```

Placements, listed in route order:

| Artwork | Wall | Position | Width | Centre height | Lighting | Focal |
|---|---|---:|---:|---:|---|---|
| *Aretusa* | north | 0.11 | 1.35 m | 1.55 m | soft | no |
| *La dríade* | north | 0.25 | 0.90 m | 1.55 m | standard | no |
| *Oceánide* | north | 0.43 | 1.65 m | 1.55 m | standard | no |
| *Las Nereidas* | north | 0.70 | 2.80 m | 1.55 m | focal | yes |

All labels are enabled. The increasing display width opens the sequence from individual embodiments of spring and tree toward the collective sea image. The east wall remains clear for the room connection.

### Room 2 — Deseo, captura y respuesta

```json
{
  "id": "desire-and-response",
  "title": "Deseo, captura y respuesta",
  "dimensions": {"width": 12.0, "depth": 8.0, "height": 4.2},
  "atmosphere": {
    "mood": "subdued",
    "ambient_brightness": 0.35,
    "light_temperature": "cool"
  }
}
```

Placements, listed in route order:

| Artwork | Wall | Position | Width | Centre height | Lighting | Focal |
|---|---|---:|---:|---:|---|---|
| *Hylas y las ninfas* | north | 0.15 | 2.30 m | 1.55 m | soft | no |
| *Ninfas y sátiro* | north | 0.33 | 1.30 m | 1.55 m | standard | no |
| *Ninfa Abducida por un Fauno* | north | 0.48 | 1.20 m | 1.55 m | standard | no |
| *Las Oceánides* | east | 0.50 | 2.50 m | 1.55 m | focal | yes |

All labels are enabled. The capture scenes remain part of a sequence rather than isolated decorative focal points. *Las Oceánides* occupies the final wall alone and restores light and collective agency at the end of the route.

### Connection

```json
{
  "id": "nature-to-desire",
  "from_endpoint": {
    "room_id": "bodies-of-nature",
    "wall": "east",
    "position": 0.5
  },
  "to_endpoint": {
    "room_id": "desire-and-response",
    "wall": "west",
    "position": 0.5
  },
  "doorway_width": 1.8
}
```

`bodies-of-nature` is the `entrance_room_id`. The visitor completes its four stops, crosses this connection once, completes the four stops in `desire-and-response` and never re-enters the first room.

## Functional requirements

### Curator interface

- `FR-001`: Define a `Curator` protocol with `create_plan(request, artworks) -> MuseumPlan`.
- `FR-002`: Implement `NymphExhibitionCurator` as the deterministic implementation used by this spec.
- `FR-003`: Accept only normalized `Artwork` records, never raw Markdown, CSV rows or Notion payloads.
- `FR-004`: Use stable IDs as the only selection identity; do not select or join by title.
- `FR-005`: Perform no network access and invoke no LLM or Blender process.
- `FR-006`: Keep exhibition constants in one curator-owned module rather than scattering IDs and positions through CLI or tests.

### Request handling

- `FR-007`: Create an `ExhibitionRequest` with century `XIX`, artwork count 8 and room count 2.
- `FR-008`: Set `final_artwork_id` to `314071c1640a802e8db1eea183048bdc`.
- `FR-009`: Use the canonical prompt when the caller supplies no prompt.
- `FR-010`: Preserve a non-empty caller prompt in the generated request without changing selection or geometry.
- `FR-011`: Reject a blank caller prompt after trimming.
- `FR-012`: Plan title and thesis must equal the curatorial constants in this spec.

### Deterministic plan generation

- `FR-013`: Generate MuseumPlan schema `1.0` and `plan_version` 1.
- `FR-014`: Generate exactly the rooms, atmospheres, placements, connection and route defined by the spatial blueprint.
- `FR-015`: Include every selected artwork exactly once in placements and exactly once in the route.
- `FR-016`: Include no copied author, title, review, image path or other catalog metadata in MuseumPlan.
- `FR-017`: Enable labels for all eight placements.
- `FR-018`: Mark only *Las Nereidas* and *Las Oceánides* as room focal points.
- `FR-019`: Use semantic lighting values only; emit no Blender light energy or color values.
- `FR-020`: Preserve placement list order for human readability even though route order remains authoritative.

### Catalog and plan validation

- `FR-021`: Resolve all eight IDs against the supplied artwork list before accepting generation.
- `FR-022`: Reject missing IDs, duplicate supplied IDs, non-`XIX` records, absent reviews and missing or ambiguous display images.
- `FR-023`: Report every invalid selected record deterministically rather than stopping after the first.
- `FR-024`: Validate the generated MuseumPlan intrinsically through Pydantic.
- `FR-025`: Validate the plan contextually with `PlanValidator` and the complete validated Catalog before writing.
- `FR-026`: Treat any contextual validation error as generation failure.

### Serialization

- `FR-027`: Default the output path to `output/museum-plan.v1.json`.
- `FR-028`: Serialize UTF-8 JSON with preserved non-ASCII characters, two-space indentation and a final newline.
- `FR-029`: Reuse atomic JSON writing from the catalog implementation.
- `FR-030`: Include no generation timestamp, absolute path or nondeterministic value.
- `FR-031`: Repeated generation with identical catalog and arguments must produce byte-identical output.
- `FR-032`: A failed generation must not create a partial plan or modify an existing valid plan.

## Interfaces

### CLI

```bash
uv run museum plan \
  --catalog output/catalog.json \
  --curator deterministic \
  --exhibition nymphs \
  --request "Crea una exposición sobre las ninfas como paisaje, deseo y agencia." \
  --output output/museum-plan.v1.json
```

Defaults:

- `--curator`: `deterministic`;
- `--exhibition`: `nymphs`;
- `--request`: the canonical request prompt;
- `--output`: `output/museum-plan.v1.json`.

Successful output:

```text
Planned "Ninfas: cuerpo, paisaje y deseo": 2 room(s), 8 artwork(s).
Plan: output/museum-plan.v1.json
```

Add `--dry-run` to construct and fully validate the plan without writing or replacing the output file:

```text
Valid dry run: "Ninfas: cuerpo, paisaje y deseo", 2 room(s), 8 artwork(s).
```

After generation, this command must succeed:

```bash
uv run museum validate-plan \
  --catalog output/catalog.json \
  --plan output/museum-plan.v1.json
```

### Python boundary

Suggested structure:

```text
src/virtual_museum/
├── curator/
│   ├── __init__.py
│   ├── interface.py
│   └── nymphs.py
└── planning/
    └── generate.py
```

The application service owns catalog validation, contextual plan validation and atomic persistence. The curator owns selection, narrative and blueprint construction. The CLI owns only argument parsing and user-facing output.

## Failure behaviour

- Invalid CLI choices use the standard `argparse` usage exit code.
- Catalog read, JSON or Pydantic failures exit `1` with a concise error on standard error.
- Invalid selected records exit `1`, list stable artwork IDs and reasons, and do not invoke plan serialization.
- Intrinsic or contextual plan failure exits `1` with deterministic validation codes/messages.
- Dry-run failure behaves like normal failure but never touches the output path.
- Generation failure leaves any previously valid `museum-plan.v1.json` byte-for-byte unchanged.
- Unexpected programming exceptions are not swallowed or reported as success.

## Acceptance criteria

- `AC-001`: `Curator` is a structural protocol and `NymphExhibitionCurator` satisfies it under mypy.
- `AC-002`: Generated plan schema is `1.0`, version is 1 and narrative constants match this spec.
- `AC-003`: Generated plan contains exactly the eight documented IDs and no other ID.
- `AC-004`: Placement room, wall, position, display width, centre height, lighting, labels and focal flags exactly match the spatial blueprint.
- `AC-005`: Generated connection exactly matches `nature-to-desire` and leaves its doorway walls free of artwork placements.
- `AC-006`: Route order matches the eight-row curatorial table and ends with *Las Oceánides*.
- `AC-007`: Plan request contains century `XIX`, counts 8/2 and the mandatory final ID.
- `AC-008`: Default and caller-provided request prompts are preserved as specified without changing the remaining plan.
- `AC-009`: All eight selected records exist, belong to `XIX`, have reviews and have exactly one display image.
- `AC-010`: Generated plan passes Pydantic and `PlanValidator` against `output/catalog.json`.
- `AC-011`: `museum validate-plan` accepts the generated artifact.
- `AC-012`: Repeated generation with identical inputs produces byte-identical JSON.
- `AC-013`: `--dry-run` writes nothing and does not replace an existing plan.
- `AC-014`: Missing, duplicated, wrong-century, review-less and image-less selected records fail with deterministic diagnostics and preserve any existing output.
- `AC-015`: The IDs in curator code, this spec and the exhibition brief remain equal as sets; tests detect drift.
- `AC-016`: MuseumPlan contains no copied catalog metadata or raw source paths.
- `AC-017`: Generation and dry-run do not modify `catalog.json` or any file under `db/`.
- `AC-018`: No generation path imports `bpy`, invokes Blender, calls a network service or requires credentials.
- `AC-019`: CLI success, dry-run and failure exit codes/output are covered.
- `AC-020`: pytest, Ruff, formatting and mypy pass through `make check`.

## Test cases

Use synthetic catalog builders plus one repository-data smoke test. Cover:

- protocol conformance under static typing;
- exact title, thesis, request, rooms, connection, placements and route;
- uniqueness and set equality of all eight stable IDs;
- focal flags only on *Las Nereidas* and *Las Oceánides*;
- default prompt and whitespace-trimmed caller prompt;
- blank prompt rejection;
- each selected ID missing individually and several missing together;
- duplicated selected record in supplied artwork input;
- wrong century, empty review, zero display images and two selected display images;
- deterministic diagnostic ordering by artwork ID and reason;
- intrinsic/contextual validation before serialization;
- repeated-output byte stability;
- preservation of an existing output after failure;
- dry-run with absent and existing output paths;
- CLI success, dry-run, catalog failure and selected-record failure;
- generated artifact accepted by the existing `validate-plan` command;
- repository smoke test comparing IDs with the exhibition brief and validating against the generated catalog;
- aggregate source hash unchanged across generation.

## Out of scope

- General deterministic selection rules for arbitrary themes;
- alternate nymph selections or user-editable layouts;
- LLM curation, prompt retries or semantic search;
- plan revisions, diffs or `plan_version > 1`;
- Blender invocation or image copying;
- benches, furniture or 3D wall labels;
- preview rendering, GLB export or web metadata;
- live Notion access.

## Open questions

None.

## Implementation evidence

Completed on 2026-07-16 against the generated local catalog.

- structural `Curator` protocol and deterministic `NymphExhibitionCurator` implemented;
- the exact two-room blueprint, eight stable IDs, connection and visitor route are generated from normalized `Artwork` records;
- missing, duplicated, wrong-century, review-less and display-image-invalid selections produce complete, stably sorted diagnostics;
- `museum plan`, canonical and caller prompts, `--dry-run`, default output and atomic persistence implemented;
- generated `output/museum-plan.v1.json` passes both Pydantic and `museum validate-plan` against `output/catalog.json`;
- two identical real-catalog runs produced byte-identical JSON with SHA-256 `bde770e017fafc79f0962b02939a7963356bfdb42552be861ebd5b5f78e49688`;
- generation and dry-run preserved the aggregate `db/` hash and `output/catalog.json` byte-for-byte;
- no Blender, network or subprocess dependency is imported by the curator or generation service;
- pytest: 104 passed;
- Ruff lint and format check: passed;
- mypy strict check: passed;
- `make check`: passed.
