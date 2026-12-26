"""What the read classifier and the policy gate both know of a command: the names of the tools, the
families of the verbs, the options that take a value and how a word becomes a path.

Apart from both, so that neither has to load the other: the gate runs in every call of the client,
with or without policies, and pays for each import (`test_policy_gate.py` has its budget).

Sin dependencias (stdlib únicamente): corre dentro de los hooks de la entrega por settings.
"""

from __future__ import annotations

import os
import re
from itertools import dropwhile


class _Lazy:
    """A regular expression that is compiled the first time it is used, with the methods of one."""

    def __init__(self, pattern: str, flags: int) -> None:
        self._source = pattern, flags

    def __getattr__(self, name: str):
        # Only asked for what the instance does not have yet: once for each method.
        found = getattr(re.compile(*self._source), name)
        setattr(self, name, found)
        return found


def lazy_pattern(pattern: str, flags: int = 0) -> re.Pattern[str]:
    """`re.compile` for a module that every call loads and few use whole: compiling all the
    expressions of the gate costs a third of its time."""
    return _Lazy(pattern, flags)  # ty: ignore[invalid-return-type]


#: Tools sin shell que leen ficheros (y las de shell, que pueden hacerlo).
READ_TOOLS = ("Read", "Grep")
SHELL_TOOLS = ("Bash", "Monitor", "PowerShell")
#: Tools que escriben un fichero (la guarda de REQ-022 las mira).
WRITE_TOOLS = ("Edit", "MultiEdit", "NotebookEdit", "Write")
#: Prefijo de las tools de otros MCP. En `--list-tools` va como `mcp__*`.
MCP_PREFIX = "mcp__"
#: Nuestro propio MCP: `local_summarize(path=…)` no es una lectura al contexto.
OWN_MCP_SERVERS = frozenset({"local-delegate", "local_delegate"})

#: Familia de cada verbo de shell que lee un fichero.
_FAMILY = {
    **dict.fromkeys(("cat", "type", "get-content", "gc", "more", "less", "bat", "tac"), "cat"),
    **dict.fromkeys(("head", "tail"), "head_tail"),
    "sed": "sed",
    **dict.fromkeys(("awk", "gawk"), "awk"),
    **dict.fromkeys(
        ("grep", "egrep", "fgrep", "rg", "ag", "findstr", "select-string", "sls"), "grep"
    ),
    **dict.fromkeys(("python", "python3", "py", "pythonw"), "python"),
    **dict.fromkeys(("nl", "xxd", "od", "strings", "jq", "yq", "hexdump"), "other"),
}
#: Verbos que solo leen en PowerShell (en Bash, `type` dice qué es un comando).
_POWERSHELL_ONLY = frozenset({"type", "gc", "sc", "ac"})
#: Opciones que llevan valor, por familia (para no tomar el valor por el fichero).
_VALUE_FLAGS = {
    "head_tail": {"-n", "-c"},
    "sed": {"-e", "-f"},
    "awk": {"-f", "-v", "-F"},
    "grep": {"-e", "-f", "-A", "-B", "-C", "-m", "--max-count", "-g", "-t", "--type"},
    "other": set(),
    "cat": {
        "-totalcount",
        "-head",
        "-first",
        "-tail",
        "-last",
        "-skip",
        "-encoding",
        "-readcount",
        "-delimiter",
        "-path",
        "-literalpath",
    },
}
#: Verbos que escriben un fichero, por cómo se saca el destino.
_WRITE_COPY = frozenset({"cp", "mv", "copy-item", "move-item", "cpi", "mi", "copy", "move"})
_WRITE_CONTENT = frozenset({"set-content", "add-content", "out-file", "sc", "ac"})
#: Destinos de una redirección que no son un fichero.
_NULL_TARGETS = frozenset({"/dev/null", "$null", "nul", "null", "&1", "&2"})
_ASSIGNMENT = lazy_pattern(r"^[A-Za-z_][A-Za-z0-9_]*=")
_GIT_BASH_DRIVE = lazy_pattern(r"^/([a-zA-Z])/(.*)$")
_ABSOLUTE = lazy_pattern(r"^([A-Za-z]:[\\/]|[\\/]|~)")
#: Nombres de tools de otros MCP que leen (por la parte tras el servidor).
_MCP_READ = lazy_pattern(
    r"(^|_)(read|get_file|file_contents|get_note|convert_to_markdown|get_page|fetch_file|cat)"
)
#: Caracteres que impiden saber a qué fichero apunta una ruta (comodines, variables, código).
_UNRESOLVABLE = "*?$`<>|\n"


def _expand_home(path: str, environ) -> str:
    """`os.path.expanduser` con la carpeta personal de `environ` (la del cliente, en el daemon).

    Solo `~` y `~/…`; `~usuario` queda para `os.path.expanduser`, que no mira variables para eso.
    Sin `environ`, `os.path.expanduser` tal cual (el CLI, con el entorno del cliente)."""
    if environ is None or not path.startswith("~"):
        return os.path.expanduser(path)
    if path != "~" and path[1] not in ("/\\" if os.name == "nt" else "/"):
        return os.path.expanduser(path)
    home = str(environ.get("USERPROFILE" if os.name == "nt" else "HOME") or "").strip()
    if not home:
        return os.path.expanduser(path)
    return home + path[1:]


def resolve(
    path: str | None, cwd: str | None, environ=None, *, normalize: bool = True
) -> str | None:
    """La ruta absoluta en disco de un operando (con `~`, `/d/…` de Git Bash y el `cwd` de la
    llamada), o `None` si no se puede saber a qué fichero apunta."""
    if not path or any(c in path for c in _UNRESOLVABLE):
        return None
    path = _expand_home(path, environ)
    m = _GIT_BASH_DRIVE.match(path.replace("\\", "/"))
    if m and os.name == "nt":
        path = f"{m.group(1).upper()}:/{m.group(2)}"
    if not os.path.isabs(path):
        if not cwd:
            return None
        path = os.path.join(cwd, path)
    return os.path.normpath(path) if normalize else path


_SHELLS = frozenset({"bash", "sh", "zsh", "dash"})


def wrapped_words(verb: str, args: list[str]) -> list[str]:
    """The words of the command that ``cmd /c``, ``bash -c`` or ``powershell -Command`` runs.
    ``-EncodedCommand`` (base64) is not looked into."""
    lowered = [a.lower() for a in args]
    rest: list[str] = []
    if verb == "cmd":
        index = next((i for i, a in enumerate(lowered) if a in {"/c", "/k"}), None)
        rest = args[index + 1 :] if index is not None else []
    elif verb in _SHELLS:
        index = next(
            (
                i
                for i, a in enumerate(lowered)
                if a.startswith("-") and not a.startswith("--") and "c" in a[1:]
            ),
            None,
        )
        # The options of the shell may go on behind its `-c`: `bash -c -e -- 'cat a'`.
        after = args[index + 1 :] if index is not None else []
        rest = list(dropwhile(lambda a: a[:1] == "-", after))[:1]
    elif verb in {"powershell", "pwsh"}:
        index = next(
            (i for i, a in enumerate(lowered) if len(a) >= 2 and "-command".startswith(a)),
            None,
        )
        rest = args[index + 1 :] if index is not None else []
    return rest


def mcp_reader(tool: str) -> bool:
    """Is `tool` the one of another MCP server whose name says that it reads a file?"""
    parts = tool.split("__")
    return (
        tool.startswith(MCP_PREFIX)
        and len(parts) >= 3
        and parts[1] not in OWN_MCP_SERVERS
        and bool(_MCP_READ.search(parts[-1].lower()))
    )
