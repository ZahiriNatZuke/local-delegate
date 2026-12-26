"""Extension points of the core: what an installed package may add to the daemon, the MCP server
and the CLI (REQ-016, REQ-017).

An extension is a distribution installed in the same environment that declares an entry point in
the group `GROUP`; its value is a callable `register(registry)` that adds its hooks to a
`Registry`. `load()` finds them once per process and keeps the outcome of each one.

**It fails closed.** An extension that is installed but does not load (its import fails, `register`
raises, it registers something invalid) is not «no extension»: `Loaded.gate_required` stays true,
so the port asks for a credential even with no port token, and whatever it managed to register
before failing is dropped whole.

Only the standard library, and nothing of the package at import time: a hook process imports this
module and must not pay for the server. Everything here is synchronous; an authenticator runs in a worker thread.
"""

from __future__ import annotations

import errno
import importlib.metadata
import os
import re
import stat
import sys
import threading
import unicodedata
from collections.abc import Callable, Iterable, Mapping, MutableMapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

#: Entry point group; each value is a callable `register(registry) -> None`.
GROUP = "local_delegate.extensions"
POLICY_FILENAME = ".local-delegate-policy.toml"
#: Marker in the data folder: this machine must have a policy provider, so a policy file that nobody
#: can evaluate blocks. Its presence is what counts, not its content.
POLICY_REQUIRED_FILENAME = "policy-required"
#: `rule` of the `allow` of a policy file that no installed extension can evaluate: a warning to show.
RULE_NO_PROVIDER = "no_policy_provider"
#: `rule` of a write on a policy file.
RULE_POLICY_FILE = "policy_file"
#: `decide_config_write`: the file turns the policy gate on or off.
RULE_GATE_CONFIG = "policy_gate_config"
#: The rule of a write refused because it would change what an extension keeps in the data folder.
RULE_EXTENSION_STATE = "extension_state"

ADMIN = "admin"
USER = "user"
MACHINE = "machine"
KINDS = (ADMIN, USER, MACHINE)

#: From the loosest to the strictest.
ACTIONS = ("allow", "local_only", "block")
MODES = ("enforce", "report")

#: Key of the ASGI scope where the port's gate leaves the `Identity` of the request. A client cannot
#: set it: a scope is built by the server, and only headers come from outside.
IDENTITY_SCOPE_KEY = "local_delegate.identity"

#: `event` of what a sink receives. `usage`: the row of the usage log, as written. `call`: a tool
#: call that wrote no row (`local_status`, an invalid input), so that every answer reaches the sinks.
EVENT_USAGE = "usage"
EVENT_CALL = "call"
#: `policy`: a policy decision other than `allow` (`decide`).
EVENT_POLICY = "policy"

_COMMAND_NAME = re.compile(r"[a-z][a-z0-9-]{0,39}")
#: `local-delegate hook` is dispatched before the CLI's parser (`local_delegate.main`).
_RESERVED_COMMANDS = frozenset({"hook"})
_MAX_ERROR_CHARS = 300


class Denied(Exception):
    """A call guard or an event sink says no. Its message goes to the user."""


class Refused(Exception):
    """A hook stopped the call, with the extension that did it.

    `reason` is the message of its `Denied`; `None` when it raised anything else (`cause` names the
    exception's type; its text is not repeated, since it may carry the input or a token).
    """

    def __init__(self, extension: str, reason: str | None, cause: str) -> None:
        super().__init__(f"{extension}: {reason if reason is not None else cause}")
        self.extension = extension
        self.reason = reason
        self.cause = cause


@dataclass(frozen=True)
class Identity:
    """Who makes a request. The port token's own identity has an empty `user`."""

    user: str
    kind: str
    token_id: str | None = None

    def __post_init__(self) -> None:
        if self.kind not in KINDS:
            raise ValueError(f"unknown_identity_kind: {self.kind!r}")
        if not isinstance(self.user, str):
            raise TypeError("user_not_a_string")


#: What the port token, or a panel session signed with it, stands for.
PORT_IDENTITY = Identity(user="", kind=ADMIN)


@dataclass(frozen=True)
class PolicyDecision:
    action: str
    mode: str
    rule: str | None = None
    source: str | None = None

    def __post_init__(self) -> None:
        if self.action not in ACTIONS:
            raise ValueError(f"unknown_policy_action: {self.action!r}")
        if self.mode not in MODES:
            raise ValueError(f"unknown_policy_mode: {self.mode!r}")


@dataclass(frozen=True)
class Hook:
    """A registered function and the extension it belongs to."""

    extension: str
    fn: Callable[..., Any]


@dataclass(frozen=True)
class WebRouter:
    extension: str
    router: Any
    kinds: frozenset[str]


@dataclass(frozen=True)
class Command:
    extension: str
    name: str
    configure: Callable[..., Any]
    run: Callable[..., Any]


def _checked(fn: Any) -> Callable[..., Any]:
    if not callable(fn):
        raise TypeError(f"not_callable: {type(fn).__name__}")
    return fn


class Registry:
    """What an extension's `register` receives. Closed when `register` returns: adding a hook later
    raises, because the port's gate is decided once, with what is registered by then."""

    def __init__(self, extension: str = "") -> None:
        self._extension = extension
        self._closed = False
        self.authenticators: list[Hook] = []
        self.call_guards: list[Hook] = []
        self.event_sinks: list[Hook] = []
        self.policy_providers: list[Hook] = []
        self.web_routers: list[WebRouter] = []
        self.commands: list[Command] = []

    def _hook(self, fn: Any) -> Hook:
        self._require_open()
        return Hook(self._extension, _checked(fn))

    def _require_open(self) -> None:
        if self._closed:
            raise RuntimeError("registry_closed")

    def add_authenticator(self, fn: Callable[[str], Identity | None]) -> None:
        """`fn(token)`: the identity of a Bearer token, or `None` if it is not one of its own."""
        self.authenticators.append(self._hook(fn))

    def add_call_guard(self, fn: Callable[[dict[str, Any]], None]) -> None:
        """`fn(intent)`, before a tool runs. Any exception stops the call; `Denied` says why."""
        self.call_guards.append(self._hook(fn))

    def add_event_sink(self, fn: Callable[[dict[str, Any]], None]) -> None:
        """`fn(event)`, after a tool ran. `Denied` withholds the answer; anything else is counted."""
        self.event_sinks.append(self._hook(fn))

    def add_policy_provider(self, fn: Callable[[Path, Path], PolicyDecision | None]) -> None:
        """`fn(path, policy_file)`: what that policy file says about `path`."""
        self.policy_providers.append(self._hook(fn))

    def add_web_router(self, router: Any, *, kinds: Iterable[str] = (ADMIN,)) -> None:
        """Routes of the daemon (a FastAPI `APIRouter`) and the identity kinds they admit, besides
        `admin`, which reaches everything. A path of the core is always the core's. The router's
        lifespan and WebSocket routes are not served."""
        self._require_open()
        if isinstance(kinds, str):
            raise TypeError("kinds_is_a_string")
        wanted = frozenset(kinds)
        if not wanted or not wanted <= frozenset(KINDS):
            raise ValueError(f"unknown_identity_kinds: {sorted(map(str, wanted))}")
        if not hasattr(router, "routes"):
            raise TypeError(f"not_a_router: {type(router).__name__}")
        self.web_routers.append(WebRouter(self._extension, router, wanted | {ADMIN}))

    def add_cli(
        self, name: str, configure: Callable[[Any], None], run: Callable[[Any], int | None]
    ) -> None:
        """The subcommand `local-delegate <name>`: `configure(parser)` and `run(args) -> exit code`."""
        self._require_open()
        if not isinstance(name, str) or not _COMMAND_NAME.fullmatch(name):
            raise ValueError(f"invalid_command_name: {name!r}")
        if name in _RESERVED_COMMANDS:
            raise ValueError(f"reserved_command_name: {name!r}")
        self.commands.append(Command(self._extension, name, _checked(configure), _checked(run)))

    def _close(self) -> None:
        self._closed = True

    def _merge(self, other: Registry) -> None:
        taken = {command.name for command in self.commands}
        for command in other.commands:
            if command.name in taken:
                raise ValueError(f"command_name_taken: {command.name!r}")
            taken.add(command.name)
        for name in (
            "authenticators",
            "call_guards",
            "event_sinks",
            "policy_providers",
            "web_routers",
            "commands",
        ):
            getattr(self, name).extend(getattr(other, name))


@dataclass
class Loaded:
    """The hooks in force and the state of every installed extension."""

    registry: Registry
    #: One `{name, version, ok, error}` per installed extension, sorted by name.
    extensions: list[dict[str, Any]]
    #: Hooks that failed while running: `(extension, hook)` to `{count, last}` (an exception type).
    failures: dict[tuple[str, str], dict[str, Any]] = field(default_factory=dict)
    _lock: threading.Lock = field(default_factory=threading.Lock, repr=False)

    @property
    def broken(self) -> list[str]:
        """The installed extensions that did not load."""
        return [str(e["name"]) for e in self.extensions if not e["ok"]]

    @property
    def gate_required(self) -> bool:
        """Must the port ask for a credential even with no port token? (REQ-017 a)."""
        return bool(self.registry.authenticators) or bool(self.broken)

    @property
    def watches_calls(self) -> bool:
        return bool(self.registry.call_guards or self.registry.event_sinks)

    def mark_broken(self, extension: str, error: BaseException) -> None:
        """An extension whose contribution turned out unusable after loading (a router)."""
        for entry in self.extensions:
            if entry["name"] == extension:
                entry["ok"], entry["error"] = False, _error_text(error)

    def record_failure(self, extension: str, hook: str, error: BaseException) -> None:
        with self._lock:
            entry = self.failures.setdefault((extension, hook), {"count": 0, "last": ""})
            entry["count"] += 1
            entry["last"] = type(error).__name__

    def failure_rows(self) -> list[dict[str, Any]]:
        with self._lock:
            return [
                {"extension": extension, "hook": hook, **entry}
                for (extension, hook), entry in sorted(self.failures.items())
            ]


def _error_text(error: BaseException) -> str:
    """The type of a failure to load. Its message is the extension's own text (it may carry a path or
    a credential) and this reaches `local_status`."""
    return type(error).__name__[:_MAX_ERROR_CHARS]


def _entry_points() -> list[importlib.metadata.EntryPoint]:
    return sorted(importlib.metadata.entry_points(group=GROUP), key=lambda ep: (ep.name, ep.value))


def _version_of(entry_point: importlib.metadata.EntryPoint) -> str | None:
    try:
        dist = entry_point.dist
        return dist.version if dist is not None else None
    except Exception:
        return None  # broken metadata: the version is shown, it decides nothing


def _discover() -> Loaded:
    loaded = Loaded(registry=Registry(), extensions=[])
    try:
        found = _entry_points()
    except Exception as exc:
        # Nobody can say whether an extension is installed: that is not «none».
        loaded.extensions.append(
            {"name": GROUP, "version": None, "ok": False, "error": _error_text(exc)}
        )
        loaded.registry._close()
        return loaded
    for entry_point in found:
        error: str | None = None
        own = Registry(entry_point.name)
        try:
            entry_point.load()(own)
            own._close()
            loaded.registry._merge(own)
        except (Exception, SystemExit) as exc:
            own._close()
            error = _error_text(exc)
        loaded.extensions.append(
            {
                "name": entry_point.name,
                "version": _version_of(entry_point),
                "ok": error is None,
                "error": error,
            }
        )
    loaded.registry._close()
    return loaded


_LOCK = threading.RLock()
_LOADED: Loaded | None = None
_LOADING = threading.Event()  # set by the thread that has the lock, while it looks


def load() -> Loaded:
    """The extensions of this environment, found and registered once per process. Never raises for
    an extension's fault: it is in `Loaded.extensions`."""
    global _LOADED
    if _LOADED is not None:
        return _LOADED
    with _LOCK:
        if _LOADED is None:
            if _LOADING.is_set():
                raise RuntimeError("load_called_while_loading")
            _LOADING.set()
            try:
                _LOADED = _discover()
            finally:
                _LOADING.clear()
        return _LOADED


def reset() -> None:
    """Forget what was loaded, so the next `load()` looks again."""
    global _LOADED
    with _LOCK:
        _LOADED = None


# --- Running the hooks --------------------------------------------------------------------------


def authenticate(token: str) -> Identity | None:
    """The identity an authenticator gives to `token`, or `None` if nobody knows it.

    The first answer wins. An authenticator that raises, or answers something that is not an
    `Identity` with a user, raises `Refused`: the next one is not asked (REQ-017 b).
    """
    loaded = load()
    for hook in loaded.registry.authenticators:
        try:
            identity = hook.fn(token)
            if identity is None:
                continue
            if not isinstance(identity, Identity) or not identity.user:
                raise TypeError("not_an_identity_with_a_user")
        except (Exception, SystemExit) as exc:
            loaded.record_failure(hook.extension, "authenticator", exc)
            raise Refused(hook.extension, None, type(exc).__name__) from exc
        return identity
    return None


def run_guards(intent: Mapping[str, Any]) -> None:
    """Every call guard sees `intent`; the first one that raises stops the call with `Refused`."""
    loaded = load()
    for hook in loaded.registry.call_guards:
        try:
            hook.fn(dict(intent))
        except Denied as exc:
            raise Refused(hook.extension, str(exc), type(exc).__name__) from exc
        except (Exception, SystemExit) as exc:
            loaded.record_failure(hook.extension, "call_guard", exc)
            raise Refused(hook.extension, None, type(exc).__name__) from exc


def emit(event: Mapping[str, Any]) -> Refused | None:
    """Gives `event` to every sink; the first `Denied`, or `None`. The rest still receive it.

    Any other exception is counted (`Loaded.failures`) and stops nothing: whether an event is
    mandatory is the extension's decision, and `Denied` is how it says so. Never raises.
    """
    loaded = load()
    refused: Refused | None = None
    for hook in loaded.registry.event_sinks:
        try:
            hook.fn(dict(event))
        except Denied as exc:
            refused = refused or Refused(hook.extension, str(exc), type(exc).__name__)
        except (Exception, SystemExit) as exc:
            loaded.record_failure(hook.extension, "event_sink", exc)
    return refused


def request_identity(scope: MutableMapping[str, Any] | Mapping[str, Any]) -> Identity | None:
    """Who the port's gate says is behind this ASGI scope; `None` when the port has no gate.

    For the handlers of an extension's routes: `request_identity(request.scope)`.
    """
    identity = scope.get(IDENTITY_SCOPE_KEY)
    return identity if isinstance(identity, Identity) else None


# --- Policy files -------------------------------------------------------------------------------

#: The file cannot be there: no such name, a parent that is a file, a name the system refuses.
_ABSENT_ERRNO = frozenset({errno.ENOENT, errno.ENOTDIR, errno.EINVAL, errno.ENAMETOOLONG})
#: From this length on Windows may answer «not found» for a file that exists.
_WINDOWS_LONG_PATH = 240


def _system_path(path: str) -> str:
    if os.name != "nt" or len(path) < _WINDOWS_LONG_PATH or path.startswith("\\\\?\\"):
        return path
    return "\\\\?\\UNC\\" + path[2:] if path.startswith("\\\\") else "\\\\?\\" + path


def _present(path: str) -> bool:
    """Is there a directory entry at `path`? One that cannot be looked at counts as present: whoever
    reads it then fails, and an unreadable policy file blocks. A dangling link is present too."""
    try:
        os.lstat(_system_path(path))
    except OSError as exc:
        return exc.errno not in _ABSENT_ERRNO
    return True


def _seen(file: Path) -> bool:
    """Is there surely an entry at `file`? `_present` also counts what cannot be looked at."""
    try:
        os.lstat(_system_path(str(file)))
    except OSError:
        return False
    return True


def is_device(path: str) -> bool:
    """Is `path` a device (`nul`, `/dev/null`) and not a file of any folder? The policy gate has
    the same function."""
    if os.name != "nt":
        return os.path.dirname(path) == "/dev" and not os.path.isdir(path)
    full = os.path.abspath(path)
    return full[:4] == "\\\\.\\" and "\\" not in full[4:]


def policy_files(path: str | os.PathLike[str]) -> list[Path]:
    """The policy files that govern `path`: those of every folder above it, both as it is written
    and as it really is (links resolved), nearest first and without repeats.

    `path` need not exist; a folder counts its own policy file too. A relative path starts at the
    working directory and `~` is not expanded: the caller does. Raises `ValueError` on a path with
    a null character, which must count as a refusal.
    """
    raw = os.fspath(path)
    if "\0" in raw:
        raise ValueError("null_character_in_path")
    if is_device(raw):
        return []
    found: list[Path] = []
    seen: set[str] = set()
    for start in (os.path.abspath(raw), os.path.realpath(raw)):
        folder = start
        while True:
            candidate = os.path.join(folder, POLICY_FILENAME)
            key = os.path.normcase(candidate)
            if key not in seen:
                seen.add(key)
                if _present(candidate):
                    found.append(Path(candidate))
            parent = os.path.dirname(folder)
            if parent == folder:
                break
            folder = parent
    return found


# --- Policy decision ----------------------------------------------------------------------------

_NO_OPINION = PolicyDecision("allow", "report")
_MAX_POLICY_BYTES = 1024 * 1024
_TOML_LINE = re.compile(r"\(at line (\d{1,9}),")


class _PolicyFileError(Exception):
    """A policy file that cannot be read or is not TOML. The message has the cause and the line,
    never the file's text."""


def _plain_name(name: str) -> str:
    """Windows drops the dots and blanks at the end of a name, and opens `name::$DATA` as `name`."""
    return (name.split(":", 1)[0].rstrip(". ") if os.name == "nt" else name).casefold()


def is_policy_file(path: str | os.PathLike[str]) -> bool:
    """Is `path` a policy file: by its name, through a link, or another name (a hard link) of one of
    those that govern it? The policy gate has the same function."""
    written = os.fspath(path)
    real = os.path.realpath(written)
    if POLICY_FILENAME in {_plain_name(os.path.basename(p)) for p in (written, real)}:
        return True
    try:
        file = os.stat(_system_path(real))
        if file.st_nlink < 2 or not stat.S_ISREG(file.st_mode):
            return False
    except (OSError, ValueError):
        return False
    for policy in policy_files(written):
        try:
            if os.path.samestat(file, os.stat(_system_path(str(policy)))):
                return True
        except OSError:
            continue  # a dangling link
    return False


def gate_needed() -> bool:
    """Must the clients have the policy gate? With a policy provider installed, an extension that
    did not load (it may be the provider) or the «policy required» marker."""
    loaded = load()
    return bool(loaded.registry.policy_providers or loaded.broken) or policy_required()


#: The files where the clients register the gate, or that turn it off: `(folder, names)`. Of any
#: project, since the settings of one apply to the sessions opened there.
CLIENT_CONFIGS = {
    ".claude": frozenset({"settings.json", "settings.local.json"}),
    ".codex": frozenset({"config.toml", "hooks.json"}),
}


def is_protected_config(path: str | os.PathLike[str]) -> bool:
    """Is `path` one of `CLIENT_CONFIGS`, the «policy required» marker or the state of an extension
    (`is_extension_state`), through a link too?"""
    from . import read_switch

    raw = os.fspath(path)
    for name in (os.path.abspath(raw), os.path.realpath(raw)):
        folder, last = os.path.split(name)
        last = _plain_name(last)
        if last in CLIENT_CONFIGS.get(_plain_name(os.path.basename(folder)), ()):
            return True
    for below in read_switch.ways_from_data_folder(raw):
        if [_plain_name(part) for part in below] == [POLICY_REQUIRED_FILENAME]:
            return True
    return is_extension_state(raw)


def is_extension_state(path: str | os.PathLike[str]) -> bool:
    """Is `path` where an installed extension keeps its state, through a link too?

    That is `<data folder>/<name>/`, with all that is in it, and `<data folder>/<name>.toml`, where
    `<name>` is the name of its entry point: its role, its audit log, what it knows of its server.
    Of every installed extension, also one that did not load.
    """
    from . import read_switch

    names = {_plain_name(str(entry["name"])) for entry in load().extensions}
    files = {f"{name}.toml" for name in names}
    # By every way down: `<data folder>/other` may be a link to `<data folder>/<name>`.
    for below in read_switch.ways_from_data_folder(path) if names else ():
        parts = [_plain_name(part) for part in below]
        if parts and (parts[0] in names or (len(parts) == 1 and parts[0] in files)):
            return True
    return False


def protected_names() -> frozenset[str]:
    """The names, without their case, of everything that the gate keeps from the clients: the data
    folders and those above them, what the extensions keep there and the settings of the clients.
    For telling what a pattern cannot reach."""
    from . import read_switch

    kept = {_plain_name(str(entry["name"])) for entry in load().extensions}
    names = {POLICY_FILENAME, POLICY_REQUIRED_FILENAME, *kept, *(f"{name}.toml" for name in kept)}
    for folder, files in CLIENT_CONFIGS.items():
        names |= {folder, *files}
    for data in (read_switch.log_dir(), read_switch.data_dir()):
        names |= {os.path.basename(way) for way in read_switch.on_the_way(str(data))}
        for name in kept:
            for _folder, folders, files in os.walk(os.path.join(data, name)):
                names |= {*folders, *files}
    return frozenset(name.casefold() for name in names)


def policy_required() -> bool:
    """Is the marker `POLICY_REQUIRED_FILENAME` in the data folder?

    Both the folder in force and the default one are looked at: `LOCAL_DELEGATE_LOG_DIR` may come
    from the entry of one client, and it must not hide the marker. One that cannot be looked at
    counts as present.
    """
    from . import read_switch

    folders = (read_switch.log_dir(), read_switch.data_dir())
    return any(_present(os.path.join(folder, POLICY_REQUIRED_FILENAME)) for folder in folders)


def _check_policy_file(file: Path) -> dict[str, Any]:
    """The document of `file`; raises `_PolicyFileError` if it is not a readable TOML."""
    import tomllib

    name = _system_path(str(file))
    try:
        # Asked before opening: opening a pipe would wait for a writer.
        if not stat.S_ISREG(os.stat(name).st_mode):
            raise _PolicyFileError("not_a_regular_file")
        with open(name, "rb") as handle:
            raw = handle.read(_MAX_POLICY_BYTES + 1)
    except OSError as exc:
        raise _PolicyFileError(type(exc).__name__) from exc
    if len(raw) > _MAX_POLICY_BYTES:
        raise _PolicyFileError("too_large")
    try:
        return tomllib.loads(raw.decode("utf-8-sig"))
    except UnicodeDecodeError as exc:
        line = exc.object[: exc.start].count(b"\n") + 1
        raise _PolicyFileError(f"not_utf8, line {line}") from exc
    except tomllib.TOMLDecodeError as exc:
        # Only the line: the parser's message may quote the file.
        found = _TOML_LINE.search(str(exc))
        line = int(found[1]) if found else raw.count(b"\n") + 1
        raise _PolicyFileError(f"invalid_toml, line {line}") from exc


def _is_under(path: str, folder: str) -> bool:
    path, folder = os.path.normcase(path), os.path.normcase(folder)
    return path == folder or path.startswith(folder.rstrip(os.sep) + os.sep)


def _strictness(decision: PolicyDecision) -> tuple[bool, int]:
    """The mode first and then the action: anything in `enforce` beats anything in `report`."""
    return decision.mode == "enforce", ACTIONS.index(decision.action)


def _failed(rule: str, source: Path | None) -> PolicyDecision:
    return PolicyDecision("block", "enforce", rule, str(source) if source else None)


def _ask_provider(hook: Hook, path: Path, file: Path) -> PolicyDecision:
    answer = hook.fn(path, file)
    if answer is None:
        return _NO_OPINION
    if not isinstance(answer, PolicyDecision) or not isinstance(answer.rule, str | None):
        raise TypeError("not_a_policy_decision")
    return replace(answer, source=str(file))


#: Systems whose disk does not tell `A.txt` from `a.txt`.
_IGNORES_CASE = sys.platform in {"darwin", "win32"}


def _without_stream(path: str) -> str:
    """`path` as Windows opens it: `file.txt:stream` and `folder::$INDEX_ALLOCATION` name another
    stream of the same file. The colon of the drive stays."""
    drive, rest = os.path.splitdrive(path)
    parts = re.split(r"([\\/])", rest)
    return drive + "".join(part.split(":", 1)[0] for part in parts)


def _as_on_disk(path: str, folder: str) -> str:
    """`path`, which is under `folder`, with the names below it spelled as the disk has them."""
    found = folder
    for part in [p for p in path[len(folder) :].split(os.sep) if p]:
        try:
            names = os.listdir(_system_path(found))
        except OSError:
            names = []
        if part not in names:
            wanted = unicodedata.normalize("NFC", part).casefold()
            part = next(
                (n for n in names if unicodedata.normalize("NFC", n).casefold() == wanted), part
            )
        found = os.path.join(found, part)
    return found


def _names_for(path: str, folder: str) -> list[str]:
    """The names of `path` under `folder` that a rule may match: as written, as it really is (a link
    inside the governed folder has two) and as the disk spells it."""
    if os.name == "nt":
        path = _without_stream(path)
    names = list(dict.fromkeys((os.path.abspath(path), os.path.realpath(path))))
    under = [name for name in names if _is_under(name, folder)]
    if _IGNORES_CASE:
        under += [_as_on_disk(name, folder) for name in under]
    return list(dict.fromkeys(under)) or names


def _evaluate(path: str, files: Sequence[Path]) -> PolicyDecision:
    """The strictest answer of every provider about every policy file. It stops at the first
    failure, since nothing is stricter than its `block`."""
    for file in files:
        try:
            _check_policy_file(file)
        except _PolicyFileError as exc:
            return _failed(f"unreadable_policy_file ({exc})", file)
    loaded = load()
    if loaded.broken:
        return _failed(f"extension_not_loaded ({', '.join(loaded.broken)})", files[0])
    providers = loaded.registry.policy_providers
    if not providers:
        if policy_required():
            return _failed(f"{RULE_NO_PROVIDER} (policy_required)", files[0])
        return PolicyDecision("allow", "report", RULE_NO_PROVIDER, str(files[0]))
    strictest = _NO_OPINION
    for file in files:
        for name in _names_for(path, str(file.parent)):
            for hook in providers:
                try:
                    answer = _ask_provider(hook, Path(name), file)
                except (Exception, SystemExit) as exc:
                    loaded.record_failure(hook.extension, "policy_provider", exc)
                    # Like a guard: only the message of a `Denied` is meant for the user.
                    cause = str(exc) if isinstance(exc, Denied) else type(exc).__name__
                    return _failed(f"provider_failed ({hook.extension}: {cause})", file)
                if _strictness(answer) > _strictness(strictest):
                    strictest = answer
    return strictest


def decide(path: str | os.PathLike[str], *, tool: str, origin: str) -> PolicyDecision:
    """What the policy files that govern `path` say about reading it (REQ-019). Never raises.

    `tool` is the tool that asks and `origin` the door it came through (`mcp`, a client's hook);
    both only go to the event. With no policy file the answer is `allow` and nothing else is
    loaded. **It fails closed**: with a policy file present, whatever stops the evaluation (an
    unreadable file, a provider that raises, an extension that did not load) is `block` in
    `enforce`, with the cause in `rule`. An `allow` whose rule is `RULE_NO_PROVIDER` means that
    nobody could evaluate the file: the caller may warn.

    A decision other than `allow` goes to the event sinks, without content; in `enforce`, a sink
    that denies it turns it into `block`.
    """
    files: list[Path] = []
    try:
        files = policy_files(path)
        if not all(map(_seen, files)) and not gate_needed():
            # With no policy in use, a folder above that cannot be looked into is not one.
            files = [file for file in files if _seen(file)]
        if not files:
            return _NO_OPINION
        decision = _evaluate(os.fspath(path), files)
    except (Exception, SystemExit) as exc:
        decision = _failed(f"evaluation_failed ({type(exc).__name__})", files[0] if files else None)
    return _audited(decision, path, tool=tool, origin=origin)


def decide_policy_write(path: str | os.PathLike[str], *, tool: str, origin: str) -> PolicyDecision:
    """May a client create, change or delete the policy file `path`? Never raises.

    `block` while any policy file that governs it, itself included, is in `enforce`; in `report` if
    all of them say `mode = "report"`. A mode that is missing or odd, or a file that cannot be read,
    counts as `enforce`: only a person relaxes a policy. With nobody to evaluate policies it is
    `allow`, as in `decide`. Fails closed and is emitted like `decide`.
    """
    files: list[Path] = []
    try:
        files = policy_files(path)
        if not files:
            return _NO_OPINION
        loaded = load()
        if not loaded.registry.policy_providers and not loaded.broken and not policy_required():
            return PolicyDecision("allow", "report", RULE_NO_PROVIDER, str(files[0]))
        decision = PolicyDecision("block", "report", RULE_POLICY_FILE, str(files[0]))
        for file in files:
            try:
                mode = _check_policy_file(file).get("mode")
            except _PolicyFileError:
                mode = None
            if mode != "report":
                decision = _failed(RULE_POLICY_FILE, file)
                break
    except (Exception, SystemExit) as exc:
        decision = _failed(f"evaluation_failed ({type(exc).__name__})", files[0] if files else None)
    return _audited(decision, path, tool=tool, origin=origin)


def decide_config_write(path: str | os.PathLike[str], *, tool: str, origin: str) -> PolicyDecision:
    """May a client write or delete `path`, if it is a file that turns the gate on or off or the
    state of an extension (`is_protected_config`)? Never raises.

    `block` while the gate is needed: only a person, or `install` and `update`, change it. Fails
    closed and is emitted like `decide`.
    """
    try:
        if not gate_needed() or not is_protected_config(path):
            return _NO_OPINION
        rule = RULE_EXTENSION_STATE if is_extension_state(path) else RULE_GATE_CONFIG
        decision = PolicyDecision("block", "enforce", rule, str(path))
    except (Exception, SystemExit) as exc:
        decision = _failed(f"evaluation_failed ({type(exc).__name__})", None)
    return _audited(decision, path, tool=tool, origin=origin)


def decide_folder_move(path: str | os.PathLike[str], *, tool: str, origin: str) -> PolicyDecision:
    """May a client move, rename, delete or make a link to `path`, or write over it, if it is a
    data folder of local-delegate or a folder above one? Never raises.

    `block` while the gate is needed: the «policy required» marker and the state of the extensions
    go with the folder. Fails closed and is emitted like `decide`.
    """
    try:
        from . import read_switch

        if not gate_needed() or not read_switch.holds_data_folder(path):
            return _NO_OPINION
        decision = PolicyDecision("block", "enforce", RULE_GATE_CONFIG, str(path))
    except (Exception, SystemExit) as exc:
        decision = _failed(f"evaluation_failed ({type(exc).__name__})", None)
    return _audited(decision, path, tool=tool, origin=origin)


def _audited(
    decision: PolicyDecision, path: str | os.PathLike[str], *, tool: str, origin: str
) -> PolicyDecision:
    """`decision` once its event reached the sinks; `block` if one denies it in `enforce`."""
    if decision.action == "allow":
        return decision
    try:
        refused = emit(
            {
                "event": EVENT_POLICY,
                "ts": datetime.now(UTC).isoformat(timespec="seconds"),
                "path": str(path),
                "tool": tool,
                "origin": origin,
                "action": decision.action,
                "mode": decision.mode,
                "rule": decision.rule,
                "policy_file": decision.source,
            }
        )
        cause = f"{refused.extension}: {refused.reason}" if refused else None
    except Exception as exc:
        cause = type(exc).__name__
    if cause is None or decision.mode != "enforce":
        return decision
    return replace(decision, action="block", rule=f"{decision.rule}; event_sink_denied ({cause})")
