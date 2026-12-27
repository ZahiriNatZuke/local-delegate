"""Talking to the daemon from outside: its registration in `daemon.json` and the questions asked to its
port. A leaf module, without the server, uvicorn or the MCP SDK, so `doctor`, `install` and `update`
do not pay for them. `daemon` uses these same functions.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import httpx2

from . import config, port_identity, processes, token_source

MCP_PATH = "/mcp"
DAEMON_STATUS_PATH = "/api/daemon"
BACKEND_STATUS_PATH = "/api/backend"


def _state_path() -> Path:
    return config.LOG_DIR / "daemon.json"


def _probe_host(host: str) -> str:
    """Where to connect to reach a daemon listening on ``host`` (a wildcard is not an address)."""
    return config.reachable_host(host)


def _read_registration() -> dict | None:
    try:
        data = json.loads(_state_path().read_text(encoding="utf-8"))
        return {
            "pid": int(data["pid"]),
            "host": str(data["host"]),
            "port": int(data["port"]),
            "started_at": int(data.get("started_at") or 0),
        }
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        return None


def _process_started_at(pid: int) -> float | None:
    """When the process ``pid`` was created (epoch seconds), or ``None`` if it cannot be told.

    Only Windows (where #576 happens) and Linux answer; anywhere else ``None`` means «do not
    relieve», which is the safe side.
    """
    try:
        if sys.platform == "win32":
            import ctypes
            import ctypes.wintypes

            k32 = ctypes.WinDLL("kernel32", use_last_error=True)
            handle = k32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
            if not handle:
                return None
            try:
                times = [ctypes.wintypes.FILETIME() for _ in range(4)]
                if not k32.GetProcessTimes(handle, *(ctypes.byref(t) for t in times)):
                    return None
            finally:
                k32.CloseHandle(handle)
            ticks = (times[0].dwHighDateTime << 32) | times[0].dwLowDateTime
            return ticks / 10_000_000 - 11_644_473_600  # FILETIME epoch is 1601-01-01
        if sys.platform.startswith("linux"):
            fields = Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()
            boot = next(
                float(line.split()[1])
                for line in Path("/proc/stat").read_text().splitlines()
                if line.startswith("btime ")
            )
            return boot + int(fields[19]) / os.sysconf("SC_CLK_TCK")
    except (OSError, ValueError, IndexError, StopIteration, AttributeError):
        return None
    return None


def _is_the_registered_process(data: dict) -> bool:
    """True if the pid of ``data`` is still the process that registered, not one that reused it.

    A daemon stopped without its `finally` (`schtasks /End`, `TerminateProcess`, a shutdown) leaves
    `daemon.json` behind, and Windows hands its pid out again. The daemon was created before it
    wrote `started_at`; a process that reused the pid, only after. Unknown (macOS) is «no».
    """
    created = _process_started_at(data["pid"])
    return created is not None and created <= data["started_at"] + 1


def registered_process() -> dict | None:
    """The registration in ``daemon.json`` if its process is still alive, without asking its port.

    For `doctor`: when nothing listens on the daemon's port, an alive registered process is the
    state of #576 (a daemon that lost its listener) and not «no daemon at all». Only if that pid is
    still the daemon (see :func:`_is_the_registered_process`): otherwise `doctor` would blame some
    other process that got the pid.
    """
    data = _read_registration()
    if data is None or not processes._pid_alive(data["pid"]):
        return None
    if not _is_the_registered_process(data):
        return None
    return data


def _is_our_401(response: httpx2.Response) -> bool:
    return response.status_code == 401 and "local-delegate" in response.headers.get(
        "www-authenticate", ""
    )


def proven_token(url: str) -> str:
    """The port token, if the listener of ``url`` proves to have it; empty otherwise. After the one
    of this process it tries the one that is stored now: the process may be older than the token
    (`update` talks to the daemon before and after it starts)."""
    token = config.web_auth_headers().get("Authorization", "").removeprefix("Bearer ")
    state, proven = port_identity.identify(url, [token])
    if state != port_identity.OTHER:
        return proven
    return port_identity.identify(url, [token_source.refreshed_token(token)])[1]


def has_another_token(url: str) -> bool:
    """Whether a daemon of ours is there with a token this process cannot find."""
    token = config.web_auth_headers().get("Authorization", "").removeprefix("Bearer ")
    candidates = [token, token_source.refreshed_token(token)]
    return port_identity.identify(url, candidates)[0] == port_identity.OTHER


def proven_headers(host: str, port: int) -> dict[str, str]:
    """`Authorization` for that port, only if its listener proves to have the token."""
    token = proven_token(config.http_base(host, port))
    return {"Authorization": f"Bearer {token}"} if token else {}


def _get_with_token(client: httpx2.Client, url: str) -> httpx2.Response:
    """GET, and after a 401 of ours once more with the port token, once the listener proved it."""
    response = client.get(url)
    token = proven_token(url) if _is_our_401(response) else ""
    return client.get(url, headers={"Authorization": f"Bearer {token}"}) if token else response


def query_daemon(host: str, port: int, timeout: float = 1.0) -> dict | None:
    """Devuelve el estado del daemon si el puerto pertenece a local-delegate."""
    try:
        with httpx2.Client(timeout=timeout, trust_env=False) as client:
            response = _get_with_token(
                client, f"{config.http_base(host, port)}{DAEMON_STATUS_PATH}"
            )
            response.raise_for_status()
            data = response.json()
        if not isinstance(data, dict):
            return None
        if data.get("service") == "local-delegate" and data.get("mode") == "daemon":
            return data
    except (httpx2.HTTPError, ValueError, TypeError):
        # La pregunta que responde esta función es «¿este puerto es un daemon nuestro?», y
        # cualquier fallo significa que no lo es: nadie escucha, responde otra cosa, no habla
        # HTTP o devuelve algo que no es JSON. Todas esas respuestas son el mismo `None`, y
        # distinguirlas no cambiaría lo que hace quien llama.
        pass
    return None


def daemon_requires_token(host: str, port: int, timeout: float = 1.0) -> bool | None:
    """¿Ese puerto lo sirve un daemon nuestro que exige token? ``None`` si no se pudo saber.

    Función aparte de :func:`query_daemon`, y no un flag suyo, por lo mismo que el probe del
    backend separa «¿está sano?» de «¿exige credencial?»: son dos preguntas cuya respuesta
    depende de **quién** las hace, y un booleano cuyo significado cambiara con el entorno de quien
    pregunta sería justo el dato que engaña. Esta pregunta se hace **sin** cabecera de
    autorización, que es la única forma de ver lo que encuentra quien no lleva el token.

    El ``realm`` es lo que evita el falso positivo: un 401 a secas podría venir de cualquier cosa
    escuchando en ese puerto, y decir «es tu daemon, te falta el token» sobre un servicio ajeno
    sería exactamente el diagnóstico inventado que esta comprobación existe para no dar.
    """
    try:
        with httpx2.Client(timeout=timeout, trust_env=False) as client:
            response = client.get(f"{config.http_base(host, port)}{DAEMON_STATUS_PATH}")
    except httpx2.HTTPError:
        return None
    return _is_our_401(response)


def daemon_accepts_token(host: str, port: int, token: str, timeout: float = 1.0) -> bool | None:
    """¿Entra ESTE token al puerto del daemon? ``None`` si la respuesta no permite decirlo.

    Hermana de :func:`daemon_requires_token`, y aparte por lo mismo: aquella pregunta sin cabecera
    y esta con un token que no sale del entorno de quien pregunta, sino de la configuración de un
    cliente. Existe para Claude Desktop, que lleva el token escrito literal y no se reescribe al
    rotarlo: saber que el puerto exige token no dice si el que lleva ese fichero sigue valiendo.
    The token travels only once the listener proved to have the same one.
    """
    state, proven = port_identity.identify(config.http_base(host, port), [token])
    if state == port_identity.OTHER:
        return False
    if state not in (port_identity.PROVEN, port_identity.OPEN):
        return None
    try:
        with httpx2.Client(timeout=timeout, trust_env=False) as client:
            response = client.get(
                f"{config.http_base(host, port)}{DAEMON_STATUS_PATH}",
                headers={"Authorization": f"Bearer {proven}"} if proven else {},
            )
    except httpx2.HTTPError:
        return None
    if response.status_code == 401:
        return False
    return True if 200 <= response.status_code < 300 else None


def query_backend(host: str, port: int, timeout: float | httpx2.Timeout = 1.0) -> dict | None:
    """Lo que el daemon ve del backend de inferencia, o ``None`` si no se le pudo preguntar.

    Existe porque el diagnóstico y el daemon **no tienen las mismas credenciales**: la clave del
    backend se lee del entorno del proceso, y el daemon la recibe de su lanzador mientras que un
    `local-delegate doctor` escrito en una consola cualquiera no la tiene. Probando el backend por
    su cuenta, el diagnóstico se llevaba un 401 y no podía decir si estaba sano — sobre una
    máquina en la que el daemon lo estaba viendo perfectamente.

    Misma forma que :func:`query_daemon` —dict o ``None``— y por el mismo motivo: cualquier fallo
    significa «no se pudo preguntar», y quien llama hace lo mismo en todos esos casos (probar por
    su cuenta).
    """
    try:
        with httpx2.Client(timeout=timeout, trust_env=False) as client:
            response = _get_with_token(
                client, f"{config.http_base(host, port)}{BACKEND_STATUS_PATH}"
            )
            response.raise_for_status()
            data = response.json()
    except (httpx2.HTTPError, ValueError, TypeError):
        return None
    # `available` es el campo que responde la pregunta; sin él, la respuesta no sirve y es más
    # honesto decir «no se pudo preguntar» que interpretar su ausencia como una caída.
    return data if isinstance(data, dict) and "available" in data else None
