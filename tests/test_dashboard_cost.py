"""Coste, cuota e imágenes en `/api/stats` y en el JS del panel (coste-api-y-cuota, T6).

Lo que sirve el backend se prueba con `TestClient`; las funciones puras del panel (`costText`,
`quotaText`, `imagesText`) se **ejecutan con node** sobre esa misma respuesta, como las demás
del panel. El HOME es sintético en todos los tests: el panel no puede leer `~/.claude` (REQ-073) y
un test que lo comprueba necesita un `~/.claude` que pueda leer si estuviera mal.
"""

from __future__ import annotations

import builtins
import contextlib
import inspect
import io
import json
import os
import socket
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from local_delegate import attribution, cost, pricing, quota, recompute, server
from local_delegate import config as cfg
from local_delegate.web import metrics

FROZEN_PRICES = Path(__file__).parent / "fixtures" / "frozen_prices.json"
CATALOG = Path(__file__).resolve().parents[1] / "src" / "local_delegate" / "resources" / "i18n"
#: REQ-045: wording that would sell an estimate as money or quota saved.
FORBIDDEN_PHRASES = (
    "ahorraste $",
    "ahorro en dólares",
    "dinero ahorrado",
    "tokens de tu cuota",
    "ahorro de cuota",
    "cuota que no gastaste",
)


@pytest.fixture(autouse=True)
def _frozen_prices(request, monkeypatch):
    """Las cifras de estos tests salen de una copia congelada, no del `prices.json` del paquete.

    Así una actualización de la tabla (que es dato, no código) no rompe tests que fijan importes.
    """
    real = pricing._read_table

    def read(name):
        if name == "prices.json" and request.node.name not in ():
            return json.loads(FROZEN_PRICES.read_text(encoding="utf-8"))
        return real(name)

    monkeypatch.setattr(pricing, "_read_table", read)
    pricing.load_prices.cache_clear()
    yield
    monkeypatch.undo()
    pricing.load_prices.cache_clear()


@pytest.fixture
def env(tmp_path, monkeypatch):
    """LOG_DIR y HOME sintéticos, respaldo declarado, caché del lector limpia."""
    logs = tmp_path / "logs"
    logs.mkdir()
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setattr(cfg, "LOG_DIR", logs)
    monkeypatch.setattr(cfg, "USAGE_LOG", logs / "usage.jsonl")
    monkeypatch.setattr(cfg, "COST_FALLBACK", "")
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: home))
    metrics._FILE_CACHE.clear()
    yield logs, home
    metrics._FILE_CACHE.clear()


def _now() -> datetime:
    return datetime.now(UTC).replace(microsecond=0)


def _line(ts: datetime, n: int = 0, **extra) -> dict:
    row = {
        "ts": ts.isoformat(timespec="seconds"),
        "tool": "local_summarize",
        "source": "path",
        "path": f"C:/docs/notas-{n}.md",
        "chars_in": 3_000_000,
        "chars_out": 0,
        "ok": True,
        "tokens_in": 9000,
        "tokens_out": 100,
        "client": "claude-code",
        "tool_use_id": f"toolu_{n:04d}",
    }
    row.update(extra)
    return row


IMAGE = {
    "tool": "local_describe_image",
    "source": "path",
    "chars_in": 250000,
    "chars_out": 800,
    "ok": True,
    "tokens_in": 1200,
    "tokens_out": 200,
    "client": "claude-code",
}


def _write_log(logs: Path, rows: list[dict]) -> None:
    by_month: dict[str, list[dict]] = {}
    for f in rows:
        by_month.setdefault(f["ts"][:7].replace("-", ""), []).append(f)
    for month, month_rows in by_month.items():
        with (logs / f"usage-{month}.jsonl").open("a", encoding="utf-8") as stream:
            for f in month_rows:
                stream.write(json.dumps(f, ensure_ascii=False) + "\n")
    metrics._FILE_CACHE.clear()


def _stats(since: datetime | None = None, until: datetime | None = None, **kw) -> dict:
    client = TestClient(metrics.app, **kw)
    if since is None:
        return client.get("/api/stats").json()
    qs = f"from={since.isoformat()}&to={until.isoformat()}".replace("+", "%2B")
    return client.get("/api/stats?" + qs).json()


def _point(end: datetime, c: float, source: str = "statusline", hours: int = 4) -> dict:
    return {
        "source": source,
        "type": "five_hour",
        "start": (end - timedelta(hours=hours)).isoformat(),
        "end": end.isoformat(),
        "delta_pct": 40 if source == "statusline" else 100,
        "delta_usd": round(c * 0.4, 2),
        "C": c,
        "marks": [quota.MARK_OTHER_SURFACES],
        "unpriced_requests": None,
    }


def _aggregates(logs: Path, points: list[dict]) -> None:
    recompute.write_aggregates(
        logs,
        {
            "version": 1,
            "generated": _now().isoformat(),
            "cleanup_days": 30,
            "check": None,
            "n_by_month": {},
            "points": points,
            "discards": {"five_hour": {}, "seven_day": {}},
            "resets": {"five_hour": None, "seven_day": None},
            "sources": {"transcripts": True, "statusline": True},
        },
    )


# --- node: las funciones puras del panel --------------------------------------------------------


# --- La barra y el relleno (REQ-007) -------------------------------------------------------------


def test_the_race_is_closed_by_the_backfill(env, tmp_path):
    """Escenario de la spec: la línea tiene nota del hook pero no el modelo (`caller_src: hook`).
    Primero cuenta como `pendiente`, valorada con el respaldo; tras el relleno, `por relleno`."""
    logs, _home = env
    ts = _now() - timedelta(hours=1)
    _write_log(logs, [_line(ts, caller_src="hook", caller_kind="subagent")])

    bar = _stats()["cost"]["bar"]
    assert bar["pending"] == 1
    assert bar["backfilled"] == 0

    attribution.write_backfill(
        logs,
        f"{ts:%Y%m}",
        {
            "toolu_0000": {
                "caller_model": "claude-opus-5-5",
                "caller_kind": "subagent",
                "caller_effort": "high",
                "n": 40,
                "expiries": 0,
                "match": "exact",
            }
        },
    )
    c = _stats()["cost"]
    assert c["bar"]["backfilled"] == 1
    assert c["bar"]["pending"] == 0
    assert c["n_origin"]["backfill"] == 1
    # 3 000 000 × 100 // 200 = 1 500 000 tokens: $7,50 y $19,50 con N = 40.
    assert c["figure"] == {"low_bound": 7.5, "estimate": 19.5}


def test_api_stats_carries_cost_quota_and_images(env):
    logs, _home = env
    now = _now()
    image = {**IMAGE, "ts": (now - timedelta(minutes=5)).isoformat(timespec="seconds")}
    _write_log(logs, [_line(now - timedelta(minutes=10)), image])
    j = _stats()
    assert j.get("cost") is not None
    assert j.get("images") == {"n": 1, "bytes": 250000, "chars_returned": 800}
    assert j.get("quota", {}).get("five_hour", {}).get("status") == "uncalibrated"
    assert set(j.get("density_table", {}).get("families", {})) == {"new", "previous"}
    # Las claves de siempre siguen ahí: las nuevas son aditivas.
    assert j["total"]["calls"] == 2


# --- La cuota (REQ-054, REQ-058, REQ-060, REQ-061) -----------------------------------------------


def test_the_quota_does_not_depend_on_the_range(env):
    """Tres puntos del statusline que calibran; delegaciones de hace 3 h; el panel mira el mes
    pasado. El % sale de las últimas 5 h, no del rango."""
    logs, _home = env
    now = _now()
    _aggregates(
        logs,
        [_point(now - timedelta(days=d), c) for d, c in ((20, 150.0), (10, 160.0), (2, 170.0))],
    )
    _write_log(logs, [_line(now - timedelta(hours=3))])

    j = _stats(now - timedelta(days=60), now - timedelta(days=35))
    assert j["cost"]["reason"] == "sin delegaciones en el periodo"  # el rango está vacío
    c = j["quota"]
    assert c["five_hour"]["status"] == "calibrated"
    assert (c["five_hour"].get("a_pct") or 0) > 0, c["five_hour"].get("pct_reason")
    # 1 500 000 tokens × $5/MTok = $7,50 de cota baja; mediana(C) = 160 → 4,7 %.
    assert c["five_hour"]["a_pct"] == 4.7
    assert c["five_hour"]["b_pct"] == round(7.5 * (1 + 40 * 0.2 / 5) / 160 * 100, 1)
    assert c["seven_day"]["status"] == "uncalibrated"


def test_a_malformed_point_is_dropped_without_bringing_the_response_down(env):
    """REQ-061 sobre `cost-aggregates.json` editado a mano: los puntos rotos se saltan y cuentan
    como `linea_corrupta` (en su tipo, o en los dos si el tipo no se lee), y los buenos calibran."""
    logs, _home = env
    now = _now()
    good_ones = [
        _point(now - timedelta(days=d), c) for d, c in ((20, 150.0), (10, 160.0), (2, 170.0))
    ]
    without_c = _point(now - timedelta(days=3), 155.0)
    del without_c["C"]
    c_text = {**_point(now - timedelta(days=4), 155.0), "C": "abc"}
    odd_type = {**_point(now - timedelta(days=5), 155.0), "type": "one_month"}
    _aggregates(logs, [*good_ones, without_c, c_text, odd_type, "no soy un punto"])

    r = TestClient(metrics.app, raise_server_exceptions=False).get("/api/stats")
    assert r.status_code == 200
    q = r.json()["quota"]
    assert q["five_hour"]["status"] == "calibrated"
    assert q["five_hour"]["points"] == 3
    assert q["five_hour"]["discards"]["corrupt_line"] == 4
    assert q["seven_day"]["discards"]["corrupt_line"] == 2


# --- Lo que el panel no hace (REQ-012, REQ-073) --------------------------------------------------


def test_the_dashboard_does_not_read_claude(env, monkeypatch):
    """`/api/stats` y `/api/events` con un `~/.claude` sintético con transcripts y registro: ni una
    apertura de fichero cuelga de él."""
    logs, home = env
    claude = home / ".claude"
    (claude / "projects" / "C--proyecto").mkdir(parents=True)
    (claude / "projects" / "C--proyecto" / "session.jsonl").write_text("{}\n", encoding="utf-8")
    (claude / "cuota-statusline.jsonl").write_text("{}\n", encoding="utf-8")
    (claude / "settings.json").write_text('{"cleanupPeriodDays": 90}', encoding="utf-8")
    _write_log(logs, [_line(_now() - timedelta(hours=1), caller_src="hook")])

    reads: list[str] = []
    root = str(claude.resolve()).lower()

    def _write_note(path) -> None:
        try:
            s = str(Path(os.fspath(path)).resolve()).lower()
        except TypeError:
            return  # un descriptor de fichero
        if s.startswith(root):
            reads.append(s)

    open_, io_open = builtins.open, io.open
    path_open, read_text, read_bytes = Path.open, Path.read_text, Path.read_bytes

    def _open(f, *a, **k):
        _write_note(f)
        return open_(f, *a, **k)

    def _io_open(f, *a, **k):
        _write_note(f)
        return io_open(f, *a, **k)

    def _path_open(self, *a, **k):
        _write_note(self)
        return path_open(self, *a, **k)

    def _read_text(self, *a, **k):
        _write_note(self)
        return read_text(self, *a, **k)

    def _read_bytes(self, *a, **k):
        _write_note(self)
        return read_bytes(self, *a, **k)

    monkeypatch.setattr(builtins, "open", _open)
    monkeypatch.setattr(io, "open", _io_open)
    monkeypatch.setattr(Path, "open", _path_open)
    monkeypatch.setattr(Path, "read_text", _read_text)
    monkeypatch.setattr(Path, "read_bytes", _read_bytes)

    # Control positivo: el espía ve una lectura bajo `~/.claude` cuando la hay (la misma lectura
    # pasa por varias capas: `read_text` → `open` → `io.open`, de ahí el conjunto).
    (claude / "settings.json").read_text(encoding="utf-8")
    assert set(reads) == {str((claude / "settings.json").resolve()).lower()}, (
        "el espía no ve las lecturas: el test no comprobaría nada"
    )
    reads.clear()

    client = TestClient(metrics.app)
    assert client.get("/api/stats").status_code == 200
    assert client.get("/api/events").status_code == 200
    assert reads == []


def test_api_stats_opens_no_sockets(env, monkeypatch):
    logs, _home = env
    _write_log(logs, [_line(_now() - timedelta(hours=1)), {**IMAGE, "ts": _now().isoformat()}])
    attempts: list[str] = []
    # El bucle de asyncio en Windows se conecta a sí mismo por loopback (`socketpair`): eso no es
    # salir a la red, y bloquearlo tumbaría el `TestClient` en vez de probar el panel.
    local = {"127.0.0.1", "::1", "localhost", None}

    def _record(name, original, host_of):
        def _fake(*a, **k):
            if host_of(a) in local:
                return original(*a, **k)
            attempts.append(name)
            raise OSError(f"red prohibida en el test: {name}")

        return _fake

    monkeypatch.setattr(
        socket, "getaddrinfo", _record("getaddrinfo", socket.getaddrinfo, lambda a: a[0])
    )
    monkeypatch.setattr(
        socket,
        "create_connection",
        _record("create_connection", socket.create_connection, lambda a: a[0][0]),
    )
    monkeypatch.setattr(
        socket.socket, "connect", _record("connect", socket.socket.connect, lambda a: a[1][0])
    )

    # Control positivo: los registradores ven un intento de verdad.
    # Esperado: 192.0.2.1 es TEST-NET y no responde. Aquí solo cuenta que el registrador
    # haya visto el intento, que es lo que comprueba el assert siguiente.
    with contextlib.suppress(OSError):
        socket.create_connection(("192.0.2.1", 80), timeout=0.01)
    assert attempts == ["create_connection"]
    attempts.clear()

    r = TestClient(metrics.app).get("/api/stats")
    assert r.status_code == 200
    assert r.json()["cost"]["figure"] is not None  # guarda: la tabla se cargó y se usó
    assert attempts == []


# --- What the old template tests also asked of the API -------------------------------------------


def test_an_old_point_expires_without_regenerating(env):
    """Three points that calibrate, one of them ended 61 days ago, and the file not regenerated:
    the validity is applied when the panel reads it."""
    logs, _home = env
    now = _now()
    _aggregates(
        logs,
        [_point(now - timedelta(days=d), c) for d, c in ((61, 150.0), (10, 160.0), (2, 170.0))],
    )
    window = _stats()["quota"]["five_hour"]
    assert window["status"] == "uncalibrated"
    assert "faltan 1 puntos" in window["reason"]


def test_warning_against_a_rejection(env):
    """REQ-058: calibrated with median(C) = 160 and a rejection still valid with C = 300."""
    logs, _home = env
    now = _now()
    points = [_point(now - timedelta(days=d), c) for d, c in ((20, 150.0), (10, 160.0), (2, 170.0))]
    _aggregates(logs, points)
    _write_log(logs, [_line(now - timedelta(hours=1))])
    quiet = _stats()["quota"]["five_hour"]
    assert quiet["status"] == "calibrated" and not quiet.get("warning")
    _aggregates(logs, [*points, _point(now - timedelta(days=5), 300.0, source="rejection")])
    metrics._FILE_CACHE.clear()
    warned = _stats()["quota"]["five_hour"]
    assert warned["status"] == "calibrated"
    assert "probable uso en otras superficies" in warned["warning"]


def test_empty_home(env):
    """A machine without data: no `~/.claude` and no `cost-aggregates.json`. The cost uses the
    fallback and the declared `N`, the quota says there is no data, and a corrupt file does not
    bring `/api/stats` down."""
    logs, home = env
    assert not (home / ".claude").exists()
    _write_log(logs, [_line(_now() - timedelta(hours=1))])

    j = _stats()
    bar = j["cost"]["bar"]
    assert bar["pending"] + bar["assumed"] == bar["valued"] == 1
    assert j["cost"]["n_origin"]["declared"] == 1
    assert j["cost"]["figure"] is not None
    assert j["quota"]["five_hour"]["reason"] == "no hay datos de calibración en esta máquina"
    assert j["quota"]["has_aggregates"] is False

    (logs / recompute.FILE_NAME).write_text("{ this is not JSON", encoding="utf-8")
    response = TestClient(metrics.app, raise_server_exceptions=False).get("/api/stats")
    assert response.status_code == 200
    assert response.json()["quota"]["five_hour"]["reason"] == (
        "no hay datos de calibración en esta máquina"
    )


def test_forbidden_phrases(env, tmp_path, monkeypatch):
    """REQ-045 on the page, `/api/stats`, the texts of the panel and the three messages to Claude
    (the tail note, the receipt of an output file and `approx_tokens`)."""
    logs, _home = env
    now = _now()
    _write_log(
        logs,
        [_line(now - timedelta(hours=1)), {**IMAGE, "ts": now.isoformat(timespec="seconds")}],
    )
    monkeypatch.setattr(cfg, "FEEDBACK_ENABLED", True)

    catalogs = {
        language: (CATALOG / language / "panel.json").read_text(encoding="utf-8")
        for language in ("es", "en")
    }
    tail_note = server._savings_feedback(
        4000,
        "chars",
        event=cost.in_flight_row(tool="local_summarize", source="path", path="a.md"),
    )
    image_tail_note = server._savings_feedback(
        250000,
        "image_bytes",
        event=cost.in_flight_row(
            tool="local_describe_image", source="path", path="a.png", input_unit="bytes"
        ),
    )
    receipt = server._write_target(
        tmp_path / "output.py",
        "x = 1\n",
        event=cost.in_flight_row(tool="local_boilerplate", source="inline"),
    )
    extract_source = inspect.getsource(server.local_extract)
    start = extract_source.index('meta["read_server_side"]')
    approx_tokens = extract_source[start : extract_source.index("}", start) + 1]
    assert "approx_tokens" in approx_tokens  # guard: the cut found the block
    assert "tokens de Claude" in tail_note and "tokens de Claude" in receipt

    surfaces = {
        "page": TestClient(metrics.app).get("/").text,
        "/api/stats": json.dumps(_stats(), ensure_ascii=False),
        "catalog es": catalogs["es"],
        "catalog en": catalogs["en"],
        "tail_note": tail_note,
        "image_tail_note": image_tail_note,
        "receipt": receipt,
        "approx_tokens": approx_tokens,
    }
    for name, said in surfaces.items():
        for phrase in FORBIDDEN_PHRASES:
            assert phrase not in said.lower(), f"«{phrase}» in {name}"
    # The label and the note of REQ-045 are there.
    spanish = json.loads(catalogs["es"])
    assert spanish["panel.cost.title"] == "Equivalente a precio de la API de Claude"
    assert "no es dinero que hayas ahorrado: tu suscripción es de tarifa plana" in (
        spanish["panel.cost.line.not_money"].lower()
    )
