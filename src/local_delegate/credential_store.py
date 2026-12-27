"""El almacén de credenciales del sistema: escribir, leer y borrar un secreto por servicio (REQ-030).

Hoja: no importa nada del paquete, como `keychain`, que la usa para leer fuera de macOS.

Tres backends, uno por sistema y sin dependencias nuevas:

- **Windows**: el Administrador de credenciales (credencial genérica, cifrada con DPAPI del
  usuario), por `ctypes` sobre `advapi32` (`CredWriteW`, `CredReadW`, `CredDeleteW`, `CredFree`).
  Persistencia `CRED_PERSIST_LOCAL_MACHINE`: la ve solo este usuario en esta máquina y no viaja con
  el perfil itinerante. El secreto va en UTF-16-LE, igual que lo guardan el propio Administrador y
  `cmdkey`, así que una credencial creada a mano desde el panel de control también se lee.
- **Linux**: `secret-tool` (libsecret, el llavero de la sesión), con los atributos `service` y
  `account`. El secreto entra por stdin, nunca en la línea de comandos.
- **macOS**: el Llavero con `/usr/bin/security`. La escritura va por `security -i` y stdin, para
  que el secreto no aparezca en la lista de procesos.

El valor de un secreto nunca se registra, se imprime ni entra en el texto de una excepción.
"""

from __future__ import annotations

import ctypes
import getpass
import os
import shutil
import subprocess
import sys

#: Tope de cada llamada a un programa externo. Un almacén bloqueado puede quedarse esperando un
#: diálogo de desbloqueo, y colgar al que pregunta es peor que un «no hay».
TIMEOUT_SECONDS = 3.0
#: El límite del Administrador de credenciales para el secreto (`CRED_MAX_CREDENTIAL_BLOB_SIZE`).
WINDOWS_MAX_BLOB_BYTES = 5 * 512

BACKEND_WINDOWS = "windows-credential-manager"
BACKEND_SECRET_TOOL = "secret-tool"
BACKEND_KEYCHAIN = "macos-keychain"


# Qué falló, como código y no como frase: el error no llega a las personas (quien lo captura lo
# convierte en un resultado del catálogo, `token_source.STORE_*`), y así tampoco puede llevar el
# secreto. Los argumentos son siempre `(código, servicio[, detalle])`.
ERROR_READ = "read_failed"
ERROR_WRITE = "write_failed"
ERROR_DELETE = "delete_failed"
ERROR_NO_ANSWER = "no_answer"
ERROR_TOO_LONG = "too_long"
ERROR_UNSAFE_VALUE = "unsafe_value"
ERROR_EMPTY = "empty_secret"
ERROR_NO_STORE = "no_store"
ERROR_SYSTEM = "system_error"


MODE_VARIABLE = "LOCAL_DELEGATE_CREDENTIAL_STORE"
MODE_FILE = "file"


def only_file() -> bool:
    """Is this process told to leave the system store alone? For containers and tests: the port token
    lives in the data folder (`port_token_file`) and there is no store for anything else."""
    return os.environ.get(MODE_VARIABLE, "").strip().lower() == MODE_FILE


class CredentialStoreError(Exception):
    """El almacén no pudo hacer lo pedido: `(código, servicio[, detalle])`, nunca el secreto."""

    @property
    def code(self) -> str:
        return self.args[0] if self.args else ""


def _account() -> str:
    try:
        return getpass.getuser()
    except Exception:  # sin usuario resoluble se usa un nombre fijo: la cuenta no protege nada
        return "local-delegate"


# --- Windows -----------------------------------------------------------------------------------
_CRED_TYPE_GENERIC = 1
_CRED_PERSIST_LOCAL_MACHINE = 2
_ERROR_NOT_FOUND = 1168


_STRUCTURES: tuple | None = None


def _structures() -> tuple:
    """`(CREDENTIALW, POINTER(CREDENTIALW))`, definidos una vez. Diferido: nada de esto se carga
    al importar el módulo, en ningún sistema."""
    global _STRUCTURES
    if _STRUCTURES is not None:
        return _STRUCTURES
    import ctypes.wintypes

    class FILETIME(ctypes.Structure):
        _fields_ = [
            ("dwLowDateTime", ctypes.wintypes.DWORD),
            ("dwHighDateTime", ctypes.wintypes.DWORD),
        ]

    class CREDENTIALW(ctypes.Structure):
        # Orden y tipos de `wincred.h`. Los punteros miden 8 bytes en 64 bits y ctypes pone el
        # relleno que exige la alineación, igual que el compilador de C.
        _fields_ = [
            ("Flags", ctypes.wintypes.DWORD),
            ("Type", ctypes.wintypes.DWORD),
            ("TargetName", ctypes.wintypes.LPWSTR),
            ("Comment", ctypes.wintypes.LPWSTR),
            ("LastWritten", FILETIME),
            ("CredentialBlobSize", ctypes.wintypes.DWORD),
            ("CredentialBlob", ctypes.POINTER(ctypes.c_ubyte)),
            ("Persist", ctypes.wintypes.DWORD),
            ("AttributeCount", ctypes.wintypes.DWORD),
            ("Attributes", ctypes.c_void_p),
            ("TargetAlias", ctypes.wintypes.LPWSTR),
            ("UserName", ctypes.wintypes.LPWSTR),
        ]

    _STRUCTURES = (CREDENTIALW, ctypes.POINTER(CREDENTIALW))
    return _STRUCTURES


def _advapi32():
    return ctypes.WinDLL("advapi32", use_last_error=True)  # type: ignore[attr-defined]


def _last_error() -> int:
    return ctypes.get_last_error()  # type: ignore[attr-defined]


def _windows_api():
    """Las funciones de `advapi32` con sus firmas (`wincred.h`)."""
    import ctypes.wintypes

    CREDENTIALW, PCREDENTIALW = _structures()
    advapi32 = _advapi32()

    cred_write = advapi32.CredWriteW
    cred_write.argtypes = [PCREDENTIALW, ctypes.wintypes.DWORD]
    cred_write.restype = ctypes.wintypes.BOOL
    cred_read = advapi32.CredReadW
    cred_read.argtypes = [
        ctypes.wintypes.LPCWSTR,
        ctypes.wintypes.DWORD,
        ctypes.wintypes.DWORD,
        ctypes.POINTER(PCREDENTIALW),
    ]
    cred_read.restype = ctypes.wintypes.BOOL
    cred_delete = advapi32.CredDeleteW
    cred_delete.argtypes = [ctypes.wintypes.LPCWSTR, ctypes.wintypes.DWORD, ctypes.wintypes.DWORD]
    cred_delete.restype = ctypes.wintypes.BOOL
    cred_free = advapi32.CredFree
    cred_free.argtypes = [ctypes.c_void_p]
    cred_free.restype = None
    return CREDENTIALW, PCREDENTIALW, cred_write, cred_read, cred_delete, cred_free


class WindowsCredentialManager:
    """Credenciales genéricas del Administrador de credenciales de Windows (DPAPI del usuario)."""

    name = BACKEND_WINDOWS

    def read(self, service: str) -> str | None:
        _cred, pcred, _write, cred_read, _delete, cred_free = _windows_api()
        found = pcred()
        if not cred_read(service, _CRED_TYPE_GENERIC, 0, ctypes.byref(found)):
            code = _last_error()
            if code == _ERROR_NOT_FOUND:
                return None
            raise CredentialStoreError(ERROR_READ, service, code)
        try:
            size = found.contents.CredentialBlobSize
            if not size or not found.contents.CredentialBlob:
                return None
            raw = ctypes.string_at(found.contents.CredentialBlob, size)
        finally:
            cred_free(found)
        return _decode_windows_blob(raw)

    def write(self, service: str, value: str) -> None:
        cred_type, _pcred, cred_write, _read, _delete, _free = _windows_api()
        data = value.encode("utf-16-le")
        if len(data) > WINDOWS_MAX_BLOB_BYTES:
            raise CredentialStoreError(ERROR_TOO_LONG, service)
        blob = (ctypes.c_ubyte * len(data)).from_buffer_copy(data)
        credential = cred_type()
        credential.Type = _CRED_TYPE_GENERIC
        credential.TargetName = service
        credential.Comment = "local-delegate"
        credential.CredentialBlobSize = len(data)
        credential.CredentialBlob = ctypes.cast(blob, ctypes.POINTER(ctypes.c_ubyte))
        credential.Persist = _CRED_PERSIST_LOCAL_MACHINE
        credential.UserName = _account()
        try:
            if not cred_write(ctypes.byref(credential), 0):
                code = _last_error()
                raise CredentialStoreError(ERROR_WRITE, service, code)
        finally:
            # La copia del secreto que se hizo para la llamada no se queda en memoria.
            ctypes.memset(blob, 0, len(data))

    def delete(self, service: str) -> bool:
        _cred, _pcred, _write, _read, cred_delete, _free = _windows_api()
        if cred_delete(service, _CRED_TYPE_GENERIC, 0):
            return True
        code = _last_error()
        if code == _ERROR_NOT_FOUND:
            return False
        raise CredentialStoreError(ERROR_DELETE, service, code)


def _decode_windows_blob(raw: bytes) -> str | None:
    """UTF-16-LE, que es como escribe este módulo, el Administrador y `cmdkey`.

    Un tamaño impar no puede ser UTF-16: es una credencial escrita por otro programa en UTF-8.
    """
    text: str | None = None
    if len(raw) % 2 == 0:
        try:
            text = raw.decode("utf-16-le")
        except UnicodeDecodeError:
            text = None
    if text is None:
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError:
            return None
    return text.strip("\x00").strip() or None


# --- Programas externos (Linux y macOS) ---------------------------------------------------------
def _bus_environment() -> dict[str, str] | None:
    """The environment with the address of the user's bus, or ``None`` to inherit it as it is. Codex
    starts its servers with a handful of variables, and without the address there is no keyring."""
    name = "DBUS_SESSION_BUS_ADDRESS"
    if sys.platform in ("win32", "darwin") or os.environ.get(name):
        return None
    bus = f"/run/user/{os.getuid()}/bus"
    return {**os.environ, name: f"unix:path={bus}"} if os.path.exists(bus) else None


def _run(argv: list[str], stdin: str | None = None) -> subprocess.CompletedProcess | None:
    """Corre ``argv`` con tope de tiempo. ``None`` si no arranca o no termina a tiempo."""
    try:
        return subprocess.run(
            argv,
            input=stdin,
            stdin=None if stdin is not None else subprocess.DEVNULL,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=TIMEOUT_SECONDS,
            check=False,
            env=_bus_environment(),
        )
    except (OSError, subprocess.SubprocessError, ValueError):
        return None


class SecretTool:
    """El llavero de la sesión en Linux por `secret-tool` (libsecret)."""

    name = BACKEND_SECRET_TOOL

    def __init__(self, command: tuple[str, ...] = ("secret-tool",)) -> None:
        self.command = command

    def _attributes(self, service: str) -> list[str]:
        return ["service", service, "account", _account()]

    def read(self, service: str) -> str | None:
        done = _run([*self.command, "lookup", *self._attributes(service)])
        if done is None:
            raise CredentialStoreError(ERROR_NO_ANSWER, service)
        if done.returncode != 0:
            # `lookup` says nothing when the item is not there; a locked or missing keyring does.
            if done.stderr.strip():
                raise CredentialStoreError(ERROR_READ, service)
            return None
        return done.stdout.strip() or None

    def write(self, service: str, value: str) -> None:
        label = f"local-delegate ({service})"
        argv = [*self.command, "store", "--label", label, *self._attributes(service)]
        done = _run(argv, stdin=value)
        if done is None or done.returncode != 0:
            raise CredentialStoreError(ERROR_WRITE, service)

    def delete(self, service: str) -> bool:
        done = _run([*self.command, "clear", *self._attributes(service)])
        if done is None:
            raise CredentialStoreError(ERROR_NO_ANSWER, service)
        return done.returncode == 0


#: Exit status of `security` for `errSecItemNotFound`. Any other failure (a locked Keychain, no way
#: to ask for the password) does not mean that the item is missing.
_SECURITY_NOT_FOUND = 44


class MacKeychain:
    """El Llavero de macOS por `/usr/bin/security`."""

    name = BACKEND_KEYCHAIN

    def __init__(self, command: tuple[str, ...] = ("/usr/bin/security",)) -> None:
        self.command = command

    def read(self, service: str) -> str | None:
        argv = [*self.command, "find-generic-password", "-a", _account(), "-s", service, "-w"]
        done = _run(argv)
        if done is None:
            raise CredentialStoreError(ERROR_NO_ANSWER, service)
        if done.returncode != 0:
            if done.returncode != _SECURITY_NOT_FOUND:
                raise CredentialStoreError(ERROR_READ, service, done.returncode)
            return None
        return done.stdout.strip() or None

    def write(self, service: str, value: str) -> None:
        # `security -i` lee órdenes por stdin: así el secreto no va en `argv`, que ve `ps`. Sus
        # órdenes se parten por espacios con comillas dobles; un valor con comillas, barras o
        # saltos de línea no se puede citar con seguridad y se rechaza (un token generado nunca
        # los lleva).
        if any(char in value for char in '"\\\n\r') or any(char in service for char in '"\\\n\r '):
            raise CredentialStoreError(ERROR_UNSAFE_VALUE, service)
        account = _account().replace('"', "")
        line = f'add-generic-password -U -a "{account}" -s "{service}" -w "{value}"\n'
        done = _run([*self.command, "-i"], stdin=line)
        if done is None or done.returncode != 0:
            raise CredentialStoreError(ERROR_WRITE, service)

    def delete(self, service: str) -> bool:
        argv = [*self.command, "delete-generic-password", "-a", _account(), "-s", service]
        done = _run(argv)
        if done is None:
            raise CredentialStoreError(ERROR_NO_ANSWER, service)
        return done.returncode == 0


# --- Selección --------------------------------------------------------------------------------
#: Lo pone la suite para que ningún test toque el almacén real. `None`: el del sistema.
_override = None


def backend():
    """El backend de este sistema, o ``None`` si no hay ninguno utilizable (Linux sin
    `secret-tool`, o un sistema que no es ninguno de los tres)."""
    if _override is not None:
        return _override
    if only_file():
        return None
    if sys.platform == "win32":
        return WindowsCredentialManager()
    if sys.platform == "darwin":
        return MacKeychain()
    if sys.platform.startswith("linux") and shutil.which("secret-tool"):
        return SecretTool()
    return None


def available() -> bool:
    return backend() is not None


def backend_name() -> str | None:
    store = backend()
    return store.name if store is not None else None


def read(service: str) -> str | None:
    """El secreto de ``service``, o ``None`` si no hay almacén, no está o el almacén no responde."""
    store = backend()
    if store is None:
        return None
    try:
        return store.read(service)
    except (CredentialStoreError, OSError):
        return None


#: What `lookup` found out.
FOUND, ABSENT, UNREADABLE = "found", "absent", "unreadable"


def lookup(service: str) -> tuple[str | None, str]:
    """`(secret, state)`, telling «it is not there» from «the store did not say». Whoever would
    write a new value needs to know: a locked store must not end in a replaced secret."""
    store = backend()
    if store is None:
        return None, ABSENT
    try:
        value = store.read(service)
    except (CredentialStoreError, OSError):
        return None, UNREADABLE
    return (value, FOUND) if value else (None, ABSENT)


def write(service: str, value: str) -> None:
    """Guarda ``value`` para ``service``. Lanza `CredentialStoreError` si no hay almacén o falla."""
    if not value:
        raise CredentialStoreError(ERROR_EMPTY, service)
    store = backend()
    if store is None:
        raise CredentialStoreError(ERROR_NO_STORE, service)
    try:
        store.write(service, value)
    except OSError as exc:
        raise CredentialStoreError(ERROR_SYSTEM, service, type(exc).__name__) from None


def delete(service: str) -> bool:
    """Borra ``service``. True si había algo que borrar."""
    store = backend()
    if store is None:
        return False
    try:
        return store.delete(service)
    except OSError as exc:
        raise CredentialStoreError(ERROR_SYSTEM, service, type(exc).__name__) from None
