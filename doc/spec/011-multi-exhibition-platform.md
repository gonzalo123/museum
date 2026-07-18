# 011 — Multi-exhibition platform

Status: Done  
Depends on: 002, 003, 006, 007  
Owns: generic exhibition bundles, their static registry, multi-exhibition publication and browser selection

## Outcome

The project can build and publish any number of independent virtual exhibitions from one normalized artwork catalog. Each exhibition has a stable slug, one validated `MuseumPlan`, one self-contained browser bundle and one entry in a lightweight static registry. Adding an exhibition requires data and generated artifacts, not edits to Python or TypeScript source.

A visitor first sees a menu of published exhibitions. Selecting one lazily loads only that exhibition's manifest, content and GLB, then opens the existing Three.js visit experience. **Ninfas: cuerpo, paisaje y deseo** is migrated as the first bundle without changing its selected works, geometry, route or visitor experience.

## Context

- [Spec 002](002-local-export-catalog.md) owns the normalized `Catalog`. Version 1 of this platform uses one catalog snapshot for all exhibitions in a publication run.
- [Spec 003](003-museum-plan.md) owns the generic `MuseumPlan` schema and catalog-aware validation. Its current limits of one or two rooms and one through 24 artworks remain authoritative.
- [Spec 004](004-nymph-exhibition.md) remains the owner of the deterministic nymph plan. It becomes one consumer of this platform rather than the platform's implicit identity.
- [Spec 006](006-complete-blender-museum.md) currently produces one nymph-specific complete build. This spec generalizes its publication identity and paths but does not replace Blender as scene author.
- [Spec 007](007-threejs-viewer.md) currently validates one fixed nymph corpus from `web/public/generated/`. This spec removes those fixed corpus, room, century and build-kind assumptions while preserving integrity checks, interaction, navigation and accessibility.
- [Spec 009](009-llm-curator.md) remains a nymph revision workflow. General-purpose theme search or LLM selection from the complete catalog is not required here. Any producer may participate when it returns a valid `MuseumPlan`.
- Runtime remains fully static. There is no application server, database connection, credential, Blender process or LLM call in the browser.
- Static hosting must work below an arbitrary Vite base path without rewrite rules. Exhibition selection therefore uses `?exhibition=<slug>`; the existing `#artwork=<id>` fragment remains available for artwork deep links.

## Functional requirements

### Exhibition identity and authoring registry

- `FR-001`: Define an exhibition slug as 1–64 lowercase ASCII characters matching `^[a-z0-9]+(?:-[a-z0-9]+)*$`. The slug is the stable public identity and output directory name; title is never an identity.
- `FR-002`: Add one committed authoring registry at `exhibitions/index.json`. It is strict, versioned UTF-8 JSON and contains the ordered set of exhibition definitions available to build or publish.
- `FR-003`: Each definition contains `slug`, `status`, `summary`, `plan_path` and `cover_source`, plus optional data-owned localizations. `status` is `draft` or `published`; paths are safe repository-relative POSIX paths.
- `FR-004`: Require unique slugs and plan paths. Preserve definition array order as menu display order; do not infer order from filenames, titles, creation time or filesystem traversal.
- `FR-005`: Treat `db/`, catalog artifacts, accepted revision histories and referenced plans as read-only inputs. A build must not mutate its definition, plan, catalog or source artwork bytes.
- `FR-006`: Permit multiple definitions to reference the same catalog and artwork IDs. Each exhibition remains independent: route progress, plan version, room identity, scene and build report never leak into another exhibition.
- `FR-007`: Add the migrated `ninfas` definition as the first published entry. Its definition references the currently accepted nymph plan and existing preview source through safe relative paths.

### Generic plan-to-bundle build

- `FR-008`: Add a provider-neutral `build_exhibition` application boundary accepting an exhibition definition, exact catalog, validated plan, output root and Blender configuration.
- `FR-009`: Resolve every plan artwork against the supplied catalog and run the complete intrinsic and catalog-aware `MuseumPlan` validation before invoking Blender.
- `FR-010`: Require the plan title to be the published title and its thesis to be the published long description. The registry definition owns only the shorter menu summary and cover source.
- `FR-011`: Remove `nymph`, exact-eight-artwork, exact-room-ID and `century="XIX"` assumptions from the generic preparation, Blender build report, content and viewer asset paths. Variable counts must still satisfy spec 003 and the scene's actual semantic objects.
- `FR-012`: Preserve stable artwork, room, connection and route identities from the plan through build spec, GLB extras, browser content and reports. Joins by title, array coincidence or filename are forbidden.
- `FR-013`: Produce one self-contained output directory at `output/exhibitions/<slug>/` containing exactly the public bundle files defined by this spec. Artwork textures remain embedded in that exhibition's GLB.
- `FR-014`: Use private sibling staging and validation before atomically publishing a new bundle. A handled failure leaves no partial destination and preserves any previously accepted destination byte-for-byte.
- `FR-015`: Refuse to replace an existing bundle unless the caller supplies `--replace`. Replacement uses backup-and-rollback semantics and removes the backup only after the new bundle passes complete verification.
- `FR-016`: Make bundle bytes deterministic for identical definition, catalog, plan, Blender version and source files. Do not serialize timestamps, absolute paths, hostnames, usernames, process IDs or random UUIDs.
- `FR-017`: Building one slug must not rewrite another slug's accepted bundle. Its files and hashes remain unchanged.
- `FR-018`: Copy and validate the definition's cover image as `cover.<ext>`. Version 1 accepts PNG, JPEG or WebP raster input, requires a safe lowercase extension and publishes its exact bytes rather than transcoding them.

### Bundle manifest and integrity

- `FR-019`: Publish `exhibition-manifest.json` last inside each bundle. It is the authoritative descriptor for that exhibition's browser assets and uses schema `1.0` defined below.
- `FR-020`: The bundle contains `museum.glb`, `museum-content.json`, `complete-build-report.json`, one `cover.<ext>`, zero or more `museum-content.<language>.json` localization overlays and `exhibition-manifest.json`; no `.blend`, source plan, source catalog, standalone artwork texture, preview camera output or database page is public.
- `FR-021`: Record byte size and lowercase SHA-256 for scene, content, report, cover and every localization in the manifest. Recompute every descriptor from the final staged bytes.
- `FR-022`: Record ordered room IDs and artwork IDs in the manifest. They must equal the content, report and semantic GLB identities exactly.
- `FR-023`: Add `exhibition_slug` to generic browser content and build reports. It must equal the manifest slug and publication directory.
- `FR-024`: Version the generalized browser content and complete build report as schema `2.0`. MuseumPlan remains schema `1.0`; the existing fixed nymph browser contracts remain historical schema `1.0` inputs only.
- `FR-025`: Validate strict objects and reject unknown fields, unsafe paths, duplicate identities, non-contiguous route order, invalid hashes, mismatched counts or a manifest that describes files outside its own directory.
- `FR-026`: A bundle verifier must read all public bytes, validate all JSON schemas, recompute descriptors and cross-check manifest, report, content and GLB semantics without invoking Blender.

### Static publication registry

- `FR-027`: Add a transactional publication step that reads the committed authoring registry, selects only `published` definitions, verifies every corresponding output bundle and stages the complete browser asset tree below `web/public/generated/exhibitions/`.
- `FR-028`: Copy each verified bundle to `web/public/generated/exhibitions/<slug>/` without changing its internal bytes.
- `FR-029`: Generate `web/public/generated/exhibitions/index.json` from verified manifests and authoring summaries. This public registry contains menu metadata and relative manifest/cover descriptors, never repository source paths.
- `FR-030`: Preserve authoring registry order in the public registry. Draft definitions and unregistered output directories are not copied or exposed.
- `FR-031`: Reject publication if any published definition is missing, invalid or inconsistent. Stage and verify the complete public tree before replacing the previous tree atomically; never publish a partial set.
- `FR-032`: Permit an empty authoring registry and publish an empty public registry with no bundle directories. The browser then renders its defined empty state.
- `FR-033`: Re-running publication from identical inputs produces a byte-identical public registry and byte-identical copied bundles.

### Browser menu and selection

- `FR-034`: Render the application shell and fetch only `generated/exhibitions/index.json` on an initial URL without `exhibition`. Do not fetch any manifest, GLB, content or report while the visitor remains in the menu.
- `FR-035`: Render one accessible card per public registry entry in registry order, showing cover, title and summary with a labelled action to open the exhibition.
- `FR-036`: Selecting a card updates the same-origin URL to `?exhibition=<slug>` through the History API and starts that exhibition without a full-page navigation.
- `FR-037`: A direct URL containing a valid slug loads the registry, resolves the entry, then loads only that entry's manifest, report, content and GLB relative to `import.meta.env.BASE_URL`.
- `FR-038`: Validate sizes, SHA-256 values, JSON contracts and semantic identities before enabling **Entrar al museo**, preserving the boot guarantees from spec 007.
- `FR-039`: Refactor `MuseumApp`, the asset loader, scene parser, route manager and UI to receive selected exhibition data. No runtime module may import a nymph artwork ID, nymph room ID, fixed route length, fixed century or nymph title.
- `FR-040`: Derive route totals, room labels, artwork metadata and completion state from selected content. Navigation and interaction support every valid one- or two-room spec 003 plan.
- `FR-041`: Add an always-available **Volver a exposiciones** action. It closes dialogs, stops animation and controls, releases pointer lock, disposes the loaded Three.js scene/renderer resources, clears `exhibition` and artwork fragment state, and returns focus to the originating card when possible.
- `FR-042`: Browser back and forward reconcile menu, selected exhibition and `#artwork=<id>` state without reloading the document. An artwork fragment is valid only inside the selected exhibition.
- `FR-043`: An unknown, invalid or draft slug produces a recoverable Spanish not-found state with an action back to the menu; it must not guess a slug or load another exhibition.
- `FR-044`: A bundle integrity or WebGL failure remains an exhibition-scoped terminal load error. The visitor can return to the menu and open a different valid exhibition without refreshing.
- `FR-045`: Keep language preference global to the application. Camera, visited works, active route and open artwork are isolated per loaded exhibition and reset when leaving it.
- `FR-046`: Preserve spec 007 keyboard, touch, reduced-motion, semantic content and WCAG-oriented requirements in both menu and viewer states.
- `FR-047`: Lazy-load at most one GLB at a time and dispose the previous GLB's geometries, materials, textures and event listeners before another exhibition scene is parsed.

### Commands and compatibility

- `FR-048`: Add `museum exhibitions validate --registry exhibitions/index.json --catalog <path>` to validate definitions, referenced plans and catalog relationships without Blender or browser assets.
- `FR-049`: Add `museum exhibitions build --slug <slug> --registry exhibitions/index.json --catalog <path> [--output-root output/exhibitions] [--replace]` to build exactly one registered exhibition.
- `FR-050`: Add `museum exhibitions build-all --registry exhibitions/index.json --catalog <path> [--output-root output/exhibitions] [--replace]` to build definitions in registry order, including drafts, and stop on the first failure.
- `FR-051`: Add or adapt `make web-assets` to perform the complete transactional publication from `output/exhibitions/` to the web public tree. `make web-build` continues to publish first, then build the static application.
- `FR-052`: Keep the existing nymph-specific plan and revision commands. During this spec, the existing complete `museum build` command remains a compatibility alias for building `ninfas` and prints the canonical new command; removal requires a later spec.
- `FR-053`: Keep `make check` independent from Blender, generated bundles and network access. Schema, registry, browser menu and loader tests use synthetic fixtures.
- `FR-054`: Supersede spec 007's 25 MiB aggregate copied-asset budget with a 25 MiB limit per exhibition bundle. Keep the 300 KiB gzip application-JavaScript budget; report total publication size without imposing a fixed N-dependent cap.
- `FR-055`: Remove nymph-owned English title, thesis, room, artwork and terminology translations from TypeScript source. Exhibition translations are optional versioned data; interface chrome translations remain application source.
- `FR-056`: Support optional localization overlays referenced by an authoring definition. Version 1 permits `en` alongside the required Spanish source content, copies each verified overlay as `museum-content.<language>.json` and describes it in the bundle manifest.
- `FR-057`: Include localized menu title and summary in the public registry when a verified overlay exists. Missing localization is valid and falls back to the exhibition's Spanish source text.
- `FR-058`: When the selected UI language has an overlay, load and validate it after the base content and before enabling entry. Switching language may fetch that selected exhibition's overlay but must never fetch another exhibition's content.

## Data contracts

### Authoring registry

`exhibitions/index.json` is strict JSON with no comments:

```json
{
  "schema_version": "1.0",
  "exhibitions": [
    {
      "slug": "ninfas",
      "status": "published",
      "summary": "Ocho encuentros entre cuerpo, paisaje, deseo y acción colectiva.",
      "plan_path": "output/history/nymphs/v0002/museum-plan.json",
      "cover_source": "exhibitions/ninfas/cover.png",
      "localizations": {
        "en": {
          "summary": "Eight encounters with body, landscape, desire and collective action.",
          "content_path": "exhibitions/ninfas/locales/en.json"
        }
      }
    }
  ]
}
```

Invariants:

- objects are strict and paths are safe repository-relative POSIX paths without `.` or `..` segments;
- `summary` is normalized non-empty text of at most 280 Unicode code points;
- the registry order is editorial and stable;
- a referenced plan is parsed as MuseumPlan `1.0` and validated against the exact catalog supplied to the command;
- localization keys are unique lowercase BCP 47 language tags supported by the browser, and localization paths are safe and unique;
- `status` affects publication only; draft exhibitions remain buildable.

### ExhibitionManifest

`output/exhibitions/<slug>/exhibition-manifest.json`:

```json
{
  "schema_version": "1.0",
  "exhibition_slug": "ninfas",
  "plan_version": 2,
  "title": "Ninfas: cuerpo, paisaje y deseo",
  "thesis": "<complete plan thesis>",
  "room_ids": ["bodies-of-nature", "desire-and-response"],
  "artwork_ids": ["<IDs in route order>"],
  "semantic_scene_sha256": "<64 lowercase hex>",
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
  "cover": {
    "path": "cover.png",
    "size": 483120,
    "sha256": "<64 lowercase hex>"
  },
  "localizations": {
    "en": {
      "path": "museum-content.en.json",
      "size": 19420,
      "sha256": "<64 lowercase hex>"
    }
  }
}
```

Artifact paths are safe single filenames. `room_ids` follow plan room order; `artwork_ids` follow visitor route order. Counts are derived, not serialized independently.

### Public ExhibitionRegistry

`web/public/generated/exhibitions/index.json`:

```json
{
  "schema_version": "1.0",
  "exhibitions": [
    {
      "slug": "ninfas",
      "title": "Ninfas: cuerpo, paisaje y deseo",
      "summary": "Ocho encuentros entre cuerpo, paisaje, deseo y acción colectiva.",
      "room_count": 2,
      "artwork_count": 8,
      "manifest": {
        "path": "ninfas/exhibition-manifest.json",
        "size": 1874,
        "sha256": "<64 lowercase hex>"
      },
      "cover": {
        "path": "ninfas/cover.png",
        "size": 483120,
        "sha256": "<64 lowercase hex>"
      },
      "localizations": {
        "en": {
          "title": "Nymphs: Body, Landscape, and Desire",
          "summary": "Eight encounters with body, landscape, desire and collective action."
        }
      }
    }
  ]
}
```

Registry paths contain exactly `<slug>/<safe filename>`. Counts are copied from verified manifests. The registry contains no status because every entry is published.

### Generic browser content `2.0`

The content contract retains spec 006 artwork and route metadata and changes its exhibition-level assumptions:

- `schema_version="2.0"` and required `exhibition_slug`;
- one or two ordered rooms with arbitrary valid unique slug IDs;
- zero or one connection according to the MuseumPlan topology;
- one through 24 route entries and artworks, with complete one-to-one ordered identity;
- any non-empty normalized century supported by the catalog rather than only `XIX`;
- route order contiguous from 1 through the actual artwork count;
- entrance and connection IDs reference the serialized rooms;
- every artwork retains a non-empty title, author, review and one valid display image as required by the complete visitor build.

The Python producer and TypeScript Zod consumer implement equivalent strict contracts and share cross-language JSON fixtures.

### ExhibitionLocalization

An optional `museum-content.<language>.json` is a strict overlay rather than another structural source of truth:

```json
{
  "schema_version": "1.0",
  "exhibition_slug": "ninfas",
  "language": "en",
  "title": "Nymphs: Body, Landscape, and Desire",
  "thesis": "<translated complete thesis>",
  "rooms": [
    { "id": "bodies-of-nature", "title": "Bodies of nature" }
  ],
  "artworks": [
    {
      "id": "<stable artwork ID>",
      "title": "<translated title>",
      "author": "<display author>",
      "styles": [],
      "deities": [],
      "mortals": [],
      "museum": null,
      "review_markdown": "<translated complete review>"
    }
  ]
}
```

Room and artwork arrays must contain every base-content identity exactly once and in base order. The overlay cannot change route, placement, counts, images, scene identity or any other structural field. All display strings follow the same normalization and Markdown safety rules as base content. The browser merges only these localized display fields by stable ID and otherwise retains the verified base content.

## Interfaces

### Source and generated layout

```text
exhibitions/
├── index.json
└── ninfas/
    └── locales/
        └── en.json

output/
└── exhibitions/
    ├── ninfas/
    │   ├── exhibition-manifest.json
    │   ├── museum.glb
    │   ├── museum-content.json
    │   ├── complete-build-report.json
    │   └── cover.png
    └── <another-slug>/
        └── ...

web/public/generated/
└── exhibitions/
    ├── index.json
    ├── ninfas/
    │   └── ...
    └── <another-slug>/
        └── ...
```

Generated output and web-public assets remain ignored except for existing placeholder files.

### Browser URL state

| URL | State |
|---|---|
| `<base>/` | exhibition menu |
| `<base>/?exhibition=ninfas` | selected exhibition boot or viewer |
| `<base>/?exhibition=ninfas#artwork=<id>` | selected exhibition with artwork dialog after validation |

Unknown query parameters are preserved when safely using History API. Duplicate `exhibition` parameters, an empty value or a value outside the slug grammar are invalid selection state.

### Python boundary

Suggested package structure:

```text
src/exhibitions/
├── __init__.py
├── models.py
├── repository.py
├── build.py
├── manifest.py
├── publish.py
└── verify.py
```

Existing catalog, planning and Blender modules remain the owners of their lower-level contracts. The new package coordinates them and must not duplicate their validation logic.

### Browser boundary

Suggested additions and changes:

```text
web/src/
├── exhibition-registry.ts
├── exhibition-menu.ts
├── selection.ts
├── asset-loader.ts
├── app.ts
└── contracts.ts
```

Registry parsing, URL state, asset loading and menu DOM behaviour remain independently unit-testable without WebGL.

## Failure behaviour

- Registry/definition failures use stable `EXHIBITION_REGISTRY_*` codes and exit non-zero before Blender or publication writes.
- Plan/catalog failures retain the owning spec 003 validation codes and identify the exhibition slug in bounded diagnostics.
- Build failures retain the previous accepted bundle, remove owned staging/backup paths and do not update public assets.
- `--slug` not present in the authoring registry fails with `EXHIBITION_NOT_FOUND`; a draft slug remains buildable.
- A missing or invalid cover fails before Blender invocation.
- Publication failure leaves the complete prior `web/public/generated/exhibitions/` tree byte-identical.
- Browser registry failure displays a terminal application error because no safe menu can be shown.
- Browser failure after selecting one exhibition is scoped to that selection and always offers a return to the already validated menu.
- Diagnostics never include raw database content, complete reviews, credentials or absolute machine paths.

## Acceptance criteria

- `AC-001`: A clean checkout contains a strict `exhibitions/index.json` with `ninfas` as its first published definition.
- `AC-002`: `museum exhibitions validate` accepts the migrated nymph definition against the canonical catalog without Blender or network access.
- `AC-003`: Two synthetic valid plans using different slugs, room IDs, artwork counts and centuries build into isolated verified bundles.
- `AC-004`: Adding the second exhibition requires only a registry entry, a valid plan and cover; no Python or TypeScript source edit is needed.
- `AC-005`: Rebuilding one exhibition with `--replace` changes no byte beneath any sibling exhibition directory.
- `AC-006`: Publication produces a deterministic ordered public registry containing only published definitions and copies exactly their verified bundles.
- `AC-007`: A failed second build or publication leaves the previously accepted output and browser-public trees byte-identical.
- `AC-008`: Opening the application menu fetches the public registry and cover images but no GLB, content, report or manifest.
- `AC-009`: Selecting each of two cards loads only that exhibition and shows its own title, rooms, route and artworks.
- `AC-010`: Browser back returns from a selected exhibition to the menu; forward restores it; a direct `?exhibition=<slug>#artwork=<id>` URL restores the valid artwork dialog.
- `AC-011`: Unknown, draft and syntactically invalid slugs show a recoverable not-found state and never load another GLB.
- `AC-012`: Tampering with any manifest-described byte prevents entry to that exhibition while the menu and another valid exhibition remain usable.
- `AC-013`: Leaving one exhibition disposes its Three.js resources and resets visit state before a second scene is loaded.
- `AC-014`: The migrated nymph bundle preserves the exact accepted plan title, thesis, two rooms, eight ordered artwork IDs, final artwork and visitor route.
- `AC-015`: Existing desktop, touch, keyboard, accessible route drawer and artwork-dialog E2E checks pass for `ninfas` through its new selected URL.
- `AC-016`: `make check` passes without Blender, generated bundles, network access or provider credentials.
- `AC-017`: `make web-build` publishes the verified registry and produces a fully static Vite build deployable below a nested base path.
- `AC-018`: Ninfas English content is migrated from TypeScript constants into a valid `en` localization overlay; switching language preserves its current translated visitor content without embedding exhibition IDs or prose in runtime source.
- `AC-019`: Production checks enforce 25 MiB per exhibition bundle and the existing application JavaScript budget while allowing the aggregate publication size to grow with N.

## Test cases

- Unit-test slug, safe-path, summary, uniqueness, status and strict unknown-field validation for both registries.
- Unit-test generalized Python and Zod content contracts with one-room/one-artwork and two-room/24-artwork boundaries plus invalid counts, topology and route order.
- Unit-test manifest descriptor validation, directory containment and every cross-artifact identity mismatch.
- Unit-test URL parsing/serialization for menu, selection, artwork fragments, duplicates, browser history and nested Vite base paths.
- Unit-test menu rendering, empty registry, image failure, keyboard activation, focus return and recoverable selected-exhibition errors without WebGL.
- Integration-test two definitions sharing one catalog, independent bundle builds, `--replace`, sibling preservation and deterministic registry publication.
- Integration-test interrupted or injected failures at staging, Blender completion, manifest write, bundle replacement and public-tree replacement boundaries.
- Cross-language fixture-test generic browser content and manifests in Python and TypeScript.
- Cross-language fixture-test complete localization overlays plus missing, extra, reordered and mismatched room/artwork identities.
- E2E-test an empty menu, a two-exhibition menu, lazy GLB requests, direct selection URL, artwork deep link, switching exhibitions and back/forward navigation.
- Run the complete existing nymph build and viewer regression suite against the migrated bundle.

## Implementation sequence

1. Introduce authoring models, generic build identity and synthetic cross-language fixtures without changing the current nymph path.
2. Generalize Blender preparation, complete reports and browser content to schema `2.0`; keep the nymph plan unchanged.
3. Add isolated bundle staging, manifests, verification and the new CLI commands.
4. Add transactional multi-bundle web publication and the public registry.
5. Add browser registry loading, menu, URL selection and selected asset base paths.
6. Remove nymph constants from generic browser/runtime modules and make route/count logic data-driven.
7. Migrate `ninfas`, retain the compatibility build alias and run full Python, Blender and browser regression gates.

Each step lands with its unit and integration coverage. Steps 1–4 may use synthetic exhibitions; step 7 is the acceptance gate for the real museum.

## Out of scope

- A live database, REST/GraphQL API, server-rendered application or runtime catalog query.
- An administration UI for creating, editing, ordering or publishing exhibitions.
- General-purpose LLM selection of artworks from a natural-language theme; this requires a separate curation spec built on the generic boundary.
- More than two rooms, multiple floors, arbitrary room graphs, elevators, stairs or outdoor scenes.
- Reusing one GLB while dynamically swapping artwork textures, walls or geometry between exhibitions.
- Concurrent writers, remote object storage, CDN invalidation, authentication, authorization, analytics, comments or visitor progress accounts.
- Automatic cover composition or raster transcoding.
- Deleting accepted source plans, histories or output bundles through the new CLI.

## Open questions

None.
