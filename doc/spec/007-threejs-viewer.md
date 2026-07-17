# 007 — Three.js museum viewer

Status: Done  
Depends on: 006  
Owns: the static browser application that loads, navigates and presents the complete Blender museum

## Outcome

A visitor can open a static Spanish-language web application, enter **Ninfas: cuerpo, paisaje y deseo**, walk through both Blender-authored rooms, pass through the connecting corridor, follow the eight-work curatorial route and open an accessible information panel for every painting. Desktop visitors use pointer lock plus keyboard; touch visitors use an on-screen movement control and drag-to-look. A keyboard-accessible route drawer exposes the same complete content without requiring precise 3D pointing.

The viewer consumes the accepted `museum.glb` and `museum-content.json` from [spec 006](006-complete-blender-museum.md). It does not reconstruct the museum, alter curatorial placement or require Python, Blender, a backend, credentials, an LLM or a third-party service at runtime. `vite build` produces deployable static files.

## Context

- Blender remains the scene author. Three.js loads its geometry, materials, packed textures, punctual lights, visitor camera, route stops and semantic extras.
- The GLB uses glTF's Y-up representation after Blender export. All movement and collision calculations operate on loaded Three.js world transforms; the viewer does not reinterpret Blender coordinates manually.
- [Spec 006](006-complete-blender-museum.md) owns the scene and public content schemas. This spec owns only asset handoff, browser validation and visitor behaviour.
- Version 1 targets one fixed, single-floor, axis-aligned museum. Its collision policy may rely on the eighteen exported architecture nodes carrying `collider=true`.
- The app is implemented with TypeScript, Vite and Three.js directly. React and a server-side framework add no value to this POC and are not used.
- Node.js 22 or later and npm are development requirements. `package-lock.json` is committed; generated museum assets and `web/dist/` are ignored.
- The visible interface and error messages are Spanish. Source identifiers and code remain English.
- The interface aims at WCAG 2.2 AA. The 3D scene itself is not treated as the sole accessible representation: the route drawer and artwork dialogs expose equivalent ordered content.

## Functional requirements

### Web foundation and asset handoff

- `FR-001`: Create an independent `web/` Vite application using strict TypeScript, Three.js directly and native DOM APIs.
- `FR-002`: Use npm with a committed lockfile and exact top-level scripts for `dev`, `build`, `test`, `test:e2e`, `typecheck`, `lint` and `check`.
- `FR-003`: Use Zod for runtime JSON contracts, `markdown-it` for review rendering, DOMPurify for sanitization and ESLint's flat TypeScript configuration for linting; introduce no UI framework, router, analytics SDK or remote font/icon dependency.
- `FR-004`: Add a transactional asset-sync script that reads only accepted files below `output/generated/`, validates the complete build report and publishes browser assets below `web/public/generated/`.
- `FR-005`: Copy only `museum.glb`, `museum-content.json` and `complete-build-report.json`; do not duplicate the `.blend`, previews, plan, build spec or separate textures in the web tree.
- `FR-006`: Validate source file sizes and SHA-256 values against the spec 006 report before copying. Recompute the report hash because the report intentionally does not self-hash.
- `FR-007`: Generate deterministic `viewer-assets.json` after successful validation. It contains relative POSIX paths, sizes, lowercase SHA-256 values, ordered artwork IDs and semantic scene hash, with no timestamp or absolute path.
- `FR-008`: Stage asset sync in a sibling temporary directory and replace an existing `web/public/generated/` with backup-and-rollback semantics. Any failure preserves the previous accepted browser assets byte-for-byte.
- `FR-009`: Keep `web/public/generated/` and `web/dist/` ignored except for minimal `.gitignore` placeholders; source artwork bytes are never committed by this spec.
- `FR-010`: Asset sync and all browser code perform no network access except same-origin reads of generated application assets.

### Boot and contract validation

- `FR-011`: Render the application shell immediately, showing exhibition title, loading phase and an accessible progress/status region before WebGL initialization completes.
- `FR-012`: Load `viewer-assets.json`, build report, content and GLB relative to `import.meta.env.BASE_URL`, so deployment works at `/` or a nested static base path.
- `FR-013`: Fetch content and GLB bytes, calculate SHA-256 with Web Crypto and reject either file if it differs from the viewer manifest before presenting the enter action.
- `FR-014`: Strictly validate viewer manifest, the complete `CompleteBuildReport` and the complete `MuseumContent` shape with Zod. Unknown JSON fields are rejected.
- `FR-015`: Require schema `1.0`, plan version 1, build kind `complete_nymph_museum`, the exact two room IDs, one connection ID and the exact eight ordered IDs from spec 006.
- `FR-016`: Parse the GLB with `GLTFLoader.parse` from the already verified bytes; embedded resources must resolve without extra texture requests.
- `FR-017`: Build indexes by stable `artwork_id` and object name. Require a one-to-one match among content artworks, content route entries, manifest IDs and GLB nodes with `interactive=true`.
- `FR-018`: Require exactly eight route-stop nodes named `route_stop_<two-digit-order>_<id>`, eighteen collider nodes, two named POINT room fills, one `camera_visitor_spawn`, eight interactive paintings and no preview camera.
- `FR-019`: Do not enable movement or interaction until every boot contract passes. Loading failure produces an explicit terminal error state rather than a partial museum.

### Renderer and Blender scene consumption

- `FR-020`: Create one antialiased `WebGLRenderer`, cap device pixel ratio at 2 and resize it with its container without reloading the scene.
- `FR-021`: Use `SRGBColorSpace`, `AgXToneMapping`, a neutral dark-gray clear background and the loaded glTF materials and ten punctual lights. Add no replacement room geometry, painting plane, camera, global light or texture.
- `FR-022`: Reuse the world transform and perspective settings of `camera_visitor_spawn` as the initial visitor transform. Set only safe runtime clipping limits when required (`near <= 0.1`, `far >= 50`).
- `FR-023`: Preserve the loaded hierarchy and stable object names. Runtime-only helpers belong to a separate Three.js group named `VM_VIEWER_HELPERS` and are never serialized.
- `FR-024`: Keep visible architecture and artworks in the render graph. Collision metadata is read from extras without substituting invisible hand-authored walls.
- `FR-025`: Pause animation when the document is hidden; use a clamped frame delta after resuming so a suspended tab cannot cause a movement jump.
- `FR-026`: Handle `webglcontextlost` by stopping controls and displaying a recovery message; reload cleanly after the visitor requests recovery.

### First-person movement and collision

- `FR-027`: Desktop entry requires an explicit **Entrar al museo** action before requesting pointer lock. Pointer-lock denial leaves the shell usable and explains how to retry.
- `FR-028`: Desktop movement supports `WASD` and arrow keys; mouse movement controls yaw and pitch, pitch is clamped to ±85 degrees and visitor roll remains zero.
- `FR-029`: Touch layout exposes a left virtual joystick, drag-to-look on the remaining canvas and a context-sensitive **Ver obra** action. It never requests pointer lock.
- `FR-030`: Use a walking speed of 1.6 m/s, no acceleration or sprint, and no vertical flight, jumping, crouching or stairs.
- `FR-031`: Model the visitor as a vertical capsule with 0.30 m horizontal radius, 1.75 m height and 1.65 m eye height. The camera stays at eye height over the single floor.
- `FR-032`: Derive collision boxes at load time from world-space bounds of GLB nodes carrying `collider=true`; validate finite, positive bounds and their documented structure properties.
- `FR-033`: Floors provide support and corridor/room ceilings constrain vertical validity but do not block horizontal motion at valid eye height. Walls and lintels block only when their vertical bounds overlap the visitor capsule.
- `FR-034`: Resolve horizontal movement separately on the two ground-plane axes to allow wall sliding. Clamp frame delta to 1/30 s and subdivide displacement into steps no longer than 0.10 m to prevent tunnelling.
- `FR-035`: The visitor cannot cross exterior walls or side corridor walls, but can traverse the complete 1.8 × 2.4 m doorway and corridor in both directions without collision.
- `FR-036`: `R` or the visible **Volver al inicio** command restores the exact loaded spawn transform, clears held movement keys and closes transient interaction state.
- `FR-037`: Opening an artwork dialog, route drawer, help or error pauses movement and releases pointer lock. Closing it restores focus and permits a new explicit lock request; lock is never requested from a non-user event.
- `FR-038`: Respect `prefers-reduced-motion`: disable animated UI transitions and smooth camera/indicator interpolation while retaining immediate movement and all content.

### Route guidance and artwork interaction

- `FR-039`: Show current room, active route position (`n/8`) and active work title in a compact HUD after entry.
- `FR-040`: Initialize the active stop to route order 1. **Anterior** and **Siguiente** change the active route target without teleporting or modifying the camera.
- `FR-041`: Derive route guidance from the eight exported route-stop positions and the real corridor-floor bounds. For a target in the other room, guide first to the safe doorway centre and corridor exit instead of pointing through a wall. Display the current guidance stage, horizontal direction and remaining path distance; hide distance below 0.6 m.
- `FR-042`: Mark a work visited only when its information dialog has been opened. Route progress exists only in memory and resets on page reload.
- `FR-043`: When a visited work is the active target, advance to the next unvisited stop; after *Las Oceánides*, display a completed-route state without wrapping automatically.
- `FR-044`: Raycast from the viewport centre on desktop and from the interaction touch point on touch devices. A painting is selectable only when it is the closest visible interactive mesh and is within 4.0 m of the camera.
- `FR-045`: Desktop `E`, primary click while locked and the touch interaction button open the selected work. The reticle/button exposes the title only when a valid target exists.
- `FR-046`: Resolve interaction exclusively through the GLB node's `artwork_id`; never join content by title, traversal order or material name.
- `FR-047`: Opening an artwork updates the URL fragment to `#artwork=<stable-id>`. A valid initial fragment opens the same panel after successful load; close removes the fragment using History API without a page reload.
- `FR-048`: Browser back/forward reconciles open artwork state with the fragment. Invalid or unknown fragments are cleared and announced without breaking the visit.

### Content UI and accessibility

- `FR-049`: The artwork dialog shows route number, title, author, room title, century, styles, deities, mortals, museum when present and the complete review. Empty optional lists are omitted rather than rendered as placeholders.
- `FR-050`: Render `review_markdown` with `markdown-it` configured with raw HTML disabled. Sanitize the result with DOMPurify using a documented allowlist that excludes scripts, style, SVG, forms, media and event attributes.
- `FR-051`: External review links, if present, open in a new tab with `rel="noopener noreferrer"`; images and embedded remote media in reviews are not rendered.
- `FR-052`: The dialog uses native dialog semantics or an equivalent `role="dialog"`, has an accessible name, traps focus, closes via its labelled button and `Escape`, and returns focus to the invoking control.
- `FR-053`: Provide an always-available **Recorrido y obras** drawer listing all eight works in curatorial order, room grouping and visited state. Keyboard or touch activation opens the same artwork dialog without teleportation.
- `FR-054`: Provide a concise controls/help dialog reachable before and during the visit, including desktop, touch, route, interaction and reset instructions.
- `FR-055`: All non-canvas functionality is operable by keyboard alone. Focus indicators remain visible, targets are at least 44 × 44 CSS pixels on touch layouts and interface text meets WCAG AA contrast.
- `FR-056`: Use semantic landmarks, heading order, live regions for loading/errors/room and route changes, and meaningful Spanish labels. Do not announce continuous distance or frame updates.
- `FR-057`: The canvas has an accessible label and concise alternative description pointing to the ordered route drawer; decorative reticle and direction graphics are hidden from assistive technology.
- `FR-058`: Layout remains usable without horizontal page scrolling at 360 × 640 CSS pixels and at desktop sizes. On coarse pointers the touch controls replace, rather than overlay, desktop-only instructions.

### Static build, quality and observability

- `FR-059`: Produce a fully static `web/dist/` with hashed application chunks and no runtime dependency on Vite's development server.
- `FR-060`: Keep the production JavaScript bundle at or below 300 KiB gzip excluding the GLB, and keep copied visitor assets at or below 25 MiB total. Report both budgets during production build.
- `FR-061`: Emit no expected console error or warning during a successful visit. Development-only diagnostics may log validated asset versions and renderer capability but no review text or machine path.
- `FR-062`: Add Make targets `web-install`, `web-assets`, `web-dev`, `web-test`, `web-build`, `web-e2e` and `web-check`. Existing Python and Blender targets remain compatible.
- `FR-063`: Extend root `make install` to install the locked web dependencies and root `make check` to run asset-independent web lint, typecheck and Vitest checks after the Python checks.
- `FR-064`: `make check` and `web-check` remain Blender-independent and do not require generated museum assets. `web-assets`, `web-build` and browser E2E explicitly require an accepted spec 006 output.
- `FR-065`: Keep unit tests deterministic by injecting input state, time delta and collision bounds into pure modules. Do not depend on pointer lock, WebGL or the real GLB in Vitest unit tests.
- `FR-066`: Use Playwright only for the explicit browser end-to-end gate. It runs the production Vite preview with the real synchronized assets and exercises a browser-supported WebGL context.

## Data contracts

### ViewerAssets

`web/public/generated/viewer-assets.json` is generated, strict UTF-8 JSON with two-space indentation, non-ASCII preserved and a final newline:

```json
{
  "schema_version": "1.0",
  "build_kind": "complete_nymph_museum",
  "scene": {
    "path": "museum.glb",
    "size": 17281720,
    "sha256": "<64 lowercase hex>"
  },
  "content": {
    "path": "museum-content.json",
    "size": 28783,
    "sha256": "<64 lowercase hex>"
  },
  "report": {
    "path": "complete-build-report.json",
    "size": 2431,
    "sha256": "<64 lowercase hex>"
  },
  "artwork_ids": ["<eight spec 006 IDs in route order>"],
  "semantic_scene_sha256": "<64 lowercase hex>"
}
```

Invariants:

- all paths are single safe relative filenames and resolve below the generated public directory;
- `scene` and `content` size/hash equal their entries in `CompleteBuildReport`;
- `report` size/hash are calculated from the validated report bytes during sync;
- artwork IDs equal `CompleteBuildReport.artwork_ids`, `MuseumContent.route` and `MuseumContent.artworks` in order;
- semantic hash equals `CompleteBuildReport.semantic_scene_sha256`;
- no created time, source path, deployment URL or absolute machine path is serialized.

### Browser MuseumContent contract

The Zod contract mirrors `MuseumContent` from spec 006 without weakening it:

- strict objects at every level;
- schema `1.0`, plan version 1 and exact exhibition identity;
- exactly two ordered rooms, eight ordered route entries and eight ordered artworks;
- 32-character lowercase stable IDs and `artwork_<id>` object names;
- complete non-empty review, author and title;
- `century="XIX"`;
- relative `textures/` display paths retained as metadata even though images are embedded in GLB;
- finite positive image dimensions/aspect ratio and luminance from 0 through 255.

The browser must not fetch `display_image.path`; it exists to preserve identity with the packed scene resource.

### Required GLB extras

The viewer treats the following spec 006 extras as a runtime contract:

| Node kind | Identity | Required extras |
|---|---|---|
| painting | `artwork_<id>` | `artwork_id`, `room_id`, `route_order`, `interactive=true`, `focal_point` |
| route stop | `route_stop_<order>_<id>` | `artwork_id`, `room_id`, `route_order` |
| architecture | `VM_ARCH_*`, `VM_CORRIDOR_*` | `collider=true`, `structure_kind`, room or connection identity |
| visitor camera | `camera_visitor_spawn` | `room_id`, `camera_kind="visitor_spawn"` |

Every expected name is unique. Route orders are contiguous from 1 through 8. Runtime validation fails if extras identify a different object than its stable name.

### Viewer state

Runtime state is ephemeral and is not another source artifact:

```ts
type ViewerPhase = "loading" | "ready" | "entered" | "paused" | "error";

interface RouteState {
  activeOrder: number;       // 1..8
  visitedArtworkIds: Set<string>;
  completed: boolean;
}
```

Only the currently open artwork is reflected in the URL fragment. Camera position, visited state and control preferences are not persisted in cookies, local storage or analytics.

## Interfaces

### Repository structure

```text
web/
├── index.html
├── package.json
├── package-lock.json
├── tsconfig.json
├── vite.config.ts
├── eslint.config.js
├── playwright.config.ts
├── scripts/
│   └── sync-assets.ts
├── public/
│   └── generated/
│       └── .gitignore
├── src/
│   ├── main.ts
│   ├── app.ts
│   ├── contracts.ts
│   ├── asset-loader.ts
│   ├── museum-scene.ts
│   ├── navigation.ts
│   ├── collision.ts
│   ├── interaction.ts
│   ├── route.ts
│   ├── artwork-dialog.ts
│   ├── review-markdown.ts
│   ├── ui.ts
│   └── styles.css
├── tests/
└── e2e/
```

Modules may be combined when that makes the implementation smaller, but contract loading, collision math and DOM presentation remain independently testable.

### Commands

```bash
make web-install     # npm ci
make web-assets      # output/generated -> web/public/generated
make web-dev         # sync assets, then start Vite
make web-test        # Vitest only
make web-build       # sync assets, enforce budgets, build web/dist
make web-e2e         # production build/preview plus Playwright
make web-check       # lint, typecheck and unit tests; no assets/Blender
```

Direct equivalents live in `web/package.json`. `web-dev` prints the local Vite URL and does not open a browser automatically.

### Visible controls

Desktop defaults:

| Action | Controls |
|---|---|
| enter/look | button, then mouse/pointer lock |
| move | `WASD` or arrows |
| inspect selected work | `E` or primary click |
| previous/next route work | `[` / `]` and visible buttons |
| route drawer | `O` and visible button |
| help | `?` and visible button |
| reset to entrance | `R` and visible command |
| pause/close | `Escape` |

Key handling ignores editable fields and repeated keydown events for discrete actions. Visible controls remain the canonical discoverable interface; shortcuts are conveniences.

### Static deployment

The contents of `web/dist/` may be hosted by any static HTTP server. Opening `index.html` through `file://` is unsupported because module and asset fetch policies vary; documentation uses Vite preview or a static server.

## Failure behaviour

- Missing, malformed, unsafe or hash-mismatched spec 006 assets make `web-assets` exit non-zero, report the failing relative artifact and preserve the prior public generated directory.
- Missing `output/generated/` never triggers Blender implicitly. The message directs the developer to run `make museum`.
- A dependency, lint, type, unit, budget, production-build or E2E failure exits non-zero and never modifies `output/` or `db/`.
- Manifest/content/report schema failure, Web Crypto hash mismatch or GLB parse failure shows a Spanish fatal-error panel with **Reintentar** and keeps controls disabled.
- Cross-contract mismatch names the safe stable ID/object involved. Raw JSON, absolute paths, stack traces and review bodies are not rendered in production error UI.
- Missing WebGL2 shows a supported-browser message and retains the route drawer only if content validation succeeded; it never claims the 3D museum loaded.
- Pointer-lock denial is recoverable and does not reset position or content state.
- Unknown artwork fragments are cleared with an accessible notice; they never select an arbitrary work.
- A malformed Markdown review cannot inject HTML. If rendering unexpectedly fails, display the original review as plain text inside the dialog.
- WebGL context loss pauses the visitor. Recovery failure offers a full page reload.
- No failure path reconstructs geometry, downloads remote textures, substitutes artwork metadata or silently drops one of the eight route entries.

## Acceptance criteria

- `AC-001`: `web/` installs reproducibly from `package-lock.json` and uses Vite, strict TypeScript and Three.js without React or a backend.
- `AC-002`: Asset sync validates and copies exactly GLB, content and report, generates stable `viewer-assets.json` and leaves source files unchanged.
- `AC-003`: Failed or interrupted asset sync preserves a prior browser asset directory byte-for-byte and leaves no staging/backup directory.
- `AC-004`: Browser boot verifies hashes and strict contracts before enabling **Entrar al museo**.
- `AC-005`: The loaded scene contains exactly eight joined interactive works, eight route stops, eighteen colliders, two named room fills and the one visitor camera expected by spec 006.
- `AC-006`: The renderer uses the Blender-authored hierarchy, geometry, materials, textures, lights and camera without replacement museum geometry or lights.
- `AC-007`: Initial camera transform matches `camera_visitor_spawn` and reset restores that exact transform.
- `AC-008`: Desktop keyboard/mouse and touch controls both move and look with fixed eye height, bounded pitch and no vertical flight.
- `AC-009`: Collision prevents traversal through exterior/corridor side walls at normal and adversarial frame deltas.
- `AC-010`: The visitor traverses the room 1 doorway, corridor and room 2 doorway in both directions without collision or teleportation.
- `AC-011`: Route HUD and controls follow all eight stable IDs in order and finish with *Las Oceánides* without automatic wrap.
- `AC-012`: Direction/distance guidance uses exported route-stop and corridor transforms, routes cross-room targets through the clear passage and never changes the visitor position.
- `AC-013`: Raycast interaction selects only the closest visible interactive work within four metres and joins content by stable ID.
- `AC-014`: Every painting can open the corresponding complete information dialog from both 3D interaction and the route drawer.
- `AC-015`: Dialog content matches `museum-content.json`, preserves the complete review and omits empty optional fields.
- `AC-016`: Review HTML/script/event payload fixtures cannot execute or survive the sanitizer allowlist.
- `AC-017`: Valid artwork fragments deep-link after load; closing and browser history keep URL/dialog state consistent.
- `AC-018`: Opening overlays pauses controls, focus is trapped and restored, Escape works and pointer lock is requested only from a user gesture.
- `AC-019`: Loading, room/route changes and failures are announced without continuous noisy updates; all interface controls work by keyboard.
- `AC-020`: At 360 × 640 and 1440 × 900 CSS pixels, essential UI has no page-level horizontal overflow and touch targets meet 44 px minimum.
- `AC-021`: Reduced-motion mode removes nonessential transitions while preserving movement, route and content access.
- `AC-022`: Missing assets, hash mismatch, cross-contract mismatch, invalid GLB, no WebGL2 and context loss exhibit the documented states without partial entry.
- `AC-023`: Production build is static, works under a non-root Vite base path and makes no network request outside its own origin.
- `AC-024`: Production JavaScript and visitor assets remain within the documented 300 KiB gzip and 25 MiB budgets.
- `AC-025`: Successful E2E produces no unexpected console error/warning and opens all eight works from the route drawer.
- `AC-026`: Playwright walks the camera from the entrance through the corridor into room 2 and confirms walls prevent an out-of-bounds path.
- `AC-027`: `make web-check` passes without Blender or generated assets; `make web-build` and `make web-e2e` pass with accepted spec 006 assets.
- `AC-028`: Root `make check` passes Python and web asset-independent checks; spec 005 and 006 Blender integration gates remain compatible.
- `AC-029`: Web build, tests and asset sync leave `db/`, `output/generated/`, source plan, catalog and Blender slice unchanged.
- `AC-030`: README documents installation, asset synchronization, development, controls, production build, E2E and static hosting.

## Test cases

### Vitest unit tests

- strict Zod parsing, unknown-field rejection, safe paths, exact identities and all cross-contract mismatch cases;
- deterministic viewer-manifest serialization and sync hash/size validation with transactional success, replacement and rollback fixtures;
- content/artwork/object/route-stop joins by ID and rejection of title-based or duplicate joins;
- collision against expanded axis-aligned wall boxes, wall sliding, delta clamping, substeps, doorway clearance and corridor traversal;
- desktop/touch input state, pitch clamp, reset, overlay pause and held-key clearing;
- ordered route previous/next, visit advancement, final completion, non-wrapping behaviour and bidirectional passage waypoint guidance;
- raycast distance, closest-object visibility, interactive filtering and selected-title state;
- fragment parsing/serialization, invalid fragment recovery and history reconciliation;
- Markdown raw-HTML disabling, DOMPurify allowlist, hostile URI/event/style/SVG fixtures and plain-text fallback;
- dialog focus trap/restore, semantic labels, keyboard shortcuts, reduced motion and responsive-state selection;
- renderer capability/context-loss state transitions using injected adapters rather than a real WebGL context;
- gzip and static-asset budget calculation.

### Playwright browser acceptance

Use the synchronized real spec 006 artifacts and a production Vite preview:

- load at root and a configured nested base path; verify all requests remain same-origin;
- observe loading, enter the museum and verify a rendered non-empty canvas with no console failures;
- inspect loaded counts and stable identities through a narrow, read-only test diagnostics surface enabled only in Playwright builds;
- exercise keyboard movement, pointer-lock denial recovery, reset and overlay pause;
- move through the corridor in both directions and attempt a blocked exterior-wall crossing;
- activate all eight route-drawer entries, assert exact title/author/review presence and finish at *Las Oceánides*;
- deep-link to one work and exercise close/back/forward behaviour;
- run keyboard-only dialog/drawer/help paths and basic semantic/focus checks;
- test 360 × 640 coarse-pointer and 1440 × 900 desktop layouts;
- emulate reduced motion, force asset mismatch/no-WebGL/context-loss fixtures and assert documented error/recovery states;
- record production bundle and visitor-asset budgets.

### Regression checks

- ordinary Python tests and `make check` remain Blender-independent;
- `make blender-integration` and `make museum-integration` continue to pass explicitly;
- manifests of `db/`, `output/generated/` and `output/blender-slice/` remain equal before and after web acceptance.

## Out of scope

- changing MuseumPlan, selection, route, room geometry, painting placement, materials, lighting or Blender output;
- generating museum geometry, paintings or replacement collision meshes in Three.js;
- plan revisions, version comparison or live scene hot-swapping, owned by spec 008;
- an LLM curator, live Notion API, authentication, user accounts, analytics or saved visit progress;
- multiplayer, avatars, audio guide, narration, ambient audio, VR/AR/WebXR or gamepad controls;
- visible 3D text labels, minimap, teleport navigation, jumping, physics engine or arbitrary mesh collision;
- image zoom/download, social sharing, comments, favorites, search or collection browsing outside this exhibition;
- server-side rendering, API server, database, service worker/PWA or offline precache;
- KTX2/Draco/Meshopt conversion, texture resizing or GLB optimization; these require a later asset-performance spec if the 25 MiB budget is exceeded;
- automated claims that the 3D imagery itself conforms to WCAG; this spec provides an equivalent ordered content interface.

## Open questions

None.

## Implementation evidence

Completed on 2026-07-17.

- `web/` is a strict TypeScript 6.0 application built with Vite 8.1 and Three.js 0.185. Its locked runtime contracts use Zod 4.4, Markdown-It 14.3 and DOMPurify 3.4; Playwright 1.61 and Vitest 4.1 own browser and unit acceptance respectively.
- Transactional asset synchronization validates the accepted spec 006 report, byte sizes, SHA-256 values, exact ordered artwork identities and semantic scene hash before publishing the three browser artifacts plus deterministic `viewer-assets.json`.
- The production viewer consumes the Blender-authored GLB directly, validates eight interactive paintings, eight route stops, eighteen colliders, two room fills and the visitor camera, and provides desktop and touch navigation, collision, passage-aware route guidance, stable deep links and the complete accessible artwork route.
- The corrected root production build reports 234,693 of 307,200 allowed gzip JavaScript bytes and 17,314,287 of 26,214,400 allowed visitor-asset bytes. A second accepted build and browser run uses the nested `/museum/` base path.
- `make check` passes 141 ordinary Python tests with the two opt-in Blender tests skipped, Ruff, MyPy, ESLint, strict TypeScript and 17 Vitest tests. These checks do not require Blender or synchronized browser assets.
- `make web-e2e` passes 14 applicable desktop/touch tests with six deliberate device/project exclusions, followed by the dedicated nested-base test. It exercises the real GLB, all eight full reviews, focus/history behaviour, responsive and reduced-motion states, WebGL failures, corridor traversal in both directions and exterior-wall blocking without unexpected console failures.
- `make blender-integration` and `make museum-integration` each pass their Blender 5.2 LTS integration test, preserving compatibility with specs 005 and 006. Browser synchronization reads but does not modify `db/` or `output/generated/`.
- Manual browser acceptance on 2026-07-17 corrected two issues: room fills are now present in the GLB instead of being dropped as unsupported AREA lights, and cross-room guidance follows the exported passage rather than pointing at a work through the separating wall.
