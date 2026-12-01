"""REQ-094: the remote GPU script measures a simulated backend on loopback."""

from __future__ import annotations

import importlib.util
import json
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[1]
KEY = "fake-" + "k" * 12  # not a real credential
SEEN: list[str | None] = []


def _load():
    path = next((ROOT / "scripts").glob("remote_gpu_p*.py"))
    spec = importlib.util.spec_from_file_location("remote_gpu_probe", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules["remote_gpu_probe"] = module
    spec.loader.exec_module(module)
    return module


probe = _load()


def _handler(delay: float, tokens: int):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def _send(self, payload):
            raw = json.dumps(payload).encode()
            self.send_response(200)
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def do_GET(self):
            SEEN.append(self.headers.get("Authorization"))
            self._send({"data": []})

        def do_POST(self):
            SEEN.append(self.headers.get("Authorization"))
            self.rfile.read(int(self.headers.get("Content-Length", 0)))
            time.sleep(delay + 0.01)
            self._send({"usage": {"prompt_tokens": 20, "completion_tokens": tokens}})

    return Handler


@pytest.fixture
def serve():
    servers = []

    def start(delay=0.0, tokens=100):
        server = HTTPServer(("127.0.0.1", 0), _handler(delay, tokens))
        threading.Thread(target=server.serve_forever, daemon=True).start()
        servers.append(server)
        return f"http://127.0.0.1:{server.server_port}/v1"

    SEEN.clear()
    yield start
    for server in servers:
        server.shutdown()
        server.server_close()


def _run(capsys, url, *extra):
    code = probe.main(["--base-url", url, "--model", "m", "--requests", "3", "--json", *extra])
    return code, json.loads(capsys.readouterr().out)


def test_fast_backend_passes_and_key_is_sent_but_not_printed(serve, monkeypatch, capsys):
    monkeypatch.setenv("LOCAL_DELEGATE_API_KEY", KEY)
    code, report = _run(
        capsys,
        serve(),
        "--gpu-price-per-hour",
        "0.1",
        "--api-price-in",
        "5",
        "--api-price-out",
        "20",
        "--requests-per-day",
        "100000",
    )
    assert code == 0 and report["verdict"] == "pass"
    assert report["tokens_per_s"] >= probe.MIN_TOKENS_PER_S
    assert report["gpu_cost_7d"] < report["api_cost_7d"]
    assert f"Bearer {KEY}" in SEEN
    assert KEY not in json.dumps(report)


def test_slow_backend_fails_positive_control(serve, monkeypatch, capsys):
    monkeypatch.setenv("LOCAL_DELEGATE_API_KEY", KEY)
    monkeypatch.setattr(probe, "MAX_WARM_MEDIAN_S", 0.05)
    code, report = _run(capsys, serve(delay=0.2, tokens=2))
    assert code == 1 and report["verdict"] == "fail"
    assert report["checks"]["warm_latency"] is False
    assert report["checks"]["tokens_rate"] is False


def test_gpu_above_api_cost_fails(serve, monkeypatch, capsys):
    monkeypatch.setenv("LOCAL_DELEGATE_API_KEY", KEY)
    code, report = _run(
        capsys,
        serve(),
        "--gpu-price-per-hour",
        "5",
        "--api-price-in",
        "0.1",
        "--api-price-out",
        "0.1",
    )
    assert code == 1 and report["checks"]["cost_below_api"] is False


def test_unreachable_backend_is_inconclusive(monkeypatch, capsys):
    monkeypatch.setenv("LOCAL_DELEGATE_API_KEY", KEY)
    argv = ["--base-url", "http://127.0.0.1:9/v1", "--model", "m", "--ready-timeout", "0", "--json"]
    assert probe.main(argv) == 1
    assert json.loads(capsys.readouterr().out)["verdict"] == "inconclusive"


def test_rejects_non_http_url():
    assert probe.main(["--base-url", "file:///x", "--model", "m"]) == 2


def test_cost_formula():
    gpu, api = probe.costs_7d(
        1000,
        500,
        gpu_price_per_hour=0.5,
        hours_per_day=2,
        requests_per_day=100,
        api_price_in=1,
        api_price_out=2,
    )
    assert gpu == pytest.approx(7.0)
    assert api == pytest.approx(100 * 7 * 2000 / 1e6)


def test_proxy_of_environment_is_ignored(serve, monkeypatch):
    monkeypatch.setenv("HTTP_PROXY", "http://127.0.0.1:9")
    monkeypatch.setenv("http_proxy", "http://127.0.0.1:9")
    assert probe.wait_ready(serve(), KEY, 5.0) is not None


def test_a_redirect_to_another_host_does_not_carry_the_key():
    seen: list[str | None] = []

    class Target(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            seen.append(self.headers.get("Authorization"))
            raw = b'{"ok": true}'
            self.send_response(200)
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

    target = HTTPServer(("127.0.0.1", 0), Target)
    port_b = target.server_address[1]

    class Redirector(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            # `localhost` is a different host from `127.0.0.1` for the redirect check.
            self.send_response(302)
            self.send_header("Location", f"http://localhost:{port_b}/")
            self.send_header("Content-Length", "0")
            self.end_headers()

    redirector = HTTPServer(("127.0.0.1", 0), Redirector)
    threads = [
        threading.Thread(target=srv.serve_forever, daemon=True) for srv in (target, redirector)
    ]
    for thread in threads:
        thread.start()
    try:
        out = probe._request(f"http://127.0.0.1:{redirector.server_address[1]}/", KEY, None, 5)
    finally:
        for srv in (target, redirector):
            srv.shutdown()
            srv.server_close()
    assert out == {"ok": True}  # the redirect was followed...
    assert seen == [None]  # ...but the key did not travel
