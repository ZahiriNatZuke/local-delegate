"""REQ-054: every new row of the usage log carries the version of the package that wrote it.

The P-4 cut of 2026-12-14 keeps only the rows older than 0.57.0 (`scripts/measure_cooldown.py`);
a row without `version` is older and counts. The usage log goes to the test's directory.
"""

from __future__ import annotations

import json

from local_delegate import server


def _rows(tmp_path):
    rows = []
    for file in sorted(tmp_path.glob("usage*.jsonl")):
        rows += [json.loads(line) for line in file.read_text(encoding="utf-8").splitlines()]
    return rows


def test_a_new_row_carries_the_package_version(tmp_path, monkeypatch):
    monkeypatch.setattr(server, "_get_version", lambda: "9.8.7")
    server._log_event(
        tool="local_summarize",
        model="m",
        source="text",
        chars_in=10,
        chars_out=5,
        latency_ms=3,
        ok=True,
    )
    [row] = _rows(tmp_path)
    assert row["version"] == "9.8.7"


def test_the_version_follows_the_running_package(tmp_path, monkeypatch):
    """Control: a mutant that writes a fixed string would give the same value for both versions."""
    for version in ("0.56.0", "0.57.0"):
        monkeypatch.setattr(server, "_get_version", lambda v=version: v)
        server._log_event(
            tool="local_extract",
            model="m",
            source="text",
            chars_in=1,
            chars_out=1,
            latency_ms=1,
            ok=True,
        )
    assert [row["version"] for row in _rows(tmp_path)] == ["0.56.0", "0.57.0"]
