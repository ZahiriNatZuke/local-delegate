"""Backend por API de pago (SDD `puesta-al-dia-board-2026-11`, T15, REQ-029).

Un servidor simulado (`backend_mock`) hace de OpenRouter: 429 con `Retry-After`, 402, `usage.cost`.
Nada llama a un servicio real ni gasta. Cubre:

- 429: se reintenta respetando `Retry-After` (segundos o fecha HTTP) con tope; si pide más del
  tope no se espera;
- 402: un solo envío, texto de «sin saldo» y ni reintento ni respaldo a otro modelo;
- `usage.cost` llega a la fila del log como `backend_cost`;
- si el backend no es llama-swap no se sondea `/running` ni se manda el nombre de la máquina;
- `remote_panel_url` no inventa `:9393` para un host ajeno;
- las preferencias de proveedor de OpenRouter (retención cero) van en el cuerpo;
- el plazo de conexión de una API de pago.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from email.utils import format_datetime
from pathlib import Path

import backend_mock
import httpx2
import pytest

from local_delegate import concurrency, config, server
from local_delegate.web import metrics

OPENROUTER = "https://openrouter.ai/api/v1"
URL = f"{OPENROUTER}/chat/completions"
GOOD = {"choices": [{"message": {"content": "hola"}, "finish_reason": "stop"}]}


@pytest.fixture
def paid(monkeypatch):
    """Apunta el backend a OpenRouter y anota las esperas en vez de dormir."""
    monkeypatch.setattr(config, "BASE_URL", OPENROUTER)
    monkeypatch.setattr(config, "BACKEND_KIND_OVERRIDE", "auto")
    monkeypatch.setattr(config, "PROVIDER_PREFS_MODE", "default")
    waits: list[float] = []

    def fake_wait(seconds: float) -> bool:
        waits.append(seconds)
        return True

    monkeypatch.setattr(server, "_wait_cancellable", fake_wait)
    return waits


def _limited(retry_after: str | None, status: int = 429) -> httpx2.Response:
    headers = {"Retry-After": retry_after} if retry_after is not None else {}
    return httpx2.Response(status, json={"error": {"message": "slow down"}}, headers=headers)


def _ok(cost: float | None = None) -> httpx2.Response:
    body = dict(GOOD)
    if cost is not None:
        body["usage"] = {"prompt_tokens": 10, "completion_tokens": 5, "cost": cost}
    return httpx2.Response(200, json=body)


def _events() -> list[dict]:
    return [
        json.loads(line)
        for path in sorted(Path(config.LOG_DIR).glob("usage*.jsonl"))
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


# --- 429 ---------------------------------------------------------------------------------------


@backend_mock.mock
def test_429_with_retry_after_seconds_is_retried(paid):
    route = backend_mock.post(URL).mock(side_effect=[_limited("3"), _ok()])
    result = server._post_chat("m", {"model": "m"})
    assert result.ok and route.call_count == 2
    assert paid == [3.0]


@backend_mock.mock
def test_429_with_retry_after_http_date(paid):
    when = format_datetime(datetime.now(UTC) + timedelta(seconds=8), usegmt=True)
    route = backend_mock.post(URL).mock(side_effect=[_limited(when), _ok()])
    assert server._post_chat("m", {"model": "m"}).ok
    assert route.call_count == 2
    assert len(paid) == 1 and 5.0 <= paid[0] <= 8.5


@backend_mock.mock
def test_429_without_retry_after_waits_a_short_backoff(paid):
    route = backend_mock.post(URL).mock(side_effect=[_limited(None), _ok()])
    assert server._post_chat("m", {"model": "m"}).ok
    assert route.call_count == 2 and paid == [1.0]


@backend_mock.mock
def test_429_asking_more_than_the_cap_is_not_waited(paid):
    route = backend_mock.post(URL).mock(return_value=_limited("600"))
    result = server._post_chat("m", {"model": "m"})
    assert not result.ok and result.error == "http_429"
    assert route.call_count == 1 and paid == []
    assert "600" in result.text  # the error says how long the backend asked for


@backend_mock.mock
def test_429_that_never_clears_stops_after_the_retries(paid):
    route = backend_mock.post(URL).mock(return_value=_limited("1"))
    result = server._post_chat("m", {"model": "m"})
    assert not result.ok and result.error == "http_429"
    assert route.call_count == config.RATE_LIMIT_RETRIES + 1
    assert paid == [1.0] * config.RATE_LIMIT_RETRIES


@pytest.mark.parametrize("value", ["abc", "", "   ", "nan", "inf", "Mon, 99 Foo 2000"])
def test_unreadable_retry_after_is_none(value):
    assert server._retry_after_seconds(value) is None


def test_retry_after_in_the_past_is_zero():
    past = format_datetime(datetime.now(UTC) - timedelta(seconds=30), usegmt=True)
    assert server._retry_after_seconds(past) == 0.0
    assert server._retry_after_seconds("-5") == 0.0


# --- 402 ---------------------------------------------------------------------------------------


@backend_mock.mock
def test_402_is_one_call_with_a_clear_text(paid):
    route = backend_mock.post(URL).mock(
        return_value=httpx2.Response(402, json={"error": {"message": "Insufficient credits"}})
    )
    result = server._post_chat("m", {"model": "m"})
    assert not result.ok and result.error == "http_402"
    assert route.call_count == 1 and paid == []
    assert "Sin saldo" in result.text and "openrouter.ai" in result.text


@backend_mock.mock
def test_402_through_a_tool_does_not_fall_back_to_another_model(paid):
    route = backend_mock.post(URL).mock(return_value=httpx2.Response(402, text="no credits"))
    out = server.local_summarize(text="Un texto corto para resumir.")
    assert "Sin saldo" in out
    assert route.call_count == 1  # no second model, no retry
    event = _events()[-1]
    assert event["ok"] is False and event["error"] == "http_402"
    assert "model_requested" not in event or event["model"] == event["model_requested"]


# --- usage.cost --------------------------------------------------------------------------------


@backend_mock.mock
def test_usage_cost_is_read(paid):
    backend_mock.post(URL).mock(return_value=_ok(0.00042))
    result = server._post_chat("m", {"model": "m"})
    assert result.ok and result.cost == pytest.approx(0.00042)
    assert result.tokens_in == 10 and result.tokens_out == 5


@pytest.mark.parametrize("cost", [None, True, "0.1", -1, float("nan")])
def test_odd_cost_is_ignored(cost):
    assert server._usage_cost({"cost": cost}) is None
    assert server._usage_cost(None) is None


@backend_mock.mock
def test_usage_cost_reaches_the_log_row(paid):
    backend_mock.post(URL).mock(return_value=_ok(0.00042))
    server.local_summarize(text="Un texto corto para resumir.")
    event = _events()[-1]
    assert event["ok"] is True
    assert event["backend_cost"] == pytest.approx(0.00042)


@backend_mock.mock
def test_no_cost_means_no_field(paid):
    backend_mock.post(URL).mock(return_value=_ok())
    server.local_summarize(text="Un texto corto para resumir.")
    assert "backend_cost" not in _events()[-1]


# --- Lo que no es llama-swap ---------------------------------------------------------------


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        ("http://127.0.0.1:9292/v1", True),
        ("http://localhost:9292/v1", True),
        ("http://test-backend/v1", True),  # a name without a dot: the LAN or a host alias
        ("http://192.168.1.20:9292/v1", True),
        ("http://100.101.102.103:9292/v1", True),  # Tailscale
        ("https://pc.tail1234.ts.net/v1", True),
        ("http://pc.local:9292/v1", True),
        ("https://openrouter.ai/api/v1", False),
        ("https://api.scaleway.ai/v1", False),
        ("http://8.8.8.8/v1", False),
    ],
)
def test_backend_kind_by_host(url, expected, monkeypatch):
    monkeypatch.setattr(config, "BACKEND_KIND_OVERRIDE", "auto")
    assert config.backend_is_llamaswap(url) is expected


def test_backend_kind_can_be_forced(monkeypatch):
    monkeypatch.setattr(config, "BASE_URL", "https://llm.example.com/v1")
    monkeypatch.setattr(config, "BACKEND_KIND_OVERRIDE", "auto")
    assert config.backend_is_llamaswap() is False
    monkeypatch.setattr(config, "BACKEND_KIND_OVERRIDE", "llama-swap")
    assert config.backend_is_llamaswap() is True
    monkeypatch.setattr(config, "BASE_URL", "http://127.0.0.1:9292/v1")
    monkeypatch.setattr(config, "BACKEND_KIND_OVERRIDE", "other")
    assert config.backend_is_llamaswap() is False


@backend_mock.mock
def test_a_paid_backend_is_never_probed_for_running(paid):
    """Ninguna ruta GET está mockeada: cualquier sondeo habría fallado con «petición no mockeada»."""
    assert server._running_photo() is None
    assert server._llamaswap_running() is None
    assert concurrency._query_running(OPENROUTER.removesuffix("/v1")) is None
    assert metrics._running() == ([], False)
    assert server._llamaswap_state("m") is None


@backend_mock.mock
def test_llamaswap_is_still_probed(monkeypatch):
    monkeypatch.setattr(config, "BASE_URL", "http://127.0.0.1:9292/v1")
    monkeypatch.setattr(config, "BACKEND_KIND_OVERRIDE", "auto")
    route = backend_mock.get("http://127.0.0.1:9292/running").mock(
        return_value=httpx2.Response(200, json={"running": [{"model": "m", "state": "ready"}]})
    )
    assert server._running_photo() == {"m": "ready"}
    assert route.call_count == 1


def test_paid_backend_gets_the_key_but_not_the_machine_name(monkeypatch):
    monkeypatch.setattr(config, "BASE_URL", OPENROUTER)
    monkeypatch.setattr(config, "BACKEND_KIND_OVERRIDE", "auto")
    monkeypatch.setattr(config, "API_KEY", "sk-test-not-real")
    headers = config.backend_headers()
    assert headers == {"Authorization": "Bearer sk-test-not-real"}
    assert config.HOST_HEADER not in headers
    monkeypatch.setattr(config, "BASE_URL", "http://127.0.0.1:9292/v1")
    assert config.HOST_HEADER in config.backend_headers()


@backend_mock.mock
def test_the_chat_post_carries_the_key_to_the_configured_backend_only(paid, monkeypatch):
    monkeypatch.setattr(config, "API_KEY", "sk-test-not-real")
    route = backend_mock.post(URL).mock(return_value=_ok())
    server._post_chat("m", {"model": "m"})
    request = route.calls[0].request
    assert request.url.host == "openrouter.ai"
    assert request.headers["authorization"] == "Bearer sk-test-not-real"
    assert config.HOST_HEADER.lower() not in request.headers


# --- remote_panel_url ----------------------------------------------------------------------


def test_remote_panel_url_is_not_invented_for_a_paid_host(monkeypatch):
    monkeypatch.setattr(config, "BACKEND_ORIGIN_OVERRIDE", "auto")
    monkeypatch.setattr(config, "BACKEND_KIND_OVERRIDE", "auto")
    assert config.remote_panel_url(OPENROUTER) == ""
    assert ":9393" not in config.remote_panel_url("https://api.scaleway.ai/v1")


def test_remote_panel_url_still_works_for_a_remote_llamaswap(monkeypatch):
    monkeypatch.setattr(config, "BACKEND_ORIGIN_OVERRIDE", "auto")
    monkeypatch.setattr(config, "BACKEND_KIND_OVERRIDE", "auto")
    monkeypatch.setattr(config, "WEB_PORT", 9393)
    assert config.remote_panel_url("http://100.64.1.2:9292/v1") == "http://100.64.1.2:9393/"


# --- Retención cero ------------------------------------------------------------------------


@backend_mock.mock
def test_openrouter_body_carries_zero_retention(paid):
    route = backend_mock.post(URL).mock(return_value=_ok())
    payload = {"model": "m"}
    server._post_chat("m", payload)
    body = json.loads(route.calls[0].request.content)
    assert body["provider"] == {"zdr": True, "data_collection": "deny", "require_parameters": True}
    assert "provider" not in payload  # the caller's dict is not mutated


@backend_mock.mock
def test_a_provider_set_by_the_caller_wins(paid):
    route = backend_mock.post(URL).mock(return_value=_ok())
    server._post_chat("m", {"model": "m", "provider": {"order": ["x"]}})
    assert json.loads(route.calls[0].request.content)["provider"] == {"order": ["x"]}


@backend_mock.mock
def test_zero_retention_can_be_turned_off(paid, monkeypatch):
    monkeypatch.setattr(config, "PROVIDER_PREFS_MODE", "off")
    route = backend_mock.post(URL).mock(return_value=_ok())
    server._post_chat("m", {"model": "m"})
    assert "provider" not in json.loads(route.calls[0].request.content)


@backend_mock.mock
def test_other_backends_get_no_provider_block(monkeypatch):
    monkeypatch.setattr(config, "BASE_URL", "http://127.0.0.1:9292/v1")
    route = backend_mock.post("http://127.0.0.1:9292/v1/chat/completions").mock(return_value=_ok())
    server._post_chat("m", {"model": "m"})
    assert "provider" not in json.loads(route.calls[0].request.content)


# --- Plazos del cliente --------------------------------------------------------------------


def test_connect_timeout_is_longer_for_a_paid_api(monkeypatch):
    monkeypatch.setattr(config, "BACKEND_KIND_OVERRIDE", "auto")
    monkeypatch.setattr(config, "BASE_URL", "http://127.0.0.1:9292/v1")
    assert server._connect_timeout_s() == config.DELEGATION_CONNECT_TIMEOUT
    monkeypatch.setattr(config, "BASE_URL", OPENROUTER)
    assert server._connect_timeout_s() == config.PAID_CONNECT_TIMEOUT
    assert config.PAID_CONNECT_TIMEOUT > config.DELEGATION_CONNECT_TIMEOUT
