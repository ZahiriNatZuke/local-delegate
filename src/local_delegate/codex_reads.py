"""codex_reads.py — the read summary and the write guard of Codex (#670).

One ``PreToolUse`` hook (``codex-tool-guard``, an entry of `codex_hooks.SPECS`) ports what the
Claude Code read mod (``mod/read.js``, ``readOnToolCall``) does, through the only door Codex CLI
0.169.0 opens for it. In ``openai/codex`` at ``rust-v0.169.0`` (paths under ``codex-rs/``):

- a ``PreToolUse`` handler that prints ``permissionDecision: "deny"`` stops the tool before it
  runs (``core/src/tools/registry.rs``, ``apply_pre_tool_use``) and the model gets
  ``"Command blocked by PreToolUse hook: {reason}. Command: {command}"``
  (``core/src/hook_runtime.rs``). So a large prose read by shell is answered with its summary as
  the reason: the file is never read and its text never enters the context;
- ``PostToolUse`` cannot stand in for a shell result (``updatedMCPToolOutput`` is unsupported and
  fails open, ``hooks/src/events/post_tool_use.rs``), and by then the read has already run;
- ``additionalContext`` without a decision is kept: that is the note for a large MCP read.

What this hook does, in the mod's order: a write (``apply_patch``, a shell write) on a file this
agent only read summarized is denied; a whole read of large prose is summarized; ranges add up and
the one that takes the reads of a file to 80 % of its lines is summarized; code, config, data,
small files and short files pass literally, and a literal read lifts the guard. Anything that fails
(no backend, an empty, cut or backgrounded summary, a bug) lets the call through.

A shell write is what the shared classifier sees (``>``, ``tee``, ``sed -i``, ``cp``, ``mv``,
``Set-Content``…) plus what Codex on Windows uses (issue #724, `shell_writes`): the .NET API of
``[IO.File]``, ``New-Item -Value``, ``Clear-Content``, ``Tee-Object``, a path in a variable set to
one literal, commands in a ``{ … }`` block or wrapped in ``cmd /c``, ``bash -c`` or
``powershell -Command``. A path that cannot be known without running the command names nothing
and the write passes (the list is in ``docs/wiki/Integration-install.md``).

The state is per session and per agent (the main thread, or each subagent's ``agent_id``), an
append-only log of paths and line ranges in ``LOG_DIR/codex-read/<session_id>.jsonl``: no content.
"""

from __future__ import annotations

import json
import math
import os
import re
import sys
import threading
import time
import urllib.error
import urllib.request
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from types import ModuleType
from typing import cast

NAME = "codex-tool-guard"
EVENT = "PreToolUse"

#: What Codex matches the hook against (``hooks/src/engine/matcher.rs``: a regex, not anchored,
#: since it has characters besides ``[A-Za-z0-9_|]``): the shell, ``apply_patch`` and the MCP tools
#: whose name reads a file (the words of ``read_classifier._MCP_READ``).
MATCHER = (
    r"^(Bash|apply_patch)$"
    r"|^mcp__.+__(?i:(.*_)?(read|get_file|file_contents|get_note|convert_to_markdown|get_page"
    r"|fetch_file|cat))"
)

#: The handler's ``timeout`` in ``hooks.json``: above the summary's own plazo, so the summary is cut
#: by us (and the read passes) before Codex marks the hook as failed (which also lets it pass).
HOOK_TIMEOUT_S = 180
SUMMARY_TIMEOUT_S = 150

#: The mod's constants (``read.js``): ranges that reach this share count as reading it whole.
WHOLE_SHARE = 0.8
SHORT_LINES = 200
SHORT_BYTES = 32 * 1024

#: How the hook introduces itself to the daemon: rows of the usage log with this client are
#: Codex's, out of the Claude cost (`attribution.NON_CLAUDE_CLIENTS`).
CLIENT_NAME = "local-delegate-codex-read"
SUMMARY_TOOL = "local_summarize"
MCP_PROTOCOL_VERSION = "2025-06-18"

STATE_DIR = "codex-read"
#: A session log nobody touched this long goes when another session starts (issue #707). Resuming
#: a session older than that starts without its guard, which fails open like the rest of the hook.
STATE_MAX_AGE_S = 30 * 86400
MAIN_SCOPE = "main"
_SESSION_ID = re.compile(r"[A-Za-z0-9_-]{1,128}")

#: What makes a summary not one (``read.js``, ``readSummarize``, issue #631).
ERROR_PREFIX = "[local-delegate error]"
BACKGROUNDED = re.compile(
    r'^MCP tool "[^"\n]*" (?:is still running after \d+s\. It )?was moved to the background as task '
)
#: The server's warnings of a cut output or of an input not read whole (`mcp.json`, es and en).
TRUNCATION_KEYS = (
    "mcp.warning.output_truncated",
    "mcp.warning.output_trimmed",
    "mcp.warning.output_truncated_calls",
    "mcp.warning.time_budget",
    "mcp.warning.time_budget_retries",
)

#: The rest of the line, greedy: a lazy ``(.+?)`` before ``\s*$`` backtracked over every blank and
#: took quadratic time (issue #706). ``.strip()`` takes the blanks and the ``\r`` of a CRLF line.
#: Blanks before the header count too: a parser that trims the line would still apply it.
_PATCH_PATH = re.compile(
    r"^[ \t]*\*\*\* (?:(?:Add|Update|Delete) File|Move to): ([^\n]*)$", re.MULTILINE
)
_PATCH_BEGIN = "*** Begin Patch"

Summarize = Callable[[str], "str | None"]


# --- The state ------------------------------------------------------------------------------------
@dataclass
class FileReads:
    whole: bool = False
    ranges: list[tuple[int, int | None]] = field(default_factory=list)


@dataclass
class ScopeState:
    guard: set[str] = field(default_factory=set)
    files: dict[str, FileReads] = field(default_factory=dict)

    def file(self, key: str) -> FileReads:
        return self.files.setdefault(key, FileReads())


def state_path(session_id: object, log_dir: Path) -> Path | None:
    """The session's log, or ``None`` for an id that cannot name a file (then nothing is kept)."""
    if not isinstance(session_id, str) or not _SESSION_ID.fullmatch(session_id):
        return None
    return Path(log_dir) / STATE_DIR / f"{session_id}.jsonl"


def load_scope(path: Path, scope: str) -> ScopeState:
    """What ``scope`` did in the session, folded from the log. Unreadable lines are skipped."""
    state = ScopeState()
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return state
    for line in lines:
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if not isinstance(event, dict) or event.get("scope") != scope:
            continue
        key, op = event.get("path"), event.get("op")
        if not isinstance(key, str):
            continue
        if op == "guard":
            state.guard.add(key)
            continue
        state.guard.discard(key)
        if op == "whole":
            state.file(key).whole = True
        elif op == "range":
            span = _span(event.get("range"))
            if span is not None:
                state.file(key).ranges.append(span)
    return state


def _record(common: ModuleType, path: Path, scope: str, op: str, key: str, span=None) -> None:
    """One event, appended under the file lock (several subagents may write at once)."""
    event: dict = {"scope": scope, "op": op, "path": key}
    if span is not None:
        event["range"] = list(span)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        if not path.exists():
            _prune(path)
        common.append_line(path, json.dumps(event, ensure_ascii=False))
    except OSError:
        pass  # the guard is lost for this file, the read itself is not affected


def _prune(keep: Path) -> None:
    """Delete the session logs nobody touched in `STATE_MAX_AGE_S`, once per new session: only
    regular ``*.jsonl`` files of the folder, never a link and never ``keep`` (this session's)."""
    limit = time.time() - STATE_MAX_AGE_S
    try:
        found = list(keep.parent.glob("*.jsonl"))
    except OSError:
        return
    for item in found:
        try:
            if item == keep or item.is_symlink() or not item.is_file():
                continue
            if item.stat().st_mtime < limit:
                item.unlink()
        except OSError:
            continue  # in use or already gone: the next new session tries again


def file_key(path: str) -> str:
    """A path as the state keeps it: forward slashes, and case-folded on Windows (``readNormalize``)."""
    key = path.replace("\\", "/")
    return key.lower() if sys.platform == "win32" else key


# --- Lines and coverage (``read.js``: ``readCoverage``, ``readLiteralBudget``, ``readShortFile``) --
def _span(value: object) -> tuple[int, int | None] | None:
    if not isinstance(value, (list, tuple)) or len(value) != 2:
        return None
    start, end = value
    if isinstance(start, bool) or not isinstance(start, int):
        return None
    if end is not None and (isinstance(end, bool) or not isinstance(end, int)):
        return None
    return start, end


def coverage(ranges: Sequence[tuple[int, int | None]], total: int) -> float:
    """The share of the ``total`` lines that ``ranges`` (1-based, end ``None`` = to the end) cover."""
    if total <= 0:
        return 0.0
    spans = sorted(
        (max(1, a), min(total, total if b is None else b))
        for a, b in ranges
        if min(total, total if b is None else b) >= max(1, a)
    )
    covered = reach = 0
    for a, b in spans:
        start = max(a, reach + 1)
        if b >= start:
            covered += b - start + 1
            reach = b
    return covered / total


def counted_span(count: tuple[str, int] | None, total: int) -> tuple[int, int | None] | None:
    """The lines of a file of ``total`` that a ``read_classifier.Access.count`` brings."""
    if count is None:
        return None
    name, n = count
    if name == "tail":
        return max(1, total - n + 1), None
    return (max(1, n), None) if name == "from" else (1, n)


def reaches_whole(access, path: str) -> bool:
    """Does the count of ``access`` (``tail -n 5000``, ``Get-Content -Tail 5000``) reach the share
    that counts as reading ``path`` whole? Not through a pipe, which may keep only a part."""
    if access.count is None or access.via.endswith("_pipe"):
        return False
    total = count_lines(path) or 0
    span = counted_span(access.count, total)
    return span is not None and coverage([span], total) >= WHOLE_SHARE


def literal_budget(total: int) -> int:
    """The most lines of a file that can be read literally in a session (one short of the share)."""
    if total <= 0:
        return 0
    return max(0, math.ceil(total * WHOLE_SHARE - 1e-9) - 1)


def short_file(total: int | None, size: int | None) -> bool:
    return bool(total) and total <= SHORT_LINES and isinstance(size, int) and size < SHORT_BYTES


def count_lines(path: str) -> int | None:
    """The file's line count now (its text is never shown), or ``None`` when it cannot be read."""
    try:
        data = Path(path).read_bytes()
    except OSError:
        return None
    lines = data.count(b"\n") + (0 if data.endswith(b"\n") or not data else 1)
    return max(lines, 1)


# --- Summaries ------------------------------------------------------------------------------------
def _truncation_marks() -> tuple[str, ...]:
    """The fixed start of each warning of `TRUNCATION_KEYS`, in every language of the catalog."""
    marks: list[str] = []
    folder = Path(__file__).resolve().parent / "resources" / "i18n"
    for catalog in sorted(folder.glob("*/mcp.json")):
        try:
            texts = json.loads(catalog.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        for key in TRUNCATION_KEYS:
            text = texts.get(key) if isinstance(texts, dict) else None
            if isinstance(text, str):
                head = text.split("{", 1)[0].strip()
                if len(head) >= 12:
                    marks.append(head)
    return tuple(marks)


def valid_summary(text: object) -> bool:
    """A summary that can stand in for the file: not empty, not an error, not the notice of a call
    moved to the background, and not cut (a cut summary would hide the rest of the file)."""
    if not isinstance(text, str) or not text.strip():
        return False
    stripped = text.lstrip()
    if stripped.startswith(ERROR_PREFIX) or BACKGROUNDED.match(stripped):
        return False
    return not any(mark in text for mark in _truncation_marks())


class _McpError(Exception):
    pass


class DaemonClient:
    """A minimal MCP client of the daemon's ``/mcp`` (streamable HTTP), only for one tool call."""

    def __init__(self, url: str, token: str, timeout: float) -> None:
        self.url = url
        self.token = token
        self.timeout = timeout
        self.session: str | None = None
        self.protocol = MCP_PROTOCOL_VERSION
        # No proxy: the daemon is local, and a `HTTP_PROXY` of the session must not see the token.
        self._opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    def _headers(self) -> dict[str, str]:
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
            "MCP-Protocol-Version": self.protocol,
        }
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        if self.session:
            headers["Mcp-Session-Id"] = self.session
        return headers

    def _send(self, body: dict | None, method: str = "POST") -> dict | None:
        data = None if body is None else json.dumps(body).encode("utf-8")
        request = urllib.request.Request(
            self.url, data=data, method=method, headers=self._headers()
        )
        with self._opener.open(request, timeout=self.timeout) as response:
            session = response.headers.get("Mcp-Session-Id")
            if session:
                self.session = session
            if body is None or "id" not in body:
                return None
            kind = (response.headers.get("Content-Type") or "").split(";", 1)[0].strip().lower()
            raw = response.read().decode("utf-8", "replace")
        return _reply(raw, kind, body["id"])

    def call(self, tool: str, arguments: dict) -> dict:
        init = self._send(
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {
                    "protocolVersion": MCP_PROTOCOL_VERSION,
                    "capabilities": {},
                    "clientInfo": {"name": CLIENT_NAME, "version": _version()},
                },
            }
        )
        version = (init or {}).get("result", {}).get("protocolVersion")
        if isinstance(version, str) and version:
            self.protocol = version
        self._send({"jsonrpc": "2.0", "method": "notifications/initialized"})
        try:
            answer = self._send(
                {
                    "jsonrpc": "2.0",
                    "id": 2,
                    "method": "tools/call",
                    "params": {"name": tool, "arguments": arguments},
                }
            )
        finally:
            self.close()
        if not isinstance(answer, dict) or not isinstance(answer.get("result"), dict):
            raise _McpError
        return answer["result"]

    def close(self) -> None:
        if not self.session:
            return
        try:
            self._send(None, method="DELETE")
        except (OSError, urllib.error.URLError, ValueError):
            # Closing the session is a courtesy to the daemon, which also expires it on its own:
            # the answer is already in hand, so a failed DELETE must not turn it into a failure.
            return


def _version() -> str:
    try:
        from .version import __version__

        return str(__version__)
    except Exception:
        return "0"


def _reply(raw: str, kind: str, wanted: object) -> dict | None:
    """The JSON-RPC message that answers ``wanted``, from a JSON body or an SSE stream."""
    messages: list[object] = []
    if kind == "text/event-stream":
        data: list[str] = []
        for line in [*raw.splitlines(), ""]:
            if line.startswith("data:"):
                data.append(line[5:].lstrip())
            elif not line.strip() and data:
                event = "\n".join(data)
                data = []
                try:
                    messages.append(json.loads(event))
                except ValueError:
                    # An SSE event that is not JSON (a keep-alive, a comment) is not the answer:
                    # skip it and keep looking for the message with the wanted id.
                    continue
    else:
        try:
            messages.append(json.loads(raw))
        except ValueError:
            return None
    for message in messages:
        candidates = message if isinstance(message, list) else [message]
        for item in candidates:
            if isinstance(item, dict) and item.get("id") == wanted:
                return item
    return None


def result_text(result: dict) -> str | None:
    """The text of a ``tools/call`` result, or ``None`` for an error result."""
    if result.get("isError"):
        return None
    content = result.get("content")
    if not isinstance(content, list):
        return None
    texts = [
        item["text"]
        for item in content
        if isinstance(item, dict)
        and item.get("type") == "text"
        and isinstance(item.get("text"), str)
    ]
    return "\n".join(texts) if texts else None


def daemon_summarize(
    path: str,
    *,
    url: str | None = None,
    token: str | None = None,
    timeout: float = SUMMARY_TIMEOUT_S,
) -> str | None:
    """``local_summarize`` of ``path`` through the daemon, or ``None`` on any failure.

    ``timeout`` bounds the whole exchange, not each socket operation (issue #707): the call runs in
    a daemon thread, and one still talking to the daemon when the time is up is left behind (the
    hook process prints its answer and exits right after)."""
    box: dict[str, str | None] = {}

    def work() -> None:
        try:
            daemon = url
            if daemon is None:
                from .desktop_bridge import daemon_url

                daemon = daemon_url()
            secret = token
            if secret is None:
                from . import port_identity, token_source

                secret = port_identity.identify(daemon, [token_source.web_token()], timeout)[1]
            result = DaemonClient(daemon, secret, timeout).call(SUMMARY_TOOL, {"path": path})
            box["text"] = result_text(result)
        except Exception:
            box["text"] = None

    worker = threading.Thread(target=work, name="codex-read-summary", daemon=True)
    worker.start()
    worker.join(timeout)
    if worker.is_alive():
        return None
    return box.get("text")


# --- The decision ---------------------------------------------------------------------------------
def _deny(reason: str) -> dict:
    return {
        "hookSpecificOutput": {
            "hookEventName": EVENT,
            "permissionDecision": "deny",
            "permissionDecisionReason": reason,
        }
    }


def _note(text: str) -> dict:
    return {"hookSpecificOutput": {"hookEventName": EVENT, "additionalContext": text}}


def _shell_tool() -> str:
    """The tool name the classifier gets for Codex's shell: empty on Windows, where Codex's shell
    is PowerShell, so its own verbs (``type``, ``gc``) count too; ``Bash`` elsewhere."""
    return "" if sys.platform == "win32" else "Bash"


_CD_VERBS = frozenset({"cd", "set-location", "pushd", "sl"})
#: What moves the location for the writes of the guard (`read_parts` keeps `_CD_VERBS`).
_MOVE_VERBS = _CD_VERBS | {"push-location", "chdir"}
#: What may follow a read in its pipe and still leave the command only the read: they choose lines.
_RANGE_FILTERS = frozenset({"head", "select-object"})


def _file_operands(stage: list[str]) -> int:
    """How many files the read of ``stage`` names (a ``sed`` script is not one), or 0."""
    from .resources.hooks import read_classifier

    verb, args, _ = read_classifier._verb(stage)
    family = read_classifier._FAMILY.get(verb)
    if family is None:
        return 0
    positional = read_classifier._operands(args, read_classifier._VALUE_FLAGS.get(family, set()))
    if family == "sed":
        return len(positional) - 1
    if family == "cat" and read_classifier._flag_value(args, "-path", "-literalpath"):
        return len(positional) + 1
    return len(positional)


def read_parts(command: str) -> int:
    """How many parts ``command`` has when denying it drops nothing but reads, or 0.

    Every part (a leading ``cd`` aside) reads one file and nothing else: no redirection, heredoc or
    substitution, and its only pipe, if any, goes into a range filter (``head``, ``Select-Object``).
    Another pipe (``| cat``, ``| grep``) or a second file would be dropped too (issue #707)."""
    from .resources.hooks import read_classifier

    if "$(" in command or "`" in command:
        return 0
    stripped, _ = read_classifier.strip_heredocs(command)
    parts = read_classifier.segments(read_classifier.tokenize(stripped))
    real = [
        part
        for part in parts
        if not (part.stages and read_classifier._verb(part.stages[0])[0] in _CD_VERBS)
    ]
    for part in real:
        if part.targets or part.heredoc or part.redirected or not 1 <= len(part.stages) <= 2:
            return 0
        if _file_operands(part.stages[0]) != 1:
            return 0
        if len(part.stages) == 2 and read_classifier._verb(part.stages[1])[0] not in _RANGE_FILTERS:
            return 0
    return len(real)


def only_read(command: str) -> bool:
    """Whether denying ``command`` drops nothing but one read (`read_parts`)."""
    return read_parts(command) == 1


# --- Shell writes the shared classifier does not see (#724) ----------------------------------------
# Codex on Windows edits with PowerShell inside ``exec_command``: the .NET API, a path set in a
# variable first, ``New-Item -Value``, or a command wrapped in ``cmd /c``/``bash -c``. All of it is
# read here with the classifier's own tokens (``read_classifier`` is shared with Claude Code's
# hooks and stays as it is) and loops over characters: no regex runs over the whole command. What
# cannot be named for sure (an expression, ``Join-Path``, a variable with no literal) names
# nothing, so it passes, as the rest of the hook does.

#: ``[System.IO.File]``, ``[IO.File]`` or ``[File]`` (after ``using namespace System.IO``).
_DOTNET_TYPES = ("[system.io.file]::", "[io.file]::", "[file]::")
#: The .NET methods of ``File`` that write a file, with the argument that names it.
_DOTNET_WRITES = {
    "writealltext": 0,
    "writealllines": 0,
    "writeallbytes": 0,
    "appendalltext": 0,
    "appendalllines": 0,
    "create": 0,
    "createtext": 0,
    "appendtext": 0,
    "openwrite": 0,
    "copy": 1,
    "move": 1,
    "replace": 1,
}
_RESOLVE_VERBS = frozenset({"resolve-path", "rvpa", "convert-path", "cvpa"})
_PATH_PROPERTIES = (".path", ".providerpath", ".fullname")
#: ``$name`` or ``${name}``, matched whole against one short token, never against the command.
_VAR_REF = re.compile(r"\$(?:\{([A-Za-z_][A-Za-z0-9_]*)\}|([A-Za-z_][A-Za-z0-9_]*))")
_PS_ASSIGN = re.compile(r"\$([A-Za-z_][A-Za-z0-9_]*)(?:(=)(.*))?", re.DOTALL)
_SCOPED_VAR = re.compile(
    r"\$(?:global|script|local|private):([A-Za-z_][A-Za-z0-9_]*)", re.IGNORECASE
)
_BASH_ASSIGN = re.compile(r"([A-Za-z_][A-Za-z0-9_]*)=(.*)", re.DOTALL)
_ENDS = frozenset({"\n", ";", "&&", "||", "&", "|", "}", ")"})
_BASH_DECLARE = frozenset({"export", "local", "declare", "typeset", "readonly"})
_BASH_BINDERS = frozenset({"for", "select", "read", "mapfile", "readarray"})
#: What binds a variable some other way: then no variable of the command is trusted.
_VAR_BINDERS = frozenset(
    {
        "set-variable",
        "sv",
        "new-variable",
        "nv",
        "remove-variable",
        "rv",
        "clear-variable",
        "clv",
        "param",
        "function",
        "filter",
    }
)
_VAR_FLAGS = (
    "-outvariable",
    "-ov",
    "-pipelinevariable",
    "-pv",
    "-errorvariable",
    "-ev",
    "-warningvariable",
    "-wv",
    "-informationvariable",
    "-iv",
)


def _literal_value(token: str | None) -> str | None:
    """The path a token spells by itself: a quoted literal or a plain word, or ``None``."""
    if not token:
        return None
    if len(token) >= 2 and token[0] == token[-1] == "'":
        return token[1:-1] or None
    if len(token) >= 2 and token[0] == token[-1] == '"':
        inner = token[1:-1]
        return inner if inner and not any(c in inner for c in "$`") else None
    if token.startswith("-") or any(c in token for c in "$`@{}()[]'\",="):
        return None
    return token


def literal_variables(command: str) -> dict[str, str]:
    """The variables ``command`` sets to one literal and nothing else, by lowercased name.

    ``$p = 'x.md'`` (PowerShell) or ``p=x.md`` (bash). A variable set twice to different values, to
    an expression, bound by a loop or ``read``, or a command with ``param``, ``Set-Variable``,
    ``-OutVariable`` or ``[ref]`` (which bind it out of sight) gives nothing."""
    from .resources.hooks import read_classifier

    if "=" not in command or "[ref]" in command.lower():
        return {}  # no assignment at all, or one out of sight
    tokens = read_classifier.tokenize(read_classifier.strip_heredocs(command)[0])
    values: dict[str, str] = {}
    ambiguous: set[str] = set()

    def at(index: int) -> str | None:
        return tokens[index] if 0 <= index < len(tokens) else None

    def assign(name: str, value: str | None, after: str | None) -> None:
        key = name.lower()
        literal = _literal_value(value) if after is None or after in _ENDS else None
        if literal is None or values.get(key, literal) != literal:
            ambiguous.add(key)
        else:
            values[key] = literal

    for i, tok in enumerate(tokens):
        low = tok.lower()
        if low in _VAR_BINDERS or (low.startswith("-") and low.split(":", 1)[0] in _VAR_FLAGS):
            return {}
        prev, nxt = at(i - 1), at(i + 1)
        scoped = _SCOPED_VAR.match(tok)
        if scoped:
            ambiguous.add(scoped.group(1).lower())
            continue
        ps = _PS_ASSIGN.fullmatch(tok)
        if ps:
            name, eq, rest = ps.groups()
            if eq and rest:
                assign(name, rest, nxt)
            elif eq:
                assign(name, nxt, at(i + 2))
            elif nxt == "=":
                assign(name, at(i + 2), at(i + 3))
            elif nxt is not None and (nxt.endswith("=") or nxt.lower() == "in"):
                ambiguous.add(name.lower())  # `$p += …`, `foreach ($p in …)`
            continue
        if tok.startswith("$") and (nxt == "=" or tok.endswith("=")):
            for ref in _VAR_REF.finditer(tok[:200]):  # `$a,$b = …`
                ambiguous.add((ref.group(1) or ref.group(2)).lower())
            continue
        bash = _BASH_ASSIGN.fullmatch(tok)
        if bash and (prev is None or prev in _ENDS or prev.lower() in _BASH_DECLARE):
            name, rest = bash.groups()
            if rest:
                assign(name, rest, nxt)
            else:
                assign(name, nxt, at(i + 2))
            continue
        if low in _BASH_BINDERS or (low in _BASH_DECLARE and nxt and "=" not in nxt):
            j = i + 1
            while j < len(tokens) and tokens[j] not in _ENDS and j - i <= 16:
                ambiguous.add(tokens[j].lower())
                j += 1
    return {k: v for k, v in values.items() if k not in ambiguous}


def _substitute(path: str | None, variables: Mapping[str, str]) -> str | None:
    """``path`` with its last part ``$p`` (or ``${p}``) put as the literal ``p`` holds; ``path``
    as it is without ``$``; ``None`` when a ``$`` cannot be told."""
    from .resources.hooks import read_classifier

    if not path or "$" not in path:
        return path
    cut = max(path.rfind("/"), path.rfind("\\")) + 1
    head, last = path[:cut], path[cut:]
    ref = _VAR_REF.fullmatch(last)
    if "$" in head or not ref:
        return None
    value = variables.get((ref.group(1) or ref.group(2)).lower())
    if value is None:
        return None
    return value if not head or read_classifier._is_absolute(value) else head + value


def _wrapped(verb: str, args: list[str]) -> str | None:
    """The command that ``cmd /c``, ``bash -c`` or ``powershell -Command`` runs, or ``None``.
    ``-EncodedCommand`` (base64) is not looked into."""
    from .resources.hooks import read_classifier

    return read_classifier.wrapped_command(verb, args)


def _unbrace(text: str) -> str:
    """``read_classifier.unbrace``: the braces of a block or a group turned into line breaks."""
    from .resources.hooks import read_classifier

    return read_classifier.unbrace(text)


def _inner_commands(command: str, depth: int = 0, piped: bool = False) -> list[tuple[str, bool]]:
    """The commands ``command`` wraps (``cmd /c "…"``), two levels down at most, each with whether
    its output goes on through a pipe or into a file (then what it reads never reaches the context
    as it is)."""
    from .resources.hooks import read_classifier

    if depth >= 2:
        return []
    stripped, _ = read_classifier.strip_heredocs(command)
    found: list[tuple[str, bool]] = []
    for part in read_classifier.segments(read_classifier.tokenize(_unbrace(stripped))):
        onward = piped or part.redirected or bool(part.targets) or len(part.stages) > 1
        for stage in part.stages:
            verb, args, _ = read_classifier._verb(stage)
            inner = _wrapped(verb, args)
            if inner:
                found.append((inner, onward))
                found += _inner_commands(inner, depth + 1, onward)
    return found


def _shell_texts(command: str, reads: bool = False) -> list[str]:
    """The command, then each command it wraps, each analyzed with its own variables. For
    ``reads``, a wrapped command whose output is piped or redirected outside is left out."""
    return [
        command,
        *(inner for inner, onward in _inner_commands(command) if not (reads and onward)),
    ]


def _call_arguments(text: str, start: int) -> tuple[list[str], int] | None:
    """The top-level arguments of the call whose ``(`` is at ``start`` and the index of its
    ``)``, or ``None`` when it does not close. One pass over the characters, quotes respected."""
    depth, begin, quote = 0, start + 1, ""
    args: list[str] = []
    i = start
    while i < len(text):
        ch = text[i]
        if quote:
            if ch == "`" and quote == '"':
                i += 2
                continue
            if ch == quote:
                quote = ""
        elif ch in "'\"":
            quote = ch
        elif ch in "([{":
            depth += 1
        elif ch in ")]}":
            depth -= 1
            if depth == 0:
                args.append(text[begin:i])
                return args, i
        elif ch == "," and depth == 1:
            args.append(text[begin:i])
            begin = i + 1
        i += 1
    return None


def _closing_quote(text: str, start: int) -> int:
    """The index after the ``"`` that closes the one at ``start`` (a backtick or a backslash
    escapes the next character), or the end of ``text``."""
    i = start + 1
    while i < len(text):
        ch = text[i]
        if ch in "`\\":
            i += 2
            continue
        if ch == '"':
            return i + 1
        i += 1
    return len(text)


def _dotnet_calls(text: str) -> list[tuple[str, list[str]]]:
    """Each ``[IO.File]::Method(…)`` call of a write method, with its arguments, outside
    quotes and comments (``pwsh -c "…"`` is looked into as a wrapped command). A call is skipped whole once read (a write nested in its arguments is not seen);
    one that does not close ends the scan: the rest is its argument."""
    found: list[tuple[str, list[str]]] = []
    i = 0
    while i < len(text):
        ch = text[i]
        if ch == "'":
            end = text.find("'", i + 1)
            if end < 0:
                break
            i = end + 1
            continue
        if ch == '"':
            i = _closing_quote(text, i)
            continue
        if ch == "#" and (i == 0 or text[i - 1].isspace() or text[i - 1] == ";"):
            end = text.find("\n", i)
            if end < 0:
                break
            i = end + 1
            continue
        prefix = (
            next((p for p in _DOTNET_TYPES if text[i : i + len(p)].lower() == p), None)
            if ch == "["
            else None
        )
        if prefix is None:
            i += 1
            continue
        j = k = i + len(prefix)
        while k < len(text) and (text[k].isalnum() or text[k] == "_"):
            k += 1
        m = k
        while m < len(text) and text[m] in " \t":
            m += 1
        method = text[j:k].lower()
        if method not in _DOTNET_WRITES or m >= len(text) or text[m] != "(":
            i = k
            continue
        parsed = _call_arguments(text, m)
        if parsed is None:
            break
        found.append((method, parsed[0]))
        i = parsed[1] + 1
    return found


def _path_expression(text: str, variables: Mapping[str, str], bare: bool = False) -> str | None:
    """The path a .NET argument names: ``'x.md'``, ``"x.md"``, ``$p``, ``"$p"`` or
    ``(Resolve-Path [-LiteralPath] x)`` (also with ``.Path``), or ``None``."""
    from .resources.hooks import read_classifier

    for _ in range(4):
        text = text.strip()
        low = text.lower()
        for prop in _PATH_PROPERTIES:
            if low.endswith(prop) and text[: -len(prop)].rstrip().endswith(")"):
                text = text[: -len(prop)].rstrip()
                break
        if not (text.startswith("(") and text.endswith(")")):
            break
        parsed = _call_arguments(text, 0)
        if parsed is None or parsed[1] != len(text) - 1 or len(parsed[0]) != 1:
            return None
        text = parsed[0][0].strip()
        tokens = read_classifier.tokenize(text)
        if tokens and tokens[0].lower() in _RESOLVE_VERBS:
            args = tokens[1:]
            value = read_classifier._flag_value(args, "-literalpath", "-path")
            if value is None:
                operands = read_classifier._operands(args, {"-relativebasepath"})
                if len(operands) != 1:
                    return None
                value = operands[0]
            text, bare = value, True
    else:
        return None
    if len(text) >= 2 and text[0] == text[-1] == "'":
        inner = text[1:-1]
        return inner if inner and "'" not in inner else None
    if len(text) >= 2 and text[0] == text[-1] == '"':
        text, bare = text[1:-1], True
    ref = _VAR_REF.fullmatch(text)
    if ref:
        return variables.get((ref.group(1) or ref.group(2)).lower())
    if bare and text and not any(c in text for c in "$`'\"(),;{}@|<>"):
        return text
    return None


def _dotnet_writes(command: str, variables: Mapping[str, str]) -> list[str]:
    """The files the ``[IO.File]`` calls of ``command`` write. A relative path after a ``cd``
    is left out: .NET resolves it against the process folder, not PowerShell's location."""
    from .resources.hooks import read_classifier

    stripped, _ = read_classifier.strip_heredocs(command)
    moved = any(
        part.stages and read_classifier._verb(part.stages[0])[0] in _MOVE_VERBS
        for part in read_classifier.segments(read_classifier.tokenize(_unbrace(stripped)))
    )
    found: list[str] = []
    for method, args in _dotnet_calls(stripped):
        index = _DOTNET_WRITES[method]
        named = args[index : index + (2 if method == "replace" else 1)]  # `Replace`: its backup too
        for arg in named:
            path = _path_expression(arg, variables)
            if path and (not moved or read_classifier._is_absolute(path)):
                found.append(path)
    return found


def _powershell_writes(verb: str, args: list[str]) -> list[str]:
    """The files ``New-Item`` (with ``-Value``, or ``-Force`` over a file), ``Clear-Content`` and
    ``Tee-Object`` write: verbs the shared classifier does not count."""
    from .resources.hooks import read_classifier

    lowered = [a.lower() for a in args]
    if verb in {"new-item", "ni"}:
        kind = read_classifier._flag_value(args, "-itemtype", "-type")
        if (kind and kind.lower() not in {"file", "f"}) or not {"-value", "-force"} & set(lowered):
            return []
        flags = {"-value", "-itemtype", "-type", "-name", "-target", "-path", "-literalpath"}
        positional = read_classifier._operands(args, flags)
        base = read_classifier._flag_value(args, "-path", "-literalpath") or (
            positional[0] if positional else None
        )
        name = read_classifier._flag_value(args, "-name")
        target = os.path.join(base, name) if base and name else (name or base)
        return [target] if target and "," not in target else []
    if verb in {"clear-content", "clc"}:
        target = read_classifier._flag_value(args, "-path", "-literalpath")
        positional = read_classifier._operands(args, {"-filter", "-include", "-exclude", "-stream"})
        target = target or (positional[0] if positional else None)
        return [target] if target and "," not in target else []
    if verb == "tee-object":
        target = read_classifier._flag_value(args, "-filepath", "-literalpath", "-path")
        positional = read_classifier._operands(args, {"-variable", "-encoding", "-inputobject"})
        target = target or (positional[0] if positional else None)
        return [target] if target else []
    return []


def _without_assignment(stage: list[str]) -> list[str]:
    """``stage`` without a leading ``$x =`` (``$null = New-Item …``), which `_verb` would take
    for the verb."""
    first = _PS_ASSIGN.fullmatch(stage[0]) if stage else None
    if first is None:
        return stage
    if first.group(3):
        return [first.group(3), *stage[1:]]  # `$null=New-Item …`, one token
    if first.group(2):
        return stage[1:]
    return stage[2:] if stage[1:2] == ["="] else stage


def _more_writes(command: str) -> list[str]:
    """`_powershell_writes` of every stage, a relative path joined to the command's last ``cd``."""
    from .resources.hooks import read_classifier

    stripped, _ = read_classifier.strip_heredocs(command)
    cwd: str | None = None
    found: list[str] = []
    for part in read_classifier.segments(read_classifier.tokenize(stripped)):
        if not part.stages:
            continue
        verb, args, _ = read_classifier._verb(_without_assignment(part.stages[0]))
        if verb in _MOVE_VERBS and args:
            target = read_classifier._flag_value(args, "-path", "-literalpath") or (
                read_classifier._unquote(args[0])
            )
            absolute = read_classifier._is_absolute(target)
            cwd = target if cwd is None or absolute else os.path.join(cwd, target)
            continue
        for stage in part.stages:
            stage_verb, stage_args, _ = read_classifier._verb(_without_assignment(stage))
            for target in _powershell_writes(stage_verb, stage_args):
                if cwd and not read_classifier._is_absolute(target):
                    target = os.path.join(cwd, target)
                found.append(target)
    return found


def shell_writes(command: str) -> list[str]:
    """The files a shell command writes, as written (relative or absolute), for the guard: the
    classifier's writes plus .NET, ``New-Item``/``Clear-Content``/``Tee-Object``, variables set
    to a literal and the commands wrapped in ``cmd /c``, ``bash -c`` or ``powershell -Command``."""
    from .resources.hooks import read_classifier

    found: list[str] = []
    for text in _shell_texts(command):
        flat = _unbrace(text)
        variables = literal_variables(flat)
        named = [
            access.path
            for access in read_classifier.accesses(_shell_tool(), {"command": flat})
            if access.kind == "write" and access.path
        ]
        named += _more_writes(flat)
        found += [p for p in (_substitute(p, variables) for p in named) if p]
        found += _dotnet_writes(text, variables)
    return found


@dataclass(frozen=True)
class LiteralRead:
    """A read the command runs literally: its file, ``whole``/``range``/``partial`` and its lines."""

    key: str
    scope: str
    span: tuple[int, int | None] | None = None


def literal_reads(tool_input: dict, cwd: str | None, environ: Mapping) -> list[LiteralRead]:
    """Every read of a shell call whose file resolves, in order. A search or anything the classifier
    cannot place (``unclassifiable``) is not one: it shows no known part of the file."""
    from .resources.hooks import read_classifier

    command = tool_input.get("command")
    if not isinstance(command, str):
        return []
    found: list[LiteralRead] = []
    for text in _shell_texts(command, reads=True):
        variables = literal_variables(text)
        for access in read_classifier.accesses(_shell_tool(), {"command": text}):
            if access.kind != "read" or access.scope not in {"whole", "range", "partial"}:
                continue
            if access.to_file:
                continue  # its output went to a file: nothing of it entered the context
            resolved = read_classifier.resolve(_substitute(access.path, variables), cwd, environ)
            if not resolved:
                continue
            scope, span = access.scope, _span(access.lines) if access.scope == "range" else None
            if scope != "whole" and reaches_whole(access, resolved):
                scope, span = "range", counted_span(access.count, count_lines(resolved) or 0)
            found.append(LiteralRead(file_key(resolved), scope, span))
    return found


def write_targets(tool: str, tool_input: dict, cwd: str | None, environ: Mapping) -> list[str]:
    """The files a call writes, absolute: the patch's paths, or the shell's writes."""
    from .resources.hooks import read_classifier

    command = tool_input.get("command")
    if not isinstance(command, str):
        return []
    raw: list[str] = []
    if tool == "apply_patch" or _PATCH_BEGIN in command:
        raw += [m.group(1).strip() for m in _PATCH_PATH.finditer(command) if m.group(1).strip()]
    if tool != "apply_patch":
        raw += shell_writes(command)
    found: dict[str, None] = {}
    for item in raw:
        resolved = read_classifier.resolve(item, cwd, environ)
        if resolved:
            found[resolved] = None
    return list(found)


def policy_touches(payload: dict, environ: Mapping) -> list[tuple[str, str]]:
    """The paths of a Codex call that `read_classifier.touched` does not find, for the policy gate:
    the files of a patch, the writes of `shell_writes` and the reads of a variable set to a literal."""
    from .resources.hooks import read_classifier

    tool = str(payload.get("tool_name") or "")
    tool_input = payload["tool_input"]
    cwd = payload.get("cwd") if isinstance(payload.get("cwd"), str) else None
    found = [("write", p) for p in write_targets(tool, tool_input, cwd, environ)]
    command = tool_input.get("command")
    if tool != "Bash" or not isinstance(command, str):
        return found
    for text in _shell_texts(command):
        variables = literal_variables(text)
        for access in read_classifier.accesses(_shell_tool(), {"command": text}):
            path = _substitute(access.path, variables) if access.kind == "read" else None
            resolved = read_classifier.resolve(path, cwd, environ)
            if resolved:
                found.append(("read", resolved))
    return found


def policy_answered(payload: dict | None, load_hook_module: Callable[[str], ModuleType]) -> bool:
    """Asks the policy gate (REQ-019) about a Codex call; whether it printed the hook's answer."""
    from . import hook

    try:
        seen = dict(payload or {})
        if seen.get("tool_name") == "Bash":
            seen["tool_name"] = _shell_tool()  # on Windows, PowerShell's own verbs count too
        gate = load_hook_module("policy_gate")
        return gate.run(
            json.dumps(seen),
            origin="codex",
            extra=lambda _seen: policy_touches(payload or {}, os.environ),
        )
    except (Exception, SystemExit):  # anything else is for `hook_entry`, which denies too
        if not hook.denies_on_failure(NAME):
            raise
        hook.deny()
        return True


@dataclass
class _Call:
    common: ModuleType
    state_file: Path
    scope: str
    state: ScopeState
    reads: list[LiteralRead]
    key: str

    def note_real_read(self, count_range: bool = True) -> None:
        """The command runs: each literal read lifts its file's guard, a whole one marks the file
        and a range adds up (``readNoteRealRead``), for every file and range of the command."""
        for read in self.reads:
            if read.scope == "whole":
                self.state.file(read.key).whole = True
                _record(self.common, self.state_file, self.scope, "whole", read.key)
            elif read.span is not None and count_range:
                self.state.file(read.key).ranges.append(read.span)
                _record(self.common, self.state_file, self.scope, "range", read.key, read.span)
            elif read.key in self.state.guard:
                _record(self.common, self.state_file, self.scope, "lift", read.key)
            self.state.guard.discard(read.key)

    def spans(self) -> list[tuple[int, int | None]]:
        return [r.span for r in self.reads if r.key == self.key and r.span is not None]


def _outer_span(spans: Sequence[tuple[int, int | None]]) -> tuple[int, int | None]:
    """The lines from the first range's start to the last one's end, for the header."""
    ends = [b for _a, b in spans]
    return min(a for a, _b in spans), None if None in ends else max(e for e in ends if e)


def decide(
    payload: dict,
    common: ModuleType,
    *,
    environ: Mapping,
    log_dir: Path,
    summarize: Summarize,
) -> dict | None:
    """What the hook prints for ``payload`` (a ``PreToolUse`` input of Codex), or ``None``."""
    tool = str(payload.get("tool_name") or "")
    tool_input = payload.get("tool_input")
    if not isinstance(tool_input, dict):
        return None
    cwd = payload.get("cwd") if isinstance(payload.get("cwd"), str) else None
    state_file = state_path(payload.get("session_id"), log_dir)
    if state_file is None:
        return None
    from .resources.hooks import read_classifier

    command = tool_input.get("command")
    agent = payload.get("agent_id")
    subagent = isinstance(agent, str) and bool(agent)
    if tool == "Bash":
        if not isinstance(command, str) or not command.strip():
            return None
        lowered = command.lower()
        if (
            not subagent
            and not state_file.exists()
            and not any(e in lowered for e in read_classifier.PROSE_EXTENSIONS)
        ):
            # The prefilter (the mod's, in JS): in the main thread, no prose named and nothing
            # guarded or counted yet in this session, so nothing to decide and the classifier is
            # not even loaded. A subagent goes on: a large code file gets the note to locate first.
            return None
    scope = f"agent:{agent}" if subagent else MAIN_SCOPE
    state = load_scope(state_file, scope)

    for target in write_targets(tool, tool_input, cwd, environ):
        if file_key(target) in state.guard:
            return _deny(common.hook_text("codex.guard.refused", path=target))
    if tool == "apply_patch":
        return None

    from . import hook_classify

    name = _shell_tool() if tool == "Bash" else tool
    request = {"tool_name": name, "tool_input": tool_input, "cwd": cwd}
    classified = json.loads(hook_classify.classify_text(request, environ, policy=False))
    path = classified.get("path")
    # An MCP read never lifts the guard: the hook cannot see which part of the file it returns.
    reads = literal_reads(tool_input, cwd, environ) if tool == "Bash" else []
    if classified.get("kind") != "read" or classified.get("read_switch") != "on" or not path:
        # The command runs as it is (the switch off, the backend down, a write in the same
        # command): what it reads literally still lifts and counts (issue #707).
        _Call(common, state_file, scope, state, reads, "").note_real_read(count_range=not subagent)
        return None
    size = classified.get("bytes")
    min_bytes = read_classifier.prefilter_config(environ)["min_bytes"]
    big = isinstance(size, int) and size >= min_bytes
    kb = round(size / 1024) if isinstance(size, int) else 0
    call = _Call(common, state_file, scope, state, reads, file_key(path))

    if classified.get("scope") == "unclassifiable" or tool != "Bash":
        # Not sure what enters the context, or a tool whose result this hook cannot stand in for
        # (an MCP read): a note, never a block, and the guard of this file stays.
        call.note_real_read(count_range=not subagent)
        if not big:
            return None
        return _note(
            common.hook_text(
                "codex.read.warn.subagent" if subagent else "codex.read.warn.large",
                path=path,
                kb=kb,
            )
        )
    if not big:
        call.note_real_read()
        return None
    if not classified.get("summarizable"):
        # Code, config, data: the literal text is what the reader needs. A subagent that reads it
        # whole gets the note to locate first (issue #443).
        call.note_real_read()
        if subagent and classified.get("scope") == "whole":
            return _note(common.hook_text("codex.read.warn.subagent", path=path, kb=kb))
        return None
    parts = read_parts(cast(str, command))  # `command` is a str here: `tool == "Bash"` was checked
    if not parts or len(reads) != parts or any(r.key != call.key for r in reads):
        # Denying would drop the rest of the command too (another order, another file, a filter):
        # the reads pass, they all count, and the note goes with them.
        call.note_real_read(count_range=not subagent)
        return _note(
            common.hook_text(
                "codex.read.warn.subagent" if subagent else "codex.read.warn.large",
                path=path,
                kb=kb,
            )
        )
    if classified.get("scope") == "whole":
        return _steer(call, path, summarize, None, None)
    if subagent:
        # A subagent reads a range to quote or edit those very lines (issue #472): literal, and
        # outside the main thread's coverage (its scope is its own).
        call.note_real_read(count_range=False)
        return None
    spans = call.spans()
    entry = state.file(call.key)
    total = count_lines(path) if spans else None
    if not spans or not total or all(a > total for a, _b in spans) or short_file(total, size):
        call.note_real_read()
        return None
    covered = coverage([*entry.ranges, *spans], total)
    if not entry.whole and covered >= WHOLE_SHARE:
        return _steer(call, path, summarize, (covered, total, entry), _outer_span(spans))
    call.note_real_read()
    return None


def _steer(call: _Call, path: str, summarize: Summarize, share, span) -> dict | None:
    """The summary as the denial's reason, or ``None`` (the read passes) when there is none."""
    try:
        summary = summarize(path)
    except Exception:
        summary = None
    if not valid_summary(summary):
        call.note_real_read()
        return None
    call.state.guard.add(call.key)
    _record(call.common, call.state_file, call.scope, "guard", call.key)
    return _deny(f"{_header(call.common, path, share, span)}\n\n{cast(str, summary).strip()}")


def _header(common: ModuleType, path: str, share, span) -> str:
    if share is None:
        total = count_lines(path) or 0
        return common.hook_text(
            "codex.read.summary.header_budget", path=path, lines=literal_budget(total), total=total
        )
    covered, total, entry = share
    lines = literal_budget(total)
    read = round(coverage(entry.ranges, total) * total)
    left = max(0, lines - read)
    pct = int(covered * 100 + 1e-9)
    header = common.hook_text(
        "codex.read.summary.header_ranges",
        path=path,
        pct=pct,
        total=total,
        read=read,
        left=left,
        lines=lines,
    )
    first = min(span[0], total)
    last = total if span[1] is None else max(first, min(span[1], total))
    omitted = common.hook_text(
        "codex.read.summary.range_omitted" if left > 0 else "codex.read.summary.range_omitted_none",
        first=first,
        last=last,
        left=left,
    )
    return f"{header} {omitted}"


def run(payload: dict, common: ModuleType) -> None:
    """The hook: prints its decision, if any. Raises on a bug: `hook_entry` logs it and exits 0."""
    from .read_switch import log_dir

    out = decide(payload, common, environ=os.environ, log_dir=log_dir(), summarize=daemon_summarize)
    if out is not None:
        print(json.dumps(out, ensure_ascii=False))
