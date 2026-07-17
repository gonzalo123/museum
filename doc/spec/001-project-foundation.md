# 001 — Project foundation

Status: Done  
Depends on: none  
Owns: Python project layout, dependency management, CLI entry point and baseline quality commands

## Outcome

The repository contains a minimal Python 3.13 application that can be installed and executed with `uv`. It exposes a `museum` console command, has a `src/` package layout and provides repeatable test, lint and type-check commands.

This spec creates infrastructure only. It must not parse the collection, import Blender or pretend that later pipeline stages already work.

## Context

- The project is a blog-sized POC, not a reusable framework or SaaS.
- The application runtime and Blender runtime are separate processes. Blender uses its embedded Python and will later consume validated JSON files.
- Source data under `db/` is read-only.
- Generated artifacts belong under `output/` and are not source files.
- The complete architectural direction remains in the [project prompt](../ai_virtual_museum_codex_prompt.md).

## Functional requirements

- `FR-001`: Manage the Python project and lock file with `uv`.
- `FR-002`: Require Python 3.13 for the application runtime.
- `FR-003`: Use a `src/virtual_museum/` package layout.
- `FR-004`: Publish a `museum` console entry point from `pyproject.toml`.
- `FR-005`: `museum --help` exits successfully and describes the application.
- `FR-006`: `museum --version` prints the package version and exits successfully.
- `FR-007`: Use the standard library `argparse` for the initial CLI. A richer CLI dependency may be proposed later only when a concrete interaction needs it.
- `FR-008`: Provide baseline configuration for pytest, Ruff and mypy in `pyproject.toml`.
- `FR-009`: Provide Make targets that delegate to canonical `uv run` commands rather than implementing separate workflows.
- `FR-010`: Keep `output/`, Python caches, test caches, type-check caches and local environment files out of version control.
- `FR-011`: Do not import `bpy` from the application package. Blender integration must remain behind a subprocess and JSON boundary.
- `FR-012`: Do not require network access, Blender, Node.js, an LLM provider or Notion credentials for baseline quality checks.

## Project layout

The minimum resulting structure is:

```text
museum/
├── README.md
├── pyproject.toml
├── uv.lock
├── Makefile
├── .gitignore
├── src/
│   └── virtual_museum/
│       ├── __init__.py
│       ├── __main__.py
│       └── cli.py
└── tests/
    └── test_cli.py
```

Existing `db/` and `doc/` directories remain in place.

## Dependencies

Declare only dependencies needed by the current implemented specs.

Initial runtime dependencies:

- Pydantic v2;
- Pillow;
- markdown-it-py.

Initial development dependencies:

- pytest;
- Ruff;
- mypy.

Do not add Blender, Three.js, LiteLLM or web dependencies in this spec.

## Interfaces

Canonical commands:

```bash
uv sync --dev
uv run museum --help
uv run museum --version
uv run pytest
uv run ruff check .
uv run ruff format --check .
uv run mypy src tests
```

Make aliases:

```bash
make install
make test
make lint
make typecheck
make check
```

`make check` runs tests, lint, formatting verification and type checking.

## Failure behaviour

- CLI usage errors go to standard error and return the exit code selected by `argparse`.
- Unexpected exceptions must not be swallowed by a global catch-all handler.
- Quality commands fail immediately with a non-zero exit code when their underlying tool fails.
- Missing optional future tools such as Blender must not affect any command owned by this spec.

## Acceptance criteria

- `AC-001`: `uv sync --dev` completes from a clean environment and creates or updates `uv.lock`.
- `AC-002`: `uv run museum --help` exits with code 0.
- `AC-003`: `uv run museum --version` exits with code 0 and prints the version declared by the package.
- `AC-004`: `uv run pytest` passes.
- `AC-005`: `uv run ruff check .` passes.
- `AC-006`: `uv run ruff format --check .` passes.
- `AC-007`: `uv run mypy src tests` passes with no errors.
- `AC-008`: `make check` executes all four quality gates successfully.
- `AC-009`: Searching `src/` for an import of `bpy` returns no matches.
- `AC-010`: Running all acceptance commands leaves `db/` unchanged and writes no generated application artifacts outside tool caches.

## Test cases

- Invoke the CLI parser with `--help` and assert successful termination.
- Invoke `--version` and compare its output with the package version.
- Invoke an unknown command or option and assert a usage failure.
- Import `virtual_museum` in a fresh interpreter to detect packaging errors.

## Out of scope

- Catalog models and export ingestion;
- the `museum import` command;
- Blender discovery or execution;
- MuseumPlan models;
- web tooling;
- LLM configuration;
- initializing or publishing a Git repository.

## Open questions

None.

## Implementation evidence

Completed on 2026-07-16 with Python 3.13.11 and `uv` 0.9.29.

- `uv sync --dev`: passed and generated `uv.lock`;
- `uv run museum --help`: passed;
- `uv run museum --version`: passed with `museum 0.1.0`;
- pytest: 6 passed;
- Ruff lint and format check: passed;
- mypy strict check: passed;
- `make check`: passed;
- no `bpy` imports found under `src/`;
- aggregate `db/` content hash unchanged across the final acceptance run.
