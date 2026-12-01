"""The budget plan of a call, shared by summarize, lint_summary and explain_code (REQ-002).

Each text tool computed on its own how many words, characters and tokens each step gets, and none
checked that the plan could be met (#739: 40 words over ~100 sections asked for «unas 1 palabras»
per section), none took the question out of the chunk (explain_code with a long question sent
prompts over the role's cap) and none compared what came out with `max_words` (#738). The work was
not narrowed to what the question names either: a huge file sent every chunk.

`plan_call` is the one place that decides it, before any call:

- **the chunk**: the map budget minus what every chunk prompt carries besides the chunk (the
  question, as many times as it goes in a prompt, and the caller's fixed notes). A question over
  `QUESTION_MAX_CHARS` is cut there, and the caller warns;
- **the words**: `max_words` shared among the units (sections) by size with a minimum each. When
  `max_words < units × minimum` the plan is impossible, and instead of asking one word of each
  unit it groups neighbouring units until every group reaches the minimum (decision 9 of
  2026-11-29, option 1); the caller says in the answer how many it grouped;
- **the chunks to send** (`select_pieces`): with exact hits of the question's identifiers, only
  the chunks that hold them and their neighbours, when the file has enough chunks for it to pay;
- **the check** (`written_words`, `words_over`): the words the model wrote against `max_words`, with a
  warning above `WORDS_OVER_FACTOR` times. Headings do not count (REQ-202) and neither do the lines
  the program adds (figures read by program, warnings, receipts): those go outside the model's
  budget and say so.

Pure functions over numbers and strings: no network, no disk.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass

from . import sections

__all__ = [
    "NEIGHBOURS",
    "QUESTION_MAX_CHARS",
    "SELECT_MIN_PIECES",
    "WORDS_OVER_FACTOR",
    "CallPlan",
    "cap_question",
    "group_units",
    "plan_call",
    "select_pieces",
    "words_over",
    "written_words",
]

#: The longest question the prompts carry. A question goes in the system and in the user prompt of
#: every map step and in the reduce, so 5 000 characters took 10 000 of the 16 000 of a `code`
#: chunk; cut here, the chunk keeps at least ~70 % of its budget.
QUESTION_MAX_CHARS = 2_000
#: Above this many times `max_words`, the answer carries a warning (REQ-002).
WORDS_OVER_FACTOR = 1.5
#: Below this many chunks every chunk is sent: picking 3 of 5 saves little and risks the context.
SELECT_MIN_PIECES = 8
#: Chunks sent on each side of a chunk with a hit: a definition often starts in the previous one.
NEIGHBOURS = 1

_WORD = re.compile(r"\S+")
_HEADING = re.compile(r"^ {0,3}#{1,6}(?:[ \t]|$)")


@dataclass(frozen=True)
class CallPlan:
    """What `plan_call` decided for one call."""

    #: Characters of each chunk of the map, after what the prompt carries besides it.
    piece_chars: int
    #: The question as the prompts carry it (cut to `QUESTION_MAX_CHARS`), or `None`.
    question: str | None
    #: Length of the question as given (0 without one).
    question_chars: int
    #: The units of each group, in order. Without grouping, one unit per group.
    groups: tuple[tuple[int, ...], ...]
    #: Words of each group, never more than `max_words` in total.
    words: tuple[int, ...]

    @property
    def question_cut(self) -> bool:
        return self.question is not None and len(self.question) < self.question_chars

    @property
    def grouped(self) -> int:
        """How many units went into a group with others (0: the plan was possible as it was)."""
        return sum(len(g) for g in self.groups if len(g) > 1)


def cap_question(question: str | None, limit: int = QUESTION_MAX_CHARS) -> tuple[str | None, int]:
    """(the question cut to `limit` characters, its original length).

    The cut falls on the last space of the second half when there is one, and ends in «…». An
    empty or blank question is `None`.
    """
    if question is None or not question.strip():
        return None, 0
    if len(question) <= limit:
        return question, len(question)
    head = question[: limit - 1]
    space = head.rfind(" ")
    if space > limit // 2:
        head = head[:space]
    return head.rstrip() + "…", len(question)


def group_units(
    sizes: Sequence[int], max_words: int, minimum: int
) -> tuple[tuple[tuple[int, ...], ...], tuple[int, ...]]:
    """(groups of neighbouring units, words of each group) for `max_words` over `sizes`.

    When `minimum × units-with-content ≤ max_words` every unit is its own group and the words are
    `sections.allocate_by_size`, byte for byte. Otherwise the units are cut into at most
    `max_words // minimum` contiguous groups of about the same size (each unit goes to the group of
    its midpoint), so every group with content reaches the minimum. A unit of size 0 (a section
    with nothing under it) joins the group it falls in.
    """
    if not sizes:
        return (), ()
    sized = sum(1 for s in sizes if s > 0)
    if sized == 0 or minimum * sized <= max_words:
        groups = tuple((i,) for i in range(len(sizes)))
        return groups, tuple(sections.allocate_by_size(list(sizes), max_words, minimum=minimum))
    count = max(1, max_words // max(1, minimum))
    total = sum(sizes)
    grouped: list[list[int]] = []
    last = -1
    seen = 0
    for i, size in enumerate(sizes):
        index = min(count - 1, int((seen + size / 2) * count / total))
        seen += size
        if index != last or not grouped:
            grouped.append([i])
            last = index
        else:
            grouped[-1].append(i)
    groups = tuple(tuple(g) for g in grouped)
    group_sizes = [sum(sizes[i] for i in g) for g in groups]
    return groups, tuple(sections.allocate_by_size(group_sizes, max_words, minimum=minimum))


def plan_call(
    *,
    budget: int,
    chunk_min: int,
    question: str | None = None,
    question_copies: int = 1,
    fixed_chars: int = 0,
    max_words: int = 0,
    sizes: Sequence[int] = (),
    minimum: int = 1,
) -> CallPlan:
    """The plan of one call: chunk size, question, groups and words (see the module docstring).

    `budget` is the map budget of the role (`server._map_budget`); `question_copies` how many
    times the question goes in one chunk's prompts (system and user); `fixed_chars` the rest of
    what every chunk prompt carries besides the chunk. `sizes` are the units the words are shared
    by (empty: no sharing).
    """
    text, length = cap_question(question)
    fixed = max(0, fixed_chars) + question_copies * len(text or "")
    groups, words = group_units(sizes, max_words, minimum)
    return CallPlan(
        piece_chars=max(chunk_min, budget - fixed),
        question=text,
        question_chars=length,
        groups=groups,
        words=words,
    )


def select_pieces(
    hits: Sequence[bool],
    *,
    neighbours: int = NEIGHBOURS,
    min_pieces: int = SELECT_MIN_PIECES,
) -> list[int]:
    """Indices of the chunks to send: those with a hit and `neighbours` on each side, in order.

    Every chunk when there are fewer than `min_pieces` or none has a hit (the question names
    nothing the file holds: then nothing tells which chunks matter).
    """
    if len(hits) < min_pieces or not any(hits):
        return list(range(len(hits)))
    keep: set[int] = set()
    for i, hit in enumerate(hits):
        if hit:
            keep.update(range(max(0, i - neighbours), min(len(hits), i + neighbours + 1)))
    return sorted(keep)


def written_words(text: str) -> int:
    """Words of `text` outside its heading lines (`## …`), which do not count in `max_words`."""
    return sum(len(_WORD.findall(line)) for line in text.splitlines() if not _HEADING.match(line))


def words_over(text: str, max_words: int, factor: float = WORDS_OVER_FACTOR) -> int | None:
    """The words written when they pass `factor × max_words`, else `None`."""
    if max_words <= 0:
        return None
    written = written_words(text)
    return written if written > max_words * factor else None
