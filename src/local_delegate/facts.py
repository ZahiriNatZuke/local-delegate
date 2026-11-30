"""The figures a log carries, read by the program and never asked of the model (#738, REQ-001).

One registry of readers, one per format, so what the program can count lives in one place:

- `totals`: the totals lines of pytest, jest, cargo, go and unittest (`runner_totals.totals`);
- `lint`: the diagnostics per file and per rule code of ruff/flake8, ruff full and tsc
  (`lint_patterns.per_file_code_counts`);
- `unittest`: the `test_x (pkg.mod.Class.test_x) ... ok|FAIL|ERROR|skipped` lines of
  `unittest -v`, counted per module.

`read(log)` runs every reader and returns a `Facts`. With facts, `local_lint_summary` asks the
model for no figures, puts the program's block before the prose (so a cut by `max_tokens` cannot
eat it) and marks in line the figures of the model that contradict it (`mark_inline`).

Pure functions over strings, linear in the length of the text: the input is not trusted, so the
lines are split with `str` methods and the patterns are bounded runs with no nesting.
"""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import NamedTuple

from . import lint_patterns, runner_totals

__all__ = [
    "READERS",
    "Facts",
    "Mismatch",
    "mark_inline",
    "module_mismatches",
    "read",
    "register",
    "unittest_modules",
]

#: A log longer than this is not read (the reading stays cheap on any input).
_MAX_TEXT = 2_000_000
#: Lines longer than this are not a unittest result line.
_MAX_LINE = 600

#: The outcomes of a `unittest -v` result line, and the count each one adds to.
_UNITTEST_OUTCOMES: dict[str, str] = {
    "ok": "passed",
    "FAIL": "failed",
    "ERROR": "errors",
    "skipped": "skipped",
    "expected_failure": "passed",
    "unexpected_success": "failed",
}

#: `test_x (pkg.mod.Class.test_x)`: the name of a test and where it lives. Bounded runs.
_UNITTEST_HEAD = re.compile(r"(\w{1,200}) \(([\w.]{1,400})\)")


@dataclass
class Facts:
    """What the program read from a log, per reader."""

    totals: runner_totals.Totals = field(default_factory=runner_totals.Totals)
    #: Diagnostics per file and per code (`lint`), or None if the format does not say.
    per_file: dict[str, Counter[str]] | None = None
    #: Tests per module (`unittest`): `{"tests.test_alpha": {"tests": 5, "failed": 1, ...}}`.
    per_module: dict[str, dict[str, int]] = field(default_factory=dict)
    #: The formats found (`pytest`, `unittest`, `ruff/flake8`…), in reading order.
    formats: list[str] = field(default_factory=list)

    def __bool__(self) -> bool:
        return bool(self.totals) or bool(self.per_file) or bool(self.per_module)


#: A reader fills its part of a `Facts` from a log.
Reader = Callable[[str, Facts], None]


def _read_totals(log: str, found: Facts) -> None:
    found.totals = runner_totals.totals(log)
    found.formats.extend(f for f in found.totals.formats if f not in found.formats)


def _read_lint(log: str, found: Facts) -> None:
    name = lint_patterns.per_file_format(log)
    if name is None:
        return
    found.per_file = lint_patterns.per_file_code_counts(log)
    if found.per_file and name not in found.formats:
        found.formats.append(name)


def _module_of(name: str, dotted: str) -> str:
    """The module of a unittest result: `pkg.mod` of `pkg.mod.Class.test_x` (Python 3.11+) or of
    `pkg.mod.Class` (before)."""
    parts = dotted.split(".")
    drop = 2 if parts[-1] == name and len(parts) > 2 else 1
    return ".".join(parts[:-drop]) or dotted


def _outcome(tail: str) -> str | None:
    """The count a unittest outcome adds to (`skipped 'reason'` is a skip), or None."""
    tail = tail.strip()
    key = tail.replace(" ", "_")  # `expected failure` -> `expected_failure`
    if key in _UNITTEST_OUTCOMES:
        return _UNITTEST_OUTCOMES[key]
    if tail.startswith("skipped "):
        return "skipped"
    return None


def unittest_modules(log: str) -> dict[str, dict[str, int]]:
    """Tests per module of a `unittest -v` log, in order of first appearance.

    Each module gets `tests` and, when above zero, `failed`, `errors` and `skipped`. A result
    line is `test_x (pkg.mod.Class.test_x) ... ok`; with a docstring, the head goes alone on its
    line and ` ... ok` closes the next one."""
    modules: dict[str, dict[str, int]] = {}
    if not log or len(log) > _MAX_TEXT:
        return modules
    pending: str | None = None
    for line in log.splitlines():
        if len(line) > _MAX_LINE:
            pending = None
            continue
        head, sep, tail = line.rpartition(" ... ")
        if not sep:
            match = _UNITTEST_HEAD.fullmatch(line.strip())
            pending = _module_of(match.group(1), match.group(2)) if match else None
            continue
        kind = _outcome(tail)
        if kind is None:
            pending = None
            continue
        match = _UNITTEST_HEAD.match(head.strip())
        module = _module_of(match.group(1), match.group(2)) if match else pending
        pending = None
        if module is None:
            continue
        counts = modules.setdefault(module, {"tests": 0})
        counts["tests"] += 1
        if kind != "passed":
            counts[kind] = counts.get(kind, 0) + 1
    return modules


def _read_unittest(log: str, found: Facts) -> None:
    found.per_module = unittest_modules(log)
    if found.per_module and "unittest" not in found.formats:
        found.formats.append("unittest")


#: The registry: one reader per format, run in this order by `read`.
READERS: dict[str, Reader] = {
    "totals": _read_totals,
    "lint": _read_lint,
    "unittest": _read_unittest,
}


def register(name: str, reader: Reader) -> None:
    """Add (or replace) the reader `name` of the registry."""
    READERS[name] = reader


#: A line of a run that is not a plain passing test: a word of trouble. Fixed words, bounded.
_PROBLEM_WORD = re.compile(
    r"\b(?:warn[a-z]{0,10}|error[a-z]{0,10}|fail[a-z]{0,10}|traceback|exception|deprecat[a-z]{0,10}"
    r"|skip[a-z]{0,10}|fatal|panic)\b",
    re.IGNORECASE,
)


def is_clean_run(log: str, found: Facts) -> bool:
    """T42, REQ-002, #738: the program read the totals and there is nothing to summarize.

    True when a runner's totals were read, no category of trouble is above zero (failures, errors,
    skips), no module has a failing test, there are no diagnostics per file, and no line (outside
    the `... ok` ones, whose name may say anything) carries a word of trouble. Conservative: any
    doubt sends the log to the model as before.
    """
    if not found.totals or not found.totals.parts or any(found.totals.counts.values()):
        return False
    if found.per_file or any(set(counts) - {"tests"} for counts in found.per_module.values()):
        return False
    for line in log.splitlines():
        if len(line) > _MAX_LINE:
            return False
        if line.rstrip().endswith(" ... ok"):
            continue
        if _PROBLEM_WORD.search(line):
            return False
    return True


def read(log: str) -> Facts:
    """Every figure the readers of the registry find in `log`."""
    found = Facts()
    if not log or len(log) > _MAX_TEXT:
        return found
    for reader in READERS.values():
        reader(log, found)
    return found


class Mismatch(NamedTuple):
    """A figure of the model that is not the program's: `anchor` is the name it follows, and
    `within`, when not empty, a name the line must carry too (the file of a code)."""

    anchor: str
    written: int
    real: int
    within: str = ""


#: A figure after a name, in the same line: at most 40 characters that are not digits between
#: them. One bounded run and one digit run: no backtracking.
_FIGURE_AFTER = r"\D{0,40}?(?<![\w.])(\d{1,9})(?![\d.,]\d)"

#: Words after a figure that say it counts failures or skips, not tests (folded prefixes).
_FAILED_WORDS = ("fall", "fail", "error", "err")
_SKIPPED_WORDS = ("salt", "omit", "skip", "ignor")


def _short(module: str) -> str:
    return module.rsplit(".", 1)[-1]


def module_mismatches(answer: str, per_module: dict[str, dict[str, int]]) -> list[Mismatch]:
    """The figures `answer` gives a module of `per_module` that are not the program's.

    The first figure after the module's name (full or its last part) in a line is compared with
    its tests, or with its failures or skips when the word after the figure says so."""
    found: list[Mismatch] = []
    if not answer or len(answer) > _MAX_TEXT:
        return found
    for module, counts in per_module.items():
        names = [module] if module == _short(module) else [module, _short(module)]
        pattern = re.compile(
            r"(?<!\w)(?:" + "|".join(re.escape(n) for n in names) + r")(?!\w)" + _FIGURE_AFTER
        )
        for line in answer.splitlines():
            match = pattern.search(line)
            if match is None:
                continue
            written = int(match.group(1))
            after = line[match.end() : match.end() + 20].strip().casefold()
            if after.startswith(_FAILED_WORDS):
                real = counts.get("failed", 0) + counts.get("errors", 0)
            elif after.startswith(_SKIPPED_WORDS):
                real = counts.get("skipped", 0)
            else:
                real = counts["tests"]
            if written != real:
                found.append(Mismatch(_short(module), written, real))
            break  # the first line that names the module is its entry
    return found


def mark_inline(text: str, mismatches: list[Mismatch], mark: Callable[[int, int], str]) -> str:
    """`text` with each wrong figure marked in its place: `mark(written, real)` replaces the first
    `written` that follows its `anchor` in a line or, in a line that names the anchor and holds
    that figure only once, that figure (`3 avisos (F401)`). A figure not found is left alone (the
    warning at the end still names it)."""
    lines = text.split("\n")
    for item in mismatches:
        written = str(item.written)
        anchor = re.compile(r"(?<!\w)" + re.escape(item.anchor) + r"(?!\w)")
        after = re.compile(anchor.pattern + r"(\D{0,40}?)(?<!\d)" + written + r"(?!\d)")
        alone = re.compile(r"(?<![\w.])" + written + r"(?![\d.,]?\d)")
        for index, line in enumerate(lines):
            if item.within and item.within.casefold() not in line.casefold():
                continue
            match = after.search(line)
            if match is not None:
                start, end = match.end() - len(written), match.end()
            else:
                found = list(alone.finditer(line)) if anchor.search(line) else []
                if len(found) != 1:
                    continue
                start, end = found[0].span()
            lines[index] = line[:start] + mark(item.written, item.real) + line[end:]
            break
    return "\n".join(lines)
