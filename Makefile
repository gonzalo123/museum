BLENDER_BIN ?= $(shell command -v blender 2>/dev/null || { test -x /Applications/Blender.app/Contents/MacOS/Blender && printf '%s' /Applications/Blender.app/Contents/MacOS/Blender; })
MUSEUM_PLAN ?= output/plans/nymphs/revisions/museum-plan.v0002.json

.PHONY: install import plan validate-plan curator-dry-run curator-integration blender-slice-dry-run blender-slice blender-integration exhibitions-validate exhibition-dry-run exhibition museum-dry-run museum museum-integration web-install web-assets web-dev web-test web-build web-e2e web-check test lint typecheck check

install:
	uv sync --dev
	npm --prefix web ci

import:
	uv run museum import --source notion-export --path db

plan:
	uv run museum plan --catalog output/catalog.json

validate-plan:
	uv run museum validate-plan --catalog output/catalog.json --plan output/museum-plan.v1.json

curator-dry-run:
	uv run museum curate --history output/plans/nymphs --catalog output/catalog.json --instruction "Intensifica el contraste entre deseo y agencia colectiva." --dry-run

curator-integration:
	RUN_LLM_INTEGRATION=1 uv run --extra llm pytest -m llm_integration

blender-slice-dry-run:
	uv run museum build-slice --plan output/museum-plan.v1.json --catalog output/catalog.json --dry-run

blender-slice:
	BLENDER_BIN="$(BLENDER_BIN)" uv run museum build-slice --plan output/museum-plan.v1.json --catalog output/catalog.json

blender-integration:
	RUN_BLENDER_INTEGRATION=1 BLENDER_BIN="$(BLENDER_BIN)" uv run pytest -m blender_integration

museum-dry-run:
	uv run museum exhibitions build --slug ninfas --catalog output/catalog.json --dry-run

museum:
	BLENDER_BIN="$(BLENDER_BIN)" uv run museum exhibitions build --slug ninfas --catalog output/catalog.json --replace

exhibitions-validate:
	uv run museum exhibitions validate --registry exhibitions/index.json --catalog output/catalog.json

exhibition-dry-run:
	uv run museum exhibitions build --slug ninfas --catalog output/catalog.json --dry-run

exhibition:
	BLENDER_BIN="$(BLENDER_BIN)" uv run museum exhibitions build --slug ninfas --catalog output/catalog.json --replace

museum-integration:
	RUN_MUSEUM_INTEGRATION=1 BLENDER_BIN="$(BLENDER_BIN)" uv run pytest -m museum_integration

web-install:
	npm --prefix web ci

web-assets:
	npm --prefix web run assets

web-dev: web-assets
	npm --prefix web run dev

web-test:
	npm --prefix web run test

web-build: web-assets
	npm --prefix web run build

web-e2e: web-assets
	cd web && VITE_E2E=1 npm run build && npm run test:e2e && npm run test:e2e:base

web-check:
	npm --prefix web run check

test:
	uv run pytest

lint:
	uv run ruff check .
	uv run ruff format --check .

typecheck:
	uv run mypy src tests

check: test lint typecheck web-check
