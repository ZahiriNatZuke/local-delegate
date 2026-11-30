"""scripts/measure_mergeable.py (REQ-097): overlap of identical calls in a usage log."""

from __future__ import annotations

import json
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import measure_mergeable as mc

T0 = datetime(2026, 11, 1, 12, 0, 0, tzinfo=UTC)


def row(end_s: float, latency_ms: int, tool="summarize", path="/x/a.md", **extra) -> dict:
    return {
        "ts": (T0 + timedelta(seconds=end_s)).isoformat(),
        "tool": tool,
        "path": path,
        "chars_in": 100,
        "latency_ms": latency_ms,
        "ok": True,
        **extra,
    }


def test_overlapping_identical_calls_make_one_group():
    r = mc.measure([row(10, 8000), row(11, 8000)])  # 2-10 and 3-11
    assert r["overlap_groups"] == 1
    assert r["extra_calls_mergeable"] == 1
    assert r["by_tool"]["summarize"]["extra_calls"] == 1


def test_one_after_other_identical_calls_do_not_overlap():
    r = mc.measure([row(10, 5000), row(30, 5000)])
    assert r["overlap_groups"] == 0 and r["groups_with_repeats"] == 1


def test_different_input_or_tool_does_not_match():
    r = mc.measure([row(10, 8000), row(11, 8000, path="/x/b.md"), row(11, 8000, tool="extract")])
    assert r["overlap_groups"] == 0


def test_chain_of_three_is_one_group_with_two_extra():
    r = mc.measure([row(10, 8000), row(12, 8000), row(14, 8000)])
    assert r["overlap_groups"] == 1 and r["extra_calls_mergeable"] == 2


def test_test_window_rows_failed_rows_and_bad_rows_do_not_count():
    r = mc.measure(
        [
            row(10, 8000),
            row(11, 8000, test_window="w1"),
            row(11, 8000, ok=False),
            {"tool": "summarize", "ts": "nope", "latency_ms": 5},
        ]
    )
    assert r["overlap_groups"] == 0
    assert r["skipped"] == {"tests": 1, "no_interval": 1, "failed": 1}


def test_fingerprint_hides_the_arguments():
    assert "a.md" not in mc.fingerprint(row(1, 1))


def test_main_reads_log_dir_without_changing_it_and_writes_report(tmp_path, capsys):
    log = tmp_path / "usage-202611.jsonl"
    rows = [row(10, 8000), row(11, 8000)]
    log.write_text("\n".join(json.dumps(r) for r in rows) + "\nnot json\n", encoding="utf-8")
    before = log.read_bytes()
    report = tmp_path / "out" / "r.md"
    report.parent.mkdir()
    assert mc.main(["--log-dir", str(tmp_path), "--report", str(report), "--json"]) == 0
    assert log.read_bytes() == before
    assert json.loads(capsys.readouterr().out)["overlap_groups"] == 1
    assert "Rachas solapadas: 1" in report.read_text(encoding="utf-8")
