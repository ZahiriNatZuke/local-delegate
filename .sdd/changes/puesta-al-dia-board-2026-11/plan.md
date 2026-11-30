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
  tras la ola 6, después nube y setup, luego funciones nuevas, la prueba en vivo completa, la
  documentación, la revisión final, la repetición de la prueba en vivo tras los arreglos de esa
  revisión, y solo entonces CHANGELOG y versión, mezcla y release.
- **Puntos de control** (contra el riesgo de un PR único): una prueba en vivo intermedia tras la ola
  6 (T42: batería en vivo, casos de #733–#739 ya hechos, #737 con Inkling y rol long de 48 000
  caracteres) y una revisión de resultado `standard` de solo lectura al cerrar cada bloque: tools
  de texto (T43), defectos (T44), nube y setup (T45) y producto (T46). Cada hallazgo confirmado
  vuelve a su tarea como commit de arreglo antes de seguir. La revisión final global y de seguridad
  (T37) va antes del CHANGELOG y la versión (T36), y la prueba en vivo se repite tras sus arreglos
  (T47).
- **Decisiones**: las 22 de `evidence/decisiones.md` están decididas (opción 1, 2026-11-29); cada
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
2. **Recursos**: como máximo 2 agentes con trabajo de código a la vez; antes de cada ola se mira la
   RAM libre y lo que está cargado (con menos de unos 8 GB libres no se lanza nada). Los comandos
   pesados (pytest, builds, `uv build`, `uv tool install`, installs, navegador) van de uno en uno con
   `bash ~/.claude/scripts/pesado.sh <comando>` y pytest con `-n 2` como mucho. Las olas son de 2
   tareas que no comparten ficheros de código (un revisor de solo lectura cuenta como uno de los 2);
   `CHANGELOG.md` solo lo edita T36.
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

Cada ola son 2 agentes como mucho; un revisor de solo lectura cuenta como uno. Los arreglos que
salgan de una revisión o de una prueba en vivo se hacen antes de la ola siguiente, sin tocar los
ficheros de ella.

| Ola | Tareas | Ficheros que podrían chocar y cómo se evita |
| --- | --- | --- |
| 1 | T1, T2 | T1 solo `scripts/` y tests nuevos; T2 `scripts/ci_gate.py`, `release.py`, `pyproject.toml` |
| 2 | T3, T4 | `server.py` solo en T3; `json_state.py`, `cooldown.py`, `cli.py` y `benchmark.py` solo en T4 (T4 ya no toca `server.py`) |
| 3 | T5, T6 | `server.py`, `sections.py` en T5; instalador en T6 |
| 4 | T7, T8 | `server.py`, `grounding.py` en T7; `config.py`, `checks.py`, `web/metrics.py`, `benchmark.py`, `daemon.py`, `autostart.py`, `desktop_bridge.py`, `cli.py` en T8 |
| 5 | T9, T10 | `server.py`, `cross_fill.py` en T9; panel (`web/auth.py`, `web/metrics.py`), hooks y mod en T10 |
| 6 | T11, T12 | `server.py`, `config.py` en T11; `benchmark.py` en T12 |
| 7 | T42, T43, T35 | T42 es la sesión principal (daemon y backend, recurso único); T43 es un revisor de solo lectura; T35 solo `.sdd/` |
| 8 | T13, T14 | `server.py`, `config.py`, `tests/conftest.py` en T13; `cli.py`, `cli_tools.py` en T14 |
| 9 | T15, T44 | `server.py`, `config.py`, `concurrency.py`, `web/metrics.py` en T15; T44 es de solo lectura |
| 10 | T16, T17 | credenciales, `install.py`, `checks.py` en T16; `server.py`, `web/metrics.py` en T17 |
| 11 | T18, T20 | `service.py`, `cli.py`, `Daemon.md` en T18; `hook_entry.py`, `server.py` en T20 |
| 12 | T19, T22 | `cli.py`, `install.py`, `checks.py`, `hook_common.py` en T19; hooks nuevos y `hooks.json` del plugin en T22 |
| 13 | T21, T26 | `setup.py`, `cli.py` en T21; `turn.py`, `config.py` en T26 |
| 14 | T23, T27 | `setup.py`, `cli.py` en T23; `desktop_config.py` en T27 |
| 15 | T25, T45 | `cli.py`, `install.py`, `server.py`, `hook_common.py`, mod en T25; T45 es de solo lectura |
| 16 | T24, T28 | `agents.py`, `install.py`, `checks.py`, mod en T24; solo `docs/wiki/` en T28 |
| 17 | T30, T46 | `scripts/`, `ci.yml`, `release.py` en T30; T46 es de solo lectura |
| 18 | T29, T31 | T29 es la sesión principal (daemon y backend); T31 solo manifiestos y `docs/launch/` |
| 19 | T32, T33 | `README.md`, `site/` en T32; `docs/wiki/` en T33 |
| 20 | T34, T48 | `README*` en T34; `scripts/measure_cooldown.py` y su test en T48 |
| 21 | T37 | revisión final de solo lectura (dos jueces y el revisor de seguridad, como mucho dos a la vez) |
| 22 | arreglos de T37, T47 | los arreglos van a sus tareas (commits); T47 la hace la sesión principal con el daemon |
| 23 | T36 | `CHANGELOG.md` y versión |
| 24 | T38, T39, T40, T41 | en serie, todo la sesión principal |

Estimación: unas 237 horas de agente; con dos agentes en paralelo, unas 132 horas de reloj.

## Ordered tasks

- [ ] T1 — Batería de fidelidad de las tools con un caso por issue y corrida «antes» (REQ-005)
  - Files or modules: scripts/fidelity_battery.py, tests/fixtures/fidelity/, tests/test_fidelity_battery.py
  - Verification: `pesado.sh uv run pytest tests/test_fidelity_battery.py`; `scripts/fidelity_battery.py --offline` da la cifra «antes» en evidence/fidelity-before.json
  - Agente: Sonnet/medium — armazón de medición con plan claro; no toca `src/`
  - Estimación: 6 h
  - Depends on: none
- [ ] T2 — CI y tests: `IncompleteRead`, tabla de precios congelada, sdist limpio (también sin `docs/launch/` ni `docs/assets/`), historial de dos intermitentes (REQ-018)
  - Files or modules: scripts/ci_gate.py, scripts/release.py, pyproject.toml, tests/test_ci_gate.py, tests/test_pricing.py, tests/test_valuation.py, tests/test_dashboard_cost.py, tests/test_dashboard_ui.py, tests/test_quota.py, tests/fixtures/frozen_prices.json
  - Verification: tests/test_ci_gate.py y los cinco de precios; `bash ~/.claude/scripts/pesado.sh uv build --sdist` (y la rueda) en un worktree sin `.claude/`, `register.js`, `docs/launch/` ni `docs/assets/` dentro; historial con `gh run list` anotado en verification.md
  - Agente: Sonnet/medium — cambios acotados de CI y tests con criterio claro
  - Estimación: 4 h
  - Depends on: none
- [ ] T3 — Grupo A: registro de lectores de hechos, unittest, bloque del programa primero y map de lint sin cifras del modelo (REQ-001)
  - Files or modules: src/local_delegate/facts.py, src/local_delegate/runner_totals.py, src/local_delegate/lint_patterns.py, src/local_delegate/server.py, src/local_delegate/resources/i18n/es/mcp.json, src/local_delegate/resources/i18n/en/mcp.json, tests/test_facts_registry.py
  - Verification: tests/test_facts_registry.py (unittest de 15 módulos, corte por `length` simulado); tests de #684, #714 y #717 intactos; batería sin cifras inventadas
  - Agente: Opus/medium — diseño de la capa común que sustituye a dos lectores repartidos
  - Estimación: 8 h
  - Depends on: T1
- [ ] T4 — Estado JSON y costes: reintento, «roto» frente a «vacío» en `cooldown.json`, `no_data`, `test-window stop --at` y `remove`, poda, arnés aparte, y `version` en cada fila del registro de episodios (REQ-012, REQ-054)
  - Files or modules: src/local_delegate/json_state.py, src/local_delegate/cooldown.py, src/local_delegate/recompute.py, src/local_delegate/pricing.py, src/local_delegate/test_windows.py, src/local_delegate/cli.py, src/local_delegate/residency.py, src/local_delegate/benchmark.py, src/local_delegate/resources/i18n/es/cli.json, src/local_delegate/resources/i18n/en/cli.json, tests/test_state_and_cost_defects.py
  - Verification: tests/test_state_and_cost_defects.py (contrato nuevo de `json_state` que no rompe a quien lo llama hoy: una función aparte avisa si el fichero está roto; cada fila nueva de `cooldown-events.jsonl` lleva `version`); tests/test_test_windows.py y tests/test_test_windows_cli.py intactos. La parte de `inflight.json` (`server.py`) NO es de esta tarea: es de T11. La lectura propia de `hook_common.py` (`cooldown.json`, stdlib) se deja como está y se anota en el commit
  - Agente: Sonnet/medium — defectos localizados con causa y fichero
  - Estimación: 5,5 h
  - Depends on: none
- [ ] T5 — Grupo B: `plan_call` común para summarize, lint_summary y explain_code (REQ-002)
  - Files or modules: src/local_delegate/budget.py, src/local_delegate/sections.py, src/local_delegate/server.py, src/local_delegate/resources/i18n/es/mcp.json, src/local_delegate/resources/i18n/en/mcp.json, tests/test_budget_plan.py
  - Verification: tests/test_budget_plan.py (CHANGELOG sintético de 100 secciones con `max_words=40`, pregunta de 5 000 caracteres, fichero de 400 KB con un identificador); tests/test_summarize_word_budget.py intacto; batería sin presupuesto incumplido
  - Decidido 2026-11-29 (opción 1): «Qué hacer cuando el reparto de palabras es imposible»
  - Agente: Opus/medium — causa común difícil, toca el reparto de tres tools
  - Estimación: 8 h
  - Depends on: T3
- [ ] T6 — Instalador y clientes, y primera instalación en `install-state.json` (REQ-015, REQ-020)
  - Files or modules: src/local_delegate/install.py, src/local_delegate/update.py, src/local_delegate/install_state.py, src/local_delegate/agents.py, src/local_delegate/desktop_config.py, scripts/measure_plugin_adoption.py, src/local_delegate/resources/i18n/es/install.json, src/local_delegate/resources/i18n/en/install.json, tests/test_installer_defects.py, tests/test_install_state.py
  - Verification: tests nuevos; `install` real en esta PC y comparación de `~/.claude.json` antes y después; tests de instalación existentes intactos
  - Agente: Sonnet/medium — defectos acotados, con prueba instalada
  - Estimación: 6 h
  - Depends on: none
- [ ] T7 — Grupo C: validación en los dos sentidos, foco que el texto no trata, trozos vacíos y plantilla de «no hay texto» (REQ-003)
  - Files or modules: src/local_delegate/grounding.py, src/local_delegate/sections.py, src/local_delegate/server.py, src/local_delegate/resources/i18n/es/mcp.json, src/local_delegate/resources/i18n/en/mcp.json, tests/test_summarize_grounding_both_ways.py
  - Verification: tests nuevos; tests/test_summarize_grounding.py intacto; ruido del detector de nombres medido sobre resúmenes guardados (como en #630) en verification.md
  - Agente: Sonnet/medium — el diseño está fijado en la investigación; la medición de ruido decide el ajuste
  - Estimación: 6 h
  - Depends on: T5
- [ ] T8 — `doctor` y sondas: `display_url`, «JSON ilegible», aviso de `http`, binario desde `cmd`, `trust_env=False` en todos los clientes salvo los de `server.py` (T11), test que recorre el código y aviso de proxy (REQ-013, REQ-014)
  - Files or modules: src/local_delegate/config.py, src/local_delegate/checks.py, src/local_delegate/doctor.py, src/local_delegate/probes.py, src/local_delegate/llamaswap_api.py, src/local_delegate/concurrency.py, src/local_delegate/web/metrics.py, src/local_delegate/benchmark.py, src/local_delegate/daemon.py, src/local_delegate/autostart.py, src/local_delegate/desktop_bridge.py, src/local_delegate/cli.py, src/local_delegate/resources/i18n/es/doctor.json, src/local_delegate/resources/i18n/en/doctor.json, tests/test_doctor_defects.py, tests/test_no_env_proxy.py
  - Verification: tests nuevos; `tests/test_no_env_proxy.py` recorre `src/` y falla ante cualquier `httpx2.Client`, `AsyncClient`, `get` o `post` sin `trust_env=False` (única excepción provisional: `server.py`, que T11 quita); `grep -n "httpx\.\|Client(\|AsyncClient(" -r src/` no deja clientes fuera de la lista de REQ-014; `local-delegate doctor` real sin URL con credenciales en la salida
  - Decidido 2026-11-29 (opción 1, sin variable nueva): «Proxy del entorno para llegar al backend»
  - Agente: Sonnet/medium — cambios acotados con test claro
  - Estimación: 7 h
  - Depends on: none
- [ ] T9 — Grupo D: JSONL y arrays como registros con índice y `ambiguous_keys` (REQ-004)
  - Files or modules: src/local_delegate/cross_fill.py, src/local_delegate/server.py, src/local_delegate/resources/i18n/es/mcp.json, src/local_delegate/resources/i18n/en/mcp.json, tests/test_extract_ambiguous_keys.py
  - Verification: tests nuevos con los casos de #735 y #736; tests/test_extract_cross_fill.py y tests/test_extract_field_fidelity.py intactos
  - Agente: Sonnet/medium — regla definida en la investigación
  - Estimación: 5 h
  - Depends on: T7
- [ ] T10 — Panel, hooks y mod: `compare_digest`, `Origin`, banda de `record-read`, ruta normalizada, 8 KB, plazos, `./null`, espejo JS, latido, token del panel (REQ-016, REQ-017)
  - Files or modules: src/local_delegate/web/auth.py, src/local_delegate/web/metrics.py, src/local_delegate/hook_entry.py, src/local_delegate/resources/hooks/suggest_delegate_read.py, src/local_delegate/resources/hooks/read_classifier.py, src/local_delegate/resources/hooks/hook_common.py, src/local_delegate/resources/claude-plugin/local-delegate/mod/read.js, src/local_delegate/resources/claude-plugin/local-delegate/mod/status.js, src/local_delegate/resources/claude-plugin/local-delegate/mod/commands.js, src/local_delegate/resources/claude-plugin/local-delegate/mod/common.js, src/local_delegate/resources/claude-plugin/local-delegate/register.js, tests/test_mod_static.py, tests/test_panel_hooks_mod_defects.py
  - Verification: tests nuevos y tests/test_web_auth.py intacto; el panel abre en local y por la tailnet (`https://*.ts.net`) en T29
  - Decidido 2026-11-29 (opción 1): «Token del panel hacia quien escuche en 127.0.0.1:9393»
  - Agente: Sonnet/medium — acotado; la parte de `Origin` y del token la revisa T37
  - Estimación: 7 h
  - Depends on: T8
- [ ] T11 — Tools MCP y entradas: boilerplate vacío, control de carpetas antes del `stat`, tope de tamaño, 400 sin schema, cerrojo de «En curso» y lectura de `inflight.json` que distingue «roto» de «vacío», `LOCAL_DELEGATE_LOG` vacío, URL sin credenciales, `_accounting` tolerante, `trust_env=False` de los clientes de `server.py` (REQ-011, REQ-012, REQ-014)
  - Files or modules: src/local_delegate/server.py, src/local_delegate/failures.py, src/local_delegate/config.py, src/local_delegate/resources/i18n/es/mcp.json, src/local_delegate/resources/i18n/en/mcp.json, tests/test_mcp_input_defects.py, tests/test_no_env_proxy.py
  - Verification: tests nuevos (un `inflight.json` roto no se toma por vacío: `server.py` ~397-431, `_read_inflight_data` e `_inflight_mutate`, con la función aparte de T4); `tests/test_no_env_proxy.py` sin la excepción de `server.py`; test de paridad Python/JS de `_accounting` intacto
  - Decidido 2026-11-29 (opción 1, 200 MB con variable de entorno): «Tope de tamaño por defecto al leer `path`»
  - Agente: Sonnet/medium — defectos localizados
  - Estimación: 8 h
  - Depends on: T4, T8, T9
- [ ] T12 — `benchmark --n-cpu-moe` renombrado a `--label-n-cpu-moe` con aviso; el nombre viejo se acepta una versión (REQ-007)
  - Files or modules: src/local_delegate/benchmark.py, tests/test_benchmark_n_cpu_moe.py
  - Verification: tests/test_benchmark_n_cpu_moe.py (el nombre viejo funciona y avisa de que solo etiqueta); tests/test_benchmark.py intacto
  - Decidido 2026-11-29 (opción 1): «`benchmark --n-cpu-moe`: aplicarlo o solo etiquetar»
  - Agente: Sonnet/medium — cambio acotado
  - Estimación: 3 h
  - Depends on: T4
- [ ] T13 — Aviso de respaldo con la causa (#737), seguimientos F-1 a F-5 del rol `code` y ramas de arreglo de #737 y del rol long (REQ-006, REQ-008, REQ-009)
  - Files or modules: src/local_delegate/server.py, src/local_delegate/backend_params.py, src/local_delegate/config.py, tests/test_code_role_inkling.py, tests/conftest.py, tests/test_fallback_detail.py, src/local_delegate/resources/i18n/es/mcp.json, src/local_delegate/resources/i18n/en/mcp.json
  - Verification: tests/test_fallback_detail.py y tests/test_code_role_inkling.py; suite entera con el conftest nuevo. Ramas según el resultado de T42: (a) si #737 se repite con Inkling, se arregla la causa del 500 aquí (p. ej. tamaño del trozo o `ctx_size` del rol `code`) con un test que la ata, y la sesión principal repite la misma llamada real: criterio observable, sin 500 y sin evento de respaldo; (b) si no se repite, #737 se cierra con la evidencia de T42 y aquí solo queda el aviso; (c) si el rol long rechazó ~48 000 caracteres, baja el tope de `config.py` al que cabe en `ctx_size` con un test que lo ata y la llamada real se repite y pasa; si pasó, la tarjeta se cierra con la evidencia
  - Agente: Sonnet/medium — arreglos puntuales con test
  - Estimación: 6 h
  - Depends on: T11, T42
- [ ] T14 — Subcomandos `summarize`, `commit-msg` y `lint-summary` de la CLI (REQ-021)
  - Files or modules: src/local_delegate/cli_tools.py, src/local_delegate/cli.py, src/local_delegate/resources/i18n/es/cli.json, src/local_delegate/resources/i18n/en/cli.json, tests/test_cli_tool_commands.py
  - Verification: tests/test_cli_tool_commands.py; `codex exec` con `!local-delegate summarize` en T29
  - Agente: Sonnet/medium — función nueva con forma clara
  - Estimación: 4 h
  - Depends on: T4
- [ ] T15 — Backend por API de pago: 429 con `Retry-After`, 402, `usage.cost`, sin sondeo ni clave a lo que no es llama-swap, `remote_panel_url`, retención cero, plazos del cliente (REQ-029)
  - Files or modules: src/local_delegate/server.py, src/local_delegate/failures.py, src/local_delegate/config.py, src/local_delegate/concurrency.py, src/local_delegate/web/metrics.py, src/local_delegate/resources/i18n/es/mcp.json, src/local_delegate/resources/i18n/en/mcp.json, tests/test_paid_backend.py
  - Verification: tests/test_paid_backend.py con servidor simulado (429, 402, `usage.cost`, backend que no es llama-swap: ni `server.py` ni `web/metrics.py` sondean `/running` ni mandan la clave)
  - Agente: Sonnet/medium — semántica HTTP definida; la parte de la clave la revisa T37
  - Estimación: 6,5 h
  - Depends on: T13
- [ ] T16 — Token y clave en el almacén del sistema: generación, DPAPI en Windows por `ctypes`, `secret-tool` en Linux, migración de `HKCU\Environment` con aviso de `doctor` (REQ-030)
  - Files or modules: src/local_delegate/credential_store.py, src/local_delegate/keychain.py, src/local_delegate/token_source.py, src/local_delegate/install.py, src/local_delegate/checks.py, docs/wiki/Daemon.md, src/local_delegate/resources/i18n/es/install.json, src/local_delegate/resources/i18n/en/install.json, src/local_delegate/resources/i18n/es/doctor.json, src/local_delegate/resources/i18n/en/doctor.json, tests/test_credential_store.py
  - Verification: tests/test_credential_store.py (almacén simulado en los tres SO); en esta PC, escritura y lectura real en el Administrador de credenciales sin imprimir el valor; tests/test_token_source.py intacto
  - Decidido 2026-11-29 (opción 1): «Almacén de credenciales en Windows»
  - Agente: Opus/medium — seguridad y migración de secretos
  - Estimación: 8 h
  - Depends on: T6
- [ ] T17 — Panel y `local_status` según el tipo de backend, con gasto y precios remotos (REQ-032)
  - Files or modules: src/local_delegate/server.py, src/local_delegate/valuation.py, src/local_delegate/cost.py, src/local_delegate/web/metrics.py, src/local_delegate/resources/data/cloud-prices.json, src/local_delegate/resources/i18n/es/panel.json, src/local_delegate/resources/i18n/en/panel.json, tests/test_backend_kind_panel.py
  - Verification: tests/test_backend_kind_panel.py; capturas del panel en claro y oscuro con backend local y simulado
  - Agente: Sonnet/medium — función con criterio definido
  - Estimación: 6 h
  - Depends on: T15
- [ ] T18 — `local-delegate service install|uninstall|status` en los tres SO (REQ-034)
  - Files or modules: src/local_delegate/service.py, src/local_delegate/cli.py, docs/wiki/Daemon.md, src/local_delegate/resources/i18n/es/cli.json, src/local_delegate/resources/i18n/en/cli.json, tests/test_service.py
  - Verification: tests/test_service.py con `runner` simulado para macOS y Linux; en esta PC `service install`, `status` y `uninstall` reales contra la tarea programada, comprobando que `update` la encuentra
  - Agente: Sonnet/medium — función con nombres y mecanismos ya existentes
  - Estimación: 6 h
  - Depends on: T16
- [ ] T19 — `install --provider` con modelos por rol y aviso de privacidad; plazo de la sonda del hook según el origen; script de latencia listo (REQ-031, REQ-033)
  - Files or modules: src/local_delegate/providers.py, src/local_delegate/cli.py, src/local_delegate/install.py, src/local_delegate/checks.py, src/local_delegate/resources/hooks/hook_common.py, scripts/measure_hook_latency.py, src/local_delegate/resources/i18n/es/install.json, src/local_delegate/resources/i18n/en/install.json, src/local_delegate/resources/i18n/es/cli.json, src/local_delegate/resources/i18n/en/cli.json, tests/test_install_provider.py, tests/test_hook_probe_timeout.py
  - Verification: tests nuevos (servidor simulado a 250 ms); `install --provider custom --dry-run` real
  - Decidido 2026-11-29 (opción 1): «Modelos por rol en cada proveedor de la nube»
  - Agente: Sonnet/medium — perfiles y plazos con criterio claro
  - Estimación: 6 h
  - Depends on: T15, T16, T18
- [ ] T20 — Marca de instrucciones de delegación ajenas en el log banco de la medición de control y `version` en cada fila del log de uso (REQ-045, REQ-046, REQ-054)
  - Files or modules: src/local_delegate/hook_entry.py, src/local_delegate/attribution.py, src/local_delegate/server.py, scripts/control_measurement.py, scripts/measure_adoption.py, tests/test_foreign_instructions_flag.py, tests/test_usage_row_version.py
  - Verification: tests/test_foreign_instructions_flag.py (solo booleano, sin texto ni rutas); tests/test_usage_row_version.py (cada fila nueva del log de uso lleva `version`); `scripts/control_measurement.py --dry-run` sin gastar cuota y sin cambiar `~/.claude.json`
  - Agente: Sonnet/medium — campo nuevo y script con plan claro
  - Estimación: 5,5 h
  - Depends on: T17
- [ ] T21 — Asistente `setup --detect` y camino todo local con descarga fijada y verificada (REQ-035)
  - Files or modules: src/local_delegate/setup.py, src/local_delegate/hardware.py, src/local_delegate/cli.py, src/local_delegate/llamaswap_config.py, src/local_delegate/resources/setup/profiles.json, src/local_delegate/resources/i18n/es/setup.json, src/local_delegate/resources/i18n/en/setup.json, tests/test_setup_local.py
  - Verification: tests/test_setup_local.py (detección simulada, hash erróneo que se rechaza, reanudación); `setup --detect` real en esta PC
  - Decidido 2026-11-29 (opción 1): «Tabla de perfiles por VRAM y fuentes de descarga»
  - Agente: Sonnet/medium — muchas piezas ya existen; el diseño lo fija la tabla decidida
  - Estimación: 10 h
  - Depends on: T18, T19
- [ ] T22 — Hooks nuevos: aviso al terminar un subagente, sugerencia del hook de shell y medición de lo que escapa al bloqueo (REQ-022, REQ-023, REQ-024)
  - Files or modules: src/local_delegate/resources/hooks/subagent_stop.py, src/local_delegate/resources/hooks/suggest_delegate_shell.py, src/local_delegate/resources/claude-plugin/local-delegate/hooks/hooks.json, scripts/measure_read_escapes.py, tests/test_subagent_stop_notice.py, tests/test_shell_hook_dump_hint.py, tests/test_read_escape_measure.py
  - Verification: tests nuevos; prueba en Claude Code en T29 (el aviso llega al hilo principal); si el registro necesita `install.py`, se hace en T24
  - Decidido 2026-11-29 (opción 1): «Sugerencia del hook de shell» y «Bloqueo de lectura fuera de Claude Code»
  - Agente: Sonnet/medium — hooks con contrato conocido
  - Estimación: 6 h
  - Depends on: T10
- [ ] T23 — Asistente `setup --serve` y `setup --join` (REQ-036)
  - Files or modules: src/local_delegate/setup.py, src/local_delegate/resources/setup/serve/, src/local_delegate/cli.py, docs/wiki/Remote-backend.md, tests/test_setup_serve.py
  - Verification: tests/test_setup_serve.py (generación de script, cloud-init y unidad; emparejamiento con servidor simulado; la clave `apiKeys` no sale en claro en el script, la unidad ni el cloud-init: va en un fichero `0600` o `EnvironmentFile` y nunca en la línea de comandos ni en `docker run -e`; `setup --join` guarda la clave con el almacén de T16); `shellcheck` del script generado si está instalado
  - Decidido 2026-11-29 (opción 1): «TLS del servidor propio: Caddy o Tailscale»
  - Agente: Sonnet/medium — plantillas y emparejamiento con criterio claro
  - Estimación: 9 h
  - Depends on: T16, T21
- [ ] T24 — `install --agents`, `pinned_tools` por defecto, nombres retirados en `doctor` y registro del hook de subagente (REQ-019, REQ-025, REQ-026)
  - Files or modules: src/local_delegate/agents.py, src/local_delegate/install.py, src/local_delegate/checks.py, src/local_delegate/resources/claude-plugin/local-delegate/mod/pinned-tools.js, src/local_delegate/resources/claude-plugin/local-delegate/register.js, tests/test_agents.py, tests/test_mod_static.py, tests/test_doctor_retired_names.py
  - Verification: tests nuevos y tests/test_agents.py; `install --agents` real en un HOME simulado sin tocar agentes no elegidos
  - Decidido 2026-11-29 (opción 1): «`install --agents`», «`pinned_tools` por defecto» y «Nombres retirados en `doctor`»
  - Agente: Sonnet/medium — opciones acotadas una vez decididas
  - Estimación: 5 h
  - Depends on: T22, T25
- [ ] T25 — Interruptor coherente y `local-delegate on|off` (REQ-027)
  - Files or modules: src/local_delegate/switch.py, src/local_delegate/read_switch.py, src/local_delegate/server.py, src/local_delegate/cli.py, src/local_delegate/resources/i18n/es/cli.json, src/local_delegate/resources/i18n/en/cli.json, src/local_delegate/install.py, src/local_delegate/resources/hooks/hook_common.py, src/local_delegate/resources/claude-plugin/local-delegate/mod/common.js, src/local_delegate/resources/claude-plugin/local-delegate/register.js, tests/test_switch.py
  - Verification: tests/test_switch.py; `off` y `on` reales en esta PC con Claude Code, Codex y opencode, comparando la config antes y después
  - Decidido 2026-11-29 (opción 1): «Forma del interruptor coherente»
  - Agente: Opus/medium — diseño entre cuatro clientes con riesgo medio-alto
  - Estimación: 8 h
  - Depends on: T19, T23
- [ ] T26 — Turno común con tope de equidad, encendido por defecto y apagable en la config (REQ-028)
  - Files or modules: src/local_delegate/turn.py, src/local_delegate/web/turn_api.py, src/local_delegate/config.py, tests/test_turn_fairness.py
  - Verification: tests/test_turn_fairness.py (ninguna llamada pasa el tope de 2 adelantos seguidos y 30 s extra; adelanto con modelo cargado; con el ajuste apagado el reparto es el de la 0.56.0); tests del turno existentes intactos
  - Decidido 2026-11-29 (opción 1, encendido por defecto con tope y ajuste para apagarlo): «Turno común»
  - Agente: Opus/medium — cambia el reparto del backend compartido
  - Estimación: 9 h
  - Depends on: none
- [ ] T27 — Puente de Claude Desktop en macOS preparado (REQ-038)
  - Files or modules: src/local_delegate/desktop_config.py, tests/test_desktop_config.py
  - Verification: tests/test_desktop_config.py con HOME simulado de macOS
  - Agente: Sonnet/medium — ruta por SO y lectura del Llavero ya existente
  - Estimación: 3 h
  - Depends on: T16
- [ ] T28 — Guía de la wiki «local, API o GPU alquilada», método de la batería y páginas de las funciones nuevas (REQ-037, REQ-005)
  - Files or modules: docs/wiki/Cloud-or-local.md, docs/wiki/Integration-install.md, docs/wiki/Tools.md, docs/wiki/_Sidebar.md
  - Verification: revisión; `scripts/sync_wiki.py --check` si existe; los comandos citados existen en `local-delegate --help`
  - Agente: Haiku/medium — documentación con material ya investigado
  - Estimación: 4 h
  - Depends on: T19, T21, T23
- [ ] T29 — Prueba en vivo completa contra el backend real con la rama instalada en el daemon (REQ-005, REQ-006, REQ-009, REQ-010)
  - Files or modules: .sdd/changes/puesta-al-dia-board-2026-11/verification.md, .sdd/changes/puesta-al-dia-board-2026-11/evidence/
  - Verification: `bash ~/.claude/scripts/pesado.sh uv tool install --force .` desde la rama, un solo reinicio del daemon, `test-window start --label puesta-al-dia`; casos de cada issue, `--repeat 3` en es y en, 12 logs grandes, CHANGELOG real con `max_words` 40/150/600, rol long de 48 000 caracteres, #737 con Inkling (repite lo de T42), batería en vivo (tabla antes/después), `codex exec` de T14, `service` de T18, aviso de T22, turno común (T26), panel por la tailnet; `test-window stop`; lo que falle vuelve a su tarea y se repite hasta pasar
  - Agente: sesión principal (Opus/medium) — recurso único y verificación final de la causa común
  - Estimación: 4 h
  - Depends on: T1-T28, T30, T42-T46
- [ ] T30 — Check de CI de documentación bilingüe y regla de release (REQ-039)
  - Files or modules: scripts/check_bilingual_docs.py, .github/workflows/ci.yml, scripts/release.py, tests/test_check_bilingual_docs.py
  - Verification: tests/test_check_bilingual_docs.py; el check falla si cambia una sola versión de una página; el job nuevo de `ci.yml` no cambia los checks exigidos del ruleset ni pasa a exigido sin quererlo (se compara `gh api repos/ZahiriNatZuke/local-delegate/rulesets` antes y después)
  - Agente: Sonnet/medium — script pequeño con CI
  - Estimación: 2,5 h
  - Depends on: T2
- [ ] T31 — Metadatos del plugin para los marketplaces y borradores de Cline, Sponsors, Polar, servicios y lanzamiento (REQ-041, REQ-042, REQ-043, REQ-044)
  - Files or modules: .claude-plugin/marketplace.json, src/local_delegate/resources/claude-plugin/.claude-plugin/marketplace.json, docs/launch/, tests/test_plugin_manifest.py
  - Verification: tests/test_plugin_manifest.py; ningún correo ni dato personal en `docs/launch/`; `docs/launch/` y `docs/assets/` fuera del sdist y de la rueda (`bash ~/.claude/scripts/pesado.sh uv build`)
  - Decidido 2026-11-29 (opción 1): «Precios de la página de servicios y del plan de Polar»
  - Agente: Haiku/medium — textos y metadatos
  - Estimación: 3 h
  - Depends on: T29
- [ ] T32 — README y sitio: frase de la propuesta, GIF de 30 s grabado en local y cifras con su método (REQ-040)
  - Files or modules: README.md, site/index.html, docs/assets/demo.gif, scripts/record_demo.py
  - Verification: revisión; el GIF se graba en local (Playwright sobre el panel, sin servicios de pago); `docs/assets/demo.gif` fuera del sdist y de la rueda
  - Decidido 2026-11-29 (opción 1): «Frase de la propuesta»
  - Agente: Sonnet/medium — necesita grabar con Playwright además de redactar
  - Estimación: 4 h
  - Depends on: T29
- [ ] T33 — Wiki entera en inglés con selector de idioma (REQ-039)
  - Files or modules: docs/wiki/
  - Verification: `scripts/check_bilingual_docs.py` en verde; revisión de tono en una muestra de páginas
  - Decidido 2026-11-29 (opción 1): «Idioma principal del README»
  - Agente: Haiku/medium — traducción mecánica, con `local_translate` por fichero
  - Estimación: 12 h
  - Depends on: T28, T30
- [ ] T34 — README en los dos idiomas con selector (REQ-039)
  - Files or modules: README.md, README.es.md
  - Verification: `scripts/check_bilingual_docs.py` en verde; PyPI muestra el idioma decidido (`readme` de `pyproject.toml`)
  - Decidido 2026-11-29 (opción 1): «Idioma principal del README»
  - Agente: Haiku/medium — traducción
  - Estimación: 2 h
  - Depends on: T32, T33
- [ ] T35 — Regularizar el SDD suelto `text-tools-common-cause` (REQ-049)
  - Files or modules: .sdd/changes/text-tools-common-cause/
  - Verification: `personal-harness sdd list` sin carpetas sueltas; las 11 citas siguen llevando a un fichero que existe
  - Agente: Haiku/low — mecánico
  - Estimación: 1 h
  - Depends on: none
- [ ] T36 — CHANGELOG, subida a 0.57.0 con `bump_version.py` y versión en README y `docs/wiki/` (REQ-050, REQ-051)
  - Files or modules: CHANGELOG.md, pyproject.toml, server.json, README.md, docs/wiki/
  - Verification: `grep 0.56` sin restos donde debía cambiar; `scripts/check_local.py` en verde; huellas y capturas regeneradas; va después de la revisión final y de la repetición en vivo, así que la subida de versión es lo último que cambia
  - Agente: Haiku/medium — mecánico, con la lista de commits del PR
  - Estimación: 2 h
  - Depends on: T30-T35, T37, T47, T48
- [ ] T37 — Revisión final adversarial y de seguridad del diff completo, antes del CHANGELOG (REQ-050, REQ-053)
  - Files or modules: .sdd/changes/puesta-al-dia-board-2026-11/review.md
  - Verification: nivel `deep`: dos jueces de resultado (de solo lectura, como mucho dos agentes a la vez) para la vista global y lo que cruza bloques, y un revisor de seguridad (credenciales, `Origin`, token del panel, clave hacia backends que no son llama-swap y `apiKeys` de `setup --serve`, tope de `path`); los bloques ya se revisaron en T43-T46; cada hallazgo confirmado vuelve a su tarea como commit de arreglo y T47 repite lo que tocó
  - Agente: Opus/medium — revisión adversarial y seguridad
  - Estimación: 5 h
  - Depends on: T29, T31-T35, T43-T46, T48
- [ ] T38 — PR listo: CI entero en verde (también `gh pr checks`), hilos resueltos y mezcla (REQ-050)
  - Files or modules: none
  - Verification: `gh pr checks` sin rojos ni pendientes; sin `update-branch --rebase`; mezcla con commits firmados
  - Agente: sesión principal (Opus/medium) — decisión de mezclar
  - Estimación: 2 h
  - Depends on: T36
- [ ] T39 — Release 0.57.0, comprobación de `main`, Socket y entorno local en la 0.57.0 (REQ-050, REQ-051)
  - Files or modules: none
  - Verification: `bash ~/.claude/scripts/pesado.sh uv run python scripts/release.py` (incluye el build); `scripts/check_main.py` en verde; depscore de `local-delegate-mcp` frente a la 0.56.0; `local-delegate --version` da 0.57.0 tras parar el daemon y `bash ~/.claude/scripts/pesado.sh uv tool install --force --no-cache`
  - Agente: sesión principal (Opus/medium) — publicación
  - Estimación: 2 h
  - Depends on: T38
- [ ] T40 — Project 3 e issues: tarjetas resueltas a «Hecho» e issues #733–#739 cerrados (REQ-048)
  - Files or modules: none
  - Verification: `gh issue list --state open` sin #733–#739; en el Project 3 no queda en «Por hacer» ninguna tarjeta resuelta
  - Agente: sesión principal (Opus/medium) — mecánico con `gh`
  - Estimación: 1 h
  - Depends on: T39
- [ ] T41 — Lista «Para Yohan» con pasos concretos (REQ-052)
  - Files or modules: .sdd/changes/puesta-al-dia-board-2026-11/evidence/para-yohan.md
  - Verification: revisión; cada punto dice qué hacer, dónde y qué desbloquea
  - Agente: sesión principal (Opus/medium) — recopilación
  - Estimación: 1 h
  - Depends on: T39
- [ ] T42 — Punto de control en vivo tras la ola 6: batería en vivo, casos ya hechos de #733–#739, #737 con Inkling y rol long de 48 000 caracteres (REQ-005, REQ-006, REQ-009, REQ-010)
  - Files or modules: .sdd/changes/puesta-al-dia-board-2026-11/verification.md, .sdd/changes/puesta-al-dia-board-2026-11/evidence/
  - Verification: rama local de integración instalada con `bash ~/.claude/scripts/pesado.sh uv tool install --force .`, un solo reinicio del daemon y `test-window start --label puesta-al-dia-ola6`; batería en vivo con tabla antes/después; casos de #733, #735, #736, #738 y #739 y de #734 (T12); #737 con Inkling (¿se repite el 500? sí o no, con la llamada exacta); rol long con ~48 000 caracteres densos (¿pasa?); `test-window stop`. Lo que falle vuelve a su tarea y se arregla antes de la ola 8; el resultado de #737 y del rol long decide las ramas (a), (b) y (c) de T13
  - Agente: sesión principal (Opus/medium) — recurso único (daemon y backend)
  - Estimación: 3 h
  - Depends on: T1, T3, T5, T7, T9, T11, T12
- [ ] T43 — Revisión de resultado del bloque «tools de texto» (T1, T3, T5, T7, T9, T11 y T42) (REQ-001 a REQ-005, REQ-010)
  - Files or modules: .sdd/changes/puesta-al-dia-board-2026-11/evidence/review-bloque-texto.md
  - Verification: un juez `standard` de solo lectura contra los requisitos y la evidencia de T42; sin hallazgos bloqueantes abiertos; cada hallazgo confirmado vuelve a su tarea como commit de arreglo antes de seguir
  - Agente: Opus/medium — revisor de solo lectura (`personal-sdd-result-reviewer`)
  - Estimación: 3 h
  - Depends on: T42
- [ ] T44 — Revisión de resultado del bloque «defectos» (T2, T4, T6, T8, T10, T11, T12, T13 y T14) (REQ-006 a REQ-021)
  - Files or modules: .sdd/changes/puesta-al-dia-board-2026-11/evidence/review-bloque-defectos.md
  - Verification: un juez `standard` de solo lectura; con atención a `Origin`, token del panel, tope de `path` y la copia de hooks; sin hallazgos bloqueantes abiertos; lo confirmado vuelve a su tarea
  - Agente: Opus/medium — revisor de solo lectura (`personal-sdd-result-reviewer`)
  - Estimación: 3 h
  - Depends on: T13, T14
- [ ] T45 — Revisión de resultado del bloque «nube y setup» (T15 a T21, T23 y T27) (REQ-029 a REQ-036, REQ-038)
  - Files or modules: .sdd/changes/puesta-al-dia-board-2026-11/evidence/review-bloque-nube.md
  - Verification: un juez `standard` de solo lectura; con atención a credenciales, la clave hacia backends que no son llama-swap y `apiKeys`; sin hallazgos bloqueantes abiertos; lo confirmado vuelve a su tarea
  - Agente: Opus/medium — revisor de solo lectura (`personal-sdd-result-reviewer`)
  - Estimación: 3 h
  - Depends on: T19, T20, T21, T23, T27
- [ ] T46 — Revisión de resultado del bloque «producto» (T22, T24, T25 y T26) (REQ-019, REQ-022 a REQ-028)
  - Files or modules: .sdd/changes/puesta-al-dia-board-2026-11/evidence/review-bloque-producto.md
  - Verification: un juez `standard` de solo lectura; con atención al interruptor en los cuatro clientes y al tope del turno común; sin hallazgos bloqueantes abiertos; lo confirmado vuelve a su tarea
  - Agente: Opus/medium — revisor de solo lectura (`personal-sdd-result-reviewer`)
  - Estimación: 3 h
  - Depends on: T24, T25, T26
- [ ] T47 — Repetición de la prueba en vivo tras los arreglos de la revisión final (REQ-010)
  - Files or modules: .sdd/changes/puesta-al-dia-board-2026-11/verification.md, .sdd/changes/puesta-al-dia-board-2026-11/evidence/
  - Verification: con la rama ya con los arreglos de T37, `bash ~/.claude/scripts/pesado.sh uv tool install --force .`, un solo reinicio del daemon y `test-window start --label puesta-al-dia-final`; se repiten los casos de T29 que toquen lo cambiado y, siempre, un caso por tool, uno por rol y el panel; `test-window stop`; lo que falle vuelve a su tarea y se repite hasta pasar
  - Agente: sesión principal (Opus/medium) — recurso único (daemon y backend)
  - Estimación: 2 h
  - Depends on: T37
- [ ] T48 — Filtro por versión en el corte P-4 y comprobación de que cada fila lleva la versión (REQ-047, REQ-054)
  - Files or modules: scripts/measure_cooldown.py, tests/test_measure_cooldown_version.py, .sdd/changes/puesta-al-dia-board-2026-11/evidence/p4-corte.md
  - Verification: tests/test_measure_cooldown_version.py (una fila del log de uso y una de `cooldown-events.jsonl` escritas por el código real llevan `version`; el filtro deja fuera las de versión 0.57.0 o mayor y cuenta las anteriores y las sin versión); `uv run python scripts/measure_cooldown.py --help` muestra la opción nueva; `cooldown-events.jsonl` con filas recientes de la versión instalada; el comando del corte del 2026-12-14 (con el filtro `< 0.57.0` y la ventana `--exclude` del tramo en que la rama corrió como 0.56.0) queda escrito en `evidence/p4-corte.md`
  - Agente: Sonnet/medium — script pequeño con test
  - Estimación: 3 h
  - Depends on: T4, T20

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
