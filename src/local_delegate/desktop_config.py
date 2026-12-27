"""La entrada `local-delegate` de `claude_desktop_config.json`: escribirla, quitarla y revisarla.

El chat de Claude Desktop no ve el plugin de Claude Code: carga los MCP de este fichero. La entrada
que escribimos lanza el puente (`local-delegate desktop-bridge`), que lee el token él mismo; por eso
la entrada no lleva token ni `${VAR}` (Desktop no la expande: medido el 2026-10-21).

Reglas, todas de REQ-012:

- Solo se toca la clave `mcpServers.local-delegate`; el resto del fichero queda igual, en orden.
- Antes de cambiar el fichero se hace **una** copia en la misma carpeta, rotada (`MAX_BACKUPS`).
  En Windows hereda la ACL de `%APPDATA%\\Claude`, que ya es solo del usuario; la librería estándar
  no pone ACL y no se añaden dependencias para eso.
- Una entrada que no es la del puente (en esta PC, `mcp-remote` con el token literal, puesta a
  mano) es **ajena**: solo se reemplaza si quien llama lo pide expresamente.
- La revisión dice si hay `${…}` sin expandir o un token literal, **sin** devolver el valor.

Quien decide cuándo escribir es `install --desktop` (otro módulo); este no imprime nada.
"""

from __future__ import annotations

import json
import os
import re
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

from . import i18n

FILE_NAME = "claude_desktop_config.json"
#: Carpeta de datos de las apps en macOS, bajo el HOME (nombre de sistema, no texto para personas).
MACOS_APP_SUPPORT = ("Library", "Application Support")
ENTRY_KEY = "local-delegate"
BRIDGE_SUBCOMMAND = "desktop-bridge"
EXECUTABLE_NAME = "local-delegate"
MAX_BACKUPS = 3
BACKUP_SUFFIX = ".local-delegate.bak"
#: La copia del fichero con la entrada ajena que se reemplazó (puede llevar su token). Nombre
#: fijo: la rotación de `BACKUP_SUFFIX` la movería a `.bak.1`, `.bak.2`… y el aviso que se dio y
#: el estado guardado apuntarían a un fichero que ya no se llama así.
FOREIGN_BACKUP_SUFFIX = ".local-delegate.foreign.bak"

# `Bearer <algo>` donde <algo> no es una referencia `${…}`: un token escrito tal cual.
_LITERAL_BEARER = re.compile(r"Bearer\s+(?!\$\{)\S+", re.IGNORECASE)
_UNEXPANDED = re.compile(r"\$\{([^}]*)\}")
_TOKEN_ENV_NAMES = frozenset({"LOCAL_DELEGATE_WEB_TOKEN", "AUTH_HEADER", "AUTHORIZATION"})


class DesktopConfigError(Exception):
    """El fichero existe pero no se puede usar (no es JSON, no es un objeto…). No se reescribe."""


class ForeignEntryError(DesktopConfigError):
    """Ya hay una entrada `local-delegate` que no es la del puente y no se pidió reemplazarla."""


@dataclass(frozen=True)
class WriteResult:
    changed: bool
    backup: Path | None = None
    replaced_foreign: bool = False


@dataclass(frozen=True)
class EntryReport:
    """Lo que se sabe de la entrada sin exponer su contenido (nunca lleva el token)."""

    present: bool
    is_bridge: bool
    unexpanded_variable: bool
    literal_token: bool


def config_path(
    base_dir: Path | str | None = None,
    *,
    platform: str | None = None,
    home: Path | str | None = None,
) -> Path:
    """La ruta de `claude_desktop_config.json` según el sistema.

    Windows: `%APPDATA%/Claude/…`. macOS: `~/Library/Application Support/Claude/…` (REQ-038).
    `base_dir` es la carpeta que contiene `Claude/` (`%APPDATA%` o `Application Support`) y manda
    sobre todo lo demás; `home` sustituye a `~` en macOS; `platform` es `sys.platform` por defecto.
    En Linux Desktop no existe: se usa la misma forma que en Windows para no inventar otra ruta.
    """
    if base_dir is not None:
        return Path(base_dir) / "Claude" / FILE_NAME
    if (platform or sys.platform) == "darwin":
        root = Path(home) if home is not None else Path.home()
        return root.joinpath(*MACOS_APP_SUPPORT, "Claude", FILE_NAME)
    return Path(os.environ.get("APPDATA", "")) / "Claude" / FILE_NAME


def bridge_argv(executable: Path | str, url: str | None = None) -> list[str]:
    """What starts the bridge; ``url`` only when it is not the one the bridge finds by itself."""
    return [str(executable), BRIDGE_SUBCOMMAND, *(["--url", url] if url else [])]


def bridge_entry(executable: Path | str) -> dict:
    """La entrada del puente: ruta absoluta del ejecutable y el subcomando; sin `env` ni token."""
    command, *args = bridge_argv(executable)
    return {"command": command, "args": args}


def _entry_argv(entry: object) -> list[str]:
    """The command line of an entry: `command` and `args` (Claude, Codex) or one list (opencode)."""
    if not isinstance(entry, dict):
        return []
    command, args = entry.get("command"), entry.get("args") or []
    argv = command if isinstance(command, list) else [command, *args] if type(args) is list else []
    return argv if all(isinstance(part, str) for part in argv) else []


def bridge_command(entry: object) -> str | None:
    """The executable of a bridge entry of any client, or ``None`` when the entry is not one."""
    argv = _entry_argv(entry)
    if argv[1:2] != [BRIDGE_SUBCOMMAND] or (len(argv) != 2 and argv[2:3] != ["--url"]):
        return None
    if len(argv) not in (2, 4):
        return None
    name = argv[0].replace("\\", "/").rsplit("/", 1)[-1].lower()
    return argv[0] if name in (EXECUTABLE_NAME, f"{EXECUTABLE_NAME}.exe") else None


def bridge_url(entry: object) -> str | None:
    """The `--url` of a bridge entry, or ``None`` when it has none."""
    argv = _entry_argv(entry)
    return argv[3] if bridge_command(entry) and len(argv) == 4 else None


def is_bridge_entry(entry: object) -> bool:
    """¿Es una entrada del puente, aunque apunte a otra ruta del ejecutable (versión anterior)?"""
    return bridge_command(entry) is not None


def _load(path: Path) -> dict | None:
    """El objeto del fichero, `None` si no existe. Lanza si existe y no se puede usar."""
    try:
        raw = path.read_bytes()
    except FileNotFoundError:
        return None
    except OSError as exc:
        raise DesktopConfigError(i18n.t("bridge.config.unreadable", path=path, detail=exc)) from exc
    try:
        # `utf-8-sig`: un editor de Windows puede haber dejado BOM, y Desktop lo acepta.
        data = json.loads(raw.decode("utf-8-sig")) if raw.strip() else {}
    except (UnicodeDecodeError, ValueError) as exc:
        raise DesktopConfigError(i18n.t("bridge.config.invalid_json", path=path)) from exc
    if not isinstance(data, dict):
        raise DesktopConfigError(i18n.t("bridge.config.not_object", path=path))
    servers = data.get("mcpServers")
    if servers is not None and not isinstance(servers, dict):
        raise DesktopConfigError(i18n.t("bridge.config.not_object", path=path))
    return data


def _backup_names(path: Path) -> list[Path]:
    """Los nombres de las copias, de la más reciente a la más vieja (existan o no)."""
    first = path.with_name(path.name + BACKUP_SUFFIX)
    return [first] + [first.with_name(f"{first.name}.{n}") for n in range(1, MAX_BACKUPS)]


def backups(path: Path) -> list[Path]:
    """Las copias que existen: primero la de la entrada ajena reemplazada, luego las rotadas."""
    names = [*_foreign_backups(path), *_backup_names(path)]
    return [name for name in names if name.exists()]


def _foreign_backups(path: Path) -> list[Path]:
    """Las copias de entradas ajenas reemplazadas: la primera sin sufijo, las demás con `.1`, `.2`…"""
    first = path.with_name(path.name + FOREIGN_BACKUP_SUFFIX)
    extra = sorted(
        (p for p in path.parent.glob(first.name + ".*") if p.name[len(first.name) + 1 :].isdigit()),
        key=lambda p: int(p.name[len(first.name) + 1 :]),
    )
    return [first, *extra]


def _free_foreign_backup(path: Path) -> Path:
    """Un nombre de copia ajena que no existe: una segunda sustitución no pisa la primera (S-4)."""
    first = path.with_name(path.name + FOREIGN_BACKUP_SUFFIX)
    candidate, n = first, 0
    while candidate.exists():
        n += 1
        candidate = first.with_name(f"{first.name}.{n}")
    return candidate


def _write_private(path: Path, data: bytes, mode: int = 0o600) -> None:
    """Replaces ``path`` in one step. The file is born as 0600 (`mkstemp`) and ``mode`` is set before
    it takes its name: it may hold tokens, ours or of other MCP servers (#827)."""
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=path.name + ".", suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
        if sys.platform != "win32":
            os.chmod(tmp, mode)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            # An antivirus may hold it: raising here would hide the real error.
            pass
        raise


def _backup(path: Path) -> Path:
    """Copia el fichero actual a `<nombre>.local-delegate.bak`, rotando las anteriores."""
    rotated = _backup_names(path)
    first = rotated[0]
    for older, newer in zip(reversed(rotated[1:]), reversed(rotated[:-1]), strict=True):
        if newer.exists():
            newer.replace(older)
    _write_private(first, path.read_bytes())
    return first


def _save(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        mode = path.stat().st_mode & 0o777
    except OSError:
        mode = 0o600
    text = json.dumps(data, indent=2, ensure_ascii=False) + "\n"
    # `os.linesep`, as `write_text` did: the file keeps the line ending of its system.
    _write_private(path, text.replace("\n", os.linesep).encode("utf-8"), mode)


def write_entry(
    path: Path, executable: Path | str, *, replace_foreign: bool = False, owned: bool = False
) -> WriteResult:
    """Deja `mcpServers.local-delegate` apuntando al puente de `executable`.

    `owned`: el estado de `install` dice que la entrada la escribió él, aunque ya no tenga la
    forma del puente. `replace_foreign`: el usuario pidió reemplazar una entrada ajena.
    """
    data = _load(path)
    wanted = bridge_entry(executable)
    if data is None:
        _save(path, {"mcpServers": {ENTRY_KEY: wanted}})
        return WriteResult(changed=True)

    servers = data.get("mcpServers") or {}
    current = servers.get(ENTRY_KEY)
    if current == wanted:
        return WriteResult(changed=False)
    foreign = current is not None and not owned and not is_bridge_entry(current)
    if foreign and not replace_foreign:
        raise ForeignEntryError(i18n.t("bridge.config.foreign_entry", path=path, key=ENTRY_KEY))

    backup = _backup(path)
    if foreign:
        backup = _free_foreign_backup(path)
        _write_private(backup, path.read_bytes())
    servers = dict(servers)
    servers[ENTRY_KEY] = wanted
    data["mcpServers"] = servers
    _save(path, data)
    return WriteResult(changed=True, backup=backup, replaced_foreign=foreign)


def remove_entry(path: Path) -> WriteResult:
    """Quita `mcpServers.local-delegate` (sea cual sea), con copia previa. No toca nada más."""
    data = _load(path) or {}
    servers = data.get("mcpServers") or {}
    if ENTRY_KEY not in servers:
        return WriteResult(changed=False)
    backup = _backup(path)

    data["mcpServers"] = {key: value for key, value in servers.items() if key != ENTRY_KEY}
    _save(path, data)
    return WriteResult(changed=True, backup=backup)


def _strings(value: object):
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for item in value.values():
            yield from _strings(item)
    elif isinstance(value, list):
        for item in value:
            yield from _strings(item)


_SECRET_NAMES = ("_TOKEN", "_KEY", "_SECRET", "_PASSWORD")


def _holds_a_secret(path: Path) -> bool:
    """A literal credential of any server, not only ours: the copy is of the whole file."""
    try:
        servers = _load(path).get("mcpServers")
    except (DesktopConfigError, AttributeError):
        return False
    for entry in servers.values() if isinstance(servers, dict) else ():
        if any(_LITERAL_BEARER.search(text) for text in _strings(entry)):
            return True
        env = entry.get("env") if isinstance(entry, dict) else None
        for name, value in env.items() if isinstance(env, dict) else ():
            if not (isinstance(value, str) and value.strip()) or _UNEXPANDED.search(value):
                continue
            if name.upper().endswith(_SECRET_NAMES):
                return True
    return False


def exposed_backups(path: Path) -> list[Path]:
    """The copies that hold a literal token and that other users of the machine can read (POSIX)."""
    if sys.platform == "win32":
        return []
    found = []
    for copy in backups(path):
        try:
            readable = copy.stat().st_mode & 0o077
        except OSError:
            continue
        if readable and _holds_a_secret(copy):
            found.append(copy)
    return found


def check_entry(path: Path, token: str | None) -> EntryReport:
    """Revisa la entrada sin leer en voz alta nada de ella.

    `token`: el token vigente, si se conoce, para reconocerlo escrito tal cual. Sin él se detecta
    igual un `Bearer <valor>` literal o una variable de token con valor en el bloque `env`.
    """
    try:
        data = _load(path)
    except DesktopConfigError:
        data = None
    entry = ((data or {}).get("mcpServers") or {}).get(ENTRY_KEY)
    if not isinstance(entry, dict):
        return EntryReport(
            present=False, is_bridge=False, unexpanded_variable=False, literal_token=False
        )

    texts = list(_strings(entry))
    env = entry.get("env")
    # A `${VAR}` whose VAR the entry's own `env` gives a value is not unexpanded: `mcp-remote`
    # substitutes it from that env (`--header Authorization:${AUTH_HEADER}` with `AUTH_HEADER` in
    # `env`, its documented form). What Desktop never expands is a variable from nowhere (#511).
    defined = (
        {
            key
            for key, value in env.items()
            if isinstance(value, str) and value.strip() and not _UNEXPANDED.search(value)
        }
        if isinstance(env, dict)
        else set()
    )
    unexpanded = any(
        match.group(1).strip() not in defined
        for text in texts
        for match in _UNEXPANDED.finditer(text)
    )
    literal = bool(token) and any(token in text for text in texts)
    literal = literal or any(_LITERAL_BEARER.search(text) for text in texts)
    if isinstance(env, dict):
        literal = literal or any(
            key.upper() in _TOKEN_ENV_NAMES
            and isinstance(value, str)
            and value.strip()
            and not _UNEXPANDED.search(value)
            for key, value in env.items()
        )
    return EntryReport(
        present=True,
        is_bridge=is_bridge_entry(entry),
        unexpanded_variable=unexpanded,
        literal_token=literal,
    )
