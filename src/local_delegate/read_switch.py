"""Capa «activo» del hook de lectura: el fichero de estado `LOG_DIR/read-hook.json` (REQ-004).

El interruptor tiene dos capas, y este módulo solo es dueño de la primera:

- **Activo** (registrar y avisar): este fichero, **o** `LD_HOOK_READ_ENABLED`, **o** el argumento
  `--enabled` con el que la entrega por settings registra el script. En la entrega por plugin las
  entradas de `hooks.json` van siempre declaradas, así que el fichero sustituye a `--enabled`.
- **Bloquea**: sin cambios y fuera de aquí (`hook_common.block_state`):
  `~/.claude/local-delegate-block-off` > `LD_HOOK_READ_BLOCK`. Sus valores van a la telemetría de la
  ventana P-4 y no pueden moverse.

Contrato del fichero, que también escribe la orquestación de la entrega **sin importar este
módulo**: `{"active": true|false, "since": "<ISO 8601>"}`. Cualquier otra forma cuenta como apagado.

Es stdlib pura y barata a propósito: con la capa apagada, el hook de lectura sale después de
importar solo esto (ni `config`, que trae `platformdirs`, ni `hook_common`, que trae `urllib`). Por
eso resuelve `LOG_DIR` igual que `hook_common.log_dir` en vez de importarlo; un test ata los dos.
"""

from __future__ import annotations

import errno
import json
import os
import sys
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator, Mapping
    from typing import Any

#: Nombre del fichero de estado dentro de `LOG_DIR`.
FILE_NAME = "read-hook.json"

#: REQ-027: el interruptor GENERAL de la delegación. Si existe, la delegación está apagada en todos
#: los clientes: hooks, mod y servidor lo leen (`switch.py` lo escribe con `local-delegate on|off`).
#: Lo que diga dentro es informativo; manda que exista. Vive en la carpeta de datos POR DEFECTO
#: (`data_dir`), nunca en la de `LOCAL_DELEGATE_LOG_DIR` (T92, H1): ver `delegation_off_path`. Va
#: aquí porque este módulo es el lector barato del paquete; `hook_common` y el mod llevan su
#: espejo, atado por `tests/test_switch.py`.
DELEGATION_OFF_FILE = "delegation-off.json"

#: El argumento con el que la entrega por settings enciende el script.
ENABLED_FLAG = "--enabled"

_TRUTHY = frozenset({"1", "true", "yes", "on"})


def home(environ=None) -> Path:
    """La carpeta personal según `environ` (la variable que mira `Path.home()` en cada sistema).

    El daemon clasifica con el entorno que manda el mod, no con el suyo; sin la variable en ese
    entorno, la de este proceso (el mismo usuario)."""
    env = os.environ if environ is None else environ
    value = str(env.get("USERPROFILE" if os.name == "nt" else "HOME") or "").strip()
    return Path(value) if value else Path.home()


def log_dir(environ=None) -> Path:
    """`LOG_DIR` como lo resuelven `config.py` y `hook_common.log_dir`, según `environ`."""
    env = os.environ if environ is None else environ
    target = str(env.get("LOCAL_DELEGATE_LOG_DIR") or "").strip()
    if target:
        return Path(target)
    return data_dir(env)


def data_dir(environ=None) -> Path:
    """La carpeta de datos por defecto (la de `platformdirs`), SIN mirar `LOCAL_DELEGATE_LOG_DIR`."""
    env = os.environ if environ is None else environ
    # Segmentos de ruta de `platformdirs`, no texto: van en variables y no en el `return`.
    if sys.platform == "win32":
        base = Path(env.get("LOCALAPPDATA") or home(env) / "AppData" / "Local")
    elif sys.platform == "darwin":
        base = home(env) / "Library" / "Application Support"
    else:
        xdg = str(env.get("XDG_DATA_HOME") or "").strip()
        base = Path(xdg) if xdg else home(env) / ".local" / "share"
    return base / "local-delegate"


# --- Where a path is with respect to the data folders ---------------------------------------------
#
# Folders are compared as what they are on disk (`os.path.samestat`) and not as text: the same
# folder has many spellings (`\\?\C:\…`, `\\localhost\C$\…`, a name with another case where the file
# system ignores it, a link) and a comparison of text lets all of them through.
#
# Every question is asked of the path as written and of the one it really is, and one «yes» is
# enough: a link inside the folder hides what it leads to from the first, and a link outside it
# hides the way from the second.

_LONG_PATH = 240
_MAX_LINKS = 64
_DEEP = 64

#: What was already looked at on the disk, while `one_look` is open.
_looked: ContextVar[dict[tuple[str, str], Any] | None] = ContextVar("looked", default=None)


@contextmanager
def one_look() -> Iterator[None]:
    """Inside it, each folder is looked at once: for the many questions of a single call."""
    token = _looked.set({})
    try:
        yield
    finally:
        _looked.reset(token)


def _once(what: str, look: Callable[[str], Any], name: str) -> Any:
    seen = _looked.get()
    if seen is None:
        return look(name)
    if (what, name) not in seen:
        seen[what, name] = look(name)
    return seen[what, name]


def _look(name: str) -> os.stat_result | None:
    long = os.name == "nt" and len(name) >= _LONG_PATH and not name.startswith("\\\\")
    try:
        return os.stat("\\\\?\\" + name if long else name)
    except (OSError, ValueError):
        return None


def _stat(name: str) -> os.stat_result | None:
    """`os.stat` of `name`, or `None` if it is not there or cannot be looked at."""
    return _once("stat", _look, name)


def _real(name: str) -> str:
    return _once("real", os.path.realpath, name)


def _data_folders(environ=None) -> list[str]:
    return list(dict.fromkeys(str(folder) for folder in (log_dir(environ), data_dir(environ))))


def _names(path: str | os.PathLike[str]) -> list[str]:
    """`path` as written and as it really is."""
    raw = os.path.abspath(os.fspath(path))
    if raw.count(os.sep) > _DEEP:  # only what is there, and one name more, may be one of ours
        there = reaches(raw)
        rest = raw[len(there) :].strip(os.sep).split(os.sep)
        raw = os.path.join(there, *rest[:_DEEP])
    return list(dict.fromkeys((raw, _real(raw))))


def reaches(path: str) -> str:
    """The deepest folder of `path` that is there, for a path with so many that going through them
    all would take seconds. What cannot be looked at counts as there."""
    if path.count(os.sep) <= _DEEP:
        return path
    drive, rest = os.path.splitdrive(path)
    found = drive + os.sep
    for part in filter(None, rest.split(os.sep)):
        below = os.path.join(found, part)
        try:
            os.lstat(below)
        except ValueError:
            return found
        except OSError as exc:
            if exc.errno in {errno.ENOENT, errno.ENOTDIR, errno.EINVAL, errno.ENAMETOOLONG}:
                return found
        found = below
    return found


def _upwards(name: str) -> Iterator[str]:
    """`name` and every folder above it."""
    while True:
        yield name
        parent = os.path.dirname(name)
        if parent == name:
            return
        name = parent


def ways_from_data_folder(path: str | os.PathLike[str], environ=None) -> list[list[str]]:
    """The names from each data folder of local-delegate down to `path`, by every way that there is:
    as written and as it really is. `[]` is the folder itself, and no way at all means that `path`
    is not in one."""
    folders = _data_folders(environ)
    known = [found for found in map(_stat, folders) if found is not None]
    names = _names(path)
    ways: list[list[str]] = []
    for name in names:
        below: list[str] = []
        for current in _upwards(name):
            found = _stat(current) if known else None
            if found is not None and any(os.path.samestat(found, other) for other in known):
                ways.append(below[::-1])
            below.append(os.path.basename(current))
    # By its text too: a data folder that is not there yet, or that cannot be looked at.
    for name in names:
        text = os.path.normcase(name)
        for folder in folders:
            for way in _names(folder):
                base = os.path.normcase(way).rstrip(os.sep)
                if text == base:
                    ways.append([])
                elif text.startswith(base + os.sep):
                    ways.append([part for part in name[len(base) :].split(os.sep) if part])
    return [list(way) for way in dict.fromkeys(map(tuple, ways))]


def below_data_folder(path: str | os.PathLike[str], environ=None) -> list[str] | None:
    """The first of `ways_from_data_folder`, or `None` if `path` is not in a data folder. To
    protect something, look at them all."""
    ways = ways_from_data_folder(path, environ)
    return ways[0] if ways else None


def is_data_folder(path: str | os.PathLike[str], environ=None) -> bool:
    """Is `path` a data folder of local-delegate itself?"""
    return [] in ways_from_data_folder(path, environ)


def on_the_way(folder: str) -> list[str]:
    """Every folder that has to be where it is for `folder` to be reached: those above it as
    written, and those above whatever the links among them lead to."""
    found: dict[str, None] = {}
    waiting = [os.path.abspath(folder), _real(folder)]
    links = 0
    while waiting:
        for current in _upwards(waiting.pop()):
            if current in found:
                break
            found[current] = None
            try:
                target = os.readlink(current)
            except (OSError, ValueError):
                continue  # not a link
            target = target.removeprefix("\\\\?\\")  # as Windows gives the target of a junction
            links += 1
            if links <= _MAX_LINKS:
                waiting.append(os.path.abspath(os.path.join(os.path.dirname(current), target)))
    return list(found)


def holds_data_folder(path: str | os.PathLike[str], environ=None) -> bool:
    """Is `path` a data folder of local-delegate or a folder above one? Moving or deleting it
    takes away everything that is kept there."""
    names = _names(path)
    texts = {os.path.normcase(name).rstrip(os.sep) for name in names}
    found = [stat for stat in map(_stat, names) if stat is not None]
    for folder in _data_folders(environ):
        for current in _once("way", on_the_way, folder):
            if os.path.normcase(current).rstrip(os.sep) in texts:
                return True
            other = _stat(current) if found else None
            if other is not None and any(os.path.samestat(stat, other) for stat in found):
                return True
    return False


def path(environ=None) -> Path:
    """Dónde vive el fichero de estado."""
    return log_dir(environ) / FILE_NAME


def delegation_off_path(environ=None) -> Path:
    """Dónde vive el interruptor general de la delegación (REQ-027): la ruta CANÓNICA.

    T92, H1: va en la carpeta de datos por defecto y no en `LOG_DIR`, porque `LOG_DIR` sigue a
    `LOCAL_DELEGATE_LOG_DIR` y esa variable puede valer distinto en cada proceso (la puesta en la
    entrada MCP del daemon y no en la terminal): `off` escribiría donde el servidor no mira y
    `doctor` diría «apagado» mientras el servidor delega. La carpeta por defecto sale solo de las
    variables del sistema del usuario (`LOCALAPPDATA`, la carpeta personal, `XDG_DATA_HOME`), que
    valen igual en la CLI, el daemon, los hooks y el mod del mismo usuario. Se descartó escribir en
    todas las rutas conocidas: un `on` desde otro entorno dejaría una copia vieja que nadie ve."""
    return data_dir(environ) / DELEGATION_OFF_FILE


def delegation_off(environ=None) -> bool:
    """¿Está apagada la delegación entera? Basta con que el fichero exista."""
    try:
        return delegation_off_path(environ).exists()
    except OSError:
        return False


def _load(environ=None) -> dict | None:
    try:
        data = json.loads(path(environ).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def active(environ=None) -> bool:
    """¿Dice el fichero que el hook de lectura está activo? Ante cualquier duda, no."""
    data = _load(environ)
    return data is not None and data.get("active") is True


def write(active: bool) -> Path:  # firma fijada por el contrato del plan
    """Escribe el estado, de forma atómica. `since` solo se mueve cuando el valor cambia."""
    from datetime import UTC, datetime

    previous = _load()
    if previous is not None and previous.get("active") is active and previous.get("since"):
        since = str(previous["since"])
    else:
        since = datetime.now(UTC).isoformat()
    target = path()
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_name(f".{FILE_NAME}.{os.getpid()}.tmp")
    temporary.write_text(json.dumps({"active": bool(active), "since": since}), encoding="utf-8")
    os.replace(temporary, target)
    return target


def enabled(
    argv: list[str] | tuple[str, ...] = (), environ: Mapping[str, str] | None = None
) -> bool:
    """La capa «activo» entera: el fichero, la variable o el argumento de settings.

    El interruptor general (REQ-027) gana a las tres: con la delegación apagada, el hook de lectura
    no está activo aunque lo encienda la variable o el argumento."""
    env = os.environ if environ is None else environ
    if delegation_off(env):
        return False
    if ENABLED_FLAG in argv:
        return True
    if str(env.get("LD_HOOK_READ_ENABLED", "")).strip().lower() in _TRUTHY:
        return True
    return active(env)
