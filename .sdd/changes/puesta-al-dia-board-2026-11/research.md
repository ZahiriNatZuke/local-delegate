# Research: Puesta al día: board, issues y versión nueva en un solo PR

Consolidado del 2026-11-29 sobre `main` en 0.56.0 (`14cab532`). Base: los tres informes de
`evidence/` (`research-tools-texto.md`, `research-defectos.md`, `research-nube-difusion.md`), el
listado del GitHub Project 3 y una consulta a `gh` hecha al redactar. Las líneas `fichero:línea` son
las de esos informes; las marcadas con «~» son aproximadas y se relocalizan al implementar.

## Current behavior

### Inventario de pendientes (estado al 2026-11-29)

- **Issues abiertos**: #733–#739, los siete de la familia de tools de texto y del banco de pruebas.
  No hay PR abiertos, ni alertas abiertas de CodeQL en `main`, ni alertas de Dependabot
  (`gh pr list`, `gh api …/code-scanning/alerts?state=open&ref=refs/heads/main`,
  `gh api …/dependabot/alerts?state=open`: las tres dan 0).
- **Project 3**: 59 tarjetas «Por hacer», 3 «Bloqueado», 46 «Backlog» (fuera de alcance) y 135
  «Hecho». Cada tarjeta «Por hacer» tiene su sitio en `spec.md` (requisito o «Fuera de este PR»).

| Pendiente | Estado | Fuente |
| --- | --- | --- |
| #733 summarize con `focus` afirma términos que solo están en el foco (y su comentario: falso aviso) | vigente | tools-texto, grupo C |
| #734 `benchmark --n-cpu-moe` solo etiqueta | vigente | tools-texto, grupo E |
| #735 extract sobre JSONL cruza valores | vigente | tools-texto, grupo D |
| #736 extract elige el candidato equivocado sin avisar | vigente | tools-texto, grupo D |
| #737 rol `code` da 500/502 y cae al respaldo | parcial (era Qwen en 0.55.0; queda el aviso sin causa) | tools-texto, grupo E |
| #738 lint_summary inventa recuentos de `unittest -v` y no respeta `max_words` | vigente | grupos A y B |
| #739 summarize troceado ignora `max_words`, cuela la plantilla de «no hay fragmento», palabras sueltas | vigente | grupos B y C |
| explain_code sobre fichero enorme manda todos los trozos | vigente | grupo B |
| explain_code: el presupuesto del trozo no cuenta la pregunta | vigente | grupo B |
| lint_summary corta pasos intermedios en logs muy grandes | parcial | grupo A |
| El modelo mecánico (4B) pone cifras por fichero equivocadas | parcial | grupo A |
| El rol long rechazaba su propia entrada mayor | probablemente obsoleto (falta una llamada real) | grupo E |
| Medir y publicar la fidelidad de las tools | vigente | grupo F |
| Seguimientos del rol `code` con Inkling (F-1 a F-5) | vigente | grupo E |
| Defectos menores del daemon y el panel (3) | 2 vigentes, 1 en parte | defectos §1 |
| Defectos menores de las tools MCP, config y estado (16; 15 apartados) | 12 vigentes, 2 en parte, 1 arreglado (cp1252, #672) | defectos §2 |
| Defectos menores del instalador, update, doctor y clientes (7) | vigentes | defectos §3 |
| Defectos menores de hooks, plugin y mod (6) | vigentes; el del token del panel, decidido | defectos §4 |
| `/api/stats` lanza `ValueError` con `chunks` no numérico | vigente | defectos §5 |
| El cliente del backend usa el proxy del entorno (`trust_env`) | vigente | defectos §5 |
| El sdist de un worktree mete lo ignorado | vigente sin reproducir | defectos §5 |
| Test intermitente `…hostile_input…[role-repeated]` | hecho (#730) | defectos §5 |
| Test intermitente `test_resets_in_the_backlog…` | en parte (#730 lo tapa con reintento) | defectos §5 |
| Test de macOS posiblemente inestable en el panel | sin comprobar | defectos §5 |
| Tests antiguos fijan precios de la tabla | vigente | defectos §5 |
| `ci-gate` sin reintento ante `IncompleteRead` | vigente | defectos §5 |
| `doctor` no busca nombres retirados fuera de `settings.json` | vigente, condicional | defectos §5 |
| Turno común (adelantar llamadas del modelo cargado) | función nueva, decidida | defectos §5 |
| Un interruptor coherente (MCP, plugin, `on`/`off`) | función nueva, decidida | defectos §5 |
| CLI: subcomandos para summarize/commit_msg/lint_summary | función nueva | defectos §5 |
| El hook de shell sugiere volcar la salida larga | función nueva, decidida | defectos §5 |
| El bloqueo de lectura con huecos fuera de Claude Code | por diseño; se mide y se cierran solo los huecos de más del 5 % | defectos §5 |
| Guardar el proyecto en cada fila del log | hecho (#637) | defectos §5 y nube hallazgo 1 |
| La medición de adopción lee `install-state.json` | vigente | defectos §5 |
| Aviso al terminar un subagente con sus llamadas `local_*` | función nueva | defectos §5 |
| Las tools `local_*` llegan fijadas en cada subagente | en parte (comprobado en sesión) | defectos §5 |
| `install --agents` con las `local_*` | función nueva, decidida | defectos §5 |
| Decidir `pinned_tools` vacío por defecto | decidido: se mantienen las 4 | defectos §5 |
| Backend por API de pago (429/402, gasto, privacidad) | vigente | nube A |
| `install --provider` | vigente | nube A |
| Panel y `local_status` según el tipo de backend, con gasto | vigente | nube A |
| Guía de la wiki: local, API o GPU alquilada | vigente | nube A |
| Medir la latencia de un backend lejano y ajustar plazos | vigente (medición real necesita claves) | nube A |
| `service install`/`uninstall`/`status` | vigente | nube A |
| Token del puerto en el almacén de credenciales | vigente; hoy en claro en `HKCU\Environment` | nube A, hallazgo 2 |
| Asistente `setup`, camino todo local | vigente | nube A |
| Asistente `setup`, servidor propio y nube | vigente (prueba real con coste) | nube A |
| GitHub Sponsors y plan en Polar | repo: `FUNDING.yml` y texto; alta: Yohan | nube B |
| Lanzamiento público | repo: borradores; publicar: Yohan | nube B |
| Marketplace de Claude Code y de Cline | repo: metadatos y borrador; envío: Yohan | nube B |
| Página de servicios | borrador; precios: Yohan | nube B |
| README y página: frase, GIF, cifras | vigente | nube B |
| README y wiki en español e inglés | vigente (XL) | nube B |
| Medición de control con instalación limpia | banco listo en repo; ejecución gasta cuota | nube B |
| Marcar si la sesión tenía instrucciones ajenas | vigente | nube B |
| Las mediciones y el panel apartan el propio repo | hecho (SDD `usage-log-project-and-own-repo-exclusion`, #637, #661) | nube hallazgo 1 |
| Decidir si se recorta el bloque de CLAUDE.md | espera a la medición de control | nube B |
| Puente de Claude Desktop en macOS | se prepara; prueba en la Mac | nube C |
| Medición P-4, corte de 90 días | espera fecha (2026-12-14) | nube C |
| Retirar `scripts/medir_enfriamiento.py` (Bloqueado) | espera fecha | nube C |
| Nota de cadena de suministro de Socket (Bloqueado) | espera token o permiso de navegador | nube C |
| Las dos skills `-chat` de Claude Desktop (Bloqueado) | fuera del producto; Yohan reinicia Desktop | nube C |
| SDD suelto `text-tools-common-cause` | carpeta con solo `research.md`, sin `state.json`; la citan 11 ficheros de otros SDD | consulta del redactor |
| SDD `delegacion-precisa-y-fiable` | espera el corte del 2026-12-14; no se toca | memoria del proyecto |

### Causa común de las tools de texto

La 0.54.0 aplicó «lo que el programa calcula no se le pide al modelo» a las líneas. Los pendientes
de texto son la misma idea en cuatro sitios más (detalle y líneas en `evidence/research-tools-texto.md`):

- **A, cifras**: hay lectores de hechos (`runner_totals`, `lint_patterns.per_file_code_counts`), pero
  el prompt sigue pidiendo recuentos (`server.py:7679`); `unittest` no tiene lector
  (`runner_totals.py:134-150`); el bloque del programa va detrás y el corte por `max_tokens` se lo come.
- **B, presupuestos**: cada tool reparte a su manera (`allocate_words`, `_map_budget`,
  `_structured_max_tokens`, `_lint_*_max_tokens`), sin restar lo fijo del prompt, sin detectar un
  plan imposible («unas 1 palabras», `sections.py:927-929`) y sin medir `max_words` al final.
- **C, validación en un solo sentido**: `_focus_missing` (`server.py:7841-7862`) mira lo que falta,
  no lo que sobra; `grounding.check` (`grounding.py:97-113`) no mira nombres propios; nadie filtra
  trozos vacíos ni la plantilla de «no hay texto».
- **D, ambigüedad callada**: `cross_fill` (`cross_fill.py:16-24`, `:224-238`) calla a propósito con
  valores o etiquetas repetidas y no lee JSONL.

## Impact map

| Area | Current responsibility | Expected impact | Evidence |
| --- | --- | --- | --- |
| `server.py` (lint, summarize, extract, explain_code, `_post_chat`, `local_status`, `_accounting`, `inflight`) | tools MCP, cliente del backend, estado | capa de hechos, plan de presupuesto, validación, ambigüedad, 429/402, aviso con causa, entradas, `trust_env` | tools-texto, defectos §2, nube A |
| nuevos `facts.py`, `budget.py` | — | registro de lectores de hechos; `plan_call` común | tools-texto A y B |
| `runner_totals.py`, `lint_patterns.py` | totales de pytest/jest/cargo/go; recuentos de ruff/flake8/tsc | lectores registrados en `facts`; unittest nuevo | `runner_totals.py:134-150` |
| `sections.py`, `grounding.py`, `cross_fill.py`, `line_check` | troceo, validación, cruce de campos | reparto viable, nombres propios, JSONL y `ambiguous_keys` | tools-texto B, C, D |
| `failures.py`, `config.py` | clasificador de errores, entorno | 429/402, `display_url`, `LOCAL_DELEGATE_LOG` vacío, tipo de backend, `_env` con `strip` | defectos §2, nube A |
| `backend_params.py`, `tests/test_code_role_inkling.py`, `tests/conftest.py` | razonamiento por modelo | F-1 a F-5 | tools-texto E |
| `benchmark.py` | banco | `--n-cpu-moe` renombrado a `--label-n-cpu-moe`; arnés en proceso aparte | #734, defectos §2 |
| `json_state.py`, `cooldown.py`, `recompute.py`, `pricing.py`, `test_windows.py`, `residency.py` | estado JSON y costes | reintento, «roto» ≠ «vacío», `no_data`, `stop --at`/`remove`, poda | defectos §2 |
| `checks.py`, `doctor.py`, `probes.py`, `llamaswap_api.py`, `concurrency.py` | diagnóstico y sondas | URL sin credenciales, avisos de `http` y proxy, binario desde `cmd`, nombres retirados, privacidad | defectos §2 y §5 |
| `install.py`, `update.py`, `install_state.py`, `agents.py`, `desktop_config.py` | instalador y clientes | defectos §3, `--provider`, `--agents`, primera instalación, ruta de Desktop por SO | defectos §3, nube A y C |
| `keychain.py`, `token_source.py` | Llavero (macOS) y `HKCU\Environment` | almacén multiplataforma (DPAPI en Windows, `secret-tool` en Linux), generación del token | nube hallazgo 2 |
| `web/auth.py`, `web/metrics.py`, `hook_entry.py`, `resources/hooks/*`, `mod/*.js`, `register.js` | panel, hooks, mod | defectos §1 y §4, espejo JS tolerante, plazos de espera, instrucciones ajenas, `SubagentStop` | defectos §1, §4 |
| `cli.py` y nuevos `service.py`, `setup.py`, `hardware.py`, `providers.py`, `switch.py` | CLI | `test-window`, subcomandos de tools, `service`, `setup`, `--provider`, `on`/`off` | nube A, defectos §5 |
| `turn.py`, `web/turn_api.py` | turno del backend compartido | adelanto con tope de equidad | defectos §5 |
| `scripts/` (`ci_gate.py`, `release.py`, `measure_*`, fidelidad, medición de control) | herramientas del desarrollador | `IncompleteRead`, sdist limpio, batería, banco | defectos §5, tools-texto F |
| `tests/test_pricing.py` y vecinos | precios literales | tabla congelada | defectos §5 |
| `README.md`, `docs/wiki/*.md`, `site/`, `.claude-plugin/`, `docs/launch/` | documentación y difusión | bilingüe, frase, GIF, guía nube, metadatos, borradores | nube B |
| `resources/i18n/{es,en}/*.json` | textos de salida | textos nuevos en los dos idiomas | defectos §6 |
| `CHANGELOG.md` | historial | se escribe una vez al final | regla de release |

## Existing conventions

- Código, identificadores, campos JSON, opciones y endpoints en inglés; solo los textos de salida en
  español, y en inglés donde ya hay catálogo bilingüe (`resources/i18n/en/`). El detector de nombres
  en español y el catálogo de textos (`scripts/check_local.py`) lo vigilan.
- «Lo que el programa calcula no se le pide al modelo» (0.54.0, líneas `{name,start,end}`).
- Nada en el producto que solo sirva al desarrollador: las mediciones van al log y a `scripts/`,
  nunca al panel ni a `local_status`.
- Tests con los helpers `_env*` de aislamiento; costes con `tests/perf.py` y marca `perf`; esperas
  reales con `real_io` (SDD `ci-root-cause`).
- El repo mezcla LF y CRLF fichero a fichero: se respeta el de cada fichero (`git ls-files --eol`).
- Una release toca CHANGELOG, README y `docs/wiki/`; `bump_version.py X` regenera huellas y capturas.
- Commits firmados; `main` bloquea sin firma y con alertas de `code_scanning`.
- Worktrees: el `.venv` importa `main`, hay que fijar `PYTHONPATH=src`.
- Toda prueba en vivo va marcada con `test-window` (`start --label` y `stop <id>`).

## Dependencies and integrations

- Backend local: llama-swap con llama.cpp b12845; roles `mechanical` (gemma3-4b), `long`
  (gemma4-26b), `code` (inkling2-mini), `vision` (qwen36 + mmproj).
- API de OpenAI compatible en la nube (OpenRouter, Scaleway): `Retry-After`, `usage.cost`,
  preferencias de proveedor (`zdr`, `data_collection`). Sin cuenta, se prueba con un servidor simulado.
- Almacenes del sistema: Llavero (macOS, ya leído por `keychain.py`), Administrador de credenciales
  de Windows por `ctypes` sobre `advapi32` (`CredWriteW`/`CredReadW`, sin dependencia nueva),
  `secret-tool` en Linux (binario del sistema, sin dependencia de Python).
- Mecanismos de servicio: tarea programada de Windows, LaunchAgent de macOS, `systemd --user`;
  nombres en `update.py:66-70`.
- Clientes: Claude Code (plugin, hooks, mod), Codex, opencode, Claude Desktop.
- GitHub: Actions, CodeQL, Project 3 (tarjetas borrador), Releases; PyPI desde `publish.yml`.
- Sin dependencias nuevas previstas. Si una tarea necesita una, pasa por Socket (nota ≥ 0,7).

## Risks and unknowns

- **Hechos confirmados por lectura de código, no por reproducción**: ningún defecto se reprodujo.
  Cada tarea empieza con un test que falla por la razón que dice el informe; si no falla, el
  pendiente se cierra como no reproducido, con la evidencia.
- **Hipótesis sin comprobar**: qué trozo de #739 llega vacío; la causa del falso aviso del
  comentario de #733; si Inkling da 5xx (#737); si el rol long acepta 48 000 caracteres; si los
  modelos obedecen «no des cifras» y «si no lo trata, dilo». Todo eso va a la prueba en vivo.
- **Tamaño**: unas 406 horas de agente (237 de la puesta al día original más la deuda y las funciones del Backlog de `evidence/backlog-deuda.md` y `evidence/backlog-funciones.md`); con hasta tres agentes, unas 230 horas de reloj, días de trabajo. El PR único se arma en una
  rama de integración con un commit por tarea, para revisar y revertir por partes.
- **`server.py` lo tocan diez tareas**: no pueden ir en la misma ola. El plan las separa.
- **Decisiones de producto** (`evidence/decisiones.md`): las 32 están decididas (opción 1,
  2026-11-29, la 26 con un cambio); ninguna tarea espera. El turno común va encendido por defecto, con lo que el corte de
  P-4 filtra por versión (REQ-054).
- **Riesgo de regresión** en caminos de toda instalación (copia de hooks, `update`), en el control de
  `Origin` (puede tumbar el panel por la tailnet) y en el tope de tamaño de `path`.
- **Secretos**: el token del puerto en claro en `HKCU\Environment` choca con la regla de DPAPI; la
  migración debe leer lo viejo y avisar, no borrarlo sin más.
- **Lo que no se puede probar aquí**: la Mac (Desktop, LaunchAgent), Linux real, un servidor con GPU
  alquilado y proveedores de pago. Se cubren con tests de HOME simulado y servidores simulados, y
  quedan en «Para Yohan».
