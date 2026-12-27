# Implementation plan: 0.60.0: token también en loopback, IPv6, arranque rápido, instalación interactiva y los dos fallos de la Mac

## Approach

Todo en la sesión principal, en serie: casi todas las piezas comparten `install.py`, `checks.py` y `daemon.py`. Primero
lo acotado (fallos de la Mac, arranque), después IPv6, que fija cómo se monta una URL, luego el token y al final `setup`.

Decisiones:

- `daemon_client.py` (hoja): sondas HTTP y registro de `daemon.json`. `backend_view.py` (hoja): las funciones puras
  de `server` que usa `doctor`. `daemon` y `server` las reexportan.
- `config.daemon_base_url(host, port)` y `config.reachable_host(host)`: única forma de montar la URL y de saber a qué
  dirección preguntar.
- **Dónde vive el token.** Uno por usuario, compartido por todos sus daemons. Orden de lectura único, dentro de
  `keychain.read`, para daemon, `token --header`, puente, `doctor` y CLI: fichero `port-token` si existe, y si no el
  almacén; delante de los dos, la variable del proceso, y como último recurso el registro de Windows, que se mira antes
  de generar. En el reintento tras un 401 se salta la variable: puede ser la vieja. El fichero va en `~/.config/local-delegate/`, que no depende de ninguna
  variable. En macOS se consulta igual.
- **Ausente no es error.** `credential_store.lookup` devuelve valor, ausente o error (macOS: código 44 es ausente;
  `secret-tool`: código 1 sin stderr; Windows: 1168). Solo «ausente» genera. Con error: en Linux se usa el fichero, que
  desde entonces manda para todos, igual que si falla al escribir; en Windows y macOS se reintenta unos segundos y, si
  sigue, no se escribe nada y `serve` sale con 75 y lo dice.
- **Antes de escribir un puente o un helper** en una entrada, el token efectivo del daemon se copia al almacén (o al
  fichero) y se comprueba leyéndolo. Si no coincide, la entrada no se toca y se dice.
- **La URL no se pierde:** el puente de Codex y opencode lleva `--url` cuando no es la de por defecto.
- **Caché.** La ausencia del token no se recuerda. Tras un 401, `query_daemon`, `query_backend` y el puente olvidan el
  valor y releen una vez.
- **Generar** ocurre en `serve` y en el panel de los procesos stdio, no en `build_app`, bajo un `FileLock` y releyendo
  dentro.
- **Fichero.** `O_CREAT|O_EXCL` en 0600, carpeta 0700; al leer se exige fichero normal, dueño propio y sin permisos para
  otros. En Windows solo se usa con la señal de abajo.
- **Señal explícita de aislamiento:** `LOCAL_DELEGATE_CREDENTIAL_STORE=file` pone el token en la carpeta de datos, no
  toca el almacén y no migra clientes. Para contenedores y pruebas; los hijos de la suite la llevan siempre.
- **Migración al arrancar.** Con el puerto ya abierto, en un hilo, y en cada arranque (idempotente). Solo entradas HTTP
  cuya URL es el host y puerto donde ese daemon escucha (`localhost`, `127.0.0.1` y `[::1]` equivalen si las atiende) y
  sin credencial, o con nuestra variable cuando el daemon no la tiene. Se relee y compara justo antes de reemplazar
  (`update_config_json`). Lo que no se pueda, al log y a `doctor`.
- **Modo `bridge`** reconocido en un solo sitio (`desktop_config.is_bridge_entry`, que acepta `--url` y las formas de
  Codex y opencode), que cuenta como «habla con el
  daemon» en `_infer_mcp_mode`, `_daemon_applies`, `_entry_auth` y `_probe_mcp_credential`; `doctor` prueba ejecutable y
  token como con Desktop, y `update` corrige la ruta si el ejecutable se movió.
- **Panel.** La orden escribe un HTML local en 0600 que hace un POST con un código firmado (HMAC, dominio propio, 60 s).
  El daemon lo gasta de forma atómica, rechaza los emitidos antes de su arranque, responde con la cookie, `no-store`,
  `no-referrer` y redirección a `/`. Con las sesiones desactivadas, la orden lo dice y no abre nada.

## Ordered tasks

- [x] T1 — Permisos de la config de Claude Desktop y sus copias (REQ-014)
  - Files or modules: `desktop_config.py`, `checks.py`
  - Verification: tests POSIX y de `doctor`
  - Depends on: none
- [x] T2 — `service start` dice la causa y `service status` si responde (REQ-013, REQ-015)
  - Files or modules: `update.py`, `service.py`
  - Verification: tests
  - Depends on: none
- [x] T3 — Arranque sin servidor ni SDK (REQ-001)
  - Files or modules: `entrypoint.py`, `daemon_client.py`, `backend_view.py`, `daemon.py`, `server.py`, `checks.py`, `cli.py`
  - Verification: test por orden y medición
  - Depends on: none
- [x] T4 — Aviso del backend abierto a la red (REQ-002)
  - Files or modules: `config.py`, `autostart.py`, `checks.py`, `server.py`
  - Verification: tests por combinación
  - Depends on: T3
- [x] T5 — IPv6 (REQ-003)
  - Files or modules: `config.py`, `daemon.py`, `web/metrics.py`, `checks.py`, `server.py`, `install.py`, `llamaswap_api.py`,
    `desktop_bridge.py`, `update.py`, `cli.py`
  - Verification: daemon real en `::1` y en `::`, con el puente y `doctor`
  - Depends on: T3
- [x] T6 — Token siempre: generar, guardar y exigir (REQ-004, REQ-005)
  - Files or modules: `credential_store.py`, `keychain.py`, `token_source.py`, `daemon.py`, `web/metrics.py`,
    `desktop_bridge.py`; primero, `tests/child_isolation`, `test_ctrl_c.py`, `test_daemon_dead_listener.py` y
    `test_two_machines.py`
  - Verification: daemon real sin token previo; permisos; error del almacén no rota; `update` desde un daemon sin token
    acaba en 0; puente arrancado antes de que exista el token; la suite no toca almacén ni ficheros reales
  - Depends on: T5
- [x] T7 — Codex y opencode por el puente (REQ-007)
  - Files or modules: `install.py`, `checks.py`, `update.py`, `desktop_bridge.py`, `desktop_config.py`
  - Verification: tests, `update` con Codex por el puente y el daemon parado, `codex mcp get`, daemon con puerto y carpeta
    propios con el puente en entorno limpio, y token solo en el entorno del daemon o solo en el registro
  - Depends on: T6
- [x] T8 — Migración al arrancar y en `update` (REQ-006, REQ-008)
  - Files or modules: `client_auth.py`, `daemon.py`, `update.py`, `token_source.py`
  - Verification: tests por cliente y caso, y con escritura concurrente; la variable no se borra si Desktop la usa
  - Depends on: T7
- [x] T9 — El token del mod sin variable (REQ-009)
  - Files or modules: `mod/common.js`, `register.js` generado
  - Verification: tests del mod: no recuerda el fallo, y sin `ld_bin` sigue como antes; `update` refresca el plugin
    antes de reiniciar el daemon
  - Depends on: T6
- [x] T10 — `local-delegate panel` (REQ-010)
  - Files or modules: `web/auth.py`, `cli.py`
  - Verification: tests
  - Depends on: T6
- [ ] T11 — Motor JSON (REQ-011)
  - Files or modules: `setup_engine.py`, `cli.py`
  - Verification: tests por verbo
  - Depends on: T8
- [ ] T12 — `setup` que pregunta (REQ-012)
  - Files or modules: `setup_wizard.py`, `cli.py`
  - Verification: tests y prueba real con HOME simulado
  - Depends on: T11
- [ ] T13 — Documentación y versión (REQ-016)
  - Files or modules: `CHANGELOG.md`, `README*.md`, `docs/wiki/`, `docs/trust/`, versión
  - Verification: `bump_version.py --check`, suite
  - Depends on: T12
- [ ] T14 — Prueba real en esta PC, revisión y PR con el CI en verde (REQ-008)
  - Files or modules: ninguno
  - Verification: `doctor`, revisión con contexto limpio, `gh pr checks`
  - Depends on: T13
- [ ] T15 — Tablero al día (REQ-017)
  - Files or modules: Project 3
  - Verification: lectura del tablero
  - Depends on: none

## Test strategy

- Unit: cada módulo con el runner del proyecto, por partes en paralelo y sin topar la PC.
- Integration: daemons reales en puertos libres, con carpeta de datos y almacén en fichero propios.
- End-to-end or manual: rama instalada en esta PC, `doctor` y `local_status`; sin delegaciones.
- Security and secret scanning: gitleaks, `ruff`, revisión de seguridad del diff.

## Migration and compatibility

- Vuelta atrás a la 0.59.0: lee el mismo almacén y ya tenía el puente. Dos salvedades que se documentan: su mod necesita
  la variable en Windows y Linux, y no conoce `port-token`. Se arregla reponiendo la variable.
- Turno PC y Mac: quien manda la clave del backend sigue entrando; sin credencial, el 403 pasa a 401 (con test).
- Una entrada de Desktop por `mcp-remote` sin cabecera no se migra sola: la nombran `doctor` y el CHANGELOG.
- En esta PC, por orden: copia de las entradas, daemon aislado, instalar la rama, `update`, `doctor`.
- Las sesiones abiertas reconectan el MCP una vez; el CHANGELOG lo dice arriba.
- La variable del entorno sigue mandando para quien la pone a propósito.

## Plan review

- [x] Every requirement maps to at least one task and verification step.
- [x] Risky or destructive operations have safeguards and rollback.
- [x] Dependencies and configuration changes are explicit.
- [x] The plan does not include unrelated work.
