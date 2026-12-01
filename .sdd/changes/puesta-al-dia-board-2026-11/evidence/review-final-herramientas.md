# Revisión final adversarial T37: flujo de las tools de texto (juez A)

Fecha: 2026-12-01 01:08 (hora de Uruguay). Rama `chore/puesta-al-dia-0-57-0` (PR #742, 0.57.0). Solo lectura;
pruebas en un temporal con `PYTHONPATH=src` y el backend simulado (`server._call_model` sustituido), sin
backend real y con `LOCAL_DELEGATE_LOG` en un temporal.

Alcance: diff `origin/main...HEAD` de `server.py` (zonas cambiadas), `sections.py`, `grounding.py`,
`citations.py`, `structured_prefilter.py`, `transcript_digest.py`, `jobs.py`, `coalesce.py`, `clients.py`,
`gpu_contention.py`, `chains.py`, `matrix.py`, `config.py`, `line_check.py` (14 ficheros, +3990/−227).
Foco: lo que cruza bloques.

Recuento de confirmados: **alta 1, media 1, baja 1**.

## Confirmados

### 1. Los valores exactos del prefiltro pisan la respuesta del modelo con el subárbol entero
- **Gravedad**: alta (dato equivocado, en silencio y sin aviso).
- **Dónde**: `src/local_delegate/structured_prefilter.py:424` (`exact_values`), aplicado en
  `src/local_delegate/server.py:10391` (`data.update(exact_values)`); `server.py:10123` quita además su
  comprobación de tipo.
- **Camino**: un JSON mayor que la ventana (`max_chars` del rol, 48 000 en `long`) con una lista `comments`
  y un campo pedido que solo la **nombra** sin pedirla: `number_of_comments`, `comment_count`, `has_tags`.
  `match_fields` casa por raíz (`comment`, `tag`) con un único camino, `exact_values` toma el subárbol
  aunque el casamiento sea parcial (no exacto) y `data.update` sustituye la cifra o el booleano del modelo
  por la lista completa. Después `_recount_lists` (#586) tampoco corrige: el valor ya no es `None` ni una
  cifra (`server.py:9556`). La citación y `type_mismatch_keys` no lo ven porque el tipo se quitó.
- **Cómo lo comprobé**: `local_extract(fields=["number_of_comments","has_tags"], path=big.json)` con un JSON
  de 312 533 caracteres (20 comentarios, 2 etiquetas, un `log` grande) y el modelo simulado respondiendo
  `{"number_of_comments": 20, "has_tags": true}`. Salida: `number_of_comments` = lista de 20 objetos,
  `has_tags` = lista de 2; `_local_delegate.prefilter.exact = ["number_of_comments","has_tags"]`, sin aviso.
  Con `structured_prefilter` a pelo: `number_of_comments`, `has_tags`, `comment_count`, `tag_list` dan
  todos el subárbol.
- **Arreglo propuesto**: tomar el valor exacto solo cuando la clave casó **entera** (el rango
  `_EXACT_RANK`, el mismo nombre plegado) y el tipo pedido por el nombre no es cifra ni sí/no.

### 2. La cadena de respaldo de `long` se corta en el 26B cuando el backend no lo sirve y ya nunca llega a `code`
- **Gravedad**: media (regresión del respaldo frente a 0.56: antes `long -> loaded -> code`).
- **Dónde**: `src/local_delegate/chains.py:49` (`"long": (LOADED, config.MODEL_LONG_PREVIOUS, "code")`),
  con `server.py:4332` (`_next_hop` para tras un salto cuyo fallo no es de clase `model`) y
  `failures.py:159-162` (un 4xx es `request`).
- **Camino**: instalación nueva, Mac, o catálogo de llama-swap sin `gemma4-26b-a4b` (lo normal tras adoptar
  el catálogo de la 0.57). El largo (`qwen38-27b`) falla con un 5xx de modelo; el salto va al 26B, que
  está en `ALLOWED_MODELS` y por eso `_next_hop` no lo filtra; llama-swap contesta 400 por modelo
  desconocido (el doble de pruebas del repo, `tests/fake_switching_backend.py:113`, también); el 400 es
  `request` y la cadena se detiene. `inkling2-mini` no se intenta. El error final además nombra un modelo
  que el usuario no tiene. `doctor` (`checks.py:2783`, `_probe_fallback`) solo valida nombres, no que el
  backend sirva cada paso, así que nada avisa.
- **Cómo lo comprobé**: `server._with_fallback(MODEL_LONG, ..., role="long")` con `_call_model` simulado
  (27B → 500 de modelo, 26B → 400 `request`, resto → ok) y sin proveedor de `loaded`. Pasos resueltos
  `('loaded', 'gemma4-26b-a4b', 'inkling2-mini')`; llamadas hechas `['qwen38-27b', 'gemma4-26b-a4b']`;
  resultado `ok=False` «también fallaron gemma4-26b-a4b (http_400)».
- **Arreglo propuesto**: que el paso del modelo anterior solo cuente si la topología/`/models` lo sirve
  (saltarlo sin gastar salto si no), o que un 4xx de «modelo desconocido» en un salto no corte la cadena.

### 3. `local_extract` cita una cifra corta o un recuento en una línea cualquiera que contiene ese número
- **Gravedad**: baja (procedencia falsa en `_local_delegate.citations`; el valor no cambia).
- **Dónde**: `src/local_delegate/citations.py:68` (`for_extract`), llamado en `server.py:10593` **después**
  del recuento por programa (`server.py:10434`).
- **Camino**: un campo de recuento (`number_of_fixes` = 3, del modelo o de `_recount_lists`) se busca como
  palabra entera en el fichero y se cita la primera línea con un «3» suelto. `summary_block` ya exige al
  menos dos dígitos (`citations.py:118`), `for_extract` no.
- **Cómo lo comprobé**: `citations.for_extract({"number_of_fixes": 3}, "# Release notes\nPython 3 is
  required.\n- fix A\n- fix B\n- fix C\n")` → `{"line": 2, "text": "Python 3 is required."}`.
- **Arreglo propuesto**: no citar los campos recontados ni los de forma de recuento, y aplicar el mismo
  mínimo de dos dígitos que el resumen.

## Dudosos (sin camino comprobado de punta a punta)

- **Coalescencia entre clientes con el interruptor por cliente**: `coalesce.call_key` (`coalesce.py:67`) no
  mete el cliente en la clave, y `_delegation_off_text` (`server.py:4264`) depende de
  `clients.current_client()`. Una llamada de Codex y otra idéntica de Claude Code con el plugin apagado en
  `/plugin` comparten resultado: una de las dos recibe lo que correspondía a la otra. La ventana es corta
  (la respuesta «apagado» es inmediata) y no lo reproduje.
- **Celdas de afinidad hacia el 26B (`matrix.py:166`)**: la decisión de admitir `MODEL_LONG_PREVIOUS` como
  alternativa de las tools mecánicas es coherente con lo medido (las celdas de `matrix.py:116-120` se
  midieron contra ese modelo) y solo actúa si el 26B ya está cargado. Efecto lateral: tras un salto del
  hallazgo 2 al 26B, este queda cargado y las tools mecánicas pasan a él por afinidad hasta su TTL. No es un
  fallo, pero conviene que la nota de decisión lo diga. Si se adopta el arreglo del hallazgo 2 no cambia.

## Revisado sin hallazgos
`clients.attributed` y la atribución del dueño en `coalesce`; `transcript_digest.detect/digest` y su paso
por `local_summarize` (sin citas, aviso propio, troceado sobre el digest); `line_check._spans`;
`_extract_prefilter` en los caminos `no_match`, `not_smaller` y YAML de flujo.

## Llamadas `local_*`
0. Cargué `local_extract` y `local_summarize`, pero los rangos los localicé con `grep -n` sobre
funciones concretas (nombres ya conocidos por el diff), más rápido que un índice del fichero entero; los
ficheros grandes (`server.py`, `failures.py`, `structured_prefilter.py`) se leyeron solo por rangos.
