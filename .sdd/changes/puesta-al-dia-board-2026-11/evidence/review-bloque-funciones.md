# Revisión adversarial del bloque «funciones del Backlog» (T79)

Revisión de solo lectura del 2026-11-30 (hora de Uruguay), rama `chore/puesta-al-dia-0-57-0`, sobre REQ-080 a REQ-101
salvo REQ-092 (revisado en T62). No se revisa el cambio de catálogo de `long` (T95), que otro agente está tocando.

Comprobación ejecutada: `pesado.sh … pytest` sobre `test_citations`, `test_jobs`, `test_coalesce`,
`test_structured_prefilter`, `test_transcript_digest`, `test_subagent_nudge`, `test_measure_mergeable`,
`test_measure_adoption`, `test_verifier_lab`, `test_remote_gpu_poc`, `test_adoption_experiment`, `test_modelos_lab` y
`test_pair_sheet`: **244 passed en 14,3 s**. Los tests TS del mod (`desktop-panel.test.ts`) no los corrí. Además, dos
reproducciones por programa en el scratchpad (YAML de varios documentos y JSON muy anidado), sin tocar el repo.

## Tabla REQ → tarea → commit → veredicto

| REQ | Tarea · commit(s) | Veredicto | Evidencia y porqué |
| --- | --- | --- | --- |
| REQ-080 | T63 · 04802427 | **pasa** | `evidence/desktop-mod-surfaces.md` cita la fuente y la versión (tipos de la API de mods de la CLI 2.1.332, con líneas) y dice que no hubo sesión real de Desktop. La spec admite «documentación de la versión instalada», así que cumple el Verify. La fila de `verification.md` lo deja pendiente de esta revisión: ya puede pasar a `pass`. |
| REQ-081 | T63 · 04802427 | **dudoso** (pendiente de T78) | Existen `mod/desktop-panel.js` y `desktop-panel.test.ts`, con textos en es y en y solo colores semánticos. Problema: el panel se queda vacío para siempre si falla la primera lectura (hallazgo 3). Faltan las capturas en claro y oscuro (T78). |
| REQ-082 | T64 · 5e0251d5 | pasa el código; corrida pendiente de T78 | `tests/test_verifier_lab.py` (11 tests: disponibilidad, corpus con las dos etiquetas, como mucho 2 iteraciones, `--dry-run` sin red). No toca `src/`. `benchmarks/verificador-2026-11/results.md` está vacío a la espera de la corrida. |
| REQ-083 | T65 · be4ffd94, c2ab103c | **pasa**, con un hallazgo menor | `tests/test_citations.py` cubre el bloque, el tope de 8, los 160 caracteres, CRLF y el interruptor. En vivo (llamada a `local_summarize` de esta revisión) el bloque sale bien, pero cita palabras sueltas (hallazgo 5). La fila apunta a T80 (wiki), que no es el Verify; el Verify de código se cumple. |
| REQ-084 | T65 · be4ffd94 | **pasa** | `tests/test_citations.py::test_extract_*` y `test_local_extract_with_path_adds_citations_and_text_does_not`. La cita se busca sobre el `content` completo, no sobre el prefiltrado (`server.py:10537-10541`), así que la línea es la del fichero. |
| REQ-085 | T66 · 31c127de | **falla** (en el uso) | El test solo comprueba el diccionario de `citations_env` y el `--dry-run`. Con el MCP por HTTP al daemon, que es como está configurada esta PC, la variante «con citas» no cambia nada (hallazgo 1). |
| REQ-086 | T67 · 91ed6321 | **pasa** | `tests/test_jobs.py`: espera con tope, vuelta temprana, cancelar, presupuesto del daemon y tope de trabajos. Las tools se calculan del registro (`server.py:12018`). |
| REQ-087 | T67 · 91ed6321 | **pasa** | `test_a_finished_job_expires_after_its_ttl`, `test_a_job_writes_one_row_for_any_number_of_checks`, `test_a_cancelled_job_writes_one_cancelled_row` y `test_tools_that_write_target_and_tools_without_path_are_refused`. La fila cita también `test_agents.py`, que sobra pero no estorba. |
| REQ-088 | T68 · f63937eb | **pasa** | `tests/test_transcript_digest.py`: detección de los dos formatos, rechazo de otro JSONL, cabeza y cola y aviso en `local_summarize`. |
| REQ-089 | T68 · f63937eb | pendiente de T78 | `test_lab_measures_without_spending_and_never_writes_content` vigila que no se escriba contenido; falta la corrida con 3 transcripts reales. |
| REQ-090 | — | fuera del código | Se cierra en T40 (tarjeta e issues); aquí no hay nada que revisar. |
| REQ-091 | T69 · bce109b5 | **pasa** | `tests/test_measure_adoption.py` con eventos sintéticos de cada vía y `--json`. |
| REQ-093 | T71 · beb0b82c | pendiente de T78 | `benchmarks/commits-2026-11/criteria.md` entró en el mismo commit que preparó el laboratorio, antes de cualquier resultado; los `results/*.jsonl` siguen sin versionar (corrida en curso). `tests/test_commit_role.py` no existe: solo hace falta si cambia el modelo por defecto. |
| REQ-094 | T72 · d9d853b0 | **pasa**, con un hallazgo | `tests/test_remote_gpu_poc.py` (servidor simulado en loopback, clave que no se imprime, proxy ignorado). Pero la clave sigue a una redirección hacia otro host (hallazgo 4). |
| REQ-095 | T73 · d8807cca | **pasa** el caso pedido; falla un caso real | `test_req095_*` usa el esquema sintético de unos 780 000 caracteres con `$defs` que pide el Verify. Ver el hallazgo 2, que afecta también a REQ-096. Falta la prueba en vivo con el caso de #473 (T78). |
| REQ-096 | T73 · d8807cca | **falla** | El YAML de bloque con varios documentos (`---`) pierde todos los documentos menos el último (hallazgo 2, reproducido). Los tests solo usan un documento. |
| REQ-097 | T74 · bd236923 | **pasa**, con la evidencia mal citada | El Verify pide `tests/test_measure_coalescible.py` y la spec nombra `scripts/measure_coalescible.py`. Lo que existe es `scripts/measure_mergeable.py` y `tests/test_measure_mergeable.py` (7 tests, incluidos `test-window` y huella sin argumentos). Hay que corregir el nombre en la spec o en el Verify (hallazgo 7). |
| REQ-098 | T75 · f3654be7 | **pasa**, con un hallazgo de atribución | `tests/test_coalesce.py` cubre cancelar con otro esperando, el fallo que llega a todos, la fila `coalesced` sin doble ahorro y las exclusiones. Pero la fila de la obra se atribuye a quien la empezó, aunque se haya ido (hallazgo 6). |
| REQ-099 | T76 · d7272ef3 | pasa el código; pendiente de T78 | `tests/test_subagent_nudge.py` (secciones de REQ-099: modo auto, agente cerrado, prompt que ya las nombra, entrada rota y registro en settings y en el plugin). Falta comprobar que la versión instalada acepta `updatedInput` en una sesión real. |
| REQ-100 | T76 · d7272ef3 | **pasa**, con la evidencia mal citada | El Verify pide `tests/test_subagent_nudge.py`, que sí lo prueba (`test_mode_*`, `test_the_note_carries_the_mode_and_the_log_row_gets_it` y `test_measure_adoption_compares_the_delegation_per_mode`). La fila cita en cambio `test_hook_entry.py` y `test_install.py`, que no prueban el modo en la fila del log. Hay que cambiar la cita. |
| REQ-101 | T77 · 6855f2da (veredicto 041ab6b1) | pendiente de T78 (en curso) | `benchmarks/modelos-2026-11/verdict.md` da veredicto por rol con calidad, latencia, VRAM y RAM; `long` cambia con datos (7/1/1 a ciegas). Lo revisa T78; el cambio de catálogo es de T95. |

## Hallazgos confirmados (de más grave a menos grave)

1. **Media: la variante «con citas» del piloto no cambia nada con el MCP por HTTP.**
   `scripts/adoption_experiment.py:186-190` y `:327-329` ponen `LOCAL_DELEGATE_CITATIONS` en el `env` del
   `settings.json` de `claude -p` (`scripts/_claude_bench.py:70-72`, `:96-108`). `citations.enabled()`
   (`src/local_delegate/citations.py:34-36`) lee el entorno del proceso servidor. En esta PC la entrada
   `local-delegate` de `~/.claude.json` es `type: http`, así que el servidor es el daemon, que no hereda ese `env`.
   Camino: `--pilot --citations` → v0 y v1 → el daemon siempre con citas → se paga una comparación de dos brazos
   iguales que da «sin diferencia». El test (`tests/test_adoption_experiment.py:348-349`) solo mira el diccionario, así
   que no puede detectar esto.
   Arreglo: que el banco use un MCP stdio propio (`--mcp-config` + `--strict-mcp-config` con el `env`), o un interruptor
   por llamada que el daemon lea, y un test que compruebe el efecto en la respuesta. Vuelve a **T66** y se bloquea la
   corrida de T81.

2. **Media: el prefiltro de YAML pierde datos con varios documentos (`---`).**
   `structured_prefilter._yaml_nodes` (`structured_prefilter.py:274-277`) cierra la pila en `---` pero no mete el número
   de documento en la ruta, así que `metadata/name` de cada documento tiene la misma tupla. `minimal()` la deduplica
   (`:353`) y `render()` toma un solo tramo por ruta (`:407-410`: el diccionario `spans` se queda con el último).
   Repro (por programa, sin backend): tres manifiestos k8s `Service` separados por `---`, con
   `match_fields(["metadata_name"])` → 3 rutas iguales, y `render` devuelve solo `name: svc-2`. Con un fichero mayor que
   la ventana, `local_extract` marca `prefilter.applied: true` y el modelo no ve `svc-0` ni `svc-1`: pierde datos sin
   avisar.
   Arreglo: meter el índice del documento en la ruta (o tratar el YAML de varios documentos como «no aplicado», con
   aviso) y añadir un test con `---`. Vuelve a **T73**.

3. **Media-baja: el panel de Desktop se queda vacío para siempre si falla la primera lectura.**
   `mod/desktop-panel.js:121-129`: si `statusRead` devuelve `false` (todavía no hay token
   `LOCAL_DELEGATE_WEB_TOKEN` ni Keychain, o no hay id de sesión, `status.js:642-666`) o algo lanza, `dpanelRefresh` sale
   antes de `dpanelArm` (`:138`). Nadie más la vuelve a llamar: `session.attach` solo abre una vez (`view.opened`,
   `:192-193`) y los botones necesitan un árbol dibujado, que con `snapshot === null` no hay (`:204-205`). Camino:
   Desktop se conecta antes de que haya token → `$.ui.open` abre el panel → la primera lectura da `false` → el panel
   queda en blanco toda la sesión.
   Arreglo: armar el temporizador frío también cuando la lectura falla (en el `finally`). Vuelve a **T63**.

4. **Baja: `remote_gpu_poc.py` reenvía la clave a otro host si el backend redirige.**
   `scripts/remote_gpu_poc.py:40` construye el opener con el `HTTPRedirectHandler` por defecto, y el
   `redirect_request` de urllib (Python 3.11, comprobado en el `.venv`) copia todas las cabeceras salvo
   `content-length` y `content-type`, también `Authorization`, aunque el destino sea otro host o pase de https a http.
   Camino: URL alquilada que responde 302 a un host ajeno → `Bearer <clave>` llega a ese host. El comentario de `:39`
   («la clave solo debe llegar al host al que está atada») no se cumple.
   Arreglo: un `HTTPRedirectHandler` que rechace las redirecciones (o que quite `Authorization` si cambia el origen) y
   un test con un 302. Vuelve a **T72**.

5. **Baja: las citas del resumen gastan plazas en palabras de prosa.**
   En vivo (`local_summarize` de `benchmarks/modelos-2026-11/verdict.md` de esta revisión) el bloque citó «calidad»,
   porque el resumen decía «calidad (qa)» y `line_check.identifiers` toma cualquier palabra seguida de `(` como una
   llamada. Las 8 plazas (`citations.py:23`) se gastan en datos que no ubican nada.
   Arreglo: en `citations._candidates`, exigir el `(` pegado o filtrar las palabras sin forma de código. Vuelve a
   **T65**.

6. **Baja: en la coalescencia, la fila de la obra se atribuye a quien la empezó aunque se haya ido.**
   `coalesce.Registry._start` (`coalesce.py:186-200`) corre la obra en una copia del contexto del primer llamador
   (`clients._CURRENT_TOOL_USE_ID`, `_CURRENT_CLIENT`, `jobs._CURRENT_JOB`). El dueño de la fila, en cambio, es el
   primero que sigue esperando al terminar (`:205-206`). Si el primero se fue (`LEFT`, fila cancelada `coalesced`), la
   fila buena de la obra lleva su `tool_use_id` o su `job`, y el dueño real no recibe ninguna. Camino: A empieza, B se
   une, A cancela, la obra termina → dos filas para A (cancelada y buena), cero para B. Esto ensucia la atribución por
   subagente y la de los trabajos.
   Arreglo: correr la obra con las variables de atribución del dueño final, o reescribirlas en la fila al cerrar.
   Vuelve a **T75**.

7. **Baja (trazabilidad): citas de evidencia que no son las del Verify.**
   En REQ-097, la spec y el Verify dicen `measure_coalescible` y el código es `measure_mergeable`. En REQ-100, la fila
   cita `test_hook_entry.py` y `test_install.py` en vez de `tests/test_subagent_nudge.py`. En REQ-083, la fila apunta a
   T80 (wiki) cuando el Verify es el test.
   Arreglo: corregir `verification.md` y la spec. Vuelve a **T79**, como cierre de esta revisión.

## Dudosos (sin camino confirmado)

- **Prefiltro por programa con ancestros que puntúan**: en un `package-lock.json` enorme, un campo como «version of
  the package» puntúa más en `packages/*/version` que en el `version` de la raíz (`match_fields`,
  `structured_prefilter.py:338-347`), así que la raíz quedaría fuera. No lo reproduje con un fichero real.
- **Dos registros del empujón**: el hook está en `hooks.json` del plugin y también lo escribe `install`
  (`install.py:_HOOK_EVENTS`). Si conviven, y Claude Code encadena los `updatedInput` en vez de correrlos en paralelo, el
  paso se añadiría dos veces. Se ve en T78.
- **Errores de Codex por regex**: `transcript_digest._codex_output_failed` (`:183-184`) toma como error cualquier
  salida de texto que diga «exit code: N» con N distinto de 0, aunque sea parte de la salida de un comando que terminó
  bien.
- **Clave por defecto del PoC de GPU**: la variable por defecto es `LOCAL_DELEGATE_API_KEY`, la del backend
  principal. Si está en el entorno, se manda al host alquilado. Conviene una variable propia del PoC.
- **Trabajos visibles para cualquier cliente del daemon**: con el id (`j-` + 8 hex, `jobs.py:133`) cualquier cliente
  del mismo daemon puede consultar o cancelar un trabajo ajeno. El id no se adivina fácilmente; lo dejo anotado.
- **JSON muy anidado en `render`**: lo probé con 500 y 900 niveles y funciona; con 1500, `json.loads` ya falla y no se
  aplica el prefiltro. No hay fallo.

## Pendientes de T78 (no bloquean esta revisión)

- REQ-081: capturas del panel en claro y oscuro en Desktop; comprobar si `Link` a `http://127.0.0.1:9393` se pinta
  plano y si los clics llegan con `placement: 'widget'`.
- REQ-082, REQ-089 y REQ-093: corridas reales de los laboratorios del verificador, de transcripts y de commits.
- REQ-095: prueba en vivo con el caso de #473.
- REQ-099: sesión real en la que `updatedInput` cambie el prompt del subagente y el log lleve `nudge: prompt`.
- REQ-101: revisión del veredicto (ya escrito) y el cambio de catálogo de T95.

## Privacidad (el repo es público)

En el código del bloque no hay contenido de ficheros del usuario, ni claves, ni correos: los laboratorios guardan
formas y tamaños, y las claves del modelo de laboratorio se versionaron después del veredicto. Fuera del bloque hay
rutas con el nombre de usuario (`C:/Users/…/.claude/relevos/…`, `AppData/Local/Temp/…`) en
`evidence/implementer-brief.md`, `evidence/research-defectos.md` y `evidence/research-nube-difusion.md`, que están
versionados. No es grave, pero conviene quitarlas antes de mezclar.

## Llamadas a `local_*` de esta revisión

| Hora (UTC−3) | Tool | Entrada | Resultado |
| --- | --- | --- | --- |
| ~22:05 | `local_extract` | `spec.md`, `fields=["requisitos_con_lineas"]` | Bien: 103 REQ con sus líneas, calculadas por programa sin modelo. |
| ~22:15 | `local_extract` | `structured_prefilter.py`, `fields=["funciones_con_lineas"]` | Bien: 26 funciones, por programa. |
| ~22:28 | `local_summarize` | `benchmarks/modelos-2026-11/verdict.md`, con `focus` | Bien en lo esencial; el bloque de citas citó palabras de prosa (hallazgo 5). Pasó al rol `long` por la tabla; la GPU quedó en 13,7 GB después, por la carga del modelo. |

No llamé a `local_explain_code`: el código nuevo lo leí por rangos, y `server.py` lo localicé con `grep -n`. No hubo
errores de `local-delegate`. Tampoco abrí ningún issue: el hallazgo 5 es código de esta rama sin publicar y vuelve a
T65 por esta revisión.
