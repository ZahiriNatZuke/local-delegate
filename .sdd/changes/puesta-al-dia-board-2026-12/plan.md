# Implementation plan: Puesta al día del tablero de diciembre: cierres, mediciones, paquete de confianza y edición para equipos

## Approach

Un solo PR en `local-delegate` (rama `chore/puesta-al-dia-2026-12`, un commit firmado por tarea, con rutas)
y un repo privado nuevo, `local-delegate-team`, en `D:\Projects\local-delegate-team`, con su propio SDD.
El orden lo fijan las dependencias, no el tamaño:

1. Lo que no depende de nada (limpieza y cierres) va primero y en paralelo con los puntos de extensión del
   núcleo, que son el contrato del que depende todo el repo de equipos.
2. El repo de equipos se programa contra ese contrato ya integrado en la rama y revisado por seguridad,
   nunca contra un borrador.
3. Las mediciones corren cuando sus scripts están probados en seco; sus resultados deciden `pinned_tools`,
   el bloque de `CLAUDE.md` y las citas con la regla escrita en la spec.
4. La documentación, la prueba en vivo, la revisión con contexto limpio y la versión van al final, con la
   suite completa también después de `bump_version.py`.

Reparto: la sesión principal coordina, integra, corre lo pesado (suite completa, mediciones, release) y
guarda memoria al cerrar cada tarea. Como mucho dos agentes de código a la vez, cada uno en su worktree o en
su repo, con propiedad de ficheros explícita; los agentes no tocan `state.json`. Encargos por referencia a
este SDD (`T<n>` y `REQ-NNN`) y a `evidence/implementer-brief.md`.

**Propiedad de ficheros en la ola 1:** `src/local_delegate/checks.py`, `resources/i18n/*/doctor.json` y
`resources/hooks/hook_common.py` son del agente A (T5, T6, T7). El agente B empieza por T8 y por la parte de
T9 que no los toca; la sesión principal integra la rama de A y avisa a B, que trae la rama antes de tocar
esos ficheros (el registro en `doctor` de T9 y todo T35).

### Contrato de extensiones (núcleo, `src/local_delegate/extensions.py`, solo biblioteca estándar)

Revisado tras `evidence/plan-review.md` (hallazgos 1 a 11).

```python
GROUP = "local_delegate.extensions"      # entry point: callable register(registry) -> None
POLICY_FILENAME = ".local-delegate-policy.toml"

class Denied(Exception): ...             # una guarda o un sumidero niega; el mensaje va al usuario

@dataclass(frozen=True)
class Identity:
    user: str                 # dueño del token
    kind: str                 # "admin" | "user" | "machine"
    token_id: str | None

@dataclass(frozen=True)
class PolicyDecision:
    action: str               # "allow" | "local_only" | "block"
    mode: str                 # "enforce" | "report"
    rule: str | None          # regla que decide, para el mensaje y la auditoría
    source: str | None        # fichero de política

class Registry:
    def add_authenticator(self, fn): ...        # fn(token: str) -> Identity | None
    def add_call_guard(self, fn): ...           # fn(intent: dict) -> None; antes de ejecutar la tool; puede lanzar Denied
    def add_event_sink(self, fn): ...           # fn(event: dict) -> None; después; Denied retiene la respuesta
    def add_policy_provider(self, fn): ...      # fn(path: Path, policy_file: Path) -> PolicyDecision | None
    def add_web_router(self, router, *, kinds=("admin",)): ...   # tipos de identidad que admite esa ruta
    def add_cli(self, name, configure, run): ...  # subcomando `local-delegate <name> …`

def policy_files(path) -> list[Path]         # de todas las carpetas ancestro, por la ruta escrita y por la real
def decide(path, *, tool, origin) -> PolicyDecision   # combina, falla cerrado y emite el evento `policy`
def load() -> Loaded                         # .registry y .extensions = [{name, version, ok, error}]
```

Semántica (REQ-017, REQ-018, REQ-019); segunda revisión aplicada (hallazgos A a F):

- **Autenticación.** Primero el token del puerto (identidad `admin`); después cada autenticador, solo por
  cabecera `Authorization: Bearer`. Si hay algún autenticador registrado o alguna extensión instalada que no
  cargó, el puerto se envuelve siempre, también sin token del puerto y en los dos montajes
  (`web/auth.py` y `web/metrics.py:1293-1301,1735-1737`). Un autenticador que lanza → 401.
- **Cookie.** La sesión del panel y la prueba de identidad del mod siguen firmadas con el token del puerto y
  solo se entregan a `admin`. Una identidad de extensión nunca recibe cookie: cada petición trae su token y
  la revocación se ve en la siguiente.
- **Permisos por tipo, denegado por defecto.** `admin`: todo, como hoy. `user` y `machine`: solo el turno
  del backend (`web/turn_api.py`) y las rutas que una extensión registre con ese tipo en `kinds`. `/mcp`,
  el panel y el resto de `/api/` son solo de `admin`.
- **Identidad de la petición.** Se guarda en el contexto de la petición (como el origen del cliente en
  `clients.py`) y de ahí va a la fila de uso, también en llamadas que comparten trabajo (`coalesce.py`).
- **Guardas y sumideros.** Antes de ejecutar una tool, cada guarda recibe la intención
  `{tool, path, user, backend, policy}`; `Denied` o cualquier otra excepción impiden la ejecución. Después,
  cada sumidero recibe la fila; `Denied` retiene la respuesta y devuelve el error; otra excepción se cuenta
  y se muestra en `local_status` sin romper la llamada. Qué es obligatorio lo decide la extensión por
  llamada (según el modo de la política), no el registro.
- **Decisión de política (`decide`).** Evalúa los ficheros de política de todas las carpetas ancestro, por
  la ruta escrita y por la real. Al combinar se compara primero el modo y después la acción: una decisión en
  `enforce` gana a cualquiera en `report`, y dentro del mismo modo gana la acción más restrictiva. Fichero ilegible o que el proveedor no interpreta
  → `block` siempre. Proveedor que lanza, o extensión instalada que no carga, con fichero de política
  presente → `block`. Fichero de política y ningún proveedor → `block` si existe la marca de «política
  exigida» en el directorio de datos; si no, `allow` con aviso. Toda decisión distinta de `allow` se emite
  como evento `policy` a los sumideros; en `enforce`, un sumidero que niega convierte la decisión en `block`.
- **Política en el MCP.** `_check_path` llama a `decide`. `local_only` se cumple si el backend es local o
  está declarado propio (`config.backend_is_llamaswap()`, que `team join` fija); con API de pago se niega.
- **Puerta de los clientes.** `resources/hooks/policy_gate.py` corre siempre con el intérprete del entorno
  instalado (ruta absoluta escrita por `install`; en el plugin, `ld_bin`), así que importa el núcleo y la
  extensión en su propio proceso: no pregunta al daemon ni lanza la CLI, y no manda ningún token a nadie.
  Primero busca ficheros de política con solo la biblioteca estándar; si no hay, termina sin importar nada
  más. Si hay, llama a `decide`. Cualquier excepción, fallo de importación o plazo agotado con fichero de
  política presente bloquea. El bloqueo va como respuesta JSON de denegación del hook (el lanzador
  `hook.py` nunca sale con 2), no por código de salida. El plazo total es menor que el del hook.
- **Registro de la puerta.** `install` (y `update`) la registran en Claude Code (settings: `Read`, shell,
  `Edit|Write`) y en Codex, con o sin `--enable-read-hook`, cuando hay un proveedor de política instalado o
  la marca de «política exigida»; sin eso no se añade ninguna entrada. El hook de lectura del plugin y el mod
  (`hook_classify.py`) llaman a la misma puerta antes de sus filtros. `doctor` da error si hay proveedor o
  marca y falta la puerta en algún cliente instalado, si su intérprete ya no existe, o si la instalación no
  tiene un intérprete estable que registrar (`uvx`, editable o `.venv`). `update` conserva los paquetes
  añadidos al entorno (`install_origin.py`). `team join` registra la puerta en los clientes detectados y
  falla con un error claro si no puede.
- **Ficheros de política.** En `enforce`, `Edit` y `Write` sobre un fichero de política, o la creación de
  uno por debajo de otro, se bloquean.

### Reparto de la edición para equipos

- **Máquina de cada persona (rol `client`):** núcleo + `local-delegate-team` en el mismo entorno de `uv tool`.
  Registra el proveedor de política, la guarda y el sumidero de auditoría local encadenada y el reenvío de
  filas (sin contenido) al servidor con el token del usuario. No registra autenticadores.
- **Servidor del equipo (rol `server`):** el mismo daemon con `local-delegate-team`: registra el autenticador,
  emite y revoca tokens, valida la licencia, recibe las filas, guarda la auditoría central y sirve el panel
  al administrador. Al lado, llama-swap (backend, con su clave interna) y Caddy (TLS), que valida cada
  petición de inferencia contra el daemon (`forward_auth`) antes de pasarla a llama-swap.

## Ordered tasks

<!-- One checklist item per task: "- [ ] T<n> — title (REQ-NNN, ...)". Close it with [x]; drop it with
"- [-] T<n> ... dropped: <reason>". Every requirement needs at least one task that is not dropped. -->

### Ola 0 — Limpieza (sesión principal)

- [x] T1 — CI de `main` en verde: relanzar el trabajo de macOS cancelado, revisar el diff del PR #804 contra lo que el producto dice de los límites, mezclarlo, relanzar el vigilante y mezclar en serie los PR de dependencias en verde (REQ-001)
  - Files or modules: ninguno del repo (el artículo de límites añade una superficie al mismo límite; los límites no cambian)
  - Verification: `gh run list --branch main --limit 10` sin `failure` ni `cancelled` pendientes; `gh pr list` sin los PR #800–#804
  - Depends on: none
- [x] T2 — Test de descarga que no dependa de la carpeta de logs aislada, y PR #799 en verde (REQ-002, REQ-001)
  - Files or modules: `tests/test_setup_local.py`
  - Verification: `pytest tests/test_setup_local.py -q`; control positivo: con un fichero ajeno en `tmp_path` el test sigue pasando y con uno en la carpeta de descarga falla
  - Depends on: none

### Ola 1 — Cierres y contrato (agente A = T3–T7; agente B = T8–T10 y T35)

- [x] T3 — Registrar el corte de 90 días del enfriamiento, documentar que los valores no están medidos y cerrar el SDD `delegacion-precisa-y-fiable` (REQ-003)
  - Files or modules: `.sdd/changes/delegacion-precisa-y-fiable/verification.md` y `plan.md`, `docs/wiki/Configuration.md`, `docs/wiki/Configuration.en.md` (el cierre con `personal-harness sdd` lo hace la sesión principal)
  - Verification: `personal-harness sdd check delegacion-precisa-y-fiable`; `scripts/check_bilingual_docs.py`
  - Depends on: none
- [x] T4 — Borrar `scripts/medir_enfriamiento.py`, sus dos tests y sus excepciones, y salida UTF-8 de `measure_cooldown.py --json` (REQ-004)
  - Files or modules: `scripts/medir_enfriamiento.py`, `scripts/measure_cooldown.py`, `tests/test_measure_cooldown.py`, `scripts/data/name_exceptions.json`, `tests/data/uncatalogued_exceptions.json`, `.sdd/changes/english-names-bilingual-output/rename-exceptions.md`, la lista de scripts retirados
  - Verification: `pytest tests/test_measure_cooldown.py tests/test_detect_spanish_names.py -q`; test nuevo que lee la salida `--json` como UTF-8 con consola cp1252 simulada
  - Depends on: T3
- [x] T5 — `doctor`: nombres retirados en el lanzador del daemon y en el `settings.local.json` de cada proyecto (REQ-005)
  - Files or modules: `src/local_delegate/checks.py` (bloque de nombres retirados), `tests/test_doctor_retired_names.py`, `resources/i18n/*/doctor.json`
  - Verification: `pytest tests/test_doctor_retired_names.py -q` con un nombre retirado inyectado en el registro (control positivo: sin el arreglo, el test nuevo falla)
  - Depends on: none
- [x] T6 — Variable validada para el plazo del sondeo del hook, aviso en `doctor` de un valor inválido, criterio de 250 ms y medición de latencia a tres proveedores (REQ-006)
  - Files or modules: `src/local_delegate/resources/hooks/hook_common.py`, `src/local_delegate/checks.py`, `resources/i18n/*/doctor.json`, `tests/test_hook_probe_timeout.py`, `docs/wiki/Configuration.md` y `.en.md`, `evidence/hook-latency.md`
  - Verification: `pytest tests/test_hook_probe_timeout.py -q`; `scripts/measure_hook_latency.py --probe-url` contra tres orígenes públicos (solo el saludo TLS, sin clave)
  - Depends on: T5 (mismo fichero `checks.py`, en serie dentro del agente A)
- [x] T7 — Puente de Desktop en macOS: pista de `doctor`, wiki y docstring (REQ-007)
  - Files or modules: `src/local_delegate/checks.py` (`desktop_fix_hint`), `src/local_delegate/desktop_bridge.py` (docstring), `resources/i18n/*/doctor.json`, `docs/wiki/Claude-plugin.md` y `.en.md`, tests de Desktop
  - Verification: `pytest tests/test_desktop_config.py -q` y el test de la pista con `sys.platform` simulado a `darwin`
  - Depends on: T6 (mismo fichero, en serie)
- [x] T8 — `extensions.py`: registro, carga por entry points, `Denied`, `policy_files` y estado de cada extensión (REQ-016, REQ-017)
  - Files or modules: `src/local_delegate/extensions.py` (nuevo), `tests/test_extensions.py` (nuevo), `tests/fixtures/` con extensiones de prueba (una sana, una que no importa, una que lanza)
  - Verification: `pytest tests/test_extensions.py -q`; la suite sin extensiones no cambia
  - Depends on: none
- [x] T9 — Enganches en el daemon, el servidor y la CLI: envoltura del puerto en los dos montajes, permisos por tipo, cookie solo para `admin`, identidad en el contexto y en la fila (también en llamadas compartidas), guardas y sumideros alrededor de cada tool, rutas web, subcomandos y estado en `doctor` y `local_status` (REQ-016, REQ-017, REQ-018)
  - Files or modules: `src/local_delegate/daemon.py`, `src/local_delegate/web/auth.py`, `src/local_delegate/web/metrics.py` (montajes), `src/local_delegate/web/turn_api.py`, `src/local_delegate/server.py` (envoltura de las tools, fila de uso y `local_status`), `src/local_delegate/clients.py`, `src/local_delegate/coalesce.py`, `src/local_delegate/cli.py`, `src/local_delegate/checks_extensions.py` (nuevo) y su registro en `checks.py` (después de integrar T7), i18n
  - Verification: `pytest tests/test_extensions.py -q` con un test por camino de REQ-017 (a–e): extensión rota y sin token → 401; autenticador que lanza → 401; guarda que lanza → la tool no se ejecuta; sumidero que niega → respuesta retenida; identidad `user` en `/mcp` → 403; Basic con token de usuario → sin cookie
  - Depends on: T8; el registro en `checks.py` espera a T7
- [x] T10 — `decide`: combinación de los ficheros de política de todos los ancestros (ruta escrita y real), fallo cerrado, marca de «política exigida», evento `policy` a los sumideros, y su uso en `_check_path` con `local_only` según el backend (REQ-019)
  - Files or modules: `src/local_delegate/extensions.py`, `src/local_delegate/server.py` (`_check_path`), `tests/test_extension_policy.py` (nuevo)
  - Verification: `pytest tests/test_extension_policy.py -q` con tabla (`allow`, `local_only`, `block` × `enforce`, `report` × backend local, propio con dominio público, de pago) y casos: fichero de subcarpeta en `report` bajo uno en `enforce` (gana `enforce`), enlace que apunta fuera del repo (sigue bajo la política), fichero ilegible (bloquea), proveedor que lanza (bloquea), sin proveedor con marca (bloquea) y sin marca (avisa), sumidero que niega en `enforce` (bloquea)
  - Depends on: T9
- [x] T35 — Puerta de política en los clientes: `policy_gate.py` con el intérprete del entorno, su registro en `install` y `update` (Claude Code y Codex) sin depender de `--enable-read-hook`, llamada desde el hook del plugin y desde el mod antes de sus filtros, bloqueo de `Edit`/`Write` sobre ficheros de política, error de `doctor` si falta, y `update` que conserva los paquetes añadidos (REQ-019)
  - Files or modules: `src/local_delegate/resources/hooks/policy_gate.py` (nuevo), `hook_entry.py`, `suggest_delegate_read.py`, `suggest_delegate_shell.py`, `read_classifier.py` (todas las rutas de una orden), `hook_common.py` (solo la llamada a la puerta), `src/local_delegate/hook_classify.py`, `src/local_delegate/codex_reads.py`, `src/local_delegate/codex_hooks.py`, `src/local_delegate/install.py`, `src/local_delegate/update.py`, `src/local_delegate/install_origin.py`, `src/local_delegate/checks_extensions.py`, `resources/claude-plugin/local-delegate/mod/read.js` y `hooks/hooks.json`, `register.js` regenerado, `tests/test_policy_gate.py` (nuevo), `tests/test_plugin_migration.py` (conteos)
  - Verification: `pytest tests/test_policy_gate.py -q`: instalación por defecto (sin `--enable-read-hook`) con proveedor → `Read` y `cat` de un fichero `block` se bloquean; sin proveedor ni marca → ninguna entrada nueva en settings; fichero pequeño, interruptor apagado, rango y dos rutas en una orden → se consultan; excepción, fallo de importación y plazo agotado → bloquean; `Edit` del fichero de política y `Write` de uno nuevo por debajo → bloquean en `enforce`; `doctor` da error sin la puerta; `update` propone la reinstalación con los paquetes añadidos; test `perf` del presupuesto sin fichero de política; con el mod, un fichero `block` no devuelve ni contenido ni resumen (`claude plugin test` en local)
  - Depends on: T10, T6 y T7 (trae la rama con `hook_common.py` y `checks.py` ya integrados)
- [x] T11 — Revisión de seguridad del contrato y de sus enganches antes de construir encima (REQ-017, REQ-019)
  - Files or modules: `evidence/security-review-contract.md`
  - Verification: revisión del agente de seguridad sin hallazgos con vía de ataque abierta; los que salgan se arreglan con test
  - Depends on: T35

### Ola 2 — Repo de equipos y scripts de medición (agente C = repo de equipos; agente D = scripts)

- [x] T12 — Crear el repo privado `local-delegate-team` en `D:\Projects\local-delegate-team`: esqueleto, licencia comercial, `uv`, CI, protección, README y wiki en dos idiomas, `.sdd/`, roles `client` y `server` y registro del entry point (REQ-020)
  - Files or modules: repo nuevo completo
  - Verification: `gh repo view ZahiriNatZuke/local-delegate-team --json visibility,name`; CI del repo en verde con un test que carga la extensión contra el núcleo de la rama
  - Depends on: T11
- [x] T13 — Tokens por persona o máquina, su autenticador y la ruta de validación para el proxy del backend (REQ-021)
  - Files or modules: repo de equipos: `src/local_delegate_team/tokens.py`, `auth.py`, CLI `team token`, `tests/test_tokens.py`
  - Verification: `pytest tests/test_tokens.py -q` (alta, lista, hash en disco, tiempo constante, y revocación que da 401 en la petición siguiente al turno, a la recogida y a la validación de inferencia)
  - Depends on: T12
- [x] T14 — Auditoría encadenada con fila de intención y de resultado, verificador y ancla (REQ-022)
  - Files or modules: repo de equipos: `src/local_delegate_team/audit.py`, CLI `team audit`, `tests/test_audit.py`
  - Verification: `pytest tests/test_audit.py -q` con mutantes (fila editada, borrada, reordenada, final truncado) y con escritura fallida: en `enforce` la tool no se ejecuta o la respuesta se retiene, y un evento `policy` de la puerta que no se puede escribir bloquea la lectura; en `report` sigue con aviso
  - Depends on: T12 (el modo viene en `PolicyDecision`, del contrato de T8)
- [x] T15 — Licencia Ed25519 sin conexión, límite de 5 usuarios y herramienta de emisión; nota de Socket de `cryptography` (REQ-026, REQ-027)
  - Files or modules: repo de equipos: `src/local_delegate_team/license.py`, `tools/issue_license.py`, `tests/test_license.py`, `pyproject.toml`
  - Verification: `pytest tests/test_license.py -q` (firma falsa, vencida, gracia de 30 días, reloj atrás, sexto usuario); depscore de Socket ≥ 0,7 (comprobado el 2026-12-23: `cryptography` 50.0.0 con 100 en todo)
  - Depends on: T13
- [x] T16 — `measure_read_escapes.py`: sesiones de Codex y lecturas frenadas por el mod; informe y aplicación de la regla del 5 % (REQ-008)
  - Files or modules: `scripts/measure_read_escapes.py`, `scripts/measure_read_paths.py`, `tests/test_read_escape_measure.py`, `evidence/read-escapes.md`
  - Verification: `pytest tests/test_read_escape_measure.py -q` con transcripts sintéticos de Claude Code y de Codex; corrida real de 30 y 90 días
  - Depends on: none
- [x] T17 — Banco real de la medición de control con cuatro brazos (REQ-009, REQ-010)
  - Nota del cierre: **REQ-010 no está cumplido.** La etiqueta está aquí solo para que el requisito conserve una tarea viva en la trazabilidad: de la medición de control queda hecho el banco; correrla está aplazado por orden del dueño (T26).
  - Files or modules: `scripts/control_measurement.py`, `tests/test_control_measurement.py`
  - Verification: `pytest tests/test_control_measurement.py -q`; `--dry-run` con coste estimado y huella de `~/.claude.json` sin cambios
  - Depends on: none
- [x] T18 — MCP stdio propio del banco para el piloto de citas (REQ-012)
  - Files or modules: `scripts/adoption_experiment.py`, `tests/test_adoption_experiment.py`
  - Verification: `pytest tests/test_adoption_experiment.py -q`; `--citations --dry-run` deja de negarse con el MCP por HTTP
  - Depends on: T17 (mismo agente, en serie)
  - Nota del cierre: **REQ-012 no está cumplido.** Aquí solo queda hecho el MCP propio del banco; el piloto de citas está aplazado por orden del dueño (T28). La etiqueta está solo para la trazabilidad.

- [x] T36 — Huecos de Codex que halló T16 (`cat` con tubería y `cat` parcial por encima del 5 % de sus lecturas grandes): comprobar que el lector reconoce un bloqueo en una sesión de Codex y qué hace hoy el hook de Codex con esas dos formas; si el hueco es real, cerrarlo en el camino de Codex sin bloquear lo que la persona pidió (REQ-008)
  - Files or modules: `src/local_delegate/codex_reads.py`, `scripts/measure_read_escapes.py` (solo si el lector no ve los bloqueos de Codex), `tests/test_codex_reads.py`, `tests/test_read_escape_measure.py`, `evidence/read-escapes.md`
  - Verification: `pytest tests/test_codex_reads.py tests/test_read_escape_measure.py -q`; nueva corrida de 30 y 90 días con la conclusión escrita en la evidencia
  - Depends on: T16, T35 (mismo fichero `codex_reads.py`)
- [x] T37 — Arreglar los 11 hallazgos de la revisión de seguridad del contrato (`evidence/security-review-contract.md`): escrituras de la política que la puerta no ve, `local_only` con backend sin declarar, puerta que falla abierta al caerse, otros MCP, marca y ajustes sin proteger, nombre canónico y topes en silencio (REQ-017, REQ-019)
  - Files or modules: `src/local_delegate/resources/hooks/read_classifier.py`, `policy_gate.py`, `src/local_delegate/hook_entry.py`, `hook.py`, `extensions.py`, `policy_install.py`, `codex_reads.py`, `server.py` (`_backend_is_own`), `config.py`, `checks_extensions.py`, `tests/test_policy_gate.py`, `tests/test_policy_install.py`, `tests/test_extension_policy.py`
  - Verification: un test por hallazgo con su control positivo (falla sin el arreglo); los tests existentes de la puerta y del clasificador siguen verdes
  - Depends on: T11, T36 (mismos ficheros)

### Ola 3 — Resto del repo de equipos y paquete de confianza (agente C sigue; agente E = confianza)

- [x] T19 — Políticas `.local-delegate-policy.toml`, su proveedor, `team policy check` y `team policy export` (REQ-023)
  - Files or modules: repo de equipos: `src/local_delegate_team/policy.py`, `tests/test_policy.py`
  - Verification: `pytest tests/test_policy.py -q` con tabla de políticas, combinación de ficheros de varios ancestros, fichero roto (bloquea siempre y dice la línea), rol ausente o inválido (la extensión no carga) y decisión escrita en la auditoría
  - Depends on: T14
- [x] T20 — Recogida central (usuario según el token, sin duplicados, con tope de tamaño) y panel del equipo con CSV, hoja de impresión y aviso de licencia (REQ-024)
  - Files or modules: repo de equipos: `src/local_delegate_team/collector.py`, `forwarder.py`, `web/`, `tests/test_team_dashboard.py`
  - Verification: `pytest tests/test_team_dashboard.py -q` (fila con `user` falso → gana el del token; fila repetida → una; cuerpo grande → 413); capturas en claro y oscuro con Playwright sobre un daemon aislado
  - Depends on: T13, T14, T15
- [x] T21 — `team deploy init` (Compose, Caddy con validación de cada petición de inferencia, llama-swap con clave interna) y `team join` que declara el backend como propio y deja la marca de «política exigida» (REQ-025, REQ-021, REQ-023)
  - Files or modules: repo de equipos: `src/local_delegate_team/deploy.py`, `join.py`, `resources/deploy/`, `tests/test_deploy.py`
  - Verification: `pytest tests/test_deploy.py -q`; `docker compose config` sobre lo generado; el daemon se niega a escuchar en `0.0.0.0` sin token; tras `team join`, `local_only` acepta el backend del equipo con dominio público; con el núcleo ya instalado y la extensión añadida después, `team join` registra la puerta y un `Read` de un fichero `block` se bloquea (y si no puede registrarla, `join` falla con error)
  - Depends on: T13
  - Nota del cierre: la negativa a escuchar en `0.0.0.0` sin token no se implementó en esta tarea (el autenticador del rol de servidor respondía 401); la revisión final lo señaló y se implementó en el núcleo para la 0.58.1 (`tests/test_daemon.py`). Ver REQ-025.
- [x] T22 — Revisión de seguridad del repo de equipos (tokens, auditoría, políticas, licencia, recogida, despliegue) (REQ-021, REQ-022, REQ-023, REQ-026)
  - Files or modules: repo de equipos: `.sdd/…/evidence/security-review.md`
  - Verification: sin hallazgos con vía de ataque abierta; los que salgan, arreglados con test (revisión hecha el 2026-12-24: 11 hallazgos, 1 alto; los 11 arreglados con test y control en el PR #6 de `local-delegate-team`, con revisión limpia de los arreglos; el informe y el lote de arreglos están en el repo de equipos, `evidence/security-review.md` y su tarea T12)
  - Depends on: T19, T20, T21, T15
- [x] T23 — SBOM y attestations en `publish.yml` (REQ-013)
  - Files or modules: `.github/workflows/publish.yml`, `tests/test_publish_workflow.py` (nuevo), `docs/wiki/Publishing.md` y `.en.md`
  - Verification: `pytest tests/test_publish_workflow.py -q` (pasos presentes, acciones fijadas por SHA, permisos mínimos); `uv export --format cyclonedx1.5` local
  - Depends on: none
- [x] T24 — Página de seguridad en wiki y sitio, diagrama de flujo de datos, modelo de amenaza y límites de la puerta de política, y `SECURITY.md` en dos idiomas (REQ-014)
  - Files or modules: `docs/wiki/Security.md` y `.en.md` (nuevas), `docs/wiki/_Sidebar*.md`, `SECURITY.md`, `SECURITY.es.md`, `scripts/build_site.py` si hace falta
  - Verification: `scripts/check_bilingual_docs.py`; cada afirmación del diagrama cita el módulo que la cumple
  - Depends on: T35
- [x] T25 — Borradores del cuestionario VSAQ y del DPA en `docs/trust/`, fuera del sdist (REQ-015)
  - Files or modules: `docs/trust/` (nuevo), `pyproject.toml` (exclusiones del sdist), el test del sdist limpio
  - Verification: revisión: cada respuesta cita su respaldo; sin datos personales; marcados como borrador; test del sdist en verde
  - Depends on: T24

### Ola 4 — Mediciones y decisiones (sesión principal)

> Aplazada por orden del usuario (2026-12-24): T26, T27 y T28 necesitan su inicio de sesión y no se
> corren en esta sesión. Condición previa nueva: el banco no puede lanzar nada que abra un navegador o una
> aplicación del usuario con `HOME`, `USERPROFILE`, `APPDATA` o `LOCALAPPDATA` redirigidos (ver L7 del brief).

- [-] T26 — Correr la medición de control (necesita un inicio de sesión del usuario en el perfil limpio) y publicar el resultado (REQ-010)
  - dropped: aplazada por orden del dueño el 2026-12-24 (no se le pide iniciar sesión en el perfil limpio); sigue en la tarjeta «Medición de control con una instalación limpia en proyectos ajenos», bloqueada
  - Files or modules: `evidence/control-measurement.md`, `docs/wiki/Savings-and-metrics.md` y `.en.md`
  - Verification: evidencia con corridas válidas por brazo, adopción y ahorro; ventana `test-window` abierta y cerrada
  - Depends on: T17
- [-] T27 — Aplicar la regla a `pinned_tools` y al bloque de `CLAUDE.md` (REQ-011)
  - dropped: depende de la medición de control, aplazada por orden del dueño; `pinned_tools` y el bloque de `CLAUDE.md` no cambian y sus tarjetas lo dicen
  - Files or modules: `plugin.json`, `mod/pinned-tools.js`, `register.js` regenerado, `tests/test_mod_static.py`, `src/local_delegate/resources/memory/`, `tests/test_memory_block.py` (nuevo: fija la plantilla que la regla deje), docs que citan las 4 tools
  - Verification: `pytest tests/test_mod_static.py tests/test_memory_block.py -q` y `claude plugin test` en local; la evidencia dice qué regla se disparó
  - Depends on: T26
- [-] T28 — Correr el piloto de citas y aplicar su veredicto (REQ-012)
  - dropped: piloto aplazado por orden del dueño junto con las mediciones de perfil limpio; sigue en la tarjeta «Citas literales con su número de línea», bloqueada
  - Files or modules: `evidence/citations-pilot.md`; si gana: `src/local_delegate/citations.py`, `tests/test_citations.py`, wiki `Tools`
  - Verification: evidencia con el veredicto y las corridas por variante; si hay cambio, `pytest tests/test_citations.py -q` y batería de fidelidad sin empeorar
  - Depends on: T18

### Ola 5 — Cierre (sesión principal)

- [x] T29 — Documentación: CHANGELOG, README (es y en), wiki y página pública de la edición para equipos (REQ-028)
  - Files or modules: `CHANGELOG.md`, `README.md`, `README.es.md`, `docs/wiki/`
  - Verification: `scripts/check_bilingual_docs.py`; `scripts/check_local.py`
  - Depends on: T35, T27, T28, T22
- [x] T38 — Issue #807: una tool de texto que entra en bucle (la misma línea repetida hasta agotar `max_tokens`) entrega el bucle; detectarlo en el camino común de las tools de texto, recortarlo, reintentar una vez y avisar (REQ-029)
  - Files or modules: `src/local_delegate/server.py` (camino común de salida de las tools de texto), i18n de avisos, tests
  - Verification: test con respuesta del backend en bucle (se recorta, se reintenta una vez y sale el aviso) y control positivo; los tests de las tools de texto siguen verdes
  - Depends on: none
- [x] T33 — Prueba en vivo del núcleo con el repo de equipos en esta PC, dentro de una ventana `test-window`: token de usuario, permisos por tipo, política en `enforce` y en `report`, auditoría y su verificador, recogida y panel (REQ-017, REQ-019, REQ-021, REQ-022, REQ-023, REQ-024)
  - Files or modules: `evidence/live-test.md` y capturas
  - Verification: cada escenario de aceptación de la spec con su resultado; daemon aislado con `LOCAL_DELEGATE_LOG_DIR` propio y, al final, el daemon real intacto (`local_status`)
  - Depends on: T22, T29
  - Nota del cierre: no todos los escenarios de aceptación se vieron en vivo: «extensión rota sin token del puerto» y «política rota» solo tienen tests; «token revocado» y «sexto usuario» constan en vivo en `t12-fixes.md` del repo de equipos. Lo lista `verification.md`, «Sin comprobar en vivo».
- [x] T30 — Revisión final con contexto limpio, suite completa, versión 0.58.0, PR, CI, publicación, entorno local actualizado y nota de Socket de la versión (REQ-029)
  - Files or modules: `pyproject.toml` y lo que toca `scripts/bump_version.py`; `review.md`, `verification.md`
  - Verification: `gh pr checks`; suite completa antes y después del bump; `local-delegate --version`; `local_status` vivo
  - Depends on: T33
- [x] T34 — Fijar el repo de equipos a la 0.58.0 publicada, con su CI en verde y su SDD cerrado (REQ-020, REQ-029)
  - Files or modules: repo de equipos: `pyproject.toml`, `uv.lock`, su `.sdd/`
  - Verification: CI del repo de equipos en verde contra `local-delegate-mcp==0.58.0`
  - Depends on: T30
- [x] T31 — Project 3: tarjetas a «Hecho», descartadas anotadas y tarjetas nuevas para lo que queda (REQ-030, REQ-011)
  - Nota del cierre: **REQ-011 no está cumplido.** La etiqueta está aquí solo para la trazabilidad: la regla de `pinned_tools` y del bloque de `CLAUDE.md` no se aplicó porque no se midió; no cambia nada y sus tarjetas, bloqueadas, dicen que está aplazado (T27).
  - Files or modules: Project 3
  - Verification: `gh project item-list 3 --owner ZahiriNatZuke`
  - Depends on: T30
- [x] T32 — Memoria al cerrar cada tarea, nota de jornada en el vault, puerta `memory` y cierre de los dos SDD (REQ-031)
  - Files or modules: vault `projects/local-delegate/`, `MEMORY.md`, `handoff.md`
  - Verification: `personal-harness sdd check` sin cambios abiertos; linter de memoria sin errores
  - Depends on: T31, T34

## Test strategy

- Unit: cada tarea lleva su test con control positivo (el test falla sin el arreglo o con el mutante). Tablas
  de casos para política y licencia; mutantes para la cadena de auditoría; un test por camino de fallo cerrado.
- Integration: extensiones de prueba en `tests/fixtures/` ejercitan el contrato en el núcleo; el repo de
  equipos corre sus tests contra el núcleo de la rama; daemon aislado con `LOCAL_DELEGATE_LOG_DIR` propio.
- End-to-end or manual: T33 (prueba en vivo de núcleo más equipos) y las mediciones T26 y T28, que son
  `claude -p` reales en perfil limpio.
- Security and secret scanning: revisión de seguridad en T11 y T22; `personal-security-check` antes de cada
  commit de dependencias y antes de publicar; GitGuardian y CodeQL en el PR.

## Migration and compatibility

- Núcleo: solo se añade. Sin extensiones no cambia nada; `user` en la fila es opcional; la variable del
  plazo del hook es nueva y opcional. Con una extensión instalada que no carga, el puerto pasa a exigir
  credencial (fallo cerrado, anunciado en el CHANGELOG).
- `pinned_tools` y el bloque de `CLAUDE.md` solo cambian si la medición lo decide; si cambian, `update`
  reescribe el bloque gestionado y el CHANGELOG lo anuncia como cambio de valor por defecto.
- El envoltorio `medir_enfriamiento.py` desaparece: quien siga la orden vieja de un `verification.md` cerrado
  usa `measure_cooldown.py` (anotado en el CHANGELOG).
- Vuelta atrás: cada tarea es un commit; el repo de equipos es opcional y desinstalable sin tocar el núcleo.

## Plan review

Revisión adversarial en `evidence/plan-review.md` (2026-12-23): ronda 1 con 6 bloqueantes, 8 importantes
y 1 menor; ronda 2 con 1 bloqueante, 4 importantes y 1 menor; ronda 3 `approve` con 1 importante (T21). Todos
aplicados en esta versión del plan y en la spec.

- [x] Every requirement maps to at least one task and verification step.
- [x] Risky or destructive operations have safeguards and rollback.
- [x] Dependencies and configuration changes are explicit.
- [x] The plan does not include unrelated work.
