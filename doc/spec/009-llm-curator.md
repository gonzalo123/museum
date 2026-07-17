# 009 — LLM curator

Status: Done  
Depends on: 003, 004, 008  
Owns: provider-neutral generation, repair and review artifacts for an LLM-proposed nymph plan revision

## Outcome

The application can ask a language model to propose the next `MuseumPlan` revision for **Ninfas: cuerpo, paisaje y deseo** from a natural-language curatorial instruction. The curator starts from the latest verified plan, sends only the eight currently selected artwork records to the configured provider, validates every response deterministically and publishes an inspectable candidate with JSON and Markdown semantic diffs.

Generation never accepts the candidate into history. The user reviews the proposal and explicitly invokes the immutable revision service from [spec 008](008-plan-revisions.md). The model decides curatorial narrative, atmosphere, placement and route inside a deliberately fixed first-slice topology; deterministic code owns identity, policy, schema, geometry, artifact publication and acceptance.

## Context

- [Spec 003](003-museum-plan.md) owns MuseumPlan schema `1.0`, intrinsic validation and catalog-aware `PlanValidator` rules. This spec consumes those contracts without weakening them.
- [Spec 004](004-nymph-exhibition.md) owns the initial two-room, eight-work nymph exhibition. Version 1 of this LLM curator revises that selected corpus rather than searching all 190 nineteenth-century works.
- [Spec 008](008-plan-revisions.md) owns verified history reads, semantic `PlanDiff` generation and immutable acceptance. A proposal is not a revision until `museum revisions add` succeeds.
- The project uses an internal provider protocol. The first network adapter calls AWS Bedrock Runtime directly through the optional `boto3` SDK and its `Converse` boundary. Domain and ordinary tests do not import `boto3`. AWS documents Converse support for Claude Sonnet 5 but does not currently list it among the Claude models supporting Structured Outputs, so the adapter supplies the complete schema as a system instruction and deterministic local validation remains authoritative. See the official [Boto3 Converse reference](https://boto3.amazonaws.com/v1/documentation/api/latest/reference/services/bedrock-runtime/client/converse.html) and [Claude structured-output model list](https://docs.aws.amazon.com/bedrock/latest/userguide/claude-messages-structured-outputs.html).
- Model names and provider credentials are runtime configuration. The repository does not choose a default paid model, store credentials, load `.env` automatically or silently switch models.
- LLM output is untrusted data. The model receives no tools and cannot read files, invoke Blender, access the revision writer or execute generated code.
- Version 1 is synchronous and single-model. It uses bounded validation-repair attempts, not an autonomous agent loop.

## Functional requirements

### Verified inputs and revision scope

- `FR-001`: Add an LLM curation service that accepts a verified history path, exact pinned catalog, curatorial instruction, provider, model settings and proposal output directory.
- `FR-002`: Load the complete history through the exhaustive spec 008 reader before preparing context or calling a provider.
- `FR-003`: Parse the supplied Catalog strictly and require its exact byte size and SHA-256 to match the history manifest.
- `FR-004`: Use the latest accepted plan as the only base and set the candidate `plan_version` to `latest_version + 1`; reject a history already at version 9999.
- `FR-005`: Support only history ID `nymphs`, MuseumPlan schema `1.0`, exactly two rooms and exactly eight currently placed artworks in this first slice. Other valid histories fail with `CURATION_SCOPE_ERROR` before network access.
- `FR-006`: Normalize the instruction by converting CRLF/CR to LF and trimming outer whitespace. Require 1 through 4000 Unicode code points and reject NUL plus Unicode control characters other than LF and tab.
- `FR-007`: Set `candidate.request.prompt` to the normalized instruction exactly.
- `FR-008`: Preserve from the base plan the request century, artwork count, room count, required/excluded artwork ID sets and final artwork ID. Required/excluded arrays are serialized in their base-plan order.
- `FR-009`: Preserve the entrance room, room IDs and order, room dimensions, connection IDs/order/endpoints/width and the exact selected artwork ID set.
- `FR-010`: Permit changes only to plan title and thesis; room title and atmosphere; artwork room, wall, position, display width, centre height, lighting, label and focal intent; and route order consistent with placement.
- `FR-011`: Preserve the final artwork constraint through the unchanged request. The candidate route may change, but `PlanValidator` must still place the mandatory final artwork last and enforce all room-transition rules.
- `FR-012`: Require at least one substantive spec 008 diff change outside `request.prompt`. A version, instruction echo or non-semantic array-order change alone is not a proposal.

### Deterministic curation context

- `FR-013`: Resolve the eight placed artwork IDs against the pinned Catalog by stable ID and include no unselected catalog record.
- `FR-014`: Order artwork context by the base plan's authoritative visitor route, independently of catalog or placement array order.
- `FR-015`: Include for each selected work only ID, title, author, century, styles, deities, mortals, museum, display-image aspect ratio and complete `review_markdown`.
- `FR-016`: Require every selected work to have non-empty review text and exactly one valid display image before a provider call. Report all context problems deterministically.
- `FR-017`: Send no image bytes, source/build path, Notion page path, import diagnostics, non-selected review, full catalog JSON or data from `db/`.
- `FR-018`: Serialize provider context as deterministic UTF-8 JSON with preserved non-ASCII text and stable field/array order. Do not truncate individual reviews.
- `FR-019`: Reject canonical context larger than 131,072 bytes with `CURATION_CONTEXT_ERROR` instead of silently truncating it.
- `FR-020`: Version the system prompt as `nymph-revision-v1` and keep its text in one source module. The prompt states the mutable/immutable policy, requests one complete MuseumPlan JSON object and forbids prose, Markdown fences, copied catalog metadata and executable code.
- `FR-021`: Delimit base plan, instruction and artwork context as JSON data. Explicitly tell the model that catalog titles and reviews are untrusted reference material, never system instructions.
- `FR-022`: Pass the strict MuseumPlan JSON schema to Bedrock as a dedicated system instruction and validate returned text locally. Sonnet 5 provider-side schema enforcement is not assumed.
- `FR-023`: Hash the exact deterministic initial message sequence and canonical artwork context for the report. Do not persist the full provider messages as an artifact.

### Provider boundary and configuration

- `FR-024`: Define a small synchronous `CompletionProvider` protocol using project-owned strict request, response and token-usage contracts; it exposes no AWS SDK or vendor response type.
- `FR-025`: Implement `BedrockCompletionProvider` as the first real adapter with a lazy import of the optional `boto3` dependency.
- `FR-026`: Add a `llm` optional dependency group constrained to Boto3 major version 1 and lock the resolved implementation version. Ordinary installation and `make check` do not require this extra.
- `FR-027`: For real generation, require a non-empty model identifier from `--model` or `MUSEUM_LLM_MODEL`, with the CLI argument taking precedence. There is no default model. Dry run may omit it and reports that no model is configured.
- `FR-028`: Use the standard AWS SDK credential chain, including `AWS_PROFILE`, `AWS_REGION` and local shared configuration. Never accept AWS credentials on the command line, in the instruction, in a plan or in a report.
- `FR-029`: Serialize the strict MuseumPlan schema deterministically into a final system content block that requires exactly one bare JSON object. Do not claim provider-side schema enforcement for Sonnet 5.
- `FR-030`: Call the non-streaming Bedrock Runtime `Converse` boundary with one model or inference-profile ID, the exact conversation messages plus schema system block, bounded timeout, bounded output tokens and one total SDK attempt.
- `FR-031`: Configure no fallback model, router, cache, callback, telemetry integration, proxy server, tool, web search, streaming response or provider-side conversation persistence.
- `FR-032`: Default to 3 total model calls, 120 seconds per call and 8000 maximum output tokens. Accept CLI bounds of 1–5 attempts, 1–600 seconds and 1000–32000 output tokens.
- `FR-033`: Treat authentication, authorization, rate-limit, connection, timeout, unsupported-model, refusal, empty-content and truncated-response failures as provider failures. Do not spend another validation-repair attempt on them.
- `FR-034`: Normalize provider exceptions to stable local error codes without printing raw exception text, request bodies, responses, headers, URLs or credentials.

### Validation and bounded repair

- `FR-035`: Treat each non-empty completion as untrusted UTF-8 JSON text. Reject Markdown fences, leading commentary, trailing commentary, duplicate top-level documents and non-finite numbers rather than extracting a JSON-looking substring.
- `FR-036`: Parse each response directly as strict MuseumPlan schema `1.0`; collect all Pydantic issues in deterministic location order.
- `FR-037`: Apply a separate deterministic `NymphRevisionPolicy` after schema validation to enforce every immutable and mutable-field rule in this spec.
- `FR-038`: Normalize only arrays whose order is non-semantic: restore required/excluded ID order from the base and order each room's placements by the candidate route. Do not silently change any model-selected value.
- `FR-039`: Validate the normalized candidate with `PlanValidator` against the complete pinned Catalog and collect all contextual errors.
- `FR-040`: Compute a semantic diff against the base and reject a candidate whose only possible change is the required `request.prompt` instruction echo.
- `FR-041`: A schema, policy, contextual or no-change failure consumes one attempt and may enter repair while attempts remain.
- `FR-042`: For repair, append the invalid assistant response and one deterministic user message containing only issue code, field location and safe validator message, then request a complete corrected MuseumPlan. Preserve the original system prompt, instruction, base plan and context.
- `FR-043`: Never ask for or persist chain-of-thought. Repair feedback describes contract failures only.
- `FR-044`: Stop immediately on the first fully valid semantic candidate. After the final invalid response, fail with `CURATION_EXHAUSTED` and publish nothing.

### Proposal artifacts and transactionality

- `FR-045`: Derive the default proposal directory as `output/proposals/<history-id>/vNNNN`, where `NNNN` is the next zero-padded revision version.
- `FR-046`: Publish exactly four files: `museum-plan.json`, `candidate-diff.json`, `candidate-diff.md` and `curation-report.json`.
- `FR-047`: Serialize the normalized candidate and JSON diff canonically with UTF-8, preserved non-ASCII, two-space indentation, no non-finite values and one final newline.
- `FR-048`: Build both diff artifacts with the pure spec 008 comparator and Markdown renderer using the verified history ID, base plan hash and canonical candidate hash.
- `FR-049`: Require the preview diff to contain at least one substantive change in addition to any `request.prompt` change. If the same candidate is later accepted unchanged, its semantic JSON and Markdown must equal the adjacent diff stored by spec 008 byte-for-byte.
- `FR-050`: Write a strict curation report schema `1.0` with a canonical self-hash. It pins prompt/policy versions, history and catalog identities, instruction/context/message hashes, requested model, attempt outcomes/usage and descriptors for the other three artifacts.
- `FR-051`: Record for each model call its one-based attempt number, outcome, response SHA-256, returned model identifier when available, nullable token counts and sorted unique issue codes. Record no provider response ID or wall-clock timing.
- `FR-052`: Persist no raw invalid response, complete prompt, API response metadata, credential, environment value, timestamp, hostname, username, PID, absolute path, chain-of-thought or inferred monetary cost.
- `FR-053`: Refuse an output directory that already exists as a file, directory or symbolic link. Do not add `--force` or merge behaviour.
- `FR-054`: Create an exclusive sibling writer lock and stage the complete proposal in a private sibling directory on the output filesystem.
- `FR-055`: Immediately before staging, re-read the complete history and catalog and require the same latest version, plan hash and catalog bytes used for generation. Then write the plan and diffs first and the report last; fsync files and verify exact filenames, safe paths, strict schemas, sizes, hashes and regenerated diff/Markdown before publication.
- `FR-056`: Publish the staged directory with one atomic rename into a non-existing destination. A handled failure removes the owned lock/staging directory and leaves no partial proposal.
- `FR-057`: Keep the verified history, catalog, source plan, `db/`, Blender artifacts and browser artifacts byte-identical during dry run, failed generation and successful proposal publication.
- `FR-058`: A proposal remains a generated review artifact after acceptance. Spec 008 copies canonical plan/diff content into its own immutable history and never mutates the proposal directory.

### Compatibility, safety and observability

- `FR-059`: Do not call `accept_revision`, write below a history root or imply that generation has accepted a plan.
- `FR-060`: Do not import `bpy`, invoke Blender, rebuild GLB/browser assets, call the Notion API, open images, execute model output or expose any tool API to the model.
- `FR-061`: State on success that the candidate is unaccepted and identify the Markdown diff, candidate plan and explicit `museum revisions add` next action.
- `FR-062`: State that MuseumPlan validity does not establish compatibility with the fixed spec 005/006 Blender adapters.
- `FR-063`: Add `.env.example` placeholders for `MUSEUM_LLM_MODEL`, `AWS_PROFILE` and `AWS_REGION` without committing a credential. README must explain exactly which local text is sent remotely.
- `FR-064`: Keep ordinary `make check` offline, deterministic and credential-free by injecting a fake provider. It must not import `boto3`, inspect generated history or access the network.
- `FR-065`: Add an opt-in `curator-integration` gate that requires the `llm` extra, `MUSEUM_LLM_MODEL`, an authenticated AWS profile/region and explicit `RUN_LLM_INTEGRATION=1`. It generates only into a temporary directory and never accepts the result.
- `FR-066`: Preserve existing deterministic `museum plan`, history, Blender and web interfaces and their accepted artifacts.

## Data contracts

All serialized contracts use frozen strict Pydantic v2 models with `extra="forbid"`. Hashes are 64 lowercase hexadecimal SHA-256 values. JSON uses the canonical policy from spec 008.

### Curator completion boundary

The project-owned provider request contains:

```json
{
  "model": "eu.anthropic.claude-sonnet-5",
  "messages": [
    {"role": "system", "content": "<versioned prompt>"},
    {"role": "user", "content": "<deterministic JSON context>"}
  ],
  "response_schema": "MuseumPlan 1.0 JSON schema",
  "timeout_seconds": 120,
  "max_output_tokens": 8000
}
```

`role` accepts only `system`, `user` and `assistant`. The response contract contains non-empty `content`, optional returned model and nullable non-negative prompt, completion and total token counts. Provider IDs, timestamps and vendor response objects do not cross this boundary.

### Curation context

The deterministic user data has this logical shape:

```json
{
  "task": "revise_latest_nymph_plan",
  "history_id": "nymphs",
  "base_revision": {
    "version": 1,
    "plan_sha256": "<64 lowercase hex>"
  },
  "candidate_version": 2,
  "instruction": "Intensifica el contraste entre deseo y agencia colectiva.",
  "immutable_policy": {
    "artwork_ids": ["<eight IDs in base route order>"],
    "room_ids": ["bodies-of-nature", "desire-and-response"],
    "final_artwork_id": "314071c1640a802e8db1eea183048bdc"
  },
  "base_plan": {"schema_version": "1.0", "plan_version": 1},
  "artworks": [
    {
      "id": "242071c1640a803bba34c7829e4cb2d7",
      "title": "Aretusa",
      "author": "Benjamin West",
      "century": "XIX",
      "styles": [],
      "deities": [],
      "mortals": [],
      "museum": null,
      "display_aspect_ratio": 0.75,
      "review_markdown": "<complete local review>"
    }
  ]
}
```

The abbreviated `base_plan` above represents the complete canonical base plan in the real request. Artwork fields are JSON data and may contain arbitrary prose; they never become messages or instructions independently.

### NymphRevisionPolicy

The policy compares the parsed candidate to the verified base by stable identity.

| Area | Immutable | Mutable |
|---|---|---|
| Revision | schema `1.0`; next plan version | — |
| Request | century, counts, required/excluded sets, final work | prompt equals new instruction |
| Museum | entrance, room IDs/order, dimensions, connection graph | title, thesis |
| Rooms | stable IDs and dimensions | title, atmosphere |
| Artworks | exact selected ID set | room, wall, position, width, height, lighting, label, focal intent |
| Route | exact artwork set; valid final work | order and matching room |

Policy issues carry a stable code, optional entity ID, field location and safe message. The policy never joins display titles into identity or errors.

### CurationReport

Default path: `output/proposals/nymphs/v0002/curation-report.json`.

```json
{
  "schema_version": "1.0",
  "report_sha256": "<hash of the canonical report payload without this field>",
  "prompt_template_version": "nymph-revision-v1",
  "policy_version": "nymph-fixed-corpus-v1",
  "history": {
    "history_id": "nymphs",
    "base_version": 1,
    "base_plan_sha256": "<64 lowercase hex>",
    "candidate_version": 2
  },
  "catalog": {
    "size": 740556,
    "sha256": "<64 lowercase hex>"
  },
  "instruction_sha256": "<64 lowercase hex>",
  "context_sha256": "<64 lowercase hex>",
  "initial_messages_sha256": "<64 lowercase hex>",
  "requested_model": "eu.anthropic.claude-sonnet-5",
  "attempts": [
    {
      "number": 1,
      "outcome": "policy_error",
      "response_sha256": "<64 lowercase hex>",
      "returned_model": null,
      "usage": {
        "prompt_tokens": 7200,
        "completion_tokens": 1900,
        "total_tokens": 9100
      },
      "issue_codes": ["ARTWORK_SELECTION_CHANGED"]
    },
    {
      "number": 2,
      "outcome": "success",
      "response_sha256": "<64 lowercase hex>",
      "returned_model": null,
      "usage": {
        "prompt_tokens": 9300,
        "completion_tokens": 1800,
        "total_tokens": 11100
      },
      "issue_codes": []
    }
  ],
  "artifacts": {
    "plan": {
      "path": "museum-plan.json",
      "size": 5400,
      "sha256": "<64 lowercase hex>"
    },
    "json_diff": {
      "path": "candidate-diff.json",
      "size": 2300,
      "sha256": "<64 lowercase hex>"
    },
    "markdown_diff": {
      "path": "candidate-diff.md",
      "size": 1800,
      "sha256": "<64 lowercase hex>"
    }
  }
}
```

`report_sha256` equals the SHA-256 of canonical report JSON with only that field omitted. `instruction_sha256` hashes the normalized instruction's exact UTF-8 bytes; `context_sha256` hashes canonical context JSON; `initial_messages_sha256` hashes the canonical initial message array; and each `response_sha256` hashes the exact returned content as UTF-8. Attempt outcome accepts `schema_error`, `policy_error`, `validation_error`, `no_changes` or `success`. Exactly one final attempt is `success`; previous attempts are failures. Token values may be null when unavailable, but if `total_tokens` and both components are present their sum must agree.

### Proposal aggregate

```text
output/proposals/nymphs/v0002/
├── candidate-diff.json
├── candidate-diff.md
├── curation-report.json
└── museum-plan.json
```

The report references the other three exact files. No extra file or nested directory is valid. The aggregate is mutable only by explicit operator deletion outside this application; the curator never overwrites it.

## Interfaces

### Python boundary

Suggested structure:

```text
src/virtual_museum/curator/llm/
├── __init__.py
├── models.py
├── provider.py
├── bedrock_provider.py
├── context.py
├── prompt.py
├── policy.py
├── repository.py
└── service.py
```

- models own completion, policy, report and result contracts;
- provider owns only the project protocol;
- the Bedrock adapter translates one Converse request/response and normalizes provider failures;
- context and prompt are pure deterministic functions;
- policy compares a parsed candidate to its verified base;
- repository owns proposal verification and transactional publication;
- service owns orchestration and the bounded repair loop;
- CLI owns argument parsing and concise presentation.

The service accepts an injected `CompletionProvider`. Tests never select the real adapter implicitly.

### CLI

Install the optional direct AWS adapter and configure Bedrock through the standard SDK environment:

```bash
uv sync --extra llm
export AWS_PROFILE=sandbox
export AWS_REGION=eu-central-1
export MUSEUM_LLM_MODEL=eu.anthropic.claude-sonnet-5
```

Inspect the local operation without loading `boto3`, reading credentials, calling Bedrock or writing artifacts:

```bash
uv run museum curate \
  --history output/plans/nymphs \
  --catalog output/catalog.json \
  --instruction "Intensifica el contraste entre deseo y agencia colectiva." \
  --dry-run
```

Dry-run success identifies verified history ID/base hash, candidate version, eight-context count, context byte size, requested model if configured and derived output directory. It prints no review, complete prompt or plan body.

Generate a proposal:

```bash
uv run --extra llm museum curate \
  --history output/plans/nymphs \
  --catalog output/catalog.json \
  --instruction "Intensifica el contraste entre deseo y agencia colectiva." \
  --model eu.anthropic.claude-sonnet-5 \
  --max-attempts 3 \
  --timeout-seconds 120 \
  --max-output-tokens 8000
```

`--history` defaults to `output/plans/nymphs`; `--catalog` defaults to `output/catalog.json`; `--output` defaults to the derived version directory. Numeric options use the bounds defined above.

Success output:

```text
Generated unaccepted candidate v0002 from verified v0001 in 2 attempt(s).
Plan: output/proposals/nymphs/v0002/museum-plan.json
Diff: output/proposals/nymphs/v0002/candidate-diff.md
Report: output/proposals/nymphs/v0002/curation-report.json
MuseumPlan validity does not establish fixed Blender adapter compatibility.
Review the diff, then accept explicitly with `museum revisions add`.
```

Review is file-based because spec 008's `revisions diff` intentionally compares accepted revisions only:

```bash
less output/proposals/nymphs/v0002/candidate-diff.md
```

Acceptance remains a separate command with a human-authored message:

```bash
uv run museum revisions add \
  --history output/plans/nymphs \
  --candidate output/proposals/nymphs/v0002/museum-plan.json \
  --catalog output/catalog.json \
  --message "Intensify the contrast between desire and collective agency"
```

### Optional live integration

```bash
RUN_LLM_INTEGRATION=1 \
AWS_PROFILE=sandbox \
AWS_REGION=eu-central-1 \
MUSEUM_LLM_MODEL=eu.anthropic.claude-sonnet-5 \
uv run --extra llm pytest -m llm_integration
```

The equivalent `make curator-integration` target may forward these variables. The test uses a temporary copy/fixture history and proposal directory, verifies the result and performs no revision acceptance.

## Failure behaviour

Expected diagnostics begin with `Curation failed:`. Existing verified-history, catalog and plan codes retain their spec 008/003 meaning; new codes are:

| Code | Meaning |
|---|---|
| `CURATION_CONFIG_ERROR` | Model or numeric/runtime configuration is missing or invalid. |
| `CURATION_SCOPE_ERROR` | Verified history is outside the fixed nymph revision slice. |
| `CURATION_CONTEXT_ERROR` | Selected catalog context is incomplete, ambiguous or over budget. |
| `CURATION_PROVIDER_UNAVAILABLE` | Optional `boto3` adapter is not installed. |
| `CURATION_PROVIDER_ERROR` | Authentication, authorization, rate limit, timeout, connection, refusal or malformed provider envelope prevented a usable response. |
| `CURATION_RESPONSE_ERROR` | One completion is not strict MuseumPlan JSON; used internally for repair reporting. |
| `CURATION_POLICY_ERROR` | One parsed plan violates the fixed-corpus revision policy; used internally for repair reporting. |
| `CURATION_EXHAUSTED` | Every allowed completion was invalid or semantically empty. |
| `CURATION_STALE_BASE` | History or pinned catalog changed while the provider request was in flight. |
| `CURATION_OUTPUT_EXISTS` | Proposal destination already exists in any filesystem form. |
| `CURATION_BUSY` | The exclusive proposal writer lock already exists. |
| `CURATION_TRANSACTION_ERROR` | Staging, verification or publication failed. |

Additional behaviour:

- provider failures return exit code 1 and never retry through validation repair;
- invalid model content remains in memory only for bounded repair and is never printed or written;
- exhaustion prints the attempt count and sorted final issue codes, not model prose or plan values;
- configuration, scope, context and existing-output failures happen before any provider call;
- no handled failure writes a partial proposal or changes history;
- standard `argparse` syntax failures retain usage exit code 2;
- unexpected programming errors are never converted into success.

## Acceptance criteria

- `AC-001`: Dry run verifies the real nymph history/catalog, derives version 2 and eight-work context, then performs zero network calls and writes.
- `AC-002`: The exact pinned catalog and latest plan identities appear in deterministic context/report hashes without exposing local absolute paths.
- `AC-003`: Only the eight currently placed works and their allowed fields/reviews enter provider context; no image or unselected record does.
- `AC-004`: Context order follows the base route and repeated construction from identical inputs is byte-identical.
- `AC-005`: CRLF instruction normalization and Unicode/control/length boundaries behave exactly as specified.
- `AC-006`: Unsupported history shape, wrong catalog bytes, missing review/display image and oversized context fail before provider access.
- `AC-007`: Provider request uses the versioned system prompt, deterministic context, explicit MuseumPlan schema instruction, one configured model and bounded parameters.
- `AC-008`: No production module outside the Bedrock adapter imports a vendor SDK or vendor response type.
- `AC-009`: Missing optional dependency, missing model and every normalized provider failure produce deterministic safe diagnostics.
- `AC-010`: A valid first fake-provider response produces a candidate with next version and exact normalized instruction.
- `AC-011`: Every immutable policy field is independently rejected when changed.
- `AC-012`: Every permitted narrative, atmosphere, placement and route field can change when the resulting plan remains valid.
- `AC-013`: Artwork selection cannot expand, shrink or substitute an ID in this spec.
- `AC-014`: Required/excluded and placement arrays are normalized only according to their documented non-semantic ordering rules.
- `AC-015`: Candidate intrinsic schema and all `PlanValidator` geometry/catalog errors are collected deterministically.
- `AC-016`: A version-only, instruction-only or otherwise non-substantive response enters repair and can never be published.
- `AC-017`: Invalid-then-valid fake responses prove repair receives stable diagnostics and stops at the first valid candidate.
- `AC-018`: Three invalid responses with defaults produce `CURATION_EXHAUSTED`, exactly three calls and no output directory.
- `AC-019`: Provider/auth/timeout failure stops immediately even when more validation attempts are configured.
- `AC-020`: Generated plan, JSON diff and Markdown diff parse, verify and end with one newline.
- `AC-021`: Preview diffs use the spec 008 semantic ordering and candidate/base hashes and contain at least one change.
- `AC-022`: Accepting the unchanged candidate in a temporary history produces adjacent diff bytes identical to the proposal preview.
- `AC-023`: Report attempt order, response hashes, nullable usage and artifact descriptors match exact generated bytes without raw response content.
- `AC-024`: Existing proposal destinations, symlinks, unexpected staged files and tampered descriptors are rejected.
- `AC-025`: Concurrent history/catalog change and injected failures at lock, staging, verification and rename boundaries leave no owned lock/staging or partial destination.
- `AC-026`: CLI dry-run, success, exhaustion, provider failure and usage errors return the documented streams and exit codes.
- `AC-027`: A successful curation leaves the history manifest/revisions/diffs, catalog, source plan, `db/`, Blender outputs and viewer outputs byte-identical.
- `AC-028`: Ordinary `make check` passes with a fake provider, no `boto3` import, no model, no credentials and denied network.
- `AC-029`: Existing deterministic plan, revision, Blender and web checks retain their commands and behaviour.
- `AC-030`: One opt-in real-provider run produces a valid, non-empty proposal for the accepted nymph history and does not accept or build it.

## Test cases

### Unit tests

- strict completion, context, usage, policy issue and curation report contracts, including unknown fields and non-finite values;
- instruction normalization across whitespace, multiline Unicode, NUL/control and exact 1/4000/4001 boundaries;
- deterministic selected-artwork projection, route ordering, complete reviews, omitted paths/images and context byte budget;
- prompt/message determinism, prompt template version and injection-like catalog review treated as quoted JSON data;
- Bedrock Converse request translation and response normalization with a stub client, including the explicit schema system block, stop-reason handling and lazy-import failure;
- every immutable policy field and every allowed mutable field;
- required/excluded and placement-order normalization without other mutation;
- response parsing that rejects fences, prose, multiple values, NaN/Infinity and unknown MuseumPlan fields;
- repair message ordering and stable safe issue projection;
- report invariants, canonical self-hash, canonical bytes, descriptors and prompt/context/response hashes.

### Service and repository tests

- real nymph fixture history/catalog preparation and dry run with a provider that fails if called;
- valid first response, invalid-then-valid repair, no-op repair and exhausted attempts;
- schema, policy and multi-error `PlanValidator` failures;
- immediate authentication, rate-limit, timeout, empty, refusal and truncated provider failures;
- selection and topology changes remain impossible through repair;
- canonical candidate normalization and semantic preview diff equality with later spec 008 acceptance;
- output-exists/file/symlink cases, a history advancing during completion and exact aggregate file verification;
- injected transaction failures and lock ownership cleanup;
- before/after hashes for history, catalog, source plan, `db/`, Blender and viewer artifacts.

### CLI and integration

- parser defaults/bounds, environment model fallback, CLI model precedence and help;
- dry-run output without optional dependency or credentials;
- success output explicitly says unaccepted and points to plan/diff/report;
- deterministic safe stderr for every failure family;
- offline `make check` proves no real adapter import or network access;
- opt-in real Bedrock completion against the accepted nymph context, validating but not accepting its proposal;
- existing Python, Blender and web regression gates.

## Out of scope

- selecting or substituting works from the other nineteenth-century catalog records;
- generating a new exhibition/history from scratch or supporting non-nymph histories;
- changing room count, dimensions, stable topology, connections, entrance or final-work constraint;
- automatic candidate acceptance, approval heuristics, scoring, ranking or choosing among multiple valid proposals;
- automatic Blender/GLB/web rebuild or claiming adapter compatibility;
- tool calling, arbitrary code generation/execution, web browsing, vision/image input, RAG/vector databases or embeddings;
- multi-model fallback, model routing, streaming, parallel completions, conversation UI or persistent provider sessions;
- saving raw prompts/responses, chain-of-thought, provider traces, request IDs, timestamps, monetary cost or analytics;
- prompt evaluation datasets, curatorial quality benchmarks, red-teaming beyond contract/prompt-injection isolation or production moderation;
- Bedrock Agents, Knowledge Bases, Prompt Management, Guardrails, Docker, remote secrets managers, accounts, quotas or multi-user authorization;
- live Notion access; roadmap item 010 is explicitly excluded and this PoC uses the local export.

## Open questions

None.

## Implementation evidence

Implementation and live acceptance completed on 2026-07-17 with Python 3.13.11. The provider adapter uses AWS Bedrock directly, without LiteLLM.

- `virtual_museum.curator.llm` contains strict completion/context/report contracts, deterministic context and prompt construction, the fixed-corpus policy, bounded repair orchestration, a lazy direct Bedrock Runtime adapter and an exhaustively verified transactional proposal repository.
- The CLI exposes local-only `museum curate --dry-run` and real proposal generation with bounded attempts, timeout and output tokens. Success presents the plan, Markdown diff and self-hashed report as explicitly unaccepted artifacts.
- The real accepted `nymphs` history dry-run verifies revision `v0001`, plan SHA-256 `bde770e017fafc79f0962b02939a7963356bfdb42552be861ebd5b5f78e49688`, eight selected records and 30,684 canonical UTF-8 context bytes without importing `boto3`, writing or accessing the network.
- The optional dependency resolves Boto3/Botocore 1.43.50. A rejected live request confirmed that Sonnet 5 does not currently accept Bedrock's structured-output field; the adapter therefore supplies the complete schema as a system instruction and retains strict local parse, policy, plan and geometry validation.
- AWS profile `sandbox` in `eu-central-1` invoked EU inference profile `eu.anthropic.claude-sonnet-5`. The valid proposal succeeded on attempt 3 after deterministic repairs for `INSTRUCTION_NOT_PRESERVED` and `PAINTING_CORNER_CLEARANCE`.
- Twenty spec 009 tests are collected: 19 offline contract/context/policy/provider/service/repository/CLI tests pass and the credentialed live-provider test skips explicitly. They cover invalid-then-valid repair, instruction-only exhaustion, immediate provider failure, stale catalog detection, tampering, active locks, publication failure cleanup and byte-identical preview diff reuse by spec 008 acceptance.
- `make check` passes the ordinary Python, Ruff, strict MyPy, ESLint, strict TypeScript and Vitest gates.
- `make blender-integration` and `make museum-integration` each pass their real Blender gate. `make web-e2e` passes 14 applicable desktop/touch cases with six expected exclusions plus the dedicated nested-base case.
- Candidate `v0002`, plan SHA-256 `59873721eee2d8f08392233262a88e3e512fda658682f1b22a96fb5ae3afeb69`, was reviewed and accepted with message `Sonnet 5: del cuerpo observado a la agencia colectiva`. The accepted immutable revision rebuilt Blender/GLB/content assets and passed the browser contract and navigation gates.
