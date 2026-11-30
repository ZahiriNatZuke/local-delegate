# Funciones del Backlog que entran en el PR: estado, diseño, requisitos y tareas (borrador)

> **Superado**: integrado en `spec.md` y `plan.md` el 2026-11-30 con numeración nueva; las T de este anexo no valen como referencia.

Borrador para añadir a `spec.md` (REQ-080 a REQ-101) y a `plan.md` (T65 a T83). No edita ninguno de
los dos: la sesión principal los copia tras aprobar las «Decisiones nuevas». Las tarjetas del board
son privadas: aquí se describen con palabras propias, sin copiar su texto.

Investigado el 2026-11-29 (hora de Uruguay) sobre la rama `chore/puesta-al-dia-0-57-0`, solo lectura.

## 1. Estado por tarjeta

| # | Tarjeta | Estado real | Evidencia (fichero:línea) | Qué se hace |
| --- | --- | --- | --- | --- |
| 1 | Panel propio del mod en Claude Desktop | Nueva | `mod/status.js:33-46` (en Desktop la banda es una línea de texto en dos tonos, sin enlaces ni botones); el mod solo usa `$.ui.status/ask/log/resolve/invalidate` y `ui.render` en `AbovePrompt` | T65 |
| 2 | Modelo de decisión como verificador y juez | Nueva (laboratorio) | jueces actuales: `scripts/judge_response_language.py`, `scripts/pair_sheet.py`, `scripts/review_sheet.py` | T66 |
| 3 | Citas literales con su línea | Nueva | `grounding.py:97` ya busca cada cifra del resumen en la entrada (solo para avisar de las que faltan); `locate.py:873` ya sitúa por programa una línea literal | T67, T68 |
| 4 | Trabajos en segundo plano | Nueva | base de estado en curso: `server.py:285-851` (`_inflight_*`); ninguna tool `local_job*` | T69 |
| 5 | Resumir el transcript para el relevo | Nueva | `transcripts.py:1` lee transcripts solo para `recompute-cost`; `local_summarize` no reconoce su forma | T70 |
| 6 | Clasificador que decide la tool | **Cubierta** | el hook de prompt ya clasifica por programa en seis categorías y en «no se delega» (`resources/hooks/suggest_delegate_prompt.py:20-35`, `:52-58`); lectura y shell, por mecanismo en sus hooks | T71 (cierre con evidencia) |
| 7 | Contar ofrecidas, aceptadas y rechazadas | **En parte** | el cruce aviso → delegación ya lo hace `scripts/measure_adoption.py:1-8`; las decisiones del mod con su motivo, en `resources/hooks/hook_common.py:401-431`; falta la tabla por vía con el motivo | T71 |
| 8 | Comprobador de tipos | Nueva; la revisión exhaustiva está «Hecho» pero no lo pasó (`.sdd/changes/cierre-total-backlog/research.md:168` solo anota que falta) | Socket (2026-11-29): basedpyright 1.40.2 supplyChain 0,99; pyright 1.1.414 0,96; ty 0.0.114 1,00 (pre 1.0); mypy 2.4.1 0,74. Todas ≥ 0,7 | T72 (sin dependencia nueva) |
| 9 | Commits al 26B en vez de Qwen3.6 | **Premisa caducada** | desde la 0.56.0 `local_commit_msg` va por el rol `code` (`server.py`, `local_commit_msg` usa `role="code"`) y ese rol es `inkling2-mini` (`config.py:303`, `CHANGELOG.md:21-27`); el SDD `code-role-inkling` solo midió dos commits «útiles» (`verification.md:38-41`), no la tasa de invención | T73 (replanteada: Inkling frente al 26B) |
| 10 | Prueba de concepto con GPU alquilada de 48 GB | Nueva; cuesta dinero | el servidor lo genera `setup --serve` (REQ-036, T23); la guía, REQ-037 (T28) | T74 → «Para Yohan» |
| 11 | Encender y apagar la GPU alquilada | **Aparcada** (la tarjeta lo dice) | depende del resultado de la tarjeta 10 | Ninguna tarea; queda en «Non-goals» |
| 12 | Prefiltro estructural de JSON/YAML en `local_extract` | Nueva | T9 (REQ-004) lee JSONL y arrays como registros, pero no recorta un documento enorme; no hay dependencia YAML (`pyproject.toml`, `dependencies`) | T75 |
| 13 | Unir delegaciones idénticas en vuelo | Nueva; la tarjeta pide medir antes | nada de coalescencia en `server.py` | T76 (medir), T77 (construir según la medida) |
| 14 | Empujón al subagente | **En parte** | `SubagentStart` ya añade el recordatorio por `additionalContext` (issue #443, `resources/hooks/subagent_start.py:1-13`, registrado en `install.py:82`); el log ya separa `caller_kind=subagent` (`attribution.py:238`); falta el empujón en el propio prompt (`PreToolUse` sobre `Agent`), su interruptor y su marca en el log | T78 |
| 15 | Valorar modelos nuevos para los roles | Nueva (laboratorio) | catálogo vigente `config.py:295-310`; corpus por rol en `benchmarks/` y `benchmark.py` | T79 |

Recuento: 0 ya hechas del todo; 1 cubierta (6); 3 en parte o con la premisa caducada (7, 9, 14);
1 aparcada sin tarea (11); 10 nuevas.

## 2. Enfoque por tarjeta (lo mínimo que la cumple)

- **Panel en Desktop (T65)**: primero, inventario de lo que la API de mods ofrece en la superficie de
  Desktop (con la skill `plugin-authoring`), escrito en `evidence/`. Si hay panel, tarjeta o botones,
  una vista de dashboard (sin prosa): estado del backend, tool en curso con su progreso, ahorro de la
  sesión, enlace al panel web y el interruptor `on|off` de REQ-027. Si la API no ofrece nada más que
  la banda, se escribe el límite y la tarjeta vuelve al Backlog con esa evidencia.
- **Verificador (T66)**: laboratorio en `scripts/` y `benchmarks/`. Antes de nada, comprobar que el
  modelo abierto y el endpoint siguen existiendo; corpus etiquetado y criterio fijados antes de la
  primera corrida; dos iteraciones como mucho; si no pasa, se escribe el límite. No toca `src/`.
- **Citas (T67)**: lo calcula el programa, no el modelo. `local_summarize` añade al final un bloque
  «Datos con su línea»: cada cifra, ruta o identificador del resumen que está en la entrada, con su
  número de línea y la línea literal recortada (reutiliza la búsqueda de `grounding.check`).
  `local_extract` añade en `_local_delegate.citations` la línea de cada valor escalar que aparece
  literal en la entrada. Lo que no se encuentra no se cita (ya lo avisa `grounding`).
- **Medición de las citas (T68)**: la corrida piloto de `scripts/adoption_experiment.py --pilot` gasta
  cuota: se deja preparada con una variante «con citas» y va a «Para Yohan».
- **Trabajos (T69)**: arrancar, consultar con espera corta y cancelar una tool larga. La espera de
  cada consulta es mucho menor que el corte del cliente; el trabajo vive en el daemon con caducidad;
  cuenta una sola fila en el log de uso. Forma pendiente de decisión (abajo).
- **Transcript (T70)**: si `path` es un transcript JSONL de Claude Code o de Codex (forma reconocida
  por programa), `local_summarize` lo condensa antes del modelo: turnos del usuario y del asistente,
  tools llamadas por nombre, ficheros tocados y errores; se quitan los resultados de tools y los
  bloques grandes. Un laboratorio en `scripts/` compara JSONL crudo frente a condensado en tres
  transcripts reales; la evidencia guarda solo formas y cifras, nunca contenido.
- **Clasificador (T71, cierre)**: no se construye una tool nueva; la clasificación ya la hace el hook
  de prompt por programa. Se cierra con la evidencia (pendiente de decisión).
- **Ofrecidas/aceptadas/rechazadas (T71)**: `scripts/measure_adoption.py` gana una tabla por vía
  (hook de lectura, shell, prompt, mod, Codex, recordatorio de subagente) con ofrecidas, aceptadas y
  rechazadas y el motivo: el del diálogo del mod cuando lo hay, «sin respuesta» cuando el aviso no
  acabó en delegación. Es medición: va en `scripts/`.
- **Tipos (T72)**: una pasada de basedpyright con `uvx` (nota 0,99, trae su propio Node; no entra en
  `pyproject.toml`) sobre `src/`, con el resultado clasificado en `evidence/`; los errores reales se
  anotan como hallazgos, no se arreglan aquí. Si entra en el CI lo decide Yohan.
- **Commits (T73)**: evaluación a ciegas `inkling2-mini` frente a `gemma4-26b-a4b` en el corpus de
  commits de `benchmarks/afinidad-2026-10/`, con el umbral escrito antes de mirar (pendiente de
  decisión). El valor por defecto solo cambia si gana el 26B.
- **GPU alquilada (T74)**: un script de `scripts/` que, contra una URL y una clave de entorno, mide
  latencia, arranque en frío y coste de una semana con el criterio fijado de antemano; reutiliza el
  servidor de `setup --serve`. Sin cuenta ni gasto: pasos a «Para Yohan».
- **Prefiltro JSON/YAML (T75)**: con un JSON mayor que el tope del rol, el programa indexa las rutas
  de claves, empareja cada campo pedido con las claves (palabras, raíces en español e inglés) y manda
  al modelo solo esos subárboles; sin coincidencia, el modelo elige rutas de ese índice (como
  `locate`) y, si tampoco, se trocea como hoy con aviso. YAML: solo el estilo de bloque, indexado por
  sangría y sin dependencia nueva; el estilo de flujo sigue el camino de hoy con aviso.
- **Coalescencia (T76, T77)**: primero un script cuenta en el log real las llamadas idénticas
  solapadas en el tiempo. Después, según la decisión, un registro de operaciones en vuelo con futuro
  compartido y la semántica de la tarjeta: la operación no es de ningún llamador, el fallo llega a
  todos, una fila por llamador con `coalesced: true` sin doble ahorro, y fuera `local_boilerplate`
  y las salidas con `target`.
- **Empujón (T78)**: comprobar antes qué admite la versión instalada de Claude Code
  (`updatedInput` en `PreToolUse`). Un hook sobre `Agent` añade al `prompt` un paso concreto (cargar
  las `local_*` y delegar la primera lectura grande con `path`) salvo en agentes de lista cerrada sin
  las tools o prompts que ya las nombran; apagable en la config; cada fila del log de uso de un
  subagente lleva el modo del empujón para comparar periodos.
- **Modelos nuevos (T79)**: laboratorio con el corpus por rol: calidad, latencia, RAM privada y VRAM
  en esta PC; un modelo entra solo si gana con datos. La descarga de modelos la hace la sesión
  principal; las corridas contra el backend, también (los agentes reciben 401).

## 3. Requisitos (para `spec.md`, sección nueva «Funciones del Backlog»)

- **REQ-080** — Un inventario de lo que la API de mods permite en la superficie de Claude Desktop
  (paneles, tarjetas, botones, enlaces) queda en `evidence/desktop-mod-surfaces.md`, comprobado con
  una sesión real de Desktop o con la documentación de la versión instalada.
  - Request: "añadir al MISMO PR las funciones nuevas del Backlog del board"
  - Verify: review del fichero de evidencia (fuente y versión citadas)
- **REQ-081** — Si REQ-080 encuentra una superficie más rica que la banda, el mod la usa en Desktop
  con una vista de dashboard (estado, tool en curso con progreso, ahorro de la sesión, enlace al
  panel y el interruptor de REQ-027), en los dos idiomas y en claro y oscuro; en la terminal no cambia
  nada. Si no la encuentra, el límite queda escrito y no se toca el mod.
  - Request: "añadir al MISMO PR las funciones nuevas del Backlog del board"
  - Verify: test del mod (`mod/desktop-panel.test.ts`) y capturas en claro y oscuro en T80
- **REQ-082** — Laboratorio del verificador en `scripts/`: comprueba primero que el modelo abierto y
  su endpoint siguen disponibles; fija corpus etiquetado y criterio antes de la primera corrida; como
  mucho dos iteraciones; el resultado (pasa o límite escrito) queda en `evidence/`. No toca `src/`.
  - Request: "añadir al MISMO PR las funciones nuevas del Backlog del board"
  - Verify: test tests/test_verifier_lab.py (sin backend) y evidencia de la corrida en T80
- **REQ-083** — `local_summarize` termina con un bloque «Datos con su línea» calculado por programa:
  cada cifra, ruta o identificador del resumen presente en la entrada lleva su línea y el texto
  literal de esa línea (recortado a 160 caracteres), con un tope de 8 entradas; lo ausente no se cita.
  - derived: «lo que el programa calcula no se le pide al modelo», aplicada a la tarjeta de citas
  - Verify: test tests/test_citations.py
- **REQ-084** — `local_extract` añade `_local_delegate.citations` con `{key: {line, text}}` para cada
  valor escalar que aparece literal en la entrada; un valor que no aparece no lleva cita.
  - derived: misma regla
  - Verify: test tests/test_citations.py
- **REQ-085** — La medición de las citas queda preparada: `scripts/adoption_experiment.py --pilot`
  admite la variante «con citas» y el coste estimado sale antes de gastar; la corrida va a «Para
  Yohan».
  - Request: "lo que cuesta ... se deja preparado"
  - Verify: test tests/test_adoption_experiment.py (modo `--dry-run`)
- **REQ-086** — Trabajos en segundo plano para las tools de lectura con `path`: arrancar devuelve un
  id; consultar espera como mucho 20 s y devuelve estado, progreso (`inflight`) o resultado; cancelar
  para el trabajo y libera la plaza. Forma según la decisión «Forma de los trabajos».
  - Request: "añadir al MISMO PR las funciones nuevas del Backlog del board"
  - Verify: test tests/test_jobs.py
- **REQ-087** — Un trabajo vive en el daemon con caducidad de 30 minutos tras terminar, escribe una
  sola fila en el log de uso (la del trabajo, no una por consulta) y no admite tools que escriben
  (`local_boilerplate`) ni salidas con `target`.
  - derived: tope interno menor que el de quien espera, de la tarjeta
  - Verify: test tests/test_jobs.py
- **REQ-088** — `local_summarize` reconoce por programa un transcript JSONL de Claude Code o de Codex
  y lo condensa antes del modelo (turnos, tools por nombre, ficheros tocados, errores; sin resultados
  de tools ni bloques grandes), y lo dice en el aviso.
  - Request: "añadir al MISMO PR las funciones nuevas del Backlog del board"
  - Verify: test tests/test_transcript_digest.py
- **REQ-089** — Un laboratorio en `scripts/` compara el resumen del JSONL crudo frente al condensado
  en tres transcripts reales; la evidencia guarda solo formas, tamaños y la valoración, nunca contenido.
  - derived: la tarjeta pide probar antes si hace falta filtrar
  - Verify: evidencia de la corrida en T80
- **REQ-090** — La tarjeta del clasificador se cierra como cubierta con la evidencia del hook de
  prompt (categorías y «no se delega» por programa), salvo que la decisión «Clasificador» elija otra
  opción.
  - derived: auditoría del 2026-11-29 de esta tarjeta
  - Verify: review; la tarjeta pasa a «Hecho» en T40
- **REQ-091** — `scripts/measure_adoption.py` da por vía (lectura, shell, prompt, mod, Codex,
  recordatorio de subagente) las delegaciones ofrecidas, aceptadas y rechazadas, con el motivo cuando
  existe y «sin respuesta» cuando no; también en `--json`.
  - Request: "añadir al MISMO PR las funciones nuevas del Backlog del board"
  - Verify: test tests/test_measure_adoption.py
- **REQ-092** — Una pasada de basedpyright por `uvx` (sin añadirlo a `pyproject.toml`) sobre `src/`
  queda clasificada en `evidence/typecheck-once.md` (errores reales, falsos y ruido); si entra en el
  CI lo decide Yohan.
  - Request: "dependencias nuevas solo con Socket ≥0.7 ... propón la opción sin dependencia"
  - Verify: review del fichero de evidencia (versión, comando y recuento)
- **REQ-093** — Evaluación a ciegas de mensajes de commit `inkling2-mini` frente a `gemma4-26b-a4b`
  con el umbral escrito en `benchmarks/commits-2026-11/criterio.md` antes de la primera corrida; el
  modelo por defecto de `local_commit_msg` solo cambia si el 26B gana según ese umbral.
  - derived: la tarjeta, con la premisa actualizada a la 0.56.0
  - Verify: review del veredicto y, si cambia, test tests/test_commit_role.py
- **REQ-094** — `scripts/remote_gpu_poc.py` mide contra una URL y una clave de entorno la latencia, el
  arranque en frío y el coste de una semana con el criterio fijado de antemano, sin crear cuentas ni
  gastar; los pasos para alquilar la GPU van a «Para Yohan».
  - Request: "lo que cuesta dinero ... se deja preparado con script"
  - Verify: test tests/test_remote_gpu_poc.py (contra un servidor simulado)
- **REQ-095** — `local_extract` con un JSON mayor que el tope del rol manda al modelo solo los
  subárboles cuyas claves coinciden con los campos pedidos (por programa y, si no basta, elegidas por
  el modelo de un índice de rutas); sin coincidencia, trocea como hoy y lo avisa.
  - Request: "añadir al MISMO PR las funciones nuevas del Backlog del board"
  - Verify: test tests/test_structured_prefilter.py (JSON Schema sintético de unos 780 000 caracteres con `$defs`)
- **REQ-096** — El mismo prefiltro vale para YAML de estilo de bloque, indexado por sangría sin
  dependencia nueva; el YAML de estilo de flujo sigue el camino actual con aviso.
  - derived: sin dependencia YAML en `pyproject.toml`
  - Verify: test tests/test_structured_prefilter.py
- **REQ-097** — `scripts/measure_coalescible.py` cuenta en el log de uso real las llamadas con la misma
  tool, los mismos argumentos y la misma huella de `path` solapadas en el tiempo, sin contar las de
  ventanas de prueba.
  - derived: la tarjeta pide medir antes de construir
  - Verify: test tests/test_measure_coalescible.py
- **REQ-098** — Según la decisión «Coalescencia», dos llamadas idénticas en vuelo comparten un único
  trabajo: cancelar un llamador no lo cancela mientras otro espere, un fallo llega a todos, cada
  llamador escribe su fila con `coalesced: true` sin doble ahorro, y quedan fuera `local_boilerplate`
  y las salidas con `target`.
  - Request: "añadir al MISMO PR las funciones nuevas del Backlog del board"
  - Verify: test tests/test_coalesce.py
- **REQ-099** — Un hook `PreToolUse` sobre `Agent` añade al `prompt` del subagente un paso concreto
  para cargar y usar las `local_*` (salvo agentes de lista cerrada sin ellas y prompts que ya las
  nombran), si la versión instalada de Claude Code admite `updatedInput`; se apaga en la config.
  - Request: "añadir al MISMO PR las funciones nuevas del Backlog del board"
  - Verify: test tests/test_subagent_nudge.py y una sesión real en T80
- **REQ-100** — Cada fila del log de uso de un subagente lleva el modo del empujón (`nudge`:
  `prompt`, `start_only` u `off`), y `scripts/measure_adoption.py` compara la delegación por modo.
  - derived: «medible y apagable» de la tarjeta
  - Verify: test tests/test_subagent_nudge.py
- **REQ-101** — Laboratorio de modelos nuevos por rol con el corpus de `benchmarks/`: calidad,
  latencia, RAM privada y VRAM en esta PC; el catálogo por defecto solo cambia si un candidato gana
  con datos, y el veredicto queda en `benchmarks/modelos-2026-11/`.
  - Request: "añadir al MISMO PR las funciones nuevas del Backlog del board"
  - Verify: review del veredicto en T80

Para «Non-goals»: encender y apagar la GPU alquilada queda aparcado hasta el resultado de REQ-094.

## 4. Tareas (para `plan.md`)

- [ ] T65 — Inventario de la superficie de Desktop y vista de dashboard del mod allí, o límite escrito (REQ-080, REQ-081)
  - Files or modules: evidence/desktop-mod-surfaces.md, src/local_delegate/resources/claude-plugin/local-delegate/mod/desktop-panel.js, mod/desktop-panel.test.ts, register.js, mod/i18n/es.json, mod/i18n/en.json
  - Verification: tests del mod; capturas en claro y oscuro de Desktop en T80
  - Decidir antes: «Contenido del panel de Desktop»
  - Agente: Sonnet/medium — implementación de UI con un inventario previo
  - Estimación: 8 h
  - Depends on: T25
- [ ] T66 — Laboratorio del verificador con modelo de decisión abierto (REQ-082)
  - Files or modules: scripts/verifier_lab.py, benchmarks/verificador-2026-11/, tests/test_verifier_lab.py
  - Verification: tests/test_verifier_lab.py sin backend; corrida real en T80
  - Agente: Sonnet/medium — laboratorio con criterio fijado antes
  - Estimación: 6 h
  - Depends on: T1
- [ ] T67 — Citas con su línea en summarize y extract, por programa (REQ-083, REQ-084)
  - Files or modules: src/local_delegate/citations.py, src/local_delegate/server.py, src/local_delegate/resources/i18n/es/mcp.json, src/local_delegate/resources/i18n/en/mcp.json, tests/test_citations.py
  - Verification: tests/test_citations.py; batería de fidelidad sin peores cifras; tests de `grounding` intactos
  - Decidir antes: «Citas por defecto»
  - Agente: Sonnet/medium — reutiliza `grounding` y `locate`
  - Estimación: 6 h
  - Depends on: T3, T7, T9
- [ ] T68 — Variante «con citas» del piloto de adopción, preparada sin gastar (REQ-085)
  - Files or modules: scripts/adoption_experiment.py, tests/test_adoption_experiment.py
  - Verification: `--dry-run` con el coste estimado; la corrida va a T83
  - Agente: Sonnet/low — cambio acotado en un script
  - Estimación: 2 h
  - Depends on: T67
- [ ] T69 — Trabajos en segundo plano para las tools de lectura (REQ-086, REQ-087)
  - Files or modules: src/local_delegate/jobs.py, src/local_delegate/server.py, src/local_delegate/cost.py, src/local_delegate/valuation.py, src/local_delegate/web/metrics.py, src/local_delegate/codex_plugin.py, src/local_delegate/resources/i18n/es/mcp.json, src/local_delegate/resources/i18n/en/mcp.json, tests/test_jobs.py
  - Verification: tests/test_jobs.py (espera corta, caducidad, cancelar, una fila por trabajo); un test que cuente por programa todas las superficies que listan tools
  - Decidir antes: «Forma de los trabajos»
  - Agente: Opus/medium — concurrencia y contabilidad en varias superficies
  - Estimación: 10 h
  - Depends on: T11, T15, T26
- [ ] T70 — Transcript JSONL condensado por programa en summarize y laboratorio crudo frente a condensado (REQ-088, REQ-089)
  - Files or modules: src/local_delegate/transcript_digest.py, src/local_delegate/server.py, scripts/transcript_lab.py, tests/test_transcript_digest.py
  - Verification: tests/test_transcript_digest.py con transcripts sintéticos de Claude Code y Codex; laboratorio en T80
  - Decidir antes: «Transcript: cómo se activa»
  - Agente: Sonnet/medium — lector de una forma conocida
  - Estimación: 6 h
  - Depends on: T5, T77
- [ ] T71 — Tabla de ofrecidas, aceptadas y rechazadas por vía, y cierre del clasificador con evidencia (REQ-090, REQ-091)
  - Files or modules: scripts/measure_adoption.py, tests/test_measure_adoption.py
  - Verification: tests/test_measure_adoption.py con eventos sintéticos de cada vía
  - Decidir antes: «Clasificador»
  - Agente: Sonnet/low — medición sobre datos que ya existen
  - Estimación: 3 h
  - Depends on: T20
- [ ] T72 — Pasada única de basedpyright por `uvx` y hallazgos clasificados (REQ-092)
  - Files or modules: evidence/typecheck-once.md
  - Verification: `bash ~/.claude/scripts/pesado.sh uvx basedpyright@1.40.2 src/`; recuento y versión en la evidencia
  - Decidir antes: «Comprobador de tipos»
  - Agente: Sonnet/low — correr una herramienta y clasificar su salida (con `local_lint_summary`)
  - Estimación: 2 h
  - Depends on: none
- [ ] T73 — Evaluación a ciegas de commits Inkling frente al 26B con umbral previo (REQ-093)
  - Files or modules: benchmarks/commits-2026-11/, scripts/pair_sheet.py (solo si hace falta un modo nuevo), tests/test_pair_sheet.py
  - Verification: criterio escrito antes; hoja ciega; corridas reales en T80; veredicto
  - Decidir antes: «Commits: qué se evalúa»
  - Agente: Sonnet/medium — preparar corpus y hoja; las corridas las hace la sesión principal
  - Estimación: 5 h
  - Depends on: T13
- [ ] T74 — Script de la prueba de concepto con GPU alquilada, sin gastar (REQ-094)
  - Files or modules: scripts/remote_gpu_poc.py, tests/test_remote_gpu_poc.py
  - Verification: tests/test_remote_gpu_poc.py contra un servidor simulado; pasos en T83
  - Agente: Sonnet/medium — script de medición con plan claro
  - Estimación: 4 h
  - Depends on: T23
- [ ] T75 — Prefiltro estructural de JSON y YAML de bloque en `local_extract` (REQ-095, REQ-096)
  - Files or modules: src/local_delegate/structured_prefilter.py, src/local_delegate/server.py, src/local_delegate/resources/i18n/es/mcp.json, src/local_delegate/resources/i18n/en/mcp.json, tests/test_structured_prefilter.py
  - Verification: tests/test_structured_prefilter.py; prueba en vivo con el caso de #473 en T80
  - Decidir antes: «Prefiltro: cómo se emparejan campos y claves»
  - Agente: Opus/medium — criterio de coincidencia con pruebas
  - Estimación: 8 h
  - Depends on: T9, T67
- [ ] T76 — Medir las llamadas idénticas solapadas en el log real (REQ-097)
  - Files or modules: scripts/measure_coalescible.py, tests/test_measure_coalescible.py
  - Verification: tests/test_measure_coalescible.py; cifra real anotada en verification.md
  - Agente: Sonnet/low — script de conteo
  - Estimación: 2 h
  - Depends on: none
- [ ] T77 — Unir delegaciones idénticas en vuelo, según la medición (REQ-098)
  - Files or modules: src/local_delegate/coalesce.py, src/local_delegate/server.py, src/local_delegate/attribution.py, tests/test_coalesce.py
  - Verification: tests/test_coalesce.py (cancelación con otro esperando, fallo a todos, sin doble ahorro); si la decisión lo cierra sin construir, evidencia de T76
  - Decidir antes: «Coalescencia»
  - Agente: Opus/medium — futuro compartido y cancelación
  - Estimación: 8 h
  - Depends on: T76, T69
- [ ] T78 — Empujón al subagente por `PreToolUse` sobre `Agent`, apagable y marcado en el log (REQ-099, REQ-100)
  - Files or modules: src/local_delegate/resources/hooks/subagent_nudge.py, src/local_delegate/resources/claude-plugin/local-delegate/hooks/hooks.json, src/local_delegate/install.py, src/local_delegate/resources/hooks/hook_common.py, src/local_delegate/attribution.py, src/local_delegate/config.py, scripts/measure_adoption.py, tests/test_subagent_nudge.py
  - Verification: tests/test_subagent_nudge.py; comprobar `updatedInput` en la versión instalada; sesión real en T80
  - Decidir antes: «Empujón al subagente»
  - Agente: Sonnet/medium — hook nuevo sobre la mecánica existente
  - Estimación: 6 h
  - Depends on: T22, T24, T71
- [ ] T79 — Laboratorio de modelos nuevos por rol (REQ-101)
  - Files or modules: benchmarks/modelos-2026-11/, scripts/ (solo configuración de candidatos)
  - Verification: veredicto con datos; las descargas y corridas las hace la sesión principal en T80
  - Agente: Sonnet/medium — preparar candidatos, corpus y criterio
  - Estimación: 5 h
  - Depends on: T13
- [ ] T80 — Prueba en vivo de las funciones del Backlog con el daemon y `test-window` (REQ-081, REQ-082, REQ-089, REQ-093, REQ-095, REQ-099, REQ-101)
  - Files or modules: verification.md, evidence/
  - Verification: cada llamada real con su resultado; descargas de modelos con la máquina tranquila
  - Agente: sesión principal (daemon y backend, recurso único)
  - Estimación: 6 h
  - Depends on: T65 a T79
- [ ] T81 — Revisión de resultado del bloque «funciones del Backlog» (REQ-080 a REQ-101)
  - Files or modules: ninguno (solo lectura)
  - Verification: hallazgos confirmados vuelven a su tarea como commit de arreglo
  - Agente: Opus/medium — revisión adversarial
  - Estimación: 3 h
  - Depends on: T80
- [ ] T82 — Páginas de la wiki de las funciones nuevas, en los dos idiomas (REQ-083, REQ-086, REQ-088, REQ-095, REQ-099)
  - Files or modules: docs/wiki/
  - Verification: check de docs bilingües de T30
  - Agente: Haiku/medium — documentación con el comportamiento ya fijado
  - Estimación: 3 h
  - Depends on: T81
- [ ] T83 — Entradas nuevas de «Para Yohan»: piloto de citas, GPU alquilada y comprobador de tipos en el CI (REQ-085, REQ-092, REQ-094)
  - Files or modules: evidence/para-yohan.md
  - Verification: cada entrada con pasos y coste estimado
  - Agente: Haiku/low — lista mecánica
  - Estimación: 1 h
  - Depends on: T68, T72, T74

T84 queda libre de reserva.

Estimación: unas 94 horas de agente (88 de agentes y 6 de la sesión principal); con dos en paralelo,
unas 55 horas de reloj.

## 5. Olas propuestas

Van entre la ola 17 (T30, T46) y la 18 (T29), para que la prueba en vivo completa y la revisión
final (T37) cubran también estas funciones. `server.py` lo toca una sola tarea por ola y en cadena:
T67 → T75 → T69 → T77 → T70.

| Ola | Tareas | Ficheros que podrían chocar y cómo se evita |
| --- | --- | --- |
| 17a | T71, T76 | `scripts/measure_adoption.py` en T71; `scripts/measure_coalescible.py` en T76 |
| 17b | T67, T78 | `server.py`, `citations.py` en T67; hooks, `hooks.json`, `install.py`, `attribution.py`, `config.py` en T78 |
| 17c | T75, T65 | `server.py`, `structured_prefilter.py` en T75; mod y `register.js` en T65 |
| 17d | T69, T74 | `server.py`, `jobs.py`, `cost.py`, `valuation.py`, `web/metrics.py`, `codex_plugin.py` en T69; solo `scripts/` en T74 |
| 17e | T77, T66 | `server.py`, `coalesce.py`, `attribution.py` en T77; `scripts/`, `benchmarks/verificador-2026-11/` en T66 |
| 17f | T70, T73 | `server.py`, `transcript_digest.py` en T70; `benchmarks/commits-2026-11/` en T73 |
| 17g | T79, T68 | `benchmarks/modelos-2026-11/` en T79; `scripts/adoption_experiment.py` en T68 |
| 17h | T72, T83 | T72 corre basedpyright con `pesado.sh` y solo escribe evidencia; T83 solo `para-yohan.md` |
| 17i | T80 | sesión principal (daemon, backend y descargas) |
| 17j | T81 | revisor de solo lectura |
| 17k | T82 | solo `docs/wiki/` |

## 6. Decisiones nuevas (recomendación primero)

1. **Forma de los trabajos (T69).** (1) Una sola tool `local_job` con `action` = `start|status|cancel`:
   un esquema más en el contexto en lugar de tres. (2) Tres tools como dice la tarjeta. (3) Las
   «tasks» del protocolo MCP: soporte de los clientes sin comprobar.
2. **Coalescencia (T77).** (1) Construirla si la medición de T76 encuentra 3 o más coincidencias
   reales en el log además de la de #476; si no, cerrar con la cifra. (2) Construirla siempre. (3)
   Solo medir y dejarla en el Backlog.
3. **Clasificador (T71).** (1) Cerrar la tarjeta como cubierta por el hook de prompt. (2) Una tool
   nueva de reglas que devuelve la tool y los argumentos. (3) Una tool que pregunta al modelo vía
   `local_classify`.
4. **Comprobador de tipos (T72).** (1) Pasada única de basedpyright por `uvx` (0,99, sin dependencia
   nueva) e informe; el CI lo decide Yohan. (2) ty en el CI sin bloquear (1,00 pero aún 0.0.x). (3)
   mypy en el grupo `dev` (0,74, la nota más baja).
5. **Commits: qué se evalúa (T73).** (1) Inkling frente al 26B a ciegas, umbral de 2 invenciones de
   30 como mucho y preferencia a ciegas; solo se cambia si gana el 26B. (2) Cerrar la tarjeta sin
   medir porque Qwen ya no redacta commits. (3) Un rol propio para commits.
6. **Contenido del panel de Desktop (T65).** (1) Vista compacta de dashboard: estado, tool en curso
   con progreso, ahorro de la sesión, enlace al panel y botón de encendido. (2) El panel web entero
   embebido, si la API lo permite. (3) Solo mejorar la banda actual.
7. **Citas por defecto (T67).** (1) Encendidas, con tope de 8 y una variable para apagarlas. (2) Solo
   con un parámetro `cite=true`. (3) Solo en `local_extract`.
8. **Empujón al subagente (T78).** (1) Encendido por defecto, apagable y marcado en el log. (2)
   Apagado por defecto, para quien lo active. (3) Quedarse con el recordatorio de `SubagentStart`.
9. **Transcript: cómo se activa (T70).** (1) Detección automática por la forma del JSONL. (2) Un
   parámetro `kind="transcript"`. (3) Solo un script de `scripts/` para el relevo.
10. **Prefiltro: cómo se emparejan campos y claves (T75).** (1) Primero el programa (palabras y
    raíces), después el modelo elige rutas del índice, y si no, troceo con aviso. (2) Solo el
    programa. (3) Solo el modelo sobre el índice de rutas.

## 7. Notas para la sesión principal

- El empujón (T78) y el turno común (T26) cambian lo que mide P-4: la marca `nudge` de REQ-100 va
  junto a la `version` de REQ-054 para que el corte del 2026-12-14 pueda filtrarlos.
- Al añadir `local_job`, el «cuántos sitios hay» lo responde un test (T69): títulos, contabilidad en
  Python y en el panel, plugin de Codex y matchers de los hooks.
- La skill personal `relevo` (fuera del repo) podrá usar REQ-088 cuando esté publicado; no es parte
  del PR.
- T40 debe mover a «Hecho» la tarjeta del clasificador si se elige la opción 1 de la decisión 3, y
  dejar «Encender y apagar la GPU alquilada» en el Backlog como aparcada.
