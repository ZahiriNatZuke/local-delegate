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
import stat
import sys
import threading
from collections.abc import Callable, Mapping

#: `extensions.POLICY_FILENAME`; a test keeps them the same.
POLICY_FILENAME = ".local-delegate-policy.toml"
#: `(name of the folder, names in it)` of the files of the clients that may turn the gate off, and
#: the marker of the data folder; the same as `extensions` (a test keeps them equal).
CLIENT_CONFIGS = {
    ".claude": frozenset({"settings.json", "settings.local.json"}),
    ".codex": frozenset({"config.toml", "hooks.json"}),
}
POLICY_REQUIRED_FILENAME = "policy-required"
#: The whole budget of one call, under the `timeout` of every hook that runs the gate (30 s).
BUDGET_S = 10.0
#: In `LOG_DIR`: the sessions already told that nobody can evaluate a policy file.
NOTED_FILE = "policy-gate-noted.json"
#: The text of a denial, by what was asked or, for a read, by the action.
_ACTION_TEXTS = {
    "block": "policy.block",
    "local_only": "policy.local_only",
    "write": "policy.write",
    "link": "policy.link",
    "config": "policy.config",
    "folder": "policy.config",
}
_MAX_CAUSE_CHARS = 300

_ABSENT_ERRNO = frozenset({errno.ENOENT, errno.ENOTDIR, errno.EINVAL, errno.ENAMETOOLONG})
_WINDOWS_LONG_PATH = 240

#: `(kind, absolute path)`, as `policy_paths.touched` gives them. `move`: the path itself is moved,
#: renamed or deleted, which only matters for a folder that holds a data folder.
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


def _plain_name(name: str) -> str:
    """Windows drops the dots and blanks at the end of a name, and opens `name::$DATA` as `name`."""
    return (name.split(":", 1)[0].rstrip(". ") if os.name == "nt" else name).casefold()


def is_policy_file(path: str) -> bool:
    """Is `path` a policy file: by its name, through a link, or another name (a hard link) of one of
    those above it?"""
    real = os.path.realpath(path)
    if POLICY_FILENAME in {_plain_name(os.path.basename(p)) for p in (path, real)}:
        return True
    try:
        file = os.stat(_system_path(real))
    except (OSError, ValueError):
        return False
    if file.st_nlink < 2 or not stat.S_ISREG(file.st_mode):
        return False
    for start in dict.fromkeys((os.path.abspath(path), real)):
        folder = os.path.dirname(start)
        while True:
            try:
                other = os.stat(_system_path(os.path.join(folder, POLICY_FILENAME)))
                if os.path.samestat(file, other):
                    return True
            except OSError:
                pass  # no policy file in this folder
            parent = os.path.dirname(folder)
            if parent == folder:
                break
            folder = parent
    return False


def may_be_config(path: str) -> bool:
    """Could `path` be a file that turns the gate on or off, or the state of an extension? By its
    name and by where it is, so that a call that has nothing to do with them asks nobody;
    `extensions.is_protected_config` decides."""
    names = (path, os.path.realpath(path))
    for name in names:
        folder, last = os.path.split(name)
        last = _plain_name(last)
        if last == POLICY_REQUIRED_FILENAME or last in CLIENT_CONFIGS.get(
            _plain_name(os.path.basename(folder)), ()
        ):
            return True
    return _in_a_data_folder(names)


def _in_a_data_folder(names: tuple[str, ...]) -> bool:
    """Is one of `names` inside a data folder of local-delegate? The extensions keep their state
    there. What cannot be told counts as inside: `extensions` is asked."""
    try:
        from local_delegate import read_switch

        return any(read_switch.below_data_folder(name) for name in names)
    except Exception:
        return True


def holds_data_folder(path: str) -> bool:
    """Is `path` a data folder of local-delegate or a folder above one? What cannot be told
    counts as one: `extensions` is asked."""
    try:
        from local_delegate import read_switch

        return read_switch.holds_data_folder(path)
    except Exception:
        return True


def _gate_needed() -> bool:
    """`extensions.gate_needed`; what cannot be told counts as needed."""
    try:
        from local_delegate import extensions

        return bool(extensions.gate_needed())
    except BaseException:
        return True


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
    normal = os.path.normpath(path)
    if os.name != "nt" and ".." in path and normal != path:
        return [(kind, normal), (kind, path)]  # `..` after a link leaves the target of the link
    return [(kind, normal)]


def _classifier():
    try:  # as `local_delegate.resources.hooks.policy_gate` (`hook classify`, the daemon)
        from . import policy_paths
    except ImportError:  # as a loose module of the hooks folder
        import policy_paths
    return policy_paths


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
        if kind == "link" and governed(path, seen):
            asked.append(("link", path))
        if kind in {"write", "edit"} and may_be_config(path):
            asked.append(("config", path))
        if kind == "move" and holds_data_folder(path):
            asked.append(("folder", path))
    if not asked:
        return
    state.path = asked[0][1]

    from local_delegate import extensions

    decisions = {
        "read": extensions.decide,
        "config": extensions.decide_config_write,
        "folder": extensions.decide_folder_move,
    }
    for kind, path in asked:
        state.path = path
        decide = decisions.get(kind, extensions.decide_policy_write)
        decision = decide(path, tool=tool, origin=origin)
        if decision.action == "allow":
            if decision.rule == extensions.RULE_NO_PROVIDER:
                state.unevaluated = decision.source
        elif decision.mode == "enforce":
            state.verdict = {
                "deny": _text(
                    _ACTION_TEXTS.get(kind) or _ACTION_TEXTS[decision.action],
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
                places = [*getattr(exc, "paths", ()), *_fallback_paths(payload)]
                found = state.path or next((path for path in places if governed(path)), "")
                if not found and _gate_needed():
                    # With no policy file in sight, what turns the gate off and what the
                    # extensions keep is still not to be written by a call nobody could read.
                    found = next((path for path in places if may_be_config(path)), "")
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
