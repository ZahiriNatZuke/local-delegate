"""De dónde saca sus credenciales un proceso que no hereda el entorno del usuario.

Dos credenciales: la clave del backend (`LOCAL_DELEGATE_API_KEY`) y el token del puerto del daemon
(`LOCAL_DELEGATE_WEB_TOKEN`). El orden es el mismo para todos los consumidores: primero el entorno
del proceso y, si falta, la fuente del sistema. El valor nunca se registra ni se imprime: quien
llama solo lo pone en una cabecera.

**Windows**: el registro (`HKCU\\Environment`), solo para el token. Existe por Claude Desktop: no
pasa su entorno a los MCP que arranca (solo una lista fija de variables del sistema más el `env`
literal de la entrada) y no expande `${VAR}` en `claude_desktop_config.json` (medido el
2026-10-21, `research-r5`). El puente que lanza Desktop no ve, por tanto, la variable, y escribir
el token en la config es justo lo que se quiere evitar. Las variables de usuario viven en el
registro, que es también de donde las toma el daemon al arrancar desde su tarea programada:
leerlas de ahí da el mismo valor que el daemon sin que nadie lo copie a ningún sitio. Para el
puente el registro va **antes** que el entorno (ver `web_token`).

**macOS**: el Llavero, con `security find-generic-password` (issue #409). La decisión 11 del plan
dejaba esto solo en Windows con la premisa «en macOS no hay daemon local»; no se cumple en la
topología Remote-backend (Mac → PC), donde la Mac tiene su LaunchAgent y su MCP stdio. Ahí el MCP
solo veía la clave si heredaba el entorno de un shell: Claude Desktop abierto desde el Dock, o una
sesión de Code cuyo entorno de login no se pudo resolver, arrancaban sin ella y el backend daba
401 en silencio. El Llavero es el análogo de `HKCU\\Environment`: la clave no se copia a ningún
sitio. Servicios: `local-delegate-remote` (el que ya documentaba la wiki) y
`local-delegate-web-token`.

La consulta al Llavero vive en `keychain` (hoja sin imports del paquete, para que `config` la use
sin ciclo): solo si falta la variable, en diferido (nunca al importar), con tope de tiempo —un
Llavero bloqueado puede dejar a `security` esperando un diálogo, y colgar el MCP es peor que un
401— y una sola vez por proceso, también cuando no hay nada.

**Linux**: el entorno del proceso y, si falta, `secret-tool` (REQ-030).

**El almacén del sistema (REQ-030)**: en Windows el Administrador de credenciales (DPAPI del
usuario, `credential_store`), con los mismos nombres de servicio que el Llavero. Es la fuente
preferida del token: `install --web-token-env` lo genera si falta y lo guarda ahí, y lo que haya en
claro en `HKCU\\Environment` se copia al almacén (`migrate_from_registry`). La variable del registro
se sigue leyendo por compatibilidad, y solo se borra cuando el almacén ya devuelve el mismo valor y
ningún cliente la expande en su cabecera (Claude Code, Codex y opencode la leen de su entorno).
"""

from __future__ import annotations

import ctypes
import hmac
import importlib
import json
import secrets
import sys
import time
from types import ModuleType

from filelock import FileLock, Timeout

from . import config, credential_store, keychain, port_identity, port_token_file

TOKEN_VARIABLE = "LOCAL_DELEGATE_WEB_TOKEN"
API_KEY_VARIABLE = "LOCAL_DELEGATE_API_KEY"
_ENVIRONMENT_KEY = "Environment"

#: Servicio del Llavero de cada credencial (cuenta: el usuario, como en `-a "$USER"`). La consulta
#: vive en `keychain`, una hoja sin imports del paquete que `config` también usa sin ciclo.
KEYCHAIN_SERVICES = {
    API_KEY_VARIABLE: keychain.API_KEY_SERVICE,
    TOKEN_VARIABLE: keychain.WEB_TOKEN_SERVICE,
}

SOURCE_ENVIRONMENT = keychain.SOURCE_ENVIRONMENT
SOURCE_KEYCHAIN = keychain.SOURCE_KEYCHAIN
is_macos = keychain.is_macos
read_keychain = keychain.read


def _winreg() -> ModuleType:
    # Import diferido y por función: `winreg` solo existe en Windows, y así la suite puede
    # sustituir el registro entero sin tocar el real.
    return importlib.import_module("winreg")


def read_user_environment(name: str) -> str | None:
    """La variable de usuario `name` tal como está en el registro, o `None` si no hay.

    `None` también fuera de Windows y cuando el valor está vacío: una variable en blanco es el
    mismo «no hay token» que una ausente, y tratarla como token daría un 401 engañoso.
    """
    if sys.platform != "win32" or port_token_file.only_file():
        return None
    winreg = _winreg()
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _ENVIRONMENT_KEY) as key:
            value, kind = winreg.QueryValueEx(key, name)
    except OSError:
        return None
    if not isinstance(value, str):
        return None
    if kind == winreg.REG_EXPAND_SZ:
        value = winreg.ExpandEnvironmentStrings(value)
    return value.strip() or None


def _environment_raw(name: str) -> str:
    return config.API_KEY if name == API_KEY_VARIABLE else config.WEB_TOKEN


def environment_value(name: str) -> str:
    """Lo que trae el entorno del proceso para `name`, o cadena vacía si no trae nada usable.

    En blanco o una referencia `${VAR}` sin expandir cuentan como ausente (`keychain.usable`).
    """
    return keychain.usable(_environment_raw(name))


def resolve(name: str) -> tuple[str, str | None]:
    """`(valor, fuente)` de la credencial `name`: entorno del proceso y, si falta, el Llavero.

    La fuente es `SOURCE_ENVIRONMENT`, `SOURCE_KEYCHAIN` o `None` (cadena vacía: no hay). El
    registro de Windows no entra aquí: solo lo usa el puente, por `web_token`.
    """
    if name == API_KEY_VARIABLE:
        # T91, H1: la clave del backend sale atada al host de `BASE_URL`, como en `auth_headers`.
        return keychain.backend_credential(_environment_raw(name), config.BASE_URL)
    return keychain.credential(_environment_raw(name), KEYCHAIN_SERVICES[name])


def api_key() -> str:
    """La clave del backend, o cadena vacía (lo mismo que pone `config.auth_headers`)."""
    return resolve(API_KEY_VARIABLE)[0]


def daemon_token() -> str:
    """El token del puerto tal como lo usan el propio daemon y sus clientes internos.

    Entorno, fichero o almacén y, como último recurso, el registro de Windows: un daemon lanzado sin
    la variable en su entorno no debe generar otro token distinto del que ya tiene el usuario.
    """
    return resolve(TOKEN_VARIABLE)[0] or keychain.usable(read_user_environment(TOKEN_VARIABLE))


def refreshed_token(rejected: str) -> str:
    """Another port token after a 401 for ``rejected``, or empty when there is none to try.

    A process keeps the variable it was born with, and the cache what it read first: after a
    rotation both are old. The variable goes last here.
    """
    keychain.forget(keychain.WEB_TOKEN_SERVICE)
    for value in (
        keychain.read(keychain.WEB_TOKEN_SERVICE),
        keychain.usable(read_user_environment(TOKEN_VARIABLE)),
        environment_value(TOKEN_VARIABLE),
    ):
        if value and value != rejected:
            return value
    return ""


def remote_web_token() -> str:
    """El token del puerto del daemon de la máquina del backend, para su turno (PC+Mac, lote 4).

    `LOCAL_DELEGATE_REMOTE_WEB_TOKEN` y, si falta, el Llavero (`local-delegate-remote-web-token`).
    Cadena vacía si no hay: entonces el cliente del turno manda la clave del backend.
    """
    return keychain.credential(config.REMOTE_WEB_TOKEN, keychain.REMOTE_WEB_TOKEN_SERVICE)[0]


def web_token() -> str:
    """El token del puerto del daemon para el puente de Desktop.

    En Windows, primero el registro y luego el entorno: el registro es la fuente que no caduca (un
    proceso lanzado antes de rotar el token hereda el valor viejo, mientras que el registro ya tiene
    el nuevo). En el resto, el orden común: entorno y, en macOS, el Llavero. Cadena vacía si no hay
    token en ningún sitio (daemon sin token, o variable sin poner).
    """
    if sys.platform == "win32":
        # `usable`: a `${VAR}` that nobody expanded is not a token, here either.
        return (
            keychain.read(keychain.WEB_TOKEN_SERVICE)
            or keychain.usable(read_user_environment(TOKEN_VARIABLE))
            or keychain.usable(config.WEB_TOKEN)
        )
    return daemon_token()


# --- El almacén del sistema (REQ-030) ----------------------------------------------------------
#: Bytes de aleatoriedad del token generado (`secrets.token_urlsafe`): 43 caracteres URL-safe.
TOKEN_BYTES = 32

# Lo que puede pasar al copiar una credencial al almacén. Son claves de catálogo (`install.json`,
# `doctor.json`), así que no se renombran sin cambiar los textos.
STORE_ABSENT = "absent"  # no había nada en claro que copiar
STORE_UNAVAILABLE = "unavailable"  # este sistema no tiene almacén utilizable
STORE_CONFLICT = "conflict"  # el almacén ya tiene OTRO valor: no se toca ninguno de los dos
STORE_WRITE_FAILED = "write_failed"
STORE_VERIFY_FAILED = "verify_failed"  # se escribió, pero no se lee lo mismo: la variable se queda
STORE_COPIED = "copied"  # en el almacén y verificado; la variable se queda (aún la lee alguien)
STORE_MIGRATED = "migrated"  # en el almacén, verificado, y la variable en claro borrada
STORE_REMOVE_FAILED = "remove_failed"  # en el almacén, pero la variable no se pudo borrar
STORE_PRESENT = "present"  # ya estaba en el almacén y no había nada en claro
STORE_GENERATED = "generated"  # no había token en ningún sitio: se generó y se guardó


def registry_has(name: str) -> bool:
    """¿Está la credencial ``name`` en claro en `HKCU\\Environment`? Siempre False fuera de Windows."""
    return read_user_environment(name) is not None


def stored(name: str) -> str | None:
    """La credencial ``name`` en el almacén del sistema (o el token en su fichero), sin caché, o ``None``."""
    if name == TOKEN_VARIABLE:
        value = port_token_file.read()
        if value:
            return value
    return credential_store.read(KEYCHAIN_SERVICES[name])


def _store_verified(service: str, value: str) -> str | None:
    """Escribe ``value`` y comprueba que se lee lo mismo. ``None`` si salió bien, o el fallo."""
    try:
        credential_store.write(service, value)
    except credential_store.CredentialStoreError:
        return STORE_WRITE_FAILED
    finally:
        keychain.forget(service)
    back = credential_store.read(service)
    if back is None or not hmac.compare_digest(back.encode("utf-8"), value.encode("utf-8")):
        return STORE_VERIFY_FAILED
    return None


def _delete_user_environment(name: str) -> bool:
    winreg = _winreg()
    try:
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER, _ENVIRONMENT_KEY, 0, winreg.KEY_SET_VALUE
        ) as key:
            winreg.DeleteValue(key, name)
    except OSError:
        return False
    _broadcast_environment_change()
    return True


def _broadcast_environment_change() -> None:
    """Avisa a Explorer de que cambió el entorno de usuario, como hace el panel de control.

    Sin el aviso, lo que se lance desde el escritorio heredaría la variable ya borrada hasta cerrar
    sesión. Es un aviso de cortesía: si falla, la variable ya no está en el registro igualmente.
    """
    try:
        user32 = ctypes.WinDLL("user32", use_last_error=True)
        result = ctypes.c_size_t()
        user32.SendMessageTimeoutW(
            0xFFFF,  # HWND_BROADCAST
            0x001A,  # WM_SETTINGCHANGE
            0,
            "Environment",
            0x0002,  # SMTO_ABORTIFHUNG
            2000,
            ctypes.byref(result),
        )
    except Exception:  # sin user32 (o sin sesión de escritorio) no hay a quién avisar
        return


def migrate_from_registry(name: str, *, remove: bool) -> str:
    """Copia la credencial ``name`` de `HKCU\\Environment` al almacén y, si ``remove``, la borra.

    Orden fijo para no perder nunca el secreto: leer del registro, escribir en el almacén, leer del
    almacén y comparar, y solo entonces borrar la variable. Cualquier fallo deja la variable donde
    estaba. Si el almacén ya tiene otro valor, no se toca ninguno: elegir cuál vale es del usuario.
    Devuelve uno de los `STORE_*`; nunca el valor.
    """
    value = read_user_environment(name)
    if value is None:
        return STORE_ABSENT
    if not credential_store.available():
        return STORE_UNAVAILABLE
    service = KEYCHAIN_SERVICES[name]
    existing, state = credential_store.lookup(service)
    if state == credential_store.UNREADABLE:
        return STORE_UNREADABLE  # what it holds is unknown: writing could replace it
    if existing is not None:
        if not hmac.compare_digest(existing.encode("utf-8"), value.encode("utf-8")):
            return STORE_CONFLICT
    else:
        failure = _store_verified(service, value)
        if failure:
            return failure
    if not remove:
        return STORE_COPIED
    if not _delete_user_environment(name):
        return STORE_REMOVE_FAILED
    return STORE_MIGRATED


def header_helper_output() -> str | None:
    """Lo que imprime `local-delegate token --header`: `{"Authorization": "Bearer …"}`, o ``None``.

    Es el formato de `headersHelper` de Claude Code (un comando cuya salida estándar es un objeto
    JSON de cabeceras, el mismo que ya usa `~/.claude/bin/mcp-secret-header.ps1`). El token sale
    **solo** del almacén del sistema: el helper existe para que la variable en claro deje de hacer
    falta, y leerla aquí escondería que el almacén está vacío hasta el día que se borre.
    """
    token = keychain.usable(stored(TOKEN_VARIABLE))
    if not token:
        return None
    return json.dumps({"Authorization": f"Bearer {token}"}, separators=(",", ":"))


#: The store is there but does not answer (locked, no session): what it holds is unknown.
STORE_UNREADABLE = "unreadable"
#: The daemon that is running has another token, which this process cannot see.
STORE_OTHER_DAEMON = "other_daemon"
#: Outcomes of `ensure_port_token` with a token to demand.
READY = (STORE_PRESENT, STORE_GENERATED)
_LOOKUP_TRIES = 10
_LOOKUP_PAUSE_S = 0.5
_LOCK_WAIT_S = 30.0


def _sleep(seconds: float) -> None:
    time.sleep(seconds)


def _falls_back_to_file() -> bool:
    """Linux, and whoever asks for the file. macOS always has a Keychain and Windows its store: a
    failure there is said, never worked around with a second token."""
    return port_token_file.only_file() or not (is_macos() or sys.platform == "win32")


def _lookup_port_token() -> tuple[str | None, str]:
    """`credential_store.lookup` of the port token. Where there is no file to fall back to it insists
    for a few seconds: at the start of a session the store may not be open yet."""
    service = KEYCHAIN_SERVICES[TOKEN_VARIABLE]
    found = credential_store.lookup(service)
    for _ in range(0 if _falls_back_to_file() else _LOOKUP_TRIES):
        if found[1] != credential_store.UNREADABLE:
            break
        _sleep(_LOOKUP_PAUSE_S)
        found = credential_store.lookup(service)
    return found


def _keep_port_token(value: str, state: str) -> str | None:
    """Keeps the port token in the store, or in the file where the store does not work.
    ``None`` when it reads back the same, or the failure. ``state`` is what the store answered: one
    that did not say what it holds is not written, because it may open just now with a token inside."""
    failure: str | None = STORE_UNAVAILABLE
    if credential_store.available() and state != credential_store.UNREADABLE:
        failure = _store_verified(KEYCHAIN_SERVICES[TOKEN_VARIABLE], value)
    if failure and _falls_back_to_file():
        try:
            port_token_file.write(value)
        except (OSError, UnicodeError):
            return STORE_WRITE_FAILED
        return None if port_token_file.read() == value else STORE_VERIFY_FAILED
    return failure


def ensure_port_token() -> str:
    """Makes sure there is a port token, for whoever is about to listen (REQ-004, REQ-005).

    Nothing is replaced: only a store that says «it is not there» gets a new one. Returns
    `STORE_PRESENT`, `STORE_GENERATED` or a failure (`STORE_UNREADABLE`, `STORE_WRITE_FAILED`,
    `STORE_VERIFY_FAILED`, `STORE_UNAVAILABLE`); never the token.
    """
    if daemon_token():
        return STORE_PRESENT
    lock = FileLock(str(config.LOG_DIR / "port-token.lock"))
    try:
        config.LOG_DIR.mkdir(parents=True, exist_ok=True)
        lock.acquire(timeout=_LOCK_WAIT_S)
    except (OSError, Timeout):
        return STORE_WRITE_FAILED
    try:
        if daemon_token():  # another process made it while this one waited
            return STORE_PRESENT
        value, state = _lookup_port_token()
        if value:
            return STORE_PRESENT
        if state == credential_store.UNREADABLE and not _falls_back_to_file():
            return STORE_UNREADABLE
        return _keep_port_token(secrets.token_urlsafe(TOKEN_BYTES), state) or STORE_GENERATED
    finally:
        lock.release()


def _listener_has_another() -> bool:
    """Whether the daemon that is running has a token this process cannot see, as when it lives only
    in the environment of its service. A new one would leave the clients out of the port."""
    url = config.http_base(config.reachable_host(config.WEB_HOST), config.WEB_PORT)
    token = daemon_token()
    if port_identity.identify(url, [token])[0] != port_identity.OTHER:
        return False
    # The variable of this console may be old, and the store right.
    return port_identity.identify(url, [refreshed_token(token)])[0] == port_identity.OTHER


def share_port_token() -> str:
    """Leaves in the store the token this process uses, for the clients that only look there.

    Returns `STORE_PRESENT`, `STORE_GENERATED`, `STORE_COPIED`, or why the store does not end with
    that token: `STORE_CONFLICT` when it, or the registry, holds another one (nothing is replaced).
    """
    if _listener_has_another():
        return STORE_OTHER_DAEMON
    outcome = ensure_port_token()
    if outcome not in READY:
        return outcome
    token = daemon_token()
    registry = keychain.usable(read_user_environment(TOKEN_VARIABLE))
    if registry and registry != token:
        return STORE_CONFLICT
    value, state = port_token_file.read(), credential_store.ABSENT
    if not value:
        value, state = _lookup_port_token()
        if state == credential_store.UNREADABLE and not _falls_back_to_file():
            return STORE_UNREADABLE
    if value:
        return outcome if value == token else STORE_CONFLICT
    return _keep_port_token(token, state) or STORE_COPIED


def ensure_web_token(*, remove_plaintext: bool) -> str:
    """Deja el token del puerto en el almacén del sistema (`install --web-token-env`, REQ-030).

    - En claro en el registro: se migra (`migrate_from_registry`).
    - Ya en el almacén: nada que hacer.
    - Solo en el entorno del proceso (un `export` en el perfil del shell): se copia al almacén.
    - En ningún sitio: se genera con `secrets.token_urlsafe` y se guarda.

    Devuelve uno de los `STORE_*`. El token no sale de aquí: ni se devuelve ni se imprime.
    """
    if registry_has(TOKEN_VARIABLE):
        return migrate_from_registry(TOKEN_VARIABLE, remove=remove_plaintext)
    if not credential_store.available() and not _falls_back_to_file():
        return STORE_UNAVAILABLE
    if stored(TOKEN_VARIABLE) is not None:
        return STORE_PRESENT
    from_environment = environment_value(TOKEN_VARIABLE)
    if not from_environment:
        return STORE_OTHER_DAEMON if _listener_has_another() else ensure_port_token()
    state = _lookup_port_token()[1]
    if state == credential_store.UNREADABLE and not _falls_back_to_file():
        return STORE_UNREADABLE
    return _keep_port_token(from_environment, state) or STORE_COPIED
