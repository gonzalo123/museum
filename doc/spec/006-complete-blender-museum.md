# 006 — Complete Blender museum

Status: Done  
Depends on: 004, 005  
Owns: deterministic construction and export of the complete two-room, eight-artwork nymph museum

## Outcome

The application drives Blender in background mode to build the complete exhibition **Ninfas: cuerpo, paisaje y deseo** from `museum-plan.v1.json` and `catalog.json`. The resulting scene contains both rooms, all eight paintings in curatorial route order, a physically open doorway and connecting corridor, differentiated room atmosphere, stable interactive identities and a visitor spawn.

One command publishes an inspectable `museum.blend`, browser-ready `museum.glb`, three preview renders, a strict build report and `museum-content.json` containing the complete accessible artwork content required by spec 007. Blender remains the authoring application; Three.js will consume rather than reconstruct its geometry.

## Context

- [Spec 004](004-nymph-exhibition.md) owns the title, thesis, selection, room intent, placements, connection and route. This spec must translate that complete validated plan without introducing another curatorial arrangement.
- [Spec 005](005-blender-vertical-slice.md) proves the host/Blender JSON boundary, texture staging, subprocess execution, materials, frames, lights, preview rendering, GLB export, report validation and rollback publication. Preserve those behaviours and commands.
- Blender 4.5 or later is supported; Blender 5.2 LTS is the locally tested acceptance runtime.
- The application process remains Python 3.13 with Pydantic. `bpy` and `mathutils` remain isolated below `scripts/`.
- Generated artifacts remain under ignored `output/`. No exported image is added to source control or granted redistribution rights by this build.
- Version 1 remains a single-floor museum of axis-aligned rectangular rooms. The complete adapter need not generalize beyond the validated MuseumPlan envelope from spec 003.

## Fixed world layout

Use a right-handed, Z-up coordinate system in metres. Both room floors have their top surface at `z = 0` and their local Y axes align.

| Element | Interior dimensions | World origin | Interior extent |
|---|---|---|---|
| `bodies-of-nature` | 11 × 8 × 4.2 m | `(0.0, 0.0, 0.0)` | X `[-5.5, 5.5]`, Y `[-4, 4]` |
| corridor | 2 × 1.8 × 2.4 m | `(6.5, 0.0, 0.0)` | X `[5.5, 7.5]`, Y `[-0.9, 0.9]` |
| `desire-and-response` | 12 × 8 × 4.2 m | `(13.5, 0.0, 0.0)` | X `[7.5, 19.5]`, Y `[-4, 4]` |

The second-room X origin is derived as:

```text
room_1.width / 2 + corridor_length + room_2.width / 2
= 5.5 + 2.0 + 6.0
= 13.5
```

Do not serialize `13.5` as an independent curatorial value: the complete build adapter derives it from room dimensions and its fixed 2 m corridor policy.

### Doorway and corridor

Connection `nature-to-desire` joins room 1 east position `0.5` to room 2 west position `0.5`, so both doorway centres are at world `y = 0`. Use the plan's exact 1.8 m doorway width and an adapter-owned doorway height of 2.4 m.

Each connected room wall is constructed from three non-overlapping boxes:

- one segment before the doorway interval;
- one segment after it;
- one lintel above the opening, from `z = 2.4` to the room ceiling.

The corridor joins the two interior wall surfaces and contains:

- one floor with top at `z = 0`;
- north and south side walls outside the clear 1.8 m passage;
- one ceiling with underside at `z = 2.4`;
- no threshold, central post or invisible collision object blocking the passage.

Wall and corridor shell thickness is 0.20 m; floor and corridor-ceiling thickness is 0.10 m. Door geometry must retain a clear navigable prism of 1.8 × 2.4 m across the full two-metre connection.

## Functional requirements

### Complete host preparation

- `FR-001`: Load the complete plan and catalog as strict Pydantic contracts and run `PlanValidator` before deriving build input.
- `FR-002`: Require plan schema `1.0`, plan version 1 through 9999, non-empty title/thesis, exactly two rooms, one connection, eight placements and eight route stops.
- `FR-003`: Require room IDs, connection ID, entrance room, final artwork and the exact eight-work corpus from spec 004; accept its route order and room assignment from any valid revision and join only by stable ID.
- `FR-004`: Carry every room dimension, atmosphere, placement and connection endpoint from the source plan rather than duplicating those values as adapter constants.
- `FR-005`: Resolve exactly one display image, non-empty title, non-empty author and non-empty review for every selected catalog record.
- `FR-006`: Reuse spec 005 path-containment, Pillow dimension/aspect-ratio and byte-hash validation for all eight source images.
- `FR-007`: Copy images byte-for-byte into staging as `textures/artwork_<artwork_id><lowercase-extension>`, in route order, without modifying `db/`.
- `FR-008`: Copy the exact validated source plan bytes into staging as `museum-plan.v1.json`.
- `FR-009`: Generate a strict, deterministic `complete-museum-build-spec.json` containing resolved room origins, connection shell, paintings in route order, render instructions and source hashes.
- `FR-010`: Keep the complete build contract separate from the fixed two-painting `BlenderBuildSpec` from spec 005 so `build-slice` remains backward-compatible.
- `FR-011`: Include SHA-256 values for the exact plan, catalog, staged plan copy and every staged texture; include no timestamp or absolute serialized path.
- `FR-012`: Perform complete preflight without writes or Blender invocation when `--dry-run` is supplied.

### Room and connection construction

- `FR-013`: Reset Blender, use metres at unit scale 1.0 and create the two room collections in source plan order:
  - `VM_ROOM_bodies-of-nature`;
  - `VM_ROOM_desire-and-response`.
- `FR-014`: Create one floor and four semantic walls per room, using 0.20 m wall thickness and 0.10 m floor thickness while preserving exact interior dimensions.
- `FR-015`: Split only the connected east/west walls around the plan doorway. The remaining six walls stay uninterrupted.
- `FR-016`: Name uninterrupted wall objects `VM_ARCH_<room_id>_wall_<wall>` and connected pieces `VM_ARCH_<room_id>_wall_<wall>_{before,after,lintel}`.
- `FR-017`: Create collection `VM_CONNECTION_nature-to-desire` with stable objects `VM_CORRIDOR_floor`, `VM_CORRIDOR_wall_north`, `VM_CORRIDOR_wall_south` and `VM_CORRIDOR_ceiling`.
- `FR-018`: Set `collider=true`, `structure_kind` and relevant `room_id` or `connection_id` custom properties on every floor, wall and corridor shell object for spec 007.
- `FR-019`: Derive room 2 origin and every corridor coordinate deterministically from room widths, doorway endpoints and the fixed corridor length; reject endpoint pairs that cannot be aligned by this version's axis-aligned policy.
- `FR-020`: Create no ceiling over either room. Only the corridor has a ceiling.

### Complete artwork translation

- `FR-021`: Translate all eight placements in plan room-list and placement-list order while preserving the explicit route separately.
- `FR-022`: Reuse the spec 005 left-to-right wall convention locally, then add the owning room's world origin.
- `FR-023`: Offset painting faces exactly 0.04 m inward from the interior wall surface and orient their front normal into the room on north, east, south and west walls.
- `FR-024`: Calculate each display height from catalog aspect ratio and use the plan display width and centre height without cropping or stretching.
- `FR-025`: Add one separate 0.03 m-border, 0.06 m-depth frame per painting. Frames may reduce the plan's 0.35 m painting gap but must never overlap one another, a corner or a doorway.
- `FR-026`: Preserve the spec 005 painting material, packed sRGB texture, frame material and stable names `artwork_<id>` and `frame_<id>`.
- `FR-027`: Set `artwork_id`, `title`, `author`, `room_id`, `route_order`, `interactive=true` and `focal_point` custom properties on every painting object.
- `FR-028`: Add `label_anchor_<id>` for every placement with `show_label=true`; each anchor carries `artwork_id`, `room_id` and `route_order`.
- `FR-029`: Add one empty `route_stop_<two-digit-order>_<id>` at visitor eye-path distance 1.5 m inward from each painting, clamped inside its room. It carries the same stable identity and route order.
- `FR-030`: Mark only *Las Nereidas* and *Las Oceánides* as focal paintings, and require *Las Oceánides* to remain the final route stop on room 2's east wall.

### Lighting, materials and visitor cameras

- `FR-031`: Keep global world strength at 0.03 and express room atmosphere through one exportable POINT fill per room named `fill_<room_id>`. AREA lights are not used because glTF's `KHR_lights_punctual` extension cannot represent them.
- `FR-032`: Map POINT fill energy as `40 + 160 * ambient_brightness`, place it 0.35 m below room height, use shadow-soft size `0.30 * min(room_width, room_depth)` and reuse spec 005's fixed cool/neutral/warm RGB mapping.
- `FR-033`: Reuse spec 005 SPOT mapping for every painting: soft 450 W/0.90 rad, standard 650 W/0.75 rad and focal 900 W/0.65 rad, blend 0.35.
- `FR-034`: Use a light off-white wall material for `open_daylight` and a cooler, moderately darker neutral wall material for `subdued`; both remain non-metallic and rough. Floors and frames reuse spec 005 materials.
- `FR-035`: Create `visitor_spawn` at eye height 1.65 m inside the entrance room, aimed toward the first route work, and export `camera_visitor_spawn` at the same transform.
- `FR-036`: Render three 960 × 540 EEVEE/AgX previews with complete frames inside view:
  - `preview.png`: all four room 1 paintings;
  - `preview-room2.png`: the three north-wall room 2 paintings and visible spatial context toward the east wall;
  - `preview-final.png`: *Las Oceánides* on its final east wall.
- `FR-037`: Preview-only cameras use stable names during rendering but are removed before GLB export; only `camera_visitor_spawn` is exported.
- `FR-038`: Do not require visual-AI review or pixel-identical renders across platforms.

### Accessible museum content

- `FR-039`: Generate strict UTF-8 `museum-content.json` in the host process from the validated plan/catalog join before invoking Blender.
- `FR-040`: Preserve exhibition title, thesis, schema/plan version, entrance room, room titles, connection ID and complete ordered route.
- `FR-041`: Include every selected artwork exactly once in route order with:
  - stable ID and `object_name`;
  - route order and room ID;
  - title, author, century, styles, deities, mortals and museum;
  - full `review_markdown` without truncation or HTML conversion;
  - staged display-image path, dimensions, aspect ratio and mean luminance.
- `FR-042`: Exclude `source_page`, `source_metadata`, original `db/` path, created time and absolute machine paths from public content.
- `FR-043`: Use only relative POSIX paths below `textures/`; the image referenced by each content entry must be the same staged bytes used in Blender.
- `FR-044`: Serialize content deterministically with non-ASCII characters preserved, two-space indentation and a final newline.
- `FR-045`: Include content and staged-plan SHA-256 values in the complete build report and validate them again after Blender exits.

### Export and publication

- `FR-046`: Pack all eight textures before saving `museum.blend`.
- `FR-047`: Export binary glTF 2 as `museum.glb` with embedded images, PBR materials, the visitor camera, punctual lights and custom extras.
- `FR-048`: Export no hidden preview camera, temporary target or construction helper into GLB unless it has an explicit web-runtime purpose.
- `FR-049`: Write a strict `complete-build-report.json` only after scene validation, save, previews and GLB export all succeed.
- `FR-050`: Reuse spec 005 executable precedence, `shell=False`, version probe, 300-second default timeout and bounded subprocess diagnostics.
- `FR-051`: Build in a sibling temporary directory and publish only after host validation of every artifact, texture, plan copy and report hash.
- `FR-052`: Replace an existing `output/generated/` with backup-and-rollback semantics; every expected failure preserves the previously accepted directory byte-for-byte.
- `FR-053`: Repeated builds from equal input must produce equal build spec, content JSON and semantic scene report. Blender binaries and preview bytes need not be equal.

## Data contracts

All host contracts use Pydantic v2 with `extra="forbid"` and schema version `1.0`.

### CompleteMuseumBuildSpec

Top-level shape:

```json
{
  "schema_version": "1.0",
  "build_kind": "complete_nymph_museum",
  "source": {
    "plan_schema_version": "1.0",
    "plan_version": 1,
    "plan_sha256": "<64 lowercase hex>",
    "catalog_sha256": "<64 lowercase hex>"
  },
  "rooms": [],
  "connections": [],
  "paintings": [],
  "route": [],
  "previews": [],
  "render": {
    "width": 960,
    "height": 540,
    "engine": "EEVEE",
    "samples": 64,
    "view_transform": "AgX"
  }
}
```

Invariants:

- rooms are ordered `bodies-of-nature`, `desire-and-response`;
- connection list contains only `nature-to-desire`;
- paintings and route contain the eight stable IDs exactly once;
- route order is the spec 004 order and ends in `314071c1640a802e8db1eea183048bdc`;
- every painting contains catalog metadata required for Blender extras, staged texture identity, local placement intent, calculated display height and resolved room origin;
- every connection contains both source endpoints plus derived world corridor/door shell values;
- no build field accepts executable text, arbitrary `bpy` property names or absolute paths.

### MuseumContent

```json
{
  "schema_version": "1.0",
  "plan_version": 1,
  "title": "Ninfas: cuerpo, paisaje y deseo",
  "thesis": "<complete Spanish thesis>",
  "entrance_room_id": "bodies-of-nature",
  "rooms": [
    {"id": "bodies-of-nature", "title": "El cuerpo de la naturaleza"},
    {"id": "desire-and-response", "title": "Deseo, captura y respuesta"}
  ],
  "connection_id": "nature-to-desire",
  "route": [],
  "artworks": []
}
```

One artwork entry:

```json
{
  "id": "242071c1640a803bba34c7829e4cb2d7",
  "object_name": "artwork_242071c1640a803bba34c7829e4cb2d7",
  "route_order": 1,
  "room_id": "bodies-of-nature",
  "title": "Aretusa",
  "author": "Benjamin West",
  "century": "XIX",
  "styles": ["Neoclasicismo", "Romanticismo"],
  "deities": ["Aretusa"],
  "mortals": [],
  "museum": "<catalog value or null>",
  "review_markdown": "<complete review>",
  "display_image": {
    "path": "textures/artwork_242071c1640a803bba34c7829e4cb2d7.png",
    "width": 618,
    "height": 859,
    "aspect_ratio": 0.7194,
    "mean_luminance": 71.9774
  }
}
```

The route contains `{order, room_id, artwork_id, object_name}` entries. `artworks` uses the same order, so the viewer may build navigation without relying on object traversal order.

### CompleteBuildReport

Required semantic counts:

```json
{
  "schema_version": "1.0",
  "status": "success",
  "blender_version": "5.2.0",
  "room_count": 2,
  "connection_count": 1,
  "artwork_ids": ["<eight IDs in route order>"],
  "object_counts": {
    "room_collections": 2,
    "room_floors": 2,
    "wall_segments": 12,
    "corridor_segments": 4,
    "paintings": 8,
    "frames": 8,
    "label_anchors": 8,
    "route_stops": 8,
    "painting_lights": 8,
    "room_fills": 2,
    "visitor_spawns": 1,
    "exported_cameras": 1
  },
  "source_hashes": {},
  "semantic_scene_sha256": "<64 lowercase hex>",
  "artifacts": [],
  "warnings": [],
  "errors": []
}
```

`source_hashes` includes plan, catalog, build spec, content and staged plan copy. `semantic_scene_sha256` hashes canonical JSON containing stable collection hierarchy, object name/type, rounded transforms/dimensions, material names and custom properties; it excludes Blender data-block addresses and generated binary bytes.

Artifact entries, in stable order:

1. `museum.blend`;
2. `museum.glb`;
3. `museum-content.json`;
4. `museum-plan.v1.json`;
5. `preview.png`;
6. `preview-room2.png`;
7. `preview-final.png`.

Each entry contains relative path, positive size and SHA-256. The report itself and build spec are not self-hashed artifact entries.

## Scene validation

Run complete validation inside Blender before save/render/export and collect errors in stable `object_name/code` order.

At minimum validate:

- exact room/connection collections and stable object-name uniqueness;
- exact semantic counts from the report contract;
- finite transforms, positive dimensions and expected materials;
- room interior bounds and derived origins within `1e-6` m;
- doorway width, height and centre; absence of geometry inside the clear doorway/corridor prism;
- corridor attachment to both room interior surfaces without gap or overlap blocking traversal;
- every painting's world wall, position, dimensions, centre height, inward normal and room ownership;
- spec 003 painting corner/door/painting/vertical clearances and non-overlapping outer frames;
- exact image loaded, staged hash and packed state before save;
- all painting, label, route, architecture and spawn properties;
- exact semantic SPOT and exportable POINT-fill mapping;
- physical path from visitor spawn through room 1, doorway/corridor and room 2 represented by unobstructed sampled points;
- each preview camera projection contains the artworks assigned to that preview;
- only the two documented focal flags and final east-wall route condition.

After Blender exits, the host validates:

- process success and strict complete report consistency;
- plan/content/spec/texture hashes and byte-exact staged plan copy;
- classic or Zstandard `.blend` signature, followed by successful Blender reopen in integration;
- all three 960 × 540 PNG signatures/dimensions;
- GLB magic, version 2 and declared length;
- GLB JSON contains eight interactive painting nodes, eight embedded images/textures, one camera, punctual-light extension, architecture collider extras and no preview camera;
- `museum-content.json` resolves every GLB artwork ID/object name and every staged image;
- all published paths remain within the output directory.

## Interfaces

### CLI

Canonical command:

```bash
uv run museum build \
  --plan output/museum-plan.v1.json \
  --catalog output/catalog.json \
  --output output/generated
```

Optional arguments reuse spec 005:

- `--blender-bin PATH`;
- `--timeout-seconds 300`, bounded from 1 through 3600;
- `--dry-run`, which validates, derives the complete build/content contracts and command but writes nothing and invokes no Blender.

Success output:

```text
Built complete Blender museum: 2 room(s), 8 artwork(s), 1 connection(s).
Blend: output/generated/museum.blend
GLB: output/generated/museum.glb
Content: output/generated/museum-content.json
Previews: output/generated/preview.png, output/generated/preview-room2.png, output/generated/preview-final.png
Report: output/generated/complete-build-report.json
```

Dry-run output:

```text
Valid complete museum dry run: 2 room(s), 8 artwork(s), 1 connection(s).
Blender command: <resolved-or-configured executable> --factory-startup --background ...
```

### Blender entrypoint

Use a complete-build entrypoint without changing the accepted slice command:

```bash
<blender-bin> --factory-startup --background \
  --python scripts/blender_museum_entrypoint.py -- \
  --build-spec <staging>/complete-museum-build-spec.json \
  --output <staging>
```

The entrypoint uses only Blender's standard Python, `bpy`, `mathutils` and shared runtime modules from spec 005.

### Suggested source structure

```text
src/virtual_museum/blender/
├── complete_models.py
├── complete_prepare.py
├── content.py
└── complete_pipeline.py
scripts/
├── blender_museum_entrypoint.py
└── blender_runtime/
    ├── museum_builder.py
    ├── connections.py
    ├── museum_validation.py
    └── museum_export.py
```

Refactor shared spec 005 functions only when their accepted slice tests remain unchanged.

### Make targets

```bash
make museum-dry-run
make museum
make museum-integration
```

`make check` remains Blender-independent. `make museum-integration` requires Blender 4.5 or later and runs only the explicit complete-museum integration marker.

## Generated output

```text
output/generated/
├── complete-museum-build-spec.json
├── complete-build-report.json
├── museum.blend
├── museum.glb
├── museum-content.json
├── museum-plan.v1.json
├── preview.png
├── preview-room2.png
├── preview-final.png
└── textures/
    └── artwork_<eight-stable-ids>.<ext>
```

No output from spec 005 under `output/blender-slice/` is overwritten.

## Failure behaviour

- Argparse usage and timeout-bound failures exit `2`.
- Input read/schema, contextual plan, exact exhibition identity, catalog metadata, texture or content validation failure exits `1` before Blender invocation.
- Report every safely discoverable selected-artwork problem in stable ID/code order.
- Unsupported topology, unalignable endpoints or invalid derived corridor geometry exits `1` with explicit connection context.
- Missing/old Blender, timeout and non-zero Blender exit retain spec 005 diagnostics and exit `1`.
- Runtime scene-validation failure prevents save, previews, GLB and success report.
- Save, any preview, GLB or report failure prevents publication.
- Host artifact/content/GLB validation failure prevents publication.
- Every expected failure preserves a prior `output/generated/` byte-for-byte and removes staging/backup directories.
- Unexpected programming errors remain visible and are never converted into success.

## Acceptance criteria

- `AC-001`: Complete preparation contains exactly two rooms, one connection and the eight route-ordered artworks from spec 004, with no alternate selection; valid later plan versions may revise their order and room assignment.
- `AC-002`: World origins, room extents and the 2 × 1.8 × 2.4 m corridor equal the fixed layout and are derived as documented.
- `AC-003`: Door wall segmentation leaves an unobstructed 1.8 × 2.4 m opening centred on both endpoints.
- `AC-004`: Both floors, all twelve wall segments and four corridor shell segments have stable names, exact dimensions and collider extras.
- `AC-005`: All eight texture copies remain byte-equal to source and all display planes preserve measured aspect ratio.
- `AC-006`: All eight paintings and frames match plan room/wall/position/width/height, remain within bounds and do not overlap paintings, frames or doors.
- `AC-007`: Route order and `route_order` extras match the source revision and finish with *Las Oceánides* on room 2 east wall.
- `AC-008`: Each room has exactly one plan-selected focal artwork and only those two works use focal SPOT mapping.
- `AC-009`: Two room fills and eight painting spots match their deterministic atmosphere/intent mappings.
- `AC-010`: Visitor spawn and connection passage provide a continuous unobstructed route through both rooms.
- `AC-011`: The three previews are non-empty 960 × 540 PNGs and collectively show every complete framed painting.
- `AC-012`: `museum-content.json` round-trips strictly, contains all eight complete reviews and contains no source or absolute path.
- `AC-013`: Content IDs/object names/staged images equal GLB interactive extras and embedded artwork resources as sets.
- `AC-014`: The staged plan is byte-identical to the validated input plan and all source/content/build hashes match the report.
- `AC-015`: `museum.blend` reopens in the supported Blender runtime with eight packed images and exact semantic scene counts.
- `AC-016`: `museum.glb` is valid glTF 2 with eight painting nodes, embedded textures, visitor camera, punctual lights, collider extras and no preview camera.
- `AC-017`: Complete report has exact counts, stable artifact order, valid sizes/hashes and no errors.
- `AC-018`: Repeated real builds produce equal build spec, content bytes and semantic scene SHA-256.
- `AC-019`: Dry-run invokes no Blender, writes nothing and preserves an existing complete output.
- `AC-020`: Preflight, Blender, scene, render, export and publication failure tests preserve a previously accepted output and leave no staging/backup.
- `AC-021`: Complete build and failure acceptance leave `db/`, catalog, source plan and spec 005 output unchanged.
- `AC-022`: No host file imports `bpy`/`mathutils`; no runtime path accesses network, credentials, raw Markdown or CSV.
- `AC-023`: Existing `build-slice`, its artifacts and all spec 005 tests remain compatible.
- `AC-024`: `make check` passes without Blender; explicit `make museum-integration` passes with Blender 4.5 or later.

## Test cases

### Normal Python tests

- strict complete build/content/report contracts, JSON round-trips and unknown-field rejection;
- exact room, connection, selection and final identity plus revision-driven placement, route and one focal work per room;
- room-origin derivation and four-wall local-to-world formulas for both origins;
- doorway wall splitting, lintel/corridor dimensions and unsupported endpoint alignment;
- all-eight texture resolution, sanitized copies, hashes, dimensions and path traversal;
- content completeness, route ordering, review preservation, excluded fields and stable bytes;
- command construction, dry-run and Blender executable/timeout behaviour shared with spec 005;
- mocked complete Blender success report and seven-artifact host validation;
- corrupted plan copy, content, texture, PNG, GLB, `.blend`, semantic report and hash failures;
- transactional first publication, replacement, rollback and cleanup;
- repository smoke test preparing all eight real records without Blender;
- regression test running the accepted two-painting preparation and mocked slice pipeline.

### Blender integration tests

Use marker `museum_integration`; skip ordinary pytest unless `RUN_MUSEUM_INTEGRATION=1`. The explicit Make target treats missing Blender as failure.

- build the complete real museum into a temporary directory;
- reopen `.blend` and inspect room/connection collections, object names/types, packed images, transforms, materials, properties, lights and exported camera;
- sample the doorway/corridor clear prism and route path for obstruction;
- parse all GLB JSON/binary chunks and compare artwork/collider extras, images, textures, camera and lights with build spec/content;
- inspect all preview dimensions and assigned artwork projections;
- build a second time and compare deterministic JSON plus semantic scene hash;
- introduce a controlled invalid staged texture or runtime failure and verify no accepted output replacement;
- verify source and spec 005 output manifests remain unchanged.

## Out of scope

- Three.js application, first-person controls, browser collision implementation or artwork panel UI;
- HTML rendering or sanitization of Markdown reviews;
- benches, visible text labels, decorative furniture, ceiling geometry in rooms or architectural ornament;
- multiple floors, curved/non-axis-aligned rooms, stairs, lifts or arbitrary connection graphs;
- automatic layout changes, plan revision or incremental `.blend` patching;
- LLM curation, generated Blender code or visual-AI review;
- Cycles, photorealism, GPU-specific tuning, Docker or production asset optimization;
- texture resizing, transcoding, KTX2/Draco/Meshopt policy or web performance budgets;
- redistribution or publication licensing for source artwork images;
- byte-identical `.blend`, GLB or preview files across Blender versions/machines.

## Open questions

None.

## Implementation evidence

Completed on 2026-07-17 with Python 3.13.11 and Blender 5.2.0 LTS, retaining Blender 4.5 as the compatibility baseline.

- separate strict Pydantic build, content and report contracts preserve the accepted spec 005 boundary;
- host preparation validates the complete plan/catalog join, derives both room origins and corridor geometry, resolves all eight real images and stages the source plan and textures byte-for-byte;
- `museum-content.json` contains the eight complete ordered reviews and public metadata without source, absolute or machine-specific paths;
- Blender runtime creates two room collections, twelve wall segments, two floors, four open-corridor shell pieces, eight framed paintings, labels, route stops, two exportable POINT fills, eight painting spots and one visitor camera;
- every architecture object exports collider semantics and every painting exports stable interactive identity and route metadata;
- all eight images are packed in `museum.blend` and embedded in the GLB; the host verifies interactive nodes, texture/image counts, camera identity, exactly ten punctual lights including both named room fills, colliders and absence of preview cameras;
- `make museum` published the accepted `output/generated/` artifact set and all three 960 × 540 previews were visually inspected;
- repeated real builds produced identical build spec bytes, content bytes and semantic scene SHA-256;
- the real `.blend` reopened with eight packed images, exact semantic counts and only the visitor camera;
- normal pytest: 141 passed, 2 opt-in Blender gates skipped;
- explicit `make museum-integration`: 1 passed;
- spec 005 regression `make blender-integration`: 1 passed;
- Ruff lint/format, mypy strict and `make check`: passed;
- `db/`, catalog, source plan and `output/blender-slice/` remained unchanged during integration acceptance.
- Manual browser acceptance exposed that the original AREA fills were omitted by glTF export. The 2026-07-17 correction replaced them with low-energy POINT fills, rebuilt the accepted artifacts and added GLB/integration regressions for both exported identities.
- The closing 2026-07-17 revision made plan version, title/thesis, route, room assignment and focal selection revision-aware while preserving the fixed corpus, topology, entrance, final work and geometry. Accepted LLM revision `v0002` then completed real Blender and browser builds.
