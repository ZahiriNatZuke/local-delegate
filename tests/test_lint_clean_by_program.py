"""T42, REQ-002, #738: a run whose totals the program read, all clean, is answered without the model.

With `max_words=20` the model filled the budget over «Ran 15 tests: OK» with a line per module
(39 words, a warning). Backend faked (`_run_chat`), no network.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from local_delegate import config, i18n, server

FIXTURE = Path(__file__).parent / "fixtures" / "fidelity" / "n738_budget" / "input.txt"


@pytest.fixture
def calls(monkeypatch, tmp_path):
    seen: list[str] = []

    def run_chat(model, system, user, max_tokens, temperature, **_):
        seen.append(user)
        result = server.ChatResult(text="- relleno del modelo", ok=True, finish_reason="stop")
        return result, 0, None, [server.Attempt(model, True, None, None, 0)]

    monkeypatch.setattr(server, "_run_chat", run_chat)
    monkeypatch.setattr(config, "FEEDBACK_ENABLED", False)
    monkeypatch.setattr(config, "LOG_DIR", tmp_path)
    monkeypatch.setattr(config, "USAGE_LOG", tmp_path / "usage.jsonl")
    monkeypatch.setenv("LOCAL_DELEGATE_LANG", "es")
    i18n.reset()
    return seen


def test_all_ok_unittest_log_is_answered_by_program_without_the_model(calls) -> None:
    out = server.local_lint_summary(text=FIXTURE.read_text(encoding="utf-8"), max_words=20)
    assert calls == []  # mutant: remove the `is_clean_run` branch and the model is called
    assert "Ran 15 tests in 0.321s" in out
    assert "tests.test_alpha" in out
    assert "relleno del modelo" not in out
    assert i18n.t("mcp.lint.clean_by_program") in out


def test_log_with_a_failure_still_goes_to_the_model(calls) -> None:
    log = (
        FIXTURE.read_text(encoding="utf-8")
        .replace(
            "test_case_3 (tests.test_alpha.AlphaTest.test_case_3) ... ok",
            "test_case_3 (tests.test_alpha.AlphaTest.test_case_3) ... FAIL",
        )
        .replace("\nOK\n", "\nFAILED (failures=1)\n")
    )
    out = server.local_lint_summary(text=log, max_words=20)
    assert len(calls) == 1
    assert "relleno del modelo" in out


def test_warning_line_in_an_otherwise_ok_log_goes_to_the_model(calls) -> None:
    log = FIXTURE.read_text(encoding="utf-8").replace(
        "Ran 15 tests", "DeprecationWarning: x is old\nRan 15 tests"
    )
    server.local_lint_summary(text=log, max_words=20)
    assert len(calls) == 1


@pytest.mark.parametrize(
    "crash_line",
    [
        "Segmentation fault (core dumped)",
        "Killed",
        "Command timed out after 600 seconds",
        "npm ERR! code ELIFECYCLE",
        "AssertionError: 3 != 4",
    ],
)
def test_a_crash_word_in_an_otherwise_ok_log_goes_to_the_model(calls, crash_line) -> None:
    """T86, H3: these lines carried no word of the old list, so the log was called clean."""
    log = FIXTURE.read_text(encoding="utf-8").replace("Ran 15 tests", f"{crash_line}\nRan 15 tests")
    server.local_lint_summary(text=log, max_words=20)
    assert len(calls) == 1


@pytest.mark.parametrize("crash_line", ["Killed", "npm ERR! code 1", "Segmentation fault"])
def test_clean_verdict_also_rejects_a_crash_word(crash_line) -> None:
    """T86, H3: the two detectors share one list: a known clean line does not hide a crash."""
    from local_delegate import lint_patterns

    assert lint_patterns.clean_verdict("All checks passed!") == "All checks passed!"
    assert lint_patterns.clean_verdict(f"All checks passed!\n{crash_line}") is None
    assert lint_patterns.clean_verdict(f"42 passed in 3.21s\n{crash_line}") is None


def test_a_word_that_only_contains_killed_is_not_a_crash() -> None:
    from local_delegate import lint_patterns

    assert not lint_patterns.has_crash_word("skilled workers, Skilledness")
