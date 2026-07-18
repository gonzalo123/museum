# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project

PoC de un museo virtual comisariado por IA: un pipeline Python determinista transforma un export de Notion en planes `MuseumPlan`, Bedrock investiga y propone exposiciones o revisiones, Blender construye geometría 3D determinista, y un visor Three.js/TypeScript estático permite elegir y visitar múltiples exposiciones. El PoC está completo (specs 001–009, 011 y 012 en `doc/spec/`); la integración en vivo con Notion (spec 010) está deliberadamente excluida.

## Comandos

### Backend (Python, gestionado con `uv`)

```bash
uv sync --dev                    # instalar dependencias
uv run pytest                    # test suite completa
uv run pytest tests/test_cli.py -k nombre_test   # un test concreto
uv run ruff check .               # lint
uv run ruff format --check .      # formato
uv run mypy src tests             # tipos (modo strict)
make check                        # test + lint + typecheck + web-check (equivalente a CI)
```

Marcadores de pytest que requieren binarios/red externos y están excluidos de las corridas normales: `blender_integration`, `museum_integration`, `llm_integration`, `repository_data`. Se activan explícitamente con `RUN_BLENDER_INTEGRATION=1`, `RUN_MUSEUM_INTEGRATION=1`, `RUN_LLM_INTEGRATION=1` respectivamente (ver targets `make *-integration`).

### Frontend (`web/`, npm)

```bash
npm --prefix web ci                # instalar
npm --prefix web run assets        # publica bundles verificados -> web/public/generated/exhibitions/
npm --prefix web run dev           # dev server (requiere assets sincronizados)
npm --prefix web run test          # vitest
npm --prefix web run check         # lint + typecheck + test
npm --prefix web run build         # build de producción + chequeo de presupuestos
```

E2E con Playwright requiere el build primero: `make web-e2e` (corre Chromium contra el GLB real en desktop, touch 360×640 y con base path anidado).

### Pipeline completo (comandos `museum` vía CLI, o targets `make` equivalentes)

```bash
uv run museum import --source notion-export --path db      # -> output/catalog.json, output/import-report.json
uv run museum plan --catalog output/catalog.json            # -> output/museum-plan.v1.json
uv run museum validate-plan --catalog ... --plan ...
uv run museum revisions init|add|list|diff --history output/plans/nymphs ...
uv run museum curate --history ... --catalog ... --instruction "..." [--dry-run]
uv run museum exhibitions discover --theme "..." [--dry-run]
uv run museum exhibitions refine --proposal ... --instruction "..."
uv run museum exhibitions accept --proposal ...
uv run museum exhibitions validate|build|build-all|publish ...
uv run museum build-slice --plan ... --catalog ... [--dry-run]   # una sala, requiere Blender salvo --dry-run
uv run museum build --plan ... --catalog ... [--dry-run]        # alias de compatibilidad
```

Blender se localiza vía `BLENDER_BIN` (o `PATH`). El curador LLM real requiere `uv sync --extra llm`; `src/settings.py` aporta por defecto el perfil `sandbox`, `eu-central-1` y Claude Sonnet 5. Las opciones de `.env.example` se cargan automáticamente desde `.env`, con precedencia CLI > entorno > `.env` > defaults. Las credenciales permanecen en el perfil AWS. Dry-run y checks ordinarios no requieren Blender, Node, LLM ni credenciales de Notion.

## Arquitectura

Flujo de datos de extremo a extremo, cada etapa consume la salida validada de la anterior y todas viven en `src/`:

1. **`catalog/`** — importa el export de Notion en `db/` (solo lectura) y produce un `catalog.json` normalizado + `import-report.json` de calidad de datos (`export_importer.py`, `markdown_parser.py`, `image_analysis.py`, `repository.py`, modelos Pydantic en `models.py`).
2. **`planning/`** — define el contrato `MuseumPlan` (Pydantic, `models.py`), genera el plan determinista de la exhibición fija "Ninfas" (`generate.py`) y valida planes contra el catálogo (`validation.py`). `planning/revisions/` implementa un historial lineal inmutable de revisiones aceptadas con integridad verificada en cada operación (`repository.py`, `service.py`) y diffs semánticos JSON/Markdown (`diff.py`, `markdown.py`).
3. **`curator/`** — `nymphs.py` fija la política determinista del corpus de ocho obras. `curator/llm/` revisa ese plan mediante una interfaz neutral con Bedrock. `curator/discovery/` investiga el catálogo completo, produce alternativas inmutables, las refina y materializa únicamente la aceptada como historial inicial y definición `draft`. Ningún flujo de propuesta invoca Blender.
4. **`blender/`** — dos verticales independientes: la "slice" de una sala (`pipeline.py`, `prepare.py`, `artifacts.py`, `models.py`) y el constructor genérico (`complete_pipeline.py`, `complete_prepare.py`, `complete_artifacts.py`, `complete_models.py`). `command.py` invoca `blender` en background; todo es determinista dado el mismo `MuseumPlan` + catálogo. La slice vive en `output/blender-slice/`; los bundles canónicos viven en `output/exhibitions/<slug>/`. `output/generated/` pertenece solo al alias histórico `museum build` y es regenerable.
5. **`exhibitions/`** — valida el registro editorial, construye bundles aislados y publica transaccionalmente únicamente las definiciones `published` en el árbol estático del navegador.
6. **`settings.py` + `cli.py`** — configuración tipada y centralizada, más un único entrypoint (`museum`, ver `pyproject.toml` → `project.scripts`) con subcomandos vía `argparse`, incluido el grupo `exhibitions {discover,refine,accept,validate,build,build-all,publish}`. Cada subcomando es una fachada delgada sobre las capas anteriores.

**Frontera de confianza del LLM**: la revisión de Ninfas recibe el plan actual, la instrucción y campos limitados de sus ocho obras. El descubrimiento recibe primero un índice textual compacto de las obras elegibles y después fichas textuales detalladas solo del conjunto candidato acotado. Ningún flujo envía imágenes, rutas, diagnósticos de importación ni archivos de `db/`.

**Frontend** (`web/`, TypeScript + Three.js + Vite):
- `npm run assets` ejecuta `museum exhibitions publish`, verifica todos los bundles publicados y reemplaza transaccionalmente `web/public/generated/exhibitions/` junto con su registro estático.
- `museum-scene.ts` monta la escena Three.js; `navigation.ts`/`collision.ts` gestionan movimiento y choques; `interaction.ts` gestiona inspección de obras; `route.ts`/`minimap.ts` la navegación guiada entre salas.
- `contracts.ts` valida (con `zod`) los artefactos generados (report, content, hashes de GLB) antes de habilitar la entrada al visor — es la contraparte en frontend de los modelos Pydantic del backend.
- `review-markdown.ts` renderiza las reviews (Markdown → HTML sanitizado con `dompurify`) mostradas en el diálogo de obra (`artwork-dialog.ts`).
- `i18n.ts` centraliza los textos de la UI.

## Convenciones específicas del repo

- `db/` es material fuente de solo lectura; nunca se escribe ahí. Todo lo generado va a `output/` (ignorado por Git) o `web/public/generated/` (también ignorado, regenerado con `npm run assets`).
- Los historiales de revisión bajo `output/plans/<id>/` son inmutables y verificados por integridad en cada operación; una historia fija los bytes exactos del catálogo con el que se inicializó — un catálogo distinto requiere una historia nueva.
- `mypy` corre en modo `strict` sobre `src` y `tests`; ruff tiene seleccionados `B, E, F, I, RUF, SIM, UP` con line-length 100.
- Las specs en `doc/spec/00N-*.md` son la fuente de verdad de requisitos por etapa; un cambio material de alcance actualiza la spec junto con el código.
