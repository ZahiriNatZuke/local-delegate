"""The single read classifier (REQ-019): is this tool call «read file X», and how much of it?

Un solo módulo decide si una llamada lee un fichero, cuál y con qué alcance. Lo usan los hooks de
la entrega por settings (`suggest_delegate_read.py`, `suggest_delegate_shell.py`) y el mod de
lectura de la entrega por plugin (por `hook classify`). Cubrir una vía nueva es tocar solo este
fichero; los hooks no llevan reglas de lectura propias.

Las reglas salen de la medición de F4-measure-reads (`scripts/measure_read_paths.py`,
`evidence/F4-read-paths.md`), y el corpus `tests/fixtures/read_corpus.jsonl` las ata.

El alcance (`scope`) es el del contrato de `hook classify`:

- `whole`: el fichero entero (`Read` sin franja, `cat X`, `Get-Content X`);
- `range`: una franja de líneas conocida (`Read` con `offset`/`limit`, `sed -n 10,80p`,
  `head -n 40`, `cat X | head -n 40`, `Get-Content -TotalCount 40`);
- `partial`: un volcado parcial sin líneas conocidas (`tail`, `head -c`, `cat X | grep …`);
- `unclassifiable`: no se puede decir con seguridad qué se lee. Búsquedas (`grep`, la tool `Grep`),
  `awk`, `python`, `git show`, otras tools de lectura (`nl`, `jq`…), imágenes y las tools de otros
  MCP. Con ese alcance el mod solo avisa y registra, nunca bloquea (REQ-021).

Falso negativo antes que falso positivo: lo que no se entiende no es una lectura.

Sin dependencias (stdlib únicamente): corre dentro de los hooks de la entrega por settings.
"""

from __future__ import annotations

import math
import os
import re
from collections.abc import Sequence
from dataclasses import dataclass

try:  # as `local_delegate.resources.hooks.read_classifier` (daemon, `hook classify`)
    from . import path_rules
except ImportError:  # as a loose script next to the hooks, with a bare `python`
    import path_rules

#: Tools sin shell que leen ficheros (y las de shell, que pueden hacerlo).
READ_TOOLS = ("Read", "Grep")
SHELL_TOOLS = ("Bash", "PowerShell")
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
#: Prefijos que no son el verbo: se saltan para llegar a él.
_WRAPPERS = frozenset({"sudo", "time", "command", "exec", "nohup", "env"})
#: Verbos que escriben un fichero, por cómo se saca el destino.
_WRITE_COPY = frozenset({"cp", "mv", "copy-item", "move-item", "cpi", "mi", "copy", "move"})
_WRITE_CONTENT = frozenset({"set-content", "add-content", "out-file", "sc", "ac"})
#: Destinos de una redirección que no son un fichero.
_NULL_TARGETS = frozenset({"/dev/null", "$null", "nul", "null", "&1", "&2"})
#: Extensiones que `Read` no entrega como texto: el resumen local no las sustituye.
IMAGE_EXTENSIONS = frozenset({".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp", ".svg", ".ico"})
DOCUMENT_EXTENSIONS = frozenset({".pdf", ".ipynb"})
#: Images `local_describe_image` accepts (`server._IMAGE_MIME`; a test keeps them equal). The read
#: hook and the mod steer a large one there, never to `local_extract` ranges (issue #469). `.svg`,
#: `.bmp` and `.ico` stay out: that tool rejects them, so the hooks say nothing.
DESCRIBABLE_IMAGE_EXTENSIONS = frozenset({".png", ".jpg", ".jpeg", ".gif", ".webp"})
#: Prosa: lo que un resumen puede sustituir, y lo único que bloquea el hook de lectura (motivo
#: `large_prose`). Vive aquí para que el hook y el campo `summarizable` de `hook classify` (lo que
#: el mod resume) salgan de la misma lista. `.log` no entra: la medición de
#: `evidence/F4-read-paths.md` no trae datos por extensión y el hook no tuvo ni un aviso de logs.
PROSE_EXTENSIONS = frozenset({".md", ".txt", ".markdown", ".rst"})
#: El umbral bajo del hook de lectura: hasta él una lectura es `small`. El default lo ata
#: `config.HOOK_READ_SUGGEST_KB` en los tests.
SUGGEST_KB_VARIABLE = "LD_HOOK_READ_SUGGEST_KB"
SUGGEST_KB_DEFAULT = 8.0
#: Primeros tokens de un comando de shell que ni leen ni escriben un fichero mientras el comando no
#: lleve redirección, tubería ni encadenado (`> | ; &`). El mod de lectura descarta esas llamadas
#: sin lanzar `hook classify` (prefiltro de `prefilter_config`); con redirección van igual al
#: clasificador, empiecen por lo que empiecen. `echo` y compañía entran por F4-live: `echo` llegaba
#: a `classify` y costaba un proceso por llamada.
HARMLESS_FIRST = (
    "git",
    "gh",
    "ls",
    "dir",
    "pwd",
    "cd",
    "uv",
    "pnpm",
    "npm",
    "npx",
    "node",
    "pytest",
    "ruff",
    "which",
    "where",
    "whoami",
    "date",
    "mkdir",
    "get-childitem",
    "gci",
    "test-path",
    "get-location",
    "set-location",
    "claude",
    "local-delegate",
    "echo",
    "printf",
    "write-host",
    "write-output",
)

_TOKEN = re.compile(
    # `\"` y `\'` fuera de comillas son parte de la palabra (en Bash, una comilla escapada): sin
    # eso, cada `\"` abría una cadena sin cierre que se recorría hasta el final, en tiempo
    # cuadrático, y un comando largo pasaba del plazo del hook (issue #707).
    r"""'[^']*'|"(?:\\.|[^"\\])*"|\|\||&&|>>|<<-?|2>&1|2>|[|;<>()&]|\n|(?:\\["']|[^\s|;<>()&'"])+"""
)
_HEREDOC = re.compile(r"<<-?\s*(['\"]?)([A-Za-z_][A-Za-z0-9_]*)\1")
_SED_RANGE = re.compile(r"^(\d+)(?:,(\d+))?p$")
_SED_QUIET = re.compile(r"-[a-zA-Z]*n[a-zA-Z]*")
_NEGATIVE_NUMBER = re.compile(r"-\d+")
_ASSIGNMENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")
_GIT_BASH_DRIVE = re.compile(r"^/([a-zA-Z])/(.*)$")
_ABSOLUTE = re.compile(r"^([A-Za-z]:[\\/]|[\\/]|~)")
#: Nombres de tools de otros MCP que leen (por la parte tras el servidor).
_MCP_READ = re.compile(
    r"(^|_)(read|get_file|file_contents|get_note|convert_to_markdown|get_page|fetch_file|cat)"
)
_PY_READS = ("open(", "read_text", "read_bytes", "readlines")
#: Caracteres que impiden saber a qué fichero apunta una ruta (comodines, variables, código).
_UNRESOLVABLE = "*?$`<>|\n"

#: Prioridad de los alcances para elegir LA lectura de un comando con varias.
_SCOPE_PRIORITY = {"whole": 0, "range": 1, "partial": 2, "unclassifiable": 3}


@dataclass
class Access:
    """Una lectura o una escritura de un fichero, tal como sale del comando o de la entrada."""

    kind: str  # read | write
    via: str
    scope: str  # whole | range | partial | unclassifiable
    path: str | None = None
    lines: tuple[int, int | None] | None = None  # (primera, última) 1-based; última None = al final
    #: El comando entero es exactamente «verbo + una ruta», sin tubería, redirección, encadenado,
    #: sustitución ni opciones. Solo con esto bloquea el hook de shell de la entrega por settings.
    simple: bool = False
    #: La salida de su tubería acaba en un fichero (`cat a | head > b`, `| Out-File b`): nada de
    #: la lectura entra al contexto. El guard de Codex no la cuenta como lectura literal (#707).
    to_file: bool = False


# --- Trocear el comando ----------------------------------------------------------------------------


def _unquote(token: str) -> str:
    if len(token) >= 2 and token[0] == token[-1] and token[0] in "'\"":
        return token[1:-1]
    return token


def herestring_spans(command: str) -> list[tuple[int, int]]:
    """Where the PowerShell here-strings are (``@'…'@``, ``@"…"@``), in linear time.

    The lazy regex looked for the end again from every opening with no end, quadratic
    (issue #724): once one kind has no end after an opening, no later opening of that kind has
    one either, so the search for it stops."""
    spans: list[tuple[int, int]] = []
    done = {"'": False, '"': False}
    i = 0
    while True:
        start = command.find("@", i)
        if start < 0 or start + 1 >= len(command):
            return spans
        kind = command[start + 1]
        if kind not in done or done[kind]:
            i = start + 1
            continue
        end = command.find(kind + "@", start + 2)
        if end < 0:
            done[kind] = True
            i = start + 1
            continue
        spans.append((start, end + 2))
        i = end + 2


def strip_heredocs(command: str) -> tuple[str, list[str]]:
    """(comando sin los cuerpos de heredocs y here-strings, los cuerpos)."""
    spans = herestring_spans(command)
    bodies = [command[a:b] for a, b in spans]
    if spans:
        pieces, last = [], 0
        for a, b in spans:
            pieces += [command[last:a], "@''@"]
            last = b
        command = "".join([*pieces, command[last:]])
    out: list[str] = []
    lines = command.split("\n")
    i = 0
    while i < len(lines):
        line = lines[i]
        out.append(line)
        delimiters = [m.group(2) for m in _HEREDOC.finditer(line)]
        i += 1
        for delimiter in delimiters:
            body: list[str] = []
            while i < len(lines) and lines[i].strip() != delimiter:
                body.append(lines[i])
                i += 1
            i += 1  # el delimitador de cierre
            bodies.append("\n".join(body))
    return "\n".join(out), bodies


def tokenize(command: str) -> list[str]:
    return _TOKEN.findall(command)


@dataclass
class Segment:
    """Un comando de la línea: sus etapas de tubería y adónde va su salida."""

    stages: list[list[str]]
    redirected: bool = False
    heredoc: bool = False
    targets: list[str] | None = None  # destinos de `>`/`>>`


def segments(tokens: list[str]) -> list[Segment]:
    found: list[Segment] = []
    current = Segment([[]], targets=[])
    skip_next = False
    capture_next = False

    def close() -> None:
        current.stages = [s for s in current.stages if s]
        if current.stages or current.targets:
            found.append(current)

    for tok in tokens:
        if capture_next:
            capture_next = False
            assert current.targets is not None
            current.targets.append(_unquote(tok))
            continue
        if skip_next:
            skip_next = False
            continue
        if tok in {"&&", "||", ";", "\n", "&", "(", ")"}:
            close()
            current = Segment([[]], targets=[])
        elif tok == "|":
            current.stages.append([])
        elif tok in {">", ">>"}:
            current.redirected = True
            capture_next = True
        elif tok in {"2>", "<"}:
            skip_next = True  # stderr a un fichero, o la entrada: no son operandos
        elif tok.startswith("<<"):
            current.heredoc = True
            skip_next = True  # el delimitador
        elif tok == "2>&1":
            continue
        else:
            current.stages[-1].append(tok)
    close()
    return found


def _verb(stage: list[str]) -> tuple[str, list[str], int]:
    """(verbo normalizado, argumentos, posición del verbo), saltando asignaciones y envoltorios."""
    i = 0
    while i < len(stage):
        word = stage[i].lower()
        if _ASSIGNMENT.match(stage[i]) or word in _WRAPPERS:
            i += 1
        elif word == "uv" and i + 1 < len(stage) and stage[i + 1] == "run":
            i += 2
            while i < len(stage) and stage[i].startswith("-"):
                i += 1  # opciones de `uv run`
        else:
            break
    if i >= len(stage):
        return "", [], i
    word = _unquote(stage[i]).replace("\\", "/").rsplit("/", 1)[-1].lower()
    word = word.removesuffix(".exe")
    return word, stage[i + 1 :], i


def _operands(args: list[str], value_flags: set[str]) -> list[str]:
    """Los argumentos que no son opciones (ni el valor de las que lo llevan)."""
    out: list[str] = []
    skip = False
    for a in args:
        if skip:
            skip = False
            continue
        if a.startswith("-") and len(a) > 1 and not _NEGATIVE_NUMBER.fullmatch(a):
            # Las opciones largas de PowerShell no distinguen mayúsculas; `-E` y `-e` de grep sí.
            if a in value_flags or (len(a) > 2 and a.lower() in value_flags):
                skip = True
            continue
        if _NEGATIVE_NUMBER.fullmatch(a):
            continue
        out.append(_unquote(a))
    return out


def _flag_value(args: list[str], *names: str) -> str | None:
    lowered = [a.lower() for a in args]
    for name in names:
        if name in lowered:
            index = lowered.index(name)
            if index + 1 < len(args):
                return _unquote(args[index + 1])
    return None


def _int(text: str | None) -> int | None:
    try:
        return int(str(text).lstrip("+-")) if text is not None else None
    except ValueError:
        return None


def _is_absolute(path: str) -> bool:
    return bool(_ABSOLUTE.match(path))


# --- Lecturas de shell -----------------------------------------------------------------------------


def _shell_read(
    verb: str, args: list[str], piped: bool, tool: str, bodies: Sequence[str]
) -> Access | None:
    """La lectura de la primera etapa de una tubería, o `None` si no lee un fichero."""
    family = _FAMILY.get(verb)
    if verb in _POWERSHELL_ONLY and tool not in ("PowerShell", ""):
        return None
    if verb == "git" and args[:1] == ["show"] and any(":" in a for a in args[1:]):
        family = "git_show"
    if family is None:
        return None
    positional = _operands(args, _VALUE_FLAGS.get(family, set()))
    path: str | None = None
    scope = "unclassifiable"
    lines: tuple[int, int | None] | None = None
    lowered = [a.lower() for a in args]
    if family == "cat":
        path = _flag_value(args, "-path", "-literalpath") or (positional[0] if positional else None)
        head = _int(_flag_value(args, "-totalcount", "-head", "-first"))
        if path is None:
            return None
        if head is not None:
            scope, lines = "range", (1, head)
        elif "-tail" in lowered or "-last" in lowered:
            scope = "partial"
        else:
            scope = "partial" if piped else "whole"
        if scope in {"range", "partial"} and not piped:
            family = "cat_partial"
    elif family == "head_tail":
        if not positional:
            return None
        path = positional[-1]
        n = _int(_flag_value(args, "-n")) or next(
            (_int(a[1:]) for a in args if _NEGATIVE_NUMBER.fullmatch(a)), None
        )
        if verb == "head" and "-c" not in args:
            scope, lines = "range", (1, n or 10)
        else:
            scope = "partial"
    elif family == "sed":
        if any(a.startswith("-i") or a == "--in-place" for a in args) or not any(
            _SED_QUIET.fullmatch(a) for a in args
        ):
            return None
        if len(positional) < 2:
            return None
        path = positional[-1]
        m = _SED_RANGE.match(positional[0])
        if m:
            first = int(m.group(1))
            scope, lines = "range", (first, int(m.group(2) or first))
        else:
            scope = "partial"
    elif family == "awk":
        if len(positional) < 2:
            return None
        path = positional[-1]
    elif family == "grep":
        # Una búsqueda devuelve líneas sueltas o una cuenta, no el fichero ni una franja: el
        # resumen local no la sustituye (evidence/F4-read-paths.md, «Qué vías cubre F4»).
        has_pattern_flag = "-e" in args or "-f" in args
        if len(positional) < (1 if has_pattern_flag else 2):
            return None
        path = positional[-1]
    elif family == "python":
        code = _flag_value(args, "-c") or ("\n".join(bodies) if "-" in args or not args else "")
        if not code or not any(k in code for k in _PY_READS):
            return None
    elif family == "other":
        if not positional:
            return None
        path = positional[-1]
    via = f"shell_{family}" + ("_pipe" if piped else "")
    return Access("read", via, scope, path, lines)


def _shell_writes(verb: str, args: list[str], tool: str) -> list[str]:
    """Los ficheros que escribe una etapa de un comando (sin contar las redirecciones)."""
    if verb in _POWERSHELL_ONLY and tool not in ("PowerShell", ""):
        return []
    if verb == "tee":
        return _operands(args, set())
    if verb == "sed" and any(a.startswith("-i") or a == "--in-place" for a in args):
        positional = _operands(args, _VALUE_FLAGS["sed"])
        return positional[-1:] if len(positional) >= 2 or "-e" in args else []
    if verb in _WRITE_COPY:
        target = _flag_value(args, "-destination")
        if target:
            return [target]
        positional = _operands(args, {"-path", "-literalpath"})
        return positional[-1:] if len(positional) >= 2 else []
    if verb in _WRITE_CONTENT:
        target = _flag_value(args, "-path", "-filepath", "-literalpath")
        if target:
            return [target]
        positional = _operands(args, {"-value", "-encoding", "-inputobject", "-width"})
        return positional[:1]
    return []


def classify_shell(command: str, tool: str = "Bash") -> list[Access]:
    """Las lecturas y escrituras de un comando de shell, en orden.

    Una ruta relativa se une al último `cd` del propio comando; la de la llamada (`cwd`) se pone
    después, en `resolve`. Un comando con su salida redirigida a un fichero (`cat a > b`) no lee
    al contexto: escribe `b`.
    """
    stripped, bodies = strip_heredocs(command)
    parts = segments(tokenize(stripped))
    found: list[Access] = []
    cwd: str | None = None
    compound = len(parts) != 1 or "$(" in command or "`" in command

    def anchored(path: str) -> str:
        if cwd and not _is_absolute(path):
            return os.path.join(cwd, path)
        return path

    for segment in parts:
        for target in segment.targets or []:
            if target.lower() not in _NULL_TARGETS:
                found.append(Access("write", "shell_write", "unclassifiable", anchored(target)))
        if not segment.stages:
            continue
        verb, args, at = _verb(segment.stages[0])
        if verb in {"cd", "set-location", "pushd", "sl"} and args:
            target = _unquote(args[0])
            cwd = target if cwd is None or _is_absolute(target) else os.path.join(cwd, target)
            continue
        for stage in segment.stages:
            stage_verb, stage_args, _ = _verb(stage)
            for target in _shell_writes(stage_verb, stage_args, tool):
                found.append(Access("write", "shell_write", "unclassifiable", anchored(target)))
        if segment.redirected and len(segment.stages) == 1:
            continue  # `cat a > b`: copia, no lectura al contexto
        call = _shell_read(verb, args, len(segment.stages) > 1, tool, bodies)
        if call is None:
            continue
        if call.via == "shell_cat_pipe" and call.lines is None:
            # `cat f | head -n N` (o `| Select-Object -First N`) es la franja 1..N.
            next_verb, next_args, _ = _verb(segment.stages[1])
            if next_verb in {"head", "select-object"}:
                n = _int(_flag_value(next_args, "-n", "-first")) or next(
                    (_int(a[1:]) for a in next_args if _NEGATIVE_NUMBER.fullmatch(a)), None
                )
                # `Select-Object -Skip N` salta antes de `-First` (issue #707): N+1..N+M, o de N+1
                # al final sin `-First`. Con `-Last`, `-SkipLast` o `-Index` no es una franja fija.
                skip = _int(_flag_value(next_args, "-skip")) if next_verb == "select-object" else 0
                if {a.lower() for a in next_args} & {"-last", "-skiplast", "-index"}:
                    pass
                elif n:
                    call.scope, call.lines = "range", ((skip or 0) + 1, (skip or 0) + n)
                elif skip:
                    call.scope, call.lines = "range", (skip + 1, None)
        call.to_file = segment.redirected or _verb(segment.stages[-1])[0] in (
            _WRITE_CONTENT - {verb}
        )
        call.simple = (
            not compound
            and call.via == "shell_cat"
            and call.scope == "whole"
            and at == 0
            and len(segment.stages[0]) == 2
            and not args[0].startswith("-")
            and not segment.heredoc
        )
        if call.path:
            call.path = anchored(call.path)
        found.append(call)
    return found


# --- Tools sin shell -------------------------------------------------------------------------------


def _extension(path: object) -> str:
    return os.path.splitext(str(path))[1].lower() if isinstance(path, str) else ""


def classify_tool(name: str, tool_input: dict) -> Access | None:
    """La lectura o escritura de una tool que no es de shell, o `None` si no toca un fichero."""
    if name == "Read":
        path = tool_input.get("file_path")
        if not isinstance(path, str) or not path:
            return None
        ext = _extension(path)
        if ext in IMAGE_EXTENSIONS:
            return Access("read", "read_image", "unclassifiable", path)
        if ext in DOCUMENT_EXTENSIONS:
            return Access("read", "read_document", "unclassifiable", path)
        offset, limit = tool_input.get("offset"), tool_input.get("limit")
        if isinstance(offset, int) or isinstance(limit, int):
            start = max(offset if isinstance(offset, int) else 1, 1)
            end = start + limit - 1 if isinstance(limit, int) and limit > 0 else None
            return Access("read", "read_range", "range", path, (start, end))
        return Access("read", "read_whole", "whole", path)
    if name == "Grep":
        path = tool_input.get("path")
        return Access(
            "read", "grep_tool", "unclassifiable", path if isinstance(path, str) else None
        )
    if name in WRITE_TOOLS:
        path = tool_input.get("file_path") or tool_input.get("notebook_path")
        return Access(
            "write", "write_tool", "unclassifiable", path if isinstance(path, str) else None
        )
    if name.startswith(MCP_PREFIX):
        parts = name.split("__")
        if (
            len(parts) >= 3
            and parts[1] not in OWN_MCP_SERVERS
            and _MCP_READ.search(parts[-1].lower())
        ):
            path = next(
                (
                    tool_input.get(k)
                    for k in ("path", "file_path", "filePath", "uri")
                    if tool_input.get(k)
                ),
                None,
            )
            if path is None and isinstance(tool_input.get("paths"), list) and tool_input["paths"]:
                path = tool_input["paths"][0]
            server = re.sub(r"[^a-z0-9]+", "_", parts[1].lower()).strip("_")
            return Access(
                "read", f"mcp_{server}", "unclassifiable", path if isinstance(path, str) else None
            )
    return None


def accesses(tool_name: str, tool_input: dict) -> list[Access]:
    """Todas las lecturas y escrituras de una llamada, con las rutas tal como vienen."""
    if not isinstance(tool_input, dict):
        return []
    if tool_name in SHELL_TOOLS or (not tool_name and "command" in tool_input):
        command = tool_input.get("command")
        if not isinstance(command, str) or not command.strip():
            return []
        return classify_shell(command, tool_name)
    single = classify_tool(tool_name, tool_input)
    return [single] if single else []


def primary(found: Sequence[Access]) -> Access | None:
    """La lectura o escritura que representa a la llamada.

    Gana una escritura: la guarda de REQ-022 no puede perderse una escritura sobre un fichero
    resumido porque el mismo comando lea otro. Entre lecturas, la de mayor alcance (entero, franja,
    parcial, no clasificable); a igualdad, la primera.
    """
    writes = [a for a in found if a.kind == "write"]
    if writes:
        return writes[0]
    reads = [a for a in found if a.kind == "read"]
    if not reads:
        return None
    return min(reads, key=lambda a: _SCOPE_PRIORITY[a.scope])


def simple_whole_dump(found: Sequence[Access]) -> str | None:
    """La ruta (tal como viene) si el comando (`classify_shell`) es SOLO volcar un fichero entero:
    `cat X`, `Get-Content X`, `type X` en PowerShell… Es lo único que bloquea el hook de shell."""
    if len(found) == 1 and found[0].simple and found[0].path:
        return found[0].path
    return None


# --- Rutas y salida del contrato -------------------------------------------------------------------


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


def resolve(path: str | None, cwd: str | None, environ=None) -> str | None:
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
    return os.path.normpath(path)


# --- Every path of a call, for the policy gate (REQ-019) --------------------------------------------
# `accesses` answers «what is THE read of this call», so a doubt names nothing. The gate asks another
# question, «which files could it touch», where a doubt adds a path: one that no policy rule matches
# costs nothing. Hence a pass of its own: every stage of a pipe, every operand, the input of `<`, the
# source of a copy, both folders when there is a `cd`, and the commands wrapped in a shell.

#: Readers that `_FAMILY` does not classify; every operand counts as a file they read.
_MORE_READERS = frozenset(
    {"base64", "column", "comm", "cut", "diff", "fmt", "fold", "iconv", "paste", "rev", "sort", "uniq"}
)  # fmt: skip
#: Words in front of a command that are not it.
_KEYWORDS = frozenset({"then", "do", "else", "elif", "if", "while", "until", "!", "{", "}"})
_RUNNERS = frozenset({"timeout", "nice", "stdbuf", "winpty", "builtin"})
_SHELLS = frozenset({"bash", "sh", "zsh", "dash"})
_MOVES = frozenset({"cd", "chdir", "pushd", "push-location", "set-location", "sl"})
#: Verbs that create, empty or delete what they name.
_FILE_VERBS = frozenset(
    {
        "clc", "clear-content", "del", "erase", "new-item", "ni", "remove-item", "rename-item", "ren",
        "ri", "rm", "rni", "tee", "tee-object", "touch", "truncate", "unlink",
    }
)  # fmt: skip
_PATH_FLAGS = frozenset({"-path", "-literalpath", "-filepath", "-destination"})
_OPERATORS = frozenset(
    {"&&", "||", ";", "\n", "&", "(", ")", "|", ">", ">>", "2>", "<", "<<", "<<-", "2>&1"}
)
_MAX_FOLDERS = 8
_MAX_GLOB_MATCHES = 200
_MAX_WRAPPED = 2


def wrapped_command(verb: str, args: list[str]) -> str | None:
    """The command that ``cmd /c``, ``bash -c`` or ``powershell -Command`` runs, or ``None``.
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
        rest = args[index + 1 : index + 2] if index is not None else []
    elif verb in {"powershell", "pwsh"}:
        index = next(
            (i for i, a in enumerate(lowered) if len(a) >= 2 and "-command".startswith(a)),
            None,
        )
        rest = args[index + 1 :] if index is not None else []
    if not rest:
        return None
    if len(rest) == 1:
        return _unquote(rest[0])
    return " ".join(rest)


def unbrace(text: str) -> str:
    """``text`` with the braces of a script block or a group (``if (…) { Set-Content … }``,
    ``& {Set-Content …}``, ``{ cmd; }``) turned into line breaks, so each command inside is a
    command of its own for the classifier. A brace opens a block only after a blank, ``(``, ``;``,
    ``&``, ``|`` or at the start; ``${p}``, ``@{…}``, ``{}``, ``file{,.bak}`` and braces inside
    quotes stay, and each ``}`` closes the brace it pairs with. One pass."""
    out = list(text)
    quote = ""
    blocks: list[bool] = []
    i = 0
    while i < len(text):
        ch = text[i]
        if quote:
            if ch in "`\\" and quote == '"':
                i += 2
                continue
            if ch == quote:
                quote = ""
        elif ch in "'\"":
            quote = ch
        elif ch == "{":
            prev = text[i - 1] if i else " "
            block = (prev.isspace() or prev in "(;&|") and text[i + 1 : i + 2] != "}"
            blocks.append(block)
            if block:
                out[i] = "\n"
        elif ch == "}" and blocks and blocks.pop():
            out[i] = "\n"
        i += 1
    return "".join(out)


def _joined_tokens(command: str, tool: str) -> tuple[list[str], list[str]]:
    """``(tokens, texts a double-quoted token substitutes)``. Words glued together are one:
    ``"my dir"/a.txt``, and ``my\\ dir/a.txt`` in Bash."""
    tokens: list[str] = []
    substitutions: list[str] = []
    end = -1  # where the previous token ended, if it was a word
    for match in _TOKEN.finditer(command):
        token = match.group()
        if token in _OPERATORS:
            tokens.append(token)
            end = -1
            continue
        if token[0] == '"' and ("$(" in token or "`" in token):
            substitutions.append(token.strip('"'))
        escaped = (
            tool == "Bash" and end >= 0 and tokens[-1].endswith("\\") and match.start() == end + 1
        )
        if end == match.start():
            tokens[-1] = _unquote(tokens[-1]) + _unquote(token)
        elif escaped and command[end] == " ":
            tokens[-1] = tokens[-1][:-1] + " " + _unquote(token)
        else:
            tokens.append(token)
        end = match.end()
    return tokens, substitutions


def _bare_stage(stage: list[str]) -> list[str]:
    """``stage`` from its command on: without keywords, ``timeout 5`` or PowerShell's ``$x =``."""
    i = 0
    while i < len(stage):
        word = stage[i].lower()
        if word in _KEYWORDS:
            i += 1
        elif word in _RUNNERS:
            i += 1
            while i < len(stage) and (stage[i].startswith("-") or stage[i][:1].isdigit()):
                i += 1
        elif word.startswith("$") and stage[i + 1 : i + 2] == ["="]:
            i += 2
        elif word.startswith("$") and "=" in word[1:]:
            rest = stage[i].split("=", 1)[1]
            return [*([rest] if rest else []), *stage[i + 1 :]]
        else:
            break
    return stage[i:]


def _flag_paths(args: list[str]) -> list[str]:
    """The values of ``-Path x``, ``-LiteralPath:x`` and the like, all of them."""
    found = []
    for index, arg in enumerate(args):
        name, colon, value = arg.partition(":")
        if name.lower() in _PATH_FLAGS:
            found += (
                [_unquote(value)] if colon else [_unquote(a) for a in args[index + 1 : index + 2]]
            )
    return found


def _stage_touches(verb: str, args: list[str], tool: str) -> list[tuple[str, str]]:
    """``(kind, path as written)`` of one stage; the kinds are those of `touched`."""
    if verb in _POWERSHELL_ONLY and tool == "Bash":
        return []
    family = _FAMILY.get(verb)
    named = _flag_paths(args)
    if family == "python":
        return []  # what its code opens is not known without running it
    if verb in _WRITE_COPY or verb == "ln":
        operands = _operands(args, set(_PATH_FLAGS) | {"-t", "--target-directory"})
        kind = "edit" if verb in {"mv", "mi", "move", "move-item"} else "read"
        targets = _shell_writes(verb, args, tool) or operands[-1:]
        sources = [p for p in [*named, *operands] if p not in targets]
        return [*((kind, p) for p in sources), *(("write", p) for p in targets)]
    if verb in _WRITE_CONTENT or verb in _FILE_VERBS:
        operands = _operands(args, set(_PATH_FLAGS) | {"-value", "-encoding", "-itemtype", "-name"})
        name = _flag_value(args, "-name")  # `New-Item -Path dir -Name file`
        folders = [*named, *operands] or ["."]
        whole = [os.path.join(folder, name) for folder in folders] if name else []
        return [("write", p) for p in [*named, *operands, *whole]]
    if family is None and verb not in _MORE_READERS:
        return []
    operands = _operands(args, _VALUE_FLAGS.get(family or "", set()))
    if family == "sed":
        if not {"-e", "-f", "--expression", "--file"} & set(args):
            operands = operands[1:]
        in_place = any(a.startswith(("-i", "--in-place")) for a in args)
        return [("write" if in_place else "read", p) for p in operands]
    if family == "awk" and "-f" not in args:
        operands = operands[1:]
    if family == "grep" and verb not in {"select-string", "sls", "findstr"}:
        if not {"-e", "-f", "--regexp", "--file"} & set(args):
            operands = operands[1:]
        operands += [p for p in [_flag_value(args, "-f")] if p]
    return [("read", p) for p in [*named, *operands]]


def _shell_touches(
    command: str, tool: str, depth: int = 0
) -> tuple[list[tuple[str, str]], list[str]]:
    """``([(kind, path as written)], [folder of each cd])`` of a command and of those it wraps."""
    stripped, bodies = strip_heredocs(command)
    stripped = unbrace(stripped)
    found: list[tuple[str, str]] = []
    folders: list[str] = []
    inner: list[str] = []
    tokens, substitutions = _joined_tokens(stripped, tool)
    inner += substitutions
    if tool == "Bash" and "`" in stripped:
        inner.append(stripped.replace("`", "\n"))
    for index, token in enumerate(tokens[:-1]):
        if token == "<" and tokens[index + 1] not in _OPERATORS:
            found.append(("read", _unquote(tokens[index + 1])))
    for segment in segments(tokens):
        found += [("write", t) for t in segment.targets or [] if t.lower() not in _NULL_TARGETS]
        for stage in segment.stages:
            verb, args, _ = _verb(_bare_stage(stage))
            if verb in _MOVES:
                folders += _flag_paths(args) or _operands(args, set())[:1]
                continue
            found += _stage_touches(verb, args, tool)
            wrapped = wrapped_command(verb, args)
            if wrapped:
                inner.append(wrapped)
            elif verb in _SHELLS and segment.heredoc:
                inner += bodies
    if depth < _MAX_WRAPPED:
        for text in dict.fromkeys(inner):
            more, moved = _shell_touches(text, tool, depth + 1)
            found += more
            folders += moved
    return found, folders


def _literal(path: str, cwd: str, environ) -> str:
    """The absolute path of an argument that is a path as it is (`Read`'s), special characters
    included: the tool opens that very name."""
    if path[:7].lower() == "file://":
        from urllib.parse import unquote

        path = unquote(path[7:])
        if os.name == "nt" and re.match(r"/[A-Za-z]:", path):
            path = path[1:]
    path = _expand_home(path, environ)
    drive = _GIT_BASH_DRIVE.match(path) if os.name == "nt" else None
    if drive:
        path = f"{drive.group(1)}:/{drive.group(2)}"
    return os.path.normpath(os.path.join(cwd, path))


def _globbed(path: str) -> list[str]:
    from glob import iglob
    from itertools import islice

    return list(islice(iglob(path), _MAX_GLOB_MATCHES))


def touched(
    tool_name: str, tool_input: dict, cwd: str | None, environ=None
) -> list[tuple[str, str]]:
    """``(kind, absolute path)`` of every file a call may touch, for the policy gate.

    ``read``: its content may reach the assistant or leave its folder. ``write``: it is only
    written, created or deleted. ``edit``: both. A path nobody can tell without running the command
    (a variable, what a program opens) is not there, nor are the files under a folder that a
    recursive command walks. Our own MCP tools give nothing: the server asks the policy itself.
    """
    cwd = cwd or os.getcwd()
    if tool_name in SHELL_TOOLS or (not tool_name and "command" in tool_input):
        command = tool_input.get("command")
        if not isinstance(command, str):
            return []
        found, moved = _shell_touches(command, tool_name)
        folders = [cwd]
        for move in moved[:_MAX_FOLDERS]:
            folders += [f for f in {resolve(move, base, environ) for base in folders} if f]
            folders = list(dict.fromkeys(folders))[:_MAX_FOLDERS]
        paths: list[tuple[str, str]] = []
        for kind, raw in found:
            pieces = [raw, *(raw.split(",") if tool_name != "Bash" and "," in raw else [])]
            for piece in pieces:
                pattern = "*" in piece or "?" in piece
                # A pattern is resolved with its wildcards hidden, then looked up on the disk.
                hidden = piece.replace("*", "\1").replace("?", "\2")
                for folder in folders:
                    path = resolve(hidden, folder, environ)
                    if path is None:
                        continue
                    if pattern:
                        glob_path = path.replace("\1", "*").replace("\2", "?")
                        paths += [(kind, match) for match in _globbed(glob_path)]
                    else:
                        paths.append((kind, path))
        return list(dict.fromkeys(paths))
    if tool_name == "Read":
        kind, names = "read", [tool_input.get("file_path")]
    elif tool_name in WRITE_TOOLS:
        # An edit answers with a piece of the file; a write only says it was written.
        kind = "write" if tool_name == "Write" else "edit"
        names = [tool_input.get("file_path"), tool_input.get("notebook_path")]
    elif tool_name.startswith(MCP_PREFIX) and classify_tool(tool_name, tool_input):
        kind = "read"
        names = [tool_input.get(k) for k in ("path", "file_path", "filePath", "uri")]
        several = tool_input.get("paths")
        names += several if isinstance(several, list) else []
        names = [n for n in names if isinstance(n, str) and ("://" not in n or n[:7] == "file://")]
    else:
        return []
    return [(kind, _literal(n, cwd, environ)) for n in names if isinstance(n, str) and n]


def summarizable(path: str | None, size: int | None, environ=None) -> bool:
    """Si el fichero está en la banda que bloquea el hook de lectura: prosa por encima del umbral
    bajo. Es lo único que el mod de lectura resume; el código, la config y los datos pasan."""
    if not path or size is None or _extension(path) not in PROSE_EXTENSIONS:
        return False
    threshold_kb = _suggest_kb(os.environ if environ is None else environ)
    # A protected file is refused by `local_summarize`: blocking `Read` and sending the agent
    # there would leave it no way to read the file at all.
    return size / 1024 > threshold_kb and not protected(path, environ)


def protected(path: str, environ=None) -> bool:
    """Whether the MCP tools refuse to read `path` (`path_rules`, the list the server applies)."""
    try:
        return path_rules.check(path, path_rules.READ, environ=environ) is not None
    except (OSError, ValueError):
        return False


def classify(payload: dict, read_switch: str | None = None, environ=None) -> dict:
    """La respuesta de `hook classify` para la entrada de un hook `PreToolUse`.

    Campos y valores fijados por el plan (Ola 5, «Contrato de `hook classify`»):
    `kind` (`read`/`write`/`other`), `path` (absoluta o `null`), `scope`, `bytes` (tamaño del
    fichero o `null`), `range` (`[primera, última]`, última `null` = hasta el final; o `null`),
    `via` (nombre de la vía, `none` si no toca un fichero), `read_switch`, `summarizable` (si es
    una lectura de un fichero en la banda que bloquea el hook, `summarizable()`) y `describable`
    (si es un `Read` de una imagen que acepta `local_describe_image`, issue #469).

    Una lectura cuyo fichero no se puede resolver (comodines, variables) sale `unclassifiable`:
    sin fichero no hay nada que resumir ni que acumular. Para `write` y `other` el alcance es
    `unclassifiable`, porque el alcance describe una lectura.

    `environ`: el entorno del cliente (`~` y el umbral); sin él, el del proceso. El daemon lo pasa
    con lo que manda el mod, porque el suyo no es el de Claude Code.
    """
    tool_name = str(payload.get("tool_name") or "")
    tool_input = payload.get("tool_input") or {}
    cwd = payload.get("cwd")
    access = primary(accesses(tool_name, tool_input if isinstance(tool_input, dict) else {}))
    if access is None:
        return {
            "kind": "other",
            "path": None,
            "scope": "unclassifiable",
            "bytes": None,
            "range": None,
            "via": "none",
            "read_switch": read_switch,
            "summarizable": False,
            "describable": False,
        }
    path = resolve(access.path, cwd if isinstance(cwd, str) else None, environ)
    scope = access.scope if access.kind == "read" else "unclassifiable"
    if path is None:
        scope = "unclassifiable"
    size: int | None = None
    if path is not None:
        try:
            size = os.path.getsize(path) if os.path.isfile(path) else None
        except OSError:
            size = None
    return {
        "kind": access.kind,
        "path": path,
        "scope": scope,
        "bytes": size,
        "range": list(access.lines) if access.lines and scope == "range" else None,
        "via": access.via,
        "read_switch": read_switch,
        "summarizable": access.kind == "read" and summarizable(path, size, environ),
        "describable": access.via == "read_image"
        and _extension(access.path) in DESCRIBABLE_IMAGE_EXTENSIONS,
    }


def list_tools() -> list[str]:
    """Los nombres de tool que pueden leer o escribir un fichero. `mcp__*` es un prefijo."""
    return sorted({*READ_TOOLS, *SHELL_TOOLS, *WRITE_TOOLS}) + [MCP_PREFIX + "*"]


def _suggest_kb(environ) -> float:
    """El umbral bajo en KB. Mal escrito, `nan`, `inf` o negativo: el defecto (S-8, T88)."""
    try:
        kb = float(environ.get(SUGGEST_KB_VARIABLE, str(SUGGEST_KB_DEFAULT)))
    except ValueError:
        return SUGGEST_KB_DEFAULT
    return kb if math.isfinite(kb) and kb >= 0 else SUGGEST_KB_DEFAULT


def _suggest_bytes(environ) -> int:
    """El umbral bajo en bytes, con la misma variable que `summarizable`.

    Se trunca (`int`): con la comparación estricta `bytes > umbral` que usan Python y el mod JS,
    truncar da el mismo veredicto que comparar `bytes / 1024 > kb` sin redondear.
    """
    return int(_suggest_kb(environ) * 1024)


def prefilter_config(environ=None) -> dict:
    """Lo que el mod de lectura necesita para no lanzar `hook classify` en vano (`--config`).

    Una sola llamada al empezar la sesión; con esto el mod descarta en JS, sin proceso, la llamada
    que no nombra ningún fichero de prosa (`prose_extensions`), ni uno guardado tras un resumen, ni
    un fichero de al menos `min_bytes` (para registrar `not_prose`). Las listas viven aquí y solo
    aquí: el JS no lleva copia.
    """
    env = os.environ if environ is None else environ
    return {
        "tools": list_tools(),
        "prose_extensions": sorted(PROSE_EXTENSIONS),
        "min_bytes": _suggest_bytes(env),
        "harmless_first": list(HARMLESS_FIRST),
        "text_keep_verbs": sorted(TEXT_KEEP_VERBS),
        "text_drop_flags": sorted(TEXT_DROP_FLAGS),
    }


# --- El prefiltro del mod: qué palabras de un comando pueden nombrar un fichero (REQ-066) -----------

#: Verbos que ejecutan código: el texto de sus argumentos entrecomillados y de sus heredocs es
#: lo que leen (`python -c "open('a.md')"`, `python - <<'EOF'`), así que el prefiltro no los ignora.
TEXT_KEEP_VERBS = frozenset(
    {
        "python", "python3", "py", "node", "deno", "bun", "perl", "ruby", "php",
        "pwsh", "powershell", "bash", "sh", "zsh", "cmd", "awk", "eval",
    }
)  # fmt: skip
#: Opciones de texto libre: su valor entrecomillado con espacios es un mensaje, no una ruta
#: (`git commit -m "…"`, `gh pr create --body "…"`). Solo detrás de estas se descarta; detrás de
#: cualquier otra opción (`cat -n "My Docs/big.md"`, `Get-Content -Raw "a b.md"`) el argumento se mantiene.
TEXT_DROP_FLAGS = frozenset(
    {
        "-m", "-b", "-t", "--message", "--msg", "--body", "--title", "--description", "--notes",
        "--subject", "--comment", "--text", "--reason", "--grep",
    }
)  # fmt: skip

_WORD_SPLIT = re.compile(r"[\s|;&<>()]+")
_WORD_EDGE_START = re.compile(r"^['\"`]+")
_WORD_EDGE_END = re.compile(r"['\"`,]+$")
#: Cuántas palabras del comienzo de un segmento se miran para hallar su verbo (`sudo env X=1 python`).
_VERB_WINDOW = 5


def _plain_words(text: str) -> list[str]:
    """Las palabras de `text` que pueden nombrar un fichero: sin opciones (`-x`) ni comillas de los extremos."""
    out = []
    for word in _WORD_SPLIT.split(text):
        word = _WORD_EDGE_END.sub("", _WORD_EDGE_START.sub("", word))
        if word and not word.startswith("-"):
            out.append(word)
    return out


_BOUNDARY = "|;&()<>"


def _closing(command: str, start: int) -> int:
    """Where the string that opens at `start` ends: past its closing quote, or the end if it has none."""
    quote = command[start]
    n = len(command)
    i = start + 1
    while i < n and command[i] != quote:
        i += 2 if quote == '"' and command[i] == "\\" else 1
    return min(i + 1, n)


def _shell_items(command: str) -> list[list[tuple[str, bool]]]:
    """El comando en segmentos (corta en `| ; & ( )` y salto de línea) de (texto, entrecomillado).

    Un elemento entrecomillado es una palabra que ES una cadena entera, `"…"` o `'…'`; cualquier
    otra palabra (también `--body="x y"` o `it's`) va entera, sin quitar comillas. Un solo
    recorrido, sin retroceso: una comilla sin cierre llega hasta el final.
    """
    segments: list[list[tuple[str, bool]]] = [[]]
    n = len(command)
    i = 0
    while i < n:
        ch = command[i]
        if ch in "|;&()\n\r":
            if segments[-1]:
                segments.append([])
            i += 1
            continue
        if ch.isspace() or ch in "<>":
            i += 1
            continue
        start = i
        if ch in "'\"":
            end = _closing(command, i)
            if end >= n or command[end].isspace() or command[end] in _BOUNDARY:
                closed = end - start >= 2 and command[end - 1] == ch
                segments[-1].append(
                    (command[start + 1 : end - 1] if closed else command[start + 1 : end], True)
                )
                i = end
                continue
        while i < n and not (command[i].isspace() or command[i] in _BOUNDARY):
            i = _closing(command, i) if command[i] in "'\"" else i + 1
        segments[-1].append((command[start:i], False))
    return segments


def _verb_of(word: str) -> str:
    return re.sub(r"\.exe$", "", re.sub(r"^.*[\\/]", "", word.lower()))


def prefilter_words(
    command: str,
    keep_verbs: Sequence[str] | None = None,
    drop_flags: Sequence[str] | None = None,
) -> list[str]:
    """Las palabras de un comando de shell que el prefiltro del mod mira (REQ-066).

    Sin el texto de los heredocs (`strip_heredocs`) y sin los argumentos entrecomillados que son
    el valor de una opción y llevan espacios (`-m "…"`, `--body "…"`): un mensaje de commit o el
    cuerpo de un PR que cita `CHANGELOG.md` no nombra un fichero que se lea. Se mantienen un
    argumento entrecomillado que es una ruta (`cat "a.md"`), el valor de una opción de ruta
    (`keep_flags`) y todo el comando si algún segmento ejecuta código (`keep_verbs`): ahí el texto
    ES lo que se lee. El JS (`readShellWords`) hace lo mismo; `tests/test_read_prefilter_heredoc.py`
    ata las dos con el corpus.
    """
    verbs = TEXT_KEEP_VERBS if keep_verbs is None else frozenset(keep_verbs)
    flags = TEXT_DROP_FLAGS if drop_flags is None else frozenset(drop_flags)
    stripped, _bodies = strip_heredocs(command)
    segments = _shell_items(stripped)
    for segment in segments:
        if any(_verb_of(text) in verbs for text, _q in segment[:_VERB_WINDOW]):
            return _plain_words(command)
    words: list[str] = []
    for segment in segments:
        previous = ""
        for text, quoted in segment:
            if quoted:
                after_flag = len(previous) > 1 and previous[0] == "-" and previous != "--"
                if after_flag and previous.lower() in flags and any(c.isspace() for c in text):
                    previous = '"'
                    continue
                words += _plain_words(text)
                previous = '"'
            else:
                # An option, with its value attached or not (`--body="x y"`), names no file.
                words += [] if text.startswith("-") else _plain_words(text)
                previous = text
    return words


# --- Comandos de tests y lint para la sugerencia de volcar a fichero (REQ-023) ----------------

#: Un comando de tests o de lint que se sugiere volcar a fichero.
DUMP_HINT_TOOLS = frozenset({"pytest", "jest", "ruff", "eslint", "tsc"})
DUMP_HINT_PAIRS = frozenset({("cargo", "test"), ("go", "test")})

_DUMP_SEPARATORS = re.compile(r"&&|\|\||;|\||\r?\n")
#: Envoltorios que no cambian cuál es el comando: se saltan para ver el de verdad.
_DUMP_WRAPPERS = frozenset(
    {"uv", "run", "npx", "pnpm", "exec", "dlx", "poetry", "time", "env", "bun", "bunx", "yarn"}
)


def _dump_command_words(segment: str) -> list[str]:
    words: list[str] = []
    for raw in segment.split():
        word = raw.strip("\"'")
        base = os.path.basename(word.replace("\\", "/")).lower()
        for suffix in (".exe", ".cmd", ".ps1"):
            base = base.removesuffix(suffix)
        words.append(base)
    return words


def known_test_or_lint(command: str) -> bool:
    """¿Algún tramo del comando arranca (tras envoltorios) con un comando de tests o lint conocido?"""
    for segment in _DUMP_SEPARATORS.split(command):
        words = [w for w in _dump_command_words(segment) if w and not _ASSIGNMENT.match(w)]
        index = 0
        while index < len(words):
            word = words[index]
            if word in _DUMP_WRAPPERS or word in {"-m", "bash", "sh"} or word.endswith(".sh"):
                index += 1
            elif word in {"python", "python3", "py"} and words[index + 1 : index + 2] == ["-m"]:
                index += 2
            else:
                break
        head = words[index : index + 2]
        if head and (head[0] in DUMP_HINT_TOOLS or tuple(head) in DUMP_HINT_PAIRS):
            return True
    return False


def already_to_a_file(command: str) -> bool:
    """El comando ya manda la salida a un fichero (redirección o `tee`): no hay nada que sugerir."""
    return ">" in command or bool(re.search(r"(^|[\s|])tee(\s|$)", command))
