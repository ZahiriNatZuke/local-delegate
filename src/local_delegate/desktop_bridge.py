"""Puente MCP por stdio hacia el daemon HTTP, para el chat de Claude Desktop (REQ-012).

Existe donde hay Claude Desktop: Windows y macOS.
El chat de Desktop solo arranca MCP locales por stdio, no les pasa el entorno del usuario y no
expande `${VAR}` en su config (medido el 2026-10-21). La entrada que hasta ahora lo conectaba al
daemon (`npx mcp-remote … Bearer <token>`) llevaba el token escrito. Este puente la sustituye: lo
lanza Desktop como `local-delegate desktop-bridge`, lee el token (:mod:`token_source`: en Windows,
del registro; en macOS, del entorno o del Llavero) y reenvía cada mensaje JSON-RPC al `/mcp` del
daemon.

Qué hace con el transporte *streamable HTTP* del daemon:

- Cada línea de stdin es un mensaje y va en un POST. La respuesta puede ser JSON o un flujo SSE;
  cada mensaje que traiga sale por stdout en una línea.
- Guarda el `Mcp-Session-Id` del `initialize` y la versión de protocolo, y los manda después.
- `initialize`, notificaciones y respuestas van en orden; las demás peticiones van en paralelo,
  para que una delegación larga no bloquee un `ping` o una cancelación.
- Un 401 hace releer el token una vez (pudo rotarse) y, si sigue, sale como error MCP que dice qué
  variable mirar. Daemon caído: error MCP con la URL. Sesión olvidada (el daemon se reinició): la
  rehace con el mismo `initialize` y repite la petición una vez.
- Al cerrarse stdin (Desktop se fue) no espera a las peticiones en curso más de medio segundo:
  manda `notifications/cancelled` por cada una que siga, corta sus conexiones, cierra la sesión con `DELETE` y
  sale en unos 3 s como mucho. El daemon, con eso, deja de trabajar para nadie.
- Desktop lanza cada servidor dos veces (chat y Cowork/Code): cada puente es un proceso con su
  sesión y no comparte nada en disco, así que dos a la vez no se estorban.

El token solo va en la cabecera `Authorization`: no se imprime, no se registra y no se escribe.
"""

from __future__ import annotations

import json
import sys
import time
from collections.abc import AsyncIterator, Awaitable, Callable
from typing import IO
from urllib.parse import urlsplit

import anyio
import anyio.to_thread
import httpx2

from . import config, i18n, json_state, port_identity, token_source

# Igual que `daemon.MCP_PATH` (lo comprueba la suite). No se importa `daemon` porque arrastra el
# servidor MCP entero, y este proceso lo lanza Desktop dos veces en cada arranque.
MCP_PATH = "/mcp"

ERROR_PARSE = -32700
ERROR_DAEMON_DOWN = -32001
ERROR_TOKEN_REJECTED = -32002
ERROR_HTTP = -32003
ERROR_NO_ANSWER = -32004

_ACCEPT = "application/json, text/event-stream"
# Sin tope de lectura: una delegación a un modelo local puede tardar minutos con el SSE abierto.
_TIMEOUT = httpx2.Timeout(connect=5.0, read=None, write=30.0, pool=None)
_CLOSE_TIMEOUT = 2.0
#: Al cerrarse stdin, margen para que acaben las peticiones rápidas (un `ping`, un `tools/list`
#: que llegaron justo antes, como al pasar los mensajes por una tubería) y tope para avisar al
#: daemon de las que siguen. Con `_CLOSE_TIMEOUT`, el puente sale en ≤ 3 s.
_EOF_GRACE = 0.5
_CANCEL_TIMEOUT = 0.5
#: Sin sesión no hay nada en el daemon que cancelar ni que cerrar: el margen solo espera a que los
#: errores de conexión del propio puente (en Windows, un puerto cerrado tarda ~2 s) lleguen a
#: stdout. Sigue por debajo de los 3 s.
_EOF_GRACE_NO_SESSION = 2.5
_DETAIL_CHARS = 300
#: How long a proof of who holds the port is good for, and how long it is waited for.
_IDENTITY_TTL_S = 30.0
#: A port with nobody answers at once; a busy daemon takes its time, and that is not being down.
_IDENTITY_TIMEOUT = 30.0

Write = Callable[[bytes], Awaitable[None]]


class _BridgeError(Exception):
    def __init__(self, code: int, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


def daemon_url() -> str:
    """La URL de `/mcp` del daemon: la que dejó escrita él en `daemon.json`, o la configurada.

    `daemon.json` va primero porque Desktop no pasa el entorno: si el usuario cambió el puerto con
    una variable, este proceso no la ve, pero el daemon sí la vio al arrancar y la escribió ahí.
    """
    state = json_state.read_json(config.LOG_DIR / "daemon.json")
    host, port = state.get("host"), state.get("port")
    if not isinstance(host, str) or not isinstance(port, int) or isinstance(port, bool):
        host, port = config.WEB_HOST, config.WEB_PORT
    return f"{config.http_base(host, port)}{MCP_PATH}"


def is_loopback_url(url: str) -> bool:
    try:
        host = urlsplit(url).hostname or ""
    except ValueError:
        return False
    return config.listens_on_loopback(host)


class Bridge:
    """Una conexión stdio de Desktop contra el daemon: una sesión MCP, un cliente HTTP."""

    def __init__(
        self,
        url: str,
        *,
        token_provider: Callable[[], str] | None = None,
        log: Callable[[str], None] | None = None,
    ) -> None:
        self.url = url
        self.session_id: str | None = None
        self.protocol_version: str | None = None
        self._provider = token_provider
        self._cached_token: str | None = None
        #: On this machine anyone can hold the port while the daemon is down, so there the token
        #: goes only to a listener that proved to have it, and the proof is renewed now and then.
        self._local = is_loopback_url(url)
        self._proven_until = 0.0
        self._log = log or (lambda message: print(message, file=sys.stderr, flush=True))
        self._init_line: bytes | None = None
        self._write: Write | None = None
        self._client: httpx2.AsyncClient | None = None
        self._write_lock = anyio.Lock()
        self._session_lock = anyio.Lock()
        #: Ids de las peticiones reenviadas que aún no tienen respuesta.
        self._pending: list[object] = []

    def _token(self, refresh: bool = False) -> str:
        if refresh or self._cached_token is None:
            # Sin proveedor se busca `token_source.web_token` al llamar, no al construir: así la
            # fuente es siempre la vigente (y la suite puede sustituirla).
            provider = self._provider or token_source.web_token
            token = (provider() or "").strip()
            if refresh and self._provider is None and token == (self._cached_token or ""):
                # The usual source still gives the rejected one: a variable this process was born
                # with, or what it read before the daemon made the token.
                token = token_source.refreshed_token(token) or token
            self._cached_token = token
        return self._cached_token

    def _headers(self, *, with_session: bool) -> dict[str, str]:
        headers = {"Accept": _ACCEPT, "Content-Type": "application/json"}
        token = self._token()
        if token and (not self._local or time.monotonic() < self._proven_until):
            headers["Authorization"] = f"Bearer {token}"
        if with_session and self.session_id:
            headers["Mcp-Session-Id"] = self.session_id
        if with_session and self.protocol_version:
            headers["Mcp-Protocol-Version"] = self.protocol_version
        return headers

    async def _identify(self) -> None:
        """Checks who holds the port before anything is sent there. Raises when it is not a daemon
        with our token, or when nobody answers."""
        if not self._local or time.monotonic() < self._proven_until:
            return
        for refresh in (False, True):
            token = self._token(refresh=refresh)
            state, _proven = await anyio.to_thread.run_sync(
                port_identity.identify,
                self.url,
                [token],
                _IDENTITY_TIMEOUT,
                abandon_on_cancel=True,
            )
            if state != port_identity.OTHER:
                break
        if state == port_identity.PROVEN:
            self._proven_until = time.monotonic() + _IDENTITY_TTL_S
        elif state == port_identity.SILENT:
            raise _BridgeError(
                ERROR_DAEMON_DOWN,
                i18n.t("bridge.error.daemon_down", url=self.url, detail="ConnectError"),
            )
        elif state in (port_identity.OTHER, port_identity.STRANGER):
            raise _BridgeError(
                ERROR_TOKEN_REJECTED,
                i18n.t("bridge.error.token_rejected", variable=token_source.TOKEN_VARIABLE),
            )

    async def run(self, lines: AsyncIterator[bytes], write: Write) -> None:
        """Lee mensajes de `lines` hasta agotarlas y escribe las respuestas con `write`."""
        self._write = write
        async with httpx2.AsyncClient(timeout=_TIMEOUT, trust_env=False) as client:
            self._client = client
            try:
                async with anyio.create_task_group() as group:
                    async for raw in lines:
                        line = raw.strip()
                        if not line:
                            continue
                        try:
                            message = json.loads(line)
                        except ValueError:
                            await self._emit_error(None, ERROR_PARSE, i18n.t("bridge.error.parse"))
                            continue
                        if self._is_request(message) and message["method"] != "initialize":
                            # Se apunta ya, no cuando arranque la tarea: si stdin se cierra en
                            # la misma vuelta, el margen de abajo tiene que verla.
                            self._pending.append(message["id"])
                            group.start_soon(self._forward, line, message, True)
                        else:
                            await self._forward(line, message)
                    # stdin cerrado: quien preguntó se fue. Tras un margen corto, se avisa al
                    # daemon de lo que sigue en curso y se corta, en vez de esperar a que acabe.
                    grace = _EOF_GRACE if self.session_id else _EOF_GRACE_NO_SESSION
                    with anyio.move_on_after(grace):
                        while self._pending:
                            await anyio.sleep(0.02)
                    await self._cancel_pending()
                    group.cancel_scope.cancel()
            finally:
                await self._close_session()

    @staticmethod
    def _is_request(message: object) -> bool:
        return isinstance(message, dict) and "method" in message and "id" in message

    async def _forward(self, line: bytes, message: object, tracked: bool = False) -> None:
        is_request = self._is_request(message)
        request_id = message.get("id") if is_request else None  # type: ignore[union-attr]
        is_init = is_request and message.get("method") == "initialize"  # type: ignore[union-attr]
        if is_init:
            self._init_line = line
        try:
            answered = await self._post(line, is_init=is_init, request_id=request_id)
            if is_request and not answered:
                raise _BridgeError(ERROR_NO_ANSWER, i18n.t("bridge.error.no_answer"))
        except _BridgeError as error:
            if is_request:
                await self._emit_error(request_id, error.code, error.message)
            else:
                self._log(error.message)
        finally:
            if tracked:
                self._pending.remove(request_id)

    async def _may_say_goodbye(self) -> bool:
        """The proof may be old by now, and without the token the daemon would not listen."""
        try:
            await self._identify()
        except _BridgeError:
            return False
        return True

    async def _cancel_pending(self) -> None:
        """`notifications/cancelled` por cada petición sin respuesta, con tope y sin insistir."""
        if not self._pending or not self.session_id or self._client is None:
            return
        with anyio.move_on_after(_CANCEL_TIMEOUT):
            if not await self._may_say_goodbye():
                return
            for request_id in list(self._pending):
                notice = {
                    "jsonrpc": "2.0",
                    "method": "notifications/cancelled",
                    "params": {"requestId": request_id, "reason": "client closed stdin"},
                }
                try:
                    await self._client.post(
                        self.url,
                        content=json.dumps(notice),
                        headers=self._headers(with_session=True),
                    )
                except httpx2.HTTPError:
                    return  # el daemon no está: no hay nada que cancelar allí

    async def _post(self, line: bytes, *, is_init: bool, request_id: object) -> bool:
        """Manda `line` y entrega lo que vuelva. Devuelve si llegó la respuesta a `request_id`."""
        assert self._client is not None
        refreshed = recovered = False
        while True:
            session = self.session_id
            await self._identify()
            try:
                async with self._client.stream(
                    "POST", self.url, content=line, headers=self._headers(with_session=not is_init)
                ) as response:
                    status = response.status_code
                    if status == 401:
                        await response.aread()
                        self._proven_until = 0.0
                        if not refreshed:
                            refreshed = True
                            previous = self._token()
                            if self._token(refresh=True) != previous:
                                continue
                        raise _BridgeError(
                            ERROR_TOKEN_REJECTED,
                            i18n.t(
                                "bridge.error.token_rejected", variable=token_source.TOKEN_VARIABLE
                            ),
                        )
                    if status == 404 and session and not is_init and not recovered:
                        await response.aread()
                        recovered = True
                        await self._rebuild_session(session)
                        continue
                    if status >= 400:
                        body = (await response.aread()).decode("utf-8", "replace")
                        raise _BridgeError(
                            ERROR_HTTP,
                            i18n.t(
                                "bridge.error.http_status",
                                status=status,
                                url=self.url,
                                detail=body.strip()[:_DETAIL_CHARS],
                            ),
                        )
                    if is_init and response.headers.get("mcp-session-id"):
                        self.session_id = response.headers["mcp-session-id"]
                    return await self._read_body(response, is_init=is_init, request_id=request_id)
            except httpx2.HTTPError as exc:
                self._proven_until = 0.0
                raise _BridgeError(
                    ERROR_DAEMON_DOWN,
                    i18n.t("bridge.error.daemon_down", url=self.url, detail=type(exc).__name__),
                ) from exc

    async def _read_body(
        self, response: httpx2.Response, *, is_init: bool, request_id: object
    ) -> bool:
        kind = response.headers.get("content-type", "").split(";")[0].strip().lower()
        answered = False
        if kind == "text/event-stream":
            data: list[str] = []
            async for text in response.aiter_lines():
                if text == "":
                    if data:
                        answered |= await self._deliver("\n".join(data), is_init, request_id)
                        data = []
                    continue
                field, _, value = text.partition(":")
                if field == "data":
                    data.append(value.removeprefix(" "))
            if data:
                answered |= await self._deliver("\n".join(data), is_init, request_id)
        else:
            body = (await response.aread()).decode("utf-8", "replace")
            if body.strip():
                answered = await self._deliver(body, is_init, request_id)
        return answered

    async def _deliver(self, text: str, is_init: bool, request_id: object) -> bool:
        """Escribe un mensaje del daemon en stdout, en una línea. ¿Era la respuesta esperada?"""
        try:
            message = json.loads(text)
        except ValueError:
            self._log(i18n.t("bridge.error.parse"))
            return False
        if is_init and isinstance(message, dict):
            version = (message.get("result") or {}).get("protocolVersion")
            if isinstance(version, str):
                self.protocol_version = version
        await self._send(message)
        return (
            request_id is not None
            and isinstance(message, dict)
            and "method" not in message
            and message.get("id") == request_id
        )

    async def _send(self, message: object) -> None:
        assert self._write is not None
        data = json.dumps(message, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        async with self._write_lock:
            await self._write(data)

    async def _emit_error(self, request_id: object, code: int, message: str) -> None:
        await self._send(
            {"jsonrpc": "2.0", "id": request_id, "error": {"code": code, "message": message}}
        )

    async def _rebuild_session(self, stale: str) -> None:
        """El daemon ya no conoce `stale`: repite el `initialize` del cliente y sigue con otra."""
        assert self._client is not None
        async with self._session_lock:
            if self.session_id != stale:
                return  # otra petición ya la rehízo
            if self._init_line is None:
                raise _BridgeError(ERROR_HTTP, i18n.t("bridge.error.session_lost"))
            response = await self._client.post(
                self.url, content=self._init_line, headers=self._headers(with_session=False)
            )
            new_session = response.headers.get("mcp-session-id")
            if response.status_code >= 400 or not new_session:
                raise _BridgeError(ERROR_HTTP, i18n.t("bridge.error.session_lost"))
            self.session_id = new_session
            await self._client.post(
                self.url,
                content=json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}),
                headers=self._headers(with_session=True),
            )
            self._log(i18n.t("bridge.log.session_recovered"))

    async def _close_session(self) -> None:
        """Avisa al daemon de que la sesión acabó, para que no la guarde. Sin insistir."""
        if not self.session_id or self._client is None:
            return
        try:
            with anyio.move_on_after(_CLOSE_TIMEOUT):
                if await self._may_say_goodbye():
                    await self._client.delete(self.url, headers=self._headers(with_session=True))
        except httpx2.HTTPError:
            # El daemon ya no está o no responde: la sesión morirá con él, no hay nada que hacer.
            pass


def main(
    argv: list[str] | None = None,
    *,
    stdin: IO[bytes] | None = None,
    stdout: IO[bytes] | None = None,
    stderr: IO[str] | None = None,
) -> int:
    """`local-delegate desktop-bridge [--url URL]`: puente stdio hasta que Desktop cierre stdin."""
    args = list(sys.argv[1:] if argv is None else argv)
    err = stderr or sys.stderr

    def log(message: str) -> None:
        print(message, file=err, flush=True)

    url = None
    if args[:1] == ["--url"] and len(args) == 2:
        url = args[1]
    elif args:
        log(i18n.t("bridge.error.usage"))
        return 2
    url = url or daemon_url()
    source_in = stdin or sys.stdin.buffer
    sink = stdout or sys.stdout.buffer

    bridge = Bridge(url, log=log)
    state = "bridge.log.token_present" if bridge._token() else "bridge.log.token_absent"
    log(i18n.t("bridge.log.started", url=url, token=i18n.t(state)))

    async def lines() -> AsyncIterator[bytes]:
        while True:
            line = await anyio.to_thread.run_sync(source_in.readline)
            if not line:
                return
            yield line

    async def write(data: bytes) -> None:
        sink.write(data + b"\n")
        sink.flush()

    try:
        anyio.run(bridge.run, lines(), write)
    except KeyboardInterrupt:
        return 130
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
