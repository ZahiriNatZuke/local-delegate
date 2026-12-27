"""The token goes only to a listener that proves to have it already (REQ-017)."""

from __future__ import annotations

import asyncio
import json
import threading
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

import httpx2
import pytest

from local_delegate import (
    cli,
    cli_tools,
    codex_reads,
    config,
    daemon_client,
    desktop_bridge,
    port_identity,
    token_source,
)
from local_delegate.web import auth, metrics

TOKEN = "the-port-token"
CHALLENGE = {"WWW-Authenticate": 'Basic realm="local-delegate"'}


@contextmanager
def listener(kind: str):
    """Somebody on a port: `daemon` proves to have the token; the others do not."""
    seen: list[str | None] = []

    class Handler(BaseHTTPRequestHandler):
        def _answer(self, status: int, data: object, headers: dict | None = None) -> None:
            body = json.dumps(data).encode()
            self.send_response(status)
            for name, value in (headers or {}).items():
                self.send_header(name, value)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _any(self) -> None:
            seen.append(self.headers.get("Authorization"))
            self.rfile.read(int(self.headers.get("Content-Length") or 0))
            url = urlsplit(self.path)
            if url.path == port_identity.PATH and kind != "says-yes":
                nonce = parse_qs(url.query)["nonce"][0]
                if kind == "no-token":
                    return self._answer(404, {"error": "no_token"})
                key = {"daemon": TOKEN, "session": TOKEN, "other-token": "another"}.get(kind)
                if key:
                    return self._answer(200, {"proof": port_identity.proof(key, nonce)})
                return self._answer(200, {"proof": "0" * 64})
            if kind in ("says-yes", "no-token"):
                return self._answer(200, {"service": "local-delegate", "mode": "daemon", "pid": 1})
            if self.headers.get("Authorization") == f"Bearer {TOKEN}" and kind == "session":
                return self._answer(404, {})  # the panel of a stdio client has no `/api/daemon`
            if self.headers.get("Authorization") == f"Bearer {TOKEN}" and kind == "daemon":
                return self._answer(200, {"service": "local-delegate", "mode": "daemon", "pid": 1})
            return self._answer(401, {}, CHALLENGE)

        do_GET = do_POST = do_DELETE = _any

        def log_message(self, *_args) -> None:
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        yield server.server_address[1], seen
    finally:
        server.shutdown()
        server.server_close()


@pytest.fixture(autouse=True)
def with_a_token(monkeypatch):
    monkeypatch.setattr(config, "WEB_TOKEN", TOKEN)
    monkeypatch.setattr(token_source, "web_token", lambda: TOKEN)


def _bridge(port: int) -> None:
    line = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}}).encode()

    async def lines():
        yield line

    async def write(_data: bytes) -> None:
        return None

    asyncio.run(desktop_bridge.Bridge(f"http://127.0.0.1:{port}/mcp").run(lines(), write))


def _tools(port: int, monkeypatch) -> None:
    monkeypatch.setattr(desktop_bridge, "daemon_url", lambda: f"http://127.0.0.1:{port}/mcp")
    with pytest.raises(cli_tools.DaemonUnavailableError):
        asyncio.run(cli_tools.call_daemon("local_summarize", {"text": "x"}))


SENDERS = {
    "status": lambda port, _m: daemon_client.query_daemon("127.0.0.1", port),
    "backend": lambda port, _m: daemon_client.query_backend("127.0.0.1", port),
    "doctor-token": lambda port, _m: daemon_client.daemon_accepts_token("127.0.0.1", port, TOKEN),
    "headers": lambda port, _m: daemon_client.proven_headers("127.0.0.1", port),
    "bridge": lambda port, _m: _bridge(port),
    "command-tools": _tools,
    "codex-hook": lambda port, _m: codex_reads.daemon_summarize(
        "a.txt", url=f"http://127.0.0.1:{port}/mcp", timeout=5
    ),
}


@pytest.mark.real_io
@pytest.mark.parametrize("sender", SENDERS)
@pytest.mark.parametrize("kind", ["says-yes", "false-proof", "other-token", "no-token"])
def test_an_impostor_never_receives_the_token(monkeypatch, sender, kind):
    with listener(kind) as (port, seen):
        SENDERS[sender](port, monkeypatch)
    assert seen and set(seen) == {None}


@pytest.mark.real_io
@pytest.mark.parametrize("sender", [s for s in SENDERS if s != "headers"])
def test_the_daemon_does_receive_it(monkeypatch, sender):
    """The control of the test above: these same calls do send it to whoever has it."""
    with listener("daemon") as (port, seen):
        SENDERS[sender](port, monkeypatch)
    assert f"Bearer {TOKEN}" in seen


@pytest.mark.real_io
def test_who_is_behind_the_port():
    for kind, state in {
        "daemon": port_identity.PROVEN,
        "other-token": port_identity.OTHER,
        "false-proof": port_identity.OTHER,
        "no-token": port_identity.OPEN,
        "says-yes": port_identity.STRANGER,
    }.items():
        with listener(kind) as (port, _seen):
            url = f"http://127.0.0.1:{port}/mcp"
            found = port_identity.identify(url, ["", "old", TOKEN])
        assert found == (state, TOKEN if state == port_identity.PROVEN else "")
    assert port_identity.identify(url, [TOKEN]) == (port_identity.SILENT, "")


def test_the_proof_is_the_one_the_daemon_gives():
    nonce = "ab" * 16

    async def ask():
        transport = httpx2.ASGITransport(app=auth.PortToken(metrics.app, TOKEN, 0))
        async with httpx2.AsyncClient(transport=transport, base_url="http://127.0.0.1") as client:
            return (await client.get(port_identity.PATH, params={"nonce": nonce})).json()

    assert asyncio.run(ask()) == {"proof": port_identity.proof(TOKEN, nonce)}


@pytest.mark.real_io
def test_the_panel_opens_with_the_web_of_a_stdio_session(monkeypatch, tmp_path, capsys):
    """There `/api/daemon` does not exist: what counts is who has the token."""
    import webbrowser

    opened: list[str] = []
    monkeypatch.setattr(webbrowser, "open", opened.append)
    monkeypatch.setattr(config, "LOG_DIR", tmp_path)
    with listener("daemon") as (port, _seen):
        free = port
    monkeypatch.setattr(config, "WEB_PORT", free)
    monkeypatch.setattr(config, "WEB_HOST", "127.0.0.1")
    thread = metrics.run_in_thread()
    assert thread is not None
    for _ in range(100):
        if config.port_answers("127.0.0.1", free):
            break
        thread.join(0.1)
    assert daemon_client.query_daemon("127.0.0.1", free) is None
    assert cli.run(["panel"]) == 0, capsys.readouterr()
    assert len(opened) == 1
