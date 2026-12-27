"""#825: each piece of the flat `local_summarize` map is asked for its share of the words.

The flat (prose) path asked every piece for all of `max_words`, and asked the same again of each
part of a piece split because its output was cut. Splitting did not make the output any shorter:
with `max_words=600` a 76 KB Markdown took more than seven minutes, cut after cut, where the path
by sections (which shares the words out) took about one. Now a piece is asked for its share by
size, with a margin, and a part for less than the piece it comes from. The output cap stays where
it was: lowering it with the words cut outputs again. The backend is faked (`_run_chat`).
"""

from __future__ import annotations

import math
import re

import pytest

from local_delegate import config, i18n, server

MAX_WORDS = 600
_WORDS = re.compile(r"Máximo (\d+) palabras")
_REDUCE_MARK = "ÚNICO resumen global"


def _ok(text: str, finish: str = "stop"):
    return server.ChatResult(text=text, ok=True, finish_reason=finish)


@pytest.fixture
def backend(monkeypatch, tmp_path):
    """Every call recorded; `answer(call)` decides the response; log in tmp; three pieces."""
    calls: list[dict] = []
    state = {"answer": lambda call: _ok("Resumen parcial.")}

    def run_chat(model, system, user, max_tokens, temperature, **_):
        call = {"system": system, "user": user, "max_tokens": max_tokens}
        calls.append(call)
        return state["answer"](call), 0, None, [server.Attempt(model, True, None, None, 0)]

    monkeypatch.setattr(server, "_run_chat", run_chat)
    monkeypatch.setattr(server, "_summary_language", lambda: "es")
    monkeypatch.setattr(config, "STRUCTURED_SUMMARY", False)
    monkeypatch.setattr(config, "FEEDBACK_ENABLED", False)
    monkeypatch.setattr(config, "LOG_DIR", tmp_path)
    monkeypatch.setattr(config, "USAGE_LOG", tmp_path / "usage.jsonl")
    monkeypatch.setattr(config, "max_chars_for_role", lambda role: 4_000)
    monkeypatch.setenv("LOCAL_DELEGATE_LANG", "es")
    monkeypatch.delenv("LOCAL_DELEGATE_OUTPUT_LANGUAGE", raising=False)
    i18n.reset()
    return calls, state


def _text(paragraphs: int = 20) -> str:
    return "".join(
        f"Párrafo {i}. " + "Texto de relleno con frases. " * 20 + "\n\n" for i in range(paragraphs)
    )


def _asked(call: dict) -> int:
    found = _WORDS.search(call["system"])
    assert found, call["system"]
    return int(found.group(1))


def _split_calls(calls: list[dict]) -> tuple[list[dict], list[dict]]:
    reduce = [call for call in calls if _REDUCE_MARK in call["system"]]
    return [call for call in calls if _REDUCE_MARK not in call["system"]], reduce


def test_each_piece_is_asked_for_its_share_and_the_reduce_for_all(backend):
    """Mutant (no `words_for`/`system_for`): every piece asks 600 and the first assert fails."""
    calls, _ = backend
    text = _text()
    server.local_summarize(text=text, max_words=MAX_WORDS)

    mapped, reduce = _split_calls(calls)
    assert len(mapped) >= 3 and reduce  # guard: it went through the map and the reduce
    asked = [_asked(call) for call in mapped]
    assert all(words < MAX_WORDS for words in asked), asked
    # The shares add up to the margin over `max_words`, plus the rounding of each piece.
    ceiling = math.ceil(server.SUMMARY_MAP_WORDS_MARGIN * MAX_WORDS) + len(mapped)
    assert sum(asked) <= ceiling, (asked, ceiling)
    # And not less than was asked for in all: pieces asked for too little starve the reduce step.
    assert sum(asked) >= MAX_WORDS, asked
    assert {_asked(call) for call in reduce} == {MAX_WORDS}
    # The cap of every step is the one `max_words` had: only the words go down.
    assert {call["max_tokens"] for call in calls} == {server._summary_max_tokens(MAX_WORDS)}


def test_pieces_of_different_sizes_are_asked_by_their_size(backend):
    """The share follows the size of the piece: the short last one is asked for less, nobody for
    less than the floor nor for more than all, and the pieces together for no less than all."""
    calls, _state = backend
    text = _text(13) + "Cola corta.\n"

    server.local_summarize(text=text, max_words=MAX_WORDS)

    mapped, _reduce = _split_calls(calls)
    asked = [_asked(call) for call in mapped]
    sizes = [len(call["user"]) for call in mapped]
    assert max(sizes) > min(sizes), sizes
    assert asked[sizes.index(max(sizes))] > asked[sizes.index(min(sizes))], (asked, sizes)
    assert all(server.SUMMARY_MAP_MIN_WORDS <= words <= MAX_WORDS for words in asked), asked
    assert sum(asked) >= MAX_WORDS, asked


def test_a_part_of_a_cut_piece_is_asked_for_less_than_the_piece(backend):
    """Mutant (the same words for a part as for its piece): the retry asks what had just been cut,
    which is how splitting never made the output shorter."""
    calls, state = backend
    cut: list[dict] = []

    def answer(call):
        if not cut and _REDUCE_MARK not in call["system"]:
            cut.append(call)
            return _ok("Resumen cortado", "length")
        return _ok("Resumen parcial.")

    state["answer"] = answer
    server.local_summarize(text=_text(), max_words=MAX_WORDS)

    (parent,) = cut
    position = calls.index(parent)
    first_part, second_part = calls[position + 1], calls[position + 2]
    assert len(first_part["user"]) < len(parent["user"])  # guard: they are its two halves
    assert len(second_part["user"]) < len(parent["user"])
    assert _asked(first_part) < _asked(parent) and _asked(second_part) < _asked(parent)
    assert min(first_part["max_tokens"], second_part["max_tokens"]) >= parent["max_tokens"]


def test_a_small_word_budget_keeps_its_own_ceiling(backend):
    """Control: with fewer words than the floor of a piece, nobody is asked for more than
    `max_words`."""
    calls, _ = backend
    server.local_summarize(text=_text(), max_words=50)
    mapped, _reduce = _split_calls(calls)
    assert mapped and {_asked(call) for call in mapped} == {50}


@pytest.mark.parametrize(
    ("structured", "said"), [(True, "por secciones (LOCAL"), (False, "en prosa")]
)
def test_status_says_which_summary_path_is_in_use(monkeypatch, structured, said):
    """The daemon of the machine summarized by sections and a stdio process in prose, and nothing
    said which: the difference read as an effect of something else."""
    monkeypatch.setenv("LOCAL_DELEGATE_LANG", "es")
    i18n.reset()
    monkeypatch.setattr(config, "STRUCTURED_SUMMARY", structured)
    assert said in server._describe_summary_path()
