"""install_origin.py — how the running package is installed: editable, `uv tool` or other.

A leaf module on purpose: it imports nothing from this package. It used to live in ``update``,
and ``claude_plugin`` (which the ``doctor`` checks import) reached it through ``update``, which
imports ``checks``: an import cycle (CodeQL ``py/cyclic-import``, PR #400). ``update`` re-exports
everything here, so its callers and the tests that double ``update.install_kind`` keep working.
"""

from __future__ import annotations

import json
import re
import sys
import tomllib
from collections.abc import Callable
from dataclasses import dataclass
from importlib import metadata
from pathlib import Path

PACKAGE = "local-delegate-mcp"

EDITABLE = "editable"  # el código sale de un repo clonado
UV_TOOL = "uv-tool"  # instalado con `uv tool install`
OTHER = "other"  # pip, pipx, conda… no lo sabemos, y no lo adivinamos


# --- Instalación editable (PEP 610) -------------------------------------------
def editable_origin() -> Path | None:
    """Directorio del que se sirve el paquete si la instalación es **editable**, o None.

    Por PEP 610: ``direct_url.json`` con ``dir_info.editable`` verdadero. Importa porque en una
    instalación editable reiniciar el daemon **no cambia la versión** —el código sale del
    repo—, y quien actualiza esperaría lo contrario.
    """
    try:
        distribution = metadata.Distribution.from_name(PACKAGE)
        raw = distribution.read_text("direct_url.json")
    except Exception:  # PackageNotFoundError o metadatos ausentes: no es editable que sepamos
        return None
    if not raw:
        return None
    try:
        data = json.loads(raw)
    except ValueError:
        return None
    if not data.get("dir_info", {}).get("editable"):
        return None
    url = str(data.get("url", ""))
    if url.startswith("file://"):
        from urllib.parse import unquote, urlparse

        path = unquote(urlparse(url).path)
        if sys.platform == "win32" and re.match(r"^/[A-Za-z]:", path):
            path = path[1:]
        return Path(path)
    return Path(url) if url else None


# --- Cómo está instalado esto -------------------------------------------------
def install_kind(editable: Callable[[], Path | None] | None = None) -> str:
    """Cómo está instalado el paquete **que se está ejecutando**.

    El matiz de «que se está ejecutando» es el importante: en una máquina pueden convivir la
    instalación de ``uv tool`` y una editable del repo, y de hecho conviven en la de desarrollo.
    Responder por la que no corre sería el mismo falso diagnóstico que ya costó caro aquí con el
    backend en 401.

    ``uv tool`` deja un ``uv-receipt.toml`` en la raíz del entorno; el ``.venv`` de un repo no lo
    tiene. Se mira ese fichero y no ``uv tool dir``, ni ``UV_TOOL_DIR``, ni una ruta por sistema
    operativo: es una lectura local que responde igual en los tres, sin depender de que ``uv``
    esté en el PATH de este proceso.

    ``editable`` replaces ``editable_origin``: ``update`` passes its own, so a test that doubles
    ``update.editable_origin`` still changes the answer of ``update.install_kind``.
    """
    if (editable or editable_origin)():
        # Gana sobre cualquier otra cosa: es lo que gobierna de dónde sale el código.
        return EDITABLE
    try:
        # `sys.prefix` se lee AQUÍ y no en una constante del módulo: capturado al importar, un
        # test no podría doblarlo y estaría comprobando la máquina en la que corre.
        receipt = Path(sys.prefix) / "uv-receipt.toml"
        text = receipt.read_text(encoding="utf-8", errors="replace")
    except Exception:  # no existe, no se puede leer, sys.prefix raro… nada que afirmar
        return OTHER
    # Basta con que nombre nuestro paquete: parsear el TOML sería precisión que no hace falta
    # para responder «¿este entorno es el nuestro?». `local-delegate-mcp` es distintivo de sobra;
    # con un nombre corto esta comparación por subcadena daría falsos positivos.
    return UV_TOOL if PACKAGE in text else OTHER


# --- Instalación de `uv tool` fijada a una versión (issue #488) ------------------
# Con `uv tool install "local-delegate-mcp==X.Y.Z"` uv guarda la fijación en el receipt, y
# `uv tool upgrade` responde «Nothing to upgrade» con código 0: el consejo de siempre no mueve
# nada. Lo que sí la mueve es `uv tool install <paquete>@latest`, que además quita la fijación.

# Only safe tokens reach a command we print: a receipt is a local file, but the hint is meant to
# be pasted into a shell, so anything odd in it means «not recognized», never «print it as is».
_SAFE_VERSION = re.compile(r"^[0-9][0-9A-Za-z.+!_-]*$")
_SAFE_EXTRA = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
# A shell command, not prose: same treatment as `update.UV_TOOL_UPGRADE`.
UV_TOOL_INSTALL_LATEST = "uv tool install {target}"


@dataclass(frozen=True)
class UvToolPin:
    """An exact pin found in the `uv tool` receipt: the version, the extras installed and the
    packages added to the environment."""

    version: str
    extras: tuple[str, ...] = ()
    #: `--with "…"` arguments that put the added packages back, ready for a command.
    added: tuple[str, ...] = ()
    #: Added packages that no safe command can put back (credentials in the address, a private
    #: index, a shape this does not know): a reinstall would lose them.
    lost: tuple[str, ...] = ()


def _canonical(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


_SAFE_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")
_SAFE_SPECIFIER = re.compile(r"[0-9A-Za-z.,<>=!~*+_ -]*")
#: Goes between double quotes in any shell: no quote, `$`, backtick, `%`, `!` or `;`.
_SAFE_LOCATION = re.compile(r"[A-Za-z0-9/.~\\][A-Za-z0-9 ._~:/\\@+=#&()-]*")
_KNOWN_KEYS = frozenset(
    {"name", "extras", "specifier", "url", "git", "path", "directory", "editable"}
)
#: Options of the receipt that change where packages come from: a command without them could take
#: another package with the same name from PyPI.
_INDEX_OPTIONS = frozenset(
    {"index", "index-url", "extra-index-url", "default-index", "find-links", "no-index"}
)


def _with_argument(entry: dict) -> str | None:
    """`--with "…"` (or `--with-editable`) for a requirement of the receipt, or `None`."""
    name = entry.get("name")
    if not isinstance(name, str) or not _SAFE_NAME.fullmatch(name) or set(entry) - _KNOWN_KEYS:
        return None
    extras = entry.get("extras", [])
    if not isinstance(extras, list) or not all(_SAFE_EXTRA.match(str(e)) for e in extras):
        return None
    named = f"{name}[{','.join(map(str, extras))}]" if extras else name
    sources = [k for k in ("url", "git", "path", "directory", "editable") if k in entry]
    if not sources:
        specifier = str(entry.get("specifier", ""))
        return f'--with "{named}{specifier}"' if _SAFE_SPECIFIER.fullmatch(specifier) else None
    if len(sources) > 1:
        return None
    [source] = sources
    location = str(entry[source])
    if source == "git":
        location, _, query = location.partition("?")
        key, _, reference = query.partition("=")
        if query and key not in {"rev", "tag", "branch"}:
            return None
        location = f"git+{location}" + (f"@{reference}" if reference else "")
    host = location.partition("://")[2].partition("/")[0]
    if not _SAFE_LOCATION.fullmatch(location) or "@" in host:
        return None  # a user or a token in the address is not printed
    if source == "editable":
        return f'--with-editable "{location}"'
    return f'--with "{named} @ {location}"' if source in {"url", "git"} else f'--with "{location}"'


def _added_packages(data: dict, others: list) -> tuple[tuple[str, ...], tuple[str, ...]]:
    """`(arguments that keep the added packages, names no command can keep)`."""
    options = data["tool"].get("options")
    private = isinstance(options, dict) and bool(_INDEX_OPTIONS & set(options))
    kept, lost = [], []
    for entry in others:
        argument = _with_argument(entry) if isinstance(entry, dict) else None
        if argument is None or private:
            name = entry.get("name") if isinstance(entry, dict) else None
            safe = isinstance(name, str) and _SAFE_NAME.fullmatch(name)
            lost.append(str(name) if safe else "?")
        else:
            kept.append(argument)
    return tuple(kept), tuple(lost)


def uv_tool_pin() -> UvToolPin | None:
    """The exact version the `uv tool` install is pinned to, or None.

    None also covers every case where the receipt is missing, unreadable or has a shape this
    does not recognize: then the usual advice (`uv tool upgrade`) stays. Never raises.
    """
    try:
        receipt = Path(sys.prefix) / "uv-receipt.toml"
        data = tomllib.loads(receipt.read_text(encoding="utf-8"))
        requirements = data["tool"]["requirements"]
        ours = [
            entry
            for entry in requirements
            if isinstance(entry, dict) and _canonical(str(entry.get("name", ""))) == PACKAGE
        ]
        if len(ours) != 1:
            return None
        spec = ours[0].get("specifier")
        if not isinstance(spec, str):
            return None
        spec = spec.strip()
        if "," in spec:
            return None
        if spec.startswith("==="):
            version = spec[3:].strip()
        elif spec.startswith("=="):
            version = spec[2:].strip()
        else:
            return None  # `>=`, `~=`, `<`…: a range that `uv tool upgrade` can still move
        if not _SAFE_VERSION.match(version):  # also rejects `==0.45.*`
            return None
        raw_extras = ours[0].get("extras", [])
        if not isinstance(raw_extras, list):
            return None
        extras = tuple(str(extra) for extra in raw_extras)
        if not all(_SAFE_EXTRA.match(extra) for extra in extras):
            return None
        added, lost = _added_packages(data, [e for e in requirements if e is not ours[0]])
        return UvToolPin(version, extras, added, lost)
    except Exception:  # sin receipt, TOML roto, claves ausentes, tipos raros: nada que afirmar
        return None


def uv_tool_reinstall_command(pin: UvToolPin) -> str:
    """`uv tool install <paquete>[extras]@latest`: the command that moves a pinned install.

    The extras go in: dropping `[llamaswap]` would reinstall without the backend it was installed
    with. Quoted only when there are extras, because the brackets are a glob in zsh. The packages
    added to the environment go in too: without its extension a policy would not be evaluated.
    """
    target = f"{PACKAGE}@latest"
    if pin.extras:
        target = f'"{PACKAGE}[{",".join(pin.extras)}]@latest"'
    return UV_TOOL_INSTALL_LATEST.format(target=" ".join([target, *pin.added]))
