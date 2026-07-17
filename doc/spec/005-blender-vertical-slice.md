# 005 — Blender vertical slice

Status: Done  
Depends on: 004  
Owns: the external Blender process boundary and a one-room, two-painting build proving textured geometry, inspection and export

## Outcome

The application drives Blender as an external authoring tool and creates an inspectable vertical slice under `output/blender-slice/`. The scene is a standalone version of **El cuerpo de la naturaleza** containing exactly *Aretusa* and *La dríade*, with their real local images, preserved aspect ratios, shallow frames, semantic lighting, a preview camera and stable artwork identity.

One command produces a Blender source file, a GLB export, a PNG preview and a machine-readable build report. This slice proves the complete `MuseumPlan → deterministic adapter → Blender Python API → artifacts` boundary before spec 006 scales the same adapter to both rooms and all eight works.

## Context

- The validated plan and catalog artifacts are owned by [spec 004](004-nymph-exhibition.md) and [spec 002](002-local-export-catalog.md).
- Geometry intent, wall coordinates and preflight clearances are owned by [spec 003](003-museum-plan.md). This spec translates already-valid intent; it does not redefine curatorial layout.
- Blender is intentionally a separate runtime. The application uses Python 3.13 and Pydantic; Blender bundles its own compatible Python and does not use the application's virtual environment.
- Use Blender **4.5 or later**, with 4.5 LTS as the compatibility baseline and the locally available 5.2 LTS as the implementation acceptance runtime. LTS is chosen because the [installation manual](https://docs.blender.org/manual/en/4.5/getting_started/installing/index.html) documents it as a stable two-year line without feature or API changes. The `--background`, `--python` and `--` boundary follows Blender's [command-line manual](https://docs.blender.org/manual/en/4.5/advanced/command_line/arguments.html).
- `bpy` is allowed only below `scripts/blender_runtime/` and in the Blender entrypoint. Nothing below `src/virtual_museum/` imports `bpy`.
- The vertical slice deliberately extracts two works from a valid complete plan. It is not a second curatorial plan and does not modify `museum-plan.v1.json`.
- Generated images remain local, ignored artifacts. This spec does not grant or document redistribution rights for the exported collection.

## Fixed slice

The source room is `bodies-of-nature`, retaining its 11 × 8 × 4.2 metre interior dimensions and atmosphere from `museum-plan.v1.json`.

The selected placements, in source route order, are:

| Order | Artwork | Stable ID | Wall | Position | Width | Centre height | Lighting |
|---:|---|---|---|---:|---:|---:|---|
| 1 | *Aretusa* | `242071c1640a803bba34c7829e4cb2d7` | north | 0.11 | 1.35 m | 1.55 m | soft |
| 2 | *La dríade* | `53be594f9baa45aeaed520524097bcd4` | north | 0.25 | 0.90 m | 1.55 m | standard |

No other room or artwork is included. The east-room connection is intentionally omitted and the slice has four uninterrupted walls. Spec 006 owns doorway construction and complete-plan topology.

## Architecture boundary

The host application performs all filesystem, catalog and plan work before launching Blender:

```text
museum-plan.v1.json + catalog.json
                 |
                 v
Python 3.13 preparation and validation
                 |
                 +--> staged, sanitized texture copies
                 +--> blender-build-spec.json
                 |
                 v
Blender 4.5 LTS background process
                 |
                 +--> museum.blend
                 +--> museum.glb
                 +--> preview.png
                 +--> build-report.json
```

`blender-build-spec.json` is a strict, non-executable intermediate representation. Blender receives resolved scene instructions; it never imports Pydantic, parses Markdown, reads Notion data or decides which artworks to use.

## Functional requirements

### Host-side preparation

- `FR-001`: Load `MuseumPlan` and `Catalog` as strict Pydantic contracts in the application process.
- `FR-002`: Run `PlanValidator` against the complete plan and catalog before deriving the slice.
- `FR-003`: Require source plan schema `1.0`, plan version 1, room `bodies-of-nature` and the two fixed selected IDs in the documented room and route order.
- `FR-004`: Preserve room dimensions, atmosphere, wall, normalized position, display width, centre height and lighting intent from the source plan; do not duplicate these values as alternative runtime constants.
- `FR-005`: Resolve title, author and the single selected display image from the catalog by stable ID only.
- `FR-006`: Resolve each image as `catalog.source.root / image.source_path`, normalize the path and reject any path outside the catalog root.
- `FR-007`: Require both source images to exist as readable regular files. Pillow dimensions must equal catalog width/height and `round(width / height, 4)` must equal the catalog aspect ratio, matching spec 002 serialization.
- `FR-008`: Copy, never move or edit, source images into staging as `textures/artwork_<artwork_id><lowercase-extension>`; preserve source bytes.
- `FR-009`: Calculate display height as `display_width / aspect_ratio` and carry both dimensions into the Blender build spec.
- `FR-010`: Generate a strict Blender build spec with deterministic ordering, relative POSIX asset paths, no timestamp and no arbitrary Python or Blender expression.
- `FR-011`: Include SHA-256 hashes of the source plan, catalog and staged texture bytes in the build spec so inputs remain inspectable.
- `FR-012`: Never write below `db/` or modify the source plan or catalog.

### Blender process boundary

- `FR-013`: Resolve the executable in this order: CLI `--blender-bin`, non-empty `BLENDER_BIN`, then `blender` on `PATH`.
- `FR-014`: Invoke Blender with an argument list and `shell=False`; do not build a shell command string.
- `FR-015`: Use `--factory-startup --background --python scripts/blender_entrypoint.py --` followed by `--build-spec` and `--output` arguments.
- `FR-016`: Parse only arguments after Blender's `--` separator in the entrypoint.
- `FR-017`: Require Blender 4.5 or later. Versions below 4.5 fail; versions outside the adapter's explicitly tested set (`4.5`, `5.2`) run only with a visible unverified-version warning in the build report.
- `FR-018`: Impose a configurable positive build timeout, defaulting to 300 seconds and capped at 3600 seconds; timeout terminates the process and fails the build.
- `FR-019`: Capture Blender standard output and error for diagnostics without treating warnings as success when the exit code is non-zero.
- `FR-020`: Perform no network access and require no credentials, add-ons or packages installed into Blender's bundled Python.

### Deterministic scene construction

- `FR-021`: Reset to an empty scene and use metres with unit scale 1.0.
- `FR-022`: Use a right-handed, Z-up scene with the room interior centred at world `(0, 0)`, floor surface at `z = 0`, north at positive Y and east at positive X.
- `FR-023`: Interpret wall position from left to right while facing a wall from inside the room. The mappings are:
  - north: `x = -width/2 + position*width`, `y = depth/2`;
  - east: `x = width/2`, `y = depth/2 - position*depth`;
  - south: `x = width/2 - position*width`, `y = -depth/2`;
  - west: `x = -width/2`, `y = -depth/2 + position*depth`.
- `FR-024`: Create one floor and four wall boxes with the plan's interior dimensions, 0.10 m floor thickness and 0.20 m wall thickness, extending outward so interior dimensions remain exact. The slice has no ceiling.
- `FR-025`: Use stable architecture names `VM_ARCH_floor` and `VM_ARCH_wall_<wall>` inside collection `VM_ROOM_bodies-of-nature`.
- `FR-026`: Represent each painting as one textured rectangular mesh named `artwork_<artwork_id>`, offset 0.04 m inward from the wall and facing the room.
- `FR-027`: Make the textured face exactly `display_width × display_height`; never crop, stretch or infer aspect ratio inside Blender.
- `FR-028`: Add a separate shallow frame object named `frame_<artwork_id>` with 0.03 m visible border and 0.06 m depth. The frame must not cover the image face. The 0.03 m border keeps *Aretusa*'s outer frame 0.505 m from the north-west corner, above spec 003's 0.50 m minimum.
- `FR-029`: Use a non-metallic, rough off-white wall material, a neutral grey floor material and a dark neutral frame material. Painting image textures use sRGB colour and a Principled BSDF material.
- `FR-030`: Pack staged images into `museum.blend` before saving. The GLB embeds its image resources.
- `FR-031`: Set these custom properties on each painting object: `artwork_id`, `title`, `author`, `room_id` and `interactive=true`.
- `FR-032`: Create an empty label anchor named `label_anchor_<artwork_id>` beside each painting whose source placement has `show_label=true`; this spec renders no text label.
- `FR-033`: Create one SPOT light per painting named `light_<artwork_id>` and aim it at the painting centre. Map semantic intent deterministically:
  - `soft`: 450 W, 0.90 rad spot size;
  - `standard`: 650 W, 0.75 rad spot size;
  - `focal`: 900 W, 0.65 rad spot size;
  - every spot uses blend 0.35 and the room's light-temperature colour mapping.
- `FR-034`: Map room ambient brightness to world strength as `0.05 + 0.25 * ambient_brightness`; map `cool`, `neutral` and `warm` to fixed adapter-owned RGB values documented in code.
- `FR-035`: Create one camera named `camera_preview` at `(mean_painting_x, -depth/2 + 1.5, 1.65)`, aimed at the mean centre of the two paintings. Its 45 mm lens must frame both paintings and their complete frames.
- `FR-036`: Keep construction deterministic for the same build spec: object names, collection hierarchy, mesh dimensions, transforms, materials and custom properties must be equal across builds. Byte equality of `.blend`, `.glb` and rendered PNG is not required across machines or Blender patch versions.

### Rendering, export and publication

- `FR-037`: Render `preview.png` at 960 × 540 using EEVEE, 64 temporal samples, an opaque background and Blender's AgX view transform.
- `FR-038`: Save `museum.blend` only after scene validation succeeds.
- `FR-039`: Export `museum.glb` as binary glTF with materials, embedded textures, cameras, lights and custom properties/extras enabled.
- `FR-040`: Write a strict `build-report.json` after save, render and GLB export succeed.
- `FR-041`: Build in a sibling temporary staging directory. Preflight, Blender, scene-validation or artifact-validation failure must leave an existing `output/blender-slice/` unchanged.
- `FR-042`: Publish the staged directory only after every required artifact passes host-side validation; use a backup-and-rollback rename when replacing an existing successful build.
- `FR-043`: Remove temporary and backup directories after success. Remove staging after expected failure; do not leave partially published artifacts.

## Data contracts

All host-side models use Pydantic v2 with `extra="forbid"` and schema version `1.0`.

### BlenderBuildSpec

Top-level shape:

```json
{
  "schema_version": "1.0",
  "source": {
    "plan_schema_version": "1.0",
    "plan_version": 1,
    "plan_sha256": "<64 lowercase hex>",
    "catalog_sha256": "<64 lowercase hex>"
  },
  "room": {
    "id": "bodies-of-nature",
    "title": "El cuerpo de la naturaleza",
    "dimensions": {"width": 11.0, "depth": 8.0, "height": 4.2},
    "atmosphere": {
      "mood": "open_daylight",
      "ambient_brightness": 0.75,
      "light_temperature": "neutral"
    }
  },
  "paintings": [],
  "render": {
    "width": 960,
    "height": 540,
    "engine": "BLENDER_EEVEE_NEXT",
    "samples": 64
  }
}
```

The source hashes are computed from the exact input file bytes, not reserialized models.

### BlenderPaintingSpec

```json
{
  "artwork_id": "242071c1640a803bba34c7829e4cb2d7",
  "title": "Aretusa",
  "author": "Benjamin West",
  "texture_path": "textures/artwork_242071c1640a803bba34c7829e4cb2d7.png",
  "texture_sha256": "<64 lowercase hex>",
  "source_width": 618,
  "source_height": 859,
  "aspect_ratio": 0.7194,
  "wall": "north",
  "position": 0.11,
  "display_width": 1.35,
  "display_height": 1.8765638,
  "center_height": 1.55,
  "lighting": "soft",
  "show_label": true,
  "focal_point": false
}
```

`display_height` is compared with `display_width / aspect_ratio` using tolerance `1e-6`. `texture_path` is relative to the directory containing the build spec and must remain within it.

### BlenderBuildReport

```json
{
  "schema_version": "1.0",
  "status": "success",
  "blender_version": "4.5.x",
  "source_plan_sha256": "<64 lowercase hex>",
  "build_spec_sha256": "<64 lowercase hex>",
  "room_count": 1,
  "artwork_ids": [
    "242071c1640a803bba34c7829e4cb2d7",
    "53be594f9baa45aeaed520524097bcd4"
  ],
  "object_counts": {
    "rooms": 1,
    "walls": 4,
    "floors": 1,
    "paintings": 2,
    "frames": 2,
    "label_anchors": 2,
    "lights": 2,
    "cameras": 1
  },
  "artifacts": [],
  "warnings": [],
  "errors": []
}
```

Each artifact entry contains a relative path, positive byte size and SHA-256. A success report contains entries for `museum.blend`, `museum.glb` and `preview.png`, has no errors and preserves artwork order. It contains no timestamp or absolute path. Later supported Blender versions add a warning but do not change status.

## Scene validation

Validation runs inside Blender before save/render/export and returns every safely discoverable error in stable object-name/code order.

At minimum validate:

- exact collection and stable object-name uniqueness;
- one room, four walls, one floor, two paintings, two frames, two label anchors, two SPOT lights and one active camera;
- finite transforms and positive mesh dimensions;
- room interior dimensions equal the build spec within `1e-6` m;
- painting dimensions, centre height, wall position and orientation equal the build spec within `1e-6` m;
- painting and frame bounds remain inside the source wall and satisfy spec 003 corner and vertical clearances;
- the two painting/frame envelopes do not overlap;
- every image is loaded, has a non-empty filepath and matches its staged texture hash before packing;
- all required custom properties equal the build spec;
- each light is a SPOT with the expected semantic mapping and points toward its painting;
- the active camera lies inside the room and both complete frames project inside its render bounds.

After Blender exits, the host validates:

- exit code zero and no timeout;
- strict success build report consistent with the original build spec;
- all required artifacts are regular files within staging and have the reported positive sizes and hashes;
- PNG signature and declared dimensions 960 × 540;
- GLB 12-byte header has magic `glTF`, version 2 and a declared length equal to file size;
- `.blend` begins with Blender's classic `BLENDER` signature or the Zstandard frame magic used by compressed Blender 5.2 files; successful acceptance also requires reopening the file in Blender;
- texture copies remain byte-equal to their sources.

## Interfaces

### CLI

Canonical command:

```bash
uv run museum build-slice \
  --plan output/museum-plan.v1.json \
  --catalog output/catalog.json \
  --output output/blender-slice
```

Optional arguments:

- `--blender-bin PATH`: overrides `BLENDER_BIN` and `PATH` discovery;
- `--timeout-seconds 300`: positive integer up to 3600;
- `--dry-run`: performs complete host preflight and command construction, invokes no Blender and writes nothing.

Successful output:

```text
Built Blender vertical slice: 1 room(s), 2 artwork(s).
Blend: output/blender-slice/museum.blend
GLB: output/blender-slice/museum.glb
Preview: output/blender-slice/preview.png
Report: output/blender-slice/build-report.json
```

Dry-run output:

```text
Valid Blender slice dry run: 1 room(s), 2 artwork(s).
Blender command: <resolved-or-configured executable> --factory-startup --background ...
```

Dry-run does not require Blender to be installed. It displays `blender` when no explicit executable is configured.

### Blender entrypoint

The host invokes:

```bash
<blender-bin> --factory-startup --background \
  --python scripts/blender_entrypoint.py -- \
  --build-spec <absolute-staging-path>/blender-build-spec.json \
  --output <absolute-staging-path>
```

Absolute paths exist only in process arguments. Serialized contracts and reports use relative paths.

### Suggested source structure

```text
src/virtual_museum/blender/
├── __init__.py
├── models.py
├── prepare.py
├── command.py
└── pipeline.py
scripts/
├── blender_entrypoint.py
└── blender_runtime/
    ├── __init__.py
    ├── builder.py
    ├── geometry.py
    ├── materials.py
    ├── paintings.py
    ├── lighting.py
    ├── validation.py
    └── export.py
```

Only files below `scripts/blender_runtime/` and `scripts/blender_entrypoint.py` may import `bpy` or `mathutils`. Pure host-side command, selection, path and serialization logic remains unit-testable with normal Python.

### Make targets

```bash
make blender-slice-dry-run
make blender-slice
make blender-integration
```

`make check` continues to run without Blender. `make blender-integration` is the explicit Blender-required gate.

## Failure behaviour

- Invalid CLI choices or timeout bounds use standard `argparse` usage exit code `2`.
- Missing, unreadable or schema-invalid plan/catalog input exits `1` before staging or Blender invocation.
- Plan validation, slice identity, path containment, missing texture or hash failure exits `1` with stable codes and all safely discoverable diagnostics.
- Missing/unexecutable Blender exits `1` with the attempted resolution order and setup guidance for `BLENDER_BIN`.
- Unsupported Blender below 4.5 exits `1`. A version outside the explicitly tested set emits an explicit unverified-version warning.
- Timeout and non-zero Blender exit fail the build. The CLI includes the exit status and a bounded tail of captured output, without swallowing unexpected application exceptions.
- Scene validation failure prevents save, render and GLB export.
- Save, render or export failure prevents a success report and publication.
- Any expected failure leaves an existing successful output directory byte-for-byte unchanged and publishes no partial replacement.
- Blender is never invoked during `--dry-run`, ordinary unit tests or `make check`.

## Acceptance criteria

- `AC-001`: The build spec is strict, versioned, deterministic and contains exactly the fixed room and two artwork IDs in route order.
- `AC-002`: Host preparation copies the two real selected texture files byte-for-byte without modifying `db/`, plan or catalog.
- `AC-003`: Display heights equal width divided by measured aspect ratio and survive build-spec JSON round-trip within `1e-6`.
- `AC-004`: North-wall world coordinates follow the documented mapping and reproduce plan positions 0.11 and 0.25.
- `AC-005`: Host code and its unit tests import successfully without Blender; no file below `src/` imports `bpy` or `mathutils`.
- `AC-006`: Command construction honours CLI, environment and PATH precedence; uses `shell=False`; and passes arguments after `--` exactly.
- `AC-007`: Dry-run succeeds without Blender, prints the command, writes nothing and preserves existing output.
- `AC-008`: Missing binary, old Blender, timeout and non-zero exit each produce the documented failure and preserve output.
- `AC-009`: A Blender 4.5-or-later integration build creates one correctly dimensioned room with the required floor and four walls.
- `AC-010`: The Blender scene contains exactly two textured painting meshes and separate frames with stable names, correct physical dimensions and no overlap.
- `AC-011`: Both paintings contain required custom properties and retain their title/author metadata in GLB extras.
- `AC-012`: Each source placement creates the expected label anchor and semantic SPOT light; no extra camera or light is present.
- `AC-013`: Scene validation checks object identity, bounds, transforms, textures, properties, lights and camera framing before export.
- `AC-014`: The preview is a non-empty 960 × 540 PNG in which both complete frames project inside the camera bounds.
- `AC-015`: `museum.blend` is non-empty, has packed images and can be reopened by the same supported Blender runtime without missing-file warnings.
- `AC-016`: `museum.glb` is a valid non-empty glTF 2 binary with embedded textures, camera, lights and custom extras.
- `AC-017`: The strict success report matches build spec hashes, ordered IDs, exact object counts and artifact bytes.
- `AC-018`: A failed rebuild leaves a previously accepted `output/blender-slice/` byte-for-byte unchanged and leaves no staging/backup directory.
- `AC-019`: Repeated builds have identical semantic scene inspection reports—names, hierarchy, dimensions, transforms, materials and properties—even though binary/render bytes need not match.
- `AC-020`: The real-catalog integration build leaves aggregate hashes for `db/`, `output/catalog.json` and `output/museum-plan.v1.json` unchanged.
- `AC-021`: `make check` passes without Blender; `make blender-integration` passes when Blender 4.5 or later is configured.

## Test cases

### Normal Python tests

- strict build-spec and build-report schema round-trips and unknown-field rejection;
- fixed room/artwork extraction and rejection of drifted IDs, order, room or placement values;
- plan/catalog contextual validation before extraction;
- safe image resolution with spaces and accents, traversal rejection and missing/non-file inputs;
- byte-preserving texture staging and deterministic sanitized filenames;
- aspect-ratio height and four-wall coordinate formulas at positions 0, 0.5 and 1;
- deterministic build-spec ordering, serialization and input hashes;
- Blender executable precedence, safe argument-list construction and timeout bounds;
- mocked success, missing executable, timeout, signal/non-zero exit and bounded diagnostics;
- dry-run with absent and existing output;
- strict report, PNG, GLB and Blender-header validation;
- staged publication, successful replacement and rollback failure preserving prior bytes;
- repository smoke test using the real Aretusa and dryad records without invoking Blender.

### Blender integration tests

Mark tests `blender_integration` and skip with an explicit reason unless a Blender 4.5-or-later executable is available. The explicit `make blender-integration` target treats absence as failure.

- run the complete real-data build in a temporary output directory;
- open the generated `.blend` in a second background Blender invocation and inspect collections, names, types, dimensions, transforms, materials, packed images, properties, camera and lights;
- parse the generated report and artifact headers;
- compare a second build's semantic inspection report with the first;
- corrupt a staged texture in a controlled fixture and assert validation prevents final artifacts;
- verify all source hashes are unchanged after success and failure.

## Out of scope

- the second nymph room, remaining six artworks and any room connection or doorway;
- arbitrary room/artwork selection options or general complete-plan traversal;
- text label rendering, benches, corridors, ceilings, collision meshes or navigation markers;
- `museum-content.json`, complete review metadata and web-viewer asset publication;
- the final complete `museum.blend`/`museum.glb` owned by spec 006;
- plan revisions or incremental patching of an existing `.blend` file;
- visual AI review, visual-regression thresholds or photorealistic rendering;
- Cycles, GPU-specific configuration, Docker or render-farm support;
- automatically downloading or installing Blender;
- byte-identical Blender binaries or renders across machines and Blender patch releases;
- arbitrary LLM-generated Blender Python.

## Open questions

None.

## Implementation evidence

Completed on 2026-07-17 with Python 3.13.11 and Blender 5.2.0 LTS, retaining Blender 4.5 as the compatibility baseline.

- strict Pydantic build-spec, painting, report, artifact and result contracts implemented;
- fixed Aretusa/dryad extraction validates the complete plan and catalog before resolving images;
- source texture containment, Pillow dimensions, rounded aspect ratio, byte copying and SHA-256 checks implemented;
- host-side command construction, executable precedence, version probe, timeout, bounded diagnostics and `shell=False` execution implemented;
- sibling staging, strict artifact inspection and backup/rollback publication preserve accepted output on failure;
- `bpy`/`mathutils` runtime isolated below `scripts/`; no host package import found;
- Blender scene contains one exact 11 × 8 × 4.2 m room, four walls, one floor, two textured paintings, two joined frames, two label anchors, two SPOT lights and one preview camera;
- generated painting objects contain stable IDs, title, author, room and interactive custom properties exported as GLB extras;
- images are packed in `museum.blend`; GLB exports embedded textures, camera, lights and glTF 2 metadata;
- real preview is 960 × 540 and visually contains both complete framed paintings;
- Blender 5.2's Zstandard-compressed `.blend` format is accepted and successfully reopened in a second background invocation;
- real build generated `output/blender-slice/museum.blend`, `museum.glb`, `preview.png` and strict `build-report.json`;
- repeated integration builds produced equal semantic manifests;
- dry-run and controlled missing-binary failure left the accepted output byte-for-byte unchanged;
- aggregate `db/`, `output/catalog.json` and `output/museum-plan.v1.json` hashes remained unchanged;
- normal pytest: 129 passed, 1 opt-in integration skipped;
- explicit `make blender-integration`: 1 passed;
- Ruff lint and format check: passed;
- mypy strict check: passed;
- `make check`: passed.
