# Investigación: pendientes de las tools de texto (local-delegate 0.56.0, rama main)

Solo lectura. Nada editado, ningún test corrido, 0 llamadas local_*: MCP desactivado.
Las líneas son del `main` actual (commit 14cab532).

## Tabla

| Pendiente | Vigente | Causa (fichero:línea) | Tamaño | Grupo |
|---|---|---|---|---|
| #733 summarize con `focus` presenta como hechos términos que solo están en el foco | Sí | `_focus_missing` (`server.py:7841-7862`) solo mira en un sentido: términos del foco que están en la entrada y faltan en el resumen. No hay ninguna comprobación de términos del foco que están en el resumen y no en la entrada. `grounding.check` (`grounding.py:97-113`) solo busca siglas, cifras y palabras de otro alfabeto: «Ollama» o «vLLM» pasan porque son letras latinas (`grounding.py:184-197`). Además, `_focus_clause` (`server.py:7766-7773`) pide «conserva literales los datos» del foco sin decir que puede no estar. | M | C |
| #733 (comentario) falso aviso de término ausente que sí está en el resumen | Probable | Hipótesis sin reproducir. `_without_bare_headings` (`server.py:7807-7827`) quita los títulos con menos de 3 palabras de cuerpo, así que un término que solo sale en un título corto cuenta como ausente. El otro sospechoso es la raíz de `sections.focus_terms_in` (`sections.py:1107-1137`) con una forma flexionada. | S | C |
| #734 `benchmark --n-cpu-moe` solo etiqueta | Sí | `benchmark.py:1514` define el flag y `benchmark.py:1384` solo lo copia al registro (`variant.n_cpu_moe`). Ningún camino lo pasa al servidor. | S (aviso y renombre) / M (aplicarlo vía llama-swap) | E |
| #735 extract sobre JSONL cruza valores entre campos | Sí | `cross_fill.labelled_rows` (`cross_fill.py:224-238`) solo trata JSON como un objeto único (`json.loads` de todo el texto). Un JSONL falla al parsear y cae al recorrido por líneas `label: valor`, que produce etiquetas basura. Además, por diseño, una etiqueta repetida o un empate se quedan callados (docstring, `cross_fill.py:22-24`), y eso es justo el caso de JSONL. | M | D |
| #736 extract elige el candidato equivocado entre dos sin avisar | Sí | No hay ninguna comprobación de ambigüedad: `cross_fill` exige que el valor aparezca una sola vez y que otra clave pedida encaje mejor (`cross_fill.py:16-24`). Con dos repos del mismo modelo no se cumple ninguna de las dos condiciones y no sale nada. | M | D |
| #737 rol `code` da HTTP 500/502 y pasa al modelo de respaldo | Parcial | Las evidencias son de la 0.55.0 con `qwen36-35b-a3b`. En la 0.56.0 `code` es `inkling2-mini` (`config.py:303`), así que el 500 de Qwen ya no aplica tal cual. Lo que sigue vigente es que el aviso pierde la causa: `_post_chat` guarda el cuerpo del error (`server.py:2633-2644`, `body=e.response.text[:300]`), pero `_fallback_notice` (`server.py:2132-2145`) solo muestra `http_500`. | S | E |
| #738 lint_summary inventa recuentos por módulo de `unittest -v` y no respeta `max_words` | Sí | `runner_totals._totals_line` (`runner_totals.py:134-150`) reconoce cargo, jest y pytest, pero no el `Ran N tests in Xs` / `OK` / `FAILED (failures=N)` de unittest. Por eso `_test_figures` (`server.py:8180`) no añade el total. `_lint_counts` (`server.py:8233`) solo cubre ruff, flake8 y tsc. El prompt pide «cantidad por tipo… agrupados por archivo» (`server.py:7678-7685`) y el modelo agrupa por módulo y se inventa las cifras. El tope del rol long es `2·(3·w+128)` (`server.py:7127-7142`): con w=120 da 976 tokens, el modelo escribe primero el desglose y el corte se come el total. | M | A + B |
| #739 summarize troceado ignora `max_words`, cuela «No se ha proporcionado ningún fragmento» y deja palabras sueltas | Sí | (1) `allocate_words` (`sections.py:1007-1013`) reparte 40 palabras entre 14 trozos. Como no llega al mínimo de 40 por trozo, el reparto es proporcional puro, con al menos 1 palabra (`sections.py:927-929`). Dentro de cada trozo pasa lo mismo por sección, así que el prompt pide «unas 1 palabras» por sección (`server.py:7876-7891`). De ahí las «palabras sueltas». (2) Los títulos no cuentan en el límite (`_STRUCTURED_NOTE`), el tope suma un colchón de 24 tokens por sección (`server.py:7913-7925`) y ningún paso compara las palabras escritas con `max_words`. (3) Ningún filtro descarta un trozo vacío o solo de espacios antes del map (`_chunk_user`, `server.py:~8003-8014`; `chunks_by_sections`, `sections.py:954-1005`), y el parcial con la queja del modelo se concatena tal cual (`reduce="concat"`, `server.py:~6340`). Esta última parte es hipótesis: no localicé qué trozo llega vacío. | M-L | B + C |
| Tarjeta: explain_code sobre un fichero enorme manda todos los trozos | Sí | Los trozos se arman sobre todo el fichero sin mirar la pregunta (`server.py:10403-10411`). Las coincidencias exactas (`line_check.piece_hits`, `server.py:~10287`) solo se usan como pista dentro de cada trozo, no para elegir qué trozos mandar. | M | B |
| Tarjeta: el presupuesto del trozo de explain_code no cuenta la pregunta | Sí | `_map_budget` es el 80 % de `max_chars` (`server.py:5811-5813`), sin restar nada. explain_code lo usa tal cual (`server.py:10219`) y la pregunta va en cada map, en el reagrupado y en el reduce (`server.py:~10240-10330`) sin tope de longitud. | S | B |
| Tarjeta: lint_summary corta pasos intermedios en logs muy grandes | Parcial | Desde la 0.36.1 el paso final ya no se corta. El map sigue pidiendo al modelo una línea por fichero con sus códigos (`_lint_map_user`, `server.py:7554-7577`), con un tope de `2·(3w+96)` (`server.py:7157-7160`). Lo que el programa ya sabe (ficheros y códigos de `lint_patterns.per_file_code_counts`) se sigue pidiendo al modelo en cada trozo. | L | A |
| Tarjeta: el modelo mecánico (4B) pone cifras por fichero equivocadas en español | Parcial | Desde el #717, `_lint_counts` (`server.py:8233-8295`) añade el bloque de recuentos calculado por el programa y avisa si no cuadra (`lint_patterns.count_mismatches`). Pero solo lo hace para ruff, flake8 y tsc, y la cifra equivocada se queda en el texto: se avisa, no se quita. `MODEL_MECHANICAL` sigue siendo `gemma3-4b` (`config.py:295`). | M | A |
| Tarjeta: el rol long rechazaba su propia entrada mayor | Probablemente obsoleto | Tope de 48 000 caracteres (`config.py:366`) frente a `ctx_size 38400` (`matrix.py:69`). 48 000 caracteres son unos 12-24 mil tokens, y cabe salvo con texto muy denso. Falta la llamada real del caso `extraer-uvlock-48k`. | S | E |
| Tarjeta: medir y publicar la fidelidad de las tools | Sí | Solo existe `scripts/score_lint_fidelity.py`. No hay una batería común de fallos silenciosos por tool. | L | F |
| F-1 test del troceado con Inkling solo comprueba `max_tokens > BUDGET` | Sí | `tests/test_code_role_inkling.py:233` | S | E |
| F-2 test del razonamiento agotado usa un fallo ya armado | Sí | `tests/test_code_role_inkling.py:~425-432` (`inkling.answer = runs_out`) | S | E |
| F-3 el evento no lleva `backend_params` cuando un rol sin valores salta a Inkling | Sí | `server.py:4373` (`if role_params is None or not role_params.values: return {}`) | S | E |
| F-4 `_role_model` quita espacios del id y `_env` no | Sí | `backend_params.py:418` hace `.strip()`; `config.py:52-55` devuelve `raw` sin quitarle los espacios | S | E |
| F-5 conftest fija `code` en Qwen | Sí | `tests/conftest.py:25,53` (`SUITE_CODE_MODEL = "qwen36-35b-a3b"`) | S | E |

## Grupos de causa común y arreglo de raíz

La 0.54.0 aplicó «lo que el programa calcula no se le pide al modelo» a las líneas. Los grupos A a D son la misma idea aplicada a lo que falta: cifras, presupuestos, validación de la respuesta y ambigüedad. No propongo parches por tool. Propongo una capa común en cada caso.

### Grupo A: cifras que el programa podría contar y sigue pidiendo al modelo
Entran #738, el modelo mecánico que pone cifras por fichero equivocadas y lint_summary que corta pasos intermedios.

**Causa común:** hay lectores de hechos para algunos formatos (`runner_totals` para pytest, jest, cargo y go; `lint_patterns.per_file_code_counts` para ruff, flake8 y tsc), pero el prompt sigue pidiendo recuentos para todo (`server.py:7679`). Cuando el formato no tiene lector, el modelo cuenta, y se inventa. Cuando sí lo tiene, el programa avisa del error, pero la cifra mala se queda en el texto.

**Arreglo de raíz:**
1. Un único registro de lectores de hechos por formato, `facts(log) -> {totales, recuentos por grupo, formato}`. Hay que añadir unittest (`Ran N tests`, `OK`/`FAILED (failures=, errors=, skipped=)` y las líneas `test_x (pkg.mod.Clase.test_x) ... ok|FAIL|ERROR|skipped`, contadas por módulo). Así queda en un solo sitio lo que hoy está repartido entre `runner_totals` y `lint_patterns`.
2. Si hay hechos, el prompt **deja de pedir cifras** («no des cifras, las pone el programa») y el programa pone su bloque de recuentos **primero**, antes de la prosa. Hoy va detrás, con `_before_warnings`, y por eso un corte por `max_tokens` se come justo el total, como en #738. Las cifras del modelo que contradigan el bloque se quitan o se marcan en línea, no solo con un aviso al final.
3. En el map troceado de lint, los ficheros y códigos de cada trozo los fusiona el programa, y al modelo solo se le pide la descripción de cada código. Es la palanca de la tarjeta, y deja de depender de que el modelo obedezca.

**Tests:** fixture de `unittest -v` con ~15 módulos (verde y con fallos) para comprobar que el total y los recuentos por módulo salen del programa y que una cifra inventada se detecta. Test de que el bloque de hechos sobrevive a un `finish_reason=length` simulado. Regresión: los tests de #714, #717 y #684 intactos.
**Prueba en vivo:** sí. Hay que ver que gemma3-4b y gemma4-26b obedecen el «no des cifras» en español y en inglés (`--repeat 3`) y repetir la medición de 12 logs de más de 150 000 caracteres (criterio: 0 de 12 cortados).

### Grupo B: presupuestos que el programa reparte sin comprobar que se pueden cumplir
Entran #739 (puntos 1 y 2), #738 (`max_words` ignorado) y las dos tarjetas de explain_code.

**Causa común:** cada tool calcula a su manera cuántas palabras, caracteres y tokens le tocan a cada paso: `allocate_by_size`, `_map_budget`, `_structured_max_tokens`, `_lint_*_max_tokens`. Ninguna mira si el plan es viable (40 palabras para ~100 secciones), ninguna resta lo que el prompt ya lleva (la pregunta) y ninguna comprueba al final el `max_words` contra lo que salió. El trabajo tampoco se acota a lo relevante (todos los trozos de un fichero enorme).

**Arreglo de raíz:** una función de plan común, `plan_call(content, prompt_fixed, max_words, unidades)`, que:
- reste del presupuesto del trozo todo lo fijo del prompt (pregunta, inventario, notas), con un tope y un aviso si la pregunta es demasiado larga;
- detecte un plan imposible (`max_words < unidades × mínimo`) y cambie de estrategia en vez de pedir «1 palabra». Opciones: resumen plano de todo el documento, agrupar secciones, o avisar de entrada con la cifra mínima viable. La elección de estrategia la decide Yohan;
- elija los trozos según la pregunta cuando hay identificadores con coincidencias exactas (`line_check.check(...).found`): los trozos que los contienen y sus vecinos, y diga en el recibo cuántos se saltó;
- mida las palabras escritas frente a `max_words` y avise cuando se pase más de, por ejemplo, 1,5 veces.

**Tests:** CHANGELOG sintético de 100 secciones con `max_words=40`, que no debe pedir «unas 1 palabras» a ninguna sección y debe avisar. Pregunta de 5 000 caracteres en explain_code, para ver que ningún prompt pasa de `max_chars`. Fichero de 400 KB con un identificador en un solo trozo: se mandan N+vecinos trozos y el recibo lo dice. Aviso de `max_words` superado.
**Prueba en vivo:** sí. El CHANGELOG real (433 KB) con `max_words` 40, 150 y 600, y `server.py` con una pregunta de un identificador: tiempo y calidad frente a hoy.

### Grupo C: lo que devuelve el modelo no se valida contra la entrada en los dos sentidos
Entran #733, el comentario de #733 y #739 (puntos 2 y 3).

**Causa común:** las comprobaciones tras la respuesta van en un solo sentido y solo cubren algunas clases de token. `_focus_missing` mira lo que falta, pero no lo que sobra. `grounding` mira siglas, cifras y alfabeto, pero no nombres propios ni términos técnicos. Y no hay ningún detector de respuestas que no son contenido («No se ha proporcionado ningún fragmento», un trozo vacío) ni de texto degradado.

**Arreglo de raíz:** ampliar `grounding.check` como un único punto de validación tras cada respuesta:
- marcar los nombres propios y términos técnicos del resumen (mayúscula a mitad de frase, mezcla de mayúsculas, `x.y`, `palabra-con-guion`) que no están en la entrada, y señalar aparte los que salen del `focus` («término del foco que el documento no trata»);
- que la cláusula del foco diga en el prompt: «si el texto no lo trata, dilo»;
- descartar antes del map los trozos vacíos o solo de espacios, y reconocer en los parciales la plantilla de «no hay texto» del modelo, para quitarla y contarla en el aviso;
- detectar las secciones degradadas (un cuerpo de menos de N palabras, hecho de pares «**X** y.») y avisar, sin dar el resultado como éxito.

Para el falso aviso del comentario, comprobar primero si el término estaba solo en un título corto (`_without_bare_headings`) y, si es así, contar el título como mención cuando el término del foco está en él.

**Tests:** entrada sin «Ollama» y foco que lo nombra: el resumen que lo afirma da aviso. Parcial con la plantilla de «no hay texto»: no llega al resultado. Trozo solo de espacios: no se manda. Término del foco en un título con cuerpo corto: sin falso aviso.
**Prueba en vivo:** sí. La transcripción de ~25 KB de #733 (o una equivalente) con el mismo foco, y medir el ruido del nuevo detector de nombres sobre los resúmenes guardados en el log (como se hizo en #630: 36 de 90).

### Grupo D: extract calla justo cuando hay ambigüedad
Entran #735 y #736.

**Causa común:** `cross_fill` se diseñó para avisar solo cuando el valor es único y otra clave encaja mejor. Un valor repetido, una etiqueta repetida en varios registros (JSONL) o dos candidatos del mismo tipo (dos repos `org/nombre`) se quedan callados a propósito, y esos son los casos donde el modelo se equivoca. Además, la estructura de registros (JSONL, arrays de objetos) no se lee.

**Arreglo de raíz:**
- `labelled_rows` lee JSONL y arrays de objetos como registros con índice (`registro 2.avg_ts`).
- Un control nuevo, `ambiguous_keys` (`{key: {"value", "candidates"}}`): se dispara cuando el valor elegido viene de una etiqueta presente en dos o más registros, o cuando la fuente tiene dos o más valores con la misma forma que el elegido (por ejemplo, ids `org/repo` o nombres `.gguf`) y el campo no los distingue.
- Para JSONL y JSON, dar al modelo los registros numerados, o dejar que el programa responda cuando el nombre del campo combina un discriminador y una clave (`prefill_avg_ts` → el registro con `n_gen: 0`). Esto último es opcional y solo con una regla clara.

**Tests:** el JSONL de dos líneas de `llama-bench` del #735 y el Markdown con `orgA/Modelo` y `orgB/Modelo-GGUF` del #736: los dos tienen que avisar. Regresión: los tests de #650 y #586 de `cross_fill` sin cambios.
**Prueba en vivo:** sí, con los dos casos del issue, para medir cuántas veces avisa sin motivo en extracciones reales.

### Grupo E: backend, banco de pruebas y seguimientos (no es la familia de las tools de texto)
Entran #734, #737, la tarjeta del rol long y F-1 a F-5. Son arreglos puntuales y legítimos, porque no son síntomas de texto.

- #737: incluir en `_fallback_notice` un extracto saneado y corto del cuerpo del error, y en el evento el campo `fallback_detail`. Rehacer la prueba con Inkling en la 0.56.0 antes de dar el issue por vigente. Si no se repite, cerrarlo como de la 0.55.0 y Qwen.
- #734: o se aplica (pidiendo a llama-swap un perfil con `-ncmoe N`) o se renombra a `--label-n-cpu-moe` con un aviso.
- F-4: hacer `.strip()` en `_env` también para los ids de modelo, o no hacerlo en `_role_model`, pero lo mismo en los dos sitios. F-1, F-2, F-3 y F-5: ajustes de tests y del panel.
- Rol long: una sola llamada real de ~48 000 caracteres y cerrar la tarjeta.

**Prueba en vivo:** #737 (Inkling), el rol long y el tiempo del rol `code` en el panel.

### Grupo F: batería de fidelidad (transversal)
La tarjeta de fidelidad tiene que ser el armazón de las pruebas de A a D: cada caso de los issues (#733, #735, #736, #738, #739, #586) es un caso de la batería, con una cifra por tool (campos cruzados, términos inventados, cifras inventadas, presupuesto incumplido). Así se mide la causa común antes y después, y no síntoma a síntoma. Tamaño L.

## Lo que NO pude comprobar
- Qué trozo exacto de #739 llega vacío al modelo. Hay dos hipótesis, el troceado por párrafos o líneas y un trozo de continuación vacío, y no reproduje ninguna.
- La causa del falso aviso del comentario de #733. Las dos hipótesis vienen del código, no de una reproducción.
- Si Inkling 2 Mini también da 5xx (#737): requiere backend.
- Si el rol long acepta 48 000 caracteres reales: requiere backend.
- Si el modelo obedecería «no des cifras» o «si no lo trata, dilo»: requiere prueba en vivo.
- No leí el cuerpo completo de `_chat_map_reduce` (líneas ~6100-6630) ni los tests existentes de cada función. Las líneas marcadas con «~» son aproximadas.
- No corrí ningún test.

## Procesos
No lancé procesos en segundo plano, servidores, agentes ni esperas. No queda nada abierto.
0 llamadas local_*: MCP desactivado (por orden del encargo, aunque las tools aparecieron cargadas a mitad de sesión).
