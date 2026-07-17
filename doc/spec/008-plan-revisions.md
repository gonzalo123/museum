# 008 — Plan revisions

Status: Done  
Depends on: 003, 004, 006  
Owns: immutable MuseumPlan history, integrity verification and deterministic semantic diffs

## Outcome

The application can initialize a local history from an accepted `MuseumPlan`, register later validated plans as immutable linear revisions and explain every change in deterministic JSON and human-readable Markdown. Each revision pins its exact plan bytes, parent plan hash and catalog hash. A failed, interrupted or concurrent write cannot leave a partial history or silently replace an accepted revision.

This spec provides the safe boundary required by a future curator: a human-authored file or spec 009 may propose a candidate plan, but only this revision service may accept it into history. Acceptance validates the complete MuseumPlan intrinsically and against the pinned catalog before publication.

## Context

- [Spec 003](003-museum-plan.md) owns MuseumPlan schema `1.0`, `plan_version` and intrinsic/contextual validation. This spec does not weaken or duplicate those rules.
- [Spec 004](004-nymph-exhibition.md) owns the deterministic version-1 nymph plan. The first POC history is initialized from `output/museum-plan.v1.json` with history ID `nymphs`.
- [Spec 006](006-complete-blender-museum.md) deliberately accepts the fixed version-1 exhibition. Registering a valid revision does not claim that the existing Blender adapter can build changed geometry; downstream compatibility is a separate concern.
- Plans contain stable room, connection and artwork IDs. Diffs use those identities rather than array positions or titles.
- `plan_version` is the monotonically increasing revision number within one history. MuseumPlan `schema_version` remains `1.0`; a schema migration is not a plan revision.
- Histories are generated artifacts below `output/`. `db/`, catalog input and candidate plans are read-only.
- Version 1 of this feature supports one local, linear history at a time per history directory. There are no branches, merges, tags, remote synchronization or deletion.
- No timestamp, username, hostname, PID, absolute path or VCS metadata is persisted. Identical accepted inputs and messages produce identical history artifacts.

## Functional requirements

### History initialization and identity

- `FR-001`: Add strict Pydantic v2 contracts for revision history schema `1.0`, rejecting every unknown field.
- `FR-002`: Identify a history with a caller-supplied slug matching `^[a-z][a-z0-9-]{0,62}$`; default the POC CLI history ID to `nymphs`.
- `FR-003`: Initialize only from a valid MuseumPlan with schema `1.0` and `plan_version=1`.
- `FR-004`: Validate the initial plan intrinsically and with `PlanValidator` against the supplied strict Catalog before writing history.
- `FR-005`: Pin the exact supplied catalog byte size and lowercase SHA-256 in the manifest. Later writes require the same catalog bytes.
- `FR-006`: Canonically serialize the validated initial plan rather than copying arbitrary whitespace or key ordering from its source file.
- `FR-007`: Publish the first plan as `revisions/museum-plan.v0001.json` and set `latest_version` to 1.
- `FR-008`: Require a non-empty, trimmed, single-line revision message of at most 160 Unicode code points. The default initialization message is `Initial accepted plan`.
- `FR-009`: Refuse initialization when the destination exists as a file, directory or symbolic link. Initialization never merges with or repairs an existing history.
- `FR-010`: Persist no source plan path, catalog path, created time or machine-specific value.

### Immutable linear revisions

- `FR-011`: Add a candidate only after verifying the complete existing history, pinned catalog and candidate plan.
- `FR-012`: Require candidate schema `1.0` and `plan_version = latest_version + 1`, with a maximum supported history version of 9999.
- `FR-013`: Require the candidate to pass both intrinsic MuseumPlan validation and catalog-aware `PlanValidator` validation before diffing or staging.
- `FR-014`: Use the current latest revision as the only permitted parent. Reject stale-base, skipped-version, branch and rewrite attempts.
- `FR-015`: Pin `parent_version` and the exact parent plan SHA-256 in every revision entry after version 1.
- `FR-016`: Publish canonical plan bytes under `revisions/museum-plan.vNNNN.json`; a version path and its bytes are immutable once accepted.
- `FR-017`: Reject a candidate with no semantic change after excluding schema/version metadata and normalizing fields whose order is not meaningful.
- `FR-018`: Preserve all previous revision, diff and manifest-referenced artifact bytes when adding a revision.
- `FR-019`: Append one manifest entry, advance `latest_version` by exactly one and keep manifest entries in contiguous ascending version order.
- `FR-020`: Provide no command to amend messages, replace plans, renumber revisions, delete history, prune artifacts or move `latest_version` backward.
- `FR-021`: Treat a different catalog size or hash as a different validation universe and reject it. Starting a new history is required for a different catalog snapshot.
- `FR-022`: Candidate acceptance performs no Blender invocation, web build, asset copy, network access or LLM call.

### History integrity

- `FR-023`: Verify the manifest schema, canonical self-hash, history ID, latest version, contiguous revision sequence, parent chain and allowed relative paths on every command.
- `FR-024`: Recompute size and SHA-256 for every manifest-referenced plan and diff artifact before any write and before returning trusted list/diff output.
- `FR-025`: Parse every stored plan as MuseumPlan and require its `plan_version`, schema and canonical serialization to match its revision entry and stored bytes.
- `FR-026`: Recompute each stored adjacent JSON diff from its two plans and require semantic equality with the published diff.
- `FR-027`: Regenerate each stored Markdown diff from its JSON diff and require byte equality with the published Markdown.
- `FR-028`: Reject absolute paths, empty segments, `.`/`..`, backslashes, percent-encoded traversal, NUL characters and any path resolving outside the history root.
- `FR-029`: Reject symbolic links for the history root, manifest, revision directories and every referenced artifact. Regular files and directories are required.
- `FR-030`: Treat a changed revision message in the manifest, even with intact artifact hashes, as an integrity failure because the manifest is part of accepted history metadata.
- `FR-031`: Do not silently repair, normalize or rewrite a history that fails integrity verification.

### Semantic plan diff

- `FR-032`: Produce strict `PlanDiff` JSON schema `1.0` for any two distinct revisions in the same verified history.
- `FR-033`: Pin history ID, from/to version and from/to plan SHA-256 in every diff.
- `FR-034`: Ignore `schema_version` and `plan_version` as domain changes; the diff header already records revision identity.
- `FR-035`: Compare top-level title, thesis, entrance room and the complete normalized ExhibitionRequest.
- `FR-036`: Treat `required_artwork_ids` and `excluded_artwork_ids` as sets for comparison; list reordering alone is not a semantic change.
- `FR-037`: Compare rooms by stable room ID. Report add/remove and fixed-field changes for title, dimensions and atmosphere; report room-list reordering explicitly.
- `FR-038`: Compare artwork placements by stable artwork ID after flattening them across rooms. Report selection add/remove, room moves and changes to wall, position, width, centre height, lighting, label and focal intent.
- `FR-039`: Ignore placement-list reordering because spec 003 declares it non-semantic.
- `FR-040`: Compare connections by stable connection ID. Report add/remove and changes to endpoint room, wall, position and doorway width.
- `FR-041`: Compare the authoritative visitor route by stable artwork ID. Report route addition/removal, room change and old/new one-based route order.
- `FR-042`: Classify plan/request value changes as `replace`, entity appearance/disappearance as `add`/`remove`, spatial relocation as `move` and explicit sequence changes as `reorder`.
- `FR-043`: Preserve complete before/after JSON values without copied catalog metadata or display titles resolved from the catalog.
- `FR-044`: Compare validated numeric values exactly. The geometry tolerance from spec 003 determines validity, not whether a persisted numeric change is reported.
- `FR-045`: Sort changes deterministically by category order `plan`, `request`, `room`, `artwork`, `connection`, `route`; then stable entity ID, fixed field order and change kind.
- `FR-046`: Include total and per-category change counts. Counts must equal the serialized change list and contain zeroes for unchanged categories.
- `FR-047`: Generate the same semantic result for adjacent and non-adjacent revision pairs; persisted diff artifacts exist only for adjacent parent/child pairs. A reverse diff swaps before/after, converts `add` to `remove` and vice versa, and retains the applicable `replace`, `move` or `reorder` kind.

### Readable Markdown diff

- `FR-048`: Generate deterministic UTF-8 Markdown for every adjacent diff with heading, revision/hash metadata, summary and one section per changed category.
- `FR-049`: Render each change with kind, stable identity, field, before and after values. Added/removed entity snapshots remain complete.
- `FR-050`: Escape pipes, backticks, angle brackets, backslashes and line breaks so plan text cannot corrupt tables or introduce raw HTML.
- `FR-051`: Render null, booleans, numbers, arrays and objects with deterministic JSON notation; preserve non-ASCII text and do not truncate thesis or prompt values.
- `FR-052`: Omit empty category sections while keeping the complete zero-inclusive summary.
- `FR-053`: End JSON and Markdown artifacts with one newline and include no ANSI color, terminal width wrapping or locale-dependent formatting.

### Transactionality and concurrency

- `FR-054`: Acquire an exclusive empty sibling lock file before initialization or revision addition. A pre-existing lock fails with `HISTORY_BUSY` and is never overwritten.
- `FR-055`: Stage a complete prospective history in a sibling temporary directory on the same filesystem.
- `FR-056`: Copy only already verified current artifacts into staging, add the new canonical plan and adjacent JSON/Markdown diff, then write the new manifest last inside staging.
- `FR-057`: Validate the complete staged history using the normal reader before publication.
- `FR-058`: Publish with backup-and-rollback directory replacement semantics. Any failure restores the previous history byte-for-byte and removes staging/backup directories.
- `FR-059`: Always remove a lock acquired by the current process in `finally`. A lock left by a crashed process requires explicit operator inspection and manual removal; the application does not guess that it is stale.
- `FR-060`: `list` and `diff` are read-only, acquire no writer lock and create no cache or temporary artifact below the history root.

### Compatibility and observability

- `FR-061`: Leave `output/museum-plan.v1.json` and existing CLI/build defaults unchanged. History initialization reads it but does not move or replace it.
- `FR-062`: Do not change MuseumPlan schema `1.0`, `PlanValidator`, deterministic curator output or the accepted spec 006 artifact contract.
- `FR-063`: State explicitly in CLI output that revision acceptance verifies MuseumPlan validity, not compatibility with a fixed Blender exhibition adapter.
- `FR-064`: Emit concise deterministic diagnostics without plan bodies, thesis text, prompts, absolute machine paths or stack traces.
- `FR-065`: Add revision commands and documentation without adding runtime dependencies.
- `FR-066`: Keep ordinary `make check` history-independent; it must not require generated history, catalog artifacts, Blender, Node.js, network or credentials.

## Data contracts

All serialized objects are strict Pydantic models with `extra="forbid"`. SHA-256 values are exactly 64 lowercase hexadecimal characters; byte sizes are non-negative integers. JSON serialization uses UTF-8, non-ASCII preservation, two-space indentation and one final newline.

### RevisionHistoryManifest

Default path: `output/plans/nymphs/manifest.json`.

```json
{
  "schema_version": "1.0",
  "manifest_sha256": "<hash of the canonical manifest payload without this field>",
  "history_id": "nymphs",
  "plan_schema_version": "1.0",
  "catalog": {
    "size": 123456,
    "sha256": "<64 lowercase hex>"
  },
  "latest_version": 2,
  "revisions": [
    {
      "version": 1,
      "parent_version": null,
      "parent_plan_sha256": null,
      "message": "Initial accepted plan",
      "plan": {
        "path": "revisions/museum-plan.v0001.json",
        "size": 4279,
        "sha256": "<64 lowercase hex>"
      },
      "diff_from_parent": null
    },
    {
      "version": 2,
      "parent_version": 1,
      "parent_plan_sha256": "<revision 1 plan hash>",
      "message": "Clarify the transition into the second room",
      "plan": {
        "path": "revisions/museum-plan.v0002.json",
        "size": 4312,
        "sha256": "<64 lowercase hex>"
      },
      "diff_from_parent": {
        "from_version": 1,
        "to_version": 2,
        "json": {
          "path": "diffs/v0001-to-v0002.json",
          "size": 1672,
          "sha256": "<64 lowercase hex>"
        },
        "markdown": {
          "path": "diffs/v0001-to-v0002.md",
          "size": 1134,
          "sha256": "<64 lowercase hex>"
        }
      }
    }
  ]
}
```

Manifest invariants:

- revision 1 has null parent and diff; every later revision has both;
- versions equal `[1, 2, ..., latest_version]` exactly;
- parent version is `version - 1` and parent hash equals the preceding plan descriptor;
- plan filenames and embedded `plan_version` use the same zero-padded version;
- adjacent diff descriptors use the exact parent/child versions;
- paths are unique, canonical POSIX paths below `revisions/` or `diffs/`;
- no unreferenced regular file may exist below those two directories;
- `manifest_sha256` equals the SHA-256 of deterministic manifest JSON with only that field omitted; the hash payload uses the same non-ASCII, indentation and final-newline policy as stored JSON.

### PlanDiff

```json
{
  "schema_version": "1.0",
  "history_id": "nymphs",
  "from_revision": {
    "version": 1,
    "plan_sha256": "<64 lowercase hex>"
  },
  "to_revision": {
    "version": 2,
    "plan_sha256": "<64 lowercase hex>"
  },
  "summary": {
    "total": 2,
    "plan": 1,
    "request": 0,
    "room": 0,
    "artwork": 0,
    "connection": 0,
    "route": 1
  },
  "changes": [
    {
      "category": "plan",
      "kind": "replace",
      "entity_id": "museum",
      "field": "thesis",
      "before": "Previous thesis",
      "after": "Revised thesis"
    },
    {
      "category": "route",
      "kind": "reorder",
      "entity_id": "f6a1f95c4a144aa893febcc1f365ef4f",
      "field": "order",
      "before": 5,
      "after": 6
    }
  ]
}
```

`before` and `after` accept JSON null, boolean, number, string, array or object. For entity `add`, `before` is null; for `remove`, `after` is null. A nullable field replacement such as `final_artwork_id` still uses `kind="replace"`, so null is unambiguous.

Canonical fields and identities:

| Category | Entity ID | Fixed field order |
|---|---|---|
| `plan` | `museum` | `title`, `thesis`, `entrance_room_id`, `rooms.order` |
| `request` | `request` | `prompt`, `century`, `artwork_count`, `room_count`, `required_artwork_ids`, `excluded_artwork_ids`, `final_artwork_id` |
| `room` | room ID | `entity`, `title`, `dimensions.width`, `dimensions.depth`, `dimensions.height`, `atmosphere.mood`, `atmosphere.ambient_brightness`, `atmosphere.light_temperature` |
| `artwork` | artwork ID | `entity`, `room_id`, `wall`, `position`, `display_width`, `center_height`, `lighting`, `show_label`, `focal_point` |
| `connection` | connection ID | `entity`, `from.room_id`, `from.wall`, `from.position`, `to.room_id`, `to.wall`, `to.position`, `doorway_width` |
| `route` | artwork ID | `entity`, `room_id`, `order` |

Room add/remove snapshots exclude their nested artwork list because artwork changes are independently keyed and reported. Placement snapshots include `room_id`. Connection endpoint direction remains meaningful and is not normalized by unordered room pair. Route order is one-based.

### Stored Markdown

The adjacent Markdown artifact has this stable section order:

```text
# Plan diff v0001 → v0002

History: `nymphs`
From: `v0001` (`<hash>`)
To: `v0002` (`<hash>`)

## Summary
...

## Plan
...
```

Only changed category sections follow the summary. Hashes are complete, not abbreviated.

## Interfaces

### Repository layout

```text
output/plans/nymphs/
├── manifest.json
├── revisions/
│   ├── museum-plan.v0001.json
│   └── museum-plan.v0002.json
└── diffs/
    ├── v0001-to-v0002.json
    └── v0001-to-v0002.md
```

The history directory is the aggregate transaction boundary. Its parent may temporarily contain a hidden lock, staging directory and backup during a write; none may remain after success or a handled failure.

### CLI

Initialize:

```bash
uv run museum revisions init \
  --history output/plans/nymphs \
  --history-id nymphs \
  --plan output/museum-plan.v1.json \
  --catalog output/catalog.json \
  --message "Initial accepted plan"
```

Success:

```text
Initialized plan history "nymphs" at revision 1.
Plan SHA-256: <64 lowercase hex>
History: output/plans/nymphs
Blender adapter compatibility was not evaluated.
```

Add a candidate whose embedded `plan_version` is 2:

```bash
uv run museum revisions add \
  --history output/plans/nymphs \
  --candidate proposals/museum-plan.v2.json \
  --catalog output/catalog.json \
  --message "Clarify the transition into the second room"
```

Success identifies the accepted version, full plan hash, JSON diff path and Markdown diff path, then prints the same Blender-compatibility caveat.

List a verified history:

```bash
uv run museum revisions list --history output/plans/nymphs
```

Output uses one deterministic line per revision:

```text
v0001 <full-plan-sha256> Initial accepted plan
v0002 <full-plan-sha256> Clarify the transition into the second room
```

Render a verified adjacent or non-adjacent diff to standard output:

```bash
uv run museum revisions diff \
  --history output/plans/nymphs \
  --from 1 \
  --to 2 \
  --format markdown
```

`--format` accepts `markdown` or `json` and defaults to `markdown`. Both versions are required, must differ and may be supplied in either direction; reversing them swaps before/after values, reverses add/remove kinds and re-sorts the resulting changes canonically. The read-only command never writes an output file.

Exit codes:

- `0`: command completed and all relevant integrity/validation checks passed;
- `1`: expected input, schema, validation, integrity, lock or transaction failure;
- standard `argparse` usage code: invalid syntax, subcommand, choice or missing argument.

### Python boundary

Suggested structure:

```text
src/virtual_museum/planning/revisions/
├── __init__.py
├── models.py
├── diff.py
├── markdown.py
├── repository.py
└── service.py
```

- models own strict serialized contracts only;
- diff owns pure MuseumPlan-to-PlanDiff comparison;
- Markdown rendering is a pure function of PlanDiff;
- repository owns safe paths, hashing, integrity reads, locks and transactional publication;
- service owns initialize/add orchestration plus MuseumPlan/Catalog validation;
- CLI owns parsing and concise presentation only.

The pure diff API accepts two validated MuseumPlan values plus their pinned revision identities. It performs no filesystem reads and is independently unit-testable.

## Failure behaviour

Expected diagnostics begin with `Plan revision failed:` and one stable code/message line. They expose only caller-provided relative arguments or safe artifact-relative paths.

| Code | Meaning |
|---|---|
| `HISTORY_NOT_FOUND` | History root or manifest does not exist. |
| `HISTORY_ALREADY_EXISTS` | Initialization destination already exists. |
| `HISTORY_BUSY` | The exclusive sibling writer lock already exists. |
| `HISTORY_SCHEMA_ERROR` | Manifest or diff fails its strict contract. |
| `HISTORY_INTEGRITY_ERROR` | Hash, size, canonical bytes, chain, regenerated diff or Markdown differs. |
| `HISTORY_PATH_ERROR` | An unsafe path, symlink, unexpected or escaped artifact is present. |
| `CATALOG_MISMATCH` | Catalog is invalid or differs from the pinned size/hash. |
| `PLAN_SCHEMA_ERROR` | Initial or candidate JSON is not a strict MuseumPlan. |
| `PLAN_VALIDATION_ERROR` | PlanValidator rejects one or more catalog/geometry rules. |
| `REVISION_MESSAGE_ERROR` | Revision message is blank, multiline, too long or contains controls. |
| `REVISION_VERSION_ERROR` | Initial/candidate version is not the required contiguous value. |
| `REVISION_NO_CHANGES` | Candidate changes only revision metadata or non-semantic ordering. |
| `REVISION_RANGE_ERROR` | Requested diff versions are absent or equal. |
| `REVISION_TRANSACTION_ERROR` | Staging, staged validation, publication or rollback fails. |

Additional behaviour:

- collect and print all `PlanValidator` errors in its existing deterministic order;
- never create a history when initialization input fails;
- never create plan/diff files when candidate validation or no-change detection fails;
- an integrity failure blocks list, diff and add rather than returning partially trusted data;
- a failed add leaves the previously accepted history byte-for-byte unchanged;
- source plan, candidate, catalog, `output/museum-plan.v1.json`, `db/`, Blender outputs and browser outputs remain unchanged;
- unexpected programming exceptions are not converted into success.

## Acceptance criteria

- `AC-001`: Initialization validates the real version-1 nymph plan and catalog, then publishes the exact documented layout and strict manifest.
- `AC-002`: Initial and candidate source files remain unchanged; stored plans use canonical deterministic serialization.
- `AC-003`: Manifest entries, plan filenames and embedded plan versions form a contiguous 1-based sequence.
- `AC-004`: A valid version-2 candidate against the pinned catalog is accepted with correct parent version/hash and both adjacent diff artifacts.
- `AC-005`: Repeated construction of the same history from equal inputs/messages produces byte-identical manifest, plan and diff artifacts.
- `AC-006`: Existing history files remain byte-identical after each successful append.
- `AC-007`: Existing destination, wrong initial version, skipped/repeated candidate version, different catalog and no-op candidate fail without publication.
- `AC-008`: Intrinsic and contextual candidate failures report deterministic errors and preserve history.
- `AC-009`: Tampering independently with manifest metadata, any plan, JSON diff or Markdown diff is detected before list, diff or add succeeds.
- `AC-010`: Missing, extra, unsafe, escaped and symlinked history artifacts are rejected.
- `AC-011`: Parent version/hash, latest version and adjacent diff version inconsistencies are rejected.
- `AC-012`: Top-level narrative, request, entrance-room and room-order changes produce the documented canonical changes.
- `AC-013`: Room addition/removal and every room dimension/atmosphere field are diffed by stable room ID.
- `AC-014`: Artwork addition/removal, cross-room move and every placement-intent field are diffed by stable artwork ID.
- `AC-015`: Placement-list reordering and required/excluded set reordering alone produce no semantic change.
- `AC-016`: Connection addition/removal and every endpoint/width field are diffed by stable connection ID.
- `AC-017`: Route changes report stable artwork identity, room and one-based old/new order without joining titles.
- `AC-018`: Change ordering and zero-inclusive summary counts are stable and internally consistent.
- `AC-019`: Adjacent stored diff equals a fresh pure diff; non-adjacent and reverse diffs are deterministic and correct.
- `AC-020`: Markdown is complete, deterministic, valid UTF-8 and safely escapes adversarial title/thesis/prompt characters.
- `AC-021`: JSON and Markdown use preserved non-ASCII text, two-space JSON indentation where applicable and one final newline.
- `AC-022`: Writer locking rejects a simulated concurrent writer; the owning process removes its lock after success and handled failure.
- `AC-023`: Injected failures before staging, during staged validation, before publish and after backup exercise rollback and leave no staging/backup directory.
- `AC-024`: `list` and `diff` make no filesystem changes and produce the documented deterministic output.
- `AC-025`: CLI success and every documented expected error return the correct exit code and stream.
- `AC-026`: Existing `museum plan`, `validate-plan`, Blender slice, complete museum and web commands retain their paths and behaviour.
- `AC-027`: Revision commands do not import `bpy`, invoke Blender, access network services or require Node.js, an LLM or credentials.
- `AC-028`: README documents initialization, candidate versioning, listing, diffing, immutability, pinned catalog and Blender-compatibility boundary.
- `AC-029`: `db/`, catalog, source/candidate plans, `output/generated/` and `output/blender-slice/` hashes remain unchanged across revision acceptance tests.
- `AC-030`: `make check`, `make blender-integration`, `make museum-integration` and `make web-e2e` remain compatible after implementation.

## Test cases

### Unit tests

- strict manifest, descriptor, entry, diff, summary and JSON-value contracts; unknown-field rejection;
- history/message slug, length, whitespace, newline and control-character boundaries;
- safe POSIX path acceptance and absolute/traversal/backslash/NUL/percent-encoding/symlink rejection;
- canonical MuseumPlan bytes and SHA-256/size descriptors;
- initialization manifest and contiguous parent-chain invariants;
- semantic comparison of every field listed in the canonical field table;
- entity add/remove snapshots and stable IDs independent of array traversal;
- room-list reorder, ignored placement-list reorder and normalized required/excluded sets;
- forward, reverse, adjacent and non-adjacent diff behaviour;
- exact numeric differences below geometry tolerance still reported after valid model construction;
- deterministic category/identity/field/kind ordering and summary counts;
- Markdown escaping for pipes, backticks, angle brackets, backslashes, Unicode and embedded line breaks;
- JSON/Markdown determinism and final-newline policy;
- no-op detection after excluding revision metadata and non-semantic ordering.

### Repository and service tests

- initialize, reopen, verify, list and diff a temporary history;
- append versions 2 and 3, verify previous hashes and compare non-adjacent versions;
- candidate schema and multi-error contextual validation failures;
- wrong catalog bytes with an otherwise equal parsed Catalog;
- tamper each manifest/artifact layer separately;
- remove and add unexpected artifacts; replace files/directories with symlinks;
- existing destination and all version-sequence failures;
- active lock and lock cleanup after injected exceptions;
- transaction failure injection at every publication boundary with byte-for-byte rollback assertion;
- no temporary, backup or lock residue after handled success/failure;
- read-only list/diff before/after filesystem manifest equality.

### CLI and repository regression

- nested subcommand parsing, help, success output and standard usage failures;
- deterministic stderr codes for every failure family;
- initialize from the generated nymph plan/catalog when repository artifacts exist;
- create a valid synthetic revision 2 that changes narrative, atmosphere, placement and route while still passing PlanValidator;
- compare the stored diff to expected stable IDs and values;
- preserve the existing plan/catalog/Blender/browser source hashes;
- ordinary Python/Web checks plus explicit existing integration gates.

## Out of scope

- generating a candidate plan, choosing what should change or judging curatorial quality;
- LLM provider integration, prompting, retries, tool calls or automatic repair, owned by spec 009;
- interactive plan editing, GUI review, diff approval workflow or comments;
- branches, merges, rebases, tags, aliases, rollback-as-new-revision or deletion;
- history schema migration or MuseumPlan schema version greater than `1.0`;
- changing or snapshotting the catalog inside a history;
- Git commits, remote storage, database persistence, signing, encryption or multi-user authorization;
- claiming that a registered revision is compatible with the fixed spec 005/006 Blender adapters;
- automatically rebuilding Blender/GLB/web artifacts or switching the deployed viewer to another revision;
- binary, image, Blender scene or rendered-pixel diffs;
- live Notion access.

## Open questions

None.

## Implementation evidence

Completed on 2026-07-17 with Python 3.13.11 and Blender 5.2.0 LTS.

- `virtual_museum.planning.revisions` provides frozen strict Pydantic contracts, canonical UTF-8 serialization, stable semantic comparison and safe deterministic Markdown rendering without adding a runtime dependency.
- The repository verifies the canonical manifest self-hash, complete parent chain, exact file set, every artifact digest, every stored MuseumPlan, every regenerated adjacent JSON diff and every regenerated Markdown byte before returning trusted data or staging a write.
- Initialization and append use an exclusive sibling lock, complete sibling staging and backup/rollback publication. Tests inject failures before publication and after backup, then assert byte-identical recovery and absence of lock, staging or backup residue.
- The nested `museum revisions init/add/list/diff` CLI implements the documented output and stable expected-error boundary. Acceptance explicitly does not invoke or claim compatibility with the fixed Blender adapters.
- `output/plans/nymphs` was initialized from the real accepted catalog and plan. Revision `v0001` reopens successfully with plan SHA-256 `bde770e017fafc79f0962b02939a7963356bfdb42552be861ebd5b5f78e49688`.
- `make check` passes 163 ordinary Python tests with the two opt-in Blender tests skipped, Ruff, strict MyPy, ESLint, strict TypeScript and 17 Vitest tests. Of the Python total, 22 tests exercise plan-revision contracts, diff/Markdown, integrity, transactionality and CLI behaviour.
- `make blender-integration` and `make museum-integration` each pass their real Blender gate. `make web-e2e` passes 14 applicable desktop/touch tests with six expected exclusions plus the dedicated nested-base test.
- The real history initialization reads but does not modify `db/`, `output/catalog.json`, `output/museum-plan.v1.json`, Blender artifacts or viewer artifacts.
