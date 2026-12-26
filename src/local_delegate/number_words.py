"""#817: the cardinal numbers written as words, from zero to a hundred, in Spanish and English.

The list is closed. Read: `cero`…`veintinueve`, the tens up to `noventa`, `treinta y dos`, `cien`;
`zero`…`nineteen`, the tens up to `ninety`, `twenty-six` / `twenty six`, `a hundred` /
`one hundred`. Left out on purpose:

- `uno`, `una`, `un` and `one` on their own: articles or pronouns far more often than counts;
- ordinals, fractions and multipliers (`tercero`, `half`, `double`, `dozen`, `decena`);
- anything above a hundred (`ciento veinte`, `dos mil`, `two hundred`), whole;
- set phrases (`cien por cien`, `desde cero`, `from zero`, `los dos`) and a word glued to another
  by a hyphen or an underscore (`two-factor`).

The words are data (`resources/data/number_words.json`). Linear in the text's length: no pattern here can backtrack.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from importlib.resources import files

__all__ = ["SINGLE_VALUES", "VOCABULARY", "NumberWord", "find"]

VOCABULARY = json.loads(
    files("local_delegate")
    .joinpath("resources", "data", "number_words.json")
    .read_text(encoding="utf-8")
)
_SPANISH, _ENGLISH = VOCABULARY["es"], VOCABULARY["en"]


def _series(words: str, first: int, step: int = 1) -> dict[str, int]:
    return {word: first + step * i for i, word in enumerate(words.split())}


_VARIANTS = {
    word: int(value) for word, value in (pair.split("=") for pair in _SPANISH["variants"].split())
}
_UNITS = {
    "es": _series(_SPANISH["units"], 0) | _VARIANTS,
    "en": _series(_ENGLISH["units"], 0),
}
_TENS = {
    "es": _series(_SPANISH["tens"], 30, 10),
    "en": _series(_ENGLISH["tens"], 20, 10),
}
_HUNDRED = _SPANISH["hundred"].split("=")[0]
_SPANISH_ARTICLES = dict.fromkeys(_SPANISH["articles"].split(), 1)
#: The last part of a compound (`treinta y un`, `twenty-one`).
_LAST = {lang: {w: v for w, v in units.items() if 0 < v < 10} for lang, units in _UNITS.items()}
_LAST["es"] |= _SPANISH_ARTICLES
#: `uno` and `one`: not counted on their own.
_ALONE = frozenset(w for units in _UNITS.values() for w, v in units.items() if v == 1)
#: Words that, next to a number, make it part of one above a hundred.
_BIG = frozenset(VOCABULARY["above_a_hundred"].split())
#: (word before, word) pairs that are set phrases.
_SET_AFTER = frozenset(tuple(phrase.split()) for phrase in VOCABULARY["set_phrases"].split("|"))
#: Each word that alone names a value, in both languages, `un`, `una` and `one` included: for the
#: input, where holding a figure too many only costs a warning that is not given.
SINGLE_VALUES: dict[str, int] = (
    {word: value for table in (*_UNITS.values(), *_TENS.values()) for word, value in table.items()}
    | {_HUNDRED: 100}
    | _SPANISH_ARTICLES
)
_WORD = re.compile(r"[^\W\d_]+")


@dataclass(frozen=True)
class NumberWord:
    """A number written as words: where it is, how it is written and its value."""

    start: int
    end: int
    raw: str
    value: int


def find(text: str, language: str) -> list[NumberWord]:
    """The numbers of `text` written in the words of `language` (`es`, `en`; else none)."""
    units = _UNITS.get(language)
    if units is None:
        return []
    words = [(m.start(), m.end(), m.group().lower()) for m in _WORD.finditer(text)]

    def joined(a: int, b: int, seps: tuple[str, ...]) -> bool:
        return 0 <= a and b < len(words) and text[words[a][1] : words[b][0]] in seps

    def low(i: int, last: int) -> str:
        """The word at `i`, when only blanks separate it from the word at `last`."""
        a, b = sorted((i, last))
        return words[i][2] if joined(a, b, (" ", "\n")) else ""

    found: list[NumberWord] = []
    i = 0
    while i < len(words):
        word = words[i][2]
        last, value = i, None
        hundred = (
            language == "en"
            and word in ("a", "one")
            and joined(i, i + 1, (" ",))
            and words[i + 1][2] == "hundred"
        )
        if hundred:
            last, value = i + 1, 100
        if value is None and word in _TENS[language]:
            value = _TENS[language][word]
            if language == "es":
                if (
                    joined(i, i + 1, (" ",))
                    and joined(i + 1, i + 2, (" ",))
                    and words[i + 1][2] == "y"
                    and words[i + 2][2] in _LAST["es"]
                ):
                    last, value = i + 2, value + _LAST["es"][words[i + 2][2]]
            elif joined(i, i + 1, (" ", "-")) and words[i + 1][2] in _LAST["en"]:
                last, value = i + 1, value + _LAST["en"][words[i + 1][2]]
        if value is None and language == "es" and word == _HUNDRED:
            value = 100
        if value is None and word not in _ALONE:
            value = units.get(word)
        if value is None:
            i += 1
            continue
        start, end = words[i][0], words[last][1]
        before = low(i - 1, i) if i > 0 else ""
        if before in ("and", "y") and i > 1:
            before = low(i - 2, i - 1)
        previous = low(i - 1, i) if i > 0 else ""
        after = low(last + 1, last) if last + 1 < len(words) else ""
        following = low(last + 2, last + 1) if after and last + 2 < len(words) else ""
        glued = (start > 0 and (text[start - 1] in "-_" or text[start - 1].isalnum())) or (
            end < len(text) and (text[end] in "-_" or text[end].isalnum())
        )
        set_phrase = (previous, word) in _SET_AFTER or (word == _HUNDRED and after == "por")
        too_big = (
            before in _BIG
            or after in _BIG
            or (value == 100 and after == "and" and following in units)
        )
        if not (glued or set_phrase or too_big):
            found.append(NumberWord(start, end, text[start:end], value))
        i = last + 1
    return found
