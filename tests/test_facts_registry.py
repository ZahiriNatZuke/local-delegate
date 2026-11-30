"""#738 (REQ-001): the figures of a log come from one registry of readers (`facts`), not the model.

`local_lint_summary` over a `unittest -v` log wrote per-module counts the log does not carry and,
cut by `max_tokens`, lost the total it wrote last. Now the readers of `facts` (runner totals,
counts per file and code, tests per module) give the figures; with them the prompt asks for none,
the program's block opens the answer (it survives a `finish_reason=length`) and a wrong figure of
the model is marked in line. In the chunked map the program merges files and codes and the model
only describes the codes. The inputs are synthetic.
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import perf
import pytest

from local_delegate import config, facts, i18n, lint_patterns, runner_totals, server

ROOT = Path(__file__).resolve().parents[1]
FIDELITY = ROOT / "tests" / "fixtures" / "fidelity"

#: 15 modules, `tests.test_m00` … `tests.test_m14`, with 1 to 3 tests each; m03 has a FAIL, m07 an
#: ERROR and m11 a skip. Python 3.11+ form of the result lines.
MODULES = {f"tests.test_m{n:02d}": 1 + n % 3 for n in range(15)}
OUTCOMES = {("tests.test_m03", 0): "FAIL", ("tests.test_m07", 1): "ERROR"}
OUTCOMES[("tests.test_m11", 0)] = "skipped 'needs a GPU'"


def _unittest_log(green: bool) -> str:
    lines = []
    for module, count in MODULES.items():
        cls = module.rsplit(".", 1)[-1].title().replace("_", "")
        for index in range(count):
            outcome = "ok" if green else OUTCOMES.get((module, index), "ok")
            if green and outcome == "ok" and (module, index) == ("tests.test_m11", 0):
                outcome = "skipped 'needs a GPU'"
            name = f"test_case_{index}"
            lines.append(f"{name} ({module}.{cls}.{name}) ... {outcome}")
    total = sum(MODULES.values())
    lines += ["", "-" * 70, f"Ran {total} tests in 0.512s", ""]
    lines.append("OK (skipped=1)" if green else "FAILED (failures=1, errors=1, skipped=1)")
    return "\n".join(lines) + "\n"


GREEN = _unittest_log(green=True)
RED = _unittest_log(green=False)

#: What a model wrote over `RED`: its own per-module counts, two of them wrong.
INVENTED = (
    "Fallaron dos módulos.\n"
    "- test_m03: 4 pruebas, 1 fallo\n"
    "- test_m07: 3 pruebas\n"
    "- test_m00: 1 prueba\n"
)


class _Calls(list):
    answer = "- nota"
    finish_reason = "stop"


@pytest.fixture
def captured(monkeypatch, tmp_path) -> _Calls:
    calls = _Calls()

    def run_chat(model, system, user, max_tokens, temperature, **_):
        calls.append({"system": system, "user": user, "max_tokens": max_tokens})
        result = server.ChatResult(text=calls.answer, ok=True, finish_reason=calls.finish_reason)
        return result, 0, None, [server.Attempt(model, True, None, None, 0)]

    monkeypatch.setattr(server, "_run_chat", run_chat)
    monkeypatch.setattr(config, "FEEDBACK_ENABLED", False)
    monkeypatch.setattr(config, "LOG_DIR", tmp_path)
    monkeypatch.setattr(config, "USAGE_LOG", tmp_path / "usage.jsonl")
    monkeypatch.delenv("LOCAL_DELEGATE_DUMP_CHUNK_NOTES", raising=False)
    monkeypatch.setenv("LOCAL_DELEGATE_LANG", "es")
    monkeypatch.delenv("LOCAL_DELEGATE_OUTPUT_LANGUAGE", raising=False)
    i18n.reset()
    return calls


# --- the registry ------------------------------------------------------------------------------


def test_the_registry_has_one_reader_per_format_family():
    assert list(facts.READERS) == ["totals", "lint", "unittest"]


def test_a_registered_reader_runs_and_can_be_removed(monkeypatch):
    seen = []
    monkeypatch.setitem(facts.READERS, "probe", lambda log, found: seen.append(len(log)))
    facts.read("x\n")
    assert seen == [2]
    facts.register("probe", lambda log, found: found.formats.append("probe"))
    assert facts.read("x\n").formats == ["probe"]


@pytest.mark.parametrize(
    ("log", "formats"),
    [
        ("==== 1 failed, 3 passed in 0.12s ====\n", ["pytest"]),
        ("Tests:       1 failed, 2 skipped, 10 passed, 13 total\n", ["jest"]),
        (
            "test result: FAILED. 5 passed; 1 failed; 2 ignored; 0 measured; 0 filtered out\n",
            ["cargo"],
        ),
        ("--- FAIL: TestX (0.00s)\n", ["go"]),
        ("pkg/a.py:1:1: F401 unused\n", ["ruff/flake8"]),
        ("D101 Missing docstring\n --> src/a.py:3:7\n", ["ruff"]),
        ("src/x.ts(3,5): error TS2345: bad\n", ["tsc"]),
        (GREEN, ["unittest"]),
        ("Un texto sin cifras de ningún runner.\n", []),
    ],
)
def test_every_format_has_its_reader(log, formats):
    found = facts.read(log)
    assert found.formats == formats
    assert bool(found) == bool(formats)


# --- unittest: totals and modules ---------------------------------------------------------------


def test_the_unittest_totals_are_read():
    green, red = runner_totals.totals(GREEN), runner_totals.totals(RED)
    assert green.parts == ["Ran 30 tests in 0.512s: OK (skipped=1)"]
    assert green.counts == {"skips": 1}
    assert red.counts == {"failures": 2, "errors": 1, "skips": 1}
    assert red.formats == ["unittest"]


def test_the_15_modules_are_counted_by_the_program():
    per_module = facts.read(RED).per_module
    assert list(per_module) == list(MODULES)
    assert {m: c["tests"] for m, c in per_module.items()} == MODULES
    assert per_module["tests.test_m03"] == {"tests": 1, "failed": 1}
    assert per_module["tests.test_m07"] == {"tests": 2, "errors": 1}
    assert per_module["tests.test_m11"] == {"tests": 3, "skipped": 1}
    assert sum(c["tests"] for c in facts.read(GREEN).per_module.values()) == 30


def test_the_older_and_the_docstring_forms_are_read():
    log = (
        "test_a (pkg.mod.Case) ... ok\n"
        "test_b (pkg.mod.Case)\n"
        "Docstring of test_b. ... FAIL\n"
        "test_c (pkg.other.Case.test_c) ... expected failure\n"
    )
    assert facts.unittest_modules(log) == {
        "pkg.mod": {"tests": 2, "failed": 1},
        "pkg.other": {"tests": 1},
    }


def test_a_status_line_far_from_ran_is_not_read():
    log = "Ran 3 tests in 0.1s\nuno\ndos\ntres\nOK\n"
    assert not runner_totals.totals(log)
    assert runner_totals.totals("Ran 3 tests in 0.1s\n\n\nOK\n").parts == [
        "Ran 3 tests in 0.1s: OK"
    ]
    assert runner_totals.totals("Ran 2 tests in 0.1s\nOK (expected failures=1)\n").counts == {}
    failed = runner_totals.totals("Ran 2 tests in 0.1s\nFAILED (unexpected successes=1)\n")
    assert failed.counts == {"failures": 1}
    assert not runner_totals.totals("Ran 2 tests in 0.1s\nFAILED (whatever=1)\n")


def test_the_684_check_now_sees_unittest():
    """#684 over unittest: «sin fallos» over `FAILED (failures=1, ...)` is denied."""
    assert runner_totals.denied("Todo verde, sin fallos.", RED)
    assert not runner_totals.denied("Todo verde, sin fallos.", GREEN)


def test_a_wrong_module_figure_is_found_and_marked_in_line():
    per_module = facts.read(RED).per_module
    wrong = facts.module_mismatches(INVENTED, per_module)
    assert wrong == [facts.Mismatch("test_m03", 4, 1), facts.Mismatch("test_m07", 3, 2)]
    marked = facts.mark_inline(INVENTED, wrong, lambda w, r: f"{w} [programa: {r}]")
    assert "- test_m03: 4 [programa: 1] pruebas, 1 fallo" in marked
    assert "- test_m07: 3 [programa: 2] pruebas" in marked
    assert "- test_m00: 1 prueba" in marked  # a right figure is left alone
    # Control: a faithful answer has nothing to mark.
    assert facts.module_mismatches("- test_m03: 1 prueba, 1 fallo\n", per_module) == []


@pytest.mark.perf
def test_the_readers_stay_linear_on_hostile_input():
    def hostile(n: int) -> str:
        text = ("test_x (" + "a." * 300 + ") ... ok\n") * n + "Ran " + "9" * 50 * n + "\n"
        return text + ("test_m03" + " x" * 30) * n

    small, big = hostile(40), hostile(400)
    modules = {"tests.test_m03": {"tests": 1}}

    def run(text: str) -> None:
        facts.read(text)
        facts.module_mismatches(text, modules)
        facts.mark_inline(text, [facts.Mismatch("test_m03", 7, 1)], lambda w, r: "")

    perf.assert_linear(lambda: run(small), lambda: run(big), size_ratio=10)


# --- the tool ----------------------------------------------------------------------------------


def test_the_prompt_asks_for_no_figures_when_the_program_has_them(captured):
    server.local_lint_summary(text=RED)
    (call,) = captured
    assert server._LINT_NO_FIGURES_CLAUSE.strip() in call["user"]
    assert server._LINT_COUNTS_CLAUSE.strip() not in call["user"]
    assert call["system"] == server._lint_system(200)  # the footprint of the cells is not touched


def test_a_log_without_figures_keeps_the_prompt_of_before(captured):
    server.local_lint_summary(text="ERROR: algo raro pasó en el despliegue\nWARN: reintento\n")
    (call,) = captured
    assert server._LINT_NO_FIGURES_CLAUSE.strip() not in call["user"]


def test_the_block_of_the_program_opens_the_answer_and_marks_the_model(captured):
    captured.answer = INVENTED
    out = server.local_lint_summary(text=RED)
    head, _sep, body = out.partition("\n\n")
    assert head.startswith("Totales de la salida de tests (leídos por programa")
    assert "Ran 30 tests in 0.512s: FAILED (failures=1, errors=1, skipped=1)" in head
    assert "Tests por módulo (leídos por programa" in head
    assert "tests.test_m03 1 (1 con fallo)" in head
    assert "tests.test_m07 2 (1 con fallo)" in head  # an ERROR counts as failing
    assert "tests.test_m11" not in head  # past the first ten
    assert "(y 5 módulos más)" in head
    assert body.startswith("Fallaron dos módulos.")
    assert "- test_m03: 4 [el programa: 1] pruebas" in body
    warning = out[out.index(server.WARNING_MARKER) :]
    assert "«test_m03»: 4 (el log: 1)" in warning


def test_the_block_survives_a_cut_by_max_tokens(captured):
    """A `finish_reason=length` answer keeps the block in front, and the cut is named."""
    captured.answer = "- test_m00: 1 prueba\n- test_m01: 2 pr"
    captured.finish_reason = "length"
    out = server.local_lint_summary(text=GREEN, max_words=20)
    assert out.startswith("Totales de la salida de tests (leídos por programa")
    assert "Ran 30 tests in 0.512s: OK (skipped=1)" in out.split("\n\n", 1)[0]
    assert "- test_m01: 2 pr" in out


def test_the_lint_counts_go_first_too(captured):
    captured.answer = "- `pkg/a.py`: 3 avisos (F401)\n"
    out = server.local_lint_summary(text="pkg/a.py:1:1: F401 unused\npkg/a.py:2:1: F401 unused\n")
    assert out.startswith("Recuentos del log (leídos por programa")
    assert "- `pkg/a.py`: 3 [el programa: 2] avisos (F401)" in out


# --- the chunked map ---------------------------------------------------------------------------


def _ruff(files: int, per: int) -> str:
    return "".join(
        f"src/m{f:02d}.py:{n}:1: {code} problem\n"
        for f in range(files)
        for n in range(1, per + 1)
        for code in ("F401", "E501")
    )


def test_the_map_asks_only_for_descriptions_and_the_program_merges_files():
    piece = _ruff(12, 2)
    user = server._lint_map_user(piece)
    assert "una línea por código" in user and "sin ficheros y sin cifras" in user
    assert "Códigos del trozo: F401, E501." in user
    partial = server._lint_map_partial(piece, "F401: import sin usar\nE501: línea larga\n")
    assert partial.startswith("Ficheros y códigos del trozo (leídos por el programa):")
    assert "- src/m00.py: F401, E501" in partial
    assert "- (y 2 ficheros más)" in partial
    assert partial.endswith("Qué es cada código:\nF401: import sin usar\nE501: línea larga")
    # Control: a chunk whose format does not say the file of each code keeps the old map.
    plain = "tests/test_a.py ..F.\nFAILED tests/test_a.py::test_x - assert 1\n"
    assert "una línea por fichero" in server._lint_map_user(plain)
    assert server._lint_map_partial(plain, "nota") == "nota"


def test_the_chunked_lint_merges_by_program(captured, monkeypatch):
    monkeypatch.setitem(config.MAX_CHARS_BY_ROLE, "mechanical", 1200)
    monkeypatch.setitem(config.MAX_CHARS_BY_ROLE, "long", 1200)
    captured.answer = "F401: import sin usar"
    log = _ruff(30, 1)
    out = server.local_lint_summary(text=log)
    # The map steps over chunks of the log (a regroup of partials is not one).
    maps = [c for c in captured if " problem\n" in c["user"]]
    assert len(maps) > 1  # guard: the log was chunked
    assert all("una línea por código" in c["user"] for c in maps)
    later = [c["user"] for c in captured if "Ficheros y códigos del trozo" in c["user"]]
    assert later, "the partials reach the next step with the files merged by the program"
    assert out.startswith("Recuentos del log (leídos por programa")
    assert lint_patterns.per_file_code_counts(log)


# --- the fidelity suite: the #738 case -----------------------------------------------------------


def _suite():
    spec = importlib.util.spec_from_file_location(
        "fidelity_suite", ROOT / "scripts" / "fidelity_suite.py"
    )
    module = importlib.util.module_from_spec(spec)
    sys.modules.setdefault("fidelity_suite", module)
    spec.loader.exec_module(module)
    return module


def test_the_738_counts_case_is_ok_through_the_tool(captured):
    """The recorded bad answer of #738, passed through the tool: the fidelity checker finds the
    program's figures first and scores the case OK. Control: the raw answer still fails."""
    suite = _suite()
    (case,) = [c for c in suite.load_cases(FIDELITY) if c["id"] == "n738_unittest_counts"]
    bad = (case["dir"] / "recorded_bad.txt").read_text(encoding="utf-8")
    assert suite.score_case(case, bad)["failed"]  # control: the "before"
    captured.answer = bad
    source = (case["dir"] / case["input"]).read_text(encoding="utf-8")
    # A warning line: a clean run is answered by the program, with no model (T42, REQ-002).
    source = "DeprecationWarning: old api\n" + source
    out = server.local_lint_summary(text=source, **case["arguments"])
    result = suite.score_case(case, out)
    assert not result["failed"], result["violations"]
    assert "test_alpha: 9 [el programa: 5]" in out
