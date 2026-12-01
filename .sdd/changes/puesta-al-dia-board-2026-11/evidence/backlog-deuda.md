# Deuda del Backlog: borrador de requisitos y tareas (REQ-055 a REQ-079, T49 a T62 y T63)

> **Superado**: integrado en `spec.md` y `plan.md` el 2026-11-30 con numeración nueva; las T de este anexo no valen como referencia.

Borrador de solo lectura. No toca `spec.md` ni `plan.md`: la sesión principal copia los bloques
de las secciones 3 y 4 donde corresponda. Las 19 tarjetas se citan por su título; sus cuerpos son
privados y no se copian aquí. Comprobado en la rama `chore/puesta-al-dia-0-57-0` (punta `d16cd9ee`).

## 1. Estado de las 19 tarjetas

Resumen: **16 vigentes** (15 con código, 1 solo para Yohan), **3 ya arregladas** y **0 cubiertas
por un REQ o tarea existente** (algunas rozan ficheros de tareas existentes: ver «Choca con»).

| # | Tarjeta (título) | Estado | Causa o prueba (fichero:línea) | Tamaño | Choca con | Tarea |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | El panel no separa las delegaciones del hilo principal y las de los subagentes | **Arreglada** | `/api/stats` ya trae `main_calls`, `subagent_calls`, `mod_calls`, `codex_calls`, `unknown_caller_calls` (`web/metrics.py:258-264`, `:410`) y el panel las pinta (`web/metrics.py:2616`); regla única `attribution.caller_column` (`attribution.py:630-650`). Queda abierta solo la «decisión» de rechazar lecturas enteras en subagentes: no es parte de la tarjeta de agregar | 0 | nada | T62 (a «Hecho» con evidencia) |
| 2 | El test `test_a_ttl_counts_from_request_end` falla con la máquina cargada | Vigente | `tests/test_fake_llamaswap.py:86-96` y `_measure_ttl` (`:55-84`): muestrea `time.time()` cada 0,1 s en una ventana fija de 4,4 s y exige `2.0 <= t_unload <= 4.0` (cota alta que depende de la carga); el fake usa relojes reales (`tests/fake_llamaswap.py:262-326`) | S | ninguna | T49 |
| 3 | `doctor` y `local_status` no avisan de configuraciones peligrosas o mal escritas | Vigente | `config._env_int/_env_float` vuelven al defecto sin aviso ante `ValueError` (`config.py:58-76`, 37 usos); `checks.py:1652` solo usa `WEB_HOST` para derivar el host del sondeo, sin avisar de host fuera de loopback sin token; `python -m local_delegate.web.metrics` arranca sin token (`web/metrics.py:4132-4144`) | M | T8 (`config.py`, `checks.py`), T16 (token), T17 (`web/metrics.py`) | T53 |
| 4 | El job lint se cancela instalando el navegador cuando el mirror de apt va lento | **Arreglada** | `ci.yml:102-109`: reintento (`ci_retry.sh 3 60`), caché de Chromium por SO/imagen/versión (`:81-99`), paquetes de sistema en paso propio con `timeout-minutes: 8` (`scripts/ci_playwright_system_packages.sh`) y job con 20 min (`:34`) | 0 | nada | T62 |
| 5 | Otros programas que se lanzan por nombre suelto y pueden ejecutarse desde la carpeta actual en Windows | Vigente | Nombre suelto sin `autostart.which_absolute` (`autostart.py:38`): `nvidia-smi` en `server.py:10602`, `web/sysinfo.py:81` y `:321`, `benchmark.py:567`; `typeperf` `benchmark.py:559`; `tasklist` `web/sysinfo.py:116`, `update.py:1162`; `powershell` `web/sysinfo.py:207`, `:354`; `claude` `install.py:3291`, `:3432`, `:3755`, `claude_plugin.py:63`; `schtasks`/`launchctl`/`systemctl` `update.py:991-1012`. `keychain.py:33` ya usa `/usr/bin/security` absoluto: no entra | M | T8 (`benchmark.py`, `autostart.py`), T12 (`benchmark.py`), T16, T19, T24, T25 (`install.py`), T17/T20 (`server.py`) | T51 |
| 6 | Jobs de macOS que arrancan sin ejecutar ningún paso caen al tope de 15 min y dejan main en rojo | **Arreglada** | `scripts/ci_gate.py:168-202`: `ci-gate` da por bueno un job de `(macos-latest)` cancelado sin runner ni pasos; el tope de job está en 25 min (`ci.yml:182`); la concurrencia de `main` no cancela (`ci.yml:19-22`). Queda solo el relanzado a mano de corridas `cancelled` por mezclas en serie, que es proceso, no código | 0 | T2 ya tocó `ci_gate.py` | T62 |
| 7 | Test intermitente: `test_install_over_a_034_retires_anotar_llamada_and_registers_record_call` | Vigente (no reproducido) | `tests/test_install.py:267-280`; el estado compartido sospechoso es `_simulate_install_034` y `_install` (`:35`, HOME simulado). La tarjeta pide repetir con `-n 2` y mirar qué se comparte | S | T6 (`install.py`, tests de instalador) | T49 |
| 8 | La comprobación de rutas protegidas resuelve ~35 rutas base en cada llamada | Vigente | `resources/hooks/path_rules.py:395`: `rules = [(_forms(base), …) for … in _absolute_rules(ctx)]` recalcula `os.path.realpath` de cada base por llamada (`_forms`, `:233-254`); `path_guard.check` (`path_guard.py:25-34`) lo invoca en cada tool | S | T10 (guarda de escritura normalizada, `hook_common.py`); `path_rules.py` no está en ninguna tarea | T52 |
| 9 | Test intermitente: `pwsh` se cae al arrancar en `test-lang-es` | Vigente | `tests/test_completion_powershell.py:187-197`: `subprocess.run` de `pwsh` y `assert returncode == 0` sin reintento; el módulo va en el pase paralelo (`ci.yml:305-307`), no en `real_io`, y por eso no tiene el reintento de `scripts/ci_pytest_retry.sh` | S | T30 (`ci.yml`) | T50 |
| 10 | Test intermitente: `test_bridge_against_real_daemon_app` en Windows | Vigente (no reproducido) | `tests/test_desktop_bridge.py:108-120` (`set(responses) == {1,2,3}`) y `real_daemon` (`:60-72`): `ConnectionResetError [WinError 10054]`; sospechas: el puente no espera las tres respuestas antes de cerrar o el daemon de prueba se sirve antes de estar listo (`server.started`) | S | T8 (`desktop_bridge.py`), T27 | T49 |
| 11 | El mod reescribe `hook-failures.jsonl` entero en `readRecordLost` | Vigente | `mod/read.js:607-640`: lee todo el fichero y lo reescribe con `$.fs.write` (`:630-636`); los hooks añaden bajo cerrojo con `hook_common.append_line` (`hook_common.py:312`). `register.js` se genera con `scripts/build_mod.py` | M | T10, T24, T25 (`mod/`, `hook_entry.py`) | T55 |
| 12 | Aviso de foco de `local_summarize`: «## término» seguido solo de «### sub» sigue avisando | Vigente | `server.py:7809-7829` (`_without_bare_headings`): el cuerpo propio llega «hasta el siguiente encabezado de cualquier nivel» (`:7816`), así que `## t` + `### sub` con texto cuenta 0 palabras; lo usa `_focus_missing` (`:7841-7862`). Distinto de REQ-003 (título corto), que no cubre subtítulos hijos | S | T7 (`server.py`, `grounding.py`, `sections.py`) | T54 |
| 13 | El prefiltro del mod manda al clasificador `git commit`/`gh pr create` con heredoc que nombra un `.md` | Vigente | `mod/read.js:105` (`READ_CHAINING` ya admite `\n`, `(` y `` ` `` tras el #603) y `:234`; `readWords` (`:241-247`) parte el comando entero, incluido el cuerpo del heredoc o del argumento entre comillas. Hay que quitar heredocs y textos entrecomillados antes de decidir, con el mismo corpus en `read_classifier.py` | M | T10 (`read.js`, `read_classifier.py`), T24, T25 | T55 |
| 14 | El log de uso marca como «main» las llamadas del mod: escribir `caller_kind` «mod» | Vigente | `attribution.py:238` y `:333` escriben solo `main`/`subagent`; `caller_column` (`:630-650`) ya separa por el prefijo `toolu_plugin_`. **Trampa**: `valuation._thread` (`valuation.py:56-58`), `cost.py:62,204` y `recompute.py:186` aceptan solo `cost.THREADS`; un valor `mod` caería al «fallback» y cambiaría el precio de la llamada | M | T20 (`attribution.py`, `hook_entry.py`, `server.py`), T10/T15/T17 (`web/metrics.py`, `cost.py`) | T56 |
| 15 | La telemetría de hooks no rota | Vigente | Escritor: `hook_common.py:361` y `:460` (un solo fichero `LD_HOOK_TELEMETRY_LOG`); lectores: `web/metrics.py:900`, `:1414`, `:1439`, `scripts/measure_adoption.py:104-105`, `checks.py:2762`; `config.py:246-247`. Sin rotación (el log de uso sí: `server.py:979`, `usage-AAAAMM.jsonl`) | L | T10, T19, T22 (`hook_common.py`), T20 (`measure_adoption.py`), T17 (`web/metrics.py`) | T57 |
| 16 | `doctor` en la Mac: clientes de prueba, sello viejo, restos con nombres antiguos y credencial en dos servicios del Llavero | Vigente | `checks.py:744-775` (`_probe_clients_observed`: agrupa por nombre, no aparta clientes de prueba ni versiones viejas); sello de `install-state.json` (`checks.py:3415`, T6 solo añade `first_at`); restos `atribucion-*`, `coste-agregados`, `enfriamiento*` sin aviso (`legacy_names.py:118-161` los lee para siempre, `checks.py:2784` solo mira `….retired-names.bak`); servicios `local-delegate-remote` frente a `local-delegate-api-key` (`keychain.py:27-31`, `token_source.py:23`); el LaunchAgent lo escribirá T18, hoy el producto no genera ninguno (no hay `plist` en `src/`) | L | T6, T8, T16, T18, T24 (`checks.py`, `install_state.py`) | T58, prueba en la Mac a «Para Yohan» |
| 17 | Ventana de prueba automática para clientes de prueba y para las llamadas que lanza el propio CLI | Vigente | `attribution.TEST_CLIENTS = {"mcp": "tests"}` (`attribution.py:53`) y `test_reason` (`:590-605`) solo conocen el cliente `mcp`; `probe`, `t` y `mcp-remote-fallback-test` pasan como uso. Las filas sin cliente salen de llamadas del propio CLI | M | T14 (CLI `summarize`…), T56 (`attribution.py`) | T59 |
| 18 | Arreglos locales de la Mac tras la auditoría del 2026-11-09 | Vigente, **solo Yohan** | Son diez acciones en la Mac («no lo hace el producto»): `recompute-cost`, un solo servicio del Llavero, `LOCAL_DELEGATE_BASE_URL` en un sitio, quitar `LD_HOOK_TELEMETRY_LOG` del lanzador y archivar el log de 18 MB, decidir `LD_HOOK_READ_BLOCK`, versión de `mcp-remote`, stderr fuera de `/tmp`, borrar restos, `gh auth refresh -s read:project`, y quitar `local_*` de agentes ajenos | S (preparar la lista) | T41 (lista «Para Yohan») | T61 (insumo de T41) |
| 19 | Catalogar los ~30 textos viejos de `scripts/measure_adoption.py` (es/en) | Vigente | `scripts/measure_adoption.py` (437 líneas) importa `i18n` del paquete (`:45`) pero conserva literales en español sin pasar por el catálogo; `scripts/script_i18n.py` es la vía de los scripts sin paquete | S | T20 (`measure_adoption.py`) | T60 |

## 2. Agrupación

- **Tests intermitentes** (2, 7, 10): T49; el de `pwsh` (9) va aparte (T50) porque es de `ci.yml` y espera a T30.
- **Mod** (11, 13): ambos en `mod/read.js`: una sola tarea, T55.
- **Atribución** (14) y **ventana de prueba** (17) comparten `attribution.py`: dos tareas en serie (T56, T59).
- **Telemetría** (15) y **catálogo de `measure_adoption.py`** (19) comparten `measure_adoption.py`: T60 antes de T57.
- Lo de la **Mac** (16, 18) se prepara en código (T58, T61); la prueba real va a «Para Yohan».
- Las **ya arregladas** (1, 4, 6) no llevan código: T62 reúne la evidencia para T40.

## 3. Requisitos (para `spec.md`, formato `- **REQ-NNN**`)

- **REQ-055** — `test_a_ttl_counts_from_request_end` no depende de la carga: la descarga se espera por condición con tope (no una ventana fija de 4,4 s), la cota inferior (no se descarga antes del `ttl` desde el fin de la petición) se conserva y la superior se mide contra el reloj del propio fake o con margen explícito; sigue discriminando (un fake que descarga antes de tiempo lo hace fallar).
  - Request: "ponernos al día con las tareas pendientes" (tarjeta «El test test_a_ttl_counts_from_request_end falla con la máquina cargada»)
  - Verify: test tests/test_fake_llamaswap.py (con un caso negativo que descarga antes y debe fallar)
- **REQ-056** — `test_install_over_a_034_retires_anotar_llamada_and_registers_record_call` se repite con `-n 2` y orden aleatorio; si falla, se corrige el estado compartido (HOME, temporales, variables de entorno) y se anota la causa; si no se reproduce tras 30 repeticiones se cierra como no reproducido con la evidencia, sin tocar código.
  - Request: "ponernos al día con las tareas pendientes" (tarjeta «Test intermitente: test_install_over_a_034…»)
  - Verify: cmd `pesado.sh uv run pytest tests/test_install.py -k 034 -n 2 --count 30` (o bucle) anotado en verification.md
- **REQ-057** — `test_bridge_against_real_daemon_app` no corta la sesión antes de recibir las tres respuestas: el puente (o el arnés de prueba) espera cada respuesta o el cierre ordenado, y un `ConnectionResetError` de una petición ya contestada no pierde respuestas; el daemon de prueba se da por listo con una petición real, no solo con `server.started`.
  - Request: "ponernos al día con las tareas pendientes" (tarjeta «Test intermitente: test_bridge_against_real_daemon_app en Windows»)
  - Verify: test tests/test_desktop_bridge.py (20 corridas seguidas en Windows sin fallo)
- **REQ-058** — Los tests de `tests/test_completion_powershell.py` toleran una caída de `pwsh` al arrancar: si el proceso muere antes de ejecutar el script (código negativo o excepción de .NET en stderr) se reintenta una vez y el reintento queda registrado; un fallo del script (código positivo o aserción) no se reintenta. La causa probable (LANG `es_ES.UTF-8` con .NET 10) se prueba forzando `LANG=C.UTF-8` solo en el subproceso `pwsh` y se anota cuál de las dos vías basta.
  - Request: "ponernos al día con las tareas pendientes" (tarjeta «Test intermitente: pwsh se cae al arrancar en test-lang-es»)
  - Verify: test tests/test_completion_powershell.py (con un `pwsh` simulado que muere una vez y otro que falla de verdad)
- **REQ-059** — Las tarjetas que la investigación halló ya arregladas («El panel no separa las delegaciones…», «El job lint se cancela instalando el navegador…», «Jobs de macOS que arrancan sin ejecutar ningún paso…») pasan a «Hecho» con su evidencia (fichero:línea y un test o corrida que lo muestra) en `evidence/backlog-deuda-arregladas.md`; no se añade código.
  - Request: derived: Yohan decidió el 2026-11-29 añadir al mismo PR la deuda del Backlog; la investigación comprobó que tres ya están resueltas
  - Verify: review de `evidence/backlog-deuda-arregladas.md` contra el código
- **REQ-060** — Ningún programa del sistema se lanza por nombre suelto: `nvidia-smi`, `typeperf`, `tasklist`, `powershell`, `claude`, `schtasks`, `launchctl` y `systemctl` se resuelven con `autostart.which_absolute` (o, en Windows, `%SystemRoot%\System32`) antes de lanzarlos; si no se encuentran, el sitio devuelve «no disponible» como hoy. Un test recorre el código y falla si un `subprocess` recibe una lista cuyo primer elemento es un literal sin ruta (salvo una lista de excepciones con motivo, p. ej. `/usr/bin/security`, `sys.executable`).
  - Request: "ponernos al día con las tareas pendientes" (tarjeta «Otros programas que se lanzan por nombre suelto…»)
  - Verify: test tests/test_no_bare_executables.py
- **REQ-061** — `path_rules.check` no resuelve de nuevo las ~35 rutas base en cada llamada: las formas resueltas de las bases se guardan por `(HOME, APPDATA, PROGRAMDATA, log_dir, deny_paths, llamaswap_config)` con vida corta (decena de segundos) para que un enlace simbólico creado después se vea; el resultado de `check` es idéntico al actual en el corpus de `tests/test_path_rules*.py`; una llamada típica baja de ~6,3 ms a menos de 1 ms medido en Windows con el mismo método de la tarjeta. El módulo sigue siendo solo biblioteca estándar (lo importan los hooks).
  - Request: "ponernos al día con las tareas pendientes" (tarjeta «La comprobación de rutas protegidas resuelve ~35 rutas base en cada llamada»)
  - Verify: test tests/test_path_rules_cache.py (igualdad con y sin caché, caducidad, cambio de HOME); cmd micro-medida anotada en verification.md
- **REQ-062** — `doctor` y `local_status` avisan (nunca bloquean) cuando `LOCAL_DELEGATE_WEB_HOST` no es loopback y no hay token del panel, con la corrección concreta; y el arranque de desarrollo `python -m local_delegate.web.metrics` se niega a escuchar fuera de loopback sin token (en loopback sigue como hoy).
  - Request: "ponernos al día con las tareas pendientes" (tarjeta «doctor y local_status no avisan de configuraciones peligrosas o mal escritas»)
  - Verify: test tests/test_config_warnings.py
- **REQ-063** — Un valor numérico mal escrito en una variable de entorno de `config` (`LOCAL_DELEGATE_TIMEOUT=30s`) sigue usando el defecto, pero `config` guarda la lista de variables ignoradas (nombre y razón, sin el valor si la variable se llama `*KEY*`, `*TOKEN*` o `*PASSWORD*`) y `doctor` y `local_status` la muestran como aviso con el valor que se usa.
  - Request: "ponernos al día con las tareas pendientes" (misma tarjeta)
  - Verify: test tests/test_config_warnings.py
- **REQ-064** — El aviso de foco de `local_summarize` no se dispara cuando un encabezado de nivel 2 con el término del foco solo tiene debajo subtítulos de nivel inferior con texto: el cuerpo del encabezado cuenta también el de sus subtítulos hijos hasta el siguiente encabezado de su mismo nivel o superior; un encabezado sin texto debajo ni en sus hijos sigue sin contar (#593 intacto).
  - Request: "ponernos al día con las tareas pendientes" (tarjeta «Aviso de foco de local_summarize: «## término» seguido solo de «### sub» sigue avisando»)
  - Verify: test tests/test_focus_heading_children.py; tests de #593 intactos
- **REQ-065** — El mod no reescribe `hook-failures.jsonl`: `readRecordLost` pide la línea al lado Python (`hook record-failure`, y al daemon si está, con `POST /api/hook/record-failure`) que la añade con `append_line` bajo cerrojo, conservando el tope de tamaño y el formato actual (`ts`, `hook`, `error`, `decision`, sin ruta ni contenido); si ninguna vía responde, queda solo la línea de depuración. Dos escritores a la vez no pierden líneas.
  - Request: "ponernos al día con las tareas pendientes" (tarjeta «El mod reescribe hook-failures.jsonl entero en readRecordLost…»)
  - Verify: test tests/test_mod_record_lost.py (con dos procesos que añaden a la vez) y tests/test_mod_static.py
- **REQ-066** — El prefiltro del mod (y el clasificador de Python, con el mismo corpus) ignora el texto de un heredoc y de los argumentos entrecomillados al decidir si un comando lee un fichero: `git commit -m "$(cat <<'EOF' … CHANGELOG.md … EOF)"` y `gh pr create --body "… X.md …"` no llegan al clasificador; `cat CHANGELOG.md` y `cd d` + salto de línea + `cat ../CHANGELOG.md` siguen clasificándose (no se pierde ninguno del corpus actual).
  - Request: "ponernos al día con las tareas pendientes" (tarjeta «El prefiltro del mod manda al clasificador git commit/gh pr create con heredoc…»)
  - Verify: test tests/test_read_prefilter_heredoc.py (paridad Python y JS)
- **REQ-067** — Cada fila nueva del log de uso de una llamada del mod lleva `caller_kind: "mod"` (con `caller_src` del hook); `attribution.caller_column`, la valoración (`valuation._thread`), el coste (`cost.py`), el recálculo y los medidores de `scripts/` siguen dando los mismos resultados que con el prefijo `toolu_plugin_`: una función única (`attribution.thread_of(row)`) devuelve `main` para una fila `mod` y la usan todos los lectores. Una fila vieja sin el valor sigue contándose por el prefijo.
  - Request: "ponernos al día con las tareas pendientes" (tarjeta «El log de uso marca como «main» las llamadas del mod…»)
  - Verify: test tests/test_caller_kind_mod.py (precios y columnas idénticos antes y después en un log sintético mixto)
- **REQ-068** — La telemetría de hooks rota por mes como el log de uso: el escritor añade a `telemetry-AAAAMM.jsonl` junto al fichero configurado en `LD_HOOK_TELEMETRY_LOG` (el nombre configurado sirve de base; el valor de la variable no cambia) bajo el cerrojo de `append_line`, solo con biblioteca estándar; el fichero único antiguo sigue leyéndose.
  - Request: "ponernos al día con las tareas pendientes" (tarjeta «La telemetría de hooks no rota…»)
  - Verify: test tests/test_hook_telemetry_rotation.py
- **REQ-069** — Los lectores de la telemetría de hooks (panel, `doctor`, `scripts/measure_adoption.py`, `scripts/measure_hook_latency.py`) leen el fichero antiguo y los meses que toca el intervalo pedido (`from`/`to`), sin recorrer los demás; sin intervalo, todos. Un fichero mensual ilegible se salta con aviso y no tumba el panel.
  - Request: "ponernos al día con las tareas pendientes" (misma tarjeta)
  - Verify: test tests/test_hook_telemetry_rotation.py (un mes sin leer no se abre: se cuenta con un `open` simulado)
- **REQ-070** — `doctor` (check de clientes observados) aparta los clientes de prueba conocidos (`probe`, `t`, `mcp-remote-fallback-test` y los de `attribution.TEST_CLIENTS`) en una línea aparte y resume las versiones antiguas de un mismo cliente (`mcp-remote` ×6) en una sola entrada con el número de versiones; sigue siendo informativo (nunca `warn`).
  - Request: "ponernos al día con las tareas pendientes" (tarjeta «doctor en la Mac: clientes de prueba como «observados»…»)
  - Verify: test tests/test_doctor_mac_audit.py
- **REQ-071** — `doctor` avisa cuando el sello de `install-state.json` (versión y fecha de la última instalación) no coincide con la versión instalada y dice el comando que lo refresca (`local-delegate install` o `update`); el sello se refresca en `update`/`install` aunque la configuración no cambie (conserva `first_at` de REQ-020).
  - Request: "ponernos al día con las tareas pendientes" (misma tarjeta)
  - Verify: test tests/test_doctor_mac_audit.py
- **REQ-072** — `doctor` avisa de los restos con nombres antiguos que siguen en la carpeta de datos (`atribucion-*.json`, `coste-agregados.json`, `enfriamiento.json` y su `.lock`, `enfriamiento-eventos.jsonl`, según `legacy_names`) cuando ya existe el fichero con el nombre nuevo, con su tamaño y el comando para archivarlos (`local-delegate doctor --archive-legacy`, que los mueve a una carpeta fechada, nunca los borra); sin el nombre nuevo no avisa (lo está leyendo la migración).
  - Request: "ponernos al día con las tareas pendientes" (misma tarjeta)
  - Verify: test tests/test_doctor_mac_audit.py
- **REQ-073** — En macOS, `doctor` detecta la credencial del backend en dos servicios del Llavero (`local-delegate-remote` y `local-delegate-api-key`) con valores distintos, o solo en el servicio que no lee el daemon, y lo avisa sin mostrar valores; el LaunchAgent que escribe `service install` (T18) manda stderr y stdout a `~/Library/Logs/local-delegate/` y no a `/tmp`; probado con `runner` simulado, la prueba real queda en «Para Yohan».
  - Request: "ponernos al día con las tareas pendientes" (misma tarjeta)
  - Verify: test tests/test_doctor_mac_audit.py (Llavero simulado)
- **REQ-074** — Las llamadas de los clientes de prueba conocidos (`probe`, `t`, `mcp-remote-fallback-test`) cuentan como `tests` en `attribution.test_reason`, la regla única de «esto es una prueba»: no entran al panel, al coste ni a las mediciones, igual que el cliente `mcp` de los scripts. La lista vive en una constante con su motivo y la usa también `doctor` (REQ-070).
  - Request: "ponernos al día con las tareas pendientes" (tarjeta «Ventana de prueba automática para clientes de prueba…»)
  - Verify: test tests/test_auto_test_window.py
- **REQ-075** — Las delegaciones que lanza el propio CLI por su cuenta (`doctor`, `benchmark`, `setup --detect` y otros autodiagnósticos; no los subcomandos `summarize`, `commit-msg` y `lint-summary` de REQ-021, que son uso real del usuario) llevan un cliente propio (`local-delegate-cli`) y cuentan como `tests`; las filas históricas sin cliente no se tocan (la Mac las marca con `test-window add`, en «Para Yohan»).
  - Request: "ponernos al día con las tareas pendientes" (misma tarjeta)
  - Verify: test tests/test_auto_test_window.py
- **REQ-076** — Los textos en español de `scripts/measure_adoption.py` (unos 30) pasan al catálogo `resources/i18n/{es,en}/` y el script los lee con `script_i18n.t`; la salida en español no cambia (prueba de igualdad con la corrida anterior sobre un log de ejemplo) y la salida en inglés sale con `LOCAL_DELEGATE_LANG=en`.
  - Request: "ponernos al día con las tareas pendientes" (tarjeta «Catalogar los ~30 textos viejos de scripts/measure_adoption.py (es/en)»)
  - Verify: test tests/test_measure_adoption_i18n.py
- **REQ-077** — Lo de la Mac que no puede hacer el producto queda en `evidence/para-yohan-mac.md` con pasos concretos y sin datos privados (los diez arreglos de la tarjeta «Arreglos locales de la Mac…», más la prueba real del LaunchAgent, el Llavero y el `doctor` de REQ-070 a REQ-073) y T41 lo incorpora a `evidence/para-yohan.md`; la tarjeta queda en «Por hacer» con la nota de que espera a Yohan.
  - Request: derived: la tarjeta lo declara «no lo hace el producto» y Yohan decidió que lo que depende de la Mac se prepara y la prueba va a «Para Yohan»
  - Verify: review de `evidence/para-yohan-mac.md`
- **REQ-078** — La deuda del Backlog no rompe lo hecho: cada tarea empieza por el test que debe fallar (si pasa sin el arreglo se cierra como no reproducido con la evidencia); los tests existentes quedan intactos salvo lo que un REQ cambia a propósito; hay una revisión de resultado de solo lectura del bloque (T63) y la suite completa pasa con `-n 2`.
  - Request: derived: regla «un fix no rompe otra cosa» y el punto de control por bloque del plan
  - Verify: review de `review.md` (T63) y `pesado.sh uv run pytest -n 2`
- **REQ-079** — Al cerrar, las tarjetas de deuda resueltas (REQ-055 a REQ-076) pasan a «Hecho» y cada una cita su commit; las que no se pudieron reproducir (REQ-056, REQ-057) pasan a «Hecho» con la evidencia de no reproducido solo si T49 la deja anotada, y si no vuelven a «Por hacer».
  - Request: derived: orden de cerrar el board de REQ-048 extendida a la deuda añadida
  - Verify: cmd `gh project item-list` en T40

## 4. Tareas (para `plan.md`, formato de «Ordered tasks»)

- [ ] T49 — Tres tests intermitentes: reloj del fake de llama-swap, estado compartido del test de instalación sobre una 0.34.0 y respuestas del puente (REQ-055, REQ-056, REQ-057)
  - Files or modules: tests/test_fake_llamaswap.py, tests/fake_llamaswap.py, tests/test_install.py, tests/test_desktop_bridge.py, src/local_delegate/desktop_bridge.py (solo si la causa está en el puente)
  - Verification: cada test falla antes con el defecto reproducido o se documenta «no reproducido»; `pesado.sh uv run pytest tests/test_fake_llamaswap.py tests/test_install.py tests/test_desktop_bridge.py -n 2` 20 veces seguidas en verde; caso negativo del fake que descarga antes de tiempo
  - Agente: Sonnet/medium — causa por medir primero; tres tests sin relación entre sí
  - Estimación: 5 h
  - Depends on: T6, T8
- [ ] T50 — `pwsh` que muere al arrancar en `test-lang-es`: reintento solo de la caída de arranque y `LANG=C.UTF-8` en el subproceso (REQ-058)
  - Files or modules: tests/test_completion_powershell.py, .github/workflows/ci.yml (solo si hace falta mover el módulo a `real_io`)
  - Verification: tests con un `pwsh` simulado; `scripts/ci_gate.py` y `tests/test_ci_gate.py` intactos; el cambio de `ci.yml` pasa `tests/test_ci_gate.py`
  - Agente: Sonnet/medium — acotado, con la hipótesis ya escrita en la tarjeta
  - Estimación: 2,5 h
  - Depends on: T30
- [ ] T51 — Programas del sistema lanzados con ruta absoluta (REQ-060)
  - Files or modules: src/local_delegate/autostart.py, src/local_delegate/server.py, src/local_delegate/web/sysinfo.py, src/local_delegate/benchmark.py, src/local_delegate/install.py, src/local_delegate/claude_plugin.py, src/local_delegate/update.py, tests/test_no_bare_executables.py
  - Verification: tests/test_no_bare_executables.py (recorre el código); tests de `update`, `install`, `sysinfo` y `benchmark` intactos; en Windows `doctor` y el panel siguen viendo la GPU
  - Agente: Sonnet/medium — cambio repetido en muchos sitios con una función que ya existe
  - Estimación: 6 h
  - Depends on: T17, T20, T25
- [ ] T52 — Caché con caducidad corta de las bases resueltas de `path_rules` (REQ-061)
  - Files or modules: src/local_delegate/resources/hooks/path_rules.py, src/local_delegate/path_guard.py, tests/test_path_rules_cache.py
  - Verification: tests/test_path_rules_cache.py; los tests de reglas de rutas existentes intactos; micro-medida antes y después (objetivo menor de 1 ms) anotada en verification.md; la revisión T37 de seguridad mira la caducidad
  - Agente: Sonnet/medium — pieza pequeña pero de seguridad: el caché nunca puede dejar pasar una ruta protegida
  - Estimación: 3 h
  - Depends on: T10
- [ ] T53 — `doctor` y `local_status` avisan de host fuera de loopback sin token y de números mal escritos; el arranque de desarrollo del panel exige token fuera de loopback (REQ-062, REQ-063)
  - Files or modules: src/local_delegate/config.py, src/local_delegate/checks.py, src/local_delegate/server.py (solo `local_status`), src/local_delegate/web/metrics.py (solo el bloque `__main__`), src/local_delegate/resources/i18n/es/doctor.json, src/local_delegate/resources/i18n/en/doctor.json, src/local_delegate/resources/i18n/es/mcp.json, src/local_delegate/resources/i18n/en/mcp.json, tests/test_config_warnings.py
  - Verification: tests/test_config_warnings.py; `tests/test_env_empty*.py` (variables vacías) intactos; `doctor` real en esta PC sin avisos nuevos con la config actual
  - Agente: Sonnet/medium — defecto localizado con causa y ficheros
  - Estimación: 6 h
  - Depends on: T8, T16, T17
- [ ] T54 — Foco de `local_summarize`: el cuerpo de un encabezado cuenta el de sus subtítulos hijos (REQ-064)
  - Files or modules: src/local_delegate/server.py (solo `_without_bare_headings`), tests/test_focus_heading_children.py
  - Verification: tests/test_focus_heading_children.py; tests de #593 y `tests/test_summarize_grounding*.py` intactos; caso añadido a la batería de fidelidad
  - Agente: Sonnet/medium — función de 20 líneas con casos claros; se ata a la batería de T1
  - Estimación: 2 h
  - Depends on: T7
- [ ] T55 — Mod: `readRecordLost` sin reescribir el fichero y prefiltro que ignora heredocs y textos entrecomillados (REQ-065, REQ-066)
  - Files or modules: src/local_delegate/resources/claude-plugin/local-delegate/mod/read.js, src/local_delegate/hook_entry.py, src/local_delegate/resources/hooks/read_classifier.py, src/local_delegate/web/metrics.py (solo el endpoint nuevo), tests/test_mod_record_lost.py, tests/test_read_prefilter_heredoc.py, tests/test_mod_static.py
  - Verification: los dos tests nuevos; `python scripts/build_mod.py` y `tests/test_mod_static.py` en verde; corpus de clasificación sin pérdidas; el mod real se prueba en T47 (diálogo de lectura grande)
  - Agente: Sonnet/medium — mod con plan claro y paridad Python/JS que ya tiene corpus
  - Estimación: 7 h
  - Depends on: T10, T24, T25
- [ ] T56 — `caller_kind: "mod"` en la fila del log de uso con una sola función para el hilo (REQ-067)
  - Files or modules: src/local_delegate/attribution.py, src/local_delegate/hook_entry.py, src/local_delegate/cost.py, src/local_delegate/valuation.py, src/local_delegate/recompute.py, src/local_delegate/web/metrics.py, scripts/measure_plugin_adoption.py, tests/test_caller_kind_mod.py
  - Verification: tests/test_caller_kind_mod.py (log sintético mixto: mismas columnas y mismos precios que con el prefijo); tests de `test_codex_attribution.py`, valoración y coste intactos; la fila nueva se ve en T47
  - Agente: Opus/medium — un valor nuevo en un campo que leen seis sitios y que puede cambiar precios sin avisar
  - Estimación: 5 h
  - Depends on: T20, T26
- [ ] T57 — Telemetría de hooks por meses: escritor, lectores y compatibilidad con el fichero único (REQ-068, REQ-069)
  - Files or modules: src/local_delegate/resources/hooks/hook_common.py, src/local_delegate/config.py, src/local_delegate/checks.py, src/local_delegate/web/metrics.py, scripts/measure_adoption.py, scripts/measure_hook_latency.py, tests/test_hook_telemetry_rotation.py
  - Verification: tests/test_hook_telemetry_rotation.py (un mes fuera del intervalo no se abre); tests de telemetría y del panel de hooks intactos; el hook instalado se prueba en T47 (regla: hooks se prueban INSTALADOS)
  - Agente: Sonnet/medium — escritor stdlib y cuatro lectores con plan claro
  - Estimación: 7 h
  - Depends on: T19, T22, T56, T60
- [ ] T58 — `doctor` de la Mac: clientes de prueba aparte, sello viejo, restos con nombres antiguos y credencial en dos servicios; log del LaunchAgent en `~/Library/Logs` (REQ-070, REQ-071, REQ-072, REQ-073)
  - Files or modules: src/local_delegate/checks.py, src/local_delegate/install_state.py, src/local_delegate/legacy_names.py, src/local_delegate/keychain.py, src/local_delegate/clients.py, src/local_delegate/cli.py, src/local_delegate/resources/i18n/es/doctor.json, src/local_delegate/resources/i18n/en/doctor.json, tests/test_doctor_mac_audit.py
  - Verification: tests/test_doctor_mac_audit.py con Llavero y `runner` simulados y con la forma real del fichero `clients.jsonl` pedida a Yohan antes de darlo por bueno (regla de #511); `doctor` real en esta PC sin falsos avisos; en la Mac, «Para Yohan»
  - Agente: Opus/medium — varios sondeos de `doctor` con datos reales de la Mac que no se pueden reproducir aquí
  - Estimación: 9 h
  - Depends on: T6, T16, T18, T24, T53, T59
- [ ] T59 — Ventana de prueba automática: clientes de prueba conocidos y llamadas de autodiagnóstico del CLI (REQ-074, REQ-075)
  - Files or modules: src/local_delegate/attribution.py, src/local_delegate/clients.py, src/local_delegate/cli.py, src/local_delegate/benchmark.py, tests/test_auto_test_window.py
  - Verification: tests/test_auto_test_window.py; `tests/test_test_windows*.py` y los de atribución intactos; log temporal (`LOCAL_DELEGATE_LOG`), nunca el real
  - Agente: Sonnet/medium — regla única que ya existe (`test_reason`) y una constante nueva
  - Estimación: 5 h
  - Depends on: T14, T56
- [ ] T60 — Catálogo es/en de los textos de `scripts/measure_adoption.py` (REQ-076)
  - Files or modules: scripts/measure_adoption.py, src/local_delegate/resources/i18n/es/scripts.json, src/local_delegate/resources/i18n/en/scripts.json, tests/test_measure_adoption_i18n.py
  - Verification: tests/test_measure_adoption_i18n.py (salida en español idéntica a la corrida anterior); `tests/test_script_i18n.py` intacto
  - Agente: Haiku/medium — traducción y paso mecánico de literales a claves
  - Estimación: 3 h
  - Depends on: T20
- [ ] T61 — Lista de la Mac «Para Yohan»: diez arreglos locales y pruebas reales de REQ-070 a REQ-073 (REQ-077)
  - Files or modules: .sdd/changes/puesta-al-dia-board-2026-11/evidence/para-yohan-mac.md
  - Verification: review: cada paso es un comando o una acción concreta, sin secretos ni rutas privadas, y cita la tarjeta por su título
  - Agente: Haiku/medium — redacción de pasos con la tarjeta delante
  - Estimación: 2 h
  - Depends on: T58
- [ ] T62 — Evidencia de las tarjetas ya arregladas y preparación del cierre de la deuda para T40 (REQ-059, REQ-079)
  - Files or modules: .sdd/changes/puesta-al-dia-board-2026-11/evidence/backlog-deuda-arregladas.md
  - Verification: para cada una de las tres, fichero:línea y un test o corrida que lo muestra; `scripts/check_main.py` no necesario
  - Agente: Haiku/medium — recopilar evidencia ya localizada en la sección 1
  - Estimación: 1,5 h
  - Depends on: none
- [ ] T63 — Revisión de resultado del bloque «deuda del Backlog» (T49 a T62) (REQ-078)
  - Files or modules: .sdd/changes/puesta-al-dia-board-2026-11/review.md (solo lectura del código)
  - Verification: revisor `standard` de solo lectura: cada REQ-055 a REQ-079 con su evidencia; los hallazgos confirmados vuelven a su tarea como commit antes de T37
  - Agente: Opus/medium — revisión adversarial de seguridad (T52, T55) y de efectos laterales (T56)
  - Estimación: 3 h
  - Depends on: T49, T50, T51, T52, T53, T54, T55, T56, T57, T58, T59, T60, T61, T62

## 5. Olas propuestas (nuevas, entre la ola 20 y la 21)

El plan actual llega a la ola 20 (T34, T48) y la ola 21 es la revisión final T37. La deuda entra
**entre las dos**, para que la revisión final la vea. Cada ola tiene a lo sumo 2 agentes con código.

| Ola | Tareas | Ficheros que podrían chocar y cómo se evita |
| --- | --- | --- |
| 20a | T49, T52 | tests y `desktop_bridge.py` en T49; `path_rules.py` y `path_guard.py` en T52 |
| 20b | T50, T54 | `ci.yml` y el test de `pwsh` en T50; `server.py` (solo `_without_bare_headings`) en T54 |
| 20c | T56, T60 | `attribution.py`, `cost.py`, `valuation.py`, `recompute.py`, `web/metrics.py`, `hook_entry.py` en T56; `scripts/measure_adoption.py` y el catálogo en T60 |
| 20d | T55, T59 | `mod/read.js`, `hook_entry.py` (otra función), `read_classifier.py`, endpoint en `web/metrics.py` en T55; `attribution.py` (otra función), `clients.py`, `cli.py`, `benchmark.py` en T59; `hook_entry.py` y `attribution.py` no se tocan a la vez porque T56 ya terminó |
| 20e | T53, T62 | `config.py`, `checks.py`, `server.py` (`local_status`), `web/metrics.py` (`__main__`) en T53; T62 solo `evidence/` |
| 20f | T57, T51 | `hook_common.py`, `config.py`, `checks.py`, `web/metrics.py`, `measure_adoption.py` en T57; `server.py`, `install.py`, `update.py`, `benchmark.py`, `sysinfo.py`, `claude_plugin.py` en T51 (ficheros distintos de T57, salvo `checks.py`/`config.py` que T51 no toca) |
| 20g | T58, T61 | `checks.py`, `install_state.py`, `legacy_names.py`, `keychain.py`, `cli.py` en T58; T61 solo `evidence/` (empieza cuando T58 fija los nombres de avisos; si no, va tras T58 en la misma ola, en serie) |
| 20h | T63 | revisión final del bloque, solo lectura (hallazgos vuelven a sus tareas antes de la ola 21) |

Dependencias que fijan el orden: T6, T8, T10, T14, T16, T17, T18, T19, T20, T22, T24, T25, T26 y
T30 deben estar hechas antes de 20a; la única cadena interna es T56 -> T59 -> T58, T60 -> T57 y
T53 -> T58.

## 6. Efecto en el plan

- **Horas**: tareas T49 a T63 suman 67,5 h de agente (T49 5, T50 2,5, T51 6, T52 3, T53 6, T54 2,
  T55 7, T56 5, T57 7, T58 9, T59 5, T60 3, T61 2, T62 1,5, T63 3) y unas 44,5 h de reloj con dos
  agentes (5 + 2,5 + 5 + 7 + 6 + 7 + 9 + 3). El plan pasaría de ~237 h de agente a ~305 h y de
  ~132 h de reloj a ~177 h.
- **Otras tareas que deben anotar la deuda**: T37 (revisión final) incluye T52 y T55 en la revisión
  de seguridad; T40 mueve las tarjetas (REQ-059, REQ-079); T41 incorpora `para-yohan-mac.md`;
  T47 (prueba en vivo repetida) añade: fila de un llamada del mod con `caller_kind: "mod"`,
  telemetría escribiendo `telemetry-AAAAMM.jsonl` con el hook instalado, y una lectura grande por
  el mod con `hook-failures.jsonl` sin pérdidas.
- **Riesgos**: T56 es el de más efecto lateral (cambia un campo que leen precios y columnas);
  T52 es de seguridad (la caducidad del caché decide si un enlace nuevo se ve); T58 depende de datos
  reales de la Mac. Las tres cuentan con Opus/medium o revisión específica.
- **Decisiones que tomé sin preguntar** (reversibles en la revisión del borrador): los subcomandos
  de T14 no se marcan como prueba (REQ-075); la rotación de la telemetría toma el nombre
  configurado como base y no cambia el valor de `LD_HOOK_TELEMETRY_LOG`; `caller_kind: "mod"` se
  traduce a `main` en valoración y coste.
