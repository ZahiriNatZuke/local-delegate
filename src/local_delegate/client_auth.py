"""Gives a credential to the client entries that talk to this daemon (REQ-006, REQ-008).

The port demands a token on loopback too since 0.60.0. An entry written before has none and would be
left at a 401, so the daemon fixes it when it starts, and `update` does the same: Claude Code gets
the `headersHelper`, Codex and opencode the stdio bridge. Both read the token from the store, so the
plain-text variable is not needed any more.

Only our own entry (`local-delegate`), only when its URL is this daemon, and never one with a
credential of its own. The rest of the entry and of the file stays as it was. The client's program
is never run: whoever starts at login must not open anything.
"""

from __future__ import annotations

import json
import os
import re
import tomllib
from collections.abc import Callable
from dataclasses import dataclass
from ipaddress import ip_address
from pathlib import Path
from urllib.parse import urlsplit

from . import config, desktop_config, install
from .i18n import t

CLIENTS = ("claude", "codex", "opencode")
_VARIABLE = install.WEB_TOKEN_VAR
#: A credential the user chose: a literal, another variable, another program.
_THEIRS = "theirs"


@dataclass(frozen=True)
class Target:
    """What an entry must point to: the daemon, and the executable that hands out its token."""

    host: str
    port: int
    executable: Path
    #: Also leaves the variable of an entry that works with it (`update` on Windows).
    leave_variable: bool = False
    #: Also moves to this executable an entry whose own is still there (`update`).
    follow: bool = False


@dataclass(frozen=True)
class Outcome:
    client: str
    path: Path
    #: Why it could not be written, or ``None`` when it was.
    blocked: str | None = None


def is_this_daemon(url: object, host: str, port: int) -> bool:
    """Whether ``url`` reaches the daemon that listens on ``host``:``port``."""
    try:
        target = urlsplit(url if isinstance(url, str) else "")
        name, target_port = target.hostname, target.port
    except ValueError:
        return False
    if target.scheme != "http" or not name or target_port != port:
        return False
    host = config.bare_host(host).lower()
    if name == host:
        return True
    wildcard = host in ("0.0.0.0", "::")
    if name == "localhost":
        return wildcard or config.listens_on_loopback(host)
    try:
        address = ip_address(name)
    except ValueError:
        return False
    if not address.is_loopback:
        return False
    # A wildcard answers only in its own family (`config.reachable_host`).
    if wildcard:
        return address.version == (6 if host == "::" else 4)
    return host == "localhost"


def _credential(client: str, entry: dict) -> str | None:
    """`None` (none), the variable it refers to, or `_THEIRS`."""
    if client == "codex":
        if entry.get("http_headers") or entry.get("env_http_headers"):
            return _THEIRS
        return entry.get("bearer_token_env_var") or None
    if entry.get("headersHelper"):
        return _THEIRS
    headers = entry.get("headers")
    for name, value in (headers if isinstance(headers, dict) else {}).items():
        if name.lower() == "authorization":
            found = install._REFERENCE_RE.match(value) if isinstance(value, str) else None
            return (found.group(1) or found.group(2)) if found else _THEIRS
    return None


def _own_executable(entry: dict) -> str | None:
    """The executable of ours that the entry already starts: the bridge or the header helper."""
    helper = entry.get("headersHelper")
    if install.is_header_helper(helper):
        quoted = re.match(r'\s*"([^"]+)"', helper)
        return quoted.group(1) if quoted else None
    return desktop_config.bridge_command(entry)


def needs(client: str, entry: object, target: Target) -> bool:
    """Whether the entry has to change to get into the port."""
    if not isinstance(entry, dict):
        return False
    current = _own_executable(entry)
    if current:
        same = os.path.normcase(current) == os.path.normcase(str(target.executable))
        return not same and (target.follow or not Path(current).is_file())
    if not is_this_daemon(entry.get("url"), target.host, target.port):
        return False
    credential = _credential(client, entry)
    if credential == _VARIABLE:
        return target.leave_variable or not os.environ.get(_VARIABLE)
    return credential is None


def _bridge(entry: dict, target: Target) -> list[str]:
    url = desktop_config.bridge_url(entry) or entry.get("url")
    default = url is None or url == install._DEFAULT_MCP_URL
    return desktop_config.bridge_argv(target.executable, None if default else url)


def _claude(entry: dict, target: Target) -> dict:
    if desktop_config.is_bridge_entry(entry):
        command, *args = _bridge(entry, target)
        return {**entry, "command": command, "args": args}
    headers = {
        k: v for k, v in (entry.get("headers") or {}).items() if k.lower() != "authorization"
    }
    new = {k: v for k, v in entry.items() if k != "headers"}
    if headers:
        new["headers"] = headers
    helper = install.header_helper_command(target.executable)
    if helper is None:
        raise ValueError(t("install.client_auth.path_not_usable", path=target.executable))
    return {**new, "headersHelper": helper}


def _opencode(entry: dict, target: Target) -> dict:
    kept = {
        k: v for k, v in entry.items() if k not in ("type", "url", "headers", "oauth", "command")
    }
    return {"type": "local", "command": _bridge(entry, target), **kept}


def _json_file(client: str, path: Path, target: Target) -> bool:
    """Changes the entry inside a JSON file. ``False`` when there was nothing to change."""
    key, change = ("mcpServers", _claude) if client == "claude" else ("mcp", _opencode)

    def _run(data: dict) -> tuple[dict, bool]:
        servers = data.get(key)
        entry = servers.get(install.SERVER_NAME) if isinstance(servers, dict) else None
        if not needs(client, entry, target):
            return data, False
        servers[install.SERVER_NAME] = change(entry, target)
        return data, True

    return install.update_config_json(path, _run)


_CODEX_HTTP_LINE = re.compile(
    r"(?m)^[ \t]*(?:url|bearer_token_env_var|command|args)[ \t]*=.*(?:\n|\Z)"
)


def _codex_text(text: str, target: Target) -> str:
    """The TOML with our table through the bridge; the same text when it does not have to change."""
    section = install._CODEX_SECTION_RE.search(text)
    entry = _codex_entry(text)
    if section is None or entry is None or not needs("codex", entry, target):
        return text
    command, *args = _bridge(entry, target)
    head, _, body = section.group(0).partition("\n")
    lines = f"command = {json.dumps(command)}\nargs = {json.dumps(args)}\n"
    table = f"{head}\n{lines}{_CODEX_HTTP_LINE.sub('', body)}"
    new = text[: section.start()] + table + text[section.end() :]
    expected = {k: v for k, v in entry.items() if k not in ("url", "bearer_token_env_var")}
    if _codex_entry(new) != {**expected, "command": command, "args": args}:
        raise ValueError(t("install.client_auth.not_understood"))
    return new


def _codex_entry(text: str) -> dict | None:
    try:
        servers = tomllib.loads(text).get("mcp_servers")
    except tomllib.TOMLDecodeError as exc:
        raise ValueError(t("install.client_auth.not_understood")) from exc
    entry = servers.get(install.SERVER_NAME) if isinstance(servers, dict) else None
    return entry if isinstance(entry, dict) else None


def _codex_file(path: Path, target: Target) -> bool:
    for _attempt in range(2):
        before = path.read_bytes()
        text = before.decode("utf-8-sig").replace("\r\n", "\n")
        new = _codex_text(text, target)
        if new == text:
            return False
        if path.read_bytes() == before:
            install._write_text(path, new)
            return True
    raise ValueError(t("install.config_changed", path=path))


def _files(home: Path, client: str) -> list[Path]:
    if client == "claude":
        paths = [home / ".claude.json"]
    elif client == "codex":
        paths = [home / ".codex" / "config.toml"]
    else:
        paths = list(install.opencode_config_paths(home))
    return [path for path in paths if path.is_file()]


def _entry(client: str, path: Path) -> dict | None:
    """Our entry in ``path``, or ``None`` when it is not there or the file cannot be read."""
    try:
        if client == "codex":
            return _codex_entry(path.read_text("utf-8-sig"))
        data = json.loads(install.strip_jsonc(path.read_text("utf-8-sig")))
        servers = data.get("mcpServers" if client == "claude" else "mcp")
        return servers.get(install.SERVER_NAME)
    except (OSError, ValueError, AttributeError):
        return None


def unreadable(home: Path) -> list[Path]:
    """The configuration files that are there and make no sense, so nobody can tell what they need."""
    found = []
    for client in CLIENTS:
        for path in _files(home, client):
            try:
                text = path.read_text("utf-8-sig")
                if client == "codex":
                    tomllib.loads(text)
                elif text.strip():
                    json.loads(install.strip_jsonc(text))
            except (OSError, ValueError):
                found.append(path)
    return found


def pending(home: Path, target: Target) -> list[tuple[str, Path]]:
    """`(client, file)` of the entries that have to change. It only reads."""
    return [
        (client, path)
        for client in CLIENTS
        for path in _files(home, client)
        if needs(client, _entry(client, path), target)
    ]


def switch(client: str, path: Path, target: Target) -> Outcome | None:
    """Changes one entry. ``None`` when, read again, there was nothing left to change."""
    try:
        if client == "opencode" and install.has_comments(path.read_text("utf-8-sig")):
            return Outcome(client, path, t("install.opencode.has_comments"))
        write: Callable[[], bool] = (
            (lambda: _codex_file(path, target))
            if client == "codex"
            else (lambda: _json_file(client, path, target))
        )
        return Outcome(client, path) if write() else None
    except (OSError, ValueError, install.UnreadableConfigError) as exc:
        return Outcome(client, path, str(exc))


def target_for(home: Path, host: str, port: int, **flags: bool) -> Target | None:
    """The target with the executable that runs, or ``None`` when no entry may point to it: uv's
    cache and a checkout do not outlive this process."""
    opts = install.Options(home=home, components=set(), targets=set(), python_exe="")
    executable = install.desktop_executable(opts)
    if install.desktop_unstable_reason(opts) or not executable.is_file():
        return None
    return Target(host, port, executable, **flags)


def client_name(client: str) -> str:
    return t(f"install.credential.client.{client}")


def describe(outcome: Outcome) -> str:
    name = client_name(outcome.client)
    if outcome.blocked:
        return t(
            "install.client_auth.blocked", client=name, path=outcome.path, reason=outcome.blocked
        )
    return t("install.client_auth.switched", client=name, path=outcome.path)
