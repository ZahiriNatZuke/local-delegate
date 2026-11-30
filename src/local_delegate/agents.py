"""agents.py — mantiene los subagentes de Claude Code al día con el catálogo de tools.

Un subagente de `~/.claude/agents/*.md` que delega en local-delegate declara nuestras tools en su
frontmatter `tools:` y suele llevar una sección explicando cuándo usarlas. Las dos cosas envejecen
cada vez que el MCP gana una tool, y actualizarlas a mano en veintitantos ficheros no se hace.

Esto vivía en `docs/recipes/update_agents.py`, con dos problemas. El primero, de sitio: una receta
en `docs/` no viaja en el paquete, así que no llegaba a ninguna máquina instalada — la misma regla
que retiró `update_to_latest.sh` («lo que ejecuta el usuario va al CLI»). El segundo, de fondo:
**su catálogo estaba escrito a mano y ya se había desincronizado** (decía «10 tools» habiendo
once).

Por eso aquí el catálogo **no se escribe: se deriva** de la tabla de la skill, que es un recurso
empaquetado y la que el usuario ya lee. Y para que esa fuente no pueda mentir a su vez, hay un
test que compara sus nombres con los que registra el servidor MCP.

Tres reglas gobiernan la escritura, y las tres existen porque estos ficheros **son del usuario**:

1. **Solo se tocan los agentes que ya declaran nuestras tools** (el ancla :data:`ANCHOR`). Un
   subagente ajeno no se lee para escribir. La excepción es :func:`refresh_catalog_block`, que
   usa `update`: solo actúa sobre agentes que **ya** traen nuestros marcadores de catálogo, y
   solo dentro de ellos.
2. **Si no se reconoce dónde va el bloque, no se inserta.** No se adivina.
3. **Fuera de los marcadores no se toca nada**, y cada fichero modificado deja su `.bak`.
"""

from __future__ import annotations

import re
from pathlib import Path

from . import i18n

ANCHOR = "mcp__local-delegate__local_delegate"
TOOL_PREFIX = "mcp__local-delegate__"

CATALOG_BEGIN = "<!-- local-delegate:catalog:begin -->"
CATALOG_END = "<!-- local-delegate:catalog:end -->"

# Los mismos marcadores y el mismo ancla que usaba la receta, a propósito: los agentes que ya
# pasaron por ella se reconocen y se actualizan en vez de duplicar el bloque.
_CATALOG_BLOCK_RE = re.compile(
    re.escape(CATALOG_BEGIN) + r".*?" + re.escape(CATALOG_END), re.DOTALL
)
# El encabezado de la sección de delegación, en los dos idiomas (REQ-029): un subagente escrito
# en inglés también recibe el bloque.
_DELEGATION_HEADING_RE = re.compile(
    r"^#{1,3}\s*(?:Delegaci[oó]n a modelos locales|Delegation to local models)", re.IGNORECASE
)
_HEADING_RE = re.compile(r"^#{1,3}\s")
# Filas de la tabla de la skill: | `local_x` | cuándo | args | devuelve |
_CATALOG_ROW_RE = re.compile(r"^\|\s*`(local_\w+)`\s*\|\s*([^|]+?)\s*\|")


def tool_catalog(skill_md: Path) -> list[tuple[str, str]]:
    """(nombre, para qué sirve) de cada tool, leído de la tabla de la skill empaquetada.

    La skill es la fuente porque ya existe, viaja en el wheel y es lo que el usuario lee. La
    alternativa —preguntarle al servidor— obligaría a importar ``server``, que arrastra el SDK
    MCP y uvicorn para responder algo que es texto.

    La ruta **se recibe** en vez de derivarse de ``install.resources_dir()``: importar ``install``
    aquí cerraba un ciclo —``install`` importa este módulo para planificar la acción— que CodeQL
    marcó en el PR. Recibirla deja este módulo sin más dependencia del paquete que el catálogo de
    textos (`i18n`), que es lo que lo hace trivial de probar.

    Si la tabla no se puede leer devuelve vacío, y con el catálogo vacío no se toca ningún
    agente: la degradación segura de una escritura es no escribir.
    """
    try:
        text = skill_md.read_text(encoding="utf-8")
    except OSError:
        return []
    return [
        (match.group(1), match.group(2))
        for line in text.splitlines()
        if (match := _CATALOG_ROW_RE.match(line))
    ]


def catalog_block(catalog: list[tuple[str, str]], lang: str | None = None) -> str:
    """El bloque que se inserta en los agentes, ya delimitado, en ``lang`` (por defecto, el
    idioma de este proceso). ``catalog`` sale de la skill del mismo idioma."""
    language = lang or i18n.lang()
    # Solo la inicial en minúscula: un `.lower()` entero convertiría «lint/tests/CI» en
    # «lint/tests/ci» y se comería los acrónimos de la tabla. Se vio en la primera ejecución real.
    listing = ", ".join(f"`{name}` ({what[:1].lower()}{what[1:]})" for name, what in catalog)
    body = i18n.t_lang(
        language,
        "install.agents.catalog",
        n=len(catalog),
        listing=listing,
        rule=i18n.t_lang(language, "install.agents.rule"),
    )
    return f"{CATALOG_BEGIN}\n{body}\n{CATALOG_END}\n"


def normalize_block(text: str) -> str:
    """Forma comparable de un bloque: saltos de línea en LF y sin espacio al final de las líneas.

    Un fichero guardado en CRLF, o un editor que deja espacios al final, no cambian lo que el
    bloque dice; compararlos literalmente daría un aviso perpetuo y una reescritura en cada
    `update` (D12). Vive aquí, y no en `install`, porque este módulo no importa `install` y
    `install` lo importa para el bloque de memoria.
    """
    lines = text.replace("\r\n", "\n").replace("\r", "\n").strip().split("\n")
    return "\n".join(line.rstrip() for line in lines)


def refresh_catalog_block(text: str, block: str, packaged: tuple[str, ...]) -> str | None:
    """Texto con el bloque de catálogo regenerado, o ``None`` si no hay nada que regenerar.

    Lo usa `update` (D12): un subagente que ya trae los marcadores de catálogo los escribió el
    instalador, así que regenerar lo que hay **entre** ellos no necesita `--agents` ni exige que
    el agente declare nuestras tools. Se deja como está si no tiene los dos marcadores, o si su
    bloque coincide, con los saltos de línea normalizados, con el empaquetado de algún idioma
    (``packaged``): un bloque al día no se reescribe nunca. La línea `tools:` no se toca.
    """
    found = _CATALOG_BLOCK_RE.search(text)
    if found is None:
        return None
    if normalize_block(found.group(0)) in {normalize_block(b) for b in packaged}:
        return None
    return text[: found.start()] + block.rstrip("\n") + text[found.end() :]


def is_delegator(text: str) -> bool:
    """True si el agente ya declara nuestras tools. El frontmatter está al principio."""
    return any(
        line.lstrip().startswith("tools:") and ANCHOR in line for line in text.splitlines()[:60]
    )


def _update_tools_line(text: str, catalog: list[tuple[str, str]]) -> tuple[str, list[str]]:
    """Añade a `tools:` las que falten. No reordena ni toca el resto de la línea."""
    lines = text.splitlines(keepends=True)
    for i, line in enumerate(lines[:60]):
        if not line.lstrip().startswith("tools:") or ANCHOR not in line:
            continue
        missing = [
            f"{TOOL_PREFIX}{name}" for name, _ in catalog if f"{TOOL_PREFIX}{name}" not in line
        ]
        if not missing:
            return text, []
        newline = _line_ending(line)
        body = line[: len(line) - len(newline)]
        lines[i] = body + ", " + ", ".join(missing) + newline
        return "".join(lines), missing
    return text, []


def _line_ending(line: str) -> str:
    """The terminator of ``line`` (CRLF, LF or none), so a CRLF file keeps its endings."""
    if line.endswith("\r\n"):
        return "\r\n"
    return "\n" if line.endswith("\n") else ""


def _explicit_tools_index(lines: list[str]) -> int | None:
    """Index of the frontmatter ``tools:`` line with an inline, non-empty list, or ``None``.

    Only the frontmatter counts (between the first two ``---``), so a ``tools:`` that appears in
    the body is never taken. A ``tools:`` with no value, or written as a YAML block list, is not
    added: appending to it would need a rewrite of lines this module does not understand.
    """
    if not lines or lines[0].strip() != "---":
        return None
    for i, line in enumerate(lines[1:60], start=1):
        if line.strip() == "---":
            return None
        if line.startswith("tools:") and line.partition(":")[2].strip():
            return i
    return None


def is_candidate(text: str) -> bool:
    """True si el agente declara `tools:` explícito y todavía no trae nuestras tools (REQ-025).

    Un agente sin `tools:` hereda todas las del hilo principal, MCP incluido: no hay nada que
    añadirle. Uno que ya trae el ancla es un delegador y lo cubre :func:`process`.
    """
    lines = text.splitlines(keepends=True)
    return _explicit_tools_index(lines) is not None and not is_delegator(text)


def add_tools(text: str, catalog: list[tuple[str, str]]) -> tuple[str, list[str]]:
    """Adds our tools to the ``tools:`` of an explicit-tools agent. Nothing else is touched.

    T92, H11: only the ones the line does not name yet. What it returns is what goes to the
    installation state, and `uninstall` removes exactly that: a `local_*` the agent already had
    must not be in it, or uninstalling would take away a tool the user wrote."""
    lines = text.splitlines(keepends=True)
    index = _explicit_tools_index(lines)
    if index is None or not catalog or is_delegator(text):
        return text, []
    line = lines[index]
    present = {part.strip() for part in line.partition(":")[2].split(",")}
    added = [f"{TOOL_PREFIX}{name}" for name, _ in catalog if f"{TOOL_PREFIX}{name}" not in present]
    if not added:
        return text, []
    newline = _line_ending(line)
    lines[index] = line[: len(line) - len(newline)].rstrip() + ", " + ", ".join(added) + newline
    return "".join(lines), added


def is_versioned(path: Path) -> bool:
    """True si el fichero vive dentro de un repositorio git (un `.git` en algún ancestro)."""
    try:
        return any((parent / ".git").exists() for parent in path.resolve().parents)
    except OSError:
        return False


def candidates(
    agents_dir: Path, skill_md: Path | None = None, lang: str | None = None
) -> list[Path]:
    """Agentes que `install --agents` puede tocar si el usuario los elige. Solo lectura.

    Los de `tools:` explícito a los que se podrían añadir las `local_*` y, con ``skill_md``, los
    que ya delegan y cambiarían (tools o catálogo atrasados). T92, H3: estos últimos también se
    eligen; antes se reescribían siempre, aunque nadie los eligiera.
    """
    if not agents_dir.is_dir():
        return []
    catalog = tool_catalog(skill_md) if skill_md is not None else []
    out = []
    for path in sorted(agents_dir.glob("*.md")):
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        if is_candidate(text) or (catalog and process(text, catalog, lang)[0] != text):
            out.append(path)
    return out


def _update_catalog_block(text: str, block: str) -> tuple[str, str | None]:
    """(texto nuevo, acción) con acción en {"replaced", "inserted", None}."""
    if CATALOG_BEGIN in text:
        if CATALOG_END not in text:
            # Marcador de apertura huérfano: reemplazar «hasta el final» arrasaría el fichero.
            return text, None
        new_text = _CATALOG_BLOCK_RE.sub(block.rstrip("\n"), text, count=1)
        return (new_text, "replaced") if new_text != text else (text, None)

    lines = text.splitlines(keepends=True)
    insert_at, seen = None, False
    for i, line in enumerate(lines):
        if _DELEGATION_HEADING_RE.match(line):
            seen = True
            continue
        if seen and _HEADING_RE.match(line):
            insert_at = i
            break
    if not seen:
        # Sin sección de delegación reconocible no se adivina dónde va: se deja el fichero.
        return text, None

    before = lines if insert_at is None else lines[:insert_at]
    after = [] if insert_at is None else lines[insert_at:]
    while len(before) >= 2 and before[-1].strip() == "" and before[-2].strip() == "":
        before.pop()
    if before and before[-1].strip() != "":
        before.append("\n")
    block_lines = block.splitlines(keepends=True) + (["\n"] if after else [])
    return "".join(before + block_lines + after), "inserted"


def process(
    text: str, catalog: list[tuple[str, str]], lang: str | None = None
) -> tuple[str, list[str], str | None]:
    """(texto nuevo, tools añadidas, acción sobre el bloque). Sin catálogo no se toca nada."""
    if not catalog or not is_delegator(text):
        return text, [], None
    text, added = _update_tools_line(text, catalog)
    text, action = _update_catalog_block(text, catalog_block(catalog, lang))
    return text, added, action


def revert(text: str, added: list[str], *, remove_block: bool) -> str:
    """Undoes :func:`process`: the tools it added to ``tools:`` and, if it inserted it, the block.

    ``added`` and ``remove_block`` come from the installation state (REQ-011), so only what
    ``install --agents`` wrote goes away. Anything the user wrote afterwards stays: the tools
    line keeps every other name and the rest of the file is not touched.
    """
    lines = text.splitlines(keepends=True)
    names = set(added)
    for i, line in enumerate(lines[:60]):
        if not line.lstrip().startswith("tools:") or ANCHOR not in line:
            continue
        newline = "\n" if line.endswith("\n") else ""
        if line.endswith("\r\n"):
            newline = "\r\n"
        body = line[: len(line) - len(newline)] if newline else line
        head, _, tools = body.partition(":")
        kept = [part for part in tools.split(",") if part.strip() not in names]
        lines[i] = head + ":" + ",".join(kept) + newline
        break
    text = "".join(lines)
    if remove_block and CATALOG_BEGIN in text and CATALOG_END in text:
        # The block, plus the blank line `_update_catalog_block` put after it.
        text = re.sub(
            re.escape(CATALOG_BEGIN) + r".*?" + re.escape(CATALOG_END) + r"\r?\n(?:\r?\n)?",
            "",
            text,
            count=1,
            flags=re.DOTALL,
        )
    return text


def pending(
    agents_dir: Path,
    skill_md: Path,
    lang: str | None = None,
    pick_names: frozenset[str] | None = None,
) -> list[tuple[Path, str, list[str], str | None]]:
    """Agentes que cambiarían: (ruta, texto nuevo, tools añadidas, acción del bloque).

    ``skill_md`` es la skill del idioma ``lang``, el del bloque que se escribe. ``pick_names`` son
    los ficheros (``nombre.md``) que el usuario eligió (REQ-025). Con una elección (también vacía)
    solo se tocan esos: los de `tools:` explícito reciben las tools y los que ya delegan se ponen
    al día; ninguno más (T92, H3). ``None`` es «no se preguntó» (la API, sin CLI): se ponen al día
    todos los que ya delegan y ningún otro.

    Solo lectura. Un fichero ilegible se salta en vez de tumbar el recorrido: el instalador es
    best-effort sobre ficheros que no escribió él.
    """
    catalog = tool_catalog(skill_md)
    if not catalog or not agents_dir.is_dir():
        return []
    out = []
    for path in sorted(agents_dir.glob("*.md")):
        try:
            original = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        if pick_names is not None and path.name not in pick_names:
            continue
        picked_tools: list[str] = []
        base = original
        if pick_names is not None:
            base, picked_tools = add_tools(original, catalog)
        updated, added, action = process(base, catalog, lang)
        added = picked_tools + added
        if updated != original:
            out.append((path, updated, added, action))
    return out
