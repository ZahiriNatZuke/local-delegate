"""panel-redesign-astro, REQ-011 and REQ-017: the chart series of `/api/stats`."""

from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from local_delegate import config
from local_delegate.web import metrics

RANGE = "from=2026-03-01T00:00:00%2B00:00&to=2026-03-31T23:59:59%2B00:00"
PROJECT = "0123456789abcdef"


def _row(ts: str, **fields) -> dict:
    return {
        "ts": ts,
        "tool": "local_summarize",
        "model": "model-a",
        "source": "path",
        "chars_in": 4000,
        "chars_out": 400,
        "latency_ms": 100,
        "ok": True,
        **fields,
    }


def _write(rows: list[dict]) -> None:
    text = "".join(json.dumps(r) + "\n" for r in rows)
    (config.LOG_DIR / "usage-202603.jsonl").write_text(text, encoding="utf-8")


def _stats(query: str = "") -> dict:
    response = TestClient(metrics.app).get(f"/api/stats?{RANGE}{query}")
    assert response.status_code == 200
    return response.json()


def _check_sums(data: dict) -> None:
    series = data["series"]
    for name in ("by_day", "by_tool"):
        assert sum(x["net"] for x in series[name]) == data["tokens_context_net"], name
        assert sum(x["calls"] for x in series[name]) == data["total"]["calls"], name
    for name in ("by_model", "by_source"):
        assert sum(x["calls"] for x in series[name]) == data["total"]["calls"], name


def test_the_series_cover_more_rows_than_the_events_endpoint():
    count = metrics.MAX_EVENTS + 100
    rows = [
        _row(
            f"2026-03-{1 + i % 20:02d}T12:00:00+00:00",
            tool=("local_summarize", "local_extract")[i % 2],
            model=("model-a", "model-b", "model-c")[i % 3],
            source=("path", "inline")[i % 2],
            latency_ms=100 + (i % 2) * 100,
            ok=i % 7 != 0,
        )
        for i in range(count)
    ]
    _write(rows)
    data = _stats()
    _check_sums(data)
    series = data["series"]
    assert data["total"]["calls"] == count
    assert [d["day"] for d in series["by_day"]] == [f"2026-03-{d:02d}" for d in range(1, 21)]
    assert {s["source"] for s in series["by_source"]} == {"path", "inline"}
    assert series["latency_avg_ms"] == round(sum(r["latency_ms"] for r in rows) / count)
    assert data["tokens_context_net"] > 0


@pytest.mark.parametrize(
    ("offset", "day"),
    [
        ("", "2026-03-10"),
        ("-180", "2026-03-09"),
        ("840", "2026-03-10"),
        ("-840", "2026-03-09"),
        ("841", "2026-03-10"),
        ("-841", "2026-03-10"),
        ("abc", "2026-03-10"),
        ("-180.5", "2026-03-10"),
        ("9" * 5000, "2026-03-10"),
    ],
    ids=["absent", "-180", "840", "-840", "841", "-841", "text", "decimal", "huge"],
)
def test_the_day_is_the_local_one(offset, day):
    _write([_row("2026-03-10T02:00:00+00:00")])
    query = f"&tz_offset_min={offset}" if offset else ""
    assert [d["day"] for d in _stats(query)["series"]["by_day"]] == [day]


def test_an_offset_east_of_utc_moves_to_the_next_day():
    _write([_row("2026-03-10T23:00:00+00:00")])
    assert _stats("&tz_offset_min=120")["series"]["by_day"][0]["day"] == "2026-03-11"


def test_the_project_and_test_filters_apply_to_the_series():
    _write(
        [
            _row("2026-03-02T10:00:00+00:00", caller_project=PROJECT, tool="local_extract"),
            _row("2026-03-03T10:00:00+00:00"),
            _row("2026-03-04T10:00:00+00:00", client="mcp", tool="local_classify"),
        ]
    )
    default = _stats()
    with_tests = _stats("&include_tests=1")
    one_project = _stats(f"&project={PROJECT}")
    for data in (default, with_tests, one_project):
        _check_sums(data)
    assert [d["day"] for d in default["series"]["by_day"]] == ["2026-03-02", "2026-03-03"]
    assert len(with_tests["series"]["by_day"]) == 3
    assert [t["tool"] for t in one_project["series"]["by_tool"]] == ["local_extract"]


def test_an_empty_range_has_empty_series():
    assert _stats()["series"] == {
        "by_day": [],
        "by_tool": [],
        "by_model": [],
        "by_source": [],
        "latency_avg_ms": None,
    }
