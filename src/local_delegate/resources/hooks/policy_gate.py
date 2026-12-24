"""The policy gate of the clients (REQ-019): what keeps the assistant from reading a file that a
`.local-delegate-policy.toml` marks as `block` or `local_only`.

It runs with the interpreter of the installed environment (`local_delegate.hook policy-gate`, the
`read`, `mcp-read` and `shell` hooks of the plugin, Codex's `codex-tool-guard`, and `hook classify`
for the read mod), before every filter of the read block: neither the switch, nor the size, nor the
range, nor the kind of file matters here.

**The cheap way out comes first.** It looks for policy files above every path of the call with the
standard library alone; with none, nothing else is imported. With one, `extensions.decide` answers
in this process: neither the daemon nor the CLI is asked.

**It fails closed.** With a policy file present, an exception, a failed import or a spent time
budget is a denial. The denial is the JSON answer of the hook, never an exit code: the launcher
(`local_delegate.hook`) always exits with 0. It does not see the `Grep` tool, a path that only
exists when the command runs, or what a program opens by itself.
"""

from __future__ import annotations

import errno
import io
import json
import os
import sys
import threading
from collections.abc import Callable, Mapping

#: `extensions.POLICY_FILENAME`; a test keeps them the same.
POLICY_FILENAME = ".local-delegate-policy.toml"
#: The whole budget of one call, under the `timeout` of every hook that runs the gate (30 s).
BUDGET_S = 10.0
#: In `LOG_DIR`: the sessions already told that nobody can evaluate a policy file.
NOTED_FILE = "policy-gate-noted.json"
_ACTION_TEXTS = {"block": "policy.block", "local_only": "policy.local_only"}
_MAX_CAUSE_CHARS = 300

_ABSENT_ERRNO = frozenset({errno.ENOENT, errno.ENOTDIR, errno.EINVAL, errno.ENAMETOOLONG})
_WINDOWS_LONG_PATH = 240

#: `(kind, absolute path)`, as `read_classifier.touched` gives them.
Touch = tuple[str, str]
#: `{"deny": message}` or `{"note": message}`.
Verdict = dict[str, str]


# --- Policy files, with the standard library alone ------------------------------------------------


def _system_path(path: str) -> str:
    if os.name != "nt" or len(path) < _WINDOWS_LONG_PATH or path.startswith("\\\\?\\"):
        return path
    return "\\\\?\\UNC\\" + path[2:] if path.startswith("\\\\") else "\\\\?\\" + path


def _present(path: str) -> bool:
    """As `extensions._present`: what cannot be looked at counts as present."""
    try:
        os.lstat(_system_path(path))
    except OSError as exc:
        return exc.errno not in _ABSENT_ERRNO
    return True


def governed(path: str, seen: dict[str, bool] | None = None) -> bool:
    """Is there any policy file above `path`, as written or as it really is? It looks in the same
    folders as `extensions.policy_files` (a test keeps them equal), without importing it."""
    if "\0" in path:
        raise ValueError("null_character_in_path")
    seen = {} if seen is None else seen
    for start in dict.fromkeys((os.path.abspath(path), os.path.realpath(path))):
        folder = start
        while True:
            if folder not in seen:
                seen[folder] = _present(os.path.join(folder, POLICY_FILENAME))
            if seen[folder]:
                return True
            parent = os.path.dirname(folder)
            if parent == folder:
                break
            folder = parent
    return False


def is_policy_file(path: str) -> bool:
    """Does `path` name a policy file, through a link too? Windows drops the dots and blanks at the
    end of a name, and opens `name::$DATA` as `name`."""
    for name in (os.path.basename(path), os.path.basename(os.path.realpath(path))):
        if os.name == "nt":
            name = name.split(":", 1)[0].rstrip(". ")
        if name.casefold() == POLICY_FILENAME:
            return True
    return False


# --- The evaluation -------------------------------------------------------------------------------


class _State:
    """What the worker thread knows so far; the caller reads it if the time runs out."""

    def __init__(self) -> None:
        self.path = ""  # the governed path being evaluated
        self.verdict: Verdict | None = None
        self.unevaluated: str | None = None  # a policy file nobody can evaluate, for the note
        self.done = False


def _plain_touch(tool: str, tool_input: Mapping) -> list[Touch] | None:
    """The answer of the classifier for the everyday call, a file tool with an ordinary absolute
    path, without paying for its import; `None` for any other."""
    kind = {"Read": "read", "Edit": "edit", "Write": "write"}.get(tool)
    path = tool_input.get("file_path")
    if kind is None or not isinstance(path, str) or not os.path.isabs(path):
        return None
    if os.name == "nt" and path[1:2] != ":":
        return None  # a share, or `/d/x` of Git Bash
    return [(kind, os.path.normpath(path))]


def _classifier():
    try:  # as `local_delegate.resources.hooks.policy_gate` (`hook classify`, the daemon)
        from . import read_classifier
    except ImportError:  # as a loose module of the hooks folder
        import read_classifier
    return read_classifier


def _text(key: str, **values: object) -> str:
    """The message in the language in force. A gate that cannot load its texts still denies."""
    try:
        try:
            from . import hook_common
        except ImportError:
            import hook_common
        return hook_common.hook_text(key, **values)
    except Exception:
        return json.dumps({"local-delegate-policy": key, **values}, default=str)


def _one_line(value: object) -> str:
    return " ".join(str(value).split())[:_MAX_CAUSE_CHARS]


def _fallback_paths(payload: Mapping) -> list[str]:
    """Where to look for a policy file when the paths of the call could not be worked out."""
    tool_input = payload.get("tool_input")
    values = list(tool_input.values()) if isinstance(tool_input, dict) else []
    cwd = payload.get("cwd")
    base = cwd if isinstance(cwd, str) and cwd else os.getcwd()
    names = [v for v in values if isinstance(v, str) and len(v) < 4096 and "\0" not in v]
    return [base, *(os.path.join(base, name) for name in names)]


def _evaluate(
    state: _State,
    payload: Mapping,
    origin: str,
    environ: Mapping | None,
    extra: Callable[[], list[Touch]] | None,
) -> None:
    tool = str(payload.get("tool_name") or "")
    tool_input = payload.get("tool_input")
    if not isinstance(tool_input, dict):
        raise TypeError("no_tool_input")
    cwd = payload.get("cwd")
    touches = _plain_touch(tool, tool_input)
    if touches is None:
        folder = cwd if isinstance(cwd, str) else None
        touches = _classifier().touched(tool, tool_input, folder, environ)
    touches += extra() if extra else []
    seen: dict[str, bool] = {}
    asked: list[Touch] = []
    for kind, path in dict.fromkeys(touches):
        if kind in {"read", "edit"} and governed(path, seen):
            asked.append(("read", path))
        if kind in {"write", "edit"} and is_policy_file(path) and governed(path, seen):
            asked.append(("write", path))
    if not asked:
        return
    state.path = asked[0][1]

    from local_delegate import extensions

    for kind, path in asked:
        state.path = path
        decide = extensions.decide if kind == "read" else extensions.decide_policy_write
        decision = decide(path, tool=tool, origin=origin)
        if decision.action == "allow":
            if decision.rule == extensions.RULE_NO_PROVIDER:
                state.unevaluated = decision.source
        elif decision.mode == "enforce":
            state.verdict = {
                "deny": _text(
                    "policy.write" if kind == "write" else _ACTION_TEXTS[decision.action],
                    path=path,
                    rule=_one_line(decision.rule or "-"),
                    source=decision.source or "-",
                )
            }
            return


def check(
    payload: Mapping,
    *,
    origin: str,
    environ: Mapping | None = None,
    extra: Callable[[], list[Touch]] | None = None,
    budget_s: float | None = None,
) -> Verdict | None:
    """What the policy says about the call of a `PreToolUse` payload. Never raises.

    `origin` names the door for the audit (`claude-settings`, `claude-plugin`, `claude-mod`,
    `codex`); `extra` gives paths that the caller knows how to find and the classifier does not.
    """
    state = _State()

    def work() -> None:
        try:
            _evaluate(state, payload, origin, environ, extra)
        except BaseException as exc:  # an extension may raise anything, `SystemExit` too
            try:
                found = state.path or next(
                    (path for path in _fallback_paths(payload) if governed(path)), ""
                )
            except Exception:
                found = "?"  # nobody can say that there is no policy file
            if found:
                state.verdict = {
                    "deny": _text("policy.failed", path=found, cause=type(exc).__name__)
                }
        state.done = True

    worker = threading.Thread(target=work, name="policy-gate", daemon=True)
    worker.start()
    worker.join(BUDGET_S if budget_s is None else budget_s)
    if not state.done:
        return {"deny": _text("policy.failed", path=state.path or "?", cause="timeout")}
    if state.verdict is None and state.unevaluated:
        return {"note": _text("policy.no_provider", source=state.unevaluated)}
    return state.verdict


# --- The hook -------------------------------------------------------------------------------------


def _first_note(session: object) -> bool:
    """Is it the first note of this session? Best effort: with no way to tell, it is."""
    try:
        from local_delegate.read_switch import log_dir

        target = log_dir() / NOTED_FILE
        try:
            noted = json.loads(target.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            noted = []
        noted = [s for s in noted if isinstance(s, str)] if isinstance(noted, list) else []
        if str(session) in noted:
            return False
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps([*noted, str(session)][-50:]), encoding="utf-8")
    except Exception:
        return True
    return True


def run(raw: str, *, origin: str, extra: Callable[[dict], list[Touch]] | None = None) -> bool:
    """The gate as a hook: `raw` is the input of the hook. Prints its answer, if there is one, and
    says whether it did: then the hook that called it must print nothing else.

    While it evaluates, `sys.stdout` goes nowhere: a line that an extension prints would spoil the
    JSON of the denial, and the client would let the call through.
    """
    try:
        loaded = json.loads(raw)
    except ValueError:
        loaded = None
    payload: dict = loaded if isinstance(loaded, dict) else {}
    out, sys.stdout = sys.stdout, io.StringIO()
    try:
        verdict = check(payload, origin=origin, extra=(lambda: extra(payload)) if extra else None)
        if verdict and "note" in verdict and not _first_note(payload.get("session_id")):
            verdict = None
    finally:
        sys.stdout = out
    if not verdict:
        return False
    answer = {"hookEventName": "PreToolUse"}
    if "deny" in verdict:
        answer |= {"permissionDecision": "deny", "permissionDecisionReason": verdict["deny"]}
    else:
        answer["additionalContext"] = verdict["note"]
    print(json.dumps({"hookSpecificOutput": answer}, ensure_ascii=False))
    return True
