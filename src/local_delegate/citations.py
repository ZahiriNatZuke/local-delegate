"""Citations with their line for `local_summarize` and `local_extract` (T65, REQ-083, REQ-084).

What the program can compute it does not ask the model: the line of a citation is found by
searching the cited text in the input, never by a number the model wrote. A text that is not in
the input is not cited (no invented line). Lines are counted from 1 and split only on LF, like
`Read`, so `offset=line` reads exactly that line. Only inputs read by `path` are cited: with
`text=` the caller already holds the text and there is no file to read a range of.

Pure program: no network, no model; the search is a plain substring or a linear regex.
"""

from __future__ import annotations

import os
import re
from collections.abc import Iterable

from local_delegate import extract_schema, grounding, i18n, line_check

__all__ = ["MAX_ENTRIES", "MAX_TEXT", "enabled", "for_extract", "summary_block"]

#: Entries of the block of a summary.
MAX_ENTRIES = 8
#: Characters kept of the cited line.
MAX_TEXT = 160

_OFF_VALUES = {"0", "false", "no", "off"}
#: A path in prose: segments joined by `/` or `\`, or a file name with a known-looking extension.
_PATH = re.compile(
    r"(?<![\w./\\-])(?:[\w.-]+[/\\])+[\w.-]+(?![\w])|(?<![\w./\\-])[\w-]+\.[A-Za-z]{1,5}(?![\w])"
)


def enabled() -> bool:
    """On by default (decision 29); `LOCAL_DELEGATE_CITATIONS=0` turns it off."""
    return os.environ.get("LOCAL_DELEGATE_CITATIONS", "1").strip().lower() not in _OFF_VALUES


def _lines(content: str) -> list[str]:
    return [line.rstrip("\r") for line in content.split("\n")]


#: T37: the value of an assignment whose name looks like a secret (`API_TOKEN = "..."`,
#: `"password": "..."`), and the shape of the well-known keys wherever they are in the line.
_SECRET_ASSIGN = re.compile(
    r"(?i)([\w.-]*(?:token|key|secret|passw(?:or)?d|pwd|auth|bearer|credential)[\w.-]*"
    r"[\"']?\s*[:=]\s*)(\S.*)"
)
_SECRET_SHAPE = re.compile(
    r"\bsk-[A-Za-z0-9_-]{8,}|\bgh[pousr]_[A-Za-z0-9]{16,}|\bAKIA[0-9A-Z]{12,}"
    r"|\bxox[abprs]-[A-Za-z0-9-]{8,}|\bAIza[0-9A-Za-z_-]{20,}"
)
_HIDDEN = "***"


def _hide_secrets(line: str) -> str:
    """The line with the value of what looks like a secret hidden; the name stays (T37)."""
    line = _SECRET_ASSIGN.sub(lambda m: m.group(1) + _HIDDEN, line)
    return _SECRET_SHAPE.sub(_HIDDEN, line)


def _trim(line: str) -> str:
    line = _hide_secrets(line.strip())
    return line if len(line) <= MAX_TEXT else line[: MAX_TEXT - 1] + "…"


def _find(lines: list[str], needle: str, *, whole: bool) -> int | None:
    """The first 1-based line holding `needle` (as a whole word if `whole`), or None."""
    if not needle:
        return None
    if whole:
        pattern = re.compile(r"(?<![\w.])" + re.escape(needle) + r"(?![\w])")
        for n, line in enumerate(lines, 1):
            if pattern.search(line):
                return n
        return None
    for n, line in enumerate(lines, 1):
        if needle in line:
            return n
    return None


def _scalar_text(value: object) -> str | None:
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, str):
        return value.strip() or None
    if isinstance(value, (int, float)):
        return str(value)
    return None


def for_extract(data: dict, content: str, skip: Iterable[str] = ()) -> dict[str, dict]:
    """`{key: {line, text}}` for each scalar value of `data` that appears literally in `content`.

    A value that is not in the input has no citation. `skip` are the keys left out (the reserved
    `_local_delegate`, location fields whose lines the program already gives).
    """
    lines = _lines(content)
    skipped = set(skip)
    found: dict[str, dict] = {}
    for key, value in data.items():
        if key in skipped or key.startswith("_"):
            continue
        needle = _scalar_text(value)
        if needle is None or "\n" in needle:
            continue
        # T37: a count says nothing about where it is, and a short figure matches any line.
        if extract_schema.field_kind(key, False) == "count":
            continue
        if not isinstance(value, str) and len(re.sub(r"\D", "", needle)) < 2:
            continue
        whole = needle[0].isalnum() and needle[-1].isalnum()
        line = _find(lines, needle, whole=whole)
        if line is not None:
            found[key] = {"line": line, "text": _trim(lines[line - 1])}
    return found


def _has_code_shape(name: str, text: str) -> bool:
    """The identifier is written like code in `text`, not a word of prose before a parenthesis.

    `line_check.identifiers` takes `calidad (qa)` for a call; as a citation it would spend one of
    the few places on a word that locates nothing (T65). A name counts when it is snake_case or
    camelCase, sits between backticks, or is called with the `(` right after it.
    """
    if "_" in name or re.search(r"[a-z][A-Z]", name):
        return True
    escaped = re.escape(name)
    pattern = r"`[^`\n]*" + escaped + r"[^`\n]*`|(?<![\w$.])" + escaped + r"\("
    return bool(re.search(pattern, text))


def _candidates(summary: str) -> list[str]:
    """Figures, paths and identifiers of the model's text, in order of appearance, no repeats."""
    # The `## ` titles of a structured summary are the source's own headings, written by the
    # server: citing them says nothing about where a datum is.
    text = "\n".join(
        line for line in grounding._model_text(summary).splitlines() if not line.startswith("#")
    )
    found: list[tuple[int, str]] = []
    for pattern in (grounding._GROUPED, grounding._FIGURE):
        for m in pattern.finditer(text):
            token = m.group().strip()
            # A lone digit matches almost any line: it says nothing about where a datum is.
            if len(re.sub(r"\D", "", token)) >= 2:
                found.append((m.start(), token))
    for m in _PATH.finditer(text):
        found.append((m.start(), m.group()))
    for name in line_check.identifiers(text):
        if not _has_code_shape(name, text):
            continue
        pos = text.find(name)
        found.append((pos if pos >= 0 else len(text), name))
    out: list[str] = []
    for _pos, token in sorted(found):
        if token not in out:
            out.append(token)
    return out


def summary_block(summary: str, content: str) -> str:
    """The closing block «Data with their line» of a summary, or "" when nothing is citable."""
    lines = _lines(content)
    entries: list[str] = []
    seen_lines: set[tuple[int, str]] = set()
    for token in _candidates(summary):
        line = _find(lines, token, whole=token[0].isalnum() and token[-1].isalnum())
        if line is None or (line, token) in seen_lines:
            continue
        seen_lines.add((line, token))
        entries.append(
            i18n.t("mcp.citations.entry", line=line, token=token, text=_trim(lines[line - 1]))
        )
        if len(entries) >= MAX_ENTRIES:
            break
    if not entries:
        return ""
    return i18n.t("mcp.citations.header") + "\n" + "\n".join(entries)
