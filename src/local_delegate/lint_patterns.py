"""What a lint/test log names: files and rule codes (front B, wave B2e).

One definition for two readers. `local_lint_summary` builds with these the inventory it puts in
front of the partial summaries when the log is chunked (`server._lint_inventory`), and
`scripts/score_lint_fidelity.py` uses the same ones to tell an invented file from a copied one.
Before B2e they lived only in the script; two copies would drift, and the measurement of the
inventory would then check something the tool does not compute.
"""

from __future__ import annotations

import json
import re
from array import array
from collections import Counter
from typing import NamedTuple, cast

_EXTENSIONS = (
    r"\.(?:py|pyi|ts|tsx|js|jsx|mjs|cjs|json|jsonl|md|txt|toml|ya?ml|"
    r"ps1|sh|cfg|ini|lock|html|css|scss|rs|go|java|exe|log|spec\.ts)\b"
)
#: A file name or path with a known extension. The definition; search a log with `file_spans`,
#: which gives the same matches in linear time (`findall` of this is quadratic on a long run).
FILE = re.compile(r"(?:[\w.~-]+[/\\])*[\w.-]+" + _EXTENSIONS, re.IGNORECASE)
#: The extension of `FILE` at a dot, with the alternative and the `\b` the full pattern would take.
_EXT = re.compile(_EXTENSIONS, re.IGNORECASE)
#: The characters a match of `FILE` is made of: a run of them holds every match whole.
_PATH_RUN = re.compile(r"[\w.~/\\-]+")
_SLASHES = "/\\"


def _run_spans(text: str, start: int, end: int) -> list[tuple[int, int]]:
    """The spans of `FILE.finditer(text)` inside the run `text[start:end]`, in O(end - start).

    `FILE` is `D* F`, `D` = `[\\w.~-]+[/\\\\]` and `F` = `[\\w.-]+` plus an extension. A `D` is
    deterministic: `[\\w.~-]+` cannot take a slash, so it always runs to the next one, and backing
    off never makes a slash follow it. `F` from `x` takes the RIGHTMOST dot `q > x` of the `[\\w.-]`
    stretch of `x` where an extension matches (greedy backtracking tries the longest first) and
    ends where that extension ends. `D*` is greedy: the most segments first, one fewer when that
    fails. So the match from each position is computed once, scanning from the right.
    """
    # Nothing at or after the end of the last extension can be part of a match.
    last_dot = text.rfind(".", start, end)
    while last_dot != -1 and not _EXT.match(text, last_dot, end):
        last_dot = text.rfind(".", start, last_dot)
    if last_dot == -1:
        return []
    end = cast(re.Match[str], _EXT.match(text, last_dot, end)).end()
    # Match end from each position of the run, -1 if none: 8 bytes per character.
    best = array("q", [-1]) * (end - start + 1)
    f_end = -1  # where `F` ends from left of here in the current `[\w.-]` stretch, -1 if none
    slash = -1  # the slash that ends the current `[\w.~-]` stretch, -1 if none
    for x in range(end - 1, start - 1, -1):
        char = text[x]
        if char in _SLASHES:
            f_end = -1
            slash = x
            continue
        here = -1
        if char == "~":
            f_end = -1
        else:
            here = f_end
            if f_end == -1 and char == ".":
                found = _EXT.match(text, x, end)
                if found:
                    f_end = found.end()
        deeper = best[slash + 1 - start] if slash != -1 else -1
        best[x - start] = deeper if deeper != -1 else here
    spans: list[tuple[int, int]] = []
    x = start
    while x < end:
        stop = best[x - start]
        if stop != -1:
            spans.append((x, stop))
            x = stop
        else:
            x += 1
    return spans


def file_spans(text: str) -> list[tuple[int, int]]:
    """The spans of `FILE.finditer(text)`, in linear time: run by run of path characters."""
    spans: list[tuple[int, int]] = []
    for run in _PATH_RUN.finditer(text):
        spans += _run_spans(text, run.start(), run.end())
    return spans


#: A rule or error code (`E501`, `TS2345`, `PLR2004`) or a kebab/slash rule name.
CODE = re.compile(r"\b[A-Z]{1,5}\d{2,5}\b|\b[a-z]+(?:[/-][a-z]+){1,4}\b")
#: A rule of the inventory: a code with letters and digits (`E501`, `TS2345`), the first
#: alternative of `CODE`, or a Biome rule path (`lint/style/noMagicNumbers`), which the kebab
#: alternative of `CODE` cuts at the first capital (`lint/style`).
RULE = re.compile(r"\b[A-Z]{1,5}\d{2,5}\b|\blint/[a-z]+/[A-Za-z]+\b")


def norm_path(text: str) -> str:
    """A path as it is compared: forward slashes, lower case."""
    return text.replace("\\", "/").lower()


#: A URL (#688): what is inside one is a link, not a file (`docs.pytest.org/.../x.html`). One
#: quantifier over a class without the delimiter: linear.
URL = re.compile(r"(?i)\b(?:https?://|www\.)[^\s<>()\[\]`'\"]+")


def _url_spans(text: str) -> list[tuple[int, int]]:
    return [m.span() for m in URL.finditer(text)]


def _outside(spans: list[tuple[int, int]], holes: list[tuple[int, int]]) -> list[tuple[int, int]]:
    """The `spans` that do not start inside one of `holes`; both sorted, in one pass."""
    kept, index = [], 0
    for begin, end in spans:
        while index < len(holes) and holes[index][1] <= begin:
            index += 1
        if index < len(holes) and holes[index][0] <= begin:
            continue
        kept.append((begin, end))
    return kept


def _is_absolute(text: str, begin: int, match: str) -> bool:
    """Whether the path found at `begin` is absolute in the log: `~/…`, or after a slash that
    `FILE` leaves out (`/home/…`, `C:\\Users\\…`, whose drive the `:` cuts)."""
    return match.startswith(("~/", "~\\")) or (begin > 0 and text[begin - 1] in _SLASHES)


def files_by_frequency(log: str) -> list[str]:
    """The files the log names, most named first (ties in order of first appearance).

    Issue #688: what is inside a URL is not a file, and an absolute path is the same file as the
    relative path it ends in, at a folder boundary (pytest gives the relative one in the header of
    its `warnings summary` and the absolute one in the message line): they count as one, under the
    relative path. When several relative paths fit, the longest one; when none does, the absolute
    path stays. Two relative paths are never merged (`tests/src/a.py` is not `src/a.py`).
    """
    seen: dict[str, str] = {}
    counts: Counter[str] = Counter()
    absolute: set[str] = set()
    relative: set[str] = set()
    for begin, end in _outside(file_spans(log), _url_spans(log)):
        match = log[begin:end]
        key = norm_path(match)
        seen.setdefault(key, match.replace("\\", "/"))
        counts[key] += 1
        (absolute if _is_absolute(log, begin, match) else relative).add(key)
    order = {key: index for index, key in enumerate(seen)}
    for key in absolute - relative:
        owner = _relative_owner(key, relative)
        if owner is not None:
            counts[owner] += counts.pop(key)
            order[owner] = min(order[owner], order[key])
    return [seen[k] for k in sorted(counts, key=lambda k: (-counts[k], order[k]))]


def _relative_owner(key: str, relative: set[str]) -> str | None:
    """The longest relative path that `key` ends in, at a folder boundary, or `None`."""
    if not relative:
        return None
    path = key.removeprefix("~/")
    # Only suffixes as long as some relative path can match: bounded work on a very deep path.
    shortest_start = len(path) - max(len(r) for r in relative)
    starts = [0] if path != key else []
    starts += [i + 1 for i, char in enumerate(path) if char == "/"]
    for start in starts:
        if start < shortest_start:
            continue
        candidate = path[start:]
        # Review of #709: a bare basename is not an owner (`conftest.py` at the root is not
        # `/venv/.../pkg/conftest.py`): only a relative path with folders says which file it is.
        if "/" not in candidate:
            continue
        for owner in (candidate, f"./{candidate}"):
            if owner in relative:
                return owner
    return None


#: The marks of a progress line without failures (#688): passed, skipped, xfailed. An `F`, an `E`
#: or an `X` (xpassed, a failure under `strict`) keeps the file.
_CLEAN_MARKS = frozenset(".sx")
#: The outcomes of a `pytest -v` line without failures. `XPASS(strict)` is a failure: not here.
_CLEAN_OUTCOMES = frozenset({"PASSED", "SKIPPED", "XFAIL", "XPASS"})


def _without_percent(text: str) -> str:
    """`text` without the `[ 40%]` pytest writes at the end of a progress line."""
    if text.endswith("%]"):
        at = text.rfind("[")
        if at != -1 and text[at + 1 : -2].strip().isdigit():
            return text[:at].rstrip()
    return text


def _is_node(token: str) -> bool:
    return "::" in token and _node_file(token.replace("\\", "/")) is not None


def is_clean_progress(line: str) -> bool:
    """Whether `line` is a pytest progress line without failures (#688), colours or not.

    `tests/test_a.py ..s.x  [ 40%]`, `tests/test_a.py::test_x PASSED  [ 40%]` (`-v`, also
    SKIPPED and XFAIL with their reason) and `[gw0] [ 40%] PASSED tests/test_a.py::test_x`
    (`-v -n N`). With `str` methods, line by line: linear on untrusted input.
    """
    text = _without_percent(_ANSI.sub("", line).strip())
    parts = text.split(None, 1)
    if len(parts) != 2:
        return False
    first, rest = parts
    if first.lower().endswith(".py") and set("".join(rest.split())) <= _CLEAN_MARKS:
        return file_spans(first) == [(0, len(first))]
    if _is_node(first):
        return rest.split(None, 1)[0] in _CLEAN_OUTCOMES
    return _xdist_clean(text)


def _xdist_clean(text: str) -> bool:
    """`[gw0] [ 40%] PASSED tests/test_a.py::test_x`: a clean outcome after the xdist prefix."""
    for outcome in _CLEAN_OUTCOMES:
        at = text.find(outcome + " ")
        if at <= 0 or text[at - 1] != " " or not set(text[:at]) <= _XDIST_PREFIX_CHARS:
            continue
        node = text[at + len(outcome) + 1 :].split(None, 1)
        return bool(node) and _is_node(node[0])
    return False


def _is_pytest_log(lines: list[str]) -> bool:
    """A pytest log: its results line (`3 passed in 0.10s`) or its session header."""
    return _pytest_counts(lines) is not None or any("test session starts" in s for s in lines)


#: The marks a wrapped progress line may carry (pytest goes on in a line without the file).
_ALL_MARKS = frozenset(".sxFEX")


def _continuation(line: str) -> str | None:
    """The marks of a wrapped progress line (`....F...  [100%]`, no file), or `None`."""
    text = "".join(_without_percent(_ANSI.sub("", line).strip()).split())
    return text if text and set(text) <= _ALL_MARKS else None


def _reported_lines(log: str) -> list[str]:
    """The lines of `log` but its clean progress lines (`is_clean_progress`).

    Review of #709: pytest wraps a long progress line, and the rest goes on in a line without the
    file; a failure there (`F`, `E`, `X`) belongs to the file of the line before, which is kept.
    """
    kept: list[str] = []
    pending: str | None = None
    for line in log.splitlines():
        marks = _continuation(line) if pending is not None else None
        if marks is not None:
            if set(marks) - _CLEAN_MARKS:
                kept.append(pending)  # type: ignore[arg-type]
                pending = None
            continue
        pending = None
        if is_clean_progress(line):
            pending = line
        else:
            kept.append(line)
    return kept


def reported_files(log: str) -> list[str]:
    """The files of `files_by_frequency` that the log reports something about (#688).

    The files pytest names only in progress lines without failures are clean: the inventory
    put them in front of the model and the summary of the issue gave each one an entry with "0
    problems". Any other mention (a warning, a failure, a traceback) keeps the file.
    """
    return files_by_frequency("\n".join(_reported_lines(log)))


def _clean_and_reported(log: str) -> tuple[list[str], list[str]]:
    """`(clean_files, reported_files)` of `log`, each computed once."""
    if not _is_pytest_log(_ANSI.sub("", log).splitlines()):
        return [], []
    reported = reported_files(log)
    keys = {norm_path(f) for f in reported}
    return [f for f in files_by_frequency(log) if norm_path(f) not in keys], reported


def clean_files(log: str) -> list[str]:
    """The files a pytest log names only in progress lines without failures (#688), or `[]`.

    What the program knows and the model should not be asked: the files with nothing to report.
    Only on a pytest log (`_is_pytest_log`); any other log gives `[]`.
    """
    return _clean_and_reported(log)[0]


def clean_file_entries(answer: str, log: str) -> list[str]:
    """The clean files of `log` (`clean_files`) that `answer` gives an entry to (#688).

    Live, the inventory no longer listed them, and the small model still gave each clean file it
    read in the progress lines an entry ("0 errors", once with the warning of another file). An
    entry is a top-level line that starts with the file (`_entry_file`, as #641 reads them); a
    file cited inside a sentence is not one. A spelling that also fits a reported file is left
    alone: it is not known which one it means. A log whose results line counts failures or
    errors gives `[]`: a failure the program cannot place must not make a file look clean.
    """
    entries = [
        entry
        for entry in map(_entry_file, MARKDOWN_ESCAPE.sub(r"\1", answer).splitlines())
        if entry is not None
    ]
    if not entries:
        return []
    counts = _pytest_counts(_ANSI.sub("", log).splitlines()) or {}
    if counts.get("failed", 0) or counts.get("error", 0):
        return []
    clean, reported = _clean_and_reported(log)
    if not clean:
        return []
    found: list[str] = []
    for entry in entries:
        if any(_same_file(entry, r) for r in reported):
            continue
        own = next((c for c in clean if _same_file(entry, c)), None)
        if own is not None and own not in found:
            found.append(own)
    return found


def codes_by_frequency(log: str) -> list[str]:
    """The rule codes the log names (`RULE`), most named first.

    Outside a file token: `test_E501.py` is a file, not the code `E501`. The kebab alternative of
    `CODE` is left out here on purpose: in a log it also matches plain words of a path or a
    command (`local-delegate`, `build-site`), and an inventory of those would tell the model
    nothing about the rules.
    """
    return [code for code, _ in code_counts(log)]


def code_counts(log: str) -> list[tuple[str, int]]:
    """The rule codes of `codes_by_frequency` with how many times the log names each one.

    The count is of mentions outside a file token, in the whole log: one per diagnostic in the
    usual formats (`path:line:col: E501 ...`, the full format of ruff, tsc), and also a code named
    in a warning line (`D203` in "D203 and D211 are incompatible"). Wave lint-counts gives these
    figures to the model of the single `long` call so that it copies them instead of counting.
    """
    pieces, last = [], 0
    for begin, end in file_spans(log):
        pieces += [log[last:begin], " "]
        last = end
    pieces.append(log[last:])
    found = RULE.findall("".join(pieces))
    counts = Counter(found)
    order: dict[str, int] = {}
    for match in found:
        order.setdefault(match, len(order))
    return [(c, counts[c]) for c in sorted(counts, key=lambda c: (-counts[c], order[c]))]


#: Diagnostic lines that carry the file and the rule code together, so the program can count per
#: file (wave lint-large-logs): ruff concise / flake8 `path:line:col: CODE`, the full format of
#: ruff (`CODE message` and `--> path:line:col` on the next line) and tsc `path(line,col): error
#: TS1234:`. Other formats (biome, eslint stylish, pytest) put the file on another line or carry no
#: code: no per-file counts for them.
_PER_FILE_FORMATS = (
    re.compile(r"(?m)^(?P<file>[^\s:]+\.\w+):\d+:\d+: (?P<code>[A-Z]{1,5}\d{2,5})\b"),
    re.compile(r"(?m)^(?P<code>[A-Z]{1,5}\d{2,5}) [^\n]*\n\s*--> (?P<file>[^\s:]+\.\w+):\d+"),
    re.compile(r"(?m)^(?P<file>[^\s(]+\.\w+)\(\d+,\d+\): error (?P<code>TS\d+):"),
)


#: #738: the name of each format of `_PER_FILE_FORMATS`, in the same order (`facts.read`).
PER_FILE_FORMAT_NAMES = ("ruff/flake8", "ruff", "tsc")


def per_file_format(log: str) -> str | None:
    """The name of the first format of `_PER_FILE_FORMATS` that `log` carries, or `None`."""
    for name, pattern in zip(PER_FILE_FORMAT_NAMES, _PER_FILE_FORMATS, strict=True):
        if pattern.search(log):
            return name
    return None


def per_file_code_counts(log: str) -> dict[str, Counter[str]] | None:
    """How many diagnostics of each rule code each file has, or `None` if the format does not say.

    Only for the formats of `_PER_FILE_FORMATS`, the first one that matches; files in order of
    their number of diagnostics (most first, ties in order of first appearance), codes the same.
    """
    for pattern in _PER_FILE_FORMATS:
        found = [(m["file"].replace("\\", "/"), m["code"]) for m in pattern.finditer(log)]
        if found:
            break
    else:
        return None
    per: dict[str, Counter[str]] = {}
    for file, code in found:
        per.setdefault(file, Counter())[code] += 1
    order = {file: index for index, file in enumerate(per)}
    ranked = sorted(per, key=lambda f: (-sum(per[f].values()), order[f]))
    return {f: Counter(dict(per[f].most_common())) for f in ranked}


class CountMismatch(NamedTuple):
    """A figure of a summary that is not the log's (`count_mismatches`, #717).

    `file` is `None` for a figure of a code given outside the entries of the files; `code` is
    `None` for the total of a file. `written` is `None` for a code the summary puts in a file the
    log does not give it (`real` is then 0).
    """

    file: str | None
    code: str | None
    written: int | None
    real: int


#: The total of an entry: `3 errores`, `1 aviso`, `2 warnings`. Its first figure counts (#641).
_TOTAL_FIGURE = re.compile(
    r"\b(\d{1,6})\s{1,3}(?:errore?s?|avisos?|errors?|warnings?|problemas?|problems?"
    r"|diagn.sticos?|hallazgos?|issues?|violaci.n(?:es)?|infracci.n(?:es)?)\b",
    re.IGNORECASE,
)
#: The figure right after a code: `E501: 2`, `E501 (2)`, `E501 ×2`, `E501 x2`, `E501 - 2`. Not a
#: location (`10:89`), a decimal, a comparison (`(101 > 88)`) or lines (`(10, 22)`, `(10 y 22)`,
#: `(10-22)`).
_AFTER_CODE = re.compile(
    r"\s{0,3}(?:[:(×x—–-]\s{0,3}|\s)(\d{1,6})"
    r"(?!\d|[.,:\-–]\d|\s{0,3}[<>/]|,\s{0,2}\d|\s{1,3}(?:y|and|a|to)\s{1,3}\d)"
)
#: The figure right before a code: `2× E501`, `2 x E501`, `2 errores de E501`, `2 avisos (E501)`.
_BEFORE_CODE = re.compile(
    r"(?<!\d)(\d{1,6})\s{0,3}(?:[×x]|(?:errore?s?|avisos?|errors?|warnings?)(?:\s{1,3}de)?)"
    r"\s{0,3}\(?\s{0,2}$"
)
#: What may sit between a total word and the code it counts: `2 errores de E501`, `2 avisos (E501)`.
_TOTAL_TO_CODE = re.compile(r"[\s`*:(]{0,6}(?:de[\s`*(]{1,4})?")
_NUMBERED = re.compile(r"\d{1,3}[.)]\s")


def _is_bullet(line: str) -> bool:
    text = line.lstrip()
    # `**Por código:**` is bold, not a bullet: under heading entries it closes the last one.
    return text.startswith(("- ", "* ", "+ ", "• ")) or _NUMBERED.match(text) is not None


def _is_paragraph(line: str) -> bool:
    """A top-level line of prose: not indented, not a bullet, a heading or bold, and not an
    introducer that ends with `:` (`Por código:` opens the summary per code)."""
    text = line.strip()
    return (
        line[0] not in " \t"
        and not _is_bullet(line)
        and not text.startswith(("#", "**", ">", "|"))
        and not text.endswith(":")
    )


def _code_figures(line: str) -> list[tuple[str, int | None]]:
    """(code, figure or `None`) of each rule code the line names, outside its file tokens."""
    pieces, last = [], 0
    for begin, end in file_spans(line):
        pieces += [line[last:begin], " " * (end - begin)]
        last = end
    pieces.append(line[last:])
    text = "".join(pieces).replace("`", " ").replace("*", " ")
    found: list[tuple[str, int | None]] = []
    for match in RULE.finditer(text):
        after = _AFTER_CODE.match(text[match.end() : match.end() + 16])
        before = _BEFORE_CODE.search(text[max(0, match.start() - 24) : match.start()])
        figure = after.group(1) if after else before.group(1) if before else None
        found.append((match.group(0), int(figure) if figure is not None else None))
    return found


def _names_other(line: str, entry: str, per_file: dict[str, Counter[str]]) -> bool:
    """Whether `line` names a file of the log other than `entry`: by its basename, or by its whole
    path when it shares the basename with `entry` (`b/core.py` in the entry of `a/core.py`)."""
    base = norm_path(entry).rsplit("/", 1)[-1]
    norm = norm_path(MARKDOWN_ESCAPE.sub(r"\1", line))
    for f in per_file:
        if _same_file(f, entry):
            continue
        if norm_path(f).rsplit("/", 1)[-1] == base:
            if norm_path(f).removeprefix("./") in norm:
                return True
        elif mentions(f, line):
            return True
    return False


def count_mismatches(answer: str, per_file: dict[str, Counter[str]]) -> list[CountMismatch]:
    """The figures of `answer` that are not those of `per_file` (`per_file_code_counts`), #717.

    In the smoke test of 0.54.0 the model gave `core.py` the F401 of `util.py`, and per-file
    counts that added up to 5 over 4 warnings. The summary is read by entries, as for the failures
    of pytest (#641): a line that starts with a file opens one (`_entry_file`); an indented line
    goes on it, and so does a bullet under an entry that is a heading. In an entry, its first total
    (`3 errores`) is compared with the file's, each code with a figure next to it (`E501 ×2`) with
    the file's count, and a code of the log the file does not have is named (a line that also names
    another file of the log is context, not part of the entry). A paragraph of prose under a heading
    entry, and a line outside the entries that names a file of the log in the middle, say nothing:
    their figures may be of that file. Outside the entries only a figure next to a code counts,
    against the whole log. A line without figures says nothing: the line of the program sits next
    to it.
    """
    answer = MARKDOWN_ESCAPE.sub(r"\1", answer)
    totals: Counter[str] = Counter()
    for counts in per_file.values():
        totals.update(counts)
    found: list[CountMismatch] = []

    def _add(item: CountMismatch) -> None:
        if item not in found:
            found.append(item)

    # The file of the current entry; "" for the entry of a file the log does not count.
    entry: str | None = None
    heading_entry = False
    for line in answer.splitlines():
        if not line.strip():
            continue
        named = _entry_file(line)
        if named is not None:
            # A basename two files of the log share (`a/core.py`, `b/core.py`) is not an entry
            # the program can tell: it says nothing about it.
            owners = [f for f in per_file if _same_file(named, f)]
            entry = owners[0] if len(owners) == 1 else ""
            heading_entry = line.lstrip().startswith(("#", "**"))
            first = _TOTAL_FIGURE.search(line) if entry else None
            if (
                entry
                and first is not None
                # `2 errores de E501` is the figure of a code (checked below), not the total.
                and RULE.match(
                    line, cast(re.Match[str], _TOTAL_TO_CODE.match(line, first.end())).end()
                )
                is None
                # `core.py y util.py: 4 avisos` is a total of both, not of this file.
                and not _names_other(line, entry, per_file)
                and int(first.group(1)) != sum(per_file[entry].values())
            ):
                _add(CountMismatch(entry, None, int(first.group(1)), sum(per_file[entry].values())))
        elif entry is not None and heading_entry and _is_paragraph(line):
            # Review of #717 (R7): a paragraph under `### file` speaks of that file in prose; the
            # program cannot tell its figures from the file's or the log's, so it says nothing,
            # nor about the bullets under it, until a heading, bold line or `…:` closes it.
            entry = ""
            continue
        elif not (line[0] in " \t" or (heading_entry and _is_bullet(line))):
            entry = None
        if entry == "":
            continue
        if entry is None:
            # Review of #717 (R7): a line that names files of the log in the middle may give the
            # figures of those files or of the whole log; only a figure that is neither warns.
            named = [f for f in per_file if mentions(f, line)]
            for code, figure in _code_figures(line):
                if code not in totals or figure is None or figure == totals[code]:
                    continue
                in_named = sum(per_file[f].get(code, 0) for f in named)
                if not named:
                    _add(CountMismatch(None, code, figure, totals[code]))
                elif figure != in_named:
                    _add(CountMismatch(None, code, figure, in_named))
            continue
        if _names_other(line, entry, per_file):
            continue
        for code, figure in _code_figures(line):
            if code not in totals:
                continue
            real = per_file[entry].get(code, 0)
            if real == 0:
                _add(CountMismatch(entry, code, None, 0))
            elif figure is not None and figure != real:
                _add(CountMismatch(entry, code, figure, real))
    return found


#: A Markdown escape (`build\_corpus.py`): the model writes it, the reader sees `_`.
MARKDOWN_ESCAPE = re.compile(r"\\([_*`-])")


def mentions(item: str, text: str) -> bool:
    r"""Whether `text` names `item`, a file (by its path or its basename) or a rule code.

    As a whole token, after removing Markdown escapes: `E501` is not named by `E5011`, and
    `build\_corpus.py` names `scripts/build_corpus.py`.
    """
    text = MARKDOWN_ESCAPE.sub(r"\1", text)
    if FILE.fullmatch(item):
        norm, path = norm_path(text), norm_path(item).removeprefix("./")
        base = path.rsplit("/", 1)[-1]
        return (
            path in norm
            or re.search(r"(?<![\w.-])" + re.escape(base) + r"(?!\w)", norm) is not None
        )
    return re.search(r"(?<![\w-])" + re.escape(item) + r"(?![\w-])", text) is not None


def not_mentioned(
    answer: str, log: str, limit: int = 10, files: list[str] | None = None
) -> list[str]:
    """The most named files and rule codes of `log` (up to `limit` of each) that `answer` omits.

    B2e, fallback decided by the user on 2026-10-17: in the chunked `local_lint_summary` the
    program, not the model, lists what of the inventory the summary left out. With `files` (issue
    #641: the files with failures of a pytest log) only those files are checked, not every file
    the log names: a clean file a summary leaves out is left out on purpose.
    """
    named = reported_files(log) if files is None else files
    items = named[:limit] + codes_by_frequency(log)[:limit]
    return [item for item in items if not mentions(item, answer)]


#: A folder the summary names alone, ending in a slash (`projects/knowledge/`), issue #690. Not
#: the folders of a file path (the lookahead), which the check of the full path covers.
_FOLDER = re.compile(r"(?<![\w.~/-])(?:[\w.~-]+/)+(?![\w.~/-])")


def _log_carries(norm_log: str, path: str, *, folder: bool) -> bool:
    """Whether `norm_log` holds `path` (both `norm_path`) starting at a folder boundary."""
    tail = "" if folder else r"(?![\w-]|\.\w)"
    return re.search(r"(?<![\w.~-])" + re.escape(path) + tail, norm_log) is not None


def _is_folder_name(path: str) -> bool:
    """Whether a `_FOLDER` match (normalized) reads as a folder, not as prose (review of #709).

    `w/` in "falla w/ timeout" is one letter, and `github.com/org/repo/` a domain without its
    scheme, which `URL` does not cover: neither is a folder the summary made up.
    """
    first, _, more = path.partition("/")
    if not more and len(first) < 2:
        return False
    return not ("." in first.strip(".") and not first.startswith("."))


def invented_files(answer: str, log: str, limit: int = 10) -> list[str]:
    """The files and folders `answer` names that `log` never names (up to `limit`).

    The reverse of `not_mentioned` (issue #525): a summary that names a file the log does not
    carry made it up. Files first, most named first, then folders in order of appearance.

    Issue #690: a path with folders must be in the log as it is, at a folder boundary (an
    absolute path of the log holds its relative tail); before, any file whose basename the log
    carries passed, and `projects/knowledge/glossary.md` over a log with `knowledge/glossary.md`
    got no warning. A bare basename is still matched as `mentions` does. A folder the answer
    names alone (`### projects/knowledge/`) must be in the log too. What is inside a URL is
    neither a file nor a folder.
    """
    answer = MARKDOWN_ESCAPE.sub(r"\1", answer)
    norm_log = norm_path(log)
    invented = []
    for file in files_by_frequency(answer):
        path = norm_path(file).removeprefix("./")
        carried = _log_carries(norm_log, path, folder=False) if "/" in path else mentions(file, log)
        if not carried:
            invented.append(file)
    text = URL.sub(lambda m: " " * len(m.group()), answer).replace("\\", "/")
    folders: dict[str, None] = {}
    for match in _FOLDER.finditer(text):
        folder = match.group()
        path = norm_path(folder)
        while path.startswith(("./", "../")):
            path = path.split("/", 1)[1]
        if (
            path
            and path != "~/"
            and _is_folder_name(path)
            and not _log_carries(norm_log, path, folder=True)
        ):
            folders.setdefault(folder, None)
    return (invented + list(folders))[:limit]


# --- Input with nothing to summarize (issue #525) ---------------------------------------------
# A clean linter run gives `[]` (ruff, pylint), an empty output (tsc) or one summary line ("All
# checks passed!"). With such an input the small model of the `mechanical` role wrote errors in
# files that do not exist (`src/main.js`, `tests/main.test.js`): it got a "summarize these errors"
# order and an empty body, and filled it with a typical example. The program now tells these
# inputs apart BEFORE the model, so there is no prompt to fill.

#: An ANSI colour sequence, which a CLI writes around "✔ No problems" when it thinks it is a tty.
_ANSI = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")

#: One line that says a run found nothing, as the usual tools write it: ESLint/Biome "No problems
#: found" or "0 problems", ruff "All checks passed!", tsc/pyright "Found 0 errors" or "0 errors,
#: 0 warnings, 0 informations", mypy "Success: no issues found in N source files", Biome
#: "Checked N files in Xms. No fixes applied.". A line with a non-zero figure never matches.
CLEAN_LINE = re.compile(
    r"(?i)\s*(?:[✔✓√]\s*)?(?:"
    r"no problems(?: found)?"
    r"|0 problems?(?: \(0 errors?, 0 warnings?\))?"
    r"|all checks passed"
    r"|(?:found )?0 errors?(?:,? (?:and )?0 warnings?)?"
    r"(?:,? (?:and )?0 (?:informations?|infos?|notes?))?(?: in \d+ files?)?"
    r"|success: no issues found in \d+ source files?"
    r"|no issues found"
    r"|checked \d+ files? in [\d.]+\s*m?s\.? no fixes (?:applied|needed)"
    r")[.!]?\s*"
)

#: The summary line of a pytest run where everything passed (`=== 42 passed in 3.21s ===`, or the
#: bare `42 passed in 3.21s` of `-q`). Skipped and deselected tests are not findings; warnings,
#: failures, errors and xfail/xpass are, so a summary that names them does not match.
_PYTEST_ALL_PASSED = re.compile(
    r"(?m)^(?:=+ )?(\d+ passed(?:, \d+ (?:skipped|deselected))*"
    r"(?: in [\d.]+s(?: \([^)\n]*\))?)?)(?: =+)?[ \t]*$"
)

#: What makes a pytest log not clean even with a "passed" line: a failure, an error, a traceback,
#: a section of failures, errors or warnings, or a count of any of them.
_PYTEST_PROBLEM = re.compile(
    r"(?m)^(?:FAILED|ERROR)\b|^E\s|Traceback \(most recent call last\)"
    r"|^=+ (?:FAILURES|ERRORS|warnings summary)\b"
    r"|\b\d+ (?:failed|errors?|warnings?|xfailed|xpassed)\b"
)

#: The keys under which a JSON report lists its diagnostics (ESLint `messages`, stylelint
#: `warnings`, Biome `diagnostics`, Semgrep/Bandit `results` and `errors`, RuboCop `files` and
#: `offenses`). A JSON object with none of them is not recognised: it goes to the model.
_DIAGNOSTIC_KEYS = frozenset(
    {
        "messages",
        "warnings",
        "errors",
        "diagnostics",
        "issues",
        "results",
        "violations",
        "offenses",
        "problems",
        "findings",
        "files",
    }
)

_FINDING_WORD = re.compile(r"error|warning|offense|issue|problem|violation", re.IGNORECASE)
_COUNT_SUFFIX = re.compile(r"count", re.IGNORECASE)


def is_finding_counter(key: str) -> bool:
    """A counter of findings in a JSON report (`errorCount`, `fatalErrorCount`, `offense_count`).

    Same verdict as `re.fullmatch(r"(?i).*(?:error|warning|offense|issue|problem|violation).*count",
    key)` (the reference regex lives in the tests), in linear time: a JSON key is untrusted input.

    The `.*` of the pattern takes no line break, so the key holds none; it ends in `count`, and a
    word of the list comes before that suffix. The fullmatch backtracked in quadratic time.
    """
    size = len(key) - 5
    return (
        size >= 0
        and "\n" not in key
        and _COUNT_SUFFIX.fullmatch(key, size) is not None
        and _FINDING_WORD.search(key, 0, size) is not None
    )


def _is_number(value: object) -> bool:
    return isinstance(value, int | float) and not isinstance(value, bool)


def _json_list_is_clean(items: list) -> bool:
    """Whether every item of a JSON list is a report entry with no diagnostics (`[]` is)."""
    return all(isinstance(item, dict) and _json_object_is_clean(item) for item in items)


def _json_object_is_clean(obj: dict) -> bool:
    """Whether a JSON object is a report entry with no diagnostics.

    It must carry at least one key of `_DIAGNOSTIC_KEYS`, each one empty, a list of entries that
    are clean themselves, or the number 0; no finding counter above 0 and no `errored: true`.
    Anything else (a string, a list with one message) counts as content.
    """
    if obj.get("errored") is True:
        return False
    if any(is_finding_counter(k) and _is_number(v) and v for k, v in obj.items()):
        return False
    present = [key for key in obj if key in _DIAGNOSTIC_KEYS]
    if not present:
        return False
    for key in present:
        value = obj[key]
        if isinstance(value, list):
            clean = _json_list_is_clean(value)
        elif isinstance(value, dict):
            clean = not value or _json_object_is_clean(value)
        else:
            clean = _is_number(value) and value == 0
        if not clean:
            return False
    return True


def _json_is_clean(text: str) -> bool:
    """Whether `text` is a JSON report with nothing in it: `[]`, `{}`, `null`, or entries with no
    diagnostics (`[{"filePath": ..., "messages": []}]`, `{"results": [], "errors": []}`)."""
    try:
        data = json.loads(text)
    except ValueError:
        return False
    if data is None:
        return True
    if isinstance(data, list):
        return _json_list_is_clean(data)
    if isinstance(data, dict):
        return not data or _json_object_is_clean(data)
    return False


#: T86, H3: what a run says when it died or was cut, which no figure line would show. The one list
#: of the program's two "clean log" decisions (`clean_verdict` here and `facts.is_clean_run`).
_CRASH_WORD = re.compile(
    r"\b(?:segmentation fault|killed|timed out|assertionerror)\b|\bnpm err!", re.IGNORECASE
)

#: A line of a run that is not a plain passing test: a word of trouble. Fixed words, bounded.
_PROBLEM_WORD = re.compile(
    r"\b(?:warn[a-z]{0,10}|error[a-z]{0,10}|fail[a-z]{0,10}|traceback|exception|deprecat[a-z]{0,10}"
    r"|skip[a-z]{0,10}|fatal|panic)\b",
    re.IGNORECASE,
)


def has_crash_word(text: str) -> bool:
    """Whether `text` says the run crashed, was killed or timed out (T86, H3)."""
    return _CRASH_WORD.search(text) is not None


def line_has_trouble(line: str) -> bool:
    """Whether a line of a log carries a word of trouble (T86, H3: shared by both clean checks)."""
    return _PROBLEM_WORD.search(line) is not None or _CRASH_WORD.search(line) is not None


def clean_verdict(log: str) -> str | None:
    """Whether `log` carries nothing to summarize, decided by the program (issue #525).

    `None` when the log may carry diagnostics: it goes to the model as always. Otherwise the
    line(s) of the log that say the run was clean (`"All checks passed!"`, `"42 passed in
    3.21s"`), or `""` when the log says nothing at all (empty, only whitespace, or a JSON report
    with no diagnostics). Conservative on purpose: a line it does not know, or any figure above
    zero, sends the log to the model.
    """
    text = _ANSI.sub("", log).strip()
    if not text:
        return ""
    if has_crash_word(text):
        return None
    if text[0] in "[{" or text == "null":
        return "" if _json_is_clean(text) else None
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    if all(CLEAN_LINE.fullmatch(line) for line in lines):
        return "; ".join(lines)
    passed = _PYTEST_ALL_PASSED.findall(text)
    if len(passed) == 1 and not _PYTEST_PROBLEM.search(text):
        return passed[0]
    return None


# --- The failures of a pytest log (issue #641) --------------------------------------------------
# With the output of a pytest run of 24 files (1 failed, 660 passed) the summary gave a second
# failure in a file that only appears CITED in the assertion message of the one failure, and one
# "no errors" line per clean file until `max_tokens` cut it. The model got the list of every file
# the log names, the cited one first (it is the most named). The program now reads the failures
# from the log, so that the model gets them as facts and its answer is checked against them.
# Line by line with `str` methods: the input is not trusted, and no pattern here backtracks.


class PytestFailure(NamedTuple):
    """One failing test of a pytest log: a `FAILED` or `ERROR` line of its short summary."""

    #: `"FAILED"` or `"ERROR"`.
    kind: str
    #: The node id, with forward slashes (`tests/test_api.py::TestUsers::test_create`).
    node: str
    #: The file of the node (`tests/test_api.py`).
    file: str
    #: The `file:line` of its traceback, in the node's file when the traceback passes through it,
    #: else where the exception was raised; `None` when the log has no traceback for it.
    location: str | None


#: What may come before `FAILED`/`ERROR` on a line of `pytest -v -n N`: `[gw0] [ 50%] `.
_XDIST_PREFIX_CHARS = frozenset("[]gw0123456789% ")
#: The words of the results line of pytest (`2 failed, 36 passed, 2 errors in 1.92s`).
_RESULT_WORDS = frozenset(
    {
        "failed",
        "passed",
        "skipped",
        "deselected",
        "xfailed",
        "xpassed",
        "error",
        "errors",
        "warning",
        "warnings",
        "rerun",
    }
)


def _node_file(node: str) -> str | None:
    """The file of a node id, when the part before `::` is one whole file token."""
    path = node.split("::", 1)[0]
    return path if path and file_spans(path) == [(0, len(path))] else None


def _summary_entry(line: str) -> tuple[str, str, str] | None:
    """`(kind, node, file)` of a `FAILED <node> - <message>` (or `ERROR`) line, else `None`."""
    for kind in ("FAILED", "ERROR"):
        at = line.find(kind + " ")
        if at == -1:
            continue
        if at > 0 and (line[at - 1] != " " or not set(line[:at]) <= _XDIST_PREFIX_CHARS):
            continue
        node = line[at + len(kind) + 1 :].split(" - ", 1)[0].strip().replace("\\", "/")
        file = _node_file(node)
        if file is not None:
            return kind, node, file
    return None


def _pytest_counts(lines: list[str]) -> dict[str, int] | None:
    """The figures of the last results line of pytest (`1 failed, 660 passed in 48.17s`)."""
    for line in reversed(lines):
        head, sep, tail = line.strip().strip("=").strip().rpartition(" in ")
        if not sep or not tail[:1].isdigit():
            continue
        counts: dict[str, int] = {}
        for part in head.split(", "):
            figure, _, word = part.partition(" ")
            if not figure.isdigit() or word not in _RESULT_WORDS:
                break
            counts["error" if word == "errors" else word] = int(figure)
        else:
            if counts:
                return counts
    return None


def _same_file(a: str, b: str) -> bool:
    """Whether two spellings name the same file: equal, or one a path suffix of the other."""
    a, b = norm_path(a).removeprefix("./"), norm_path(b).removeprefix("./")
    return a == b or a.endswith("/" + b) or b.endswith("/" + a)


def _sections(lines: list[str]) -> dict[str, tuple[int, int]]:
    """The failure sections of the log by title (`____ test_x ____`): `title -> (start, end)`."""
    found: dict[str, tuple[int, int]] = {}
    title, start = None, 0
    for index, line in enumerate(lines):
        text = line.strip()
        header = len(text) > 2 and text[0] == "_" and text[-1] == "_" and " " in text
        if header or text.startswith("="):
            if title is not None:
                found.setdefault(title, (start, index))
            title = text.strip("_").strip().replace("\\", "/") if header else None
            start = index + 1
    if title is not None:
        found.setdefault(title, (start, len(lines)))
    return found


def _locations(lines: list[str]) -> list[tuple[str, str]]:
    """The `(path, line)` of the traceback lines that start a line: `tests/x.py:31: in test_x`."""
    found = []
    for line in lines:
        if not line or line[0] in " \t>" or line.startswith("E "):
            continue
        path, sep, figure = line.split(": ", 1)[0].rpartition(":")
        if sep and path and figure.isdigit():
            found.append((path.replace("\\", "/"), figure))
    return found


def _section_titles(kind: str, node: str, file: str) -> list[str]:
    """The titles pytest gives the section of a failure (`TestUsers.test_create`)."""
    if "::" not in node:
        return [f"ERROR collecting {file}"]
    name = ".".join(node.split("::")[1:])
    if kind == "ERROR":
        return [f"ERROR at setup of {name}", f"ERROR at teardown of {name}", name]
    return [name]


def _location(
    lines: list[str], sections: dict[str, tuple[int, int]], kind: str, node: str, file: str
) -> str | None:
    """The `file:line` of the traceback of one failure (`PytestFailure.location`)."""
    for title in _section_titles(kind, node, file):
        if title in sections:
            start, end = sections[title]
            found = _locations(lines[start:end])
            own = [figure for path, figure in found if _same_file(path, file)]
            if own:
                return f"{file}:{own[-1]}"
            if found:
                return f"{found[-1][0]}:{found[-1][1]}"
            return None
    return None


def pytest_failures(log: str) -> list[PytestFailure]:
    """The failing tests of a pytest log, read by the program (issue #641), or `[]`.

    From the `FAILED`/`ERROR` lines of the short test summary (also the per-test lines of
    `pytest -v -n N`), each node once, in order. Only a log with a results line of pytest or a
    short test summary counts, and when the results line gives figures the lines must add up to
    them: a cut summary is not the list of failures, and it gives `[]` (the model then goes as
    before). Linear in the size of the log.
    """
    lines = _ANSI.sub("", log).splitlines()
    counts = _pytest_counts(lines)
    if counts is None and not any("short test summary info" in line for line in lines):
        return []
    entries: dict[str, tuple[str, str, str]] = {}
    for line in lines:
        entry = _summary_entry(line)
        if entry is not None and entry[1] not in entries:
            entries[entry[1]] = entry
    if counts is not None:
        failed = sum(1 for kind, _, _ in entries.values() if kind == "FAILED")
        errors = len(entries) - failed
        if failed != counts.get("failed", 0) or errors != counts.get("error", 0):
            return []
    sections = _sections(lines)
    return [
        PytestFailure(kind, node, file, _location(lines, sections, kind, node, file))
        for kind, node, file in entries.values()
    ]


class FailureMismatch(NamedTuple):
    """Where a summary of a pytest log does not match its failures (`failure_mismatch`)."""

    #: Files the summary gives an entry to that have no failure (a cited file, a clean one).
    phantom: list[str]
    #: Files with failures the summary does not name.
    missing: list[str]
    #: Files with failures whose entry gives another number of failures (its first figure).
    miscounted: list[str]


#: A figure of failures in an entry: `6 errores`, `2 fallos`, `1 failed`, `3 tests fallidos`. One
#: start per run of digits (`\b`), and each part is bounded: linear on a line.
_FAILURE_FIGURE = re.compile(
    r"\b(\d+)\s+(?:(?:tests?|pruebas?)\s+)?(?:fall|error|fail)", re.IGNORECASE
)
_ENTRY_LABELS = ("archivo:", "fichero:", "file:")


def _entry_file(line: str) -> str | None:
    """The file a line of a summary is the entry of, or `None`.

    A top-level line (not indented) whose text, past the bullet, numbering, emphasis and an
    "Archivo:" label, starts with a file. A file followed by `:<line>` is a cited location, not an
    entry; a file further along the line, or on an indented sub-item, is context of the entry.
    """
    if not line or line[0] in " \t":
        return None
    text = line.lstrip("#>|-*+• ")
    digits = len(text) - len(text.lstrip("0123456789"))
    if digits and text[digits : digits + 1] in (".", ")"):
        text = text[digits + 1 :]
    text = text.lstrip("*` ")
    for label in _ENTRY_LABELS:
        if text[: len(label)].lower() == label:
            text = text[len(label) :].lstrip("*` ")
            break
    spans = file_spans(text[:512])
    if not spans or spans[0][0] != 0:
        return None
    end = spans[0][1]
    if text[end : end + 1] == ":" and text[end + 1 : end + 2].isdigit():
        return None
    return text[:end].replace("\\", "/")


def failure_mismatch(answer: str, failures: list[PytestFailure]) -> FailureMismatch:
    """Where `answer` does not match `failures`, the failures the program read (issue #641)."""
    answer = MARKDOWN_ESCAPE.sub(r"\1", answer)
    failing: list[str] = []
    for failure in failures:
        if not any(_same_file(failure.file, f) for f in failing):
            failing.append(failure.file)
    phantom: list[str] = []
    miscounted: list[str] = []
    for line in answer.splitlines():
        entry = _entry_file(line)
        if entry is None:
            continue
        own = [f for f in failing if _same_file(entry, f)]
        if not own:
            if not any(_same_file(entry, p) for p in phantom):
                phantom.append(entry)
            continue
        # The first figure of the entry is its count of failures; a later one is part of the
        # description ("1 fallo ... Se identificaron 3 errores: propias, ..." live, 2026-11-10).
        real = sum(1 for failure in failures if _same_file(failure.file, own[0]))
        first = _FAILURE_FIGURE.search(line)
        if first is not None and int(first.group(1)) != real and own[0] not in miscounted:
            miscounted.append(own[0])
    missing = [file for file in failing if not mentions(file, answer)]
    return FailureMismatch(phantom, missing, miscounted)
