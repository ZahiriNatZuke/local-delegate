"""Detects a model answer that ends in a repetition loop (issue #807). Pure and linear.

An answer loops when its TAIL is one unit (a whole line, or a sentence of the last line) or one
block of two or three lines repeated `MIN_REPEATS` times or more in a row. Units are compared
whole, without case, extra spaces or list numbering. No regular expression here can backtrack.

What the model was given sets how much repetition is its own: an answer may repeat a unit as many
times in a row as the input does, and an answer that mirrors its input (a translation) may hold a
run as long as the longest one of the input, whatever its text.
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
    """Length of the answer up to the end of the last copy the input accounts for (the first one
    when the input does not repeat it)."""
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


def _tail_loop(units: list[tuple[str, int, int]]) -> tuple[int, int, tuple[str, ...], int] | None:
    """(index of the first repeated unit, block size, block, copies) of the loop that ends
    `units`."""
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
                return first, size, tuple(block), repeats
    return None


def _source_copies(source: str, size: int, unit: tuple[str, ...] | None = None) -> int:
    """How many times in a row the input repeats `unit` (a block may start at any of its lines),
    or the longest run of any block of `size` units when no unit is given."""
    keys = [key for key, _, _ in _line_units(source)]
    for line in source.splitlines():
        keys.append("")
        keys.extend(key for key, _, _ in _sentence_units(line, 0))
    wanted = sorted(unit) if unit is not None else None
    best = run = 0
    for index in range(size, len(keys) + 1):
        same = index < len(keys) and keys[index] == keys[index - size]
        if same:
            run += 1
            continue
        if run:
            block = keys[index - size : index]
            if "" not in block and (wanted is None or sorted(block) == wanted):
                best = max(best, (run + size) // size)
        run = 0
    if best == 0 and unit is not None and size == 1 and unit[0] in keys:
        return 1
    return best


def find_loop(text: str, source: str = "", mirrors: bool = False) -> Loop | None:
    """The loop that ends `text`, or `None`. `source` is what the model was given; `mirrors` says
    the answer follows the shape of the input, as a translation does."""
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
    first, size, block, repeats = found
    allowed = 0
    if source:
        allowed = _source_copies(source, size, block)
        if mirrors:
            allowed = max(allowed, _source_copies(source, size))
    if repeats <= allowed:
        return None
    keep = units[first + size * max(allowed, 1) - 1][2]
    return Loop(keep, (len(text) - keep) / len(text), block)


def trim(text: str, loop: Loop) -> str:
    """`text` without the copies the input does not account for."""
    return text[: loop.keep].rstrip()
