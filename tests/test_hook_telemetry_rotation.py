"""Hook telemetry rotates by month like the usage log (REQ-068, REQ-069).

The writer (`hook_common.record`, stdlib only) appends to `<stem>-AAAAMM<suffix>` next to the
configured `LD_HOOK_TELEMETRY_LOG`; the readers open the old single file and only the months that
touch the interval asked for.
"""

from __future__ import annotations

import importlib.util
import json
import logging
from datetime import UTC, datetime
from pathlib import Path

import pytest

from local_delegate import checks, config
from local_delegate.web import metrics

_HOOK_COMMON = Path(config.__file__).parent / "resources" / "hooks" / "hook_common.py"


@pytest.fixture
def hook_common():
    spec = importlib.util.spec_from_file_location("hook_common_rotation", _HOOK_COMMON)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(autouse=True)
def _without_cache():
    metrics._FILE_CACHE.clear()
    yield
    metrics._FILE_CACHE.clear()


def _write(path: Path, when: datetime, **extra) -> None:
    line = json.dumps({"ts": when.isoformat(), "event": "PreToolUse", **extra})
    with path.open("a", encoding="utf-8") as stream:
        stream.write(line + "\n")


def _utc(year, month, day=15) -> datetime:
    return datetime(year, month, day, tzinfo=UTC)


def test_the_writer_appends_to_the_month_file_and_not_to_the_configured_name(
    hook_common, monkeypatch, tmp_path
):
    base = tmp_path / "telemetry.jsonl"
    monkeypatch.setenv("LD_HOOK_TELEMETRY_LOG", str(base))

    hook_common.record("PreToolUse", category="read")

    month = datetime.now(UTC).strftime("%Y%m")
    written = tmp_path / f"telemetry-{month}.jsonl"
    assert written.is_file()
    assert not base.exists()
    assert json.loads(written.read_text(encoding="utf-8"))["category"] == "read"


def test_the_writer_and_the_readers_agree_on_the_name(hook_common, tmp_path):
    for name in ("telemetry.jsonl", "hooks.log", "noext"):
        base = tmp_path / name
        for month in (1, 11, 12):
            written = hook_common.month_telemetry_path(str(base), _utc(2026, month))
            written.write_text("{}\n", encoding="utf-8")
            assert written in config.hook_telemetry_files(base)
            written.unlink()


def test_a_month_outside_the_interval_is_not_listed(tmp_path):
    base = tmp_path / "telemetry.jsonl"
    for month in (9, 10, 11):
        _write(tmp_path / f"telemetry-2026{month:02d}.jsonl", _utc(2026, month))
    _write(base, _utc(2026, 5))

    files = config.hook_telemetry_files(base, _utc(2026, 10, 1), _utc(2026, 10, 31))

    assert [f.name for f in files] == ["telemetry.jsonl", "telemetry-202610.jsonl"]
    everything = config.hook_telemetry_files(base)
    assert [f.name for f in everything] == [
        "telemetry.jsonl",
        "telemetry-202609.jsonl",
        "telemetry-202610.jsonl",
        "telemetry-202611.jsonl",
    ]


def test_a_foreign_file_is_not_taken_for_a_month(tmp_path):
    base = tmp_path / "telemetry.jsonl"
    for name in ("telemetry-abc.jsonl", "telemetry-202613.jsonl", "telemetry-2026.jsonl"):
        (tmp_path / name).write_text("{}\n", encoding="utf-8")
    assert config.hook_telemetry_files(base) == []
    assert config.hook_telemetry_files(None) == []


def test_the_month_that_is_not_opened_is_really_not_opened(tmp_path, monkeypatch):
    base = tmp_path / "telemetry.jsonl"
    _write(tmp_path / "telemetry-202601.jsonl", _utc(2026, 1))
    _write(tmp_path / "telemetry-202611.jsonl", _utc(2026, 11))
    monkeypatch.setattr(config, "HOOK_TELEMETRY_LOG", base)
    opened: list[str] = []
    real = metrics._read_file_cached
    monkeypatch.setattr(metrics, "_read_file_cached", lambda p: (opened.append(p.name), real(p))[1])

    rows = _hooks_rows(metrics, "2026-11-01", "2026-11-30")

    assert opened == ["telemetry-202611.jsonl"]
    assert len(rows) == 1


def _hooks_rows(module, from_, to):
    from fastapi.testclient import TestClient

    answer = TestClient(module.app).get("/api/hooks", params={"from": from_, "to": to})
    body = answer.json()
    return [None] * body["total"]


def test_the_panel_reads_the_old_file_and_the_months_without_counting_twice(tmp_path, monkeypatch):
    base = tmp_path / "telemetry.jsonl"
    _write(base, _utc(2026, 10, 20))
    _write(tmp_path / "telemetry-202611.jsonl", _utc(2026, 11, 2))
    _write(tmp_path / "telemetry-202611.jsonl", _utc(2026, 11, 3))
    monkeypatch.setattr(config, "HOOK_TELEMETRY_LOG", base)

    assert len(_hooks_rows(metrics, "2026-10-01", "2026-11-30")) == 3
    assert len(_hooks_rows(metrics, "2026-11-01", "2026-11-30")) == 2


def test_an_unreadable_month_is_skipped_with_a_warning(tmp_path, monkeypatch, caplog):
    base = tmp_path / "telemetry.jsonl"
    _write(tmp_path / "telemetry-202610.jsonl", _utc(2026, 10))
    _write(tmp_path / "telemetry-202611.jsonl", _utc(2026, 11))
    monkeypatch.setattr(config, "HOOK_TELEMETRY_LOG", base)
    broken = tmp_path / "telemetry-202610.jsonl"
    real_open = Path.open

    def fake_open(self, *args, **kwargs):
        if self == broken:
            raise PermissionError("denied")
        return real_open(self, *args, **kwargs)

    monkeypatch.setattr(Path, "open", fake_open)
    with caplog.at_level(logging.WARNING):
        rows = _hooks_rows(metrics, "2026-10-01", "2026-11-30")

    assert len(rows) == 1
    assert any("telemetry-202610" in r.getMessage() for r in caplog.records)


def test_doctor_sees_names_in_the_month_files_and_in_the_old_file(tmp_path):
    base = tmp_path / "telemetry.jsonl"
    now = _utc(2026, 11, 10)
    _write(base, _utc(2026, 11, 8), deprecated_names=["OLD_A"])
    _write(tmp_path / "telemetry-202611.jsonl", _utc(2026, 11, 9), deprecated_names=["OLD_B"])
    _write(tmp_path / "telemetry-202601.jsonl", _utc(2026, 1, 9), deprecated_names=["OLD_C"])

    found = checks.deprecated_names_in_hook_telemetry(base, now=now)

    assert found == {"OLD_A", "OLD_B"}


def test_measure_adoption_reads_both(tmp_path, monkeypatch):

    scripts = Path(config.__file__).resolve().parents[2] / "scripts"
    monkeypatch.syspath_prepend(str(scripts))
    import measure_adoption

    base = tmp_path / "telemetry.jsonl"
    _write(base, _utc(2026, 10, 20))
    _write(tmp_path / "telemetry-202611.jsonl", _utc(2026, 11, 2))
    _write(tmp_path / "telemetry-202601.jsonl", _utc(2026, 1, 2))
    monkeypatch.setenv("LD_HOOK_TELEMETRY_LOG", str(base))

    names = [p.name for p in measure_adoption.hook_telemetry_files(None)]
    assert names == ["telemetry.jsonl", "telemetry-202601.jsonl", "telemetry-202611.jsonl"]
    names = [p.name for p in measure_adoption.hook_telemetry_files("2026-10-01T00:00:00+00:00")]
    assert names == ["telemetry.jsonl", "telemetry-202611.jsonl"]
