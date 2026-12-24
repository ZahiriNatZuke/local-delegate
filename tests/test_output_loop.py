"""Issue #807: an answer that ends in a repetition loop is never delivered as is."""

import json

import pytest

from local_delegate import config, i18n, output_loop, server

SENTENCE = "El texto no menciona la implementación de la regla de decisión."
INTRO = "Se añade el comando nuevo y se corrige el panel."


def _lines(*lines: str) -> str:
    return "\n".join(lines)


@pytest.mark.parametrize(
    ("answer", "kept"),
    [
        (_lines(INTRO, *[SENTENCE] * 6), _lines(INTRO, SENTENCE)),
        # Cut by max_tokens in the middle of one more copy.
        (_lines(INTRO, *[SENTENCE] * 4, SENTENCE[:20]), _lines(INTRO, SENTENCE)),
        (" ".join([INTRO] + [SENTENCE] * 8), f"{INTRO} {SENTENCE}"),
        (_lines(INTRO, *["Primera parte.\nSegunda parte."] * 4), None),
        (
            _lines(INTRO, *[f"{n}. {SENTENCE}" for n in range(1, 7)]),
            _lines(INTRO, f"1. {SENTENCE}"),
        ),
        (_lines(INTRO, *[f"- {SENTENCE}", ""] * 5), _lines(INTRO, f"- {SENTENCE}")),
    ],
    ids=["line", "cut-copy", "sentence", "two-line-block", "numbered", "blank-lines"],
)
def test_detects_a_loop_and_keeps_the_first_copy(answer, kept):
    loop = output_loop.find_loop(answer)
    assert loop is not None
    expected = kept or _lines(INTRO, "Primera parte.", "Segunda parte.")
    assert output_loop.trim(answer, loop) == expected


@pytest.mark.parametrize(
    "answer",
    [
        _lines("| fichero | estado |", "|---|---|", *[f"| mod_{n}.py | ok |" for n in range(8)]),
        _lines(*[f"- src/local_delegate/module_{n}.py" for n in range(10)]),
        _lines("```python", "for x in y:", *["    total += weights[x]"] * 5, "```"),
        _lines(INTRO, *["----------------"] * 20),
        _lines("def f():", "    if a:", "        }", "}", "}", "}", "}"),
        _lines(*[f"src/a_{n}.py:3: error: falta el docstring" for n in range(9)]),
        _lines(INTRO, *[SENTENCE] * 3),
        _lines(*[SENTENCE] * 6, INTRO),
        "",
    ],
    ids=[
        "table",
        "file-list",
        "code",
        "separators",
        "braces",
        "lint",
        "three",
        "not-tail",
        "empty",
    ],
)
def test_leaves_legitimate_repetition_alone(answer):
    assert output_loop.find_loop(answer) is None


def test_repetition_copied_from_the_input_is_not_a_loop():
    answer = _lines(*["WARNING: retrying the connection"] * 5)
    assert output_loop.find_loop(answer) is not None
    assert output_loop.find_loop(answer, source=_lines("log:", answer)) is None


def test_long_input_of_short_pieces_stays_fast():
    answer = "a. " * 200_000
    assert output_loop.find_loop(answer) is not None


# --- The common path of the text tools, with a fake backend --------------------------------------

REPEATED = "\n".join([INTRO, *[SENTENCE] * 30])
TRIMMED = f"{INTRO}\n{SENTENCE}"
GOOD = "Se añade el comando nuevo, sin repeticiones."
RETRIED_OK = "se reintentó una vez con freno"
RETRIED_TRIMMED = "se reintentó una vez sin éxito"
NOT_RETRIED = "(no se reintentó)"


def _answer(text: str, finish: str = "stop") -> server.ChatResult:
    return server.ChatResult(text=text, ok=True, finish_reason=finish)


@pytest.fixture
def backend(monkeypatch, tmp_path):
    """`answers` are given out in order (the last one repeats); every body is kept."""
    bodies: list[dict] = []
    answers: list[server.ChatResult] = []

    def post(model: str, payload: dict) -> server.ChatResult:
        bodies.append(dict(payload))
        return answers[min(len(bodies), len(answers)) - 1]

    monkeypatch.setattr(server, "_post_chat", post)
    monkeypatch.setattr(config, "FEEDBACK_ENABLED", False)
    monkeypatch.setattr(config, "LOG_DIR", tmp_path)
    monkeypatch.setattr(config, "USAGE_LOG", tmp_path / "usage.jsonl")
    monkeypatch.setenv("LOCAL_DELEGATE_LANG", "es")
    i18n.reset()
    return bodies, answers


def _delegate() -> str:
    return server.local_delegate("Resume el cambio.", "Un cambio del panel.", "Texto corto.")


def _row(tmp_path) -> dict:
    files = sorted(tmp_path.glob("*.jsonl"))
    (line,) = [line for file in files for line in file.read_text(encoding="utf-8").splitlines()]
    return json.loads(line)


def test_an_answer_in_a_loop_cut_by_max_tokens_is_retried_with_a_penalty(backend):
    bodies, answers = backend
    answers += [_answer(REPEATED, "length"), _answer(GOOD)]
    out = _delegate()
    assert out.startswith(GOOD)
    assert RETRIED_OK in out and SENTENCE not in out and "truncada" not in out
    first, second = bodies
    assert "frequency_penalty" not in first
    assert second == {**first, "frequency_penalty": 0.5}


@pytest.mark.parametrize(
    "again",
    [_answer(REPEATED, "length"), server.ChatResult(text="x", ok=False, error="http_400")],
    ids=["same-again", "penalty-rejected"],
)
def test_a_retry_that_does_not_help_delivers_the_trimmed_answer(backend, tmp_path, again):
    bodies, answers = backend
    answers += [_answer(REPEATED, "length"), again]
    out = _delegate()
    assert out.startswith(TRIMMED)
    assert out.count(SENTENCE) == 1 and RETRIED_TRIMMED in out
    assert len(bodies) == 2
    assert _row(tmp_path)["ok"] is True and _row(tmp_path)["finish_reason"] == "length"


def test_a_short_loop_of_a_finished_answer_is_only_trimmed(backend):
    bodies, answers = backend
    answers.append(
        _answer("\n".join([*[f"Punto {n} del cambio." * 3 for n in range(30)], *[SENTENCE] * 4]))
    )
    out = _delegate()
    assert out.count(SENTENCE) == 1 and NOT_RETRIED in out
    assert len(bodies) == 1


def test_a_normal_answer_makes_one_call_and_has_no_notice(backend):
    bodies, answers = backend
    answers.append(_answer(GOOD))
    assert _delegate() == GOOD
    assert len(bodies) == 1


def _summarize_long():
    return server.local_summarize(text="".join(f"Línea {i} del registro.\n" for i in range(6000)))


def _delegate_chunked():
    return server.local_delegate(
        "Reescribe en mayúsculas.",
        "".join(f"linea {i} del texto\n" for i in range(3000)),
        "El texto en mayúsculas.",
    )


@pytest.mark.parametrize(
    "run",
    [
        lambda: server.local_summarize(text="Un cambio del panel."),
        lambda: server.local_explain_code(code="def add(a, b):\n    return a + b\n"),
        lambda: server.local_translate("A short note.", "es"),
        lambda: server.local_lint_summary(text="a.py:1:1: E501 line too long\n"),
        _summarize_long,
        _delegate_chunked,
    ],
    ids=["summarize", "explain", "translate", "lint", "map-reduce", "chunked"],
)
def test_every_text_tool_goes_through_the_guard(backend, run):
    _bodies, answers = backend
    answers.append(_answer(REPEATED, "length"))
    out = run()
    assert RETRIED_TRIMMED in out
    # A loop inside one chunk never survives; each chunk keeps one appearance at most.
    assert f"{SENTENCE}\n{SENTENCE}" not in out


def test_json_tools_are_left_to_their_own_validation(backend):
    bodies, answers = backend
    answers.append(_answer('{"name": "x"}'))
    server.local_extract(["name"], text="name: x")
    server.local_classify("texto", ["a", "b"])
    assert server._LOOP_GUARD.get() is True
    answers[:] = [_answer(REPEATED, "length")]
    before = len(bodies)
    server.local_classify("texto", ["a", "b"])
    assert len(bodies) == before + 1
