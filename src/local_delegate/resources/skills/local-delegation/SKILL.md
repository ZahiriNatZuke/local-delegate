---
name: local-delegation
description: Regla y catálogo para delegar pasos mecánicos (resumir, clasificar, extraer, boilerplate, mensaje de commit desde un diff, traducir texto o archivo, resumir salida de lint/tests/CI, explicar código, describir una imagen, verificar si el backend local está disponible) a modelos locales vía las tools local_* del MCP local-delegate, para conservar cuota de la suscripción. Consúltala cuando vayas a resumir/clasificar/extraer de archivos o texto largos, generar boilerplate de código, describir/leer una imagen, o hacer una primera pasada mecánica — antes de generarlo tú mismo.
---

# Delegación a modelos locales (MCP `local-delegate`)

Tienes un servidor MCP (`local-delegate`) que expone modelos de un endpoint compatible con OpenAI
(locales en una GPU propia vía llama-swap, Ollama, LM Studio o vLLM, o de pago) como herramientas
**texto/imagen→texto**. Delegar
a ellas **conserva cuota de la suscripción**: la generación verbosa y los inputs grandes (o
una imagen entera) se quedan fuera de tu contexto.

## Regla de oro

> **¿Puedo describir el paso en UNA frase con un formato de salida explícito?**
> → **sí** → usa una tool `local_*`.
> → **no** (necesita razonamiento, arquitectura, criterio, multi-fuente) → **hazlo tú**.

## El mayor ahorro: `path` en vez de `text`

Para archivos/documentos grandes, pasa **`path`** (no leas el archivo tú primero). Las
tools que aceptan `path` **leen el archivo del lado del servidor**, así el contenido
completo **nunca entra a tu contexto** — solo recibes el resultado corto.

## El coste de no delegar

Leer un archivo de 100 KB con `Read` cuesta ≈ 25 000 tokens de tu contexto. La misma
tarea con `local_summarize(path=…)` cuesta ≈ 200 tokens (solo el resumen que vuelve).
Esa diferencia es la que se pierde cada vez que se lee un archivo grande a mano en vez
de delegarlo.

## Catálogo de tools

| Tool | Cuándo | Args clave | Devuelve |
|---|---|---|---|
| `local_summarize` | Resumir texto o archivo largo | `path` **o** `text`, `max_words`, `focus` (qué te interesa conservar) | Resumen (prosa) |
| `local_classify` | Etiquetar en categorías fijas | `text`, `labels[]` | Una etiqueta |
| `local_extract` | Sacar campos estructurados | `fields[]`, `path` **o** `text` | JSON |
| `local_boilerplate` | Generar código repetitivo | `spec`, `language`, `target` (ruta absoluta), `overwrite?` | Recibo: ruta y tamaño (el código va al archivo, no a tu contexto) |
| `local_delegate` | Escape genérico texto→texto | `task`, `input`, `output_format`, `model?`, `chunk?` | Texto |
| `local_lint_summary` | Resumir salida de lint/tests/CI | `path` **o** `text`, `max_words` | Resumen agrupado por archivo |
| `local_commit_msg` | Mensaje de commit desde un diff | `diff` **o** `path`, `style?` | Mensaje (revísalo siempre) |
| `local_translate` | Traducir texto o archivo | `target_lang`, `text` **o** `path` | Traducción |
| `local_explain_code` | Explicar qué hace un código | `code` **o** `path`, `question?` | Explicación (prosa) |
| `local_describe_image` | Describir una imagen o responder una pregunta sobre ella | `path`, `question?` | Descripción (prosa) |
| `local_job` | Correr en segundo plano una tool de lectura con `path` larga | `action` (`start`/`status`/`cancel`), `tool`, `arguments`, `job_id`, `wait_s?` | Id del trabajo; al consultar, estado y progreso o el resultado |
| `local_status` | Diagnóstico de solo lectura | — | Backend/catálogo/log/VRAM |

Los ids de modelos del catálogo (mecánico/largo/código/visión) son configurables por
env y pueden cambiar entre máquinas: consulta `local_status` para ver el catálogo
activo en vez de asumir nombres fijos. Código usa por defecto `inkling2-mini`, que razona antes
de responder (explicar código tarda ~40 s); sin esa entrada, `LOCAL_DELEGATE_MODEL_CODE=qwen36-35b-a3b`.
Visión usa por defecto `qwen36-35b-a3b-vision`; en una
máquina con menos VRAM, `LOCAL_DELEGATE_MODEL_VISION=gemma4-12b`. `local_describe_image` es **solo imagen→texto**
(describir, leer texto visible, responder una pregunta puntual) — nunca genera ni edita
imágenes. Y **no mide**: sirve para el contenido y la composición general, no para verificar
alineación, tamaños, distancias ni si un texto salta de línea; eso se mide (en una página web,
en el DOM con `getBoundingClientRect`).

## Documentos largos

`local_translate` (y `local_delegate` con entradas largas) parten el texto por límites
naturales —headers Markdown, párrafos— y procesan cada trozo en su propia llamada,
concatenando las salidas en orden. Un documento de 20 000+ caracteres vuelve **completo**,
sin el aviso de salida truncada (`[local-delegate warning: …]`). Esa estrategia sirve para
transformar todo el texto (traducir, reescribir, reformatear); para tareas de reducción sobre
el conjunto (contar, elegir el máximo, un único resumen global) usa `local_summarize` o
`chunk='off'`.

## Cuándo SÍ delegar (ejemplos)
- Resumir un log/archivo grande para saber qué contiene → `local_summarize(path=…)`.
- Clasificar un issue/mensaje en bug/feature/pregunta → `local_classify`.
- Extraer `{nombre, error, endpoint}` de un texto → `local_extract`.
- Generar el esqueleto de un CLI/argparse, un dataclass, un parser → `local_boilerplate(target=…)`,
  que lo deja escrito en el archivo en vez de devolverte el código.
- Resumir la salida de un lint/test/build largo volcada a fichero → `local_lint_summary(path=…)`.
- Redactar el mensaje de commit a partir de un `git diff` → `local_commit_msg`.
- Traducir un texto o archivo → `local_translate`.
- Explicar qué hace un archivo de código antes de tocarlo → `local_explain_code(path=…)`.
- Describir una captura de pantalla o leer texto de una imagen → `local_describe_image(path=…)`.
- Una lectura con `path` que va a tardar (un fichero enorme, muchos trozos) sin quedarte
  esperando → `local_job(action="start", tool=…, arguments={…})` y luego
  `local_job(action="status", job_id=…)` (espera hasta 20 s por consulta).
- Verificar que el backend local está vivo antes de delegar en masa, o diagnosticar un
  fallo → `local_status`.
- Primera pasada mecánica antes de tu revisión fina.

## Subagentes

Un subagente no carga esta skill ni las tools `local_*` por su cuenta (son diferidas): si su
prompt no se lo manda, lee los archivos enteros con `Read`.

**Un agente con lista cerrada** (`tools:` en su definición) solo ve lo que esa lista nombra: sin
`ToolSearch` ni `mcp__local-delegate__local_*` no puede cargar nada. Para ese caso, quien orquesta
hace la delegación antes y le pasa el resultado en el prompt, o lanza un tipo que herede las tools
de la sesión (`disallowedTools` en vez de `tools:` para quitarle la escritura) o que nombre las
`local_*`. El subagente, si se encuentra así, lee por rangos con `offset`/`limit` y lo dice en su
informe, sin insistir. Los hooks lo reconocen por su definición (`agent_type` → `.claude/agents/`)
y ni le recuerdan cargar las tools ni le bloquean la lectura.

**Si orquestas** y el encargo de un subagente exige leer un fichero de más de ~200 líneas o una
salida larga (lint, tests, CI, logs), el paso 1 de su prompt es una delegación concreta. La
condición es un hecho que se cumple o no, no un «si te conviene»; si no se cumple (un diff corto,
unos pocos ficheros pequeños, correr un comando), no añadas el paso: no ahorra nada y alarga el
encargo.

1. Cargar las tools: `ToolSearch("select:mcp__local-delegate__local_extract,mcp__local-delegate__local_explain_code")`.
2. Una llamada con tool, `path` y pregunta.

**Si eres el subagente**, ante un archivo grande localiza y lee el rango: pide a
`local_extract` o `local_explain_code` (con `path`) las líneas que necesitas y lee solo ese
rango con `Read(offset=…, limit=…)`. Citar `archivo:línea` o editar justifica leer el rango,
no el archivo entero. Con `local_extract`, el nombre del campo tiene que pedir líneas
(`…_con_lineas`, `numero_de_linea`, `linea_inicio`); un campo sin esa palabra no da líneas. Las
líneas las calcula siempre el programa, nunca el modelo, y el valor es una lista de
`{"name", "start", "end"}`: lee con `offset=start` y `limit=end-start+1`. Rinde mejor cuando el
nombre dice qué quieres de un fichero con índice (`funciones_con_lineas` de un `.py` o `.ts`,
`secciones_con_lineas` o `requisitos_con_lineas` de un Markdown, `ficheros_con_lineas` de un diff):
entonces contesta el índice, sin modelo (`_local_delegate.located` dice por qué camino). Un elemento que sale en `_local_delegate.unlocated` se
busca con `grep -n`, no leyendo el fichero entero. Un fallo determinista (JSON cortado, un tipo
que no cuadra en `type_mismatch_keys`) da lo mismo si repites la misma llamada.

Ejemplo de **revisión** (paso 1 del prompt de un revisor):

> 1. Carga las tools con `ToolSearch("select:mcp__local-delegate__local_extract,mcp__local-delegate__local_explain_code")`.
> 2. `local_extract(path="src/api/orders.py", fields=["funciones_que_validan_entrada_con_lineas"])`.
> 3. Lee solo esos rangos con `offset`/`limit` y cita `archivo:línea`.

Ejemplo de **implementación** (paso 1 del prompt de quien programa):

> 1. Carga las tools igual que arriba.
> 2. `local_explain_code(path="src/billing/invoice.py", question="¿En qué líneas se calcula el total y dónde se aplican los descuentos?")`.
> 3. Lee solo ese tramo con `offset`/`limit` y edítalo.

## Cuándo NO delegar
- Diseño/arquitectura, decisiones de trade-offs, refactors amplios.
- Research multi-fuente o razonamiento encadenado.
- Cualquier cosa donde la calidad del resultado dependa de criterio, no de formato.
- Código crítico o sutil: úsalo como borrador y **revísalo siempre**.

## Notas
- Las tools devuelven **solo texto**; el modelo local no usa tool-calling.
- Si una tool devuelve `[local-delegate error] …`, es que el backend no respondió;
  cae de vuelta a hacerlo tú y avisa. Usa `local_status` para diagnosticar por qué.
- La primera llamada a un modelo puede tardar unos segundos (cold-load del swap).
- El dashboard (`http://127.0.0.1:9393`) muestra el ahorro acumulado, las delegaciones en
  curso y si el cómputo corrió en el backend local o en uno remoto.
