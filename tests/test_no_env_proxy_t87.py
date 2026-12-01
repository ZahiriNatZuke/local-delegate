"""T87 (H2, H3): the hook probe and the CLI tools client do not use the proxy of the environment."""

from __future__ import annotations

import http.server
import threading

import pytest

from local_delegate import cli_tools
from local_delegate.resources.hooks import hook_common


class _Ok(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def log_message(self, *args):
        pass


def test_the_probe_ignores_http_proxy(monkeypatch):
    server = http.server.HTTPServer(("127.0.0.1", 0), _Ok)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        monkeypatch.setenv("LOCAL_DELEGATE_BASE_URL", f"http://127.0.0.1:{server.server_port}/v1")
        for name in ("HTTP_PROXY", "http_proxy", "ALL_PROXY", "all_proxy"):
            monkeypatch.setenv(name, "http://127.0.0.1:9")  # a port where nobody listens
        monkeypatch.delenv("NO_PROXY", raising=False)
        monkeypatch.delenv("no_proxy", raising=False)
        assert hook_common._probe(2.0) is True
    finally:
        server.shutdown()
        server.server_close()


def test_the_cli_tools_client_turns_trust_env_off(monkeypatch):
    import httpx2

    seen: dict = {}

    def fake(**kwargs):
        seen.update(kwargs)
        raise OSError("stop here")

    monkeypatch.setattr(httpx2, "AsyncClient", fake)
    import asyncio

    with pytest.raises(cli_tools.DaemonUnavailableError):
        asyncio.run(cli_tools.call_daemon("local_summarize", {"text": "x"}))
    assert seen.get("trust_env") is False
