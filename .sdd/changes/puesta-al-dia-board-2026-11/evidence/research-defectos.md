# Defectos menores y tarjetas técnicas: estado en `main` 0.56.0

Investigación de solo lectura, 2026-11-29 22:34 (hora de Uruguay), `main` en `14cab532`.
Las líneas son las de hoy (las de las tarjetas eran de la 0.41.1 y se movieron).
0 llamadas `local_*`: MCP desactivado para esta tarea (el encargo lo prohibía). No se corrió ningún test.

Leyenda: **Vigente** = el defecto sigue en el código; **Arreglado** = ya no está; **En parte** = se
arregló una parte. Tamaño: S < 1 h, M medio día, L más. «Usuario/Mac»: si hace falta una decisión
del usuario, una prueba en la Mac o una prueba en vivo.

## 1. Defectos menores del daemon y el panel (3)

| Defecto | Estado | Causa (fichero:línea) | Tam. | Riesgo | Usuario/Mac |
|---|---|---|---|---|---|
| Token, Basic o cookie con caracteres no ASCII dan 500 en vez de 401 | Vigente | `web/auth.py:113` y `:160` (`secrets.compare_digest` con `str`) | S | Bajo | No |
| La cookie de sesión vale para cualquier puerto de localhost | En parte | El CSRF de `record-read` ya está cerrado (`web/metrics.py:1326-1331`: rechaza `Origin` y exige `application/json`). Sigue: la cookie sin aislar el puerto (`web/auth.py:181-193`), el docstring que promete de más (`auth.py:190`) y `POST /api/llamaswap/watch` (`metrics.py:1269`) acepta la cookie sin mirar `Origin` | S-M | Medio: un control de `Origin` mal hecho tumba el panel por la tailnet (`https://*.ts.net`) | Prueba en navegador, local y por la tailnet |
| La banda de las líneas de `record-read` usa el entorno del daemon | Vigente | `resources/hooks/suggest_delegate_read.py:487` (`os.environ`), `hook_entry.py:99` (`RECORD_ENV` sin `LD_HOOK_READ_STRONG_KB`); hay que tocar también la lista del mod que ata `test_mod_static.py` | S | Bajo | No |

## 2. Defectos menores de las tools MCP, la configuración y el estado (16)

| Defecto | Estado | Causa (fichero:línea) | Tam. | Riesgo | Usuario/Mac |
|---|---|---|---|---|---|
| `local_boilerplate` deja un fichero vacío si el modelo contesta vacío | Vigente | `server.py:4683-4691` escribe con `result.ok` aunque el texto quede vacío tras `_strip_think`/`_strip_fences`; `_write_target` (`server.py:1046`) no lo rechaza; `failures.py:186-192` da por bueno el `""` con `stop` | S | Bajo | No |
| Si la escritura de `local_boilerplate` falla, el log dice éxito | En parte | Ya se escribe antes de registrar y `output_to_file` dice la verdad (`server.py:4678-4712`). Queda: `ok=result.ok` sigue en `True` con `write_error` (`server.py:4700`) y `_validate_target` (`server.py:1012-1032`) no mira que un ancestro sea un fichero | S | Bajo | No |
| La URL del backend con credenciales sale en textos | Vigente | `server.py:2662` (error), `server.py:10980` (`local_status`), `doctor.py:154`, `checks.py:2131`, `:2152`, `:2160`, `web/metrics.py:1066`, `:1185`; `config.backend_host` (`config.py:193`) ya sabe quitarlas, nadie lo usa ahí | S-M | Bajo | No |
| Un fichero en cp1252 llega con caracteres sustituidos y sin aviso | Arreglado | #672: `_decode_input_bytes` prueba UTF-8, UTF-16 con BOM, cp1252 y latin-1 y avisa (`server.py:1160-1215`) | — | — | Cerrar |
| `summarize`/`extract`/`lint_summary` tocan la ruta antes del control de carpetas | Vigente | `server.py:8457-8458`, `:9089-9090`, `:9769-9770`, `:10118-10119` (`is_file()`/`stat()` antes de `_read_input`, que llama a `_check_path`). Las UNC ya las niega `path_guard` (`resources/hooks/path_rules.py:386`), pero después del `stat` | S | Bajo | No |
| Sin tope de tamaño al leer `path` | Vigente | `server.py:1231` (`p.read_bytes()` sin límite), `server.py:1077` (`_NO_TRUNCATE`); imagen: `stat` en `server.py:7719` y lectura entera en `server.py:10553` | S-M | Medio: el tope por defecto no debe cortar entradas legítimas grandes | Elegir el tope por defecto (técnico, propongo 200 MB) |
| Cualquier 400 se reintenta sin schema y queda como «fallback» | Vigente | `server.py:3830-3836` solo mira `result.error == "http_400"`, no el cuerpo | S-M | Medio: hay que llevar el cuerpo del 400 hasta `ChatResult` | No |
| «En curso» puede perder entradas con escrituras sin cerrojo del mismo proceso | Vigente | `server.py:424-428` (rama `Timeout` escribe sin cerrojo), `json_state.py:36` (temporal solo con el pid), `server.py:430-431` (`except OSError: pass`) | S | Bajo | No |
| Datos en claro hacia un backend remoto por `http` | Vigente | No hay aviso para `BASE_URL` (`config.py:80`); el del turno remoto existe y se puede reutilizar (`remote_turn.plaintext_to_public`, usado en `checks.py:2542`) | S | Bajo | No |
| `json_state`: sin reintento en Windows y «roto» confundido con «vacío» | En parte | Ya existe `read_before_merge` con reintentos (`json_state.py:82-107`), pero solo lo usan `recompute.py` y `attribution.py`. Siguen: `write_json_atomic` sin reintento ante `PermissionError` (`json_state.py:31-39`), `read_json` → `{}` (`json_state.py:21-28`) en `inflight.json` (`server.py:401-431`) y `cooldown.json` (`cooldown.py:294-324`) | M | Medio: el enfriamiento y «En curso» son de vida corta, pero un reintento mal puesto puede bloquear una delegación | No |
| Con `LOCAL_DELEGATE_LOG` fijo o vacío, `recompute-cost` no lee el log | Vigente | `recompute.py:129-136` solo `usage-*.jsonl` (el panel sí lee el legado, `web/metrics.py:106-121`); `config.py:230-232` trata `""` como «puesta» y apaga la rotación | S | Bajo | No |
| Una ventana de prueba olvidada no se puede cerrar en el pasado ni borrar | Vigente | `test_windows.py:362-399` (`stop` siempre con `now`), `cli.py:531-532` (sin `--at`, sin `remove`). Hay `add` nuevo, pero no repara una abierta | S-M | Bajo | No |
| El cotejo de precios dice «pass» sin juzgar ninguna fila | Vigente | `pricing.py:126-129` (`verdict`) y `:132-143` (`priced_verdict`, lo documenta así); `recompute.py:223-227` ya cuenta `judged`, y `recompute.py:426` mapea los veredictos | S | Bajo | No |
| El arnés del benchmark se puede engañar desde el código generado | Vigente | `benchmark.py:187-206` (`exec` en el mismo intérprete y `json.dumps` al final) | S-M | Bajo (herramienta de medición) | No |
| `doctor` saca el binario de llama-server de la primera aparición en el texto | Vigente | `probes.py:99-112` (regex sobre el texto crudo) | S | Bajo | No |
| Las copias fechadas del config de llama-swap se acumulan | Vigente | `residency.py:1040-1056` (`dated_copy`, sin poda); también la usa `init-llamaswap --force` en `cli.py` | S | Bajo | No (el usuario ya pidió no acumular copias) |

Nota: la tarjeta cuenta 16, pero el cuerpo trae 15 apartados (dos ya venían fundidos: la URL con
credenciales y `json_state`).

## 3. Defectos menores del instalador, update, doctor y los clientes (7)

| Defecto | Estado | Causa (fichero:línea) | Tam. | Riesgo | Usuario/Mac |
|---|---|---|---|---|---|
| `update` vuelve a poner `python` en los hooks aunque se instalaran con `--python` | Vigente | `update.py:271` y `:406` (`install.default_python()`) | S-M | Medio: tocar la reparación de hooks; prueba instalada en Windows | No (prueba instalada en esta PC) |
| Un token literal en la entrada MCP pasa por la línea de comandos al reinstalar | Vigente | `install.py:1531` (`existing_header`), `:1560` (`_with_header`), `:3204`, `:3301` (`claude mcp add-json`), `:1980` (`opencode … --header`) | S-M | Bajo | No |
| La copia de los hooks borra antes de copiar y el registro sigue si falla | Vigente | `install.py:2616-2621` (`rmtree` + `copytree`), `install.py:3796-3799` (`apply` sigue tras un fallo) | S-M | Medio: es el camino de toda instalación | No |
| `install --agents` cae con un agente que no es UTF-8 | Vigente | `agents.py:244-245` (solo `OSError`) | S | Bajo | No |
| La entrada de Desktop puede apuntar a un entorno efímero o a un checkout | Vigente | `install.py:3032-3039` (`desktop_executable`), sin la regla de `claude_plugin.resolve_ld_bin` (`claude_plugin.py:130`) | S | Bajo | No (la Mac tiene Desktop, pero el aviso se prueba aquí) |
| La copia de Desktop con el token antiguo se nombra mal tras rotar | Vigente | `desktop_config.py:122-130` (`_backup` rota `.bak` → `.bak.1`…) | S | Bajo | No |
| Un número de más de 4300 cifras da `AttributeError` en vez de «JSON ilegible» | Vigente | `checks.py:617-618`, `install.py:1926-1927`, `install.py:3375-3376` (`exc.msg` sobre un `ValueError` genérico) | S | Bajo | No |

## 4. Defectos menores de los hooks, el plugin y el mod (6)

Rutas del mod: `src/local_delegate/resources/claude-plugin/local-delegate/mod/`.

| Defecto | Estado | Causa (fichero:línea) | Tam. | Riesgo | Usuario/Mac |
|---|---|---|---|---|---|
| La guarda de escritura compara la ruta de `Edit`/`Write` sin normalizar | Vigente | `mod/read.js:154-167` (`readNormalize`: no resuelve `.`, `..`, `//`, `\\?\`, `/d/…`), `mod/read.js:1104-1106` (usa `e[writeKey]` tal cual) | S-M | Medio: una normalización de más hace rechazar ediciones legítimas | No (sí probar en macOS por mayúsculas: lo hace el CI de macOS) |
| Un fichero de prosa de exactamente 8 KB queda como «no es prosa» | Vigente | `mod/read.js:1123` (`>=`) frente a `resources/hooks/read_classifier.py:680` (`>`) | S | Bajo | No |
| El hook se aparta según el latido, no según si el mod va a actuar | Vigente (Plausible) | `resources/hooks/hook_common.py:526-535` (exige `process_run` y latido < 24 h), `mod/read.js:783-798` (`readBeat` escribe una vez por sesión) | M | Medio | Prueba en vivo de Claude Code (no Mac) |
| Las esperas al daemon de la banda y del reintento no tienen tope | Vigente | `mod/status.js:667-670` (`Promise.all` de `daemonFetch` sin plazo), `mod/common.js:160` (`$.http.fetch` sin plazo), `mod/read.js:674-685` (`readFlushPending` sin tope total) | S-M | Medio | Prueba en vivo con un daemon que no contesta |
| `/local-commit` sin carpeta de datos borra un `./null` | Vigente | `mod/commands.js:274-280` (`dataPath` puede dar `null`) y `:200-211` (`commandsDiscard` sin mirar la ruta) | S | Bajo | No |
| El token del panel va a quien escuche en 127.0.0.1:9393 | Vigente | `mod/common.js:141-171` (manda `Authorization` sin comprobar quién contesta) | M | Bajo | Decisión: arreglar o aceptarlo como riesgo del modelo local (la tarjeta deja las dos) |

## 5. Tarjetas técnicas sueltas

| Tarjeta | Estado | Causa (fichero:línea) | Tam. | Riesgo | Usuario/Mac |
|---|---|---|---|---|---|
| `/api/stats` lanza `ValueError` con un `chunks` no numérico | Vigente | `server.py:1929` (`int(row.get("chunks") or 0)`; lo mismo con `chars_in`/`chars_out`/`tokens_*` en `:1917-1918` y `:1948-1958`); el espejo JS (`web/metrics.py:3606`) no lanza pero suma texto en silencio | S | Bajo (hay test de paridad Python/JS) | No |
| El cliente del backend usa el proxy del entorno (`trust_env`) | Vigente | `server.py:225-231` (`httpx2.Client` sin `trust_env=False`); lo mismo en `llamaswap_api.py:120`, `probes.py:146`, `:199`, `concurrency.py:458`. Solo `remote_turn.py:528` lo apaga | S | Medio: alguien con proxy de verdad deja de llegar al backend | Decidir si hace falta `LOCAL_DELEGATE_PROXY` (propongo: `trust_env=False` y aviso de `doctor` si hay proxy en el entorno) |
| El sdist construido en un worktree mete lo ignorado | Vigente (sin reproducir) | `pyproject.toml:103-114` no excluye `/.claude` ni `register.js`; `scripts/release.py:190-197` construye y adjunta sin mirar el contenido. PyPI sale del CI (`publish.yml`, checkout limpio); el riesgo es el adjunto de la GitHub Release | S | Bajo | No |
| Test intermitente `…hostile_input…[role-repeated]` | Arreglado | #730: el test pasó a medir crecimiento, no segundos (`tests/test_table_detect.py:339-345`, `test_a_hostile_input_costs_linearly`, marca `perf`) | — | — | Cerrar |
| Test intermitente `test_resets_in_the_backlog…` (WinError 10061) | En parte | #730 lo atribuye a la carga de `-n auto` y lo manda al paso en serie con un reintento (`tests/test_daemon_dead_listener.py:26-27`, `real_io`). El reintento lo tapa: no se sabe si queda un fallo real del listener | S (mirar historial) | Bajo | No |
| Test de macOS posiblemente inestable en el panel | Sin comprobar | `tests/test_dashboard_states.py:659`; #730 no lo nombra | S | Bajo | No (es historial del CI de GitHub) |
| Tests antiguos fijan precios de la tabla | Vigente | Cifras literales de `prices.json`, p. ej. `tests/test_pricing.py:101-105`, `:150`, `:178`; y los de `test_valuation.py`, `test_dashboard_cost.py`, `test_dashboard_ui.py`, `test_quota.py` | M | Bajo | No (la duda de congelar los cruces de `test_pricing` es técnica) |
| `ci-gate`: reintentar ante `IncompleteRead` | Vigente | `scripts/ci_gate.py:253`: el `except` no incluye `http.client.HTTPException`, y `IncompleteRead` no es `OSError` | S | Bajo | No |
| `doctor` no busca nombres retirados en `settings.local.json`, `~/.claude.json` ni el lanzador | Vigente | `checks.py:2744-2752` (solo `settings.json`) | S-M | Bajo | Sí: la tarjeta dice «solo si aparece un caso real». El resto de `lanzar-tanda-afinidad.ps1` está fuera del repo |
| Turno común: adelantar las llamadas del modelo ya cargado | Vigente (función nueva) | `turn.py`, REQ-005 (equidad) | L | Alto: cambia el reparto del backend compartido | Sí, decisión de producto |
| Un interruptor coherente (MCP, plugin, `on`/`off`) | Vigente (función nueva) | No existe: nada lee `disabledMcpServers` en hooks ni mod; no hay `local-delegate on/off` en `cli.py` | L | Medio-alto | Sí, elegir (a) o (b) del punto 2; probar en Codex, opencode y Desktop |
| CLI: subcomandos que llamen a `summarize`/`commit_msg`/`lint_summary` | Vigente (función nueva) | `cli.py` no tiene ninguno | M | Bajo | Poca: nombres y formato. Probar con `codex exec` |
| El hook de shell sugiere volcar la salida larga a fichero | Vigente (función nueva) | `resources/hooks/suggest_delegate_shell.py` no detecta comandos de tests o lint | M | Medio: avisos de más se ignoran; Claude Code ya guarda la salida de más de 8000 caracteres | Sí: qué comandos y qué texto |
| El bloqueo de lectura sigue con huecos fuera de Claude Code con plugin | Vigente (por diseño) | `suggest_delegate_shell.py:9-14`: tuberías, redirecciones y `sed`/`awk` no se bloquean a propósito; Codex usa el mismo clasificador | L | Alto: un bloqueo mal parseado impide lo que el usuario pidió | Sí; y antes medir qué escapa |
| Guardar el proyecto en cada fila del log | Arreglado | `caller_project`/`caller_project_kind` (`attribution.py:68`, `hook_entry.py:216`, `resources/hooks/hook_common.py:160-202`) | — | — | Cerrar |
| La medición de adopción lee la instalación de `install-state.json` | Vigente | `scripts/measure_plugin_adoption.py:365` y `:388`. Ojo: `install_state.with_piece` (`install_state.py:128-131`) pisa `at` en cada instalación, así que no guarda la primera | S-M | Bajo | No (es de `scripts/`) |
| Aviso al terminar un subagente con sus llamadas `local_*` | Vigente (función nueva) | No hay hook `SubagentStop` para Claude Code (solo `subagent_start.py`) | M | Bajo | Comprobar antes si `SubagentStop` puede dar contexto al hilo principal; si no, que lo haga el mod sobre el resultado de `Agent` |
| Las tools `local_*` llegan fijadas dentro de cada subagente | En parte | Prueba en esta misma sesión: soy un subagente y las cuatro de `DEFAULT_PINNED` (`mod/pinned-tools.js:16`) me llegaron cargadas, sin `ToolSearch`. Queda: los agentes con `tools:` cerrado (eso es la tarjeta de `install --agents`) y las demás tools | S (comprobar y cerrar) | Bajo | No |
| `install --agents`: añadir las `local_*` a los agentes que se elijan | Vigente (función nueva) | `agents.py:14-16`: solo toca agentes que ya declaran nuestras tools | M | Medio: escribe ficheros del usuario, a veces versionados | Sí: forma de la opción (lista o plantilla) |
| `pinned_tools` vacío por defecto | Pendiente de decidir | `mod/pinned-tools.js:16` | S | Bajo | Sí, solo el usuario |

## 6. Lotes para trabajar en paralelo

Ningún lote comparte fichero de código con otro. Cada uno toca su propio `resources/i18n/{es,en}/<área>.json`.
`CHANGELOG.md` lo tocan todos: mezclar en serie y actualizar el PR siguiente (memoria
`vigilar-pr-incluye-conflicto`). Máximo 2 lotes de código a la vez y comandos pesados con `pesado.sh`.

**Lote 1. Tools MCP y lectura de entradas.** Salida vacía de `boilerplate`; `ok=False` con
`write_failed` y validar ancestros; control de carpetas antes del `stat`; tope de tamaño de `path` e
imagen; 400 sin schema solo si el cuerpo lo pide; `_accounting` tolerante (Python); `trust_env=False`
del cliente; URL sin credenciales en los textos de `server.py` (crea `config.display_url`); variable
`LOCAL_DELEGATE_LOG` vacía tratada como ausente.
Ficheros: `server.py`, `config.py`, `failures.py`, `resources/i18n/*/mcp.json`. Tamaño: M-L.
Va primero: crea `config.display_url`, que usan los lotes 2 y 3.

**Lote 2. Estado JSON y costes.** Reintento de `os.replace` y temporal con hilo o `uuid`; `read_json`
que distinga «no se pudo leer»; `recompute-cost` con el mismo lector de ficheros que el panel; veredicto
`no_data`; `test-window stop --at` y `remove`; poda de copias fechadas; arnés del benchmark.
Ficheros: `json_state.py`, `cooldown.py`, `recompute.py`, `pricing.py`, `test_windows.py`, `cli.py`,
`residency.py`, `benchmark.py`, `resources/i18n/*/cli.json`. Tamaño: M-L.

**Lote 3. `doctor` y sondas.** `exc.msg` en `checks.py`; URL sin credenciales en `doctor`/`checks` y la
API del panel; aviso de backend remoto en `http`; binario de llama-server desde el `cmd`; `trust_env`
de las sondas y de `llamaswap_api`.
Ficheros: `checks.py`, `doctor.py`, `probes.py`, `llamaswap_api.py`, `concurrency.py`,
`resources/i18n/*/doctor.json`. Depende de `config.display_url` (lote 1). Tamaño: M.

**Lote 4. Instalador y clientes.** `--python` conservado en `update`; cabecera literal sin pasar por la
línea de comandos; copia de hooks a carpeta hermana y registro que dependa de ella; `agents.py` con
`UnicodeDecodeError`; regla de `resolve_ld_bin` para Desktop; copia de Desktop con nombre fijo;
`exc.msg` de OpenCode.
Ficheros: `install.py`, `update.py`, `install_state.py`, `agents.py`, `desktop_config.py`,
`resources/i18n/*/install.json`. Tamaño: M-L. Prueba instalada en esta PC (memoria
`hooks-args-si-se-ejecutan`).

**Lote 5. Panel web, hooks y mod.** `compare_digest` con bytes; `Origin` en `llamaswap/watch` y
docstring de la cookie; espejo JS de `_accounting` tolerante; banda de `record-read` con el entorno de
la petición; normalizar la ruta de la guarda; `>=` frente a `>`; tope a las esperas de la banda y a la
cola; `/local-commit` sin ruta.
Ficheros: `web/auth.py`, `web/metrics.py`, `hook_entry.py`, `resources/hooks/suggest_delegate_read.py`,
`resources/hooks/read_classifier.py`, `mod/read.js`, `mod/status.js`, `mod/commands.js`,
`mod/common.js`, `register.js` (se regenera), `tests/test_mod_static.py`. Tamaño: M-L.
El latido del hook y la identidad del daemon antes del token quedan fuera (necesitan prueba en vivo
o decisión).

**Lote 6. CI y tests.** `IncompleteRead` en `ci-gate`; tabla de precios congelada en los 14 tests;
`/.claude` fuera del sdist y `release.py` que se niegue a construir con rutas ignoradas por git;
mirar el historial de los dos tests intermitentes que quedan.
Ficheros: `scripts/ci_gate.py`, `scripts/release.py`, `pyproject.toml`, `tests/test_pricing.py`,
`tests/test_valuation.py`, `tests/test_dashboard_cost.py`, `tests/test_dashboard_ui.py`,
`tests/test_quota.py`. Tamaño: M. Va bien junto a cualquier otro: no toca `src/`.

**Para cerrar ya, sin código:** cp1252 (#672), `role-repeated` (#730) y el proyecto en el log de uso.
La de las tools fijadas en subagentes se puede cerrar en parte con la prueba de esta sesión y dejar
lo que falta en la de `install --agents`.

**Con decisión del usuario antes de empezar:** turno común, interruptor coherente, bloqueo fuera de
Claude Code, sugerencia del hook de shell, `install --agents`, `pinned_tools`, nombres retirados en
`doctor` (condicional), proxy (`LOCAL_DELEGATE_PROXY`) y token del panel. Sin decisión, pero
funciones nuevas: subcomandos de CLI para Codex, aviso al terminar el subagente y la medición que
lee `install-state.json`.

## 7. Lo que no pude comprobar

- Ningún defecto se reprodujo: todo es por lectura del código de hoy. Los guiones de reproducción
  de `C:\Users\Yohan\.claude\relevos\2026-10-23-revision-seguridad\` no se abrieron ni corrieron.
- El historial del CI de `test_turn_wait_shown_in_panel_as_local_wait` en macOS y de
  `test_resets_in_the_backlog…` desde el #730 (habría que bajar los logs con `gh`).
- La hipótesis del sdist en un worktree (no se construyó nada).
- Si `SubagentStop` de Claude Code puede añadir contexto al hilo principal.
- Si `POST /api/llamaswap/watch` y las rutas del turno (`web/turn_api.py:218-259`) aceptan la cookie
  de sesión: lo deduzco por `_WITH_WEB_TOKEN`, no lo probé.
- `lanzar-tanda-afinidad.ps1` (fuera del repo).

No dejé procesos, esperas ni servidores abiertos: solo hubo lecturas, `grep` y `sed`.
