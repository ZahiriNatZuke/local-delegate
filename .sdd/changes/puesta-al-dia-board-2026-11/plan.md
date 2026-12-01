# Implementation plan: Puesta al día: board, issues y versión nueva en un solo PR

## Approach

- **Una rama de integración y un PR**: `chore/catch-up-0.57.0` sale de `main`. Cada agente trabaja en
  su propio worktree creado desde la punta de la rama al empezar la ola, con `PYTHONPATH=src`, y
  entrega commits firmados, uno por tarea, con el issue (`Fixes #73x`) o el título de la tarjeta en
  el mensaje. La sesión principal los integra en la rama en el orden de la ola, corre la suite con el
  cerrojo y empuja. Un solo PR contra `main`, abierto como borrador tras la primera ola.
- **Causa común en las tools de texto**: cuatro capas compartidas, una por grupo de
  `evidence/research-tools-texto.md` (hechos, presupuesto, validación en los dos sentidos,
  ambigüedad), medidas con la batería de fidelidad antes y después. Nada de parches por tool.
- **Orden**: primero la batería y el CI (miden y no tocan `src/`), luego las capas de texto
  intercaladas con los lotes de defectos (que no comparten ficheros), un punto de control en vivo
  tras la ola 6, después nube y setup, luego las funciones nuevas del Backlog con su punto de control en vivo, la prueba en vivo completa, la
  documentación, la deuda del Backlog, la pasada de tipos y su revisión, la revisión final, la
  repetición de la prueba en vivo tras los arreglos de esa revisión, y solo entonces CHANGELOG y versión, mezcla, release y los envíos por GitHub (T82).
- **Puntos de control** (contra el riesgo de un PR único): una prueba en vivo intermedia tras la ola
  6 (T42: batería en vivo, casos de #733–#739 ya hechos, #737 con Inkling y rol long de 48 000
  caracteres) y una revisión de resultado `standard` de solo lectura al cerrar cada bloque: tools
  de texto (T43), defectos (T44), nube y setup (T45) y producto (T46). Cada hallazgo confirmado
  vuelve a su tarea como commit de arreglo antes de seguir. La revisión final global y de seguridad
  (T37) va antes del CHANGELOG y la versión (T36), y la prueba en vivo se repite tras sus arreglos
  (T47).
- **Decisiones**: las 32 de `evidence/decisiones.md` están decididas (opción 1, 2026-11-29); cada
  tarea cita su título y aplica esa opción. Ninguna espera respuesta.
- **Prueba en vivo que falla**: nunca se cierra un issue ni una tarjeta con la prueba en rojo. Si el
  500 de #737 se repite con Inkling, o el rol long rechaza ~48 000 caracteres, el arreglo se hace
  dentro de este PR en T13 y la misma llamada real se repite hasta pasar.
- **Pendiente no reproducido**: cada tarea de defecto empieza por el test que debe fallar; si pasa
  sin el arreglo, se cierra como no reproducido con la evidencia, sin tocar código.

## Restricciones

1. **Causa común, no parches sueltos** en summarize, extract, lint_summary, translate y explain_code:
   los grupos A a D son una tarea cada uno (T3, T5, T7, T9). Lo que el programa calcula no se le
   pide al modelo. Un fallo nuevo de esa familia durante el trabajo es evidencia para su grupo, no
   un parche aparte.
2. **Recursos**: como máximo 3 agentes con trabajo de código a la vez; los revisores de solo lectura no
   cuentan. La tercera tarea de cada ola se marca «(3.ª: solo si hay recursos)» y la sesión principal la
   lanza solo con al menos 14 GB de RAM libres; si no, espera a que acabe otra. Antes de cada ola se mira la
   RAM libre y lo que está cargado (con menos de unos 8 GB libres no se lanza nada). Los comandos
   pesados (pytest, builds, `uv build`, `uv tool install`, installs, navegador) van de uno en uno con
   `bash ~/.claude/scripts/pesado.sh <comando>` y pytest con `-n 2` como mucho. Las olas son de hasta 3
   tareas que no comparten ficheros de código; `server.py` y `cli.py` nunca van en dos tareas de la
   misma ola; `CHANGELOG.md` solo lo edita T36.
3. **Modelo y esfuerzo por tarea, con tope `medium`**: Haiku (`low`/`medium`) para lo mecánico
   (traducciones, docs, CHANGELOG, tarjetas); Sonnet `medium` para implementar con plan claro y
   tests; Opus `medium` solo para diseño o causa común difícil, seguridad y la revisión adversarial.
   Ningún agente lanza subagentes ni esperas en segundo plano; esperan en primer plano y con tope.
4. **Inglés en el código**: módulos, funciones, campos JSON, opciones y valores en inglés; solo los
   textos de salida en español, y en inglés en el catálogo `resources/i18n/en/`.
5. **Secretos y dependencias**: secretos cifrados con DPAPI de usuario en Windows, nunca en claro ni
   en logs; la clave del servidor propio de `setup --serve` va al almacén de T16 en el cliente y en un
   fichero `0600` o `EnvironmentFile` en el servidor; ninguna dependencia nueva sin Socket (nota ≥
   0,7); lo que solo sirve al desarrollador va en `scripts/`, nunca en el panel ni en `local_status`.
6. **Un fix no rompe otra cosa**: los tests existentes siguen intactos (salvo los que un requisito
   cambia a propósito, justificado en el commit); cada tarea de texto lleva tabla antes/después de la
   batería y prueba en vivo en T42, T29 y T47, hechas por la sesión principal con el daemon y
   `test-window`.
   Las repros usan `LOCAL_DELEGATE_LOG` temporal o `test-window`.
7. **Lo que necesita a Yohan** (cuentas, claves, publicar fuera, gastar cuota, la Mac) se deja
   preparado y se lista en T41 con pasos concretos; no bloquea el PR.
8. **Git y CI**: commits firmados; nunca `gh pr update-branch --rebase` (desfirma; se rebasa en
   local); el CI entero en verde, también lo que solo sale en `gh pr checks`, antes de mezclar; un
   check rojo se mira al momento; la release toca CHANGELOG, README y `docs/wiki/`.
9. **Cierre**: pasan a «Hecho» las tarjetas ya resueltas que detectó la investigación; se regulariza
   el SDD suelto `text-tools-common-cause`; `delegacion-precisa-y-fiable` se deja como está.
10. **Nada huérfano**: cada agente confirma en su entrega que no deja shells, servidores ni esperas;
    la sesión principal detiene los agentes terminados.

## Olas

Cada ola son hasta 3 tareas con código; la tercera se marca «(3.ª: solo si hay recursos)» y la sesión
principal la lanza solo con al menos 14 GB de RAM libres. Los revisores de solo lectura no cuentan.
`server.py` y `cli.py` nunca van en dos tareas de la misma ola. Los arreglos que salgan de una
revisión o de una prueba en vivo se hacen antes de la ola siguiente, sin tocar los ficheros de ella.

| Ola | Tareas | Ficheros que podrían chocar y cómo se evita |
| --- | --- | --- |
| 1 | T1, T2, T6 (3.ª: solo si hay recursos) | T1 solo `scripts/` y tests nuevos; T2 `scripts/ci_gate.py`, `release.py`, `pyproject.toml`; instalador (`install.py`, `update.py`, `install_state.py`, `agents.py`, `desktop_config.py`) en T6 |
| 2 | T3, T4, T26 (3.ª: solo si hay recursos) | `server.py` solo en T3; `json_state.py`, `cooldown.py`, `cli.py` y `benchmark.py` solo en T4; `turn.py`, `web/turn_api.py` y `config.py` en T26 |
| 3 | T5, T8, T83 | `server.py`, `sections.py` en T5; `cli.py` y `tests/test_cli_output_encoding.py` en T83 (T8 ya está hecha y cerró antes; T5 no toca `cli.py`); `config.py`, `checks.py`, `web/metrics.py`, `benchmark.py`, `daemon.py`, `autostart.py`, `desktop_bridge.py`, `cli.py` en T8 |
| 4 | T7, T10, T12 (3.ª: solo si hay recursos) | `server.py`, `grounding.py` en T7; panel (`web/auth.py`, `web/metrics.py`), hooks y mod en T10; `benchmark.py` en T12 |
| 5 | T9, T14, T16 (3.ª: solo si hay recursos) | `server.py`, `cross_fill.py` en T9; `cli.py`, `cli_tools.py` en T14; credenciales, `install.py`, `checks.py` en T16 |
| 6 | T11, T18, T22 (3.ª: solo si hay recursos) | `server.py`, `config.py` en T11; `service.py`, `cli.py`, `Daemon.md` en T18; hooks nuevos y `hooks.json` del plugin en T22 |
| 7 | T42, T35 | T42 es la sesión principal (daemon y backend, recurso único); T43 es un revisor de solo lectura; T35 solo `.sdd/` |
| 8 | T13, T27, T43 | `server.py`, `config.py`, `tests/conftest.py` en T13; `desktop_config.py` en T27; T43 es de solo lectura y va tras T42 (ola 7) |
| 9 | T15, T44 | `server.py`, `config.py`, `concurrency.py`, `web/metrics.py` en T15; T44 es de solo lectura |
| 10 | T17, T19 | `server.py`, `web/metrics.py`, `valuation.py`, `cost.py` en T17; `providers.py`, `cli.py`, `install.py`, `checks.py`, `hook_common.py` en T19 |
| 11 | T20, T21 | `hook_entry.py`, `server.py` en T20; `setup.py`, `cli.py`, `hardware.py` en T21 |
| 12 | T23, T48 | `setup.py`, `cli.py`, `Remote-backend.md` en T23; `scripts/measure_cooldown.py` y su test en T48 |
| 13 | T25, T28, T45 | `cli.py`, `install.py`, `server.py`, `hook_common.py`, mod en T25; solo `docs/wiki/` en T28; T45 es de solo lectura |
| 14 | T24, T30 | `agents.py`, `install.py`, `checks.py`, mod en T24; `scripts/`, `ci.yml`, `release.py` en T30 |
| 15 | T46, T63, T65, T69 (3.ª: solo si hay recursos) | T46 es de solo lectura; mod y `register.js` en T63; `server.py`, `citations.py` en T65; `scripts/measure_adoption.py` en T69 (T69 es la tercera de código) |
| 16 | T73, T74, T76 (3.ª: solo si hay recursos) | `server.py`, `structured_prefilter.py` en T73; `scripts/measure_coalescible.py` en T74; hooks, `hooks.json`, `install.py`, `attribution.py`, `config.py` en T76 |
| 17 | T67, T64, T72 (3.ª: solo si hay recursos) | `server.py`, `jobs.py`, `cost.py`, `valuation.py`, `web/metrics.py`, `codex_plugin.py`, catálogos `tools.json`, `panel.json` y `doctor.json`, las dos `SKILL`, el mod (`read.js`, `i18n`) y `register.js` en T67 (si una replanificación mete una tarea del mod en esta ola, chocaría con T67); `scripts/` y `benchmarks/verificador-2026-11/` en T64; `scripts/remote_gpu_poc.py` en T72 |
| 18 | T75, T66, T71 (3.ª: solo si hay recursos) | `server.py`, `coalesce.py`, `attribution.py` en T75; `scripts/adoption_experiment.py` en T66; `benchmarks/commits-2026-11/` en T71 |
| 19 | T68, T77, T81 | `server.py`, `transcript_digest.py` en T68; `benchmarks/modelos-2026-11/` en T77; solo `evidence/para-yohan.md` en T81 |
| 20 | T78 | sesión principal (daemon, backend y descargas de modelos; recurso único) |
| 21 | T79 | revisión de solo lectura del bloque «funciones del Backlog» |
| 22 | T29, T80 | T29 es la sesión principal (daemon y backend); T80 solo `docs/wiki/` |
| 23 | T31, T32, T33 (3.ª: solo si hay recursos) | manifiestos y `docs/launch/` en T31; `README.md`, `site/` en T32; `docs/wiki/` en T33 |
| 24 | T34, T49 | `README*` en T34; tests y `desktop_bridge.py` en T49 (T54 se fundió en T7) |
| 25 | T50, T56, T60 (3.ª: solo si hay recursos) | `ci.yml` y el test de `pwsh` en T50; `attribution.py`, `cost.py`, `valuation.py`, `recompute.py`, `web/metrics.py`, `hook_entry.py` en T56; `scripts/measure_adoption.py` y el catálogo en T60 |
| 26 | T52, T59, T53 (3.ª: solo si hay recursos) | `path_rules.py`, `path_guard.py` en T52; `attribution.py`, `clients.py`, `cli.py`, `benchmark.py` en T59; `config.py`, `checks.py`, `server.py` (`local_status`), `web/metrics.py` en T53 |
| 27 | T57, T51 | `hook_common.py`, `config.py`, `checks.py`, `web/metrics.py`, `measure_adoption.py` en T57; `server.py`, `install.py`, `update.py`, `benchmark.py`, `sysinfo.py`, `claude_plugin.py` en T51 |
| 28 | T55, T58 | `mod/read.js`, `hook_entry.py`, `read_classifier.py`, `web/metrics.py` en T55; `checks.py`, `install_state.py`, `legacy_names.py`, `keychain.py`, `cli.py` en T58 |
| 29 | T70, T61 | T70 toca muchos ficheros de `src/` y va sin otra tarea de código; T61 solo `evidence/` |
| 30 | T62 | revisión de solo lectura del bloque «deuda del Backlog» (y de la pasada de tipos) |
| 31 | T37 | revisión final de solo lectura (dos jueces y el revisor de seguridad, como mucho dos a la vez) |
| 32 | arreglos de T37, T47 | los arreglos van a sus tareas (commits); T47 la hace la sesión principal con el daemon |
| 33 | T36 | `CHANGELOG.md` y versión |
| 34 | T38, T39, T82, T40, T41 | en serie, todo la sesión principal |

Nota (2026-11-30): las olas reales se apartan de la tabla donde hizo falta (T3, T6 y T8 corrieron juntas y T83 se hace junto a T5 y T26); manda `state.json` y los commits. Los ids de tarea de `evidence/backlog-deuda.md` y `evidence/backlog-funciones.md` son los de un borrador anterior: mandan los ids de este plan.

Estimación: unas 406 horas de agente (incluye las de la sesión principal); con hasta tres agentes en
paralelo, unas 230 horas de reloj (la ola dura lo que la más larga de sus tareas).

## Ordered tasks

- [x] T1 — Batería de fidelidad de las tools con un caso por issue y corrida «antes» (REQ-005)
  - Files or modules: scripts/fidelity_suite.py, tests/fixtures/fidelity/, tests/test_fidelity_suite.py
  - Verification: `pesado.sh uv run pytest tests/test_fidelity_suite.py`; `scripts/fidelity_suite.py --offline` da la cifra «antes» en evidence/fidelity-before.json
  - Agente: Sonnet/medium — armazón de medición con plan claro; no toca `src/`
  - Estimación: 6 h
  - Depends on: none
- [x] T2 — CI y tests: `IncompleteRead`, tabla de precios congelada, sdist limpio (también sin `docs/launch/` ni `docs/assets/`), historial de dos intermitentes (REQ-018)
  - Files or modules: scripts/ci_gate.py, scripts/release.py, pyproject.toml, tests/test_ci_gate.py, tests/test_pricing.py, tests/test_valuation.py, tests/test_dashboard_cost.py, tests/test_dashboard_ui.py, tests/test_quota.py, tests/fixtures/frozen_prices.json
  - Verification: tests/test_ci_gate.py y los cinco de precios; `bash ~/.claude/scripts/pesado.sh uv build --sdist` (y la rueda) en un worktree sin `.claude/`, `register.js`, `docs/launch/` ni `docs/assets/` dentro; historial con `gh run list` anotado en verification.md
  - Agente: Sonnet/medium — cambios acotados de CI y tests con criterio claro
  - Estimación: 4 h
  - Depends on: none
- [x] T3 — Grupo A: registro de lectores de hechos, unittest, bloque del programa primero y map de lint sin cifras del modelo (REQ-001)
  - Files or modules: src/local_delegate/facts.py, src/local_delegate/runner_totals.py, src/local_delegate/lint_patterns.py, src/local_delegate/server.py, src/local_delegate/resources/i18n/es/mcp.json, src/local_delegate/resources/i18n/en/mcp.json, tests/test_facts_registry.py
  - Verification: tests/test_facts_registry.py (unittest de 15 módulos, corte por `length` simulado); tests de #684, #714 y #717 intactos; batería sin cifras inventadas
  - Agente: Opus/medium — diseño de la capa común que sustituye a dos lectores repartidos
  - Estimación: 8 h
  - Depends on: T1
- [x] T4 — Estado JSON y costes: reintento, «roto» frente a «vacío» en `cooldown.json`, `no_data`, `test-window stop --at` y `remove`, poda, arnés aparte, y `version` en cada fila del registro de episodios (REQ-012, REQ-054)
  - Files or modules: src/local_delegate/json_state.py, src/local_delegate/cooldown.py, src/local_delegate/recompute.py, src/local_delegate/pricing.py, src/local_delegate/test_windows.py, src/local_delegate/cli.py, src/local_delegate/residency.py, src/local_delegate/benchmark.py, src/local_delegate/resources/i18n/es/cli.json, src/local_delegate/resources/i18n/en/cli.json, tests/test_state_and_cost_defects.py
  - Verification: tests/test_state_and_cost_defects.py (contrato nuevo de `json_state` que no rompe a quien lo llama hoy: una función aparte avisa si el fichero está roto; cada fila nueva de `cooldown-events.jsonl` lleva `version`); tests/test_test_windows.py y tests/test_test_windows_cli.py intactos. La parte de `inflight.json` (`server.py`) NO es de esta tarea: es de T11. La lectura propia de `hook_common.py` (`cooldown.json`, stdlib) se deja como está y se anota en el commit
  - Agente: Sonnet/medium — defectos localizados con causa y fichero
  - Estimación: 5,5 h
  - Depends on: none
- [x] T5 — Grupo B: `plan_call` común para summarize, lint_summary y explain_code (REQ-002)
  - Files or modules: src/local_delegate/budget.py, src/local_delegate/sections.py, src/local_delegate/server.py, src/local_delegate/resources/i18n/es/mcp.json, src/local_delegate/resources/i18n/en/mcp.json, tests/test_budget_plan.py
  - Verification: tests/test_budget_plan.py (CHANGELOG sintético de 100 secciones con `max_words=40`, pregunta de 5 000 caracteres, fichero de 400 KB con un identificador); tests/test_summarize_word_budget.py intacto; batería sin presupuesto incumplido
  - Decidido 2026-11-29 (opción 1): «Qué hacer cuando el reparto de palabras es imposible»
  - Agente: Opus/medium — causa común difícil, toca el reparto de tres tools
  - Estimación: 8 h
  - Depends on: T3
- [x] T6 — Instalador y clientes, y primera instalación en `install-state.json` (REQ-015, REQ-020)
  - Files or modules: src/local_delegate/install.py, src/local_delegate/update.py, src/local_delegate/install_state.py, src/local_delegate/agents.py, src/local_delegate/desktop_config.py, scripts/measure_plugin_adoption.py, src/local_delegate/resources/i18n/es/install.json, src/local_delegate/resources/i18n/en/install.json, tests/test_installer_defects.py, tests/test_install_state.py
  - Verification: tests nuevos; `install` real en esta PC y comparación de `~/.claude.json` antes y después; tests de instalación existentes intactos
  - Agente: Sonnet/medium — defectos acotados, con prueba instalada
  - Estimación: 6 h
  - Depends on: none
- [x] T7 — Grupo C: validación en los dos sentidos, foco que el texto no trata (con el cuerpo de un encabezado contando el de sus subtítulos hijos), trozos vacíos y plantilla de «no hay texto» (REQ-003, REQ-064)
  - Files or modules: src/local_delegate/grounding.py, src/local_delegate/sections.py, src/local_delegate/server.py, src/local_delegate/resources/i18n/es/mcp.json, src/local_delegate/resources/i18n/en/mcp.json, tests/test_summarize_grounding_both_ways.py, tests/test_focus_heading_children.py
  - Verification: tests nuevos (incluido tests/test_focus_heading_children.py de REQ-064: un encabezado con solo subtítulos hijos con texto no avisa, uno sin texto ni en sus hijos sigue avisando, #593 intacto, caso añadido a la batería de fidelidad); tests/test_summarize_grounding.py y `tests/test_summarize_grounding*.py` intactos; ruido del detector de nombres medido sobre resúmenes guardados (como en #630) en verification.md
  - Agente: Sonnet/medium — el diseño está fijado en la investigación; la medición de ruido decide el ajuste
  - Estimación: 6 h
  - Depends on: T5
- [x] T8 — `doctor` y sondas: `display_url`, «JSON ilegible», aviso de `http`, binario desde `cmd`, `trust_env=False` en todos los clientes salvo los de `server.py` (T11), test que recorre el código y aviso de proxy (REQ-013, REQ-014)
  - Files or modules: src/local_delegate/config.py, src/local_delegate/checks.py, src/local_delegate/doctor.py, src/local_delegate/probes.py, src/local_delegate/llamaswap_api.py, src/local_delegate/concurrency.py, src/local_delegate/web/metrics.py, src/local_delegate/benchmark.py, src/local_delegate/daemon.py, src/local_delegate/autostart.py, src/local_delegate/desktop_bridge.py, src/local_delegate/cli.py, src/local_delegate/resources/i18n/es/doctor.json, src/local_delegate/resources/i18n/en/doctor.json, tests/test_doctor_defects.py, tests/test_no_env_proxy.py
  - Verification: tests nuevos; `tests/test_no_env_proxy.py` recorre `src/` y falla ante cualquier `httpx2.Client`, `AsyncClient`, `get` o `post` sin `trust_env=False` (única excepción provisional: `server.py`, que T11 quita); `grep -n "httpx\.\|Client(\|AsyncClient(" -r src/` no deja clientes fuera de la lista de REQ-014; `local-delegate doctor` real sin URL con credenciales en la salida
  - Decidido 2026-11-29 (opción 1, sin variable nueva): «Proxy del entorno para llegar al backend»
  - Agente: Sonnet/medium — cambios acotados con test claro
  - Estimación: 7 h
  - Depends on: none
- [x] T9 — Grupo D: JSONL y arrays como registros con índice y `ambiguous_keys` (REQ-004)
  - Files or modules: src/local_delegate/cross_fill.py, src/local_delegate/server.py, src/local_delegate/resources/i18n/es/mcp.json, src/local_delegate/resources/i18n/en/mcp.json, tests/test_extract_ambiguous_keys.py
  - Verification: tests nuevos con los casos de #735 y #736; tests/test_extract_cross_fill.py y tests/test_extract_field_fidelity.py intactos; evidencia del 2026-11-30: `local_extract` con un campo `…_con_lineas` sobre `plan.md` dio el rango de la tarea T12 como 121-289 cuando acaba en la 197, sin aviso, y cortó un trozo sin ubicar T30 (esto sí avisó); un test con un plan en Markdown de checklist anidado donde cada ítem `- [ ] T<n>` termina antes del siguiente y el rango de cada uno acaba donde debe
  - Agente: Sonnet/medium — regla definida en la investigación
  - Estimación: 5 h
  - Depends on: T7
- [x] T10 — Panel, hooks y mod: `compare_digest`, `Origin`, banda de `record-read`, ruta normalizada, 8 KB, plazos, `./null`, espejo JS, latido, token del panel (REQ-016, REQ-017)
  - Files or modules: src/local_delegate/web/auth.py, src/local_delegate/web/metrics.py, src/local_delegate/hook_entry.py, src/local_delegate/resources/hooks/suggest_delegate_read.py, src/local_delegate/resources/hooks/read_classifier.py, src/local_delegate/resources/hooks/hook_common.py, src/local_delegate/resources/claude-plugin/local-delegate/mod/read.js, src/local_delegate/resources/claude-plugin/local-delegate/mod/status.js, src/local_delegate/resources/claude-plugin/local-delegate/mod/commands.js, src/local_delegate/resources/claude-plugin/local-delegate/mod/common.js, src/local_delegate/resources/claude-plugin/local-delegate/register.js, tests/test_mod_static.py, tests/test_panel_hooks_mod_defects.py
  - Verification: tests nuevos y tests/test_web_auth.py intacto; el panel abre en local y por la tailnet (`https://*.ts.net`) en T29
  - Decidido 2026-11-29 (opción 1): «Token del panel hacia quien escuche en 127.0.0.1:9393»
  - Agente: Sonnet/medium — acotado; la parte de `Origin` y del token la revisa T37
  - Estimación: 7 h
  - Depends on: T8
- [x] T11 — Tools MCP y entradas: boilerplate vacío, control de carpetas antes del `stat`, tope de tamaño, 400 sin schema, cerrojo de «En curso» y lectura de `inflight.json` que distingue «roto» de «vacío», `LOCAL_DELEGATE_LOG` vacío, URL sin credenciales, `_accounting` tolerante, `trust_env=False` de los clientes de `server.py` (REQ-011, REQ-012, REQ-014)
  - Files or modules: src/local_delegate/server.py, src/local_delegate/failures.py, src/local_delegate/config.py, src/local_delegate/resources/i18n/es/mcp.json, src/local_delegate/resources/i18n/en/mcp.json, tests/test_mcp_input_defects.py, tests/test_no_env_proxy.py
  - Verification: tests nuevos (un `inflight.json` roto no se toma por vacío: `server.py` ~397-431, `_read_inflight_data` e `_inflight_mutate`, con la función aparte de T4); `tests/test_no_env_proxy.py` sin la excepción de `server.py`; test de paridad Python/JS de `_accounting` intacto
  - Decidido 2026-11-29 (opción 1, 200 MB con variable de entorno): «Tope de tamaño por defecto al leer `path`»
  - Agente: Sonnet/medium — defectos localizados
  - Estimación: 8 h
  - Depends on: T4, T8, T9
- [x] T12 — `benchmark --n-cpu-moe` renombrado a `--label-n-cpu-moe` con aviso; el nombre viejo se acepta una versión (REQ-007)
  - Files or modules: src/local_delegate/benchmark.py, tests/test_benchmark_n_cpu_moe.py
  - Verification: tests/test_benchmark_n_cpu_moe.py (el nombre viejo funciona y avisa de que solo etiqueta); tests/test_benchmark.py intacto
  - Decidido 2026-11-29 (opción 1): «`benchmark --n-cpu-moe`: aplicarlo o solo etiquetar»
  - Agente: Sonnet/medium — cambio acotado
  - Estimación: 3 h
  - Depends on: T4
- [x] T13 — Aviso de respaldo con la causa (#737), seguimientos F-1 a F-5 del rol `code` y ramas de arreglo de #737 y del rol long (REQ-006, REQ-008, REQ-009)
  - Files or modules: src/local_delegate/server.py, src/local_delegate/backend_params.py, src/local_delegate/config.py, tests/test_code_role_inkling.py, tests/conftest.py, tests/test_fallback_detail.py, src/local_delegate/resources/i18n/es/mcp.json, src/local_delegate/resources/i18n/en/mcp.json
  - Verification: tests/test_fallback_detail.py y tests/test_code_role_inkling.py; suite entera con el conftest nuevo. Ramas según el resultado de T42: (a) si #737 se repite con Inkling, se arregla la causa del 500 aquí (p. ej. tamaño del trozo o `ctx_size` del rol `code`) con un test que la ata, y la sesión principal repite la misma llamada real: criterio observable, sin 500 y sin evento de respaldo; (b) si no se repite, #737 se cierra con la evidencia de T42 y aquí solo queda el aviso; (c) si el rol long rechazó ~48 000 caracteres, baja el tope de `config.py` al que cabe en `ctx_size` con un test que lo ata y la llamada real se repite y pasa; si pasó, la tarjeta se cierra con la evidencia
  - Agente: Sonnet/medium — arreglos puntuales con test
  - Estimación: 6 h
  - Depends on: T11, T42
- [x] T14 — Subcomandos `summarize`, `commit-msg` y `lint-summary` de la CLI (REQ-021)
  - Files or modules: src/local_delegate/cli_tools.py, src/local_delegate/cli.py, src/local_delegate/resources/i18n/es/cli.json, src/local_delegate/resources/i18n/en/cli.json, tests/test_cli_tool_commands.py
  - Verification: tests/test_cli_tool_commands.py; `codex exec` con `!local-delegate summarize` en T29
  - Agente: Sonnet/medium — función nueva con forma clara
  - Estimación: 4 h
  - Depends on: T4
- [x] T15 — Backend por API de pago: 429 con `Retry-After`, 402, `usage.cost`, sin sondeo ni clave a lo que no es llama-swap, `remote_panel_url`, retención cero, plazos del cliente (REQ-029)
  - Files or modules: src/local_delegate/server.py, src/local_delegate/failures.py, src/local_delegate/config.py, src/local_delegate/concurrency.py, src/local_delegate/web/metrics.py, src/local_delegate/resources/i18n/es/mcp.json, src/local_delegate/resources/i18n/en/mcp.json, tests/test_paid_backend.py
  - Verification: tests/test_paid_backend.py con servidor simulado (429, 402, `usage.cost`, backend que no es llama-swap: ni `server.py` ni `web/metrics.py` sondean `/running` ni mandan la clave)
  - Agente: Sonnet/medium — semántica HTTP definida; la parte de la clave la revisa T37
  - Estimación: 6,5 h
  - Depends on: T13
- [x] T16 — Token y clave en el almacén del sistema: generación, DPAPI en Windows por `ctypes`, `secret-tool` en Linux, migración de `HKCU\Environment` con aviso de `doctor` (REQ-030)
  - Files or modules: src/local_delegate/credential_store.py, src/local_delegate/keychain.py, src/local_delegate/token_source.py, src/local_delegate/install.py, src/local_delegate/checks.py, docs/wiki/Daemon.md, src/local_delegate/resources/i18n/es/install.json, src/local_delegate/resources/i18n/en/install.json, src/local_delegate/resources/i18n/es/doctor.json, src/local_delegate/resources/i18n/en/doctor.json, tests/test_credential_store.py
  - Verification: tests/test_credential_store.py (almacén simulado en los tres SO); en esta PC, escritura y lectura real en el Administrador de credenciales sin imprimir el valor; tests/test_token_source.py intacto
  - Decidido 2026-11-29 (opción 1): «Almacén de credenciales en Windows»
  - Agente: Opus/medium — seguridad y migración de secretos
  - Estimación: 8 h
  - Depends on: T6
- [x] T17 — Panel y `local_status` según el tipo de backend, con gasto y precios remotos (REQ-032)
  - Files or modules: src/local_delegate/server.py, src/local_delegate/valuation.py, src/local_delegate/cost.py, src/local_delegate/web/metrics.py, src/local_delegate/resources/data/cloud-prices.json, src/local_delegate/resources/i18n/es/panel.json, src/local_delegate/resources/i18n/en/panel.json, tests/test_backend_kind_panel.py
  - Verification: tests/test_backend_kind_panel.py; capturas del panel en claro y oscuro con backend local y simulado
  - Agente: Sonnet/medium — función con criterio definido
  - Estimación: 6 h
  - Depends on: T15
- [x] T18 — `local-delegate service install|uninstall|status` en los tres SO (REQ-034)
  - Files or modules: src/local_delegate/service.py, src/local_delegate/cli.py, docs/wiki/Daemon.md, src/local_delegate/resources/i18n/es/cli.json, src/local_delegate/resources/i18n/en/cli.json, tests/test_service.py
  - Verification: tests/test_service.py con `runner` simulado para macOS y Linux; en esta PC `service install`, `status` y `uninstall` reales contra la tarea programada, comprobando que `update` la encuentra
  - Agente: Sonnet/medium — función con nombres y mecanismos ya existentes
  - Estimación: 6 h
  - Depends on: T16
- [x] T19 — `install --provider` con modelos por rol y aviso de privacidad; plazo de la sonda del hook según el origen; script de latencia listo (REQ-031, REQ-033)
  - Files or modules: src/local_delegate/providers.py, src/local_delegate/cli.py, src/local_delegate/install.py, src/local_delegate/checks.py, src/local_delegate/resources/hooks/hook_common.py, scripts/measure_hook_latency.py, src/local_delegate/resources/i18n/es/install.json, src/local_delegate/resources/i18n/en/install.json, src/local_delegate/resources/i18n/es/cli.json, src/local_delegate/resources/i18n/en/cli.json, tests/test_install_provider.py, tests/test_hook_probe_timeout.py
  - Verification: tests nuevos (servidor simulado a 250 ms); `install --provider custom --dry-run` real
  - Decidido 2026-11-29 (opción 1): «Modelos por rol en cada proveedor de la nube»
  - Agente: Sonnet/medium — perfiles y plazos con criterio claro
  - Estimación: 6 h
  - Depends on: T15, T16, T18
- [x] T20 — Marca de instrucciones de delegación ajenas en el log banco de la medición de control y `version` en cada fila del log de uso (REQ-045, REQ-046, REQ-054)
  - Files or modules: src/local_delegate/hook_entry.py, src/local_delegate/attribution.py, src/local_delegate/server.py, scripts/control_measurement.py, scripts/measure_adoption.py, tests/test_foreign_instructions_flag.py, tests/test_usage_row_version.py
  - Verification: tests/test_foreign_instructions_flag.py (solo booleano, sin texto ni rutas); tests/test_usage_row_version.py (cada fila nueva del log de uso lleva `version`); `scripts/control_measurement.py --dry-run` sin gastar cuota y sin cambiar `~/.claude.json`
  - Agente: Sonnet/medium — campo nuevo y script con plan claro
  - Estimación: 5,5 h
  - Depends on: T17
- [x] T21 — Asistente `setup --detect` y camino todo local con descarga fijada y verificada (REQ-035)
  - Files or modules: src/local_delegate/setup.py, src/local_delegate/hardware.py, src/local_delegate/cli.py, src/local_delegate/llamaswap_config.py, src/local_delegate/resources/setup/profiles.json, src/local_delegate/resources/i18n/es/setup.json, src/local_delegate/resources/i18n/en/setup.json, tests/test_setup_local.py
  - Verification: tests/test_setup_local.py (detección simulada, hash erróneo que se rechaza, reanudación); `setup --detect` real en esta PC
  - Decidido 2026-11-29 (opción 1): «Tabla de perfiles por VRAM y fuentes de descarga»
  - Agente: Sonnet/medium — muchas piezas ya existen; el diseño lo fija la tabla decidida
  - Estimación: 10 h
  - Depends on: T18, T19
- [x] T22 — Hooks nuevos: aviso al terminar un subagente, sugerencia del hook de shell y medición de lo que escapa al bloqueo (REQ-022, REQ-023, REQ-024)
  - Files or modules: src/local_delegate/resources/hooks/subagent_stop.py, src/local_delegate/resources/hooks/suggest_delegate_shell.py, src/local_delegate/resources/claude-plugin/local-delegate/hooks/hooks.json, scripts/measure_read_escapes.py, tests/test_subagent_stop_notice.py, tests/test_shell_hook_dump_hint.py, tests/test_read_escape_measure.py
  - Verification: tests nuevos; prueba en Claude Code en T29 (el aviso llega al hilo principal); si el registro necesita `install.py`, se hace en T24
  - Decidido 2026-11-29 (opción 1): «Sugerencia del hook de shell» y «Bloqueo de lectura fuera de Claude Code»
  - Agente: Sonnet/medium — hooks con contrato conocido
  - Estimación: 6 h
  - Depends on: T10
- [x] T23 — Asistente `setup --serve` y `setup --join` (REQ-036)
  - Files or modules: src/local_delegate/setup.py, src/local_delegate/resources/setup/serve/, src/local_delegate/cli.py, docs/wiki/Remote-backend.md, tests/test_setup_serve.py
  - Verification: tests/test_setup_serve.py (generación de script, cloud-init y unidad; emparejamiento con servidor simulado; la clave `apiKeys` no sale en claro en el script, la unidad ni el cloud-init: va en un fichero `0600` o `EnvironmentFile` y nunca en la línea de comandos ni en `docker run -e`; `setup --join` guarda la clave con el almacén de T16); `shellcheck` del script generado si está instalado
  - Decidido 2026-11-29 (opción 1): «TLS del servidor propio: Caddy o Tailscale»
  - Agente: Sonnet/medium — plantillas y emparejamiento con criterio claro
  - Estimación: 9 h
  - Depends on: T16, T21
- [x] T24 — `install --agents`, `pinned_tools` por defecto, nombres retirados en `doctor` y registro del hook de subagente (REQ-019, REQ-025, REQ-026)
  - Files or modules: src/local_delegate/agents.py, src/local_delegate/install.py, src/local_delegate/checks.py, src/local_delegate/resources/claude-plugin/local-delegate/mod/pinned-tools.js, src/local_delegate/resources/claude-plugin/local-delegate/register.js, tests/test_agents.py, tests/test_mod_static.py, tests/test_doctor_retired_names.py
  - Verification: tests nuevos y tests/test_agents.py; `install --agents` real en un HOME simulado sin tocar agentes no elegidos
  - Decidido 2026-11-29 (opción 1): «`install --agents`», «`pinned_tools` por defecto» y «Nombres retirados en `doctor`»
  - Agente: Sonnet/medium — opciones acotadas una vez decididas
  - Estimación: 5 h
  - Depends on: T22, T25
- [x] T25 — Interruptor coherente y `local-delegate on|off` (REQ-027)
  - Files or modules: src/local_delegate/switch.py, src/local_delegate/read_switch.py, src/local_delegate/server.py, src/local_delegate/cli.py, src/local_delegate/resources/i18n/es/cli.json, src/local_delegate/resources/i18n/en/cli.json, src/local_delegate/install.py, src/local_delegate/resources/hooks/hook_common.py, src/local_delegate/resources/claude-plugin/local-delegate/mod/common.js, src/local_delegate/resources/claude-plugin/local-delegate/register.js, tests/test_switch.py
  - Verification: tests/test_switch.py; `off` y `on` reales en esta PC con Claude Code, Codex y opencode, comparando la config antes y después
  - Decidido 2026-11-29 (opción 1): «Forma del interruptor coherente»
  - Agente: Opus/medium — diseño entre cuatro clientes con riesgo medio-alto
  - Estimación: 8 h
  - Depends on: T19, T23
- [x] T26 — Turno común con tope de equidad, encendido por defecto y apagable en la config (REQ-028)
  - Files or modules: src/local_delegate/turn.py, src/local_delegate/web/turn_api.py, src/local_delegate/config.py, tests/test_turn_fairness.py
  - Verification: tests/test_turn_fairness.py (ninguna llamada pasa el tope de 2 adelantos seguidos y 30 s extra; adelanto con modelo cargado; con el ajuste apagado el reparto es el de la 0.56.0); tests del turno existentes intactos
  - Decidido 2026-11-29 (opción 1, encendido por defecto con tope y ajuste para apagarlo): «Turno común»
  - Agente: Opus/medium — cambia el reparto del backend compartido
  - Estimación: 9 h
  - Depends on: none
- [x] T27 — Puente de Claude Desktop en macOS preparado (REQ-038)
  - Files or modules: src/local_delegate/desktop_config.py, tests/test_desktop_config.py
  - Verification: tests/test_desktop_config.py con HOME simulado de macOS
  - Agente: Sonnet/medium — ruta por SO y lectura del Llavero ya existente
  - Estimación: 3 h
  - Depends on: T16
- [x] T28 — Guía de la wiki «local, API o GPU alquilada», método de la batería y páginas de las funciones nuevas (REQ-037, REQ-005)
  - Files or modules: docs/wiki/Cloud-or-local.md, docs/wiki/Integration-install.md, docs/wiki/Tools.md, docs/wiki/_Sidebar.md
  - Verification: revisión; `scripts/sync_wiki.py --check` si existe; los comandos citados existen en `local-delegate --help`
  - Agente: Haiku/medium — documentación con material ya investigado
  - Estimación: 4 h
  - Depends on: T19, T21, T23
- [x] T29 — Prueba en vivo completa contra el backend real con la rama instalada en el daemon (REQ-005, REQ-006, REQ-009, REQ-010)
  - Files or modules: .sdd/changes/puesta-al-dia-board-2026-11/verification.md, .sdd/changes/puesta-al-dia-board-2026-11/evidence/
  - Verification: `bash ~/.claude/scripts/pesado.sh uv tool install --force .` desde la rama, un solo reinicio del daemon, `test-window start --label puesta-al-dia`; casos de cada issue, `--repeat 3` en es y en, 12 logs grandes, CHANGELOG real con `max_words` 40/150/600, rol long de 48 000 caracteres, #737 con Inkling (repite lo de T42), batería en vivo (tabla antes/después), `codex exec` de T14, `service` de T18, aviso de T22, turno común (T26), panel por la tailnet; `test-window stop`; lo que falle vuelve a su tarea y se repite hasta pasar
  - Agente: sesión principal (Opus/medium) — recurso único y verificación final de la causa común
  - Estimación: 4 h
  - Depends on: T1-T28, T30, T42-T46
- [x] T30 — Check de CI de documentación bilingüe y regla de release (REQ-039)
  - Files or modules: scripts/check_bilingual_docs.py, .github/workflows/ci.yml, scripts/release.py, tests/test_check_bilingual_docs.py
  - Verification: tests/test_check_bilingual_docs.py; el check falla si cambia una sola versión de una página; el job nuevo de `ci.yml` no cambia los checks exigidos del ruleset ni pasa a exigido sin quererlo (se compara `gh api repos/ZahiriNatZuke/local-delegate/rulesets` antes y después)
  - Agente: Sonnet/medium — script pequeño con CI
  - Estimación: 2,5 h
  - Depends on: T2
- [x] T31 — Metadatos del plugin para los marketplaces y borradores de Cline, Sponsors, Polar, servicios y lanzamiento (REQ-041, REQ-042, REQ-043, REQ-044)
  - Files or modules: .claude-plugin/marketplace.json, src/local_delegate/resources/claude-plugin/.claude-plugin/marketplace.json, docs/launch/, tests/test_plugin_manifest.py
  - Verification: tests/test_plugin_manifest.py; ningún correo ni dato personal en `docs/launch/`; `docs/launch/` y `docs/assets/` fuera del sdist y de la rueda (`bash ~/.claude/scripts/pesado.sh uv build`)
  - Decidido 2026-11-29 (opción 1): «Precios de la página de servicios y del plan de Polar»
  - Los envíos por GitHub (PR a listas awesome, alta en el marketplace de Cline y en el de plugins de Claude Code, `FUNDING.yml`) los hace la sesión principal en T82 tras publicar; aquí solo quedan los textos y metadatos listos
  - Agente: Haiku/medium — textos y metadatos
  - Estimación: 3 h
  - Depends on: T29
- [x] T32 — README y sitio: frase de la propuesta, GIF de 30 s grabado en local y cifras con su método (REQ-040)
  - Files or modules: README.md, site/index.html, docs/assets/demo.gif, scripts/record_demo.py
  - Verification: revisión; el GIF se graba en local (Playwright sobre el panel, sin servicios de pago); `docs/assets/demo.gif` fuera del sdist y de la rueda
  - Decidido 2026-11-29 (opción 1): «Frase de la propuesta»
  - Agente: Sonnet/medium — necesita grabar con Playwright además de redactar
  - Estimación: 4 h
  - Depends on: T29
- [x] T33 — Wiki entera en inglés con selector de idioma (REQ-039)
  - Files or modules: docs/wiki/
  - Verification: `scripts/check_bilingual_docs.py` en verde; revisión de tono en una muestra de páginas
  - Decidido 2026-11-29 (opción 1): «Idioma principal del README»
  - Agente: Haiku/medium — traducción mecánica, con `local_translate` por fichero
  - Estimación: 12 h
  - Depends on: T28, T30
- [x] T34 — README en los dos idiomas con selector (REQ-039)
  - Files or modules: README.md, README.es.md
  - Verification: `scripts/check_bilingual_docs.py` en verde; PyPI muestra el idioma decidido (`readme` de `pyproject.toml`)
  - Decidido 2026-11-29 (opción 1): «Idioma principal del README»
  - Agente: Haiku/medium — traducción
  - Estimación: 2 h
  - Depends on: T32, T33
- [x] T35 — Regularizar el SDD suelto `text-tools-common-cause` (REQ-049)
  - Files or modules: .sdd/reference/text-tools-common-cause/
  - Verification: `personal-harness sdd list` sin carpetas sueltas; las 11 citas siguen llevando a un fichero que existe
  - Agente: Haiku/low — mecánico
  - Estimación: 1 h
  - Depends on: none
- [x] T36 — CHANGELOG, subida a 0.57.0 con `bump_version.py` y versión en README y `docs/wiki/` (REQ-050, REQ-051)
  - Files or modules: CHANGELOG.md, pyproject.toml, server.json, README.md, docs/wiki/
  - Verification: `grep 0.56` sin restos donde debía cambiar; `scripts/check_local.py` en verde; huellas y capturas regeneradas; va después de la revisión final y de la repetición en vivo, así que la subida de versión es lo último que cambia
  - Agente: Haiku/medium — mecánico, con la lista de commits del PR
  - Estimación: 2 h
  - Depends on: T30-T35, T37, T47, T48
- [x] T37 — Revisión final adversarial y de seguridad del diff completo, antes del CHANGELOG (REQ-050, REQ-053)
  - Files or modules: .sdd/changes/puesta-al-dia-board-2026-11/review.md
  - Verification: tras sus arreglos, el workflow `typecheck` sobre ellos y su recuento comparado con la línea base de T70; nivel `deep`: dos jueces de resultado (de solo lectura, como mucho dos agentes a la vez) para la vista global y lo que cruza bloques, y un revisor de seguridad (credenciales, `Origin`, token del panel, clave hacia backends que no son llama-swap y `apiKeys` de `setup --serve`, tope de `path`, la caché de rutas protegidas de T52, el prefiltro del mod de T55, los trabajos y las citas con `path` de T65 y T67 y el hook que añade pasos al `prompt` del subagente de T76); los bloques ya se revisaron en T43-T46; cada hallazgo confirmado vuelve a su tarea como commit de arreglo y T47 repite lo que tocó
  - Agente: Opus/medium — revisión adversarial y seguridad
  - Estimación: 5 h
  - Depends on: T29, T31-T35, T43-T46, T48, T49-T81, T83
- [x] T38 — PR listo: CI entero en verde (también `gh pr checks`), hilos resueltos y mezcla (REQ-050)
  - Files or modules: none
  - Verification: `gh pr checks` sin rojos ni pendientes; sin `update-branch --rebase`; mezcla con commits firmados
  - Agente: sesión principal (Opus/medium) — decisión de mezclar
  - Estimación: 2 h
  - Depends on: T36
- [x] T39 — Release 0.57.0, comprobación de `main`, Socket y entorno local en la 0.57.0 (REQ-050, REQ-051)
  - Files or modules: none
  - Verification: `bash ~/.claude/scripts/pesado.sh uv run python scripts/release.py` (incluye el build); `scripts/check_main.py` en verde; depscore de `local-delegate-mcp` frente a la 0.56.0; `local-delegate --version` da 0.57.0 tras parar el daemon y `bash ~/.claude/scripts/pesado.sh uv tool install --force --no-cache`
  - Agente: sesión principal (Opus/medium) — publicación
  - Estimación: 2 h
  - Depends on: T38
- [x] T40 — Project 3 e issues: tarjetas resueltas a «Hecho» (también las de deuda ya arregladas y la del clasificador) e issues #733–#739 cerrados (REQ-048, REQ-059, REQ-079, REQ-090)
  - Files or modules: .sdd/changes/puesta-al-dia-board-2026-11/evidence/backlog-deuda-arregladas.md
  - Verification: `gh issue list --state open` sin #733–#739; en el Project 3 no queda en «Por hacer» ninguna tarjeta resuelta; las tres de deuda ya arregladas («El panel no separa las delegaciones…», «El job lint se cancela instalando el navegador…», «Jobs de macOS que arrancan sin ejecutar ningún paso…») y la del clasificador pasan a «Hecho» con su evidencia (fichero:línea y un test o corrida) en `evidence/backlog-deuda-arregladas.md`, tomada de la sección 1 de `evidence/backlog-deuda.md`; cada tarjeta de deuda y de funciones resuelta cita su commit; «Encender y apagar la GPU alquilada» y las 12 de enterprise y cobro siguen en «Backlog»
  - Agente: sesión principal (Opus/medium) — mecánico con `gh`
  - Estimación: 2 h
  - Depends on: T39
- [x] T41 — Lista «Para Yohan» con pasos concretos (REQ-052, REQ-077)
  - Files or modules: .sdd/changes/puesta-al-dia-board-2026-11/evidence/para-yohan.md
  - Verification: revisión; cada punto dice qué hacer, dónde y qué desbloquea; la lista lleva SOLO: alta de GitHub Sponsors y de Polar (datos bancarios, fiscales e identidad), publicar los posts de Show HN y Reddit y cuándo publicarlos (textos listos en `docs/launch/`), clave y saldo de OpenRouter, servidor con GPU, gasto de cuota en mediciones y piloto de citas, y pruebas en la Mac (incorpora `para-yohan-mac.md` de T61 y las entradas de T81); los envíos por GitHub no figuran porque los hace T82
  - Agente: sesión principal (Opus/medium) — recopilación
  - Estimación: 2 h
  - Depends on: T39, T82
- [x] T42 — Punto de control en vivo tras la ola 6: batería en vivo, casos ya hechos de #733–#739, #737 con Inkling y rol long de 48 000 caracteres (REQ-005, REQ-006, REQ-009, REQ-010)
  - Files or modules: .sdd/changes/puesta-al-dia-board-2026-11/verification.md, .sdd/changes/puesta-al-dia-board-2026-11/evidence/
  - Verification: rama local de integración instalada con `bash ~/.claude/scripts/pesado.sh uv tool install --force .`, un solo reinicio del daemon y `test-window start --label puesta-al-dia-ola6`; batería en vivo con tabla antes/después; casos de #733, #735, #736, #738 y #739 y de #734 (T12); #737 con Inkling (¿se repite el 500? sí o no, con la llamada exacta); rol long con ~48 000 caracteres densos (¿pasa?); `test-window stop`. Lo que falle vuelve a su tarea y se arregla antes de la ola 8; el resultado de #737 y del rol long decide las ramas (a), (b) y (c) de T13
  - Agente: sesión principal (Opus/medium) — recurso único (daemon y backend)
  - Estimación: 3 h
  - Depends on: T1, T3, T5, T7, T9, T11, T12
- [x] T43 — Revisión de resultado del bloque «tools de texto» (T1, T3, T5, T7, T9, T11 y T42) (REQ-001 a REQ-005, REQ-010, REQ-064)
  - Files or modules: .sdd/changes/puesta-al-dia-board-2026-11/evidence/review-bloque-texto.md
  - Verification: un juez `standard` de solo lectura contra los requisitos y la evidencia de T42; sin hallazgos bloqueantes abiertos; cada hallazgo confirmado vuelve a su tarea como commit de arreglo antes de seguir
  - Agente: Opus/medium — revisor de solo lectura (`personal-sdd-result-reviewer`)
  - Estimación: 3 h
  - Depends on: T42
- [x] T44 — Revisión de resultado del bloque «defectos» (T2, T4, T6, T8, T10, T11, T12, T13 y T14) (REQ-006 a REQ-021)
  - Files or modules: .sdd/changes/puesta-al-dia-board-2026-11/evidence/review-bloque-defectos.md
  - Verification: un juez `standard` de solo lectura; con atención a `Origin`, token del panel, tope de `path` y la copia de hooks; sin hallazgos bloqueantes abiertos; lo confirmado vuelve a su tarea
  - Agente: Opus/medium — revisor de solo lectura (`personal-sdd-result-reviewer`)
  - Estimación: 3 h
  - Depends on: T13, T14
- [x] T45 — Revisión de resultado del bloque «nube y setup» (T15 a T21, T23 y T27) (REQ-029 a REQ-036, REQ-038)
  - Files or modules: .sdd/changes/puesta-al-dia-board-2026-11/evidence/review-bloque-nube.md
  - Verification: un juez `standard` de solo lectura; con atención a credenciales, la clave hacia backends que no son llama-swap y `apiKeys`; sin hallazgos bloqueantes abiertos; lo confirmado vuelve a su tarea
  - Agente: Opus/medium — revisor de solo lectura (`personal-sdd-result-reviewer`)
  - Estimación: 3 h
  - Depends on: T19, T20, T21, T23, T27
- [x] T46 — Revisión de resultado del bloque «producto» (T22, T24, T25 y T26) (REQ-019, REQ-022 a REQ-028)
  - Files or modules: .sdd/changes/puesta-al-dia-board-2026-11/evidence/review-bloque-producto.md
  - Verification: un juez `standard` de solo lectura; con atención al interruptor en los cuatro clientes y al tope del turno común; sin hallazgos bloqueantes abiertos; lo confirmado vuelve a su tarea
  - Agente: Opus/medium — revisor de solo lectura (`personal-sdd-result-reviewer`)
  - Estimación: 3 h
  - Depends on: T24, T25, T26
- [x] T47 — Repetición de la prueba en vivo tras los arreglos de la revisión final (REQ-010)
  - Files or modules: .sdd/changes/puesta-al-dia-board-2026-11/verification.md, .sdd/changes/puesta-al-dia-board-2026-11/evidence/
  - Verification: con la rama ya con los arreglos de T37, `bash ~/.claude/scripts/pesado.sh uv tool install --force .`, un solo reinicio del daemon y `test-window start --label puesta-al-dia-final`; se repiten los casos de T29 que toquen lo cambiado y lo que cambiaron T49 a T61, T70 y T83 (un caso por cada uno: GPU en panel y `doctor` para T51, aviso de config en `local_status` para T53, `doctor > fichero` para T83) y, siempre, un caso por tool (también `local_job` y las citas), uno por rol y el panel; además una llamada del mod con `caller_kind: "mod"` en la fila del log, la telemetría de hooks escribiendo `telemetry-AAAAMM.jsonl` con el hook instalado y una lectura grande por el mod con `hook-failures.jsonl` sin pérdidas; `test-window stop`; lo que falle vuelve a su tarea y se repite hasta pasar
  - Agente: sesión principal (Opus/medium) — recurso único (daemon y backend)
  - Estimación: 2 h
  - Depends on: T37
- [x] T48 — Filtro por versión en el corte P-4 y comprobación de que cada fila lleva la versión (REQ-047, REQ-054)
  - Files or modules: scripts/measure_cooldown.py, tests/test_measure_cooldown_version.py, .sdd/changes/puesta-al-dia-board-2026-11/evidence/p4-corte.md
  - Verification: tests/test_measure_cooldown_version.py (una fila del log de uso y una de `cooldown-events.jsonl` escritas por el código real llevan `version`; el filtro deja fuera las de versión 0.57.0 o mayor y cuenta las anteriores y las sin versión); `uv run python scripts/measure_cooldown.py --help` muestra la opción nueva; `cooldown-events.jsonl` con filas recientes de la versión instalada; el comando del corte del 2026-12-14 (con el filtro `< 0.57.0` y la ventana `--exclude` del tramo en que la rama corrió como 0.56.0) queda escrito en `evidence/p4-corte.md`
  - Agente: Sonnet/medium — script pequeño con test
  - Estimación: 3 h
  - Depends on: T4, T20
- [x] T49 — Tres tests intermitentes: reloj del fake de llama-swap, estado compartido del test de instalación sobre una 0.34.0 y respuestas del puente (REQ-055, REQ-056, REQ-057)
  - Files or modules: tests/test_fake_llamaswap.py, tests/fake_llamaswap.py, tests/test_install.py, tests/test_desktop_bridge.py, src/local_delegate/desktop_bridge.py (solo si la causa está en el puente)
  - Verification: cada test falla antes con el defecto reproducido o se documenta «no reproducido»; `pesado.sh uv run pytest tests/test_fake_llamaswap.py tests/test_install.py tests/test_desktop_bridge.py -n 2` 20 veces seguidas en verde; caso negativo del fake que descarga antes de tiempo
  - Agente: Sonnet/medium — causa por medir primero; tres tests sin relación entre sí
  - Estimación: 5 h
  - Depends on: T6, T8
- [x] T50 — `pwsh` que muere al arrancar en `test-lang-es`: reintento solo de la caída de arranque y `LANG=C.UTF-8` en el subproceso (REQ-058)
  - Files or modules: tests/test_completion_powershell.py, .github/workflows/ci.yml (solo si hace falta mover el módulo a `real_io`)
  - Verification: tests con un `pwsh` simulado; `scripts/ci_gate.py` y `tests/test_ci_gate.py` intactos; el cambio de `ci.yml` pasa `tests/test_ci_gate.py`
  - Agente: Sonnet/medium — acotado, con la hipótesis ya escrita en la tarjeta
  - Estimación: 2,5 h
  - Depends on: T30
- [x] T51 — Programas del sistema lanzados con ruta absoluta (REQ-060)
  - Files or modules: src/local_delegate/autostart.py, src/local_delegate/server.py, src/local_delegate/web/sysinfo.py, src/local_delegate/benchmark.py, src/local_delegate/install.py, src/local_delegate/claude_plugin.py, src/local_delegate/update.py, tests/test_no_bare_executables.py
  - Verification: tests/test_no_bare_executables.py (recorre el código); tests de `update`, `install`, `sysinfo` y `benchmark` intactos; en Windows `doctor` y el panel siguen viendo la GPU
  - Agente: Sonnet/medium — cambio repetido en muchos sitios con una función que ya existe
  - Estimación: 6 h
  - Depends on: T17, T20, T25
- [x] T52 — Caché con caducidad corta de las bases resueltas de `path_rules` (REQ-061)
  - Files or modules: src/local_delegate/resources/hooks/path_rules.py, src/local_delegate/path_guard.py, tests/test_path_rules_cache.py
  - Verification: tests/test_path_rules_cache.py; los tests de reglas de rutas existentes intactos; micro-medida antes y después (objetivo menor de 1 ms) anotada en verification.md; la revisión T37 de seguridad mira la caducidad
  - Agente: Sonnet/medium — pieza pequeña pero de seguridad: el caché nunca puede dejar pasar una ruta protegida
  - Estimación: 3 h
  - Depends on: T10
- [x] T53 — `doctor` y `local_status` avisan de host fuera de loopback sin token y de números mal escritos; el arranque de desarrollo del panel exige token fuera de loopback (REQ-062, REQ-063)
  - Files or modules: src/local_delegate/config.py, src/local_delegate/checks.py, src/local_delegate/server.py (solo `local_status`), src/local_delegate/web/metrics.py (solo el bloque `__main__`), src/local_delegate/resources/i18n/es/doctor.json, src/local_delegate/resources/i18n/en/doctor.json, src/local_delegate/resources/i18n/es/mcp.json, src/local_delegate/resources/i18n/en/mcp.json, tests/test_config_warnings.py
  - Verification: tests/test_config_warnings.py; `tests/test_env_empty*.py` (variables vacías) intactos; `doctor` real en esta PC sin avisos nuevos con la config actual
  - Agente: Sonnet/medium — defecto localizado con causa y ficheros
  - Estimación: 6 h
  - Depends on: T8, T16, T17
- [x] T54 — Fusionada en T7 (el aviso de foco de `local_summarize` con subtítulos hijos, REQ-064, se resuelve en la misma capa de foco del grupo C; no se hace tarea aparte)
  - Depends on: T7
- [x] T55 — Mod: `readRecordLost` sin reescribir el fichero y prefiltro que ignora heredocs y textos entrecomillados (REQ-065, REQ-066)
  - Files or modules: src/local_delegate/resources/claude-plugin/local-delegate/mod/read.js, src/local_delegate/hook_entry.py, src/local_delegate/resources/hooks/read_classifier.py, src/local_delegate/web/metrics.py (solo el endpoint nuevo), tests/test_mod_record_lost.py, tests/test_read_prefilter_heredoc.py, tests/test_mod_static.py
  - Verification: los dos tests nuevos; `python scripts/build_mod.py` y `tests/test_mod_static.py` en verde; corpus de clasificación sin pérdidas; el mod real se prueba en T47 (diálogo de lectura grande)
  - Agente: Sonnet/medium — mod con plan claro y paridad Python/JS que ya tiene corpus
  - Estimación: 7 h
  - Depends on: T10, T24, T25
- [x] T56 — `caller_kind: "mod"` en la fila del log de uso con una sola función para el hilo (REQ-067)
  - Files or modules: src/local_delegate/attribution.py, src/local_delegate/hook_entry.py, src/local_delegate/cost.py, src/local_delegate/valuation.py, src/local_delegate/recompute.py, src/local_delegate/web/metrics.py, scripts/measure_plugin_adoption.py, tests/test_caller_kind_mod.py
  - Verification: tests/test_caller_kind_mod.py (log sintético mixto: mismas columnas y mismos precios que con el prefijo); tests de `test_codex_attribution.py`, valoración y coste intactos; la fila nueva se ve en T47
  - Agente: Opus/medium — un valor nuevo en un campo que leen seis sitios y que puede cambiar precios sin avisar
  - Estimación: 5 h
  - Depends on: T20, T26
- [x] T57 — Telemetría de hooks por meses: escritor, lectores y compatibilidad con el fichero único (REQ-068, REQ-069)
  - Files or modules: src/local_delegate/resources/hooks/hook_common.py, src/local_delegate/config.py, src/local_delegate/checks.py, src/local_delegate/web/metrics.py, scripts/measure_adoption.py, scripts/measure_hook_latency.py, tests/test_hook_telemetry_rotation.py
  - Verification: tests/test_hook_telemetry_rotation.py (un mes fuera del intervalo no se abre); tests de telemetría y del panel de hooks intactos; el hook instalado se prueba en T47 (regla: hooks se prueban INSTALADOS)
  - Agente: Sonnet/medium — escritor stdlib y cuatro lectores con plan claro
  - Estimación: 7 h
  - Depends on: T19, T22, T56, T60
- [x] T58 — `doctor` de la Mac: clientes de prueba aparte, sello viejo, restos con nombres antiguos y credencial en dos servicios; log del LaunchAgent en `~/Library/Logs` (REQ-070, REQ-071, REQ-072, REQ-073)
  - Files or modules: src/local_delegate/checks.py, src/local_delegate/install_state.py, src/local_delegate/legacy_names.py, src/local_delegate/keychain.py, src/local_delegate/clients.py, src/local_delegate/cli.py, src/local_delegate/resources/i18n/es/doctor.json, src/local_delegate/resources/i18n/en/doctor.json, tests/test_doctor_mac_audit.py
  - Verification: tests/test_doctor_mac_audit.py con Llavero y `runner` simulados y con la forma real del fichero `clients.jsonl` pedida a Yohan antes de darlo por bueno (regla de #511); `doctor` real en esta PC sin falsos avisos; en la Mac, «Para Yohan»
  - Agente: Opus/medium — varios sondeos de `doctor` con datos reales de la Mac que no se pueden reproducir aquí
  - Estimación: 9 h
  - Depends on: T6, T16, T18, T24, T53, T59
- [x] T59 — Ventana de prueba automática: clientes de prueba conocidos y llamadas de autodiagnóstico del CLI (REQ-074, REQ-075)
  - Files or modules: src/local_delegate/attribution.py, src/local_delegate/clients.py, src/local_delegate/cli.py, src/local_delegate/benchmark.py, tests/test_auto_test_window.py
  - Verification: tests/test_auto_test_window.py; `tests/test_test_windows*.py` y los de atribución intactos; log temporal (`LOCAL_DELEGATE_LOG`), nunca el real
  - Agente: Sonnet/medium — regla única que ya existe (`test_reason`) y una constante nueva
  - Estimación: 5 h
  - Depends on: T14, T56
- [x] T60 — Catálogo es/en de los textos de `scripts/measure_adoption.py` (REQ-076)
  - Files or modules: scripts/measure_adoption.py, src/local_delegate/resources/i18n/es/cli.json, src/local_delegate/resources/i18n/en/cli.json (espacio `cli.script.measure_adoption.*` que ya existe; ningún catálogo nuevo en `src/`), tests/test_measure_adoption_i18n.py
  - Verification: el catálogo incluye también los textos de la tabla de ofrecidas, aceptadas y rechazadas de T69; tests/test_measure_adoption_i18n.py (salida en español idéntica a la corrida anterior); `tests/test_script_i18n.py` intacto; el script lee con `local_delegate.i18n.t`
  - Agente: Haiku/medium — traducción y paso mecánico de literales a claves
  - Estimación: 3 h
  - Depends on: T20, T69
- [x] T61 — Lista de la Mac «Para Yohan»: diez arreglos locales y pruebas reales de REQ-070 a REQ-073 (REQ-077)
  - Files or modules: .sdd/changes/puesta-al-dia-board-2026-11/evidence/para-yohan-mac.md
  - Verification: review: cada paso es un comando o una acción concreta, sin secretos ni rutas privadas, y cita la tarjeta por su título
  - Agente: Haiku/medium — redacción de pasos con la tarjeta delante
  - Estimación: 2 h
  - Depends on: T58
- [x] T62 — Revisión de resultado del bloque «deuda del Backlog» (T49 a T61) (REQ-078)
  - Files or modules: .sdd/changes/puesta-al-dia-board-2026-11/review.md (solo lectura del código)
  - Verification: revisor `standard` de solo lectura: cada REQ-055 a REQ-079 con su evidencia (REQ-059 y REQ-079 los cierra T40); los hallazgos confirmados vuelven a su tarea como commit antes de T37
  - Agente: Opus/medium — revisión adversarial de seguridad (T52, T55) y de efectos laterales (T56)
  - Estimación: 3 h
  - Depends on: T49, T50, T51, T52, T53, T55, T56, T57, T58, T59, T60, T61, T70
- [x] T63 — Inventario de la superficie de Desktop y vista de dashboard del mod allí, o límite escrito (REQ-080, REQ-081)
  - Files or modules: evidence/desktop-mod-surfaces.md, src/local_delegate/resources/claude-plugin/local-delegate/mod/desktop-panel.js, mod/desktop-panel.test.ts, register.js, mod/i18n/es.json, mod/i18n/en.json
  - Verification: tests del mod; capturas en claro y oscuro de Desktop en T78
  - Decidido 2026-11-29 (opción 1): «Contenido del panel de Desktop»
  - Agente: Sonnet/medium — implementación de UI con un inventario previo
  - Estimación: 8 h
  - Depends on: T25
- [x] T64 — Laboratorio del verificador con modelo de decisión abierto (REQ-082)
  - Files or modules: scripts/verifier_lab.py, benchmarks/verificador-2026-11/, tests/test_verifier_lab.py
  - Verification: tests/test_verifier_lab.py sin backend; corrida real en T78
  - Agente: Sonnet/medium — laboratorio con criterio fijado antes
  - Estimación: 6 h
  - Depends on: T1
- [x] T65 — Citas con su línea en summarize y extract, por programa (REQ-083, REQ-084)
  - Files or modules: src/local_delegate/citations.py, src/local_delegate/server.py, src/local_delegate/resources/i18n/es/mcp.json, src/local_delegate/resources/i18n/en/mcp.json, tests/test_citations.py
  - Verification: tests/test_citations.py; batería de fidelidad sin peores cifras; tests de `grounding` intactos
  - Decidido 2026-11-29 (opción 1): «Citas por defecto»
  - Agente: Sonnet/medium — reutiliza `grounding` y `locate`
  - Estimación: 6 h
  - Depends on: T3, T7, T9
- [x] T66 — Variante «con citas» del piloto de adopción, preparada sin gastar (REQ-085)
  - Files or modules: scripts/adoption_experiment.py, tests/test_adoption_experiment.py
  - Verification: `--dry-run` con el coste estimado; la corrida va a T81
  - Agente: Sonnet/low — cambio acotado en un script
  - Estimación: 2 h
  - Depends on: T65
- [x] T67 — Trabajos en segundo plano para las tools de lectura (REQ-086, REQ-087)
  - Files or modules: src/local_delegate/jobs.py, src/local_delegate/server.py, src/local_delegate/cost.py, src/local_delegate/valuation.py, src/local_delegate/web/metrics.py, src/local_delegate/codex_plugin.py, src/local_delegate/resources/i18n/es/mcp.json, src/local_delegate/resources/i18n/en/mcp.json, src/local_delegate/resources/i18n/es/tools.json, src/local_delegate/resources/i18n/en/tools.json, src/local_delegate/resources/i18n/es/panel.json, src/local_delegate/resources/i18n/en/panel.json, src/local_delegate/resources/i18n/es/doctor.json, src/local_delegate/resources/i18n/en/doctor.json, src/local_delegate/resources/skills/local-delegation/SKILL.md, src/local_delegate/resources/skills/local-delegation/SKILL.en.md, src/local_delegate/resources/claude-plugin/local-delegate/mod/read.js, src/local_delegate/resources/claude-plugin/local-delegate/mod/i18n/es.json, src/local_delegate/resources/claude-plugin/local-delegate/mod/i18n/en.json, src/local_delegate/resources/claude-plugin/local-delegate/register.js, tests/test_jobs.py
  - Verification: tests/test_jobs.py (espera corta, caducidad, cancelar, una fila por trabajo); un test que cuente por programa todas las superficies que listan tools (`tests/test_smoke.py` ata la tabla de `SKILL.md` a `list_tools()`)
  - Decidido 2026-11-29 (opción 1): «Forma de los trabajos»
  - Agente: Opus/medium — concurrencia y contabilidad en varias superficies
  - Estimación: 10 h
  - Depends on: T11, T15, T26
- [x] T68 — Transcript JSONL condensado por programa en summarize y laboratorio crudo frente a condensado (REQ-088, REQ-089)
  - Files or modules: src/local_delegate/transcript_digest.py, src/local_delegate/server.py, scripts/transcript_lab.py, tests/test_transcript_digest.py
  - Verification: tests/test_transcript_digest.py con transcripts sintéticos de Claude Code y Codex; laboratorio en T78
  - Decidido 2026-11-29 (opción 1): «Transcript: cómo se activa»
  - Agente: Sonnet/medium — lector de una forma conocida
  - Estimación: 6 h
  - Depends on: T5, T75
- [x] T69 — Tabla de ofrecidas, aceptadas y rechazadas por vía, (REQ-091)
  - Files or modules: scripts/measure_adoption.py, tests/test_measure_adoption.py
  - Verification: tests/test_measure_adoption.py con eventos sintéticos de cada vía
  - Decidido 2026-11-29 (opción 1): «Clasificador»
  - Agente: Sonnet/low — medición sobre datos que ya existen
  - Estimación: 3 h
  - Depends on: T20
- [x] T70 — Pasada de basedpyright por `uvx`, arreglos de lo que salga y workflow aparte que solo informa (REQ-092)
  - Files or modules: evidence/typecheck-once.md, pyproject.toml (solo la sección de configuración de la herramienta), .github/workflows/typecheck.yml (nuevo; `on: pull_request`, `permissions: contents: read`, `uvx basedpyright@1.40.2`; escribe el recuento en `$GITHUB_STEP_SUMMARY`, lo compara con la línea base de `evidence/typecheck-once.md` y siempre sale con 0), src/local_delegate/ (arreglos de tipos sin cambiar el comportamiento), tests/ (solo anotaciones)
  - Verification: `bash ~/.claude/scripts/pesado.sh uvx basedpyright@1.40.2 src/` con recuento y versión en la evidencia y sin errores sin justificar; la suite completa sigue igual (`-n 2`); `tests/test_ci_gate.py` y `scripts/ci_gate.py` intactos (el workflow no está en `ci.yml` ni en `EXPECTED_JOBS` ni en el ruleset, se comprueba con `gh api` del ruleset); `gh pr checks` muestra `typecheck` en verde aunque haya diferencias
  - Decidido 2026-11-29 (opción 1 con cambio): «Comprobador de tipos»
  - Agente: Sonnet/medium — correr la herramienta, clasificar su salida (con `local_lint_summary`) y arreglar; va sola entre las tareas de código porque toca muchos ficheros de `src/`
  - Estimación: 8 h
  - Depends on: T30, T49 a T60, T63 a T69, T71 a T79, T83
- [x] T71 — Evaluación a ciegas de commits Inkling frente al 26B con umbral previo (REQ-093)
  - Files or modules: benchmarks/commits-2026-11/, scripts/pair_sheet.py (solo si hace falta un modo nuevo), tests/test_pair_sheet.py
  - Verification: criterio escrito antes; hoja ciega; corridas reales en T78; veredicto
  - Decidido 2026-11-29 (opción 1): «Commits: qué se evalúa»
  - Agente: Sonnet/medium — preparar corpus y hoja; las corridas las hace la sesión principal
  - Estimación: 5 h
  - Depends on: T13
- [x] T72 — Script de la prueba de concepto con GPU alquilada, sin gastar (REQ-094)
  - Files or modules: scripts/remote_gpu_poc.py, tests/test_remote_gpu_poc.py
  - Verification: tests/test_remote_gpu_poc.py contra un servidor simulado; pasos en T81
  - Agente: Sonnet/medium — script de medición con plan claro
  - Estimación: 4 h
  - Depends on: T23
- [x] T73 — Prefiltro estructural de JSON y YAML de bloque en `local_extract` (REQ-095, REQ-096)
  - Files or modules: src/local_delegate/structured_prefilter.py, src/local_delegate/server.py, src/local_delegate/resources/i18n/es/mcp.json, src/local_delegate/resources/i18n/en/mcp.json, tests/test_structured_prefilter.py
  - Verification: tests/test_structured_prefilter.py; prueba en vivo con el caso de #473 en T78
  - Decidido 2026-11-29 (opción 1): «Prefiltro: cómo se emparejan campos y claves»
  - Agente: Opus/medium — criterio de coincidencia con pruebas
  - Estimación: 8 h
  - Depends on: T9, T65
- [x] T74 — Medir las llamadas idénticas solapadas en el log real (REQ-097)
  - Files or modules: scripts/measure_mergeable.py, tests/test_measure_mergeable.py (renombrado: el detector de nombres no admite «coalescible»)
  - Verification: tests/test_measure_coalescible.py; cifra real anotada en verification.md
  - Agente: Sonnet/low — script de conteo
  - Estimación: 2 h
  - Depends on: none
- [x] T75 — Unir delegaciones idénticas en vuelo, según la medición (REQ-098)
  - Files or modules: src/local_delegate/coalesce.py, src/local_delegate/server.py, src/local_delegate/attribution.py, tests/test_coalesce.py
  - Verification: tests/test_coalesce.py (cancelación con otro esperando, fallo a todos, sin doble ahorro); si la decisión lo cierra sin construir, evidencia de T74
  - Decidido 2026-11-29 (opción 1): «Coalescencia»
  - Agente: Opus/medium — futuro compartido y cancelación
  - Estimación: 8 h
  - Depends on: T74, T67
- [x] T76 — Empujón al subagente por `PreToolUse` sobre `Agent`, apagable y marcado en el log (REQ-099, REQ-100)
  - Files or modules: src/local_delegate/resources/hooks/subagent_nudge.py, src/local_delegate/resources/claude-plugin/local-delegate/hooks/hooks.json, src/local_delegate/install.py, src/local_delegate/resources/hooks/hook_common.py, src/local_delegate/attribution.py, src/local_delegate/config.py, scripts/measure_adoption.py, tests/test_subagent_nudge.py
  - Verification: tests/test_subagent_nudge.py; comprobar `updatedInput` en la versión instalada; sesión real en T78
  - Decidido 2026-11-29 (opción 1): «Empujón al subagente»
  - Agente: Sonnet/medium — hook nuevo sobre la mecánica existente
  - Estimación: 6 h
  - Depends on: T22, T24, T69
- [x] T77 — Laboratorio de modelos nuevos por rol (REQ-101)
  - Files or modules: benchmarks/modelos-2026-11/, scripts/ (solo configuración de candidatos)
  - Verification: veredicto con datos; las descargas y corridas las hace la sesión principal en T78
  - Agente: Sonnet/medium — preparar candidatos, corpus y criterio
  - Estimación: 5 h
  - Depends on: T13
- [x] T78 — Prueba en vivo de las funciones del Backlog con el daemon y `test-window` (REQ-081, REQ-082, REQ-089, REQ-093, REQ-095, REQ-099, REQ-101)
  - Files or modules: verification.md, evidence/
  - Verification: cada llamada real con su resultado; descargas de modelos con la máquina tranquila
  - Agente: sesión principal (daemon y backend, recurso único)
  - Estimación: 6 h
  - Depends on: T63 a T69, T71 a T77
- [x] T79 — Revisión de resultado del bloque «funciones del Backlog» (REQ-080 a REQ-101, salvo REQ-092, que revisa T62 junto con la deuda)
  - Files or modules: ninguno (solo lectura)
  - Verification: hallazgos confirmados vuelven a su tarea como commit de arreglo
  - Agente: Opus/medium — revisión adversarial
  - Estimación: 3 h
  - Depends on: T78
- [x] T80 — Páginas de la wiki de las funciones nuevas, en los dos idiomas (REQ-083, REQ-086, REQ-088, REQ-095, REQ-099)
  - Files or modules: docs/wiki/
  - Verification: check de docs bilingües de T30
  - Agente: Haiku/medium — documentación con el comportamiento ya fijado
  - Estimación: 3 h
  - Depends on: T79
- [x] T81 — Entradas nuevas de «Para Yohan»: piloto de citas y GPU alquilada (REQ-085, REQ-094)
  - Files or modules: evidence/para-yohan.md
  - Verification: cada entrada con pasos y coste estimado
  - Agente: Haiku/low — lista mecánica
  - Estimación: 1 h
  - Depends on: T66, T72
- [x] T83 — `doctor` y el resto de la CLI imprimen enteros aunque la salida vaya a una tubería cp1252 (#743, REQ-013)
  - Files or modules: src/local_delegate/cli.py, tests/test_cli_output_encoding.py
  - Verification: test que lanza `doctor` con `PYTHONIOENCODING` sin fijar y `stdout` cp1252 redirigido, sin `UnicodeEncodeError`; `local-delegate doctor > fichero` real en esta PC
  - Agente: Sonnet/low — arreglo pequeño y mecánico con test claro
  - Estimación: 1 h
  - Depends on: T8
- [x] T84 — El token del puerto deja de estar en claro: `local-delegate token --header` lo entrega desde el almacén y `install` configura `headersHelper` (Claude Code) y el equivalente de Codex y opencode, y después retira la variable de `HKCU\Environment` (REQ-030)
  - Files or modules: src/local_delegate/cli.py, src/local_delegate/token_source.py, src/local_delegate/install.py, src/local_delegate/checks.py, src/local_delegate/resources/i18n/es/cli.json, src/local_delegate/resources/i18n/en/cli.json, tests/test_token_header_helper.py
  - Verification: test con almacén simulado (el comando imprime solo la cabecera y sale 0; sin token sale 1 sin imprimir nada); `install` con HOME simulado escribe `headersHelper` y no el token literal; `doctor` deja de avisar del token en claro tras migrar; en la prueba en vivo, los clientes reales siguen autenticando sin la variable
  - Agente: Opus/medium — secretos y configuración de cuatro clientes
  - Estimación: 5 h
  - Depends on: T16, T6
- [x] T85 — F-5 del rol `code`: el `conftest.py` fija `code` en Inkling 2 Mini y los 18 ficheros de tests que nombran `qwen36-35b-a3b` como modelo del rol pasan a leerlo de la config (REQ-009)
  - Files or modules: tests/conftest.py, tests/test_fallback.py, tests/test_backend_params_file.py, tests/test_chains.py, tests/test_affinity.py y el resto de los 18 que falla con el cambio
  - Verification: suite entera verde con el conftest nuevo; ningún test nombra el id del modelo del rol a mano
  - Agente: Sonnet/medium — adaptación mecánica de tests con criterio claro
  - Estimación: 2 h
  - Depends on: T13
- [x] T86 — Arreglos de la revisión del bloque de texto (T43 y su parte de T11): H1, H2, H3, H4, H8, I-1, I-2, M-1, M-3, M-5 (REQ-002, REQ-004, REQ-005, REQ-011, REQ-012)
  - Files or modules: scripts/fidelity_suite.py, src/local_delegate/server.py, src/local_delegate/facts.py, src/local_delegate/lint_patterns.py, src/local_delegate/cross_fill.py, src/local_delegate/grounding.py, src/local_delegate/json_state.py, src/local_delegate/extract_schema.py, tests/
  - Verification: un test por hallazgo que falla sin su arreglo; batería offline; la batería en vivo se repite en T29
  - Agente: Sonnet/medium — hallazgos localizados con arreglo decidido en `evidence/review-bloque-texto.md`
  - Estimación: 4 h
  - Depends on: T43, T13
- [x] T87 — Arreglos de la revisión del bloque de defectos (T44): H1, H2, H3, H7, H8, H9 (REQ-014, REQ-015, REQ-016, REQ-017, REQ-021)
  - Files or modules: src/local_delegate/web/auth.py, src/local_delegate/web/metrics.py, src/local_delegate/resources/hooks/hook_common.py, src/local_delegate/cli_tools.py, src/local_delegate/install.py, src/local_delegate/web/static/common.js, tests/test_no_env_proxy.py, tests/
  - Verification: un test por hallazgo que falla sin su arreglo (Origin de otro puerto local da 403; `urlopen` sin proxy; cliente MCP de la CLI sin proxy; resto `.old` tolerado); huellas de hooks regeneradas
  - Agente: Sonnet/medium — hallazgos localizados con arreglo decidido en `evidence/review-bloque-defectos.md`
  - Estimación: 4 h
  - Depends on: T44
- [x] T88 — Arreglos del segundo juez del bloque de defectos (T44): S-1 a S-6 y S-8 (REQ-008, REQ-012, REQ-015, REQ-016, REQ-018, REQ-020)
  - Files or modules: scripts/release.py, src/local_delegate/test_windows.py, src/local_delegate/residency.py, src/local_delegate/desktop_config.py, src/local_delegate/install_state.py, src/local_delegate/resources/hooks/read_classifier.py, src/local_delegate/resources/claude-plugin/local-delegate/mod/read.js, tests/test_code_role_inkling.py, tests/
  - Verification: un test por hallazgo que falla sin su arreglo; huellas de hooks regeneradas
  - Agente: Sonnet/medium — hallazgos localizados con arreglo decidido en `evidence/review-bloque-defectos.md`
  - Estimación: 3 h
  - Depends on: T44
- [x] T89 — URLs y SHA-256 reales de `resources/setup/profiles.json` sacados de las fuentes oficiales, perfiles por nivel revisados y puerta de release encendida (REQ-035)
  - Files or modules: src/local_delegate/resources/setup/profiles.json, scripts/release.py, tests/test_setup_local.py, .sdd/changes/puesta-al-dia-board-2026-11/evidence/setup-hashes.md
  - Verification: cada `sha256` sale del `digest` de la API de releases de GitHub o del `lfs.oid` de la API de Hugging Face, con la consulta anotada; cada URL responde 200/302 a un HEAD; ningún `PENDING`; `release.py` corre la puerta con `LOCAL_DELEGATE_RELEASE_GATE=1`; sin descargar los binarios ni los modelos
  - Agente: Sonnet/medium — consulta de APIs públicas con criterio claro
  - Estimación: 2 h
  - Depends on: T21
- [x] T90 — El camino todo local arranca de verdad: DLLs de CUDA en Windows como segundo asset y comando de llama-swap con los flags de la config real (REQ-035)
  - Files or modules: src/local_delegate/setup.py, src/local_delegate/resources/setup/profiles.json, tests/test_setup_local.py
  - Verification: `plan_artifacts` admite varios assets por sistema y en Windows con CUDA incluye `cudart-llama-bin-win-cuda-13.5-x64.zip` con su hash (de `evidence/setup-hashes.md`); `write_swap_config` emite `--jinja`, `--batch-size`/`--ubatch-size 2048`, `--fit off`, `--reasoning off` y los flags de razonamiento de Inkling como la config de esta PC; test que compara con un `config.yaml` de referencia sin datos privados
  - Agente: Sonnet/medium — dos huecos concretos que vio T89
  - Estimación: 1,5 h
  - Depends on: T89
- [x] T91 — Arreglos de la revisión del bloque «nube y setup»: clave atada a su host y H2 a H12 (REQ-029, REQ-031, REQ-035, REQ-036)
  - Files or modules: src/local_delegate/keychain.py, src/local_delegate/credential_store.py, src/local_delegate/config.py, src/local_delegate/cli.py, src/local_delegate/install.py, src/local_delegate/providers.py, src/local_delegate/setup.py, src/local_delegate/checks.py, src/local_delegate/resources/setup/, tests/test_backend_key_host.py, tests/test_install_provider.py, tests/test_setup_serve.py, tests/test_setup_local.py
  - Verification: `evidence/review-bloque-nube.md` con cada hallazgo cerrado y su test; test de cambio de proveedor (la clave de un host nunca sale hacia otro); test de redirección que no reenvía `Authorization`; `doctor` con HOME simulado tras `install --provider` avisa de la privacidad; suite verde
  - Agente: Opus/medium — credenciales entre backends
  - Estimación: 4 h
  - Depends on: T45
- [x] T92 — Arreglos de la revisión del bloque «producto»: interruptor único entre procesos, mod apagado de verdad, `SubagentStop` sin hilo ajeno, `install --agents` sin tocar lo no elegido y tope real de espera del turno común (REQ-022, REQ-023, REQ-025, REQ-027, REQ-028)
  - Files or modules: src/local_delegate/switch.py, src/local_delegate/cli.py, src/local_delegate/checks.py, src/local_delegate/resources/hooks/hook_common.py, src/local_delegate/resources/hooks/subagent_stop.py, src/local_delegate/resources/hooks/suggest_delegate_shell.py, src/local_delegate/resources/claude-plugin/local-delegate/mod/pinned-tools.js, src/local_delegate/agents.py, src/local_delegate/install.py, src/local_delegate/turn.py, tests/test_switch.py, tests/test_agents.py, tests/test_turn_fairness.py
  - Verification: `evidence/review-bloque-producto.md` con H1–H4 y H7–H11 cerrados y su test; turno común: una llamada adelantada nunca espera más de 30 s añadidos (se estima lo que le queda a la que se cuela con la mediana reciente de su tool y, si pasaría del tope, no se adelanta; decisión del usuario del 2026-11-30); el test de equidad deja de aceptar esperas añadidas de más de 30 s; suite verde
  - Agente: Opus/medium — interruptor entre procesos y turno común
  - Estimación: 4 h
  - Depends on: T46
- [x] T93 — Panel: un modelo que sirve a un rol (p. ej. `vision`) se muestra con ese rol, nunca «sin rol», también cuando el mismo modelo sirve a varios roles o a un rol con otro nombre de entrada en llama-swap (REQ-102; pedido de Yohan del 2026-11-30)
  - Files or modules: src/local_delegate/web/metrics.py, src/local_delegate/web/ (vista de modelos), tests/
  - Verification: test con una config de llama-swap donde un modelo sirve a `vision` (y otro caso con un modelo en dos roles): la API y la vista dan el rol; captura del panel en claro y oscuro con los modelos que salgan de T78
  - Agente: Sonnet/medium — causa en el emparejamiento modelo → rol
  - Estimación: 2 h
  - Depends on: T78 (modelos nuevos definidos)
- [x] T94 — Panel: ajuste visual de la cola de delegaciones y casos borde de ancho (REQ-103; pedido de Yohan del 2026-11-30)
  - Files or modules: src/local_delegate/web/ (plantilla, CSS y JS del panel), tests/ de UI (Playwright)
  - Verification: con nombres de modelo largos, varias tools en curso y llamadas troceadas, la fila de la cola (tool, modelo, qué hace y tiempo a la derecha) no se corta ni se solapa; más ancho útil (todo el ancho o más que hoy) y responsive revisado en 3 anchos (móvil, portátil, monitor ancho); capturas en claro y oscuro antes/después; sin rediseño: mismo lenguaje visual (el panel es un dashboard, sin prosa)
  - Agente: Sonnet/medium — ajuste de diseño acotado con capturas
  - Estimación: 4 h
  - Depends on: T93
- [x] T95 — Catálogo: Qwen3.8 27B como modelo por defecto de `long`, con gemma4-26b-a4b de respaldo (REQ-101; decisión de Yohan del 2026-11-30)
  - Files or modules: src/local_delegate/config.py (`MODEL_DEFAULTS` y respaldo de `long`), src/local_delegate/llamaswap_config.py y los modelos recomendados de setup/install, docs/wiki/ (es/en), tests/; config local de llama-swap (sesión principal)
  - Verification: tests del catálogo y de setup con el id nuevo; `local_status` muestra `long: qwen38-27b`; una llamada real de `long` con 48 000 caracteres; ningún sitio más con el 26B como `long` por defecto (contados con grep)
  - Agente: Sonnet/medium — cambio de catálogo con plan claro; la config local la hace la sesión principal
  - Limpieza local (pedido de Yohan del 2026-11-30, sesión principal, al terminar los laboratorios): mover el GGUF de Qwen3.8 27B de `models\lab\` a su carpeta de producción; borrar los modelos que ya no use ninguna entrada de llama-swap (lista mostrada antes de borrar); ajustar la config de llama-swap, la del MCP/CLI (`backend-params.json`, variables `LOCAL_DELEGATE_MODEL_*`) y comprobar el panel (roles y modelos) con `local_status` y una captura
  - Estimación: 2 h
  - Depends on: T78
- [x] T82 — Envíos fuera del repo por GitHub tras publicar la 0.57.0: PR a listas awesome, alta en el marketplace de Cline y en el de plugins de Claude Code, y `FUNDING.yml` (REQ-041, REQ-042, REQ-044)
  - Files or modules: .sdd/changes/puesta-al-dia-board-2026-11/evidence/envios.md (las acciones van en GitHub; los textos ya están en `docs/launch/`); `.github/FUNDING.yml` solo cuando exista la cuenta de Sponsors
  - Verification: antes de empezar se comprueba el canal de alta del directorio de plugins de Claude Code (si es un formulario con la cuenta de Yohan, pasa a T41 como «alta en el directorio de plugins»); cada envío con su enlace (PR o alta) anotado en `evidence/envios.md`; ningún correo ni dato personal en los textos; el `FUNDING.yml` pasa a `.github/` por un PR propio con CI en verde (`main` está protegido) solo cuando Yohan confirme que la cuenta de Sponsors existe (si no, queda pendiente y no bloquea nada)
  - Agente: sesión principal (Opus/medium) — acciones con `gh` sobre repos de terceros, con los textos de T31
  - Estimación: 2 h
  - Depends on: T39

## Test strategy

- Unit: un test nuevo por requisito (ruta en `spec.md`), escrito primero y comprobado en rojo por la
  razón que dice; la batería de fidelidad con respuestas grabadas.
- Integration: la suite entera tras cada ola, con `pesado.sh` y `-n 2`, y aparte `-m real_io` y
  `-m perf` en serie.
- End-to-end or manual: T42 (punto de control tras la ola 6), T29 (completa) y T47 (tras la revisión
  final) contra el backend real con `test-window`; instalación real en esta PC (T6, T16, T18, T25);
  `codex exec` (T14); el panel en claro, oscuro y por la tailnet. Revisión de resultado por bloque
  (T43 a T46) y final (T37).
- Security and secret scanning: gitleaks (pre-commit y job `secrets`), `personal-security-check`
  antes de cada commit con credenciales, revisor de seguridad en T37 (y atención a credenciales en T44
  y T45), CodeQL de `main` tras mezclar.

## Migration and compatibility

- Token del puerto: se sigue leyendo `HKCU\Environment` y `doctor` ofrece migrar; nunca se borra lo
  viejo sin haber escrito lo nuevo.
- `install-state.json` gana `first_at`; si falta, se toma `at` como primera instalación.
- `cross_fill` y `grounding` añaden avisos, no cambian los campos existentes.
- `benchmark --n-cpu-moe`: si se renombra, el nombre viejo sigue aceptado una versión con aviso.
- Interruptor: valores por defecto que no cambian el comportamiento de quien no lo use. Turno común:
  va ENCENDIDO por defecto (decidido), con tope de 2 adelantos seguidos y 30 s extra por llamada y
  un ajuste en la config que lo apaga y devuelve el reparto de la 0.56.0; cambia a propósito el
  reparto del backend compartido, así que cada fila del log lleva la versión y el corte de P-4 del
  2026-12-14 filtra por versión (`< 0.57.0`, REQ-054, T48).
- Rollback: cada tarea es un commit; se revierte el commit. La release se rehace con una 0.57.1.

## Plan review

- [ ] Every requirement maps to at least one task and verification step.
- [ ] Risky or destructive operations have safeguards and rollback.
- [ ] Dependencies and configuration changes are explicit.
- [ ] The plan does not include unrelated work.
