"""policy_install.py — puts the policy gate in the clients and says whether it is there (REQ-019).

The gate is `resources/hooks/policy_gate.py`. This module writes it where each client looks:

- Claude Code, by either delivery: four `PreToolUse` groups in `settings.json` (`MATCHERS`) that
  run `<python> -I -m local_delegate.hook policy-gate`. The exec form (`args`), so no shell quotes
  the path. They do not depend on the plugin nor on `--enable-read-hook`.
- Codex: the `codex-tool-guard` group of `hooks.json`, whose hook asks the gate first.

`<python>` is always the interpreter of the `uv tool` environment that is running: only there are
the core and the extension that evaluates the policy.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from . import claude_plugin, codex_hooks, codex_reads, extensions, install, read_switch
from .hook_entry import POLICY_GATE
from .i18n import t

CLIENTS = ("claude", "codex")
#: The tools of the other servers, ours left out since the server asks the policy for them, and those
#: of the client that run commands or write files besides the ones of the other matchers.
MCP_MATCHER = "^(?:Monitor|MultiEdit|NotebookEdit|mcp__(?!local-delegate__).*)$"
MATCHERS = (
    install._READ_HOOK[2],
    install._SHELL_HOOK[2],
    "Edit|Write",
    MCP_MATCHER,
)
ARGS = ["-I", "-m", codex_hooks.HOOK_MODULE, POLICY_GATE]
#: Above the gate's own budget (`policy_gate.BUDGET_S`): if the client cut the hook first, the call
#: would go through.
TIMEOUT_S = 30


@dataclass(frozen=True)
class GateResult:
    """What happened with the gate in one client. `ok`: it is registered now."""

    client: str
    ok: bool
    changed: bool
    path: Path
    detail: str


def needed() -> bool:
    """Must the clients have the gate? (`extensions.gate_needed`)"""
    return extensions.gate_needed()


# --- Claude Code ----------------------------------------------------------------------------------


def _group(matcher: str, python: str) -> dict[str, Any]:
    handler = {"type": "command", "command": python, "args": list(ARGS), "timeout": TIMEOUT_S}
    return {"hooks": [handler], "matcher": matcher}


def _is_gate(hook: object) -> bool:
    return isinstance(hook, dict) and hook.get("args") == ARGS


def _groups(settings: dict) -> list:
    hooks = settings.get("hooks")
    groups = hooks.get("PreToolUse") if isinstance(hooks, dict) else None
    return groups if isinstance(groups, list) else []


def strip(settings: dict) -> tuple[dict, int]:
    """`settings` without the gate, and how many entries went. Nobody else's hook is touched."""
    removed = 0
    kept = []
    for group in _groups(settings):
        inner = group.get("hooks") if isinstance(group, dict) else None
        if not isinstance(inner, list) or not any(_is_gate(h) for h in inner):
            kept.append(group)
            continue
        others = [h for h in inner if not _is_gate(h)]
        removed += len(inner) - len(others)
        if others:
            kept.append({**group, "hooks": others})
    if removed:
        settings["hooks"]["PreToolUse"] = kept
        if not kept:
            del settings["hooks"]["PreToolUse"]
        if not settings["hooks"]:
            del settings["hooks"]
    return settings, removed


def merge(settings: dict, python: str) -> tuple[dict, bool]:
    """`settings` with the gate exactly once per matcher, and whether something changed."""
    wanted = [_group(matcher, python) for matcher in MATCHERS]
    present = [
        g
        for g in _groups(settings)
        if isinstance(g, dict) and any(_is_gate(h) for h in g.get("hooks") or [])
    ]
    if present == wanted:
        return settings, False
    settings, _ = strip(settings)
    hooks = settings.setdefault("hooks", {})
    if not isinstance(hooks, dict) or not isinstance(hooks.get("PreToolUse", []), list):
        raise TypeError(t("extensions.gate.odd_settings"))
    hooks.setdefault("PreToolUse", []).extend(wanted)
    return settings, True


def _same_file(a: str, b: str) -> bool:
    try:
        return os.path.samefile(a, b)
    except OSError:
        return False


def _claude_problem(home: Path, python: str) -> str | None:
    """Why the gate would not run in Claude Code, or `None`."""
    path = home / ".claude" / "settings.json"
    try:
        settings = json.loads(path.read_text(encoding="utf-8-sig")) if path.exists() else {}
    except (OSError, ValueError):
        return t("extensions.gate.unreadable", path=path)
    if not isinstance(settings, dict):
        return t("extensions.gate.unreadable", path=path)
    if settings.get("disableAllHooks") is True:
        return t("extensions.gate.hooks_disabled", path=path)
    found: dict[str, str] = {}
    for group in _groups(settings):
        for hook in (group.get("hooks") or []) if isinstance(group, dict) else []:
            if _is_gate(hook):
                found[str(group.get("matcher"))] = str(hook.get("command"))
    missing = [matcher for matcher in MATCHERS if matcher not in found]
    if missing:
        return t("extensions.gate.missing", path=path, what=", ".join(missing))
    return _python_problem([found[m] for m in MATCHERS], python)


def _project_problem(home: Path, folder: Path) -> str | None:
    """Do the settings of the project of `folder` (or the local ones of the person) turn every hook
    off? Claude Code adds them to those of `home`."""
    places = [home / ".claude" / "settings.local.json"]
    for parent in (folder, *folder.parents):
        places += [parent / ".claude" / name for name in ("settings.json", "settings.local.json")]
    for path in places:
        try:
            settings = json.loads(path.read_text(encoding="utf-8-sig")) if path.is_file() else {}
        except (OSError, ValueError):
            continue  # Claude Code does not load it either
        if isinstance(settings, dict) and settings.get("disableAllHooks") is True:
            return t("extensions.gate.hooks_disabled", path=path)
    return None


def _python_problem(registered: list[str], python: str) -> str | None:
    for command in registered:
        if not Path(command).is_file():
            return t("extensions.gate.python_gone", python=command)
        if not _same_file(command, python):
            return t("extensions.gate.other_python", python=command, wanted=python)
    return None


# --- Codex ----------------------------------------------------------------------------------------


def _codex_problem(home: Path, python: str) -> tuple[str | None, bool]:
    """`(why the gate would not run in Codex or None, does it only need the person's approval)`."""
    seen = codex_hooks.inspect(home / ".codex", read_switch.log_dir())
    if seen.error or seen.rejected:
        return t("extensions.gate.unreadable", path=seen.path), False
    ours = [f for f in seen.found if f.name == codex_reads.NAME and f.event == codex_reads.EVENT]
    if not ours or ours[0].group.get("matcher") != codex_reads.MATCHER:
        return t("extensions.gate.missing", path=seen.path, what=codex_reads.NAME), False
    if problem := _python_problem([codex_hooks.python_of(ours[0].group)], python):
        return problem, False
    if codex_reads.NAME not in seen.trusted:
        return t("extensions.gate.not_approved", hook=codex_reads.NAME), True
    return None, False


# --- State, registration and plan -----------------------------------------------------------------


def stable_python(ld_bin: object | None = None) -> tuple[str | None, str | None]:
    """`(interpreter to register, None)` or `(None, why there is none)`."""
    found = ld_bin or claude_plugin.resolve_ld_bin()
    python = getattr(found, "path", None)
    if python:
        return str(python), None
    return None, t("extensions.gate.no_python", reason=getattr(found, "reason", None) or "-")


def present_clients(home: Path) -> list[str]:
    return [client for client in CLIENTS if client in install.present_targets(home)]


def problems(home: Path, python: str) -> list[tuple[str, str, bool]]:
    """`(client, problem, only the person can fix it)` of every client here without the gate."""
    found = []
    for client in present_clients(home):
        if client == "claude":
            problem = _claude_problem(home, python) or _project_problem(home, Path.cwd())
            by_hand = False
        else:
            problem, by_hand = _codex_problem(home, python)
        if problem:
            found.append((client, problem, by_hand))
    return found


def _write(home: Path, client: str, python: str) -> tuple[bool, Path]:
    """Registers the gate in one client: `(changed, file)`. Raises what stops it."""
    if client == "claude":
        path = home / ".claude" / "settings.json"
        return install.update_config_json(path, lambda data: merge(data, python)), path
    path = home / ".codex" / codex_hooks.HOOKS_FILE_NAME
    install._codex_hooks_bytes(path)  # refuses a file Codex would not load
    changed = install.update_config_json(
        path, lambda data: codex_hooks.merge(data, python, only=frozenset({codex_reads.NAME}))
    )
    return bool(changed), path


def register_policy_gate(
    home: Path | None = None, *, clients: list[str] | None = None, ld_bin: object | None = None
) -> list[GateResult]:
    """Registers the policy gate in every client of this machine (Claude Code and Codex) and says
    what it did or why it could not. Never raises; idempotent; does not look at `needed()`.

    `clients` limits it to some of `CLIENTS`; without it, those whose folder exists. An empty list
    means there is no client to protect. A caller that must not leave a machine without its gate
    fails if any result is not `ok`. In Codex a new hook also waits for the person's approval in
    `/hooks`: then `ok` is true and `detail` says so, and `doctor` keeps the error until they do it.
    """
    home = home or Path.home()
    python, reason = stable_python(ld_bin)
    results = []
    for client in clients if clients is not None else present_clients(home):
        folder = home / f".{client}"
        name = "settings.json" if client == "claude" else codex_hooks.HOOKS_FILE_NAME
        if python is None:
            results.append(GateResult(client, False, False, folder / name, reason or ""))
            continue
        try:
            changed, path = _write(home, client, python)
            if client == "claude":
                problem, by_hand = _claude_problem(home, python), False
            else:
                problem, by_hand = _codex_problem(home, python)
        except Exception as exc:
            detail = f"{type(exc).__name__}: {exc}"
            results.append(GateResult(client, False, False, folder / name, detail))
            continue
        done = t("extensions.gate.registered" if changed else "extensions.gate.up_to_date")
        ok = problem is None or by_hand
        detail = "; ".join(part for part in (done if ok else "", problem or "") if part)
        results.append(GateResult(client, ok, changed, path, detail))
    return results


def plan(home: Path, targets: set[str], *, ld_bin: object | None = None) -> list[install.Action]:
    """The actions of `install` and `update`: one per client that needs the gate and lacks it.

    Nothing without a provider or the marker, so an install with no extensions stays as it was.
    """
    clients = [client for client in CLIENTS if client in targets]
    if not clients or not needed():
        return []
    python, reason = stable_python(ld_bin)
    actions = []
    for client in clients:
        if python is None:
            problem, by_hand = reason, False
        elif client == "claude":
            problem, by_hand = _claude_problem(home, python), False
        else:
            problem, by_hand = _codex_problem(home, python)
        if problem is None or by_hand:
            continue

        def _run(client: str = client) -> str:
            [result] = register_policy_gate(home, clients=[client], ld_bin=ld_bin)
            if not result.ok:
                raise RuntimeError(result.detail)
            return result.detail

        groups = [_group(m, python) for m in MATCHERS] if client == "claude" and python else []
        actions.append(
            install.Action(
                "policy-gate",
                home / f".{client}",
                t("extensions.gate.plan", client=client, problem=problem),
                _run,
                literal="\n".join(json.dumps(g, ensure_ascii=False) for g in groups),
            )
        )
    return actions
