"""Observador de clientes MCP: qué capabilities declara cada uno y qué protocolo negoció.

Hasta ahora el daemon no sabía con qué hablaba: ni una ocurrencia de `capabilities` en el paquete.
El log de uso anota el coste de cada llamada, pero su campo `source` dice de dónde salió el
contenido ("path"/"inline"), no quién llamó.

Se engancha como `ServerMiddleware` del SDK, que corre en TODO mensaje inbound. Ojo con la pieza:
no es el `Extension`/`intercept_tool_call` (SEP-2133), que este repo descartó para telemetría
porque el coste real vive en los caminos al backend y no en el borde MCP. Aquí es al revés — la
identidad del cliente SOLO existe en el borde—, así que el sitio correcto es justo este.

Tres cosas medidas contra el SDK instalado, no leídas de la documentación (traza en
`.sdd/changes/observador-capabilities-cliente/research.md`):

1. Durante `initialize` no hay nada que leer: el middleware corre ANTES del commit del handshake y
   ve `client_capabilities` y `client_params` en None. El primer mensaje útil es
   `notifications/initialized`.
2. La revisión negociada no la predicen las constantes del SDK: con `LATEST_PROTOCOL_VERSION` en
   2026-07-28 y `DEFAULT_NEGOTIATED_VERSION` en 2025-03-26, lo negociado fue **2025-11-25**. Por eso
   el dato se mide en vez de deducirse.
3. Desde la revisión 2026-07-28 las capabilities viajan en el envelope de cada petición y el
   `client_info` es opcional: puede haber capabilities SIN identidad. Por eso las dos cosas se leen
   por separado y el nombre puede faltar.
"""

from __future__ import annotations

import contextlib
import contextvars
import json
import os
import threading
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from . import config, extensions

# Nombre del fichero dentro de LOG_DIR. Separado de usage.jsonl a propósito: aquel es contabilidad
# por llamada y este es identidad por cliente; mezclarlos obligaría a filtrar en todo el que lea.
LOG_FILENAME = "clients.jsonl"

# Techo y sufijo del rotado. Medido: el registro crece ~144 B por arranque de proceso MCP —una
# línea por identidad nueva, no por mensaje—, así que harían falta unos 1800 arranques para llegar
# a este techo. Es a propósito un número que no se alcanza en uso normal: la rotación existe para
# que el fichero no crezca **sin límite**, no para recortarlo cada semana.
#
# Se rota por tamaño y NO por mes, y la diferencia importa: lo que este fichero responde es «¿qué
# clientes se han visto?», y un corte mensual haría desaparecer del diagnóstico a un cliente visto
# en enero por el simple hecho de que llegó febrero. Eso sería peor que el problema que arregla.
MAX_BYTES = 256 * 1024
ROTATED_SUFFIX = ".1"

# Claves EXACTAS de una línea del registro. Las fija aquí y no en el punto de escritura para que el
# test pueda aseverar el conjunto completo: así un campo colado por descuido —una cabecera, una
# ruta— rompe el test en vez de acabar en disco.
FIELDS = ("ts", "client", "version", "protocol", "caps")


@dataclass(frozen=True)
class _Identity:
    """Lo que distingue a un cliente. Congelada porque es la clave del registro."""

    client: str | None
    version: str | None
    protocol: str
    caps: tuple[str, ...]


# El registro vivo de esta ejecución del daemon. Lo lee /api/status, que en FastAPI es un endpoint
# SÍNCRONO y por tanto corre en el threadpool de uvicorn: la concurrencia aquí es de hilos, no de
# corrutinas, así que el lock no es decorativo.
_SEEN: dict[_Identity, dict[str, Any]] = {}
_LOCK = threading.Lock()

# El nombre del cliente que está haciendo ESTA petición. Es un `ContextVar` y no una variable de
# módulo porque el daemon atiende varias llamadas a la vez: una global las mezclaría y firmaría
# cada delegación con el nombre del último que pasó por el middleware.
#
# Sobrevive al salto al threadpool —las tools son síncronas y el SDK las corre allí—, cosa que se
# midió antes de diseñar esto en vez de deducirla. Lo que aquel script no podía medir es si cruza
# el SDK real; eso lo comprueba la verificación end-to-end de `panel-dice-la-verdad`.
_CURRENT_CLIENT: contextvars.ContextVar[str | None] = contextvars.ContextVar(
    "local_delegate_current_client", default=None
)


#: T75: a piece of work shared by identical calls (`coalesce`) writes its row from a copy of the
#: context of the call that started it; if that call leaves, the row must carry the attribution of
#: whoever still waits. The source answers `{client, tool_use_id, job, user}` of it, or None.
_ATTRIBUTION_SOURCE: contextvars.ContextVar[
    Callable[[], Mapping[str, str | None] | None] | None
] = contextvars.ContextVar("local_delegate_attribution_source", default=None)


def set_attribution_source(source: Callable[[], Mapping[str, str | None] | None]) -> None:
    """From now on, in this context, who asked is what `source()` says (None: the context's own)."""
    _ATTRIBUTION_SOURCE.set(source)


def attributed(name: str, own: str | None) -> str | None:
    """`own`, or the `name` of the caller a shared piece of work is now attributed to."""
    source = _ATTRIBUTION_SOURCE.get()
    found = source() if source is not None else None
    return own if found is None else found.get(name)


def current_client() -> str | None:
    """El nombre del cliente MCP de la petición en curso, o `None` fuera de una.

    Sólo el nombre. La versión, el protocolo y las capabilities siguen viviendo en
    `clients.jsonl`, que responde otra pregunta —«¿qué clientes se han visto?»— y no debe
    mezclarse con la contabilidad por llamada.

    Devuelve `None` sin quejarse fuera de una petición (el benchmark, el arranque): quien
    registra omite el campo en vez de inventarlo.
    """
    return attributed("client", _CURRENT_CLIENT.get())


# El `tool_use_id` que Claude Code manda en `_meta["claudecode/toolUseId"]` de cada `tools/call`
# (coste-api-y-cuota, REQ-001). Es el mismo id que reciben los hooks y que queda en el transcript,
# así que es lo que deja cruzar una línea del log con quien la pidió. Otros clientes (Codex,
# scripts) no lo mandan: entonces vale `None` y la línea no lleva el campo.
TOOL_USE_ID_KEY = "claudecode/toolUseId"

# Codex CLI (#669): its MCP client introduces itself as `codex-mcp-client` and sends, in the `_meta`
# of every `tools/call`, `callId` (the `tool_use_id` its `PreToolUse` hook receives) and `sessionId`
# (the `session_id` of that hook: both are `sess.session_id()`, `core/src/mcp_tool_call.rs` of
# `rust-v0.169.0`). They are read ONLY from that client; the session only as its one-way key.
CODEX_CLIENT = "codex-mcp-client"

#: Name the CLI signs with the delegations it launches on its own account (`doctor`, `benchmark`,
#: `setup --detect`...; REQ-075). `attribution.TEST_CLIENTS` counts it as a test.
CLI_CLIENT = "local-delegate-cli"


@contextlib.contextmanager
def as_client(name: str):
    """Sign the delegations made inside the block with `name` (the CLI's own calls, REQ-075)."""
    token = _CURRENT_CLIENT.set(name)
    try:
        yield
    finally:
        _CURRENT_CLIENT.reset(token)


CODEX_CALL_ID_KEY = "callId"
CODEX_SESSION_ID_KEY = "sessionId"

_CURRENT_TOOL_USE_ID: contextvars.ContextVar[str | None] = contextvars.ContextVar(
    "local_delegate_current_tool_use_id", default=None
)

# The one-way key (`hook_common.session_key`) of the Codex session behind the request, or `None`.
_CURRENT_CODEX_SESSION_KEY: contextvars.ContextVar[str | None] = contextvars.ContextVar(
    "local_delegate_current_codex_session_key", default=None
)

# Memoria de ESTA petición: un dict nuevo por petición, puesto por el middleware. Es un dict y no
# un valor porque el handler de la tool corre en el threadpool con una COPIA del contexto: un
# `set()` hecho allí no volvería, pero mutar el mismo dict sí se ve desde todos los que lo leen.
# Nada vive en un dict del módulo, que en el daemon crecería sin límite.
_REQUEST_MEMORY: contextvars.ContextVar[dict | None] = contextvars.ContextVar(
    "local_delegate_request_memory", default=None
)


# The machine a request over HTTP came from (concurrency PC+Mac, step 0), as `(host, via)`:
# `via` is `header` (the client sent `X-Local-Delegate-Host`), `forwarded` (a local proxy such as
# `tailscale serve` passed `X-Forwarded-For`) or `ip` (the remote address). `None` on stdio and for
# a loopback remote without either header: then the request is from this machine.
_CURRENT_ORIGIN: contextvars.ContextVar[tuple[str, str] | None] = contextvars.ContextVar(
    "local_delegate_current_origin", default=None
)


def current_origin() -> tuple[str, str] | None:
    """`(host, via)` of the HTTP request in course when it came from another machine, or `None`."""
    return _CURRENT_ORIGIN.get()


#: Who makes the request over HTTP, as the port's gate left it in the scope (`web/auth.py`): the
#: port token's own identity or the one an extension's authenticator resolved (REQ-018).
_CURRENT_IDENTITY: contextvars.ContextVar[extensions.Identity | None] = contextvars.ContextVar(
    "local_delegate_current_identity", default=None
)


def current_identity() -> extensions.Identity | None:
    """The identity of the request in course; `None` on stdio, in the CLI and on an open port."""
    return _CURRENT_IDENTITY.get()


def current_user() -> str | None:
    """The user to write on a usage row, or `None`: only an extension's identity names one."""
    identity = _CURRENT_IDENTITY.get()
    return attributed("user", (identity.user or None) if identity is not None else None)


def identity_from_request(request: Any) -> extensions.Identity | None:
    scope = getattr(request, "scope", None)
    return extensions.request_identity(scope) if isinstance(scope, Mapping) else None


def _clean_ip(raw: str) -> str | None:
    import ipaddress

    try:
        return str(ipaddress.ip_address(raw.strip()))
    except ValueError:
        return None


def _is_loopback_ip(ip: str) -> bool:
    import ipaddress

    try:
        return ipaddress.ip_address(ip).is_loopback
    except ValueError:
        return False


def origin_from_request(request: Any) -> tuple[str, str] | None:
    """Where an HTTP request came from: the header, else a local proxy's `X-Forwarded-For`, else a
    non-loopback remote address. Observation only: it never decides access (`host_guard` and the
    token do), so a forged value only mislabels a log line."""
    headers = getattr(request, "headers", None)
    if headers is None:
        return None
    named = headers.get(config.HOST_HEADER)
    if isinstance(named, str):
        cleaned = config.clean_machine_name(named)
        if cleaned:
            return cleaned, "header"
    client = getattr(request, "client", None)
    remote = _clean_ip(getattr(client, "host", "") or "")
    if remote is None or _is_loopback_ip(remote):
        proxied = headers.get("x-forwarded-for")
        if isinstance(proxied, str) and proxied.strip():
            first = _clean_ip(proxied.split(",", 1)[0])
            if first is not None and not _is_loopback_ip(first):
                return first, "forwarded"
        return None
    return remote, "ip"


def current_tool_use_id() -> str | None:
    """El `tool_use_id` de la petición en curso, o `None` si el cliente no lo mandó o no hay una."""
    return attributed("tool_use_id", _CURRENT_TOOL_USE_ID.get())


def request_memory() -> dict | None:
    """El dict de la petición en curso (para memorizar lo que se calcula una vez), o `None`."""
    return _REQUEST_MEMORY.get()


def current_codex_session_key() -> str | None:
    """The one-way key of the Codex session of the request in course, or `None`."""
    return _CURRENT_CODEX_SESSION_KEY.get()


def _meta_of(ctx: Any) -> dict | None:
    meta = getattr(ctx, "meta", None)
    if not isinstance(meta, dict):
        params = getattr(ctx, "params", None)
        meta = params.get("_meta") if isinstance(params, dict) else None
    return meta if isinstance(meta, dict) else None


def _tool_use_id_from(ctx: Any, client: str | None = None) -> str | None:
    """Lee `claudecode/toolUseId` del `_meta` de la petición. Medido con el SDK instalado: llega
    como dict en `ctx.meta` (y también en `ctx.params["_meta"]`).

    With ``client`` `codex-mcp-client`, the id is `callId` instead, and only if it has the shape of
    a Codex call id (it ends in a file name): the Claude key is never read from Codex, nor
    `callId` from anyone else.
    """
    meta = _meta_of(ctx)
    if meta is None:
        return None
    if client == CODEX_CLIENT:
        from .resources.hooks import hook_common

        value = meta.get(CODEX_CALL_ID_KEY)
        return value if hook_common.codex_note_name(value) is not None else None
    value = meta.get(TOOL_USE_ID_KEY)
    return value if isinstance(value, str) and value else None


def _codex_session_key_from(ctx: Any, client: str | None) -> str | None:
    """`hook_common.session_key` of `_meta.sessionId`, only for Codex; never the id itself."""
    if client != CODEX_CLIENT:
        return None
    meta = _meta_of(ctx)
    if meta is None:
        return None
    from .resources.hooks import hook_common

    return hook_common.session_key(meta.get(CODEX_SESSION_ID_KEY))


def _utcnow() -> datetime:
    return datetime.now(UTC)


def capability_names(caps: Any) -> tuple[str, ...]:
    """Los nombres de las capabilities declaradas, ordenados.

    Distingue tres casos que no son el mismo: no haber declarado nada (None), haber declarado el
    objeto vacío (tupla vacía) y haber declarado alguna. Un campo en None dentro del objeto es una
    capability NO declarada, así que no cuenta.
    """
    if caps is None:
        return ()
    try:
        data = caps.model_dump(exclude_none=True)
    except AttributeError:  # no es un modelo del SDK; no se inventa nada
        return ()
    return tuple(sorted(k for k, v in data.items() if v is not None))


def _rotate_if_due(target: Path) -> None:
    """Aparta el registro cuando pasa del techo, conservando UNA generación.

    Rotar y no truncar: quien lee el registro pregunta «¿qué clientes se han visto?», y truncar
    respondería «ninguno» sobre una máquina donde sí se vieron. Con la generación apartada, el
    diagnóstico sigue encontrándolos —ver :func:`paths_to_read`.

    `os.replace` es atómico y sobreescribe la generación anterior en los tres sistemas; con
    `Path.rename` esto fallaría en Windows en cuanto existiera un `.1`.

    Best-effort como todo lo que escribe este módulo: si no se puede rotar, se sigue anexando. Un
    fichero grande es un inconveniente; una excepción aquí sube por el middleware y afecta a la
    respuesta que se le da al cliente MCP.
    """
    try:
        if target.stat().st_size < MAX_BYTES:
            return
        os.replace(target, target.with_name(target.name + ROTATED_SUFFIX))
    except OSError:
        # No se pudo mirar el tamaño o no se pudo renombrar (fichero abierto por otro proceso en
        # Windows, disco lleno, permisos). Se sigue anexando a propósito: un registro que crece de
        # más es un inconveniente, y una excepción aquí sube por el middleware MCP y afecta a la
        # respuesta que se le da al cliente. Observar nunca puede empeorar la conversación.
        pass


def _write_line(target: Path, line: str) -> None:
    """Anexa una línea al registro. Punto único de E/S, para que el test pueda doblarlo.

    Se dobla ESTA función en las pruebas en vez de jugar con permisos del sistema de ficheros:
    en Windows `chmod` no los aplica como en POSIX y el test mediría una cosa distinta en cada
    runner.
    """
    target.parent.mkdir(parents=True, exist_ok=True)
    _rotate_if_due(target)
    with target.open("a", encoding="utf-8") as f:
        f.write(line)


def log_path() -> Path:
    """Dónde vive el registro. Pública porque el diagnóstico también lo lee.

    `checks.py` la consume en vez de recomponer la ruta por su cuenta: el nombre del fichero y su
    directorio se saben en UN solo sitio, que es este. Dos fuentes para el mismo dato es la clase
    de defecto que este repo ya tuvo que arreglar tres veces.
    """
    # `config.LOG_DIR` se lee AQUÍ, en tiempo de llamada, y no como default de módulo: un default
    # capturado en el import no se dobla con monkeypatch.
    return config.LOG_DIR / LOG_FILENAME


def paths_to_read() -> list[Path]:
    """Los ficheros del registro que hay que leer, **del más viejo al más nuevo**.

    Función aparte de :func:`log_path` porque son dos preguntas distintas: aquella responde
    «¿dónde escribo?» y esta «¿dónde está todo lo anotado?». Desde que el registro rota, la
    segunda ya no es la primera, y quien lea solo la primera perdería de vista a un cliente por
    haber rotado — el mismo defecto que la rotación pretendía evitar, girado del revés.

    Devuelve solo las que existen: la ausencia de la generación rotada es lo normal.
    """
    live = log_path()
    rotated = live.with_name(live.name + ROTATED_SUFFIX)
    return [p for p in (rotated, live) if p.is_file()]


def record(caps: Any, client_info: Any, protocol: str) -> bool:
    """Anota esta identidad si es la primera vez que se ve. Devuelve si escribió línea.

    El lock cubre comprobar + escribir + añadir como UNA operación. Separarlo dejaría que dos
    mensajes concurrentes comprobaran antes de que ninguno añadiera, y escribirían dos líneas para
    la misma identidad. Sí, eso hace una escritura a disco con el lock tomado: es aceptable porque
    ocurre una vez por identidad, no por mensaje.
    """
    names = capability_names(caps)
    name = getattr(client_info, "name", None) if client_info is not None else None
    version = getattr(client_info, "version", None) if client_info is not None else None

    # Ni capabilities ni identidad: no hay nada que informar, y una línea vacía contaminaría la
    # lectura del registro (que es justo para decidir si algún cliente soporta elicitation).
    if caps is None and client_info is None:
        return False

    ident = _Identity(client=name, version=version, protocol=protocol, caps=names)
    now = _utcnow().isoformat(timespec="seconds")

    with _LOCK:
        previous = _SEEN.get(ident)
        if previous is not None:
            previous["last_seen"] = now
            previous["messages"] += 1
            return False

        _SEEN[ident] = {
            "client": name,
            "version": version,
            "protocol": protocol,
            "caps": list(names),
            "first_seen": now,
            "last_seen": now,
            "messages": 1,
        }
        line = json.dumps(
            {
                "ts": now,
                "client": name,
                "version": version,
                "protocol": protocol,
                "caps": list(names),
            },
            ensure_ascii=False,
        )
        _write_line(log_path(), line + "\n")
        return True


def snapshot() -> list[dict[str, Any]]:
    """Los clientes vistos en esta ejecución, como estructura nueva y desligada.

    La copia se arma DENTRO del lock. Devolver los dicts internos dejaría que el serializador JSON
    de /api/status los recorriera desde el threadpool mientras el middleware los muta desde el loop
    del MCP: un fallo intermitente en el endpoint que alimenta el panel.
    """
    with _LOCK:
        return [dict(v) for v in _SEEN.values()]


def reset() -> None:
    """Vacía el registro en memoria. Para las pruebas; el daemon nunca lo llama."""
    with _LOCK:
        _SEEN.clear()


async def observe_client(ctx: Any, call_next: Any) -> Any:
    """Middleware: observa y sigue. Nunca altera la petición ni la rompe.

    Se salta `initialize` por lo medido —ahí todavía no hay datos— y porque es la zona donde el SDK
    avisa de que hablarle al cliente bloquea la conexión: quien toque esto después, que no meta
    aquí una llamada al cliente.
    """
    if ctx.method != "initialize":
        try:
            session = ctx.session
            client_info = getattr(session.client_params, "client_info", None)
            record(
                session.client_capabilities,
                client_info,
                ctx.protocol_version,
            )
            # Se pone ANTES de `call_next` a propósito: es lo que hace que el handler de la tool
            # —que corre dentro de ese await— lo vea. Después no firmaría nada.
            _CURRENT_CLIENT.set(getattr(client_info, "name", None))
        except Exception:
            pass  # observar es best-effort; jamás propaga a la respuesta del cliente
        try:
            # Va en su propio `try`: un fallo leyendo la identidad no puede llevarse el
            # `tool_use_id`, ni al revés. Y también ANTES de `call_next`, por lo mismo de arriba.
            client = _CURRENT_CLIENT.get()
            _CURRENT_TOOL_USE_ID.set(_tool_use_id_from(ctx, client))
            _CURRENT_CODEX_SESSION_KEY.set(_codex_session_key_from(ctx, client))
            _REQUEST_MEMORY.set({})
        except Exception:
            pass  # observar es best-effort; jamás propaga a la respuesta del cliente
        try:
            # Concurrency PC+Mac, step 0: which machine sent it (HTTP only; `None` on stdio).
            _CURRENT_ORIGIN.set(origin_from_request(getattr(ctx, "request", None)))
        except Exception:
            pass  # observar es best-effort; jamás propaga a la respuesta del cliente
        # No `try`: it cannot fail, and a swallowed failure would leave a row with no user.
        _CURRENT_IDENTITY.set(identity_from_request(getattr(ctx, "request", None)))
    return await call_next(ctx)
