# T29 — prueba en vivo completa contra el backend real (2026-11-30 23:48 a 2026-12-01 01:00, hora de Uruguay)

Rama `chore/puesta-al-dia-0-57-0` instalada en el daemon (`local-delegate --version` da 0.56.0;
`local_status`: long = qwen38-27b, respaldo gemma4-26b-a4b, code = inkling2-mini). Todo dentro de la
ventana de prueba `w-20261130T234834Z` (más las `fidelity-suite` que abre el propio script).
Hecha por un agente de la sesión principal. La GPU se compartió con un laboratorio de otro agente
hasta las 00:14; los fallos de ese tramo (ver «Contención») no cuentan contra el producto.

## 1. Casos de cada issue

| Issue | Caso | Resultado | Evidencia |
|---|---|---|---|
| #586 | `n586_empty_source` (batería) | **falla** (parcial) | `comments_authors_and_gist` ya sale null; `review_adjustments_requested` sale null en vez de `quick_mode`. El modelo no lo extrae; no inventa nada. Es el límite ya anotado en T42. |
| #593 | `n593_focus_heading_children` | pasa | batería en vivo |
| #733 | `n733_focus_terms` | pasa | sin dar como hechos Zephyrix/Quorrel/Vantaris |
| #734 | `benchmark --help` | pasa | la opción es `--label-n-cpu-moe` y la ayuda dice «Solo ETIQUETA el resultado» |
| #735 | `n735_jsonl_crossed` | pasa | valores de su línea |
| #736 | `n736_two_repos` | pasa | `orgB/Model-GGUF` |
| #737 | `local_explain_code` sobre `attribution.py` (33 171 bytes, 36 916 caracteres leídos, 3 partes en 4 pasadas), «Lista las funciones con sus líneas» | pasa | respuesta del rol code (Inkling) con 38 funciones y sus líneas, sin HTTP 500 ni aviso de respaldo |
| #738 | `n738_budget`, `n738_unittest_counts` (batería) y un `unittest -v` propio de 15 módulos y 328 tests en verde | pasa | `local_lint_summary` dio los 15 recuentos por módulo exactos (22, 16, 24, 32, 13, 14, 38, 29, 15, 23 y 5 módulos más) y el total «Ran 328 tests… OK», sin llamar al modelo |
| #739 | `n739_chunked_budget` (batería) | pasa | |
| #739 | CHANGELOG real, ver sección 2 | **parcial** | comentario en el issue (resto de plantilla colada, bloques repetidos, presupuesto superado) |
| #743 | `local-delegate doctor > fichero` con la codificación por defecto | pasa | sin `UnicodeEncodeError`; los símbolos que cp1252 no tiene salen como `?` y termina con 3 avisos |
| #747 | `benchmark --probe-process llama-server` (sin `.exe`) | pasa | `find_pids('llama-server')` = `find_pids('llama-server.exe')` = [pid vivo]; las filas llevan `pids: [40880]` (antes `[]`). Las 15 filas se anulan por `zero_vram_samples`, no por RAM, porque el backend directo pide clave (HTTP 401) y sin respuesta no hay muestras de VRAM: esa parte no se puede probar sin la clave. |
| #748 | `local_extract` sobre un JSON de 63 352 caracteres con las claves `limits` y `hotspots` (objeto y pares) | pasa | devuelve `{"x":1,"y":10}` y `[["f1",285],["f2",73]]` con `prefilter.applied=true` (108 de 63 352 caracteres) |
| #748 | el mismo con las claves de una letra `a` y `b` (la repro literal del issue) | **falla** | `a` y `b` null, `prefilter: no_match` («ninguna clave del documento coincide»); avisa de que el null puede ser «no visto». Anotado en el comentario del issue. |
| #749 | `transcript_digest.detect` sobre las 158 sesiones reales más recientes de Claude Code | pasa | 157 `claude`, 1 `None` (un fichero vacío de 0 bytes) |

## 2. CHANGELOG real (435 158 caracteres, 80 secciones) y rol long

`local_summarize(path=CHANGELOG.md)`, rol long (qwen38-27b), 15 a 17 trozos:

| `max_words` | tiempo | palabras del resultado | avisos | lectura |
|---|---|---|---|---|
| 40 | 415 s (247 s de turno) | 184 (4,6 veces) | agrupó 80 secciones en 5 bloques; excede 1,5 veces; esperó turno | completo, sin «No se ha proporcionado…», aunque con cuerpos genéricos |
| 150 | 542 s (88 s de turno) | 290 (1,9 veces) | agrupó 79 en 17 bloques; 2 secciones sin resumir; excede 1,5 veces | **la línea «Sin información disponible para resumir esta sección específica.» se cuela bajo 0.47.1 sin aviso; `0.48.0` sale dos veces y hay bloques solapados (0.20.0/0.19.0/0.18.1)** |
| 600 | 423 s | no contadas con programa; sin aviso de exceso | agrupó 46 en 17 bloques; 3 secciones sin datos de su fuente | completo, un bloque por versión |

Rol long con unas 48 000 caracteres densas: el tope sigue en 48 000 (`local_status`); en la prueba de
T42 con el lockfile respondió sin rechazo. Hoy: `local_extract` sobre el JSON de 63 340 caracteres
(2 trozos, 33 s) respondió sin rechazo por contexto. No se repitió el lockfile exacto.

## 3. Batería en vivo y `--repeat 3`

Batería (`scripts/fidelity_suite.py --live`, 24 s): `fidelity-live.json`.

| Caso | Antes (0.55.0, grabado) | Después (esta rama, en vivo) |
|---|---|---|
| n586_empty_source | falla | falla (solo `review_adjustments_requested`) |
| n593_focus_heading_children | — | pasa |
| n733_focus_terms | falla (3 términos inventados) | pasa |
| n735_jsonl_crossed | falla | pasa |
| n736_two_repos | falla | pasa |
| n738_budget | falla (51 palabras para 20) | pasa |
| n738_unittest_counts | falla | pasa |
| n739_chunked_budget | falla | pasa |

Total: antes 7 de 7 fallaban; ahora **1 de 8**.

`--repeat 3` (el script no tiene la opción; un guion propio (no versionado; las salidas están en `t29/repeat3-es-en.json`) llamó 3 veces a `local_summarize` por caso y
idioma sobre un texto de 700 caracteres con cifras, `max_words=60`):

| Caso | es | en | Lectura |
|---|---|---|---|
| «si no lo trata, dilo» (foco: seguridad y cifrado, ausente del texto) | 3 de 3 lo dice | 3 de 3 lo dice | pasa. En 2 de 3 de es añade además «se evitaron problemas de seguridad», una frase tomada del foco |
| «no des cifras» | **0 de 3**: aparecen 120, 15 (y 14) | **0 de 3**: 14, 120, 15 en las tres | el modelo no obedece; sin aviso del programa |

Un hallazgo de contexto: con un texto en inglés y el idioma de respuesta fijado a es, el resumen sale
en español; es lo configurado.

## 4. Logs grandes (12 de más de 150 000 caracteres)

Doce logs públicos de la CI del repo (`gh run view --log`, de 1 a 2,3 MB), recortados a 170 000
caracteres, con `local_lint_summary(path, max_words=100)`; cada uno 5 trozos y 6 pasadas.

| Resultado | Logs |
|---|---|
| Completos: 5 partes, 6 pasadas, resumen con totales y lista de ficheros, ninguno cortado ni con error | **12 de 12** |
| Con «Y otros N ficheros que nombra el log no tienen entrada» (aviso de lo omitido) | 12 de 12 (N entre 7 y 45) |
| Tiempo por log, con hasta 4 trabajos a la vez | de 320 s a 674 s |

Dos de los doce resúmenes dicen «hooks.json: sintaxis JSON inválida» en un log de CI verde: el log
trae un paso de prueba llamado «validate falla con un hooks.json roto» (rompe el fichero a propósito);
el modelo lo toma como un error. Es una lectura equivocada del modelo, no un corte; se anota sin issue.

## 5. Resto de T29

| Prueba | Resultado |
|---|---|
| `codex exec` con `local-delegate summarize` (T14) | **falla**: en el sandbox de Codex (0.172.0, por defecto y `read-only`) cualquier subcomando de `local-delegate` sale con `error: uv trampoline failed to canonicalize script path`. Issue abierto: #751. El resumen en sí funciona desde el shell normal. |
| `service` (T18) | solo `status`: «El servicio LocalDelegateDaemon está registrado», salida 0. `install` y `uninstall` reales **no se probaron**: esta PC ya tiene esa tarea programada con el daemon real y `uninstall` lo quitaría. |
| Aviso de T22 (subagente termina) | el script funciona (`{"systemMessage": "El subagente hizo 10 llamadas local_* …"}` sobre un transcript real de subagente), pero el hook no está en `~/.claude/settings.json` de esta PC (hace falta `install` de la rama), así que no se pudo ver el aviso en el hilo principal: queda para la sesión principal. |
| Turno común (T26) | visto en vivo: `esperando turno, puesto 1 de la cola (modelos en uso: inkling2-mini)` y el aviso final «esta llamada esperó 145 s / 88 s / 247 s el turno común detrás de otras delegaciones: fue cola, no lentitud del modelo». Sin medir el tope de 2 adelantos / 30 s por falta de un escenario controlado. |
| Panel por la tailnet | no probado en este encargo. |

## 6. Contención de GPU (no cuenta contra el producto)

Con otro laboratorio en la GPU, `local_summarize` del CHANGELOG sin truncar dio `read_timeout` de 180 s
en el trozo 1 de 15 a las 23:58 y 00:01 (UY) y luego `cooldown` (hasta las 00:13:46); el producto lo
explicó bien («aún no estaba listo… quedó listo a los ~13 s», «en enfriamiento hasta…»). Repetido a
las 00:14 con la GPU libre, pasó. Observación (no issue): con 8 trabajos `local_job` a la vez, uno
esperó unos 10 minutos «una plaza libre» en su fase de combinar mientras otros trabajos recibían plazas.

## 7. Issues

- Abierto #751 (Codex: `uv trampoline` en el sandbox).
- Comentado #739 (resto de plantilla colada, bloques repetidos, presupuesto superado con 150).
- Comentado #748 (las claves de una letra de la repro literal no aciertan).
- #738, #743, #747, #749, #734, #736, #735, #733, #737 se reprueban en vivo sin fallo; no se cierran
  desde aquí.

## 8. Llamadas `local_*` y procesos

- Tools MCP directas: `local_status` 3, `local_extract` 2 (#748), `local_lint_summary` 1 (#738),
  `local_explain_code` 1 (#737), `local_summarize` 1 (CHANGELOG, `read_timeout`).
- `local_job start`: `local_summarize` 7 (CHANGELOG: 2 con `read_timeout`, 1 con `cooldown` en 24 KB,
  y los de 24 KB, 40, 150 y 600 palabras que sí terminaron) y `local_lint_summary` 12 (los logs), con unas
  70 consultas `local_job status`.
- Por HTTP al daemon (script propio y `fidelity_suite.py --live`): 8 de la batería y 12 del `--repeat 3`
  (3 por caso, 2 casos, 2 idiomas).
- Fuera del daemon: `codex exec` 5 veces (los 5 con el error del `uv trampoline`).
- Procesos al terminar: ninguno abierto por esta prueba; la ventana `w-20261130T234834Z` sigue abierta
  porque la abrió la sesión principal y la cierra ella.
