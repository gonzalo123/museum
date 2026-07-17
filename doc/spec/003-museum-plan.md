# 003 — Museum plan

Status: Done  
Depends on: 002  
Owns: the versioned declarative MuseumPlan contract and deterministic validation against a catalog

## Outcome

The application can load a strict, versioned museum plan, validate its internal structure and verify it against `catalog.json`. A valid plan describes rectangular rooms, connections, artwork placement, atmosphere and one complete visitor route without containing Blender API concepts or executable code.

This spec validates plans; it does not curate or generate them. Spec 004 will use this contract to create the first deterministic nymph exhibition.

## Context

- The catalog from [spec 002](002-local-export-catalog.md) is the source of artwork identity, century, display image and aspect ratio.
- The [nymph exhibition](../exhibitions/nymphs.md) requires eight works, two connected rooms and one mandatory final artwork.
- AI decides what exhibition to create; deterministic code decides whether the proposed plan is coherent and physically buildable.
- Blender will run in a separate process. MuseumPlan must remain independent of `bpy`, mesh topology, world coordinates, energy units and material node graphs.
- Version 1 supports one floor, one or two rectangular rooms and wall-mounted paintings only.

## Design principles

- Store artwork IDs, not copied artwork metadata. Join against the catalog at validation and build time.
- Express curatorial intent semantically. For example, use `focal` lighting rather than Blender-specific light energy.
- Keep route order explicit rather than inferring it from wall order or object coordinates.
- Reject unknown JSON fields so schema drift and LLM inventions are visible.
- Separate intrinsic Pydantic validation from checks that require the external catalog.
- Fail before Blender when layout arithmetic can prove that a scene would be invalid.

## Functional requirements

### Plan loading and schema

- `FR-001`: Define all plan contracts as Pydantic v2 models with `extra="forbid"`.
- `FR-002`: Use schema version `1.0` and reject unsupported schema versions.
- `FR-003`: Require UTF-8 JSON input.
- `FR-004`: Require `plan_version >= 1`; initial plans use version `1`.
- `FR-005`: Require non-empty exhibition title, curatorial thesis and original request prompt.
- `FR-006`: Use stable slug identifiers matching `^[a-z][a-z0-9-]{0,62}$` for rooms and connections.
- `FR-007`: Do not serialize timestamps or machine-specific absolute paths in MuseumPlan.

### Exhibition request

- `FR-008`: Embed the normalized `ExhibitionRequest` that the plan claims to satisfy.
- `FR-009`: Version 1 accepts one or two rooms and between one and 24 artworks.
- `FR-010`: Default the requested eligible century to `XIX`.
- `FR-011`: Allow required artwork IDs, excluded artwork IDs and an optional mandatory final artwork ID.
- `FR-012`: Required and excluded sets must be disjoint. A mandatory final artwork is implicitly required.
- `FR-013`: The number of rooms and placed artworks must equal the counts declared by the request.

### Rooms and atmosphere

- `FR-014`: Support rectangular rooms with width, depth and height expressed in metres.
- `FR-015`: Room width and depth must each be between 6 and 30 metres; height must be between 3 and 8 metres.
- `FR-016`: Support semantic atmosphere moods `open_daylight`, `neutral`, `subdued` and `dramatic`.
- `FR-017`: Atmosphere contains normalized ambient brightness from 0 through 1 and a light-temperature intent of `cool`, `neutral` or `warm`.
- `FR-018`: Require one unique room ID per plan and an explicit `entrance_room_id`.
- `FR-019`: Version 1 requires at least one artwork placement in every room.

### Artwork placement

- `FR-020`: Place an artwork on one of `north`, `east`, `south` or `west`.
- `FR-021`: Express horizontal position as a normalized wall coordinate from 0 through 1, measured from the wall's deterministic local origin.
- `FR-022`: Express display width in metres from 0.4 through 4.0.
- `FR-023`: Express artwork centre height in metres from 1.0 through 2.2; default to 1.55.
- `FR-024`: Express lighting intent as `soft`, `standard` or `focal`.
- `FR-025`: Support `show_label` and `focal_point` booleans without defining their Blender implementation.
- `FR-026`: An artwork ID may be placed at most once in the complete plan.
- `FR-027`: Placement list order has no route meaning. The explicit route is authoritative.

### Room connections

- `FR-028`: Represent a connection as two doorway endpoints plus one doorway width.
- `FR-029`: Each endpoint contains a room ID, wall and normalized wall position.
- `FR-030`: Doorway width must be between 1.0 and 3.0 metres.
- `FR-031`: A connection cannot link a room to itself.
- `FR-032`: Connection IDs and unordered room pairs must be unique.
- `FR-033`: Every room must be reachable from `entrance_room_id` through the undirected connection graph.
- `FR-034`: A one-room plan has no connections. A two-room plan has exactly one connection in version 1.

### Visitor route

- `FR-035`: Represent the visitor route as an ordered list of `{room_id, artwork_id}` stops.
- `FR-036`: The route must contain every placed artwork exactly once and contain no unplaced artwork.
- `FR-037`: The first route stop must belong to `entrance_room_id`.
- `FR-038`: A transition between different consecutive room IDs is valid only when those rooms have an explicit connection.
- `FR-039`: Once the route leaves a room it must not re-enter it in version 1.
- `FR-040`: The route's final artwork must match `request.final_artwork_id` when one is specified.
- `FR-041`: Every required artwork must be placed and routed; no excluded artwork may be placed or routed.

### Catalog validation

- `FR-042`: Resolve every placement ID against the validated catalog.
- `FR-043`: Every selected artwork must match the request century after normalization.
- `FR-044`: Every selected artwork must have exactly one selected display image with positive dimensions and aspect ratio.
- `FR-045`: Catalog validation returns all discovered problems in one deterministic report rather than stopping at the first problem.

### Deterministic geometry preflight

- `FR-046`: Interpret north/south wall length as room width and east/west wall length as room depth.
- `FR-047`: Convert normalized wall position to a centre coordinate using `position * wall_length`.
- `FR-048`: Treat each painting's horizontal interval as its centre coordinate plus or minus half its display width.
- `FR-049`: Require at least 0.50 metres from each painting edge to the nearest room corner.
- `FR-050`: Require at least 0.35 metres between painting edges on the same wall.
- `FR-051`: Calculate display height as `display_width / display_image.aspect_ratio`.
- `FR-052`: Require at least 0.25 metres between the displayed image and the floor and at least 0.50 metres between it and the ceiling.
- `FR-053`: Treat each doorway interval as its endpoint coordinate plus or minus half its width.
- `FR-054`: Require at least 0.50 metres between painting and doorway edges on the same wall.
- `FR-055`: Require at least 0.50 metres between a doorway edge and either room corner.
- `FR-056`: Geometry checks use a numerical tolerance of `1e-6` metres at equality boundaries.
- `FR-057`: Geometry preflight validates intent only. Exact wall thickness, frames, corridors and world-space room placement belong to Blender specs.

## Data contracts

All models inherit the strict contract configuration introduced by the catalog implementation.

### ExhibitionRequest

```json
{
  "prompt": "Create an exhibition about nymphs as landscape, desire and agency.",
  "century": "XIX",
  "artwork_count": 8,
  "room_count": 2,
  "required_artwork_ids": [],
  "excluded_artwork_ids": [],
  "final_artwork_id": "314071c1640a802e8db1eea183048bdc"
}
```

Artwork ID fields use exactly 32 lowercase hexadecimal characters. List defaults use factories and must not contain duplicates.

### RoomDimensions

```json
{
  "width": 11.0,
  "depth": 8.0,
  "height": 4.2
}
```

### AtmosphereIntent

```json
{
  "mood": "open_daylight",
  "ambient_brightness": 0.75,
  "light_temperature": "neutral"
}
```

These values are semantic and normalized. Blender later owns the mapping to concrete lights and materials.

### ArtworkPlacement

```json
{
  "artwork_id": "242071c1640a803bba34c7829e4cb2d7",
  "wall": "north",
  "position": 0.25,
  "display_width": 1.35,
  "center_height": 1.55,
  "lighting": "standard",
  "show_label": true,
  "focal_point": false
}
```

### RoomPlan

```json
{
  "id": "bodies-of-nature",
  "title": "Bodies of nature",
  "dimensions": {
    "width": 11.0,
    "depth": 8.0,
    "height": 4.2
  },
  "atmosphere": {
    "mood": "open_daylight",
    "ambient_brightness": 0.75,
    "light_temperature": "neutral"
  },
  "artworks": []
}
```

### DoorwayEndpoint and RoomConnection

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

`from_endpoint` and `to_endpoint` describe topology and local doorway intent. They do not prescribe world-space coordinates or require rooms to share a mesh wall.

### RouteStop

```json
{
  "room_id": "bodies-of-nature",
  "artwork_id": "242071c1640a803bba34c7829e4cb2d7"
}
```

### MuseumPlan

```json
{
  "schema_version": "1.0",
  "plan_version": 1,
  "title": "Nymphs: Body, Landscape and Desire",
  "thesis": "A route from nature embodied to desire, capture and collective response.",
  "request": {},
  "entrance_room_id": "bodies-of-nature",
  "rooms": [],
  "connections": [],
  "route": []
}
```

The abbreviated empty objects and arrays above show top-level shape only; a valid artifact must satisfy every nested contract and count invariant.

## Validation layers

### Intrinsic Pydantic validation

Model construction owns checks that require only MuseumPlan:

- field types, enums, bounds and ID formats;
- unique room, connection, placement and route identities;
- request count and inclusion/exclusion constraints;
- connection topology and reachability;
- route completeness, ordering and transitions.

### Contextual PlanValidator

`PlanValidator` receives a validated `MuseumPlan` and `Catalog`. It owns:

- artwork existence and century checks;
- display-image availability;
- aspect-ratio-dependent height checks;
- painting/corner, painting/painting, doorway/corner and painting/doorway spacing.

Return a `PlanValidationReport` with:

```json
{
  "valid": false,
  "errors": [
    {
      "code": "PAINTING_OVERLAP",
      "message": "...",
      "room_id": "bodies-of-nature",
      "artwork_id": "..."
    }
  ]
}
```

Errors must be sorted by room ID, artwork ID, code and message. Do not include warnings in version 1: every reported contextual issue makes the plan invalid.

## Error codes

| Code | Meaning |
|---|---|
| `PLAN_SCHEMA_ERROR` | JSON cannot be decoded or validated as MuseumPlan. |
| `UNKNOWN_ARTWORK` | Placement references an ID absent from the catalog. |
| `WRONG_CENTURY` | Artwork does not match the request century. |
| `MISSING_DISPLAY_IMAGE` | Artwork has no unambiguous selected display image. |
| `PAINTING_CORNER_CLEARANCE` | Painting is too close to a wall corner. |
| `PAINTING_OVERLAP` | Paintings on the same wall overlap or lack minimum spacing. |
| `PAINTING_HEIGHT_CLEARANCE` | Calculated image height violates floor or ceiling clearance. |
| `DOOR_CORNER_CLEARANCE` | Doorway is too close to a room corner. |
| `PAINTING_DOOR_CLEARANCE` | Painting is too close to a doorway. |

Intrinsic invariant failures use Pydantic locations and messages under the umbrella `PLAN_SCHEMA_ERROR`; they do not need duplicate contextual codes.

## Interfaces

### CLI

```bash
uv run museum validate-plan \
  --catalog output/catalog.json \
  --plan doc/museum-plan.example.json
```

Successful output:

```text
Valid museum plan: 2 room(s), 8 artwork(s), 8 route stop(s).
```

Failure output goes to standard error, starts with `Invalid museum plan:` and lists deterministic code/message lines.

Exit codes:

- `0`: schema and contextual validation pass;
- `1`: file read, JSON, schema, catalog or contextual validation fails;
- standard `argparse` usage code: invalid CLI syntax.

The command is read-only. It must not rewrite the input plan or catalog and must not invoke Blender.

### Python boundary

Keep `planning/models.py` independent from catalog repository implementation where practical. `planning/validation.py` may depend on `Catalog` and returns a validated report rather than raising for expected contextual errors.

Suggested structure:

```text
src/virtual_museum/planning/
├── __init__.py
├── models.py
└── validation.py
```

## Failure behaviour

- JSON decoding and Pydantic schema failures produce `PLAN_SCHEMA_ERROR` and exit `1`.
- Missing or invalid catalog input exits `1` without partially validating the plan.
- Contextual validation collects all safely discoverable errors before returning.
- Unexpected programming exceptions are not converted into successful results or silently ignored.
- Validation creates no generated application artifact and leaves both input files unchanged.

## Acceptance criteria

- `AC-001`: All models reject unknown fields and unsupported schema versions.
- `AC-002`: MuseumPlan JSON round-trips through Pydantic without losing information.
- `AC-003`: A valid one-room plan with one catalog artwork passes intrinsic and contextual validation.
- `AC-004`: A valid two-room plan has one connection, a connected graph and a route that crosses that connection once.
- `AC-005`: Duplicate room IDs, placements, connection IDs, room pairs and route stops are rejected.
- `AC-006`: Unknown rooms in entrance, connections or route are rejected.
- `AC-007`: Missing, repeated, unplaced or wrongly ordered route artworks are rejected.
- `AC-008`: Request room/artwork counts, required IDs, excluded IDs and mandatory final artwork are enforced.
- `AC-009`: Unknown catalog artwork, wrong century and missing display image produce the documented contextual codes.
- `AC-010`: Painting/corner, painting/painting, painting/door and door/corner spacing boundaries are tested immediately below, exactly at and immediately above their minimum values.
- `AC-011`: Display height is derived from the catalog image aspect ratio and checked against floor and ceiling clearance.
- `AC-012`: Validation errors are complete and deterministically sorted.
- `AC-013`: `museum validate-plan` returns the documented output and exit codes for valid, schema-invalid and context-invalid plans.
- `AC-014`: `doc/museum-plan.example.json` validates against `output/catalog.json` when the local catalog is available.
- `AC-015`: The model can represent two 4.2-metre-high rooms, all eight nymph artwork IDs, their documented display widths and *Las Oceánides* as the final route stop. Spec 004 still owns the final curatorial arrangement.
- `AC-016`: Validation does not modify plan, catalog or `db/` files and does not import or execute `bpy`.
- `AC-017`: pytest, Ruff, formatting and mypy pass through `make check`.

## Test cases

Use small synthetic Catalog and MuseumPlan builders. Cover:

- minimum and maximum allowed room dimensions;
- malformed slugs, IDs, enums and unknown fields;
- mutable-list isolation across model instances;
- one-room plans with no connection;
- two-room connected and disconnected plans;
- duplicate and self-referential connections;
- routes that skip, duplicate or invent placements;
- routes that jump between unconnected rooms or re-enter a room;
- request count mismatch, missing required ID, included excluded ID and wrong final artwork;
- missing catalog ID, century mismatch and zero/multiple display-image selections;
- horizontal intervals on all four wall orientations;
- exact corner, inter-painting and doorway clearance boundaries with `1e-6` tolerance;
- very tall portrait imagery that violates vertical clearance;
- deterministic multi-error ordering;
- CLI success and both schema/context failure modes;
- a repository-data smoke test for the example plan and eight nymph IDs, skipped when local artifacts are unavailable.

## Out of scope

- Selecting artworks or writing a curatorial thesis;
- generating the nymph MuseumPlan;
- plan revision, diffs and version-history policy beyond `plan_version`;
- Blender invocation, world-space room coordinates, wall thickness or mesh creation;
- corridors, multiple floors, curved rooms or non-wall-mounted works;
- benches, furniture and minimaps;
- collision meshes and visitor physics;
- LLM prompts or validation retries;
- web metadata generation.

## Open questions

None.

## Implementation evidence

Completed on 2026-07-16 against the generated local catalog.

- strict Pydantic MuseumPlan contracts implemented with schema version `1.0`;
- intrinsic request, identity, topology, count and route validation implemented;
- contextual catalog, aspect-ratio and deterministic geometry validation implemented;
- `museum validate-plan` and `make validate-plan` implemented;
- `doc/museum-plan.example.json` validates against `output/catalog.json`;
- the contract represents both 4.2-metre rooms, all eight documented nymph IDs and *Las Oceánides* as the final route stop;
- exact-below, exact-at and exact-above boundary tests cover painting/corner, painting/painting, painting/door, door/corner, floor and ceiling clearance;
- schema, context and CLI failure modes covered;
- input hashes for `db/`, `output/catalog.json` and the example plan remained unchanged across final validation;
- no `bpy` imports found under `src/`;
- pytest: 86 passed;
- Ruff lint and format check: passed;
- mypy strict check: passed;
- `make check`: passed.
