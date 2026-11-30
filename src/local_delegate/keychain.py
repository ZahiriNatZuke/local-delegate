"""Lectura de credenciales del almacén del sistema (issue #409, REQ-030). Hoja: no importa nada del
paquete al cargarse; fuera de macOS carga en diferido `credential_store`, otra hoja sin imports del
paquete, así que tampoco hay ciclo.

En macOS, el Llavero con `security` (abajo). En Windows y Linux, el Administrador de credenciales
y `secret-tool`, por `credential_store` (REQ-030). El nombre del módulo es histórico: nació para el
Llavero. Es hoja a propósito: la usan `config` (para `auth_headers` y `web_auth_headers`) y `token_source`
(que importa `config`), y si viviera en cualquiera de los dos habría un ciclo de imports.

`credential(valor_del_entorno, servicio)` aplica el orden común a todos los consumidores: primero
lo que trae el entorno del proceso y, si falta, el Llavero. Un valor en blanco o una referencia
`${VAR}` que el cliente no expandió cuentan como ausentes: Claude Code pasa `${VAR}` tal cual si
no tiene la variable (`review-spec.md` §13), que es la entrada que escribe
`install --api-key-env`, y tomarla por clave taparía el Llavero con un 401 seguro.

La consulta es `/usr/bin/security find-generic-password -a <usuario> -s <servicio> -w`: solo en
macOS, solo si falta la variable, en diferido (nunca al importar), con tope de tiempo —un Llavero
bloqueado puede dejar a `security` esperando un diálogo, y colgar el MCP es peor que un 401— y una
sola vez por proceso, también cuando no hay nada. El valor nunca se registra ni se imprime.
"""

from __future__ import annotations

import getpass
import importlib
import re
import subprocess
import sys
import threading

#: Servicio de la clave del backend (el que ya documentaba la wiki).
API_KEY_SERVICE = "local-delegate-remote"
#: Servicio del token del puerto del daemon.
WEB_TOKEN_SERVICE = "local-delegate-web-token"
#: Servicio del token del puerto del daemon de la OTRA máquina (la del backend), para su turno.
REMOTE_WEB_TOKEN_SERVICE = "local-delegate-remote-web-token"
#: Ruta absoluta: launchd da a las apps gráficas un PATH mínimo y no se depende de él.
SECURITY_COMMAND: tuple[str, ...] = ("/usr/bin/security",)
#: Tope de la consulta. Un Llavero desbloqueado responde en milisegundos.
TIMEOUT_SECONDS = 3.0

SOURCE_ENVIRONMENT = "environment"
SOURCE_KEYCHAIN = "keychain"

_UNEXPANDED_REFERENCE = re.compile(
    r"^\s*(?:\$\{[A-Za-z_][A-Za-z0-9_]*(?::-[^}]*)?\}|\{env:[A-Za-z_][A-Za-z0-9_]*\})\s*$"
)

# Servicio → valor (o `None`, «no hay»). Una consulta por proceso: un MCP stdio pide la cabecera
# en cada llamada, y lanzar `security` cada vez sería lento y, con el Llavero bloqueado, un
# diálogo detrás de otro.
_CACHE: dict[str, str | None] = {}
_LOCK = threading.Lock()


def is_macos() -> bool:
    return sys.platform == "darwin"


def usable(raw: str | None) -> str:
    """`raw` si sirve como credencial; cadena vacía si está en blanco o es `${VAR}` sin expandir."""
    if not raw or not raw.strip() or _UNEXPANDED_REFERENCE.match(raw):
        return ""
    return raw


def _query(service: str) -> str | None:
    try:
        account = getpass.getuser()
    except Exception:  # sin usuario resoluble no hay cuenta que pedir
        return None
    argv = [*SECURITY_COMMAND, "find-generic-password", "-a", account, "-s", service, "-w"]
    try:
        done = subprocess.run(
            argv,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=TIMEOUT_SECONDS,
            check=False,
        )
    except (OSError, subprocess.SubprocessError, ValueError):
        # No arranca, no termina a tiempo (Llavero bloqueado) o argumentos inválidos: «no hay».
        # No se registra nada: no aporta y así ningún camino puede acabar escribiendo la salida.
        return None
    if done.returncode != 0:
        return None
    return done.stdout.strip() or None


def read(service: str) -> str | None:
    """El valor del servicio en el almacén del sistema, o `None`. Una consulta por proceso.

    macOS: el Llavero por `security`. Windows y Linux: `credential_store` (Administrador de
    credenciales, `secret-tool`); sin almacén, `None`.
    """
    with _LOCK:
        if service not in _CACHE:
            _CACHE[service] = _query(service) if is_macos() else _store_read(service)
        return _CACHE[service]


def _store_read(service: str) -> str | None:
    # Diferido y por nombre: `credential_store` es hoja (solo la biblioteca estándar), y cargarla
    # aquí y no arriba mantiene esta hoja sin imports del paquete al cargarse.
    store = importlib.import_module(f"{__package__}.credential_store")
    return store.read(service)


def forget(service: str) -> None:
    """Olvida lo que la caché sabe de ``service``: quien acaba de escribir o borrar lo llama."""
    with _LOCK:
        _CACHE.pop(service, None)


def credential(environment: str | None, service: str) -> tuple[str, str | None]:
    """`(valor, fuente)`: el del entorno si sirve y, si no, el del Llavero; `("", None)` si no hay."""
    value = usable(environment)
    if value:
        return value, SOURCE_ENVIRONMENT
    stored = read(service)
    if stored:
        return stored, SOURCE_KEYCHAIN
    return "", None


# --- La clave del backend, atada a su host (T91, H1, REQ-029/REQ-031) ----------------------------
#
# Antes había UNA entrada (`local-delegate-remote`) para cualquier backend: tras `setup --join` a un
# servidor propio, `install --provider openrouter` reutilizaba esa clave y `auth_headers` la mandaba
# a OpenRouter. Ahora cada clave vive en un servicio que lleva el origen normalizado del backend
# (`local-delegate-remote@https://host:443`): el nombre del servicio ES el vínculo, así que no hay
# dos escrituras que puedan quedar a medias, y la clave de un host no se lee nunca para otro.
#
# Migración de la entrada vieja sin host (decidida en T91): la primera vez que el MCP necesita la
# clave para su `BASE_URL` y solo existe la vieja, se ADOPTA para ese host (se copia a su servicio y
# se borra la vieja), porque es la configuración con la que el usuario la usaba. `install --provider`
# y `setup --join` hacia un host nuevo, en cambio, NO la reutilizan (no se sabe de qué host era):
# piden la clave del host nuevo y RETIRAN la vieja a `local-delegate-remote-unbound`, que nada lee,
# para que ningún cambio posterior de `BASE_URL` la adopte para un host que no es el suyo.

#: Donde queda la entrada vieja sin host tras un `install --provider`/`setup --join` a otro host.
UNBOUND_API_KEY_SERVICE = "local-delegate-remote-unbound"

_DEFAULT_PORTS = {"http": 80, "https": 443}
_WARNED: set[str] = set()


def origin(url: str | None) -> str | None:
    """`esquema://host:puerto` en minúsculas y con el puerto explícito; `None` si no es http(s)."""
    from urllib.parse import urlsplit

    try:
        parts = urlsplit((url or "").strip())
        port = parts.port
    except ValueError:
        return None
    scheme = parts.scheme.lower()
    host = (parts.hostname or "").lower().rstrip(".")
    if scheme not in _DEFAULT_PORTS or not host:
        return None
    if ":" in host:
        host = f"[{host}]"
    return f"{scheme}://{host}:{port or _DEFAULT_PORTS[scheme]}"


def api_key_service(base_url: str | None) -> str | None:
    """El servicio del almacén con la clave de ese backend, o `None` si la URL no sirve."""
    bound = origin(base_url)
    return f"{API_KEY_SERVICE}@{bound}" if bound else None


def _warn_once(key: str, **values: object) -> None:
    # A stderr y una vez por proceso: el MCP stdio usa stdout para el protocolo. Nunca la clave.
    # `i18n` se carga aquí y no arriba: importa `config`, que importa esta hoja.
    if key in _WARNED:
        return
    _WARNED.add(key)
    try:
        message = importlib.import_module(f"{__package__}.i18n").t(key, **values)
        print(f"local-delegate: {message}", file=sys.stderr)
    except (OSError, ValueError, ImportError):
        pass


def _store():
    return importlib.import_module(f"{__package__}.credential_store")


def _adopt_unbound(service: str, value: str, bound: str) -> None:
    """Copia la entrada vieja sin host al servicio de `bound` y borra la vieja. Sin excepciones."""
    store = _store()
    try:
        store.write(service, value)
        forget(service)
        if store.read(service) == value:
            store.delete(API_KEY_SERVICE)
            forget(API_KEY_SERVICE)
    except (store.CredentialStoreError, OSError):
        return
    _warn_once("mcp.keychain.key_adopted", url=bound)


def backend_credential(environment: str | None, base_url: str | None) -> tuple[str, str | None]:
    """`(clave, fuente)` del backend en `base_url`: el entorno y, si falta, la clave de ESE host.

    La variable del entorno la pone la entrada del cliente para su propio backend, así que manda.
    Del almacén solo sale la clave atada al origen de `base_url`; la vieja sin host se adopta para
    él (ver arriba). Una URL que no es http(s) no recibe ninguna clave del almacén.
    """
    value = usable(environment)
    if value:
        return value, SOURCE_ENVIRONMENT
    service = api_key_service(base_url)
    if service is None:
        return "", None
    stored = read(service)
    if stored:
        return stored, SOURCE_KEYCHAIN
    legacy = read(API_KEY_SERVICE)
    if legacy:
        _adopt_unbound(service, legacy, origin(base_url) or "")
        return legacy, SOURCE_KEYCHAIN
    if read(UNBOUND_API_KEY_SERVICE):
        _warn_once("mcp.keychain.key_other_host", url=origin(base_url))
    return "", None


def stored_backend_service(base_url: str | None) -> str | None:
    """Sin escribir nada: el servicio que daría la clave de `base_url` (el suyo o el viejo)."""
    service = api_key_service(base_url)
    if service is None:
        return None
    if read(service):
        return service
    if read(API_KEY_SERVICE):
        return API_KEY_SERVICE
    return None


def retire_unbound_key(store=None) -> bool:
    """Aparta la entrada vieja sin host a `UNBOUND_API_KEY_SERVICE`. True si había una.

    La llaman `install --provider` y `setup --join` tras guardar la clave de un host nuevo: la
    vieja no se sabe de qué host es, así que no puede quedar donde el MCP la adoptaría. Solo se
    borra si la copia apartada se lee igual; si el almacén falla, se borra igualmente (el riesgo
    de mandarla a otro host pesa más que perderla: `setup --join` la vuelve a pedir).
    """
    errors = (_store().CredentialStoreError, OSError)
    store = store or _store()
    try:
        legacy = store.read(API_KEY_SERVICE)
    except errors:
        return False
    if not legacy:
        return False
    try:
        store.write(UNBOUND_API_KEY_SERVICE, legacy)
    except errors:
        pass
    try:
        store.delete(API_KEY_SERVICE)
    except errors:
        pass
    forget(API_KEY_SERVICE)
    forget(UNBOUND_API_KEY_SERVICE)
    return True
