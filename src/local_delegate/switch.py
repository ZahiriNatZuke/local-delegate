"""The general delegation switch (REQ-027): one file that every reader looks at.

`local-delegate off` writes `delegation-off.json` in the DEFAULT data folder and `local-delegate on`
deletes it. Its presence is the state: what it holds (`{"off": true, "since": ...}`) is only for
`doctor` and `local_status`. One file in the data folder works the same for Claude Code, Codex,
opencode and Desktop, and never moves an MCP entry (decision «Forma del interruptor coherente»,
option 1).

The path never follows `LOCAL_DELEGATE_LOG_DIR` (T92, H1). That variable may differ between
processes (set in the daemon's MCP entry, not in the terminal), so `off` would write where the
server does not look. The default data folder comes only from the user's own system variables, the
same in the CLI, the daemon, the hooks and the mod. Writing to every known path instead was
rejected: an `on` from another environment would leave behind a copy nobody sees. A copy left in a
`LOG_DIR` that differs (from a build before this) no longer counts: `on` deletes it and `doctor`
warns about it (`legacy_path`).

Who reads it, each without importing this module where that would cost too much:

- the hooks (`hook_common.enabled`, stdlib, its own mirror of the path);
- the read hook's cheap layer and the classifier the mod asks (`read_switch.enabled`);
- the mod (`common.js` `delegationOff`, its own mirror);
- the server (`off_reason`, before any backend call) and `local_status`;
- `doctor` (`checks._probe_delegation_switch`).

Besides the file, the server follows Claude Code's own plugin switch: with `enabledPlugins` saying
`false` for our plugin, a call that comes from Claude Code answers with a notice and delegates
nothing (`plugin_disabled`). And the hooks and the mod follow `/mcp` → disable of the session's
project (`hook_common.claude_mcp_disabled`, `common.js`).
"""

from __future__ import annotations

import contextlib
import json
import os
from datetime import UTC, datetime
from pathlib import Path

from . import read_switch

#: The file's name inside `LOG_DIR`; `read_switch` owns it so its cheap reader needs nothing else.
FILE_NAME = read_switch.DELEGATION_OFF_FILE

#: The id Claude Code gives the plugin in `enabledPlugins` (`claude_plugin.PLUGIN_ID`), repeated so
#: the server does not import the plugin installer; a test ties the two.
PLUGIN_ID = "local-delegate@local-delegate"

#: The `clientInfo.name` Claude Code sends: only its calls follow `enabledPlugins`.
CLAUDE_CODE_CLIENT = "claude-code"

#: What `off_reason` answers.
REASON_SWITCH = "switch"
REASON_PLUGIN = "plugin"


def path(environ=None) -> Path:
    """Where the switch file lives: the canonical path, the same for every process."""
    return read_switch.delegation_off_path(environ)


def legacy_path(environ=None) -> Path | None:
    """The copy a build before T92 wrote in `LOG_DIR`, when `LOG_DIR` is not the default folder;
    `None` when they are the same. It does not count: `on` deletes it and `doctor` warns."""
    old = read_switch.log_dir(environ) / FILE_NAME
    return None if old == path(environ) else old


def is_off(environ=None) -> bool:
    """Whether delegation is switched off: the file exists."""
    return read_switch.delegation_off(environ)


def read_since(target: Path) -> str | None:
    """The `since` of the switch file at `target`, or `None` (missing, or a file someone touched)."""
    try:
        data = json.loads(target.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return None
    value = data.get("since") if isinstance(data, dict) else None
    return value if isinstance(value, str) and value.strip() else None


def since(environ=None) -> str | None:
    """When it was switched off (ISO 8601, UTC), or `None` if it is on or the file says nothing."""
    return read_since(path(environ))


def turn_off() -> tuple[Path, bool]:
    """Writes the file, atomically. `(path, changed)`: `changed` is false if it was already off,
    and then the old `since` stays."""
    target = path()
    if target.exists():
        return target, False
    target.parent.mkdir(parents=True, exist_ok=True)
    body = json.dumps({"off": True, "since": datetime.now(UTC).isoformat(timespec="seconds")})
    temporary = target.with_name(f".{FILE_NAME}.{os.getpid()}.tmp")
    temporary.write_text(body, encoding="utf-8")
    os.replace(temporary, target)
    return target, True


def turn_on() -> tuple[Path, bool]:
    """Deletes the file, and the old copy in `LOG_DIR` if there is one. `(path, changed)`:
    `changed` is false if it was already on."""
    target = path()
    old = legacy_path()
    if old is not None:
        with contextlib.suppress(FileNotFoundError):  # already gone: nothing to delete
            old.unlink()
    try:
        target.unlink()
    except FileNotFoundError:
        return target, False
    return target, True


def _claude_settings_path(environ=None) -> Path:
    """Claude Code's user `settings.json`: under `CLAUDE_CONFIG_DIR`, else `~/.claude`."""
    env = os.environ if environ is None else environ
    base = str(env.get("CLAUDE_CONFIG_DIR") or "").strip()
    root = Path(base) if base else read_switch.home(env) / ".claude"
    return root / "settings.json"


def _project_settings_paths(environ=None) -> list[Path]:
    """The project's `.claude/settings.local.json` and `.claude/settings.json`, most specific
    first. The project is `CLAUDE_PROJECT_DIR` or, without it, the working folder (Claude Code
    starts a stdio MCP server in the project)."""
    env = os.environ if environ is None else environ
    value = str(env.get("CLAUDE_PROJECT_DIR") or "").strip()
    try:
        project = Path(value) if value else Path.cwd()
    except OSError:
        return []
    folder = project / ".claude"
    return [folder / "settings.local.json", folder / "settings.json"]


def _plugin_value(target: Path) -> bool | None:
    """What `enabledPlugins` of one settings file says of our plugin: `True`, `False` or `None`
    (no file, no entry, or a value that is not a boolean)."""
    try:
        data = json.loads(target.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return None
    enabled = data.get("enabledPlugins") if isinstance(data, dict) else None
    value = enabled.get(PLUGIN_ID) if isinstance(enabled, dict) else None
    return value if isinstance(value, bool) else None


def plugin_disabled(environ=None) -> bool:
    """Whether `/plugin` turned our plugin off: `enabledPlugins` says `false` for it.

    T92, H7: as Claude Code does, the most specific settings file that says something decides:
    the project's `settings.local.json`, then the project's `settings.json`, then the user's. So a
    plugin disabled only for one project is off there, and a project that enables it again wins
    over the user's `false`. Only an explicit `false`: a missing entry is the settings delivery,
    which has no plugin."""
    for target in [*_project_settings_paths(environ), _claude_settings_path(environ)]:
        value = _plugin_value(target)
        if value is not None:
            return value is False
    return False


def off_reason(client: str | None = None, environ=None) -> str | None:
    """Why a call must not delegate: `switch`, `plugin` (only for Claude Code) or `None`."""
    if is_off(environ):
        return REASON_SWITCH
    if client == CLAUDE_CODE_CLIENT and plugin_disabled(environ):
        return REASON_PLUGIN
    return None
