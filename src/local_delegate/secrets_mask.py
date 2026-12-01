"""Hiding what looks like a secret in what a text tool hands back (T37, #753).

Two uses share the same rules. A cited line of the input hides the value of any assignment whose
name looks like a secret (`hide_line`). The body the model wrote is stricter, so a good summary is
not damaged: only the shapes of well-known keys, and a value that is literally in the source as the
value of a secret-named assignment (`source_values`, at least `MIN_VALUE` characters, with a letter
and a digit, no spaces). `author = "Bob"` hides nothing; `API_TOKEN = "abc12345xyz"` hides that value
wherever the summary repeats it.

Pure program: no network, no model; every regex is linear on the line it runs on.
"""

from __future__ import annotations

import re

__all__ = ["HIDDEN", "MIN_VALUE", "hide_line", "mask_body", "source_values"]

HIDDEN = "***"
#: Shortest value of a named assignment that is hidden in the model's body.
MIN_VALUE = 8
#: Longest line scanned for assignments (a minified file is not a config).
_MAX_LINE = 2000

#: The value of an assignment whose name looks like a secret (`API_TOKEN = "..."`,
#: `"password": "..."`), and the shape of the well-known keys wherever they are in the line.
_SECRET_ASSIGN = re.compile(
    r"(?i)([\w.-]*(?:token|key|secret|passw(?:or)?d|pwd|auth|bearer|credential)[\w.-]*"
    r"[\"']?\s*[:=]\s*)(\S.*)"
)
_SECRET_SHAPE = re.compile(
    r"\bsk-[A-Za-z0-9_-]{8,}|\bgh[pousr]_[A-Za-z0-9]{16,}|\bAKIA[0-9A-Z]{12,}"
    r"|\bxox[abprs]-[A-Za-z0-9-]{8,}|\bAIza[0-9A-Za-z_-]{20,}"
)
_HINT = re.compile(r"(?i)token|key|secret|passw|pwd|auth|bearer|credential")
_QUOTED = re.compile(r"""(["'`])([^"'`\s]+)\1""")
_BARE = re.compile(r"[^\s,;#)(}\]\[\"'`]+")


def hide_line(line: str) -> str:
    """The line with the value of what looks like a secret hidden; the name stays."""
    line = _SECRET_ASSIGN.sub(lambda m: m.group(1) + HIDDEN, line)
    return _SECRET_SHAPE.sub(HIDDEN, line)


def _is_value(value: str) -> bool:
    return (
        len(value) >= MIN_VALUE
        and any(c.isalpha() for c in value)
        and any(c.isdigit() for c in value)
    )


def source_values(content: str) -> frozenset[str]:
    """The values the source gives to secret-named assignments, long enough to be worth hiding."""
    found: set[str] = set()
    for line in content.split("\n"):
        if len(line) > _MAX_LINE or not _HINT.search(line):
            continue
        for match in _SECRET_ASSIGN.finditer(line):
            rest = match.group(2)
            hit = _QUOTED.match(rest) or _BARE.match(rest)
            value = hit.group(hit.lastindex or 0) if hit else ""
            if _is_value(value):
                found.add(value)
    return frozenset(found)


def mask_body(text: str, values: frozenset[str]) -> tuple[str, int]:
    """`text` with the known key shapes and the source's secret values hidden, and how many."""
    text, count = _SECRET_SHAPE.subn(HIDDEN, text)
    for value in sorted(values, key=len, reverse=True):
        if value in text:
            count += text.count(value)
            text = text.replace(value, HIDDEN)
    return text, count
