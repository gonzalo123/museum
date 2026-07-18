# Implementation specs

PoC status: **Complete**. Specs 001–009, 011 and 012 are done; 010 is explicitly excluded.

These specs turn the project vision into small, ordered implementation contracts. The [project prompt](../ai_museum_codex_prompt.md) explains the complete experiment; this directory defines what is built next and how completion is verified.

## Working agreement

- Each requirement has one owning spec. Other documents link to it rather than restating it.
- Implement specs in dependency order unless a spec explicitly says it can run in parallel.
- A spec moves to `Ready` only when its blocking decisions and acceptance criteria are explicit.
- A spec moves to `In progress` when implementation starts.
- A spec moves to `Done` only when all acceptance checks pass and the implementation documentation is current.
- Material scope changes update the owning spec before or together with the code change.
- `db/` is read-only source material. Generated files belong under `output/`.

## Status vocabulary

| Status | Meaning |
|---|---|
| `Draft` | Direction exists, but decisions or acceptance criteria remain open. |
| `Ready` | Implementable without further product or architecture decisions. |
| `In progress` | Code is actively being implemented. |
| `Done` | Acceptance checks pass and required documentation is updated. |

## Roadmap

| Spec | Status | Depends on | Deliverable |
|---|---|---|---|
| [001 — Project foundation](001-project-foundation.md) | Done | — | Runnable Python package, CLI shell and quality commands |
| [002 — Local export catalog](002-local-export-catalog.md) | Done | 001 | `catalog.json` and `import-report.json` from `db/` |
| [003 — Museum plan](003-museum-plan.md) | Done | 002 | Validated declarative `MuseumPlan` contract |
| [004 — Nymph exhibition](004-nymph-exhibition.md) | Done | 003 | Deterministic two-room, eight-work plan |
| [005 — Blender vertical slice](005-blender-vertical-slice.md) | Done | 004 | One Blender room containing two paintings |
| [006 — Complete Blender museum](006-complete-blender-museum.md) | Done | 004, 005 | Complete `.blend`/GLB exhibition and accessible viewer content |
| [007 — Three.js viewer](007-threejs-viewer.md) | Done | 006 | Navigable and interactive browser experience |
| [008 — Plan revisions](008-plan-revisions.md) | Done | 003, 004, 006 | Immutable plan history and semantic JSON/Markdown diffs |
| [009 — LLM curator](009-llm-curator.md) | Done | 003, 004, 008 | LLM-generated, validated and reviewable nymph plan revision |
| ~~010 — Live Notion source~~ | Excluded | 002 | Deliberately excluded; the PoC uses the local Notion export in `db/` |
| [011 — Multi-exhibition platform](011-multi-exhibition-platform.md) | Done | 002, 003, 006, 007 | Generic exhibition bundles, static registry and browser selection menu |
| [012 — AI exhibition discovery CLI](012-ai-exhibition-discovery-cli.md) | Done | 002, 003, 008, 009, 011 | Bedrock research, proposal iteration and accepted draft materialization |

`Planned`, `Future` and `Excluded` are roadmap labels, not implementation statuses. `Excluded` records an explicit scope decision and is not pending work. Create each planned spec from [_template.md](_template.md) before moving it to `Draft` or `Ready`.

## Current checkpoint

Specs `001` through `009`, `011` and `012` are complete. Spec 010 is explicitly excluded. The local catalog checkpoint is available through:

```bash
uv run museum import --source notion-export --path db
```

It discovers the complete export, produces a normalized catalog, reports data-quality issues and identifies the 190 nineteenth-century works without requiring Blender, Node.js, an LLM or Notion credentials.

The MuseumPlan contract from `003`, deterministic nymph plan from `004` and external Blender boundary from `005` are implemented. `make blender-slice` retains its inspectable one-room regression artifact. `museum build` publishes the complete two-room exhibition with all eight works, an open traversable corridor, stable interactive GLB identities, full accessible content and three previews, including compatible later revisions of the fixed nymph corpus. [Spec 007](007-threejs-viewer.md) adds the static, accessible Three.js visitor that consumes these Blender-owned assets, validates their contracts and supports desktop and touch navigation. [Spec 008](008-plan-revisions.md) adds strict immutable linear histories, pinned catalog identity, exhaustive integrity verification and deterministic semantic JSON/Markdown diffs. [Spec 009](009-llm-curator.md) generated and repaired a real Sonnet 5 proposal, accepted it as immutable revision `v0002`, and rebuilt the complete museum and viewer from that revision.

[Spec 011](011-multi-exhibition-platform.md) adds isolated generic bundles derived from the shared catalog, a deterministic public exhibition registry, a lazy-loading selection menu and the migrated Ninfas exhibition as its first published entry.

[Spec 012](012-ai-exhibition-discovery-cli.md) adds Bedrock-assisted catalog research, immutable proposal alternatives and explicit transactional acceptance into the multi-exhibition authoring registry.
