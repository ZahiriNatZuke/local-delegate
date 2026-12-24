"""El plazo de la sonda del hook según el origen del backend (T19, REQ-033).

Un servidor simulado en loopback con un retardo fijo: con el backend sano a 250 ms el hook no se
calla, y con uno más lento solo lo espera quien tiene plazo mayor. Nada sale a la red.
"""

from __future__ import annotations

import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from local_delegate import checks
from local_delegate.resources.hooks import hook_common


@pytest.fixture
def slow_backend():
    """Arranca un servidor que contesta `/v1/models` tras `delay` segundos. Devuelve `start(delay)`."""
    servers: list[ThreadingHTTPServer] = []

    def start(delay: float) -> str:
        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                time.sleep(delay)
                body = b'{"data": []}'
                try:
                    self.send_response(200)
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                except OSError:
                    pass  # el cliente ya se fue por el plazo: es lo que el test provoca

            def log_message(self, *_args):
                pass

        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        servers.append(server)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        return f"http://127.0.0.1:{server.server_address[1]}/v1"

    yield start
    for server in servers:
        server.shutdown()
        server.server_close()


@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    for name in (
        "LOCAL_DELEGATE_BACKEND_KIND",
        "LOCAL_DELEGATE_BACKEND_ORIGIN",
        "LOCAL_DELEGATE_PROBE_TIMEOUT_S",
    ):
        monkeypatch.delenv(name, raising=False)


def _available(tmp_path, url: str) -> bool:
    return hook_common.backend_available(ttl_s=0, marker=tmp_path / "health.json")


def test_local_backend_has_the_short_deadline(monkeypatch):
    monkeypatch.setenv("LOCAL_DELEGATE_BASE_URL", "http://127.0.0.1:9292/v1")
    assert hook_common.probe_timeout_s() == hook_common.PROBE_TIMEOUT_LOCAL_S == 0.3


@pytest.mark.parametrize(
    "url",
    [
        "http://localhost:9292/v1",
        "http://192.168.1.20:9292/v1",
        "http://100.64.0.5:9292/v1",
        "http://mypc.tail1234.ts.net:9292/v1",
        "http://gpu-box:9292/v1",
    ],
)
def test_own_network_hosts_are_local(url):
    assert hook_common.probe_timeout_s(url) == hook_common.PROBE_TIMEOUT_LOCAL_S


def test_public_host_is_a_paid_api_with_the_longest_deadline():
    url = "https://openrouter.ai/api/v1"
    assert hook_common.probe_timeout_s(url) == hook_common.PROBE_TIMEOUT_PAID_S


def test_tunnel_declared_remote_gets_the_remote_deadline(monkeypatch):
    monkeypatch.setenv("LOCAL_DELEGATE_BACKEND_ORIGIN", "remote")
    assert hook_common.probe_timeout_s("http://127.0.0.1:9292/v1") == (
        hook_common.PROBE_TIMEOUT_REMOTE_S
    )


def test_declared_paid_kind_wins_over_a_local_looking_host(monkeypatch):
    monkeypatch.setenv("LOCAL_DELEGATE_BACKEND_KIND", "other")
    assert hook_common.probe_timeout_s("http://127.0.0.1:9292/v1") == (
        hook_common.PROBE_TIMEOUT_PAID_S
    )


def test_remote_deadlines_are_longer_than_the_local_one():
    assert hook_common.PROBE_TIMEOUT_LOCAL_S < hook_common.PROBE_TIMEOUT_REMOTE_S
    assert hook_common.PROBE_TIMEOUT_REMOTE_S <= hook_common.PROBE_TIMEOUT_PAID_S


def test_healthy_backend_at_250ms_is_available_for_a_remote_origin(
    slow_backend, tmp_path, monkeypatch
):
    url = slow_backend(0.25)
    monkeypatch.setenv("LOCAL_DELEGATE_BASE_URL", url)
    monkeypatch.setenv("LOCAL_DELEGATE_BACKEND_ORIGIN", "remote")

    assert _available(tmp_path, url) is True


def test_backend_slower_than_the_local_deadline_is_only_waited_for_by_a_remote_origin(
    slow_backend, tmp_path, monkeypatch
):
    url = slow_backend(0.8)
    monkeypatch.setenv("LOCAL_DELEGATE_BASE_URL", url)

    assert _available(tmp_path, url) is False  # local: 0,3 s, el servidor tarda 0,8 s

    monkeypatch.setenv("LOCAL_DELEGATE_BACKEND_ORIGIN", "remote")
    assert _available(tmp_path, url) is True  # remoto: 1,5 s


def test_explicit_timeout_still_wins(slow_backend, tmp_path, monkeypatch):
    url = slow_backend(0.25)
    monkeypatch.setenv("LOCAL_DELEGATE_BASE_URL", url)
    monkeypatch.setenv("LOCAL_DELEGATE_BACKEND_ORIGIN", "remote")

    assert (
        hook_common.backend_available(ttl_s=0, timeout_s=0.05, marker=tmp_path / "m.json") is False
    )


# --- scripts/measure_hook_latency.py: listo para correr, sin gastar ---------------------------------
def _script():
    import importlib.util
    from pathlib import Path

    path = Path(__file__).resolve().parents[1] / "scripts" / "measure_hook_latency.py"
    spec = importlib.util.spec_from_file_location("measure_hook_latency", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_latency_script_summarizes_and_recommends_a_deadline_with_margin():
    script = _script()
    times = iter([0.1, 0.2, 0.3, 0.4, 1.0])

    def clock(_url, _key, _timeout):
        return next(times), "ok"

    result = script.summarize_probe("https://x.example/v1", "", 5, 5.0, clock=clock)

    assert result["failures"] == 0
    assert result["median_s"] == 0.3
    assert result["p95_s"] == 1.0
    assert result["recommended_timeout_s"] == 1.5


def test_latency_script_counts_failures_apart(slow_backend, capsys):
    script = _script()
    url = slow_backend(0.05)

    assert script.main(["--probe-url", url, "--samples", "3", "--json"]) == 0
    assert '"failures": 0' in capsys.readouterr().out
    assert (
        script.main(["--probe-url", "http://127.0.0.1:1/v1", "--samples", "1", "--timeout", "0.5"])
        == 1
    )


# --- LOCAL_DELEGATE_PROBE_TIMEOUT_S (REQ-006) ------------------------------------------------------
@pytest.mark.parametrize(
    ("raw", "expected"), [("0.8", 0.8), (" 2 ", 2.0), ("0.1", 0.1), ("10", 10)]
)
def test_a_valid_override_wins_over_every_origin(raw, expected, monkeypatch):
    monkeypatch.setenv("LOCAL_DELEGATE_PROBE_TIMEOUT_S", raw)
    assert hook_common.probe_timeout_s("http://127.0.0.1:9292/v1") == expected
    assert hook_common.probe_timeout_s("https://openrouter.ai/api/v1") == expected


@pytest.mark.parametrize("raw", ["", "abc", "1s", "0", "0.05", "10.5", "-1", "nan", "inf", "1e9"])
def test_an_invalid_override_keeps_the_default(raw, monkeypatch):
    monkeypatch.setenv("LOCAL_DELEGATE_PROBE_TIMEOUT_S", raw)
    assert hook_common.probe_timeout_s("http://127.0.0.1:9292/v1") == 0.3


def test_the_override_lets_the_hook_wait_for_a_slow_local_backend(
    slow_backend, tmp_path, monkeypatch
):
    url = slow_backend(0.8)
    monkeypatch.setenv("LOCAL_DELEGATE_BASE_URL", url)
    monkeypatch.setenv("LOCAL_DELEGATE_PROBE_TIMEOUT_S", "3")
    assert _available(tmp_path, url) is True


def _config_warnings(tmp_path, environ, settings_env=None):
    claude = tmp_path / ".claude"
    claude.mkdir(exist_ok=True)
    (claude / "settings.json").write_text(json.dumps({"env": settings_env or {}}))
    context = checks.Context(home=tmp_path, environ=environ, bridge_token=lambda: "token")
    return checks._probe_config_warnings(context)


def test_doctor_reports_an_invalid_override_from_the_shell_and_from_settings(tmp_path):
    name = "LOCAL_DELEGATE_PROBE_TIMEOUT_S"
    assert _config_warnings(tmp_path, {name: "2"}, {name: "0.5"}).status == checks.OK
    shell = _config_warnings(tmp_path, {name: "30s"})
    assert shell.status == checks.WARN and f"{name}=30s" in shell.detail
    settings = _config_warnings(tmp_path, {}, {name: "99"})
    assert settings.status == checks.WARN and f"{name}=99" in settings.detail
    assert "settings.json" in settings.detail
