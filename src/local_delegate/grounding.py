"""#630: check, by program, a `local_summarize` answer against its input.

The mechanical model summarized short Markdown files with tables and wrote data the file does not
hold: an acronym expansion of its own («SDD (Sistema de Diagnóstico Dinámico)»), a word of another
language («deviações» in a Spanish summary, where the file says «Deviations») and, in a case of the
same family (#586), a figure the table does not hold. None of that came with a warning.

So, after the answer, with the whole input at hand, three things are looked for in the summary:

- an acronym written next to an expansion in parentheses (`ACR (Words)` or `Words (ACR)`), whose
  words spell the acronym, when the input does not hold that expansion;
- a figure (a run of digits, with decimals or thousands groups) that the input does not hold in
  any spelling: `2 862` and `2862`, `2,5` and `2.5`, or `80,00` and `80` represent the same
  value; numbers written as words, from zero to a hundred (`number_words`, #817), are figures
  too, on both sides, and so are the rows and columns of the input's tables, counted by the
  program (`table_detect.table_sizes`). A lone separator with three digits
  after it (`1,234`) is ambiguous and does not on its own ground a reformatted figure. Digits
  glued to a letter or a hyphen (`gemma3-4b`, `M1`, `E501`, a
  date) are names, not figures, and a list marker (`1.` at the start of a line) is not one;
- a word with a letter outside the alphabet of the summary's language (`ç`, `ã`, `ê`… in a Spanish
  summary; any accent in an English one) that the input does not hold.

A count of rows the summary states for a table («la tabla tiene veintiséis elementos») and that
is not the program's is reported with the program's figure (#817). An acronym in the plural
(`GPUs`) is the same term as in the singular (#818).

Text in backticks is left out: it is copied code. Only a warning comes from this: the summary is
not changed, because a figure may be computed (a percentage) and an expansion may be right; the
caller is told what to check against the source.

REQ-003 (puesta al dia, #733, #739) widens it, in both directions, with two more kinds:

- a proper name or technical term of the summary (a capital in the middle of a sentence, a mix of
  lower and upper case such as `vLLM`, a dotted `llama.cpp`, a hyphenated `Qwen3-Coder`) that the
  input does not hold. Pure acronyms are the acronym check's business, not this one;
- a term that only came from the `focus` (a name the caller wrote there) that the summary states
  as a fact and the input does not hold. A sentence that says the text does not treat it
  («el texto no menciona X») is the right answer, not a finding.

Pure functions over strings, linear in the length of the text: the input is not trusted, so no
pattern here can backtrack on it.
"""

from __future__ import annotations

import bisect
import re
import unicodedata
from dataclasses import dataclass, field

from . import number_words, table_detect

__all__ = ["MAX_ITEMS", "Findings", "check"]

#: Items named per kind in the warning; the rest are counted out.
MAX_ITEMS = 5

#: Words an expansion may hold that do not give a letter to the acronym.
_CONNECTORS = frozenset(
    {"de", "del", "la", "las", "los", "el", "y", "e", "en", "para", "por", "con", "a", "al"}
    | {"of", "the", "and", "for", "to", "on", "in"}
)

#: The letters each summary language writes with. A language not here is not judged.
_ALPHABETS: dict[str, frozenset[str]] = {
    "es": frozenset("abcdefghijklmnopqrstuvwxyzáéíóúüñ"),
    "en": frozenset("abcdefghijklmnopqrstuvwxyz"),
}

_CODE_SPAN = re.compile(r"`[^`\n]*`")
_LIST_MARKER = re.compile(r"^[ \t]*\d+[.)][ \t]", re.MULTILINE)
#: A figure: digits with decimals or groups, not glued to a letter, a digit, `_` or `-`.
_FIGURE = re.compile(r"(?<![\w.,-])\d+(?:[.,]\d+)*(?![\w-])")
#: Digits grouped by thousands with a blank (including non-breaking spaces), optionally decimal.
_GROUPED_PATTERN = r"(?<![\w.,-])\d{1,3}(?:[ \u00a0\u202f]\d{3})+(?:[.,]\d+)?(?![\w-]|[.,]\d)"
_GROUPED = re.compile(_GROUPED_PATTERN)
_BLANKS = re.compile(r"[ \u00a0\u202f]")
#: As before, the input also holds numbers glued to a name (`v0.2`, `gemma3`). Try the whole
#: space-grouped figure first so its component groups do not also become evidence on their own.
_SOURCE_FIGURE = re.compile(rf"{_GROUPED_PATTERN}|\d+(?:[.,]\d+)*")
#: A whole number on its own, short enough to be a count of rows.
_PLAIN_COUNT = re.compile(r"(?<![\w.,-])\d{1,9}(?![\w-]|[.,]\d)")
_DECIMAL = re.compile(r"(\d+)[.,](\d+)")
_AMBIGUOUS_FIGURE = re.compile(r"[1-9]\d{0,2}[.,]\d{3}")
_PUNCT_GROUPED = re.compile(r"\d{1,3}([.,])\d{3}(?:\1\d{3})+")
_MIXED_GROUPED = (
    re.compile(r"(\d{1,3}(?:\.\d{3})+),(\d+)"),
    re.compile(r"(\d{1,3}(?:,\d{3})+)\.(\d+)"),
)
_WORD = re.compile(r"[^\W\d_]+")
#: `ACR (words)`: the acronym, then its expansion in parentheses.
_ACRONYM_FIRST = re.compile(r"\b([A-Z][A-Z0-9]{1,7})s?[ \t]*\(([^()\n]{3,120})\)")
#: `words (ACR)`: the expansion before, the acronym in parentheses.
_ACRONYM_LAST = re.compile(r"\(([A-Z][A-Z0-9]{1,7})s?\)")
#: Characters before `(ACR)` looked at for its expansion.
_LOOKBACK_CHARS = 200


@dataclass
class Findings:
    """What a summary holds that its input does not, in the order of the summary."""

    acronyms: list[str] = field(default_factory=list)
    numbers: list[str] = field(default_factory=list)
    foreign_words: list[str] = field(default_factory=list)
    names: list[str] = field(default_factory=list)
    focus_only: list[str] = field(default_factory=list)
    #: Figures the summary holds although the focus asked for none (#752).
    excluded_figures: list[str] = field(default_factory=list)
    #: #817: (what the summary wrote, the rows the program counted) of a wrong row count.
    row_counts: list[tuple[str, str]] = field(default_factory=list)

    def __bool__(self) -> bool:
        return bool(
            self.acronyms
            or self.numbers
            or self.foreign_words
            or self.names
            or self.focus_only
            or self.excluded_figures
            or self.row_counts
        )


#: The lines the program adds around the model's text: the warnings (`[local-delegate …]`) and the
#: receipts (`(leído server-side: …)`, `(resumido de …)`). They are not the model's claims (T42,
#: REQ-003, #733): a «Claude» in a receipt is not an invented name.
# T86, H8: anchored to the exact shape of each receipt (`mcp.receipt.*`), not to any line in
# parentheses that starts with «read»/«leído»: the model could write one and skip the check.
_PROGRAM_LINE = re.compile(
    r"^\[local-delegate "
    r"|^\((?:le\u00eddo|read) server-side: [^\n()]*\)$"
    r"|^\((?:procesado en \d+ trozos por|processed in \d+ chunks by) local-delegate\)$"
    r"|^\((?:resumido de \d+ partes en \d+ pasadas por|"
    r"summarized from \d+ parts in \d+ passes by) local-delegate\)$",
    re.IGNORECASE,
)


def _model_text(text: str) -> str:
    return "\n".join(ln for ln in text.splitlines() if not _PROGRAM_LINE.search(ln.strip()))


def check(
    summary: str,
    source: str,
    *,
    language: str,
    figures: bool = True,
    focus: str | None = None,
) -> Findings:
    """What `summary` holds that `source` does not: acronym expansions, figures, foreign words,
    proper names and technical terms, and the names that only the `focus` carries.

    `language` is the language the summary is written in (`es`, `en`); for another one the word
    check is skipped, since its alphabet is not known here. `figures=False` skips the figures: the
    tool judges them only on an input with a table (see `local_summarize`).
    """
    # #672: both sides in the same Unicode form, so an `é` written as `e` + combining accent in
    # one and as one character in the other is the same letter.
    text = _CODE_SPAN.sub(" ", unicodedata.normalize("NFC", _model_text(summary)))
    source = unicodedata.normalize("NFC", source)
    source_words = [w.lower() for w in _WORD.findall(source)]
    sizes = table_detect.table_sizes(source)
    row_counts = _wrong_row_counts(text, sizes, language)
    numbers: list[str] = []
    if figures:
        stated = {written for written, _counts in row_counts}
        numbers = [
            raw
            for raw in _ungrounded_figures(text, source, source_words, sizes, language)
            if raw not in stated
        ]
    return Findings(
        acronyms=_ungrounded_acronyms(text, " " + " ".join(source_words) + " "),
        row_counts=row_counts,
        numbers=numbers,
        foreign_words=_foreign_words(text, set(source_words), language),
        excluded_figures=_excluded_figures(text, focus),
        **_names_findings(text, source, source_words, focus),
    )


#: A focus that asks for no figures (#752): a negator, up to two words (a verb of giving: «no des
#: cifras», «do not give any numbers»), then the noun; or a verb of leaving out and the noun
#: («omite las cifras», «avoid numbers»). A verb of leaving out after the negator turns it back into
#: a request for them («no omitas las cifras»), so such a word is never skipped over.
_FIGURES_NOUN = r"(?:cifras|n[u\u00fa]meros|figures|numbers|digits|numerals)"
_OMIT_STEM = r"(?:omit|evit|exclu|dej|quit|suprim|elimin|skip|avoid|leave|drop)"
_NO_FIGURES_REQUEST = re.compile(
    r"(?<!dejes )(?<!dejar )(?<!leave )\b(?:sin|without|no|do not|don't|never|nunca)\s+"
    r"(?:(?!" + _OMIT_STEM + r")\w+\s+){0,2}?"
    r"(?:(?:las|los|ninguna|any|the)\s+)?" + _FIGURES_NOUN + r"\b"
    r"|(?<!\bno )(?<!\bnot )(?<!n't )(?<!\bnunca )(?<!\bnever )\b" + _OMIT_STEM + r"\w*\s+"
    r"(?:(?:todas|all|the|any|las|los)\s+)*" + _FIGURES_NOUN + r"\b",
    re.IGNORECASE,
)
_HEADING_LINE_RE = re.compile(r"^ {0,3}#{1,6}[ \t].*$", re.MULTILINE)


def focus_excludes_figures(focus: str | None) -> bool:
    """Whether the `focus` asks the summary to leave the figures out («no des cifras», #752)."""
    return bool(focus) and bool(_NO_FIGURES_REQUEST.search(unicodedata.normalize("NFC", focus)))


def _excluded_figures(text: str, focus: str | None) -> list[str]:
    """The figures of the summary, when the focus asked for none; headings are the source's."""
    if not focus_excludes_figures(focus):
        return []
    body = _LIST_MARKER.sub(" ", _HEADING_LINE_RE.sub(" ", text))
    found: list[str] = []
    for pattern in (_GROUPED, _FIGURE):
        for match in pattern.finditer(body):
            raw = match.group()
            if raw not in found and not any(raw in other for other in found):
                found.append(raw)
    return found


def _spells(acronym: str, words: list[str]) -> bool:
    """Whether the words that are not connectors start with the letters of `acronym`, in order."""
    letters = [w[0].upper() for w in words if w.lower() not in _CONNECTORS]
    return len(letters) == len(acronym) and "".join(letters) == acronym


def _ungrounded_acronyms(text: str, source_joined: str) -> list[str]:
    found: list[str] = []

    def _judge(acronym: str, words: list[str], shown: str) -> None:
        if not words or not _spells(acronym, words):
            return
        expansion = " " + " ".join(w.lower() for w in words) + " "
        if expansion not in source_joined and shown not in found:
            found.append(shown)

    for match in _ACRONYM_FIRST.finditer(text):
        acronym, inner = match.group(1), match.group(2)
        words = _WORD.findall(inner)
        _judge(acronym, words, f"{acronym} ({inner.strip()})")
    for match in _ACRONYM_LAST.finditer(text):
        acronym = match.group(1)
        if not acronym.isalpha():
            continue
        before = _WORD.findall(text[max(0, match.start() - _LOOKBACK_CHARS) : match.start()])
        # The shortest tail of the words before that spells the acronym, connectors aside.
        for start in range(len(before) - 1, max(-1, len(before) - 3 * len(acronym) - 1), -1):
            tail = before[start:]
            if tail[0].lower() in _CONNECTORS:
                continue
            if _spells(acronym, tail):
                _judge(acronym, tail, f"{' '.join(tail)} ({acronym})")
                break
    return found


def _figure_value(raw: str) -> str | None:
    """Canonical digits, with no rounding and no guessed decimal/thousands convention."""
    if _BLANKS.search(raw):
        raw = _BLANKS.sub("", raw)
        # A space already gives us the thousands grouping. The punctuation can only be decimal.
    else:
        if _AMBIGUOUS_FIGURE.fullmatch(raw):
            return None
        if _PUNCT_GROUPED.fullmatch(raw):
            return raw.replace(",", "").replace(".", "")
        for pattern in _MIXED_GROUPED:
            if match := pattern.fullmatch(raw):
                integer, decimal = match.groups()
                raw = f"{integer.replace(',', '').replace('.', '')}.{decimal}"
                break
    if raw.isdecimal():
        return raw
    if match := _DECIMAL.fullmatch(raw):
        integer, decimal = match.groups()
        decimal = decimal.rstrip("0")
        return f"{integer}.{decimal}" if decimal else integer
    return None


def _figure_forms(raw: str) -> set[tuple[str, str]]:
    # Exact text still grounds an ambiguous or malformed value, but cannot masquerade as a
    # separate known value. In particular, 1,230 is not two pieces of evidence (1.23 and 1230).
    forms = {("raw", raw)}
    if (value := _figure_value(raw)) is not None:
        forms.add(("value", value))
    return forms


def _table_figures(sizes: list[tuple[int, int]]) -> set[str]:
    """The figures the program counted in the tables: rows, columns and the rows of them all."""
    counted = {value for size in sizes for value in size}
    if sizes:
        counted.add(sum(rows for rows, _columns in sizes))
    return {str(value) for value in counted}


def _ungrounded_figures(
    text: str,
    source: str,
    source_words: list[str],
    sizes: list[tuple[int, int]],
    language: str,
) -> list[str]:
    held: set[tuple[str, str]] = set()
    for match in _SOURCE_FIGURE.finditer(source):
        held.update(_figure_forms(match.group()))
    single = number_words.SINGLE_VALUES
    held.update(("value", str(single[w])) for w in source_words if w in single)
    # #817: compounds («treinta y dos») in either language, and what the program counted.
    held.update(
        ("value", str(number.value))
        for lang in ("es", "en")
        for number in number_words.find(source, lang)
    )
    held.update(("value", value) for value in _table_figures(sizes))
    text = _LIST_MARKER.sub(" ", text)
    grouped = [(m.start(), m.end(), m.group()) for m in _GROUPED.finditer(text)]
    starts = [start for start, _end, _raw in grouped]
    figures = list(grouped)
    for match in _FIGURE.finditer(text):
        # A figure inside a grouped one (`862` of `2 862`) is judged with it, not on its own.
        i = bisect.bisect_right(starts, match.start()) - 1
        if i >= 0 and grouped[i][1] >= match.end():
            continue
        figures.append((match.start(), match.end(), match.group()))
    judged = [(start, raw, _figure_forms(raw)) for start, _end, raw in figures]
    judged.extend(
        (number.start, number.raw, {("value", str(number.value))})
        for number in number_words.find(text, language)
    )
    found: list[str] = []
    for _start, raw, forms in sorted(judged, key=lambda item: item[0]):
        if not forms & held and raw not in found:
            found.append(raw)
    return found


#: #817: the words of a row-count claim, data like the number words.
_CLAIM = number_words.VOCABULARY["row_claim"]


def _any_of(words: str, separator: str | None = None) -> str:
    return "(?:" + "|".join(words.split(separator)) + ")"


#: What a row of a table is called in a summary.
_ROW_NOUN = re.compile(r"[ \t]+" + _any_of(_CLAIM["nouns"]) + r"\b", re.IGNORECASE)
#: What may follow the noun for the count to be the whole table's: «3 filas fallidas» or «3 rows
#: with errors» count a part of it.
_WHOLE_COUNT = re.compile(
    r"[ \t]*(?:$|[.,;:)!?\"*|\u00bb]|" + _any_of(_CLAIM["whole_after"], "|") + r"\b)", re.IGNORECASE
)
#: A total said after the noun, whatever stands before the number.
_TOTAL_AFTER = re.compile(
    r"[ \t]*(?:"
    + _CLAIM["data_qualifier"]
    + r"[ \t]+)?"
    + _any_of(_CLAIM["total_after"], "|")
    + r"\b",
    re.IGNORECASE,
)
#: What stands before a total: «la tabla (de mutantes) tiene», «a table with», «un total de».
_TOTAL_BEFORE = re.compile(
    r"(?:\b"
    + _any_of(_CLAIM["table"])
    + r"(?:[ \t]+"
    + _any_of(_CLAIM["of"], "|")
    + r"[ \t]+\w+)?(?:[ \t]+"
    + _any_of(_CLAIM["between"])
    + r"\b)*|\b"
    + _any_of(_CLAIM["total_of"], "|")
    + r")[ \t]*$",
    re.IGNORECASE,
)
#: Characters around a number looked at for its row claim.
_CLAIM_REACH = 80


def _wrong_row_counts(
    text: str, sizes: list[tuple[int, int]], language: str
) -> list[tuple[str, str]]:
    """The counts of rows the summary states for a table and the program did not count."""
    if not sizes:
        return []
    rows = [count for count, _columns in sizes]
    right = {*rows, sum(rows)}
    stated = [(m.start(), m.end(), m.group(), int(m.group())) for m in _PLAIN_COUNT.finditer(text)]
    stated += [(n.start, n.end, n.raw, n.value) for n in number_words.find(text, language)]
    counted = ", ".join(str(count) for count in rows[:MAX_ITEMS])
    found: list[tuple[str, str]] = []
    for start, end, raw, value in sorted(stated):
        noun = _ROW_NOUN.match(text, end, end + _CLAIM_REACH)
        if value in right or noun is None:
            continue
        rest = text[noun.end() : noun.end() + _CLAIM_REACH].split("\n", 1)[0]
        before = text[max(0, start - _CLAIM_REACH) : start].rsplit("\n", 1)[-1]
        total = _TOTAL_AFTER.match(rest) or (
            _TOTAL_BEFORE.search(before) and _WHOLE_COUNT.match(rest)
        )
        if total and (raw, counted) not in found:
            found.append((raw, counted))
    return found


def _foreign_words(text: str, source_words: set[str], language: str) -> list[str]:
    alphabet = _ALPHABETS.get(language)
    if alphabet is None:
        return []
    found: list[str] = []
    for word in _WORD.findall(text):
        low = word.lower()
        # #672: `_WORD` also takes the digits that are not decimal (`²`, `³`, `½`): `m²` is a
        # unit, not a word with a letter of another alphabet, so only the letters are judged.
        if all(ch in alphabet for ch in low if ch.isalpha()) or low in source_words:
            continue
        if word not in found:
            found.append(word)
    return found


# --- Proper names and technical terms (REQ-003) ------------------------------------------------

#: A name-like token: letters and digits, joined by single dots or hyphens (`llama.cpp`).
_TOKEN = re.compile(r"[^\W_]+(?:[.\-][^\W_]+)*")
#: A lower-case letter followed by an upper-case one inside the token: `vLLM`, `GitHub`, `iOS`.
_MIXED = re.compile(r"[a-zñáéíóúü][A-ZÑÁÉÍÓÚÜ]")
#: A dot between pieces that each hold a letter: `config.json`, `llama.cpp`, not a figure `2.5`.
_DOTTED = re.compile(r"(?:[^\W\d_][^\W_]*)(?:\.[^\W_]*[^\W\d_][^\W_]*)+$")
#: What may stand before a word that opens a sentence, a line, a list item or a table cell.
_OPENING = re.compile(r"(?:^|[.!?:;|>\n…])[\s*_#>\-+\d.)(¿¡\"'«“]*$")
#: Capitalized words that are no names (days, months, the English «I»), folded.
_PLAIN_CAPITALIZED_TEXT = (
    "lunes martes miercoles jueves viernes sabado domingo enero febrero marzo abril mayo junio "
    "julio agosto septiembre setiembre octubre noviembre diciembre monday tuesday wednesday "
    "thursday friday saturday sunday january february march april june july august september "
    "october november december i"
)
_PLAIN_CAPITALIZED = frozenset(_PLAIN_CAPITALIZED_TEXT.split())
#: A sentence that says the text does not treat the term: the right answer to a foreign focus.
_NEGATION = re.compile(
    r"\b(?:no (?:se )?(?:menciona|mencionan|aparece|aparecen|habla|hablan|trata|tratan|figura|"
    r"figuran|incluye|incluyen|contiene|contienen|dice|cita|cubre|cubren)"
    r"|no (?:se )?(?:report[oó]|reportaron|registr[oó]|registraron|hubo|detect[oó]|detectaron"
    r"|encontr[oó]|encontraron|observ[oó]|observaron)|no \w+ (?:\w+ )?ni \w+|sin \w+"
    r"|(?:ning[uú]n|ninguna|ninguno)"
    r"|(?:does|do) not (?:mention|cover|include|contain|discuss|treat)|not mentioned"
    r"|(?:sin|ninguna) (?:menci[oó]n|referencia)|no (?:hay|existe|existen) (?:menci[oó]n|datos|"
    r"informaci[oó]n))\b",
    re.IGNORECASE,
)
_SENTENCE_END = re.compile(r"(?<=[.!?])\s+|\n+")


def _fold(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text.casefold())
    return "".join(c for c in decomposed if not unicodedata.combining(c))


#: Spans where a capital is how a label is written, not a name: a heading line, a bold or
#: underlined span (`**Resumen de Problemas:**`, `**Línea demasiado larga**`).
_LABEL_SPAN = re.compile(r"^ {0,3}#{1,6}[ \t].*$|\*\*[^*\n]+\*\*|__[^_\n]+__", re.MULTILINE)


def _name_kind(token: str, opens: bool, label: bool) -> bool:
    """Whether `token` reads as a proper name or a technical term.

    `opens`: it starts a sentence, a line or a cell. `label`: it sits in a heading, a bold span or
    right before a colon, where Title Case is the style and a capital says nothing: only the shape
    of the token (`vLLM`, `llama.cpp`, `gemma3-4b`) counts there.
    """
    letters = [c for c in token if c.isalpha()]
    if not letters or all(c.isupper() for c in letters):
        return False  # a pure acronym is the acronym check's business
    if _MIXED.search(token) or _DOTTED.match(token):
        return True
    plain = token[0].isupper() and not opens and not label
    if "-" in token:
        # A compound is a term when it holds a digit, or a capital past its first part, or it is
        # a capitalized name in the middle of a sentence.
        parts = token.split("-")
        return any(c.isdigit() for c in token) or any(p[:1].isupper() for p in parts[1:]) or plain
    return plain


#: How far ahead a colon still makes the words before it a label.
_LABEL_REACH = 60


def _before_colon(text: str, pos: int) -> bool:
    """Whether a colon follows `pos` on the same line within a short reach, with no full stop
    between: the word is part of a label (`Problemas de Importación: 2`)."""
    window = text[pos : pos + _LABEL_REACH]
    colon = window.find(":")
    return colon >= 0 and not re.search(r"[.!?\n]", window[:colon])


def _name_tokens(text: str) -> list[str]:
    """The tokens of `text` that read as proper names or technical terms, once each."""
    labels = [(m.start(), m.end()) for m in _LABEL_SPAN.finditer(text)]
    starts = [start for start, _end in labels]
    found: list[str] = []
    for match in _TOKEN.finditer(text):
        token = match.group()
        # The sentence-opening test looks at the few characters before, never at the whole text.
        before = text[max(0, match.start() - 12) : match.start()]
        opens = match.start() == 0 or bool(_OPENING.search(before))
        # What follows a bold label (`**ANN201** Falta…`) or an opening parenthesis with more words
        # after it (`(Este miembro…`) starts a phrase; `(Ollama)` is a name.
        stripped = before.rstrip()
        opens = opens or stripped.endswith(("**", "__"))
        opens = opens or (stripped.endswith("(") and text.startswith(" ", match.end()))
        i = bisect.bisect_right(starts, match.start()) - 1
        label = (i >= 0 and labels[i][1] > match.start()) or _before_colon(text, match.end())
        if (
            _name_kind(token, opens, label)
            and _fold(token) not in _PLAIN_CAPITALIZED
            and token not in found
        ):
            found.append(token)
    return found


def _acronym_singulars(token: str) -> list[str]:
    """#818: `token` without the plural of the acronym it ends in (`GPUs`, `multi-GPUs`, `OSes`)."""
    head, dash, tail = token.rpartition("-")
    singulars: list[str] = []
    for suffix in ("s", "es"):
        base = tail.removesuffix(suffix)
        if base != tail and len(base) >= 2 and base.isupper():
            singulars.append(f"{head}{dash}{base}")
    return singulars


def _held(token: str, source_folded: str, source_set: set[str]) -> bool:
    """Whether the input holds `token`: as a word, or as the same dotted or hyphenated string."""
    low = _fold(token)
    if low in source_set or low in source_folded:
        return True
    if any(_held(one, source_folded, source_set) for one in _acronym_singulars(token)):
        return True
    # A plural (`Fixtures`/`fixture`) is the same name.
    stem = low.rstrip("s") if len(low) > 4 else low
    return stem in source_set


#: A plain word of the focus this long names a topic (`seguridad`, `latencia`), not a connector.
_SUBJECT_WORD_MIN = 6
#: Letters that two forms of a word share (`seguridad`/`seguro`): a held stem is a held topic.
_STEM = 5


#: Function words that tell the language of a text apart: a few of them held by one language and
#: not by the other. A text with fewer than `_LANGUAGE_MIN` of a language's words is not in it.
_SPANISH_MARKERS_TEXT = "de la el los las que en y con por para una un se del es no su al lo"
_ENGLISH_MARKERS_TEXT = "the of and to in is that for with was are on as be by at an it this"
_LANGUAGE_MARKERS = {
    "es": frozenset(_SPANISH_MARKERS_TEXT.split()),
    "en": frozenset(_ENGLISH_MARKERS_TEXT.split()),
}
_LANGUAGE_MIN = 3


def _language_of(words: list[str]) -> str | None:
    """`es` or `en` when the words hold enough of that language's function words, else `None`."""
    seen = {w.casefold() for w in words}
    scores = {lang: len(seen & marks) for lang, marks in _LANGUAGE_MARKERS.items()}
    best = max(scores, key=lambda lang: scores[lang])
    return best if scores[best] >= _LANGUAGE_MIN and scores[best] > min(scores.values()) else None


def _absent_subject_terms(text: str, source_words: list[str], focus: str) -> list[str]:
    """#752 (#733): the topic words of a focus with no name in it that the input never treats and
    the summary states without denying them («Se evitaron problemas de seguridad»).

    Only when the input holds none of the topic's words (a focus the text does not treat at all);
    a focus the input does treat is the model's to rephrase, and is left alone.
    """
    terms = [w for w in dict.fromkeys(_WORD.findall(focus)) if len(w) >= _SUBJECT_WORD_MIN]
    source_stems = {_fold(w)[:_STEM] for w in source_words}
    if not terms or any(_fold(t)[:_STEM] in source_stems for t in terms):
        return []
    # An input in another language than the summary (an English pytest log under a Spanish
    # summary) treats the topic in words the focus does not share: nothing to judge.
    source_language = _language_of(source_words)
    if source_language is not None and source_language != _language_of(_WORD.findall(text)):
        return []
    found: list[str] = []
    for sentence in _SENTENCE_END.split(text):
        if _NEGATION.search(sentence):
            continue
        stems = {_fold(w)[:_STEM] for w in _WORD.findall(sentence)}
        found.extend(t for t in terms if _fold(t)[:_STEM] in stems and t not in found)
    return found


def _names_findings(
    text: str, source: str, source_words: list[str], focus: str | None
) -> dict[str, list[str]]:
    source_folded = _fold(source)
    source_set = {_fold(w) for w in source_words}
    focus_names = _name_tokens(focus) if focus else []
    focus_keys = {_fold(n) for n in focus_names}
    names = [
        token
        for token in _name_tokens(text)
        if _fold(token) not in focus_keys and not _held(token, source_folded, source_set)
    ]
    focus_only: list[str] = []
    if focus and not focus_names:
        focus_only = _absent_subject_terms(text, source_words, focus)
    for term in focus_names:
        if _held(term, source_folded, source_set):
            continue
        low = _fold(term)
        if any(
            low in _fold(sentence) and not _NEGATION.search(sentence)
            for sentence in _SENTENCE_END.split(text)
        ):
            focus_only.append(term)
    return {"names": names, "focus_only": focus_only}
