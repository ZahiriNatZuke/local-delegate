"""Detects a model answer that ends in a repetition loop (issue #807). Pure and linear.

An answer loops when its TAIL is one unit (a whole line, or a sentence of the last line) or one
block of two or three lines repeated `MIN_REPEATS` times or more in a row. Units are compared
whole, without case, extra spaces or list numbering. No regular expression here can backtrack.
"""

from __future__ import annotations

from typing import NamedTuple

MIN_REPEATS = 4
MAX_BLOCK = 3
#: A repeated unit shorter than this (`}`, `OK`, `- N/A`) is only a loop after `MANY_REPEATS`.
MIN_LOOP_CHARS = 12
MANY_REPEATS = 12

_SENTENCE_END = ".!?…"
_BULLETS = ("-", "*", "+", "•")


class Loop(NamedTuple):
    keep: int
    """Length of the answer up to the end of the first appearance of what repeats."""
    share: float
    """Fraction of the answer taken by the repeated copies."""
    unit: tuple[str, ...]
    """The normalized unit or block that repeats."""


def normalize(unit: str) -> str:
    """Case, runs of spaces and a leading list marker (`-`, `3.`, `3)`) removed."""
    words = unit.casefold().split()
    while words:
        head = words[0]
        if head in _BULLETS or (head[-1] in ".)" and head[:-1].isdigit()):
            words = words[1:]
        else:
            break
    return " ".join(words)


def _line_units(text: str) -> list[tuple[str, int, int]]:
    """(key, start, end) of every non-blank line."""
    units = []
    offset = 0
    for line in text.splitlines(keepends=True):
        key = normalize(line)
        if key:
            units.append((key, offset, offset + len(line.rstrip())))
        offset += len(line)
    return units


def _sentence_units(line: str, offset: int) -> list[tuple[str, int, int]]:
    """(key, start, end) of every sentence of one line."""
    units = []
    start = 0
    size = len(line)
    for index, char in enumerate(line):
        ends = char in _SENTENCE_END and (index + 1 == size or line[index + 1].isspace())
        if ends or index + 1 == size:
            piece = line[start : index + 1]
            key = normalize(piece).rstrip(_SENTENCE_END)
            if key:
                units.append((key, offset + start, offset + start + len(piece.rstrip())))
            start = index + 1
    return units


def _long_enough(block: list[str], repeats: int) -> bool:
    joined = "".join(block)
    if not any(char.isalnum() for char in joined):
        return False
    return len(joined) >= MIN_LOOP_CHARS or repeats >= MANY_REPEATS


def _tail_loop(units: list[tuple[str, int, int]]) -> tuple[int, int, tuple[str, ...]] | None:
    """(index of the first repeated unit, block size, block) of the loop that ends `units`."""
    count = len(units)
    for size in range(1, MAX_BLOCK + 1):
        # An answer cut by `max_tokens` usually ends in the middle of one more copy.
        ends = [count]
        if count > size and units[count - size - 1][0].startswith(units[count - 1][0]):
            ends.append(count - 1)
        for end in ends:
            index = end - 1
            while index >= size and units[index][0] == units[index - size][0]:
                index -= 1
            first = index - size + 1
            repeats = (end - first) // size if first >= 0 else 0
            if repeats < MIN_REPEATS:
                continue
            block = [key for key, _, _ in units[first : first + size]]
            if _long_enough(block, repeats):
                return first, size, tuple(block)
    return None


def _in_source(unit: tuple[str, ...], source: str) -> bool:
    """Whether the input already repeats that unit in a row: then copying it is not a loop."""
    keys = [key for key, _, _ in _line_units(source)]
    for line in source.splitlines():
        keys.append("")
        keys.extend(key for key, _, _ in _sentence_units(line, 0))
    wanted = list(unit) * MIN_REPEATS
    width = len(wanted)
    # A block may start at any of its lines.
    turns = [wanted[turn:] + wanted[:turn] for turn in range(len(unit))]
    return any(keys[i : i + width] in turns for i in range(len(keys) - width + 1))


def find_loop(text: str, source: str = "") -> Loop | None:
    """The loop that ends `text`, or `None`. `source` is what the model was given."""
    lines = _line_units(text)
    if not lines:
        return None
    units = lines
    found = _tail_loop(units)
    if found is None:
        _, start, end = lines[-1]
        units = _sentence_units(text[start:end], start)
        found = _tail_loop(units)
    if found is None:
        return None
    first, size, block = found
    if source and _in_source(block, source):
        return None
    keep = units[first + size - 1][2]
    return Loop(keep, (len(text) - keep) / len(text), block)


def trim(text: str, loop: Loop) -> str:
    """`text` with only the first appearance of what repeats."""
    return text[: loop.keep].rstrip()
