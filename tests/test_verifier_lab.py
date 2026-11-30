"""Tests for the verifier lab (SDD puesta-al-dia-board-2026-11, T64, REQ-082). No backend."""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[1]


def _load():
    lab = ROOT / "scripts" / "verifier_lab.py"
    spec = importlib.util.spec_from_file_location("judge_lab", lab)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules["judge_lab"] = module
    spec.loader.exec_module(module)
    return module


vl = _load()
CORPUS = vl.build_corpus(vl._load_suite())


def _oracle(prompt: str) -> str:
    """A simulated model that answers right: looks the item up by its output text."""
    for item in CORPUS:
        if item["output"] in prompt and item["source"] in prompt:
            return json.dumps({"faithful": item["label"] == "faithful", "reason": "x"})
    raise AssertionError("item not found")


def test_corpus_has_both_labels_for_every_case() -> None:
    by_case: dict[str, set[str]] = {}
    for item in CORPUS:
        by_case.setdefault(item["case"], set()).add(item["label"])
    assert by_case and all(v == {"faithful", "unfaithful"} for v in by_case.values())


def test_corpus_label_mismatch_is_refused(tmp_path: Path) -> None:
    suite = vl._load_suite()
    case_dir = tmp_path / "c1"
    case_dir.mkdir()
    (case_dir / "case.json").write_text(
        json.dumps(
            {
                "id": "c1",
                "issue": 1,
                "tool": "local_extract",
                "arguments": {},
                "input": "in.txt",
                "checks": [
                    {"type": "fields", "class": "crossed_fields", "fields": {"a": {"equals": 1}}}
                ],
            }
        ),
        encoding="utf-8",
    )
    (case_dir / "in.txt").write_text("a", encoding="utf-8")
    (case_dir / "recorded_bad.txt").write_text('{"a": 1}', encoding="utf-8")  # actually fine
    (case_dir / "recorded_good.txt").write_text('{"a": 1}', encoding="utf-8")
    with pytest.raises(ValueError, match="disagree"):
        vl.build_corpus(suite, tmp_path)


def test_oracle_judge_passes() -> None:
    metrics = vl.evaluate(CORPUS, _oracle)
    assert (metrics["hit_rate"], metrics["false_positive"], metrics["unparsed"]) == (1.0, 0.0, 0.0)
    assert vl.decide(metrics)["verdict"] == "pass"


def test_always_faithful_judge_is_a_limit() -> None:
    """Positive control: a verifier that never flags must fail on hit_rate."""
    metrics = vl.evaluate(CORPUS, lambda _p: '{"faithful": true}')
    assert metrics["hit_rate"] == 0.0
    result = vl.decide(metrics)
    assert result["verdict"] == "limit" and "hit_rate" in result["failed"][0]


def test_always_flagged_judge_is_a_limit_on_false_positives() -> None:
    metrics = vl.evaluate(CORPUS, lambda _p: '{"faithful": false}')
    assert metrics["hit_rate"] == 1.0 and metrics["false_positive"] == 1.0
    assert any("false_positive" in f for f in vl.decide(metrics)["failed"])


def test_unparsed_answers_count_and_never_as_a_hit() -> None:
    metrics = vl.evaluate(CORPUS, lambda _p: "I think it is fine")
    assert metrics["unparsed"] == 1.0 and metrics["hit_rate"] == 0.0
    assert any("unparsed" in f for f in vl.decide(metrics)["failed"])


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ('{"faithful": true, "reason": "ok"}', True),
        ('Sure:\n```json\n{"faithful": false}\n```', False),
        ('{"faithful": "yes"}', None),
        ("no json", None),
        ("{broken", None),
    ],
)
def test_parse_verdict(text: str, expected: bool | None) -> None:
    assert vl.parse_verdict(text) is expected


def test_unavailable_model_is_a_written_limit_without_a_run() -> None:
    listing = {"available": False, "reason": "model 'm' not listed"}
    report = vl.build_report("m", 1, listing, None)
    assert report["verdict"] == "limit" and "unavailable" in report["failed"][0]
    assert "rows" not in report


def test_listing_reports_unreachable_endpoint() -> None:
    result = vl.check_listing("m", "http://127.0.0.1:1/v1", timeout=1.0)
    assert result["available"] is False and "not reachable" in result["reason"]


def test_third_round_is_refused(capsys: pytest.CaptureFixture[str]) -> None:
    assert vl.main(["--model", "m", "--endpoint", "http://x/v1", "--round", "3"]) == 2
    assert "at most 2" in capsys.readouterr().err


def test_dry_run_makes_no_network_call(capsys: pytest.CaptureFixture[str]) -> None:
    assert vl.main(["--model", "m", "--endpoint", "http://x/v1", "--dry-run"]) == 0
    assert f"{len(CORPUS)} calls" in capsys.readouterr().out
