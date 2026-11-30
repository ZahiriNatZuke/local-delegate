# Specification: Puesta al día: board, issues y versión nueva en un solo PR

## Summary

Al terminar, `main` publica la 0.57.0 desde un solo PR con un commit por tarea, cada uno citando su
issue o su tarjeta del Project 3. Quedan cerrados los siete issues abiertos (#733–#739) y resueltas
todas las tarjetas «Por hacer» que no dependen de la Mac, de una fecha, de una cuenta o de dinero.
Las tools de texto dejan de pedir al modelo lo que el programa puede contar, repartir o comprobar, y
avisan cuando hay ambigüedad. Entran el frente de nube y setup y el de difusión en lo que vive en el
repo; lo que necesita a Yohan queda preparado y listado con pasos concretos.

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
  - Verify: cmd uv run python scripts/fidelity_battery.py --offline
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
  marketplaces de Claude Code y de Cline, y el texto del envío a Cline redactado en `docs/launch/`.
  - Request: "entran todas las tarjetas de difusión y producto"
  - Verify: test tests/test_plugin_manifest.py
- **REQ-042** — El texto del plan «Supporter» y un `FUNDING.yml` preparados; el `FUNDING.yml` se
  activa en `.github/` cuando Yohan dé de alta Sponsors.
  - Request: "entran todas las tarjetas de difusión y producto"
  - Verify: review docs/launch
- **REQ-043** — Borrador de la página de servicios (paquetes, alcance, canal de contacto) fuera del
  sitio publicado hasta que Yohan cierre precios y contacto; sin su correo.
  - Request: "entran todas las tarjetas de difusión y producto"
  - Verify: review docs/launch
- **REQ-044** — Borradores de Show HN, r/LocalLLaMA y de los PR a listas awesome (con el formato de
  cada lista) en `docs/launch/`, fuera del paquete.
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

### Cierre

- **REQ-047** — Medición P-4 preparada: se comprueba que la versión instalada escribe
  `cooldown-events.jsonl` y el comando del corte del 2026-12-14 queda escrito en `evidence/`,
  con el filtro por versión de REQ-054.
  - Request: "lo que depende de la Mac o de una fecha se prepara y queda abierto"
  - Verify: cmd uv run python scripts/measure_cooldown.py --help
- **REQ-048** — En el Project 3 pasan a «Hecho» las tarjetas resueltas (las que este PR resuelve y las
  que ya lo estaban: «Guardar el proyecto en cada fila del log», «Las mediciones de adopción y el
  panel apartan el propio repo…», «Test intermitente …[role-repeated]»), y los issues #733–#739 se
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
- **REQ-052** — Una lista «Para Yohan» en `evidence/para-yohan.md` reúne con pasos concretos todo lo
  que necesita su cuenta, su dinero, su cuota o su Mac; no bloquea el PR.
  - Request: "lo que depende de la Mac o de una fecha se prepara y queda abierto"
  - Verify: review evidence/para-yohan.md
- **REQ-053** — Cada tarea del plan nombra modelo y esfuerzo (tope `medium`) y no corren más de dos
  agentes con código a la vez.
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

- Las 22 decisiones de `evidence/decisiones.md` están decididas (opción 1, 2026-11-29); ninguna
  tarea espera respuesta.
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
  permiso para leer la página con navegador; va a «Para Yohan».
- **Las dos skills `-chat` de Claude Desktop** (Bloqueado): fuera del producto; Yohan reinicia Desktop.
- **Decidir si se recorta el bloque de CLAUDE.md**: necesita la cifra de la medición de control, que
  gasta cuota de Yohan; queda abierta con el banco listo (REQ-046).
- **Ejecutar la medición de control**: gasta cuota; va a «Para Yohan».
- **Prueba en la Mac** del puente de Desktop y del LaunchAgent, y en Linux real de `systemd --user`.
- **Prueba de `setup --serve` en un servidor con GPU** y **medición de latencia contra proveedores
  de pago**: tienen coste o necesitan claves; se dejan los scripts listos.
- **Publicar fuera**: alta en Sponsors y Polar, envíos a marketplaces, Show HN, Reddit y listas
  awesome, fecha de lanzamiento.
- **Las 46 tarjetas de «Backlog»**: no son pendientes de la puesta al día.

## Traceability

Every requirement maps to a task in `plan.md` and to one row in `verification.md`;
`personal-harness sdd check <slug>` proves it.
