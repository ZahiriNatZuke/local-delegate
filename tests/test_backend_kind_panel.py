"""El panel y `local_status` según el tipo de backend (SDD `puesta-al-dia-board-2026-11`, T17, REQ-032).

Con llama-swap (local) se enseñan VRAM, residencia y estadísticas de llama-swap; con una API de pago
(OpenRouter simulado) no se pide nada a llama-swap y se enseña el gasto real (`backend_cost`) o, si
falta, el precio de `cloud-prices.json`. Un servidor simulado hace de backend: nada sale a la red.
"""

from __future__ import annotations

import json
import re
from datetime import UTC, datetime, timedelta
from pathlib import Path

import backend_mock
import httpx2
import pytest
from fastapi.testclient import TestClient

from local_delegate import config, i18n, pricing, server, valuation
from local_delegate.web import metrics, sysinfo

LOCAL = "http://localhost:9292/v1"
PAID = "https://openrouter.ai/api/v1"
MODELS = {"data": [{"id": "vendor/model-a"}]}


@pytest.fixture
def env(tmp_path, monkeypatch):
    logs = tmp_path / "logs"
    logs.mkdir()
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setattr(config, "LOG_DIR", logs)
    monkeypatch.setattr(config, "USAGE_LOG", logs / "usage.jsonl")
    monkeypatch.setattr(config, "LOG_ROTATION_ENABLED", True)
    monkeypatch.setattr(config, "COST_FALLBACK", "")
    monkeypatch.setattr(config, "BACKEND_KIND_OVERRIDE", "auto")
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: home))
    monkeypatch.setattr(sysinfo, "vram_stats", lambda: {"used_mb": 1, "total_mb": 2, "pct": 50})
    monkeypatch.setattr(sysinfo, "interesting_processes", lambda: [{"name": "llama-server"}])
    monkeypatch.setattr(server, "_vram_info", lambda: "VRAM-MARK 1 / 2 GiB")
    metrics._FILE_CACHE.clear()
    yield logs
    metrics._FILE_CACHE.clear()


def _row(n: int, **extra) -> dict:
    ts = datetime.now(UTC).replace(microsecond=0) - timedelta(minutes=n)
    row = {
        "ts": ts.isoformat(timespec="seconds"),
        "tool": "local_summarize",
        "source": "path",
        "path": f"C:/docs/n-{n}.md",
        "chars_in": 9000,
        "chars_out": 100,
        "ok": True,
        "tokens_in": 1000,
        "tokens_out": 100,
        "client": "claude-code",
        "tool_use_id": f"toolu_{n:04d}",
        "model": "vendor/model-a",
    }
    row.update(extra)
    return row


def _write(logs: Path, rows: list[dict]) -> None:
    month = datetime.now(UTC).strftime("%Y%m")
    (logs / f"usage-{month}.jsonl").write_text(
        "".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8"
    )


def _prices(monkeypatch, models: dict) -> None:
    table = {"consulted": "2026-11-30", "source": "test", "models": models}
    real = pricing._read_table
    monkeypatch.setattr(
        pricing, "_read_table", lambda name: table if name == "cloud-prices.json" else real(name)
    )
    pricing.load_cloud_prices.cache_clear()


@pytest.fixture(autouse=True)
def _clean_prices():
    yield
    pricing.load_cloud_prices.cache_clear()


def _client() -> TestClient:
    return TestClient(metrics.app)


def _stats() -> dict:
    return _client().get("/api/stats?from=2000-01-01&to=2999-01-01&include_tests=1").json()


# --- tipo de backend ---------------------------------------------------------------------------


def test_backend_kind_follows_the_backend(monkeypatch, env):
    monkeypatch.setattr(config, "BASE_URL", LOCAL)
    assert server.backend_kind() == "llama-swap"
    monkeypatch.setattr(config, "BASE_URL", PAID)
    assert server.backend_kind() == "paid"
    monkeypatch.setattr(config, "BACKEND_KIND_OVERRIDE", "llama-swap")
    assert server.backend_kind() == "llama-swap"


# --- /api/stats: gasto -------------------------------------------------------------------------


def test_stats_local_has_no_spend_block(monkeypatch, env):
    monkeypatch.setattr(config, "BASE_URL", LOCAL)
    _write(env, [_row(1, backend_cost=0.5)])
    data = _stats()
    assert data["backend_kind"] == "llama-swap"
    assert data["backend_spend"] is None


def test_stats_paid_reports_real_cost_and_table_price(monkeypatch, env):
    monkeypatch.setattr(config, "BASE_URL", PAID)
    _prices(monkeypatch, {"vendor/model-a": {"input": 2.0, "output": 10.0}})
    _write(
        env,
        [
            _row(1, backend_cost=0.0123),  # coste real: manda aunque haya precio de tabla
            _row(2),  # sin coste: 1000*2/1e6 + 100*10/1e6 = 0.003
            _row(3, model="vendor/other"),  # sin coste ni precio
        ],
    )
    data = _stats()
    spend = data["backend_spend"]
    assert data["backend_kind"] == "paid"
    assert spend["reported"] == pytest.approx(0.0123)
    assert spend["estimated"] == pytest.approx(0.003)
    assert spend["total"] == pytest.approx(0.0153)
    assert (spend["n_reported"], spend["n_estimated"]) == (1, 1)
    assert spend["unpriced"] == {"n": 1, "ids": ["vendor/other"]}
    by = {g["model"]: g for g in spend["by_model"]}
    assert by["vendor/model-a"]["calls"] == 2
    assert by["vendor/other"]["cost"] == 0
    assert spend["prices"]["models"] == {"vendor/model-a": {"input": 2.0, "output": 10.0}}
    assert spend["prices"]["consulted"] == "2026-11-30"


def test_spend_does_not_make_up_a_price(monkeypatch, env):
    """Sin `usage.cost` y sin precio de tabla no hay cifra: la llamada va a «sin precio»."""
    _prices(monkeypatch, {})
    block = valuation.backend_spend_block([_row(1), _row(2, program_only=True)])
    assert block["total"] == 0
    assert block["events"] == 0
    assert block["unpriced"]["n"] == 1  # el `program_only` no llamó al backend


def test_spend_ignores_garbage_costs(monkeypatch, env):
    _prices(monkeypatch, {"vendor/model-a": {"input": 1.0, "output": 1.0}})
    rows = [_row(1, backend_cost="x"), _row(2, backend_cost=-1), _row(3, backend_cost=True)]
    block = valuation.backend_spend_block(rows)
    assert block["n_reported"] == 0
    assert block["n_estimated"] == 3


def test_shipped_cloud_prices_table_loads():
    assert isinstance(pricing.load_cloud_prices()["models"], dict)
    assert pricing.cloud_price("no/such-model") is None


# --- /api/status, /api/backend, /api/system, /api/backend/stats -------------------------------


@backend_mock.mock
def test_status_and_backend_carry_the_kind(monkeypatch, env):
    monkeypatch.setattr(config, "BASE_URL", PAID)
    backend_mock.get(f"{PAID}/models").mock(return_value=httpx2.Response(200, json=MODELS))
    running = backend_mock.get("https://openrouter.ai/api/running").mock(
        return_value=httpx2.Response(200, json={"running": []})
    )
    c = _client()
    assert c.get("/api/status").json()["backend"]["kind"] == "paid"
    assert c.get("/api/backend").json()["backend_kind"] == "paid"
    assert running.call_count == 0


@backend_mock.mock
def test_paid_backend_never_asks_llamaswap_stats(monkeypatch, env):
    """Ni `/api/metrics/stats` ni `/running`: no existen en una API de pago y llevarían la clave."""
    monkeypatch.setattr(config, "BASE_URL", PAID)
    metrics_route = backend_mock.get("https://openrouter.ai/api/metrics/stats").mock(
        return_value=httpx2.Response(200, json={})
    )
    out = _client().get("/api/backend/stats").json()
    assert out == {"available": False, "backend_kind": "paid", "stats": None}
    assert metrics_route.call_count == 0


@backend_mock.mock
def test_local_backend_still_asks_llamaswap_stats(monkeypatch, env):
    monkeypatch.setattr(config, "BASE_URL", LOCAL)
    backend_mock.get("http://localhost:9292/api/metrics/stats").mock(
        return_value=httpx2.Response(200, json={"total_requests": 3})
    )
    out = _client().get("/api/backend/stats").json()
    assert out["available"] is True
    assert out["stats"]["total_requests"] == 3


def test_system_hides_vram_and_processes_for_paid(monkeypatch, env):
    monkeypatch.setattr(config, "BASE_URL", LOCAL)
    local = _client().get("/api/system").json()
    assert local["vram"]
    assert local["processes"]
    assert local["backend_kind"] == "llama-swap"
    monkeypatch.setattr(config, "BASE_URL", PAID)
    paid = _client().get("/api/system").json()
    assert paid["vram"] is None
    assert paid["processes"] == []
    assert paid["backend_kind"] == "paid"


# --- local_status ------------------------------------------------------------------------------


def _status(monkeypatch, base: str):
    monkeypatch.setattr(config, "BASE_URL", base)
    backend_mock.get(f"{base}/models").mock(return_value=httpx2.Response(200, json=MODELS))
    running = backend_mock.get(f"{base.removesuffix('/v1')}/running").mock(
        return_value=httpx2.Response(200, json={"running": []})
    )
    return server.local_status(), running


@backend_mock.mock
def test_local_status_local_keeps_vram_and_has_no_spend(monkeypatch, env):
    _write(env, [_row(1, backend_cost=0.5)])
    text, running = _status(monkeypatch, LOCAL)
    assert "VRAM-MARK" in text
    assert running.call_count == 1
    assert "gasto del backend" not in text
    assert "backend spend" not in text


@backend_mock.mock
def test_local_status_paid_shows_spend_and_no_vram(monkeypatch, env):
    _prices(monkeypatch, {"vendor/model-a": {"input": 2.0, "output": 10.0}})
    _write(env, [_row(1, backend_cost=0.0123), _row(2), _row(3, model="vendor/other")])
    text, running = _status(monkeypatch, PAID)
    assert "VRAM-MARK" not in text
    assert running.call_count == 0
    assert i18n.t("mcp.status.kind.paid") in text
    assert i18n.t("mcp.status.spend", total="0.0153", reported=1, estimated=1) in text
    assert "vendor/other" in text


# --- la vista del panel ------------------------------------------------------------------------


def test_panel_has_spend_card_and_every_key_in_both_languages():
    page = metrics.render_index()
    assert 'id="spendCard"' in page
    assert 'id="dlgSpend"' in page
    assert 'id="bstatsSub"' in page
    keys = set(re.findall(r"T\('(spend\.[a-z_.]+)'", page))
    keys |= set(re.findall(r'data-i18n(?:-title|-aria)?="(spend\.[a-z_.]+)"', page))
    keys.add("backend.kind_paid")
    assert len(keys) > 10
    for lang in i18n.LANGUAGES:
        cat = i18n.catalog(lang)
        missing = {k for k in keys if f"panel.{k}" not in cat}
        assert not missing, (lang, missing)
