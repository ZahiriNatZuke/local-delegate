"""REQ-002 (#739, #738 on `max_words`, the two explain_code cards): one budget plan, `plan_call`.

The unit tests of `budget` first; then the three tools through it, with the model stubbed: a
synthetic CHANGELOG of 100 sections with `max_words=40` (no section is asked «unas 1 palabras»
and the answer says how many were grouped), a question of 5 000 characters in explain_code (no
prompt passes `max_chars`), a 400 KB file with one identifier in one chunk (only that chunk and its
neighbours are sent, and the answer says so), and the warning above 1.5 × `max_words`.
"""

from __future__ import annotations

import re

import pytest

from local_delegate import budget, config, i18n, sections, server

# --- budget, the pure part ---------------------------------------------------------------------


def test_a_possible_plan_is_allocate_by_size_byte_for_byte():
    sizes = [100, 300, 600, 0]
    groups, words = budget.group_units(sizes, 500, 8)
    assert groups == ((0,), (1,), (2,), (3,))
    assert list(words) == sections.allocate_by_size(sizes, 500, minimum=8)


def test_a_plan_that_cannot_be_met_groups_neighbours_until_each_reaches_the_minimum():
    """Mutant (no grouping): 100 units of 40 words get 0-1 word each and the minimum fails."""
    groups, words = budget.group_units([100] * 100, 40, 8)
    assert len(groups) == 5
    assert [i for g in groups for i in g] == list(range(100))  # contiguous, in order, all
    assert all(len(g) == 20 for g in groups)
    assert min(words) >= 8
    assert sum(words) <= 40


def test_groups_with_sizes_that_differ_and_empty_units():
    sizes = [5000, 10, 10, 0, 10, 10, 4000, 10]
    groups, words = budget.group_units(sizes, 16, 8)
    assert [i for g in groups for i in g] == list(range(len(sizes)))
    assert len(groups) <= 2
    assert all(w >= 8 for w, g in zip(words, groups, strict=True) if any(sizes[i] for i in g))
    assert sum(words) <= 16


def test_fewer_words_than_one_minimum_gives_one_group():
    groups, words = budget.group_units([100, 200, 300], 5, 8)
    assert groups == ((0, 1, 2),)
    assert words == (5,)


def test_the_plan_takes_the_question_out_of_the_chunk():
    plan = budget.plan_call(budget=16_000, chunk_min=400, question="x" * 300, question_copies=2)
    assert plan.piece_chars == 16_000 - 600
    assert not plan.question_cut
    plain = budget.plan_call(budget=16_000, chunk_min=400)
    assert plain.piece_chars == 16_000 and plain.question is None


def test_a_long_question_is_cut_and_the_chunk_keeps_most_of_its_budget():
    question = "¿qué hace " + "palabra " * 700 + "ZZZ?"
    plan = budget.plan_call(budget=16_000, chunk_min=400, question=question, question_copies=2)
    assert plan.question_cut
    assert len(plan.question) <= budget.QUESTION_MAX_CHARS
    assert plan.question.endswith("…")
    assert plan.question_chars == len(question)
    assert plan.piece_chars >= 16_000 - 2 * budget.QUESTION_MAX_CHARS


def test_the_chunk_never_goes_under_the_floor():
    plan = budget.plan_call(budget=1_000, chunk_min=400, fixed_chars=5_000)
    assert plan.piece_chars == 400


def test_select_pieces_keeps_the_hits_and_their_neighbours():
    hits = [False] * 12
    hits[5] = True
    assert budget.select_pieces(hits) == [4, 5, 6]
    hits[0] = True
    assert budget.select_pieces(hits) == [0, 1, 4, 5, 6]


def test_select_pieces_sends_everything_with_few_pieces_or_no_hit():
    assert budget.select_pieces([False, True, False]) == [0, 1, 2]  # few chunks
    assert budget.select_pieces([False] * 20) == list(range(20))  # no hit


def test_written_words_leave_the_headings_out():
    assert budget.written_words("## Uno dos\nTres cuatro cinco.\n# Seis\nsiete") == 4
    assert budget.words_over("palabra " * 31, 20) == 31
    assert budget.words_over("palabra " * 30, 20) is None  # 1.5 × 20 is still fine
    assert budget.words_over("x", 0) is None


# --- the tools, with the model stubbed -----------------------------------------------------------


class _Calls(list):
    answer = "- nota"


@pytest.fixture
def captured(monkeypatch, tmp_path) -> _Calls:
    calls = _Calls()

    def run_chat(model, system, user, max_tokens, temperature, **_):
        calls.append({"system": system, "user": user, "max_tokens": max_tokens})
        text = calls.answer(user) if callable(calls.answer) else calls.answer
        result = server.ChatResult(text=text, ok=True, finish_reason="stop")
        return result, 0, None, [server.Attempt(model, True, None, None, 0)]

    monkeypatch.setattr(server, "_run_chat", run_chat)
    monkeypatch.setattr(config, "FEEDBACK_ENABLED", False)
    monkeypatch.setattr(config, "LOG_DIR", tmp_path)
    monkeypatch.setattr(config, "USAGE_LOG", tmp_path / "usage.jsonl")
    monkeypatch.setenv("LOCAL_DELEGATE_LANG", "es")
    monkeypatch.delenv("LOCAL_DELEGATE_OUTPUT_LANGUAGE", raising=False)
    monkeypatch.setattr(server, "_summary_language", lambda: "es")
    i18n.reset()
    return calls


def _changelog(sections_: int) -> str:
    parts = ["# Changelog\n"]
    for n in range(sections_, 0, -1):
        parts.append(
            f"## 0.{n}.0\n\n"
            f"- Arreglo número {n} del servidor local con su descripción en una frase larga.\n"
            f"- Mejora {n} de la herramienta de resumen, con otra frase de relleno más.\n"
        )
    return "\n".join(parts)


_ASKED_WORDS = re.compile(r"\(unas (\d+) palabras")


def _structured_answer(user: str) -> str:
    """An answer that follows the list it was given: one `## ` and a sentence per entry."""
    listing = user.split("Secciones, en orden:\n", 1)[1].split("\n\n", 1)[0]
    out = []
    for line in listing.splitlines():
        if line.startswith("- "):
            heading = line[2:].split(" (", 1)[0]
            out.append(f"## {heading}\nCambios menores.")
    return "\n\n".join(out)


@pytest.mark.parametrize("max_chars", [None, 6_000])
def test_a_changelog_of_100_sections_with_40_words_groups_and_says_so(
    captured, monkeypatch, max_chars
):
    """#739. Mutant (no grouping): the list asks «unas 0/1 palabras» and there is no notice. With
    `max_chars=6000` the same holds chunk by chunk (the map path)."""
    monkeypatch.setattr(config, "STRUCTURED_SUMMARY", True)
    if max_chars:
        real = config.max_chars_for_role
        monkeypatch.setattr(
            config, "max_chars_for_role", lambda role: max_chars if role == "long" else real(role)
        )
    captured.answer = _structured_answer
    text = _changelog(100)
    assert len(text) > config.LONG_INPUT_CHARS or max_chars  # guard: the long role
    monkeypatch.setattr(config, "LONG_INPUT_CHARS", 1_000)
    out = server.local_summarize(text=text, max_words=40)
    asked = [int(n) for c in captured for n in _ASKED_WORDS.findall(c["user"])]
    assert asked, "the calls carry a per-section list"
    assert min(asked) >= 8, asked
    assert sum(asked) <= 40 + 8 * len(captured)  # a split group may round up once per chunk
    notice = i18n.t(
        "mcp.warning.sections_grouped", max_words=40, sections=100, minimum=8, grouped=100, groups=5
    )
    assert notice.split("{")[0][:30] in out
    assert "se agruparon 100" in out
    if max_chars:
        assert len(captured) > 1  # guard: it went chunk by chunk


def test_a_possible_section_plan_keeps_its_prompt(captured, monkeypatch):
    """Control: 10 sections with 600 words need no grouping, and nothing is said."""
    monkeypatch.setattr(config, "STRUCTURED_SUMMARY", True)
    monkeypatch.setattr(config, "LONG_INPUT_CHARS", 500)
    captured.answer = _structured_answer
    out = server.local_summarize(text=_changelog(10), max_words=600)
    assert "agruparon" not in out
    assert "## 0.10.0 (unas" in captured[0]["user"].replace("- 0.10.0", "## 0.10.0")


def test_the_summary_warns_above_one_and_a_half_times_max_words(captured, monkeypatch):
    monkeypatch.setattr(config, "STRUCTURED_SUMMARY", False)
    captured.answer = "Palabra de relleno. " * 20  # 60 words
    out = server.local_summarize(text="Un texto corto que resumir.", max_words=20)
    assert "60 palabras" in out and "max_words" in out
    captured.answer = "Palabra de relleno. " * 10  # 30 words: 1.5 × 20, fine
    out = server.local_summarize(text="Un texto corto que resumir.", max_words=20)
    assert "palabras para" not in out


def test_lint_counts_only_the_model_words_and_not_the_program_lines(captured):
    """#738 on `max_words`: the program's figure lines open the answer outside the budget; the
    model's 12 words are under 20 and no warning is added. Over it, the warning comes."""
    log = (
        # A warning line: a clean run is answered by the program, with no model (T42, REQ-002).
        "DeprecationWarning: old api\n"
        + "\n".join(f"test_{i} (tests.test_a.A.test_{i}) ... ok" for i in range(15))
        + "\n\n"
        + "-" * 70
        + "\nRan 15 tests in 0.321s\n\nOK\n"
    )
    captured.answer = "Las 15 pruebas pasaron en 0,3 s, sin fallos ni omisiones del todo."
    out = server.local_lint_summary(text=log, max_words=20)
    assert out.startswith("Totales de la salida de tests")
    assert "palabras para" not in out
    captured.answer = "Pasaron todas las pruebas sin fallos. " * 8  # 48 words
    out = server.local_lint_summary(text=log, max_words=20)
    assert "48 palabras" in out


# --- explain_code ------------------------------------------------------------------------------


def _module(functions: int, marker_at: int | None = None) -> str:
    out = []
    for i in range(functions):
        name = "ZZZ_marker" if i == marker_at else f"function_{i}"
        out.append(
            f"def {name}(value):\n"
            f'    """Docstring of {name}, a function of the synthetic module."""\n'
            + "".join(f"    value = value + {k}  # step {k} of the work\n" for k in range(12))
            + "    return value\n\n"
        )
    return "".join(out)


def test_a_question_of_5000_chars_keeps_every_prompt_under_max_chars(captured, tmp_path):
    """Card «el presupuesto del trozo de explain_code no cuenta la pregunta». Mutant (the old
    `_map_budget` for the chunk and the whole question): the map prompts pass 20 000 chars."""
    code = _module(140)
    source = tmp_path / "big.py"
    source.write_text(code, encoding="utf-8")
    question = "¿Qué hace function_3 y cómo " + "se relaciona con el resto " * 200 + "?"
    assert len(question) >= 5_000
    out = server.local_explain_code(path=str(source), question=question)
    max_chars = config.max_chars_for_role("code")
    assert len(captured) > 2  # guard: chunked
    assert all(len(c["system"]) + len(c["user"]) <= max_chars for c in captured)
    assert "pregunta" in out and str(budget.QUESTION_MAX_CHARS) in out.replace(".", "")


def test_a_400kb_file_with_one_identifier_sends_its_chunk_and_neighbours(captured, tmp_path):
    """Card «explain_code sobre un fichero enorme manda todos los trozos». Mutant (no selection):
    every chunk goes to the map."""
    code = _module(2_000, marker_at=1_000)
    assert len(code) >= 400_000
    source = tmp_path / "huge.py"
    source.write_text(code, encoding="utf-8")
    out = server.local_explain_code(path=str(source), question="¿Qué hace ZZZ_marker?")
    maps = [c for c in captured if "Toma notas de este fragmento" in c["user"]]
    assert 1 <= len(maps) <= 3
    assert any("ZZZ_marker" in c["user"] for c in maps)
    total = len(server._numbered_code_pieces(code, server._map_budget(20_000) - 2 * 22) or [])
    assert total > 20  # guard: a huge file
    assert re.search(r"se mandaron al modelo \d de \d+ trozos", out), out[-400:]


def test_without_a_hit_every_chunk_is_sent(captured, tmp_path):
    """Control: a question that names nothing the file holds keeps every chunk."""
    code = _module(400)
    source = tmp_path / "big.py"
    source.write_text(code, encoding="utf-8")
    server.local_explain_code(path=str(source), question="¿Qué hace NADA_de_esto?")
    maps = [c for c in captured if "Toma notas de este fragmento" in c["user"]]
    assert len(maps) >= budget.SELECT_MIN_PIECES


# --- the fidelity suite: the two budget cases ------------------------------------------------------


def _suite():
    import importlib.util
    import sys
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    spec = importlib.util.spec_from_file_location(
        "fidelity_suite", root / "scripts" / "fidelity_suite.py"
    )
    module = importlib.util.module_from_spec(spec)
    sys.modules.setdefault("fidelity_suite", module)
    spec.loader.exec_module(module)
    return module, root / "tests" / "fixtures" / "fidelity"


@pytest.mark.parametrize(
    ("case_id", "tool"),
    [("n738_budget", "local_lint_summary"), ("n739_chunked_budget", "local_summarize")],
)
def test_the_budget_cases_are_ok_through_the_tool(captured, case_id, tool):
    """The good answer of each case, passed through the tool, scores OK: the program's figure
    lines that open a lint answer are outside `max_words` and the checker does not count them.
    Controls: the recorded bad answer still fails, and counting every line (the old checker)
    puts the lint case over its budget."""
    suite, fixtures = _suite()
    (case,) = [c for c in suite.load_cases(fixtures) if c["id"] == case_id]
    assert suite.score_case(case, (case["dir"] / "recorded_bad.txt").read_text("utf-8"))["failed"]
    captured.answer = (case["dir"] / "recorded_good.txt").read_text(encoding="utf-8")
    source = (case["dir"] / case["input"]).read_text(encoding="utf-8")
    out = getattr(server, tool)(text=source, **case["arguments"])
    result = suite.score_case(case, out)
    assert not result["failed"], result["violations"]
    if case_id == "n738_budget":
        assert out.startswith("Totales de la salida de tests")  # guard: the program's lines
        assert suite._words(out) > case["arguments"]["max_words"] * 1.25  # the old count failed
