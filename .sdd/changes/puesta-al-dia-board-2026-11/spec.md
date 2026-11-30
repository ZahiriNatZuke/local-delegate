# Specification: Puesta al día: board, issues y versión nueva en un solo PR

## Summary

Al terminar, `main` publica la 0.57.0 desde un solo PR con un commit por tarea, cada uno citando su
issue o su tarjeta del Project 3. Quedan cerrados los siete issues abiertos (#733–#739) y resueltas
todas las tarjetas «Por hacer» que no dependen de la Mac, de una fecha, de una cuenta o de dinero.
Las tools de texto dejan de pedir al modelo lo que el programa puede contar, repartir o comprobar, y
avisan cuando hay ambigüedad. Entran el frente de nube y setup y el de difusión en lo que vive en el
repo; lo que necesita a Yohan queda preparado y listado con pasos concretos. Entran también la deuda
del Backlog y las funciones nuevas del Backlog (REQ-055 a REQ-101).

Los nombres de función de los requisitos son de diseño; el implementador puede cambiarlos (siempre
en inglés) si conserva el criterio observable.

## Requirements

### Tools de texto (causa común)

- **REQ-001** — Un registro único de lectores de hechos (`facts`) da totales y recuentos por grupo
  para pytest, jest, cargo, go, unittest (`Ran N tests`, `OK`/`FAILED (failures=, errors=, skipped=)`
  y las líneas `test_x (pkg.mod.Clase.test_x) ... ok|FAIL|ERROR|skipped`), ruff, flake8 y tsc. Si
  hay hechos, el prompt de `local_lint_summary` no pide cifras, el bloque del programa va antes de
  la prosa, sobrevive a un `finish_reason=length` y las cifras del modelo que lo contradicen se
  quitan o se marcan en línea. En el map troceado, ficheros y códigos los fusiona el programa y al
  modelo solo se le piden descripciones (cubre #738 en lo que cuenta, «El modelo mecánico (4B) pone
  cifras por fichero equivocadas» y «local_lint_summary corta pasos intermedios»).
  - Request: "solucionar todos los issues que tengan pendientes"
  - Verify: test tests/test_facts_registry.py
- **REQ-002** — Una función común de plan de presupuesto (`plan_call`) usada por summarize,
  lint_summary y explain_code: resta del trozo lo fijo del prompt (pregunta, inventario, notas) y
  avisa si la pregunta pasa de un tope; detecta un plan imposible (`max_words` menor que unidades por
  mínimo) y agrupa secciones vecinas hasta que cada grupo llegue al mínimo, avisando en el recibo de
  cuántas agrupó, en vez de pedir «unas 1 palabras»; en explain_code elige
  los trozos con coincidencias exactas de la pregunta y sus vecinos y dice en el recibo cuántos se
  saltó; mide las palabras escritas contra `max_words` y avisa por encima de 1,5 veces (cubre #739
  puntos 1 y 2, #738 en `max_words` y las dos tarjetas de explain_code).
  - Request: "solucionar todos los issues que tengan pendientes"
  - Verify: test tests/test_budget_plan.py
- **REQ-003** — La validación tras cada respuesta de summarize va en los dos sentidos: marca los
  nombres propios y términos técnicos del resumen que no están en la entrada, y aparte los que solo
  vienen del `focus`; la cláusula del foco dice «si el texto no lo trata, dilo»; los trozos vacíos o
  solo de espacios no se mandan; la plantilla de «no hay texto» del modelo se quita del resultado y
  se cuenta en el aviso; una sección degradada (cuerpo de menos de N palabras hecho de pares sueltos)
  da aviso; un término del foco presente en un título corto no da falso aviso de ausencia (cubre
  #733 y su comentario, #739 punto 3).
  - Request: "solucionar todos los issues que tengan pendientes"
  - Verify: test tests/test_summarize_grounding_both_ways.py
- **REQ-004** — `local_extract` lee JSONL y arrays de objetos como registros con índice
  (`record 2.avg_ts`) y devuelve `ambiguous_keys` (`{key: {"value", "candidates"}}`) cuando el valor
  elegido sale de una etiqueta presente en dos o más registros, o cuando la fuente tiene dos o más
  valores con la misma forma que el elegido y el campo no los distingue. Los casos de #735
  (`llama-bench` en JSONL) y #736 (`orgA/Modelo` frente a `orgB/Modelo-GGUF`) avisan; los tests
  previos de `cross_fill` (#586, #650) siguen pasando sin cambios.
  - Request: "solucionar todos los issues que tengan pendientes"
  - Verify: test tests/test_extract_ambiguous_keys.py
- **REQ-005** — Una batería de fidelidad en `scripts/` con un caso por issue de la familia (#586,
  #733, #735, #736, #738, #739) da una cifra por tool y por clase de fallo silencioso (campos
  cruzados, términos inventados, cifras inventadas, presupuesto incumplido, ambigüedad callada). Se
  corre antes y después de REQ-001 a REQ-004 sin backend (respuestas grabadas) y en vivo contra el
  daemon; el resultado queda en `evidence/` y su método en la wiki.
  - Request: "ponernos al día con las tareas pendientes" (tarjeta «Medir y publicar la fidelidad de las tools»)
  - Verify: cmd uv run python scripts/fidelity_suite.py --offline
- **REQ-006** — Cuando un rol cae al modelo de respaldo por un error HTTP, el aviso y el evento del
  log llevan un extracto corto y saneado del cuerpo del error (`fallback_detail`, sin URL con
  credenciales ni la clave). #737 se reprueba en vivo con Inkling 2 Mini en la 0.56.0 (punto de
  control tras la ola 6, T42): si no se repite, se cierra como de la 0.55.0 y Qwen, con la evidencia;
  si el 500 se repite, la causa se arregla DENTRO de este PR (T13: p. ej. tamaño del trozo o
  `ctx_size` del rol `code`) y el criterio observable es que la misma llamada real con Inkling ya no
  da 500 ni cae al respaldo, con un test que ata el arreglo. #737 no queda abierto ni pasa a «Fuera
  de este PR».
  - Request: "solucionar todos los issues que tengan pendientes"
  - Verify: test tests/test_fallback_detail.py; manual: la llamada real con Inkling en verification.md
- **REQ-007** — `benchmark --n-cpu-moe N` cambia la configuración medida (perfil de llama-swap con
  `-ncmoe N`) o se renombra a `--label-n-cpu-moe` y avisa de que solo etiqueta (decidido: el
  renombrado; el nombre viejo se acepta una versión con aviso); en ningún caso un resultado queda
  etiquetado con un valor que no se aplicó sin decirlo (#734).
  - Request: "solucionar todos los issues que tengan pendientes"
  - Verify: test tests/test_benchmark_n_cpu_moe.py
- **REQ-008** — Seguimientos del rol `code`: el test del troceado con Inkling comprueba el reparto
  real y no solo `max_tokens > BUDGET` (F-1); el del razonamiento agotado sale de una respuesta
  simulada del backend, no de un fallo armado a mano (F-2); el evento lleva `backend_params` cuando
  un rol sin valores salta a Inkling (F-3); `_env` y `_role_model` tratan igual los espacios del id
  (F-4); `tests/conftest.py` fija `code` en el modelo de producción (F-5).
  - Request: "ponernos al día con las tareas pendientes" (tarjeta «Seguimientos del rol code con Inkling 2 Mini»)
  - Verify: test tests/test_code_role_inkling.py
- **REQ-009** — Una llamada real al rol long con una entrada de unos 48 000 caracteres densa
  (lockfile) decide la tarjeta «El rol long rechazaba su propia entrada mayor»; se hace en el punto
  de control tras la ola 6 (T42): si pasa, se cierra con la evidencia; si falla, T13 baja el tope de
  `config.py` al que cabe en `ctx_size` y un test lo ata, y la misma llamada real se repite y pasa
  antes de cerrar la tarjeta.
  - Request: "ponernos al día con las tareas pendientes"
  - Verify: manual llamada al daemon con `test-window`, resultado en verification.md
- **REQ-010** — Las tareas de tools de texto (REQ-001 a REQ-004, REQ-006, REQ-009) tienen prueba en
  vivo contra el backend real, hecha por la sesión principal con la rama instalada en el daemon y
  marcada con `test-window`: los casos de cada issue, `--repeat 3` en español e inglés para «no des
  cifras» y «si no lo trata, dilo», los 12 logs de más de 150 000 caracteres (0 de 12 cortados) y el
  CHANGELOG real con `max_words` 40, 150 y 600. Un test verde sin prueba en vivo no cierra la tarea.
  La prueba se hace tres veces: un punto de control tras la ola 6 (T42), la completa (T29) y una
  repetición tras los arreglos de la revisión final (T37), antes del CHANGELOG y la versión (T47).
  - Request: "Con todas las verificaciones, después termina cada tarea"
  - Verify: manual ventana de prueba con su id en verification.md

### Defectos menores y tarjetas técnicas

- **REQ-011** — Tools MCP y entradas: `local_boilerplate` no escribe un fichero vacío y da `ok=False`
  con `write_failed` si la escritura falla, y valida que ningún ancestro del destino sea un fichero;
  summarize, extract, lint_summary y explain_code pasan el control de carpetas antes de cualquier
  `stat`; la lectura de `path` y de imágenes tiene un tope de tamaño configurable con un valor por
  defecto que no corta entradas legítimas; un 400 solo se reintenta sin schema si el cuerpo lo pide;
  «En curso» escribe siempre con cerrojo; `LOCAL_DELEGATE_LOG` vacío cuenta como ausente; los textos
  de `server.py` muestran la URL del backend sin credenciales; `_accounting` (Python) no lanza con
  `chunks`, `chars_*` o `tokens_*` no numéricos (tarjetas «Defectos menores de las tools MCP…» y
  «/api/stats lanza ValueError…»).
  - Request: "ponernos al día con las tareas pendientes"
  - Verify: test tests/test_mcp_input_defects.py
- **REQ-012** — Estado JSON y costes: `write_json_atomic` reintenta ante `PermissionError` en Windows
  y usa un temporal único por hilo; `read_json` distingue «no se pudo leer» de «vacío» en
  `cooldown.json` con un contrato nuevo que no rompe a quien lo llama hoy (una función aparte avisa
  si el fichero está roto; la lectura propia de `hook_common.py` queda como está, es stdlib, y se
  deja escrito en el commit) y, en `inflight.json`, por quien lo lee y escribe en `server.py` (T11,
  junto al cerrojo de REQ-011); `recompute-cost` lee también el log legado; el cotejo de precios
  da `no_data` cuando no juzgó ninguna fila; `test-window stop --at <instante>` y
  `test-window remove <id>` existen; las copias fechadas del config de llama-swap se podan; el arnés
  del benchmark corre el código generado en un proceso aparte.
  - Request: "ponernos al día con las tareas pendientes"
  - Verify: test tests/test_state_and_cost_defects.py
- **REQ-013** — `doctor` y sondas: `config.display_url` quita credenciales y lo usan `doctor`,
  `checks` y la API del panel; un JSON con un número enorme da «JSON ilegible» y no
  `AttributeError` (`checks.py`); hay aviso de backend remoto por `http` en claro; el binario de
  llama-server se toma del `cmd` del modelo y no de la primera aparición en el texto.
  - Request: "ponernos al día con las tareas pendientes"
  - Verify: test tests/test_doctor_defects.py
- **REQ-014** — Ningún cliente HTTP del producto hereda el proxy del entorno: todo `httpx2.Client`,
  `httpx2.AsyncClient` y `httpx2.get|post` del paquete lleva `trust_env=False`. Clientes hacia el
  backend: `server.py` (`_new_client` :225 y las sondas :2210, :10756 y :10818), `llamaswap_api.py`
  (:120 y `httpx2.get` :423), `probes.py` (:146, :199, :292 y :327), `concurrency.py` :458,
  `web/metrics.py` (:1081 y :1113, que mandan `backend_headers()` a `/running` y a
  `/api/metrics/stats`) y `benchmark.py` (:391 y :1340). Clientes hacia el daemon: `daemon.py`
  (:508, :539, :557 y :583), `cli.py` (:1071, :1118 y :1146), `autostart.py` :32 y
  `desktop_bridge.py` :138; `remote_turn.py` ya lo lleva. Un test recorre el código (estilo
  `test_ci_gate`) y falla ante cualquier cliente nuevo sin `trust_env=False`. Si el entorno tiene un
  proxy, `doctor` lo avisa. Decidido: sin `LOCAL_DELEGATE_PROXY` (sin variable nueva).
  - Request: "ponernos al día con las tareas pendientes" (tarjeta «El cliente del backend usa el proxy del entorno…»)
  - Verify: test tests/test_no_env_proxy.py
- **REQ-015** — Instalador y clientes: `update` conserva el `--python` de la instalación; un token
  literal en la entrada MCP no pasa por la línea de comandos; la copia de hooks va a una carpeta
  hermana y se intercambia al final, y el registro no sigue si la copia falla; `install --agents` no
  cae con un agente que no es UTF-8; la entrada de Desktop no apunta a un entorno efímero ni a un
  checkout; la copia de Desktop con el token antiguo tiene nombre fijo; OpenCode da «JSON ilegible».
  Se prueba con la instalación real en esta PC.
  - Request: "ponernos al día con las tareas pendientes"
  - Verify: test tests/test_installer_defects.py
- **REQ-016** — Panel, hooks y mod: token, Basic o cookie con caracteres no ASCII dan 401;
  `POST /api/llamaswap/watch` exige `Origin` válido (local y `https://*.ts.net`) y el docstring de la
  cookie dice lo que hace; la banda de `record-read` usa el entorno de la petición; la guarda de
  escritura normaliza la ruta (`.`, `..`, `//`, `\\?\`, `/d/…`); 8 KB exactos se clasifican igual en
  Python y JS; las esperas de la banda y la cola del mod tienen tope; `/local-commit` sin carpeta de
  datos no toca `./null`; el espejo JS de `_accounting` no suma texto; el hook se aparta según si el
  mod va a actuar y no solo por el latido.
  - Request: "ponernos al día con las tareas pendientes"
  - Verify: test tests/test_panel_hooks_mod_defects.py
- **REQ-017** — El token del panel solo se manda a un daemon que se identificó antes (el mod pide
  una prueba de identidad que solo conoce quien tiene el token, sin mandarlo, y no manda
  `Authorization` si no cuadra; decidido, no se acepta el riesgo).
  - Request: "ponernos al día con las tareas pendientes" (defecto «El token del panel va a quien escuche en 127.0.0.1:9393»)
  - Verify: test tests/test_mod_static.py
- **REQ-018** — CI y tests: `ci_gate.py` reintenta ante `http.client.IncompleteRead`; los tests que
  fijan precios leen una tabla congelada propia y no `prices.json`; el sdist excluye `/.claude` y
  `register.js` y `release.py` se niega a construir con ficheros ignorados por git; el historial del
  CI de `test_resets_in_the_backlog…` y del test de macOS del panel se revisa con `gh` y cada uno se
  cierra o se arregla según lo que diga.
  - Request: "ponernos al día con las tareas pendientes"
  - Verify: test tests/test_ci_gate.py
- **REQ-019** — `doctor` busca nombres retirados también en `settings.local.json` y
  `~/.claude.json` (decidido).
  - Request: "ponernos al día con las tareas pendientes"
  - Verify: test tests/test_doctor_retired_names.py
- **REQ-020** — `install-state.json` conserva el instante de la primera instalación (`first_at`)
  aparte del último, y `scripts/measure_plugin_adoption.py` usa `first_at`.
  - Request: "ponernos al día con las tareas pendientes"
  - Verify: test tests/test_install_state.py

### Funciones nuevas de producto

- **REQ-021** — `local-delegate summarize|commit-msg|lint-summary` llaman a la tool equivalente del
  daemon y escriben el resultado en la salida estándar, para usarlos con `!comando` en Codex; se
  prueba con `codex exec`.
  - Request: "entran todas las tarjetas de difusión y producto"
  - Verify: test tests/test_cli_tool_commands.py
- **REQ-022** — Al terminar un subagente, el hilo principal recibe cuántas llamadas `local_*` hizo
  (hook `SubagentStop` si puede dar contexto; si no, el mod sobre el resultado de `Agent`).
  - Request: "entran todas las tarjetas de difusión y producto"
  - Verify: test tests/test_subagent_stop_notice.py
- **REQ-023** — El hook de shell reconoce solo los comandos de tests y lint conocidos (`pytest`,
  `jest`, `cargo test`, `go test`, `ruff`, `eslint`, `tsc`) y sugiere en una línea volcar la salida a
  fichero y pasarla a `local_lint_summary` con `path`, sin repetir lo que Claude Code ya hace con la
  salida de más de 8 000 caracteres.
  - Request: "entran todas las tarjetas de difusión y producto"
  - Verify: test tests/test_shell_hook_dump_hint.py
- **REQ-024** — Un script de `scripts/` mide qué lecturas escapan al bloqueo fuera de Claude Code
  con plugin (tuberías, redirecciones, `sed`/`awk`, Codex) sobre el log real; solo se cierran en el
  clasificador los huecos que pasen del 5 % de las lecturas grandes, empezando por `cat` con tubería
  a `head`/`tail`, sin bloquear lo que el usuario pidió (decidido).
  - Request: "ponernos al día con las tareas pendientes"
  - Verify: test tests/test_read_escape_measure.py
- **REQ-025** — `install --agents` ofrece añadir las `local_*` solo a los agentes con `tools:`
  explícito, con una lista para elegir, y avisa antes de escribir en ficheros versionados; no toca
  ficheros de agentes no elegidos (decidido; sin plantilla de agente lector).
  - Request: "entran todas las tarjetas de difusión y producto"
  - Verify: test tests/test_agents.py
- **REQ-026** — `pinned_tools` mantiene las 4 tools fijas por defecto hasta la medición de control
  con instalación limpia (decidido), y la tarjeta «Las tools
  local_* llegan fijadas dentro de cada subagente» se cierra con la prueba de sesión y lo que falta
  pasa a REQ-025.
  - Request: "entran todas las tarjetas de difusión y producto"
  - Verify: test tests/test_mod_static.py
- **REQ-027** — Un interruptor coherente: apagar el MCP apaga hooks y mod, apagar el plugin apaga el
  MCP, y `local-delegate on|off` lo hace en todos los clientes instalados. Forma decidida: un fichero
  interruptor en el directorio de datos que leen hooks, mod y servidor, con estado en `doctor`; para
  el plugin, el servidor mira `enabledPlugins` y responde con un aviso sin delegar.
  - Request: "entran todas las tarjetas de difusión y producto"
  - Verify: test tests/test_switch.py
- **REQ-028** — Turno común, ENCENDIDO por defecto (decidido): una llamada al modelo ya cargado puede
  adelantarse a otra que obligaría a cambiar de modelo, con un tope de equidad que ninguna llamada
  supera (como mucho 2 adelantos seguidos y 30 s de espera extra por llamada) y un ajuste en la
  config que lo apaga; el panel muestra la espera como hasta ahora. Como cambia justo lo que mide
  P-4, cada fila del log lleva la versión y el corte del 2026-12-14 la filtra (REQ-054).
  - Request: "entran todas las tarjetas de difusión y producto"
  - Verify: test tests/test_turn_fairness.py

### Nube y setup

- **REQ-029** — Backend por API de pago: un 429 con `Retry-After` se reintenta con tope; un 402 da
  «sin saldo» claro; `usage.cost` llega al log; si el backend no es llama-swap no se sondea
  `/running` ni se le manda la clave del panel; `remote_panel_url` no inventa `:9393` para un host
  ajeno; las preferencias de proveedor llevan retención cero por defecto.
  - Request: "entra todo el bloque de nube y setup"
  - Verify: test tests/test_paid_backend.py
- **REQ-030** — `install --web-token-env` genera el token si falta y lo guarda en el almacén del
  sistema (Llavero, Administrador de credenciales por DPAPI de usuario, `secret-tool`); el daemon y
  los clientes lo leen de ahí, también la clave del backend; el token en claro de
  `HKCU\Environment` se sigue leyendo por compatibilidad y `doctor` avisa y ofrece migrarlo. Sin
  dependencia nueva.
  - Request: "entra todo el bloque de nube y setup"
  - Verify: test tests/test_credential_store.py
- **REQ-031** — `install --provider openrouter|scaleway|custom` escribe URL, referencia a la clave
  (variable o almacén) y un modelo por rol (decidido: los equivalentes directos de lo local, con los
  ids comprobados contra el catálogo del proveedor al instalar); `doctor` avisa de que el contenido
  sale de la máquina y de si la retención cero está activa.
  - Request: "entra todo el bloque de nube y setup"
  - Verify: test tests/test_install_provider.py
- **REQ-032** — El panel y `local_status` detectan una vez si el backend es llama-swap; si no,
  ocultan VRAM, residencia y estadísticas de llama-swap y muestran el gasto del backend junto al
  valor en Claude, con una tabla de precios remotos. Capturas en claro y oscuro.
  - Request: "entra todo el bloque de nube y setup"
  - Verify: test tests/test_backend_kind_panel.py
- **REQ-033** — El plazo de la sonda del hook depende del origen (local 0,3 s, remoto mayor) y el
  hook no calla con un backend sano a 250 ms (servidor simulado con retardo); el script de medición
  de latencia queda listo para correr contra proveedores reales.
  - Request: "entra todo el bloque de nube y setup"
  - Verify: test tests/test_hook_probe_timeout.py
- **REQ-034** — `local-delegate service install|uninstall|status` crea, quita y consulta la tarea
  programada (Windows, `pythonw` directo leyendo del almacén), el LaunchAgent (macOS) y la unidad
  `systemd --user` (Linux) con los nombres que busca `update`; la wiki pasa de plantillas a mano al
  comando. En Windows se prueba de verdad en esta PC; macOS y Linux, con `runner` simulado.
  - Request: "entra todo el bloque de nube y setup"
  - Verify: test tests/test_service.py
- **REQ-035** — `local-delegate setup --detect` es de solo lectura y muestra GPU, VRAM, RAM, SO,
  backends y puertos con el perfil de la tabla por VRAM; `setup` en camino todo local encadena la
  descarga fijada y verificada por hash de llama.cpp y llama-swap, los modelos, `init-llamaswap`,
  `service install`, token, `install`, `doctor` y una llamada real, y se puede reanudar.
  - Request: "entra todo el bloque de nube y setup"
  - Verify: test tests/test_setup_local.py
- **REQ-036** — `setup --serve` genera el script del servidor Linux (Docker sobre imagen CUDA
  oficial o cloud-init, systemd, `apiKeys` de llama-swap, TLS con Tailscale por defecto y Caddy como
  opción) y `setup --join` empareja con URL y clave; incluye el camino «nube por API» que reutiliza
  `--provider`. La clave del servidor (`apiKeys`) nunca queda en claro: en la máquina cliente va al
  almacén de credenciales de REQ-030; en el servidor, en un fichero con permisos `0600` o un
  `EnvironmentFile` de systemd, y nunca en la línea de comandos, en una unidad ni en un
  `docker run -e`.
  - Request: "entra todo el bloque de nube y setup"
  - Verify: test tests/test_setup_serve.py
- **REQ-037** — Una página nueva de `docs/wiki/` explica cuándo compensa delegar en local, en una API
  o en una GPU alquilada, con los comandos reales de REQ-031, REQ-034 y REQ-035 y cifras del día.
  - Request: "entra todo el bloque de nube y setup"
  - Verify: review docs/wiki
- **REQ-038** — Puente de Claude Desktop en macOS preparado: ruta por SO en `desktop_config.py`
  (`~/Library/Application Support/Claude/`), token del Llavero, `install`/`doctor`/`update` cubiertos
  con HOME simulado de macOS. La prueba en la Mac queda para Yohan y la tarjeta sigue abierta.
  - Request: "lo que depende de la Mac o de una fecha se prepara y queda abierto"
  - Verify: test tests/test_desktop_config.py

### Difusión

- **REQ-039** — README y todas las páginas de `docs/wiki/` en español e inglés con selector arriba;
  `README.md` va en inglés y `README.es.md` en español (decidido); un check de CI avisa si cambia un idioma y no el otro; la
  regla de release de `scripts/release.py` exige los dos.
  - Request: "entran todas las tarjetas de difusión y producto"
  - Verify: cmd uv run python scripts/check_bilingual_docs.py
- **REQ-040** — README y `site/` abren con la frase decidida («Delegate the mechanical steps...»), un GIF de unos 30 s grabado en local y
  cifras de ahorro con su método; sin «Claude» en el nombre ni promesas de saltarse límites.
  - Request: "entran todas las tarjetas de difusión y producto"
  - Verify: review README.md
- **REQ-041** — Metadatos del plugin (descripción en inglés, icono, categorías) listos para los
  marketplaces de Claude Code y de Cline, y el texto del envío a Cline redactado en `docs/launch/`; el
  alta en el marketplace de Cline y en el de plugins de Claude Code la hace la sesión principal por
  GitHub tras publicar la 0.57.0 (T82).
  - Request: "entran todas las tarjetas de difusión y producto"
  - Verify: test tests/test_plugin_manifest.py
- **REQ-042** — El texto del plan «Supporter» y un `FUNDING.yml` preparados en `docs/launch/`; la sesión
  principal activa el `FUNDING.yml` en `.github/` (T82) en cuanto exista la cuenta de Sponsors, cuyo alta
  hace Yohan.
  - Request: "entran todas las tarjetas de difusión y producto"
  - Verify: review docs/launch
- **REQ-043** — Borrador de la página de servicios (paquetes, alcance, canal de contacto) fuera del
  sitio publicado hasta que Yohan cierre precios y contacto; sin su correo.
  - Request: "entran todas las tarjetas de difusión y producto"
  - Verify: review docs/launch
- **REQ-044** — Borradores de Show HN, r/LocalLLaMA y de los PR a listas awesome (con el formato de
  cada lista) en `docs/launch/`, fuera del paquete; los PR a las listas awesome los envía la sesión
  principal tras publicar la 0.57.0 (T82); Show HN y Reddit los publica Yohan con los textos listos.
  - Request: "entran todas las tarjetas de difusión y producto"
  - Verify: review docs/launch
- **REQ-045** — Cada fila del log lleva un booleano: si CLAUDE.md o AGENTS.md mencionan las
  `local_*` fuera del bloque gestionado, y si el agente es personal con esas tools. Nunca texto ni
  rutas; no aparece en el panel ni en `local_status`; lo leen los `scripts/`.
  - Request: "entran todas las tarjetas de difusión y producto"
  - Verify: test tests/test_foreign_instructions_flag.py
- **REQ-046** — El banco de la medición de control (HOME simulado o `CLAUDE_CONFIG_DIR` limpio,
  `install` por defecto, tareas en proyectos ajenos, `use_cli=False` y comparación de
  `~/.claude.json` antes y después) queda en `scripts/` con un ensayo en seco que no gasta cuota.
  - Request: "entran todas las tarjetas de difusión y producto"
  - Verify: cmd uv run python scripts/control_measurement.py --dry-run

### Deuda del Backlog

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
- **REQ-059** — Las tarjetas que la investigación halló ya arregladas («El panel no separa las delegaciones…», «El job lint se cancela instalando el navegador…», «Jobs de macOS que arrancan sin ejecutar ningún paso…») pasan a «Hecho» con su evidencia (fichero:línea y un test o corrida que lo muestra) en `evidence/backlog-deuda-arregladas.md`, que escribe T40 al cerrar el board; no se añade código.
  - Request: derived: Yohan decidió el 2026-11-29 añadir al mismo PR la deuda del Backlog; la investigación comprobó que tres ya están resueltas
  - Verify: review de `evidence/backlog-deuda-arregladas.md` contra el código (T40)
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
- **REQ-076** — Los textos en español de `scripts/measure_adoption.py` (unos 30) pasan al catálogo `resources/i18n/{es,en}/cli.json` y el script los lee con `local_delegate.i18n.t` desde el espacio `cli.script.measure_adoption.*` de `cli.json`, que ya existe; la salida en español no cambia (prueba de igualdad con la corrida anterior sobre un log de ejemplo) y la salida en inglés sale con `LOCAL_DELEGATE_LANG=en`.
  - Request: "ponernos al día con las tareas pendientes" (tarjeta «Catalogar los ~30 textos viejos de scripts/measure_adoption.py (es/en)»)
  - Verify: test tests/test_measure_adoption_i18n.py
- **REQ-077** — Lo de la Mac que no puede hacer el producto queda en `evidence/para-yohan-mac.md` con pasos concretos y sin datos privados (los diez arreglos de la tarjeta «Arreglos locales de la Mac…», más la prueba real del LaunchAgent, el Llavero y el `doctor` de REQ-070 a REQ-073) y T41 lo incorpora a `evidence/para-yohan.md`; la tarjeta queda en «Por hacer» con la nota de que espera a Yohan.
  - Request: derived: la tarjeta lo declara «no lo hace el producto» y Yohan decidió que lo que depende de la Mac se prepara y la prueba va a «Para Yohan»
  - Verify: review de `evidence/para-yohan-mac.md`
- **REQ-078** — La deuda del Backlog no rompe lo hecho: cada tarea empieza por el test que debe fallar (si pasa sin el arreglo se cierra como no reproducido con la evidencia); los tests existentes quedan intactos salvo lo que un REQ cambia a propósito; hay una revisión de resultado de solo lectura del bloque (T62) y la suite completa pasa con `-n 2`.
  - Request: derived: regla «un fix no rompe otra cosa» y el punto de control por bloque del plan
  - Verify: review de `review.md` (T62) y `pesado.sh uv run pytest -n 2`
- **REQ-079** — Al cerrar, las tarjetas de deuda resueltas (REQ-055 a REQ-076) pasan a «Hecho» y cada una cita su commit; las que no se pudieron reproducir (REQ-056, REQ-057) pasan a «Hecho» con la evidencia de no reproducido solo si T49 la deja anotada, y si no vuelven a «Por hacer».
  - Request: derived: orden de cerrar el board de REQ-048 extendida a la deuda añadida
  - Verify: cmd `gh project item-list` en T40

### Funciones del Backlog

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
  - Verify: test del mod (`mod/desktop-panel.test.ts`) y capturas en claro y oscuro en T78
- **REQ-082** — Laboratorio del verificador en `scripts/`: comprueba primero que el modelo abierto y
  su endpoint siguen disponibles; fija corpus etiquetado y criterio antes de la primera corrida; como
  mucho dos iteraciones; el resultado (pasa o límite escrito) queda en `evidence/`. No toca `src/`.
  - Request: "añadir al MISMO PR las funciones nuevas del Backlog del board"
  - Verify: test tests/test_verifier_lab.py (sin backend) y evidencia de la corrida en T78
- **REQ-083** — `local_summarize` termina con un bloque «Datos con su línea» calculado por programa:
  cada cifra, ruta o identificador del resumen presente en la entrada lleva su línea y el texto
  literal de esa línea (recortado a 160 caracteres), con un tope de 8 entradas; lo ausente no se cita.
  - Request: derived: «lo que el programa calcula no se le pide al modelo», aplicada a la tarjeta de citas
  - Verify: test tests/test_citations.py
- **REQ-084** — `local_extract` añade `_local_delegate.citations` con `{key: {line, text}}` para cada
  valor escalar que aparece literal en la entrada; un valor que no aparece no lleva cita.
  - Request: derived: misma regla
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
  - Request: derived: tope interno menor que el de quien espera, de la tarjeta
  - Verify: test tests/test_jobs.py
- **REQ-088** — `local_summarize` reconoce por programa un transcript JSONL de Claude Code o de Codex
  y lo condensa antes del modelo (turnos, tools por nombre, ficheros tocados, errores; sin resultados
  de tools ni bloques grandes), y lo dice en el aviso.
  - Request: "añadir al MISMO PR las funciones nuevas del Backlog del board"
  - Verify: test tests/test_transcript_digest.py
- **REQ-089** — Un laboratorio en `scripts/` compara el resumen del JSONL crudo frente al condensado
  en tres transcripts reales; la evidencia guarda solo formas, tamaños y la valoración, nunca contenido.
  - Request: derived: la tarjeta pide probar antes si hace falta filtrar
  - Verify: review de la evidencia de la corrida en T78
- **REQ-090** — La tarjeta del clasificador se cierra como cubierta con la evidencia del hook de
  prompt (categorías y «no se delega» por programa), sin tool nueva (decisión 25); la tarjeta pasa a
  «Hecho» en T40.
  - Request: derived: auditoría del 2026-11-29 de esta tarjeta
  - Verify: review; la tarjeta pasa a «Hecho» en T40
- **REQ-091** — `scripts/measure_adoption.py` da por vía (lectura, shell, prompt, mod, Codex,
  recordatorio de subagente) las delegaciones ofrecidas, aceptadas y rechazadas, con el motivo cuando
  existe y «sin respuesta» cuando no; también en `--json`.
  - Request: "añadir al MISMO PR las funciones nuevas del Backlog del board"
  - Verify: test tests/test_measure_adoption.py
- **REQ-092** — Una pasada de basedpyright por `uvx` (sin añadirlo a `pyproject.toml` como dependencia) sobre
  `src/` se clasifica en `evidence/typecheck-once.md` (errores reales, falsos y ruido); se arreglan los
  errores reales y los falsos que se evitan con una anotación, sin cambiar el comportamiento, y el resto
  queda con su motivo en la configuración mínima de la herramienta. Un workflow aparte, `.github/workflows/typecheck.yml`
  (`on: pull_request`, `permissions: contents: read`), corre basedpyright fijado en cada PR, solo informa
  en el resumen del paso (`$GITHUB_STEP_SUMMARY`, con el recuento frente a la línea base de
  `evidence/typecheck-once.md`) y siempre sale con 0; no está en `ci.yml`, ni en `EXPECTED_JOBS` de
  `scripts/ci_gate.py`, ni en el ruleset, que no se tocan. Decisión 26 de Yohan del 2026-11-29.
  - Request: derived: Yohan decidió el 2026-11-29 la pasada con arreglos y un job de CI que corre en cada PR sin bloquear
  - Verify: cmd `bash ~/.claude/scripts/pesado.sh uvx basedpyright@1.40.2 src/` sin errores sin justificar, `tests/test_ci_gate.py` y `scripts/ci_gate.py` intactos, y `gh pr checks` muestra el workflow `typecheck` en verde sin que figure entre los exigidos
- **REQ-093** — Evaluación a ciegas de mensajes de commit `inkling2-mini` frente a `gemma4-26b-a4b`
  con el umbral escrito en `benchmarks/commits-2026-11/criteria.md` antes de la primera corrida; el
  modelo por defecto de `local_commit_msg` solo cambia si el 26B gana según ese umbral.
  - Request: derived: la tarjeta, con la premisa actualizada a la 0.56.0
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
  - Request: derived: sin dependencia YAML en `pyproject.toml`
  - Verify: test tests/test_structured_prefilter.py
- **REQ-097** — `scripts/measure_coalescible.py` cuenta en el log de uso real las llamadas con la misma
  tool, los mismos argumentos y la misma huella de `path` solapadas en el tiempo, sin contar las de
  ventanas de prueba.
  - Request: derived: la tarjeta pide medir antes de construir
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
  - Verify: test tests/test_subagent_nudge.py y una sesión real en T78
- **REQ-100** — Cada fila del log de uso de un subagente lleva el modo del empujón (`nudge`:
  `prompt`, `start_only` u `off`), y `scripts/measure_adoption.py` compara la delegación por modo.
  - Request: derived: «medible y apagable» de la tarjeta
  - Verify: test tests/test_subagent_nudge.py
- **REQ-101** — Laboratorio de modelos nuevos por rol con el corpus de `benchmarks/`: calidad,
  latencia, RAM privada y VRAM en esta PC; el catálogo por defecto solo cambia si un candidato gana
  con datos, y el veredicto queda en `benchmarks/modelos-2026-11/`.
  - Request: "añadir al MISMO PR las funciones nuevas del Backlog del board"
  - Verify: review del veredicto en T78
- **REQ-102** — El panel muestra cada modelo con el rol o los roles que sirve (también `vision` y un
  modelo que sirve a varios roles); ninguno aparece «sin rol» si sirve a alguno.
  - Request: "aparece en el dashboard como ese mismo modelo sin el de eso de la visión, como sin rol. Entonces, ese fallo hay que corregirlo"
  - Verify: test con una config de llama-swap de ese caso y captura del panel (T93)
- **REQ-103** — La fila de la cola de delegaciones (tool, modelo, qué hace y tiempo) no se corta ni se
  solapa con nombres de modelo largos, varias tools en curso o llamadas troceadas; el panel usa más
  ancho útil y el responsive se revisa en tres anchos, sin rediseño.
  - Request: "Hacerle no un rediseño brutal, pero sí un ajuste visual al dashboard. A lo mejor que ocupe todo el ancho"
  - Verify: test de UI y capturas en claro y oscuro antes y después (T94)

### Cierre

- **REQ-047** — Medición P-4 preparada: se comprueba que la versión instalada escribe
  `cooldown-events.jsonl` y el comando del corte del 2026-12-14 queda escrito en `evidence/`,
  con el filtro por versión de REQ-054.
  - Request: "lo que depende de la Mac o de una fecha se prepara y queda abierto"
  - Verify: cmd uv run python scripts/measure_cooldown.py --help
- **REQ-048** — En el Project 3 pasan a «Hecho» las tarjetas resueltas (las que este PR resuelve y las
  que ya lo estaban: «Guardar el proyecto en cada fila del log», «Las mediciones de adopción y el
  panel apartan el propio repo…», «Test intermitente …[role-repeated]», las tres de deuda ya arregladas
  de REQ-059 y la del clasificador de REQ-090, y las de deuda y funciones que cierran REQ-079 y
  REQ-101), y los issues #733–#739 se
  cierran con el PR o con la evidencia de no reproducido.
  - Request: "solucionar todos los issues que tengan pendientes, todos los PR"
  - Verify: cmd gh issue list --state open
- **REQ-049** — El SDD suelto `text-tools-common-cause` queda regularizado (con estado cerrado o
  movido como investigación de referencia) sin romper las 11 citas de otros SDD;
  `delegacion-precisa-y-fiable` no se toca.
  - Request: derived: un SDD sin `state.json` no lo ve `personal-harness` y deja un pendiente invisible
  - Verify: cmd personal-harness sdd list
- **REQ-050** — Todo va en un solo PR, con un commit firmado por tarea que cita su issue o tarjeta; el
  CI entero en verde (también lo que solo sale en `gh pr checks`) antes de mezclar, y tras mezclar
  `scripts/check_main.py` sin checks rojos ni alertas de CodeQL.
  - Request: "trabajarlo todo, pero en un solo PR. En el PR ir comiteando, haciendo referencia a la tarea que se solventó o al issue que se solventó"
  - Verify: cmd uv run python scripts/check_main.py
- **REQ-051** — Se publica la 0.57.0 tocando CHANGELOG, README y `docs/wiki/`; tras publicar, la nota
  de Socket del paquete se compara con la de la 0.56.0 y el entorno local queda en la 0.57.0.
  - Request: "Al final se mezcla y se saca la versión nueva"
  - Verify: cmd local-delegate --version
- **REQ-052** — Una lista «Para Yohan» en `evidence/para-yohan.md` reúne con pasos concretos solo lo que
  únicamente él puede hacer: el alta de GitHub Sponsors y de Polar (datos bancarios, fiscales e
  identidad), publicar los posts de Show HN y Reddit (textos listos en `docs/launch/`), la clave y el
  saldo de OpenRouter, el servidor con GPU, el gasto de cuota en mediciones y el piloto de citas, y las
  pruebas en la Mac; no bloquea el PR.
  - Request: "lo que depende de la Mac o de una fecha se prepara y queda abierto"
  - Verify: review evidence/para-yohan.md
- **REQ-053** — Cada tarea del plan nombra modelo y esfuerzo (tope `medium`) y no corren más de tres
  agentes con código a la vez (el tercero solo si hay recursos: RAM libre suficiente); los de solo lectura no cuentan.
  - Request: "modelo y esfuerzo por tarea"
  - Verify: review plan.md
- **REQ-054** — El turno común (REQ-028) no ensucia la medición P-4: cada fila del log de uso y del
  registro de episodios (`cooldown-events.jsonl`) lleva la versión que la escribió, y el comando del
  corte de 90 días del 2026-12-14 (`scripts/measure_cooldown.py`) solo cuenta las filas con versión
  menor que 0.57.0 (una fila sin versión es anterior y cuenta). Mientras la rama corre en el daemon
  con la versión 0.56.0 antes de publicar, ese tramo se excluye con una ventana `--exclude` anotada
  en `evidence/p4-corte.md`. Un test comprueba que ambos escritores ponen la versión y que el filtro
  separa las filas.
  - Request: derived: Yohan decidió el 2026-11-29 el turno común encendido por defecto y el corte de P-4 filtrado por versión
  - Verify: test tests/test_measure_cooldown_version.py

## Acceptance scenarios

### Scenario: lint_summary de `unittest -v` en verde

- **Given** la salida de `unittest -v` de unos 15 módulos, todo en verde, con `max_words=120`
- **When** se llama `local_lint_summary`
- **Then** el total y los recuentos por módulo salen del programa antes de la prosa y ninguna cifra del modelo los contradice

### Scenario: summarize con un foco que el documento no trata

- **Given** una transcripción sin «Ollama» y `focus="Ollama y vLLM"`
- **When** se llama `local_summarize`
- **Then** el resultado no afirma nada de Ollama como hecho del documento y el aviso nombra el término del foco que el texto no trata

### Scenario: extract con dos candidatos de la misma forma

- **Given** un Markdown con `orgA/Modelo` y `orgB/Modelo-GGUF` y el campo `repo`
- **When** se llama `local_extract`
- **Then** `ambiguous_keys.repo` lista los dos candidatos

### Scenario: backend de pago sin saldo

- **Given** un servidor simulado que responde 402
- **When** se delega cualquier tool
- **Then** el aviso dice que no hay saldo y no se reintenta

### Scenario: pendiente que no se reproduce

- **Given** un defecto cuyo test nuevo pasa sin el arreglo
- **Then** la tarea se cierra como no reproducida con esa evidencia y no se cambia código

## Edge cases and failure behavior

- Las 32 decisiones de `evidence/decisiones.md` están decididas (2026-11-29; opción 1 en todas, la 26 con un
  cambio); ninguna tarea espera respuesta.
- Prueba en vivo que falla (REQ-006, REQ-009, REQ-010): nunca se cierra la tarjeta ni el issue; hay
  tarea de arreglo dentro del PR y la prueba se repite hasta pasar.
- Plan de presupuesto imposible: nunca un prompt pide menos del mínimo por unidad; si no hay
  estrategia viable, se avisa con la cifra mínima.
- Un aviso nuevo de C o D con ruido alto en la prueba en vivo (más de 1 de cada 4 resúmenes reales)
  se ajusta antes de mezclar; no se publica un detector que avisa por todo.
- Migración del token: si el almacén falla, se sigue leyendo lo viejo y `doctor` lo dice; nunca se
  borra lo viejo sin haber escrito lo nuevo.
- Copia de hooks: si la copia nueva falla, la anterior queda intacta.
- `service install` sobre un servicio existente lo actualiza, no lo duplica.

## Non-functional requirements

- Sin dependencias nuevas; si una hiciera falta, pasa por Socket con nota de 0,7 o más.
- Secretos: nunca en claro en ficheros ni en el registro; DPAPI de usuario en Windows; nada de
  secretos en logs, avisos ni evidencia.
- Código e identificadores en inglés; textos de salida en español y en inglés en el catálogo.
- Los tests existentes siguen intactos salvo los que un requisito cambia a propósito (REQ-008,
  REQ-018), y cada cambio de un test existente se justifica en su commit.
- Rendimiento: la batería y las capas comunes no suben más de un 10 % el tiempo de las tools en la
  prueba en vivo.
- Lo que solo sirve al desarrollador va en `scripts/`.

## Non-goals

### Fuera de este PR / queda abierto

- **Medición P-4, corte de 90 días**: es el 2026-12-14; aquí solo se prepara (REQ-047, REQ-054).
- **Retirar `scripts/medir_enfriamiento.py`** (Bloqueado): se borra después del corte del 2026-12-14.
- **SDD `delegacion-precisa-y-fiable`**: espera ese mismo corte; no se toca.
- **Nota de cadena de suministro de Socket** (Bloqueado): necesita un token con `alerts:list` o
  permiso para leer la página con navegador; sigue abierta en el board, fuera de «Para Yohan».
- **Las dos skills `-chat` de Claude Desktop** (Bloqueado): fuera del producto; sigue abierta en el board, fuera de «Para Yohan».
- **Decidir si se recorta el bloque de CLAUDE.md**: necesita la cifra de la medición de control, que
  gasta cuota de Yohan; queda abierta con el banco listo (REQ-046).
- **Ejecutar la medición de control**: gasta cuota; va a «Para Yohan» (gasto de cuota en mediciones).
- **Prueba en la Mac** del puente de Desktop y del LaunchAgent, y en Linux real de `systemd --user`.
- **Prueba de `setup --serve` en un servidor con GPU** y **medición de latencia contra proveedores
  de pago**: tienen coste o necesitan claves; se dejan los scripts listos.
- **Publicar fuera lo que solo puede hacer Yohan**: alta en Sponsors y Polar (identidad, datos
  bancarios y fiscales), publicar Show HN y Reddit (y cuándo publicarlos). Los envíos por GitHub (PR a
  listas awesome, marketplaces de Cline y de Claude Code, `FUNDING.yml`) no están aquí: los hace la
  sesión principal tras publicar la 0.57.0 (T82).
- **Tarjetas de «Backlog» de enterprise y cobro (12 tarjetas)**, por grupo y todas con el motivo
  «decisión de licencia y alcance pendientes; versión propia»: licencia y cobro (licencia del módulo de
  pago, clave de licencia sin conexión con uso gratis hasta 5 usuarios, piloto pagado con 1–3 equipos);
  seguridad y confianza del equipo (autenticación por usuario o máquina en el daemon, políticas «esto
  nunca sale», registro de auditoría a prueba de borrado, paquete de confianza, redactar PII y secretos
  antes de la nube); despliegue y administración del equipo (despliegue con un comando, panel agregado
  del equipo, SSO y roles, gestión de flota de GPU).
- **Encender y apagar la GPU alquilada desde la PC** (aparcada): depende del resultado de REQ-094;
  sigue en «Backlog».

## Traceability

Every requirement maps to a task in `plan.md` and to one row in `verification.md`;
`personal-harness sdd check <slug>` proves it.
