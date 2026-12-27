"""The engine of `setup`: four verbs that speak data (REQ-011).

- `detect`: what there is on this machine; it changes nothing.
- `plan`: from the choices, the exact steps and a fingerprint of what they start from.
- `apply`: runs a plan, telling each step as it happens. It refuses if anything the plan looked at
  changed since: what the person approved is no longer what would be written.
- `verify`: the same checks as `doctor`, as data.

Everything it takes and gives is JSON, so the terminal (`setup_wizard`) and any other front end use
the same one. No secret is ever in that data: the key of a provider travels as an argument of
`apply`, or as the name of the variable that holds it.
"""

from __future__ import annotations

import hashlib
import json
import os
import sys
from collections.abc import Callable
from contextlib import redirect_stdout
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, TextIO
from urllib.parse import urlsplit

from . import config, desktop_config, install, providers, setup
from .i18n import t
from .version import get_version

SCHEMA = 1
DESKTOP = "desktop"
CLIENTS = ("claude", "codex", "opencode", DESKTOP)
BACKENDS = ("keep", "local", "remote", "provider")
COMPONENTS = ("hooks", "skill", "memory", "mcp")
#: Kinds of step that the ones after them need: when one fails, the plan stops there.
_ESSENTIAL = ("models", "pair", "service")
#: Stands for the key while planning, so the plan has the step that keeps it. It is never run.
_KEY_TO_COME = "key-to-come"

Emit = Callable[[dict], None]


class EngineError(ValueError):
    """The request cannot be done. ``code`` is for programs and the text for people."""

    def __init__(self, code: str, text: str) -> None:
        super().__init__(text)
        self.code = code


@dataclass(frozen=True)
class Choices:
    """What the person decides. The defaults change the least."""

    clients: tuple[str, ...] = ()
    backend: str = "keep"
    #: `remote`: the address of the other machine.
    url: str | None = None
    provider: str | None = None
    #: The NAME of the environment variable with the key (`remote`, `provider`), never the key.
    key_env: str | None = None
    tier: int | None = None
    service: bool = False
    #: Replace an entry of Codex that somebody wrote by hand.
    replace_codex: bool = False

    @classmethod
    def from_json(cls, data: object) -> Choices:
        if not isinstance(data, dict):
            raise EngineError("bad_choices", t("setup.engine.error.not_object"))
        unknown = sorted(str(name) for name in set(data) - set(cls.__dataclass_fields__))
        if unknown:
            raise EngineError(
                "bad_choices", t("setup.engine.error.unknown", names=", ".join(unknown))
            )
        required = {"clients": list, "backend": str, "service": bool, "replace_codex": bool}
        for name, value in data.items():
            kind = required.get(name, int if name == "tier" else str)
            if type(value) is not kind and not (value is None and name not in required):
                raise EngineError("bad_choices", t("setup.engine.error.value", name=name))
        clients = data.get("clients") or []
        if not all(client in CLIENTS for client in clients):
            raise EngineError("bad_choices", t("setup.engine.error.value", name="clients"))
        if data.get("backend", "keep") not in BACKENDS:
            raise EngineError("bad_choices", t("setup.engine.error.value", name="backend"))
        ordered = tuple(client for client in CLIENTS if client in clients)
        return cls(**{**data, "clients": ordered})

    def to_json(self) -> dict:
        data = {name: getattr(self, name) for name in self.__dataclass_fields__}
        return {**data, "clients": [client for client in CLIENTS if client in self.clients]}


@dataclass
class Step:
    kind: str
    target: str
    detail: str
    run: Callable[[], object] = field(repr=False)
    #: What is written, word for word, when that can be told beforehand (`install --dry-run`).
    writes: str = ""
    needs: str | None = None

    def to_json(self, number: int) -> dict:
        return {
            "id": number,
            "kind": self.kind,
            "target": self.target,
            "detail": self.detail,
            "writes": self.writes,
        }


# --- detect ---------------------------------------------------------------------------------------
def _entries(home: Path) -> dict[str, dict | None]:
    servers = install._read_json(home / ".claude.json").get("mcpServers")
    claude = servers.get(install.SERVER_NAME) if isinstance(servers, dict) else None
    return {
        "claude": claude if isinstance(claude, dict) else None,
        "codex": install.codex_mcp_installed(home),
        "opencode": install.opencode_mcp_installed(home),
    }


def _entry_environment(entry: dict | None) -> dict[str, str]:
    found = (entry or {}).get("env") or (entry or {}).get("environment")
    items = found.items() if isinstance(found, dict) else ()
    return {k: v for k, v in items if k.startswith("LOCAL_DELEGATE_") and isinstance(v, str)}


def current_backend(home: Path) -> dict[str, str]:
    """The `LOCAL_DELEGATE_*` variables of the first entry that names a backend of its own: another
    machine or a provider. Empty when the clients use the backend of this machine."""
    for entry in _entries(home).values():
        found = _entry_environment(entry)
        if found.get("LOCAL_DELEGATE_BASE_URL"):
            return found
    return {}


def _desktop_path(home: Path) -> Path:
    opts = install.Options(home=home, components=set(), targets=set(), python_exe="")
    return install.desktop_config_path(opts)


def _desktop_configured(home: Path) -> bool:
    servers = install._read_json(_desktop_path(home)).get("mcpServers")
    return isinstance(servers, dict) and desktop_config.ENTRY_KEY in servers


def _service_registered(home: Path) -> bool:
    from . import service, update

    if install.is_simulated_home(home):
        return False
    return service._installed(update._default_runner, sys.platform, service.names(), home)


def detect(home: Path | None = None) -> dict:
    """What there is: clients, backends, service, and the choices that change the least."""
    from . import daemon_client

    home = home or Path.home()
    machine = setup.detection_json(setup.detect())
    entries = _entries(home)
    present = install.present_targets(home)
    clients = [
        {"id": client, "present": client in present, "configured": entry is not None}
        for client, entry in entries.items()
    ]
    if sys.platform in install.DESKTOP_PLATFORMS:
        clients.append(
            {
                "id": DESKTOP,
                "present": _desktop_path(home).parent.is_dir(),
                "configured": _desktop_configured(home),
            }
        )
    own = current_backend(home)
    host = config.reachable_host(config.WEB_HOST)
    daemon = None if own else daemon_client.query_backend(host, config.WEB_PORT)
    port = str(setup._backend_port(config.BASE_URL))
    url = own.get("LOCAL_DELEGATE_BASE_URL") or (daemon or {}).get("base_url") or config.BASE_URL
    name = urlsplit(url).hostname or ""
    suggested = Choices(
        clients=tuple(str(client["id"]) for client in clients if client["present"]),
        service=not own,
    )
    return {
        "schema": SCHEMA,
        "version": get_version(),
        "machine": machine,
        "clients": clients,
        "backend": {
            "url": config.display_url(url),
            #: Another machine or a provider, whether an entry or the service says so.
            "remote": bool(name) and not config.listens_on_loopback(name),
            #: The entries name it: another machine or a provider.
            "elsewhere": bool(own),
            "answers": None
            if own
            else bool(daemon["available"])
            if daemon
            else machine["ports"].get(port, False),
        },
        "service": {
            "registered": _service_registered(home),
            "running": daemon_client.query_daemon(host, config.WEB_PORT) is not None,
        },
        "providers": list(providers.PROVIDER_NAMES),
        "suggested": suggested.to_json(),
    }


# --- plan -----------------------------------------------------------------------------------------
def _watched(home: Path) -> dict[str, bytes]:
    """What the steps start from: the configuration files they may write. Of `.claude.json`, which
    Claude Code rewrites all the time with the state of its sessions, only our entry."""
    claude, codex = home / ".claude", home / ".codex"
    paths = [
        claude / "settings.json",
        claude / "CLAUDE.md",
        codex / "config.toml",
        codex / "hooks.json",
        codex / "AGENTS.md",
        install.opencode_dir(home) / "AGENTS.md",
        *install.opencode_config_paths(home),
        _desktop_path(home),
    ]
    found = {}
    for path in paths:
        try:
            found[str(path)] = path.read_bytes()
        except OSError:
            found[str(path)] = b"\0missing"
    entry = _entries(home)["claude"]
    found[str(home / ".claude.json")] = json.dumps(entry, sort_keys=True).encode()
    return found


def _fingerprint(home: Path, choices: Choices, steps: list[Step]) -> str:
    shown = [step.to_json(number) for number, step in enumerate(steps, 1)]
    parts = [json.dumps([get_version(), str(home), choices.to_json(), shown], sort_keys=True)]
    for path, data in _watched(home).items():
        parts.append(f"{path}\0{hashlib.sha256(data).hexdigest()}")
    return hashlib.sha256("\n".join(parts).encode("utf-8", "surrogatepass")).hexdigest()


def _profile(choices: Choices) -> providers.Profile:
    try:
        return providers.resolve(choices.provider or "", choices.url, {})
    except providers.ProviderError as exc:
        raise EngineError("bad_provider", t(exc.key, **exc.values)) from None


def _needs_key(choices: Choices) -> bool:
    """Whether `apply` needs a key: the system store has none for that backend, or a new one is
    named in the choices."""
    from . import keychain

    if choices.backend == "remote":
        return True
    if choices.backend != "provider":
        return False
    profile = _profile(choices)
    missing = bool(profile.needs_key) and not keychain.bound_key(profile.base_url)
    return missing or bool(choices.key_env)


def _checked(code: int, step: str) -> None:
    if code:
        raise setup.SetupError(t("setup.error.step_failed", step=step))


def _models_step(choices: Choices, notes: list[str]) -> Step:
    profiles = setup.load_profiles()
    hw = setup.hardware.detect()
    tier = choices.tier or setup.recommend(hw, profiles).tier
    if tier is None or str(tier) not in profiles["tiers"]:
        raise EngineError("no_tier", t("setup.local.not_possible"))
    directory = Path(config.LOG_DIR) / "setup"
    notes.append(t("setup.engine.note.download"))

    def _run() -> None:
        # Its children write to the real output, which here belongs to the events.
        opts = setup.LocalOptions(
            directory=directory, tier=tier, hw=hw, only_models=True, runner=setup.quiet_runner
        )
        _checked(setup.run_local(opts), "models")

    return Step("models", str(directory), t("setup.engine.step.models", tier=tier), _run)


def _backend(
    home: Path, choices: Choices, key: str | None, steps: list[Step], notes: list[str]
) -> dict[str, Any]:
    """The options of `install` that name the backend, with the steps it needs before."""
    if choices.backend == "local":
        steps.append(_models_step(choices, notes))
        return {}
    if choices.backend == "keep":
        own = current_backend(home)
        secret = sorted(k for k, v in own.items() if install.is_literal_credential(k, v))
        if secret:
            # Neither copied to other files nor lost: moving it to the store is the way out.
            names = ", ".join(secret)
            raise EngineError("secret_in_entry", t("setup.engine.error.secret", names=names))
        special = ("LOCAL_DELEGATE_BASE_URL", "LOCAL_DELEGATE_AUTOSTART", "LOCAL_DELEGATE_API_KEY")
        return {
            "base_url": own.get(special[0]),
            "api_key_env": special[2] in own,
            "extra_env": {name: value for name, value in own.items() if name not in special},
        }
    if choices.backend == "remote":
        try:
            base = setup.normalize_join_url(choices.url or "")
        except setup.SetupError as exc:
            raise EngineError("bad_url", str(exc)) from None
        pairing = setup.JoinOptions(url=base, ask=lambda _prompt: key or "")
        detail = t("setup.join.plan_check", url=base)
        steps.append(Step("pair", base, detail, lambda: setup.pair(pairing)))
        return {"base_url": base, "extra_env": {"LOCAL_DELEGATE_BACKEND_KIND": "llama-swap"}}
    profile = _profile(choices)
    notes.append(t(f"install.provider.privacy.{profile.privacy}", url=profile.base_url))
    return {
        "base_url": profile.base_url,
        "extra_env": providers.client_env(profile),
        "provider_key": (key or _KEY_TO_COME) if _needs_key(choices) else None,
    }


def _codex_by_hand(home: Path) -> bool:
    text = install._read_text(home / ".codex" / "config.toml")
    return bool(install._CODEX_SECTION_RE.search(text)) and install.TOML_BEGIN not in text


def _service_steps(home: Path) -> list[Step]:
    from . import service, update

    steps = []
    if not _service_registered(home):
        steps.append(
            Step(
                "service",
                service.names().task,
                t("setup.engine.step.service"),
                lambda: _checked(service.install(), "service"),
            )
        )
    url = config.http_base(config.reachable_host(config.WEB_HOST), config.WEB_PORT)
    restart = update.Options(home=home)
    steps.append(
        Step(
            "daemon",
            url,
            t("setup.engine.step.daemon"),
            lambda: _checked(update.restart_daemon(restart), "daemon"),
        )
    )
    return steps


def _build(home: Path, choices: Choices, key: str | None = None) -> tuple[list[Step], list[str]]:
    steps: list[Step] = []
    notes: list[str] = []
    if not (choices.clients or choices.service or choices.backend == "local"):
        raise EngineError("nothing", t("setup.engine.error.nothing"))
    backend = _backend(home, choices, key, steps, notes)
    with_service = choices.service
    if with_service and backend.get("base_url"):
        # The daemon has a configuration of its own: it would not use the backend of the entries.
        with_service = False
        notes.append(t("setup.engine.note.service_other_backend"))
    desktop = DESKTOP in choices.clients
    if desktop and not with_service:
        desktop = False
        notes.append(t("setup.engine.note.desktop_needs_service"))
    targets = {client for client in choices.clients if client != DESKTOP}
    by_hand = "codex" in targets and _codex_by_hand(home) and not choices.replace_codex
    if by_hand:
        notes.append(t("setup.engine.note.codex_by_hand"))
    simulated = install.is_simulated_home(home)
    if targets or desktop:
        opts = install.Options(
            home=home,
            components=set(COMPONENTS) if targets else set(),
            targets=targets,
            python_exe=install.default_python(),
            mcp_mode="http" if with_service else "stdio",
            use_cli=not simulated,
            skip_codex_mcp=by_hand,
            desktop=desktop,
            **backend,
        )
        steps += [
            Step(
                action.kind,
                str(action.target),
                action.detail,
                action.run if callable(action.run) else (lambda: None),
                writes=action.literal,
                needs=None if action.needs is None else str(action.needs),
            )
            for action in install.plan_install(opts)
        ]
    if with_service and simulated:
        notes.append(t("cli.install.simulated_home"))
    elif with_service:
        steps += _service_steps(home)
    return steps, notes


def plan(choices: Choices, home: Path | None = None) -> dict:
    """The steps for ``choices``, without doing any."""
    home = home or Path.home()
    steps, notes = _build(home, choices)
    return {
        "schema": SCHEMA,
        "choices": choices.to_json(),
        "fingerprint": _fingerprint(home, choices, steps),
        "steps": [step.to_json(number) for number, step in enumerate(steps, 1)],
        "notes": notes,
        "needs_key": _needs_key(choices),
    }


# --- apply ----------------------------------------------------------------------------------------
def _key(choices: Choices, key: str | None) -> str | None:
    if key or not _needs_key(choices):
        return key
    if choices.key_env:
        value = os.environ.get(choices.key_env, "").strip()
        if value:
            return value
        raise EngineError("no_key", t("setup.join.error.key_env", name=choices.key_env))
    raise EngineError("no_key", t("setup.engine.error.no_key"))


def apply(
    approved: object,
    emit: Emit,
    home: Path | None = None,
    *,
    key: str | None = None,
    log: TextIO | None = None,
) -> bool:
    """Runs an approved plan; ``True`` when all of it was done. What the steps print goes to ``log``."""
    home = home or Path.home()
    if not isinstance(approved, dict) or approved.get("schema") != SCHEMA:
        raise EngineError("bad_plan", t("setup.engine.error.bad_plan"))
    choices = Choices.from_json(approved.get("choices"))
    steps, _notes = _build(home, choices)
    if _fingerprint(home, choices, steps) != approved.get("fingerprint"):
        raise EngineError("changed", t("setup.engine.error.changed"))
    key = _key(choices, key)
    if key:
        # The same steps, now with the key inside: it is neither in the plan nor in its fingerprint.
        steps, _notes = _build(home, choices, key)
    failed: set[str] = set()
    failures = 0
    stopped = False
    with open(os.devnull, "w", encoding="utf-8") as nowhere:
        for number, step in enumerate(steps, 1):
            event = {"id": number, "kind": step.kind, "target": step.target}
            if stopped or step.needs in failed:
                failures += 1
                emit({"event": "skipped", **event})
                continue
            emit({"event": "started", **event, "detail": step.detail})
            try:
                with redirect_stdout(log or nowhere):
                    result = step.run()
            except Exception as exc:  # one failed step does not hide what happened to the others
                failures += 1
                failed.add(step.target)
                stopped = step.kind in _ESSENTIAL
                emit({"event": "failed", **event, "detail": str(exc)})
                continue
            emit({"event": "done", **event, "detail": str(result) if result else ""})
    if not failures:
        _stamp(home)
    emit({"event": "finished", "ok": not failures, "failures": failures})
    return not failures


def _stamp(home: Path) -> None:
    from . import install_state

    try:
        install_state.refresh_stamp(home, get_version(), None)
    except OSError:
        return  # only a note, like after `install`


# --- verify ---------------------------------------------------------------------------------------
def verify(home: Path | None = None) -> dict:
    """The diagnosis of `doctor` as data."""
    from . import checks

    results = checks.run_all(checks.Context(home=home or Path.home()))
    shown = [
        {
            "id": check.id,
            "group": check.group,
            "status": result.status,
            "detail": result.detail,
            "fix": result.fix_hint or "",
        }
        for check, result in results
    ]
    wrong = any(item["status"] in (checks.WARN, checks.MISSING) for item in shown)
    return {"schema": SCHEMA, "ok": not wrong, "checks": shown}


# --- The command ----------------------------------------------------------------------------------
VERBS = ("detect", "plan", "apply", "verify")
EXIT_CHANGED = 3


def run(verb: str, source: TextIO, sink: TextIO, log: TextIO) -> int:
    """`setup --engine <verb>`: JSON in by ``source`` (`plan` the choices, `apply` the plan) and out
    by ``sink``, one object per line. Whatever is not JSON goes to ``log``."""

    def emit(data: dict) -> None:
        sink.write(json.dumps(data, ensure_ascii=False) + "\n")
        sink.flush()

    def read() -> object:
        try:
            return json.load(source)
        except ValueError:
            raise EngineError("bad_json", t("setup.engine.error.not_json")) from None

    try:
        with redirect_stdout(log):
            if verb == "apply":
                return 0 if apply(read(), emit, log=log) else 1
            if verb == "plan":
                answer = plan(Choices.from_json(read()))
            else:
                answer = detect() if verb == "detect" else verify()
        emit(answer)
        return 0
    except EngineError as exc:
        emit({"event": "refused", "code": exc.code, "detail": str(exc)})
        return EXIT_CHANGED if exc.code == "changed" else 2
