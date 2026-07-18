# Cómo crear una exposición virtual desde cero

Este documento describe el flujo completo para investigar, revisar, refinar, construir y publicar una nueva exposición a partir del catálogo local del museo.

El proceso está dividido en cinco estados:

```text
Catálogo
  → discovery
  → propuestas v0001, v0002, ...
  → exposición aceptada como draft
  → bundle 3D construido con Blender
  → exposición published en el menú
```

Los ejemplos utilizan una exposición sobre la figura de Ariadna.

## 1. Requisitos

### Catálogo

El catálogo normalizado debe existir en:

```text
output/catalog.json
```

Si todavía no existe, importa primero la base de datos:

```bash
uv run museum import \
  --source notion-export \
  --path db
```

### Dependencias de IA

Instala la integración con AWS Bedrock:

```bash
uv sync --extra llm
```

Por defecto, el proyecto utiliza:

- Perfil AWS: `sandbox`.
- Región: `eu-central-1`.
- Modelo: `eu.anthropic.claude-sonnet-5`.

Los defaults están centralizados en `src/settings.py`. Para cambiarlos localmente, copia el ejemplo de configuración:

```bash
cp .env.example .env
```

Después modifica únicamente los valores necesarios. La precedencia es:

```text
argumento CLI > variable de entorno > .env > valor por defecto
```

Las credenciales no deben guardarse en `.env`; deben permanecer en el perfil local de AWS.

### Blender

La fase de investigación no necesita Blender. Solo hace falta para construir el museo 3D después de aceptar una propuesta.

El proyecto requiere Blender 4.5 o posterior. Puede localizarse mediante `PATH`, `BLENDER_BIN` o el argumento `--blender-bin`.

## 2. Decidir los límites de la exposición

Antes de llamar a la IA, decide:

- Cuántas obras tendrá la exposición final.
- Si tendrá una o dos salas.
- Cuántas obras candidatas investigará Bedrock.
- El siglo que se utilizará para filtrar el catálogo.

Por ejemplo:

```text
Tema: figura de Ariadna
Obras finales: 6
Salas: 2
Candidatas investigadas: 20
Siglo: XIX
```

Las restricciones actuales son:

- Entre 1 y 24 obras finales.
- Una o dos salas.
- Entre 1 y 40 candidatas.
- El número de candidatas debe ser igual o superior al número de obras finales.

## 3. Validar el discovery sin llamar a Bedrock

Ejecuta primero un `dry-run`:

```bash
uv run museum exhibitions discover \
  --theme "Una exposición sobre la figura de Ariadna" \
  --slug ariadna \
  --artwork-count 6 \
  --room-count 2 \
  --candidate-count 20 \
  --century XIX \
  --dry-run
```

Esta operación:

- Valida el catálogo y los argumentos.
- Cuenta las obras elegibles.
- Calcula el slug y la ruta de salida.
- No llama a Bedrock.
- No escribe propuestas.
- No necesita Blender.

Un resultado válido tendrá un aspecto similar a:

```text
Valid discovery dry run: 190 eligible artwork(s), proposal output/proposals/exhibitions/ariadna/v0001.
```

## 4. Crear la primera propuesta

Ejecuta el mismo comando sin `--dry-run`:

```bash
uv run --extra llm museum exhibitions discover \
  --theme "Una exposición sobre la figura de Ariadna" \
  --slug ariadna \
  --artwork-count 6 \
  --room-count 2 \
  --candidate-count 20 \
  --century XIX
```

Bedrock realiza dos pasos:

1. Investiga el catálogo y selecciona veinte candidatas relevantes.
2. Elige seis de esas candidatas y construye una propuesta completa de dos salas.

El resultado se guarda en:

```text
output/proposals/exhibitions/ariadna/v0001/
├── discovery-report.json
├── exhibition-proposal.json
└── proposal.md
```

Estos archivos forman una propuesta inmutable y verificable. No representan todavía una exposición aceptada y no modifican el registro público.

## 5. Revisar la propuesta

### Revisión editorial

Abre el documento preparado para revisión humana:

```bash
less output/proposals/exhibitions/ariadna/v0001/proposal.md
```

Contiene:

- Título de la exposición.
- Resumen.
- Enfoque curatorial.
- Título de cada sala.
- Obras asignadas a cada sala.
- Autor e identificador de cada obra.
- Número total de salas y obras.

### Investigación y candidatas

La investigación completa se encuentra en `exhibition-proposal.json`, dentro de `research`:

```bash
jq '.research' \
  output/proposals/exhibitions/ariadna/v0001/exhibition-proposal.json
```

El campo `candidate_artwork_ids` contiene las veinte candidatas investigadas. `proposal.md` muestra las seis obras finalmente seleccionadas con título y autor.

### Temática y atmósfera de las salas

Para ver la tesis, los títulos de las salas, la atmósfera y la selección final:

```bash
jq '{
  title: .plan.title,
  thesis: .plan.thesis,
  rooms: [
    .plan.rooms[] | {
      title,
      atmosphere,
      artworks: [.artworks[].artwork_id]
    }
  ],
  route: .plan.route
}' output/proposals/exhibitions/ariadna/v0001/exhibition-proposal.json
```

`jq` es opcional. También puedes inspeccionar el JSON completo con:

```bash
uv run python -m json.tool \
  output/proposals/exhibitions/ariadna/v0001/exhibition-proposal.json
```

### Qué evaluar

Antes de continuar, comprueba:

- ¿La tesis responde realmente al tema solicitado?
- ¿Cada sala tiene una función narrativa clara?
- ¿La transición entre salas tiene sentido?
- ¿Las obras apoyan la tesis o solo tienen una relación superficial?
- ¿Ariadna es el centro de la exposición?
- ¿El recorrido termina con la obra adecuada?
- ¿La atmósfera de cada sala refuerza su temática?

No edites manualmente los tres archivos de la propuesta. Sus hashes se verifican antes de refinar o aceptar. Cualquier cambio manual invalida la propuesta.

## 6. Refinar la propuesta

Si no estás conforme, crea una nueva iteración:

```bash
uv run --extra llm museum exhibitions refine \
  --proposal output/proposals/exhibitions/ariadna/v0001 \
  --instruction "Haz que la primera sala presente a Ariadna como estratega y creadora del hilo. Dedica la segunda al abandono, la transformación y su apoteosis. Evita que Teseo sea el protagonista."
```

Se crea una nueva versión:

```text
output/proposals/exhibitions/ariadna/v0002/
```

`v0001` permanece intacta. Revisa la nueva propuesta:

```bash
less output/proposals/exhibitions/ariadna/v0002/proposal.md
```

Compárala con la anterior:

```bash
diff -u \
  output/proposals/exhibitions/ariadna/v0001/proposal.md \
  output/proposals/exhibitions/ariadna/v0002/proposal.md
```

### Ejemplos de instrucciones de refinado

Cambiar la estructura narrativa:

```text
Convierte la primera sala en una presentación de Ariadna como agente intelectual y la segunda en una reflexión sobre abandono, autonomía y transformación.
```

Cambiar la selección:

```text
Mantén seis obras, elimina las representaciones en las que Ariadna sea secundaria y prioriza imágenes relacionadas con el hilo, el laberinto, el abandono y la apoteosis.
```

Cambiar la puesta en escena:

```text
Haz la primera sala luminosa y neutral. Haz la segunda más íntima, dramática y cálida, manteniendo un recorrido legible.
```

Reforzar una conclusión:

```text
Termina el recorrido con una obra que presente la transformación de Ariadna como culminación y no como simple consecuencia del abandono de Teseo.
```

### Iteraciones sucesivas

Para continuar, utiliza siempre la versión más reciente:

```bash
uv run --extra llm museum exhibitions refine \
  --proposal output/proposals/exhibitions/ariadna/v0002 \
  --instruction "Reduce el protagonismo de Teseo y refuerza la relación entre el hilo y la capacidad de decidir."
```

Esto crea `v0003`:

```text
v0001 → v0002 → v0003 → v0004 ...
```

Cada versión es una alternativa completa e inmutable.

### Límite del refinado

`refine` conserva las candidatas investigadas durante el primer `discover`. Puede cambiar las seis obras finales, pero solo utilizando obras incluidas entre esas veinte candidatas.

Si quieres que la IA investigue obras diferentes, inicia otro `discover` con otro slug o una ruta de salida diferente. Por ejemplo:

```bash
uv run --extra llm museum exhibitions discover \
  --theme "Ariadna como símbolo de agencia, memoria y transformación" \
  --slug ariadna-agencia \
  --artwork-count 6 \
  --room-count 2 \
  --candidate-count 30
```

## 7. Aceptar la versión elegida

No aceptes una propuesta hasta estar conforme con sus obras, salas, recorrido y tesis.

Si eliges `v0003`:

```bash
uv run museum exhibitions accept \
  --proposal output/proposals/exhibitions/ariadna/v0003
```

La aceptación:

- Verifica los hashes de la propuesta.
- Verifica que el catálogo no haya cambiado.
- Crea un historial inmutable del plan.
- Copia una portada propiedad del proyecto.
- Añade la exposición al registro editorial.
- La deja en estado `draft`.
- No ejecuta Blender.
- No la publica en el menú.

Se crean o modifican estas rutas:

```text
output/plans/ariadna/
exhibitions/ariadna/cover.<extensión>
exhibitions/index.json
```

Por defecto, la portada utiliza la imagen de la obra final del recorrido. Puedes elegir otra imagen PNG, JPEG o WebP:

```bash
uv run museum exhibitions accept \
  --proposal output/proposals/exhibitions/ariadna/v0003 \
  --cover exhibitions/covers/ariadna.png
```

Una exposición aceptada no puede volver a aceptarse con el mismo slug. Si todavía necesitas cambios curatoriales, continúa refinando antes de ejecutar `accept`.

## 8. Validar la exposición aceptada

Valida todas las definiciones del registro:

```bash
uv run museum exhibitions validate \
  --catalog output/catalog.json
```

Esta operación comprueba el plan, el catálogo, la portada y las rutas sin ejecutar Blender.

Comprueba también el comando de construcción:

```bash
uv run museum exhibitions build \
  --slug ariadna \
  --catalog output/catalog.json \
  --dry-run
```

## 9. Construir el museo 3D

Ejecuta la construcción real:

```bash
uv run museum exhibitions build \
  --slug ariadna \
  --catalog output/catalog.json
```

El bundle generado se guarda en:

```text
output/exhibitions/ariadna/
├── complete-build-report.json
├── cover.<extensión>
├── exhibition-manifest.json
├── museum-content.json
└── museum.glb
```

Si el bundle ya existe y quieres reconstruirlo:

```bash
uv run museum exhibitions build \
  --slug ariadna \
  --catalog output/catalog.json \
  --replace
```

## 10. Publicar la exposición

La aceptación registra la exposición como borrador. Antes de publicarla, abre:

```text
exhibitions/index.json
```

Localiza la definición de Ariadna y cambia:

```json
"status": "draft"
```

por:

```json
"status": "published"
```

Valida nuevamente el registro:

```bash
uv run museum exhibitions validate \
  --catalog output/catalog.json
```

Publica todos los bundles marcados como `published`:

```bash
uv run museum exhibitions publish
```

El contenido público queda en:

```text
web/public/generated/exhibitions/
```

Inicia el visor:

```bash
npm --prefix web run dev
```

La exposición aparecerá en el menú inicial junto con el resto de exposiciones publicadas.

También puedes publicar los assets e iniciar el visor mediante:

```bash
make web-dev
```

## 11. Resumen del flujo

```bash
# 1. Validación local
uv run museum exhibitions discover \
  --theme "Una exposición sobre la figura de Ariadna" \
  --slug ariadna \
  --artwork-count 6 \
  --room-count 2 \
  --candidate-count 20 \
  --dry-run

# 2. Primera propuesta
uv run --extra llm museum exhibitions discover \
  --theme "Una exposición sobre la figura de Ariadna" \
  --slug ariadna \
  --artwork-count 6 \
  --room-count 2 \
  --candidate-count 20

# 3. Refinado
uv run --extra llm museum exhibitions refine \
  --proposal output/proposals/exhibitions/ariadna/v0001 \
  --instruction "Refuerza la agencia de Ariadna y reorganiza la narrativa de las salas."

# 4. Aceptación de la versión elegida
uv run museum exhibitions accept \
  --proposal output/proposals/exhibitions/ariadna/v0002

# 5. Validación
uv run museum exhibitions validate \
  --catalog output/catalog.json

# 6. Construcción 3D
uv run museum exhibitions build \
  --slug ariadna \
  --catalog output/catalog.json

# 7. Cambiar manualmente el status a published en exhibitions/index.json

# 8. Publicación
uv run museum exhibitions publish

# 9. Visor
npm --prefix web run dev
```

## 12. Problemas frecuentes

### `CURATION_OUTPUT_EXISTS`

La versión de destino ya existe. Las propuestas son inmutables: refina desde la última versión o utiliza otro slug o `--output`.

### `CURATION_STALE_BASE`

El catálogo, la propuesta o el registro cambió durante el proceso. Conserva el mismo `output/catalog.json` desde `discover` hasta `accept`. Si el catálogo debe cambiar, inicia un discovery nuevo.

### Error de perfil o credenciales AWS

Comprueba el perfil configurado:

```bash
aws sts get-caller-identity --profile sandbox
```

Puedes cambiar el perfil en `.env`:

```dotenv
AWS_PROFILE=otro-perfil
```

### No aparece en el menú

Comprueba que:

1. La exposición está en `exhibitions/index.json`.
2. Su estado es `published`.
3. Existe `output/exhibitions/<slug>/exhibition-manifest.json`.
4. Has ejecutado `museum exhibitions publish` después del último cambio.

### El bundle ya existe

Reconstrúyelo explícitamente:

```bash
uv run museum exhibitions build \
  --slug ariadna \
  --catalog output/catalog.json \
  --replace
```


```
uv run --extra llm museum exhibitions discover \
  --theme "Una exposición sobre la figura de Ariadna" \
  --slug ariadna  

uv run museum exhibitions validate --catalog output/catalog.json  

uv run museum exhibitions accept --proposal output/proposals/exhibitions/ariadna/v0001

uv run museum exhibitions build --slug ariadna --catalog output/catalog.json


uv run museum exhibitions accept --proposal output/proposals/exhibitions/menades/v0001
uv run museum exhibitions build --slug menades --catalog output/catalog.json
uv run museum exhibitions set-status --slug menades --status published
uv run museum exhibitions publish

```