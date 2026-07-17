# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project

PoC de un museo virtual comisariado por IA: un pipeline Python determinista transforma un export de Notion en un `MuseumPlan` declarativo, un curador LLM (Bedrock/Claude Sonnet 5) propone revisiones de ese plan, Blender construye la geometría 3D determinista a partir del plan aceptado, y un visor Three.js/TypeScript estático sirve la experiencia al navegador. El PoC está completo (specs 001–009 en `doc/spec/`); la integración en vivo con Notion (spec 010) está deliberadamente excluida.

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
npm --prefix web run assets        # sincroniza output/generated/ -> web/public/generated/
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
uv run museum build-slice --plan ... --catalog ... [--dry-run]   # una sala, requiere Blender salvo --dry-run
uv run museum build --plan ... --catalog ... [--dry-run]        # museo completo, requiere Blender salvo --dry-run
```

Blender se localiza vía `BLENDER_BIN` (o la ruta estándar de macOS). El curador LLM real requiere `uv sync --extra llm` y `AWS_PROFILE`/`AWS_REGION`/`MUSEUM_LLM_MODEL` (ver `.env.example`); nunca se cargan automáticamente desde `.env`. Dry-run y checks ordinarios no requieren Blender, Node, LLM ni credenciales de Notion.

## Arquitectura

Flujo de datos de extremo a extremo, cada etapa consume la salida validada de la anterior y todas viven en `src/virtual_museum/`:

1. **`catalog/`** — importa el export de Notion en `db/` (solo lectura) y produce un `catalog.json` normalizado + `import-report.json` de calidad de datos (`export_importer.py`, `markdown_parser.py`, `image_analysis.py`, `repository.py`, modelos Pydantic en `models.py`).
2. **`planning/`** — define el contrato `MuseumPlan` (Pydantic, `models.py`), genera el plan determinista de la exhibición fija "Ninfas" (`generate.py`) y valida planes contra el catálogo (`validation.py`). `planning/revisions/` implementa un historial lineal inmutable de revisiones aceptadas con integridad verificada en cada operación (`repository.py`, `service.py`) y diffs semánticos JSON/Markdown (`diff.py`, `markdown.py`).
3. **`curator/`** — `nymphs.py` fija la política determinista del corpus de ocho obras (qué se puede/no puede cambiar). `curator/llm/` es el curador con LLM: construye contexto acotado (`context.py`) y prompt (`prompt.py`), llama al proveedor a través de una interfaz neutral (`provider.py`, implementación en `bedrock_provider.py`), valida JSON estricto + política + cambio semántico sustantivo con hasta tres reintentos de reparación (`service.py`), y persiste candidatos no aceptados bajo `output/proposals/`. Nunca escribe en el historial de revisiones ni invoca Blender.
4. **`blender/`** — dos verticales independientes: la "slice" de una sala (`pipeline.py`, `prepare.py`, `artifacts.py`, `models.py`) y el museo completo de dos salas (`complete_pipeline.py`, `complete_prepare.py`, `complete_artifacts.py`, `complete_models.py`). `command.py` invoca el binario externo `blender` en modo background; todo es determinista dado el mismo `MuseumPlan` + catálogo. Publica `.blend`, GLB, texturas, previews y reportes de build bajo `output/blender-slice/` u `output/generated/`.
5. **`cli.py`** — un único entrypoint (`museum`, ver `pyproject.toml` → `project.scripts`) con subcomandos vía `argparse` (`import`, `plan`, `validate-plan`, `curate`, `revisions {init,add,list,diff}`, `build-slice`, `build`). Cada subcomando es una fachada delgada sobre las capas anteriores.

**Frontera de confianza del LLM**: el proveedor remoto solo recibe el `MuseumPlan` actual completo, la instrucción del usuario, y campos limitados de las ocho obras seleccionadas (id, título, autor, siglo, estilos, deidades, mortales, museo, aspect ratio, review). Nunca recibe imágenes, rutas de archivo, diagnósticos de importación, otros registros del catálogo ni nada de `db/`.

**Frontend** (`web/`, TypeScript + Three.js + Vite):
- `scripts/sync-assets.ts` (`npm run assets`) copia `output/generated/` → `web/public/generated/`; es el único puente entre el pipeline Python y el visor — sin este paso el visor no tiene qué renderizar.
- `museum-scene.ts` monta la escena Three.js; `navigation.ts`/`collision.ts` gestionan movimiento y choques; `interaction.ts` gestiona inspección de obras; `route.ts`/`minimap.ts` la navegación guiada entre salas.
- `contracts.ts` valida (con `zod`) los artefactos generados (report, content, hashes de GLB) antes de habilitar la entrada al visor — es la contraparte en frontend de los modelos Pydantic del backend.
- `review-markdown.ts` renderiza las reviews (Markdown → HTML sanitizado con `dompurify`) mostradas en el diálogo de obra (`artwork-dialog.ts`).
- `i18n.ts` centraliza los textos de la UI.

## Convenciones específicas del repo

- `db/` es material fuente de solo lectura; nunca se escribe ahí. Todo lo generado va a `output/` (ignorado por Git) o `web/public/generated/` (también ignorado, regenerado con `npm run assets`).
- Los historiales de revisión bajo `output/plans/<id>/` son inmutables y verificados por integridad en cada operación; una historia fija los bytes exactos del catálogo con el que se inicializó — un catálogo distinto requiere una historia nueva.
- `mypy` corre en modo `strict` sobre `src` y `tests`; ruff tiene seleccionados `B, E, F, I, RUF, SIM, UP` con line-length 100.
- Las specs en `doc/spec/00N-*.md` son la fuente de verdad de requisitos por etapa; un cambio material de alcance actualiza la spec junto con el código.
