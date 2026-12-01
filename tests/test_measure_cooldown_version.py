"""REQ-047, REQ-054: the P-4 cut keeps only rows written by a version lower than 0.57.0.

Rows without `version` are older than the field and count. Both writers (the usage log and the
cooldown event log) are the real code, not hand-made rows; only the version is then varied.
"""

from __future__ import annotations

import importlib.util
import json
import sys
import time
from pathlib import Path

import pytest

from local_delegate import config, cooldown, server

ROOT = Path(__file__).parents[1]


def _load():
    spec = importlib.util.spec_from_file_location(
        "measure_cooldown_version", ROOT / "scripts" / "measure_cooldown.py"
    )
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules["measure_cooldown_version"] = module
    spec.loader.exec_module(module)
    return module


measure_cooldown = _load()


@pytest.fixture
def log_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "LOG_DIR", tmp_path)
    return tmp_path


def _usage_rows(directory: Path) -> list[dict]:
    rows: list[dict] = []
    for file in sorted(directory.glob("usage*.jsonl")):
        rows += [json.loads(line) for line in file.read_text(encoding="utf-8").splitlines()]
    return rows


def _write_usage_row(version: str | None, monkeypatch, directory: Path) -> None:
    """One row from the real writer; `None` removes the field afterwards (a row from before)."""
    monkeypatch.setattr(server, "_get_version", lambda: version or "0.0.0")
    server._log_event(
        tool="local_summarize", model="m", source="text", chars_in=1, chars_out=1, latency_ms=1,
        ok=True,
    )  # fmt: skip
    if version is None:
        files = sorted(directory.glob("usage*.jsonl"))
        rows = _usage_rows(directory)
        rows[-1].pop("version")
        rows[-1].pop("v", None)
        files[-1].write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")


def _event(kind: str, version: str | None, at: float, model: str = "m") -> dict:
    entry = {"reentries": 1, "wait_s": 120.0}
    row = cooldown._event_row(at, model, kind, entry, {"class": "model"} if kind == "enter" else {})
    if version is None:
        row.pop("version")
    else:
        row["version"] = version
    return row


def test_both_real_loggers_put_the_version(log_dir, monkeypatch):
    _write_usage_row("0.56.0", monkeypatch, log_dir)
    [usage] = _usage_rows(log_dir)
    assert usage["version"] == "0.56.0"
    assert _event("enter", "0.56.0", time.time())["version"] == "0.56.0"
    # The row from the real writer has the field before the test touches it.
    assert "version" in cooldown._event_row(
        time.time(), "m", "enter", {"reentries": 1, "wait_s": 1}, {}
    )


def test_the_filter_drops_0_57_0_and_up_and_counts_older_and_missing_version(log_dir, monkeypatch):
    for version in ("0.56.0", None, "0.57.0", "0.58.1"):
        _write_usage_row(version, monkeypatch, log_dir)
    result = measure_cooldown.measure(None, until="2999-01-01")
    assert result["delegations"] == 2
    assert result["excluded_by_version"]["usage_rows"] == 2
    assert result["before_version"] == "0.57.0"


def test_without_the_filter_every_row_counts(log_dir, monkeypatch):
    for version in ("0.56.0", "0.57.0"):
        _write_usage_row(version, monkeypatch, log_dir)
    result = measure_cooldown.measure(None, until="2999-01-01", before_version=None)
    assert result["delegations"] == 2
    assert result["excluded_by_version"]["usage_rows"] == 0


def test_episodes_of_a_newer_version_do_not_count(log_dir):
    now = time.time()
    rows = [
        _event("enter", "0.56.0", now),
        _event("enter", None, now + 1, model="old"),
        _event("enter", "0.57.0", now + 2, model="new"),
    ]
    (log_dir / "cooldown-events.jsonl").write_text(
        "".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8"
    )
    result = measure_cooldown.measure(None, until="2999-01-01")
    assert result["episodes"] == 2
    assert result["excluded_by_version"]["episodes"] == 1


def test_a_new_row_without_version_raises_the_warning(log_dir, monkeypatch):
    _write_usage_row("0.56.0", monkeypatch, log_dir)
    time.sleep(1.1)  # `ts` has a one-second resolution
    _write_usage_row(None, monkeypatch, log_dir)
    result = measure_cooldown.measure(None, until="2999-01-01")
    assert result["missing_version_after_versioned"] == 1
    assert "1" in measure_cooldown.report(result)


def test_only_old_rows_without_version_raise_no_warning(log_dir, monkeypatch):
    _write_usage_row(None, monkeypatch, log_dir)
    assert (
        measure_cooldown.measure(None, until="2999-01-01")["missing_version_after_versioned"] == 0
    )


def test_the_measurement_is_partial_until_the_90_day_cut_has_data():
    partial = measure_cooldown._is_partial
    assert (
        partial("2026-12-14", today="2026-11-30") is True
    )  # the window reaches the cut, data does not
    assert partial(None, today="2026-12-13") is True
    assert partial(None, today="2026-12-14") is False
    assert partial("2026-12-01", today="2026-12-20") is True
    assert partial("2026-12-14", today="2026-12-20") is False
