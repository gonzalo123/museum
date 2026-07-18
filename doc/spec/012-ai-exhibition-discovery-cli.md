# 012 — AI exhibition discovery CLI

Status: Done  
Depends on: 002, 003, 008, 009, 011  
Owns: catalog-wide Bedrock research, reviewable proposal iterations and draft materialization

## Outcome

An editor can describe a theme in natural language, ask Bedrock to research the normalized local
catalog and receive a validated exhibition proposal without changing accepted project state. The
editor can create any number of immutable alternatives and explicitly accept one. Acceptance creates
the initial plan history, a cover source and a `draft` authoring-registry entry; building and
publishing remain separate commands.

The current MuseumPlan contract remains authoritative: one or two rooms, one through 24 works and
one catalog century per exhibition.

## Workflow

Install the optional Bedrock adapter once and configure the AWS environment:

```bash
uv sync --extra llm
export AWS_PROFILE=sandbox
export AWS_REGION=eu-central-1
export MUSEUM_LLM_MODEL=eu.anthropic.claude-sonnet-5
```

Verify the local inputs without AWS, network access or writes:

```bash
uv run museum exhibitions discover \
  --theme "Una exposición sobre la figura de Ariadna" \
  --dry-run
```

Generate the first proposal:

```bash
uv run --extra llm museum exhibitions discover \
  --theme "Una exposición sobre la figura de Ariadna"
```

Defaults are XIX century, eight works, two rooms and 24 researched candidates. Override them with
`--century`, `--artwork-count`, `--room-count` and `--candidate-count`; the candidate count must be
at least the artwork count. `--slug` overrides the stable slug derived from the theme.

A successful run writes only:

```text
output/proposals/exhibitions/ariadna/v0001/
├── discovery-report.json
├── exhibition-proposal.json
└── proposal.md
```

Review `proposal.md`. Ask for a new alternative without modifying v0001:

```bash
uv run --extra llm museum exhibitions refine \
  --proposal output/proposals/exhibitions/ariadna/v0001 \
  --instruction "Da más agencia a Ariadna y reduce el peso de Teseo."
```

This writes `v0002/` and records the parent proposal digest. Repeat `refine` as needed. Refinement
uses the same pinned catalog and researched candidate set; start a new `discover` run when the
research corpus itself should change.

Accept exactly the chosen version:

```bash
uv run museum exhibitions accept \
  --proposal output/proposals/exhibitions/ariadna/v0002
```

Acceptance creates:

```text
output/plans/ariadna/
├── manifest.json
├── diffs/
└── revisions/museum-plan.v0001.json

exhibitions/ariadna/cover.<ext>
```

It also appends an `ariadna` entry with status `draft` to `exhibitions/index.json`. By default the
cover is the selected display image for the final route work; `--cover <path>` supplies a different
PNG, JPEG or WebP. It does not call Bedrock, build Blender or publish to the visitor.

Build the accepted draft and, once editorially ready, change its registry status to `published` and
run the existing publication flow:

```bash
uv run museum exhibitions build --slug ariadna --catalog output/catalog.json
uv run museum exhibitions publish
```

## Guarantees

- Research receives a compact projection of every eligible catalog work. Proposal generation
  receives detailed text only for the bounded researched candidate set; no image bytes or `db/`
  files are sent to Bedrock.
- Bedrock must select real stable IDs. Every response is strict JSON, bounded to five attempts and
  checked by the complete intrinsic, catalog and layout validators.
- The proposed plan must preserve the requested theme, century, counts and route identities, use
  only researched works and set its mandatory final work to the final route stop.
- Proposal directories have an exact file set, canonical JSON, SHA-256 descriptors, a report
  self-hash and the exact catalog-byte digest. Tampering or catalog drift blocks refine and accept.
- Discover and refine never mutate a plan history, registry, Blender output or browser assets.
- Accept holds an exclusive registry lock, stages all outputs and rolls back newly created history
  and cover data if registry publication fails. It refuses duplicate slugs or existing targets.
- Ordinary tests and `--dry-run` use no SDK, AWS credentials, network or Bedrock spend.

## Acceptance checks

- `uv run museum exhibitions discover --help`, `refine --help` and `accept --help` expose the flow.
- A fake provider covers research, proposal, refinement, integrity verification and acceptance.
- The real local catalog dry-run derives slug `ariadna` and reports 190 eligible XIX works.
- `make check` remains independent from AWS and Blender.
