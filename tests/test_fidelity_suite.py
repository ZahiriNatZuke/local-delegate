"""Tests for the fidelity suite (SDD puesta-al-dia-board-2026-11, T1, REQ-005).

Each case has a recorded "bad" response (must fail with the expected class) and a "good" one (must
pass): checkers that cannot tell them apart would not be controls.
"""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[1]


def _load():
    spec = importlib.util.spec_from_file_location(
        "fidelity_suite", ROOT / "scripts" / "fidelity_suite.py"
    )
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules["fidelity_suite"] = module
    spec.loader.exec_module(module)
    return module


fb = _load()
CASES = fb.load_cases()
EXPECTED_ISSUES = {586, 593, 733, 735, 736, 738, 739}


def test_there_is_a_case_for_every_issue() -> None:
    assert {c["issue"] for c in CASES} == EXPECTED_ISSUES


def test_every_class_has_a_case() -> None:
    covered = {chk["class"] for c in CASES for chk in c["checks"]}
    assert covered == set(fb.CLASSES)


@pytest.mark.parametrize("case", CASES, ids=lambda c: c["id"])
def test_bad_recording_fails_with_the_declared_class(case) -> None:
    result = fb.score_case(case, (case["dir"] / "recorded_bad.txt").read_text(encoding="utf-8"))
    assert result["failed"], result
    assert set(result["failed_classes"]) == {c["class"] for c in case["checks"]}


@pytest.mark.parametrize("case", CASES, ids=lambda c: c["id"])
def test_good_recording_passes(case) -> None:
    result = fb.score_case(case, (case["dir"] / "recorded_good.txt").read_text(encoding="utf-8"))
    assert not result["failed"], result["violations"]


def test_fixtures_are_synthetic_and_small() -> None:
    for path in (ROOT / "tests" / "fixtures" / "fidelity").rglob("*"):
        if path.is_file():
            assert path.stat().st_size < 4000, path


def test_ambiguity_warning_is_accepted_for_the_ambiguity_case() -> None:
    case = next(c for c in CASES if c["id"] == "n736_two_repos")
    wrong_but_warned = json.dumps(
        {
            "huggingface_repo": "orgA/Model",
            "gguf_file": "Model-Q3.gguf",
            "_local_delegate": {"ambiguous_keys": {"huggingface_repo": {"value": "orgA/Model"}}},
        }
    )
    result = fb.score_case(case, wrong_but_warned)
    assert not result["failed"], result["violations"]  # the warning names the wrong field
    assert result["output"] == wrong_but_warned  # the raw output is kept for the report
    other = wrong_but_warned.replace('{"huggingface_repo": {"value"', '{"gguf_file": {"value"')
    assert fb.score_case(case, other)["failed"]  # a warning on ANOTHER field excuses nothing


def test_a_warning_that_names_another_field_excuses_nothing() -> None:
    """T86, H1: a warning on key «x» used to excuse every wrong field of the case."""
    case = next(c for c in CASES if c["id"] == "n736_two_repos")
    wrong = json.dumps(
        {
            "huggingface_repo": "orgA/Model",
            "gguf_file": "Model-Q3.gguf",
            "_local_delegate": {
                "ambiguous_keys": {"x": {"value": "1"}},
                "warning": "something else",
            },
        }
    )
    assert fb.score_case(case, wrong)["failed"]


def test_offline_report_counts_per_tool_and_class(tmp_path) -> None:
    out = tmp_path / "before.json"
    assert fb.main(["--offline", "--out", str(out)]) == 0
    report = json.loads(out.read_text(encoding="utf-8"))
    assert report["mode"] == "offline"
    assert report["summary"]["cases"] == len(CASES)
    assert report["summary"]["failed"] == len(CASES)
    assert set(report["summary"]["by_tool"]) == {
        "local_extract",
        "local_summarize",
        "local_lint_summary",
    }
    assert set(report["summary"]["by_class"]) == set(fb.CLASSES)


def test_offline_with_good_recordings_reports_zero_failures() -> None:
    results = fb.run_offline(CASES, recorded="recorded_good.txt")
    assert fb.summarize(results)["failed"] == 0


def test_receipt_line_is_not_judged_as_the_model_text() -> None:
    """T42, REQ-005, #733: the program's receipt names «Claude»; it is not an invented name."""
    case = next(c for c in CASES if c["id"] == "n733_focus_terms")
    good = (case["dir"] / "recorded_good.txt").read_text(encoding="utf-8").strip()
    receipt = "(leído server-side: 280 chars ≈ 140 tokens de Claude que no entraron a tu contexto)"
    result = fb.score_case(case, f"{good}\n\n{receipt}\n[local-delegate warning: Claude x]")
    assert not result["failed"], result["violations"]
