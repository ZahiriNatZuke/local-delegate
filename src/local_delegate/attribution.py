"""Quién pidió cada delegación: modelo, hilo y esfuerzo de quien llama (coste-api-y-cuota).

Tres preguntas, y las reglas que varios consumidores necesitan, en un solo sitio:

- **Al momento** (REQ-002, REQ-003): el hook `record_call.py` deja una nota por `tool_use_id`
  con `agent_id`, `agent_type`, `effort` y `transcript_path`; `resolve_call` la lee y busca el
  modelo en la cola del transcript que señala la nota. `current_call` lo hace una vez por
  petición y lo memoriza en el dict que el middleware pone en `clients`.
- **El relleno a posteriori** (REQ-005): la clave de cada línea del log (`file_keys`) y
  los `attribution-AAAAMM.json` (`read_backfill`, `write_backfill`), donde una entrada solo se
  sustituye por otra de cruce mejor. Los `atribucion-AAAAMM.json` de una versión anterior se
  leen mientras no exista el nuevo y siembran el nuevo una sola vez; nunca se reescriben.
- **Lo que no cuenta** (REQ-007) y **cuánto viven los transcripts** (enmienda 1):
  `exclusion_reason` y `cleanup_period_days`.

Solo stdlib. La nota la escribe un hook que no puede importar este módulo, así que su formato vive
en dos sitios y lo ata un test de ida y vuelta (`tests/test_attribution.py`).
"""

from __future__ import annotations

import json
import os
import re
import tempfile
import time
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Any

from . import clients, json_state, legacy_names, pricing
from .resources.hooks import hook_common

#: Una nota de más de diez minutos ya no cuenta (REQ-003).
NOTE_TTL_S = hook_common.NOTE_TTL_S

#: Cuánto del final del transcript se lee como mucho, y en cuánto tiempo (REQ-003).
TAIL_BYTES = 256 * 1024
BUDGET_S = 0.050

#: Clientes que no son Claude: sus delegaciones cuentan como uso, pero no se valoran (REQ-007).
#: Los motivos son valores de máquina (REQ-033): el panel los recibe como claves de
#: `excluded_by_reason` y no los pinta tal cual.
NON_CLAUDE_CLIENTS = {
    clients.CODEX_CLIENT: "not_claude",
    # The read summary of Codex's `codex-tool-guard` hook (#670, `codex_reads.CLIENT_NAME`).
    "local-delegate-codex-read": "not_claude",
}

#: Marks of a client name that is not Claude either, whatever else the name carries: OpenCode's MCP
#: client introduces itself by its product name, and a version or a wrapper may come with it.
NON_CLAUDE_MARKS = ("opencode",)


def non_claude_reason(client: str) -> str | None:
    """`not_claude` for a client known not to be Claude (Codex, OpenCode): its delegations count
    as use, but they are not valued at Claude's API prices."""
    reason = NON_CLAUDE_CLIENTS.get(client)
    if reason is None and any(mark in client.lower() for mark in NON_CLAUDE_MARKS):
        reason = "not_claude"
    return reason


#: `caller_src` of a Codex row whose hook note was found (#669).
CODEX_HOOK_SRC = "codex-hook"

#: Clientes que hacen pruebas y su motivo (REQ-074, REQ-075): `mcp` es el de los scripts del repo
#: (test-windows-out-of-metrics); `probe`, `t` y `mcp-remote-fallback-test` son los de las pruebas a
#: mano; `local-delegate-cli` firma lo que el propio CLI lanza por su cuenta (`doctor`, `benchmark`...).
#: `test_reason` la lee y `doctor` aparta de ella a los clientes de prueba (REQ-070).
TEST_CLIENTS = {
    "mcp": "tests",
    "probe": "tests",
    "t": "tests",
    "mcp-remote-fallback-test": "tests",
    clients.CLI_CLIENT: "tests",
}

#: Clientes cuyas delegaciones no se valoran, con el rótulo del tramo `excluido` (REQ-007). Se
#: conserva como unión de los dos de arriba; la regla vive en `exclusion_reason` y `test_reason`.
EXCLUDED_CLIENTS = {**NON_CLAUDE_CLIENTS, **TEST_CLIENTS}

#: Orden de los cruces del relleno: una entrada solo se sustituye por otra de rango MAYOR (REQ-005).
MATCH_RANK = {"exact": 2, "window": 1, "window+path": 1, "ambiguous": 0, "no_match": 0}

#: `cleanupPeriodDays` por defecto de Claude Code (enmienda 1).
DEFAULT_CLEANUP_DAYS = 30

_BACKFILL_VERSION = 1

#: The two project fields of a row and of a backfill entry (usage-log-project-and-own-repo-exclusion).
PROJECT_FIELDS = ("caller_project", "caller_project_kind")
#: The kinds a row can carry; anything else, or nothing, reads as `unknown` (REQ-022).
PROJECT_KINDS = ("self", "other")
#: The matches of the backfill that are a real cross with the transcript (REQ-007, REQ-008).
REAL_MATCHES = frozenset({"exact", "window", "window+path"})

# The project rules live in `hook_common`, because the hooks cannot import this package.
project_identity = hook_common.project_identity
project_of_session = hook_common.project_of_session


#: REQ-098: the `exclusion_reason` of a call that joined an identical one in flight (`coalesce`).
COALESCED = "coalesced"


# --- Al momento ---------------------------------------------------------------------------------


def _valid_id(tool_use_id: object) -> bool:
    return isinstance(tool_use_id, str) and bool(hook_common.TOOL_USE_ID_PATTERN.match(tool_use_id))


def read_note(tool_use_id: str, *, directory: Path | None = None) -> dict | None:
    """La nota que dejó el hook para ese `tool_use_id`, o `None`. Nunca lanza.

    Una nota ilegible, a medias o de otro id cuenta como «sin nota».
    """
    if not _valid_id(tool_use_id):
        return None
    # Sin directorio explícito, el nombre nuevo y luego el viejo (REQ-012): un hook
    # `anotar_llamada.py` de una versión anterior sigue escribiendo en `local-delegate-llamadas/`.
    bases = (
        [directory]
        if directory is not None
        else [hook_common.call_notes_dir(), hook_common.legacy_call_notes_dir()]
    )
    for base in bases:
        try:
            note = json.loads((base / f"{tool_use_id}.json").read_text(encoding="utf-8"))
        except (OSError, ValueError, TypeError):
            continue
        if isinstance(note, dict) and note.get("tool_use_id") == tool_use_id:
            return note
    return None


def _projects_root() -> Path:
    return Path.home() / ".claude" / "projects"


def _safe_path(path: Path, root: Path) -> Path | None:
    """La ruta resuelta si cuelga de `root` y acaba en `.jsonl`; si no, `None`.

    La nota vive en un temporal que cualquier proceso local puede escribir: sin esta comprobación,
    el daemon abriría el fichero que le dijeran.
    """
    try:
        resolved = path.resolve()
        if resolved.suffix != ".jsonl" or not resolved.is_relative_to(root.resolve()):
            return None
        return resolved
    except (OSError, ValueError, RuntimeError):
        return None


def _transcript_de(note: dict, root: Path) -> Path | None:
    """El transcript donde está el `tool_use`: el del subagente si la nota trae `agent_id`.

    La nota de un subagente trae el `transcript_path` del PRINCIPAL (medido); el suyo es
    `<sesión>/subagents/agent-<agent_id>.jsonl`.
    """
    raw_path = note.get("transcript_path")
    if not isinstance(raw_path, str) or not raw_path:
        return None
    principal = _safe_path(Path(raw_path), root)
    if principal is None:
        return None
    agent = note.get("agent_id")
    if not agent:
        return principal
    if not isinstance(agent, str):
        return None
    return _safe_path(principal.with_suffix("") / "subagents" / f"agent-{agent}.jsonl", root)


def _model_from_line(line: bytes, tool_use_id: str) -> str | None:
    """`message.model` si la línea es la del `tool_use` con ese id; si no, `None`."""
    try:
        data = json.loads(line)
        message = data.get("message") if isinstance(data, dict) else None
        if not isinstance(message, dict):
            return None
        content = message.get("content")
        if not isinstance(content, list):
            return None
        for block in content:
            if (
                isinstance(block, dict)
                and block.get("type") == "tool_use"
                and block.get("id") == tool_use_id
            ):
                model = message.get("model")
                return model if isinstance(model, str) and model else None
    except (ValueError, TypeError):
        return None
    return None


def _find_model(
    path: Path, tool_use_id: str, *, clock: Callable[[], float], opener: Callable[..., Any]
) -> str | None:
    """Busca la línea del `tool_use` de atrás adelante en la cola del transcript.

    Lee como mucho `TAIL_BYTES` y corta al pasar `BUDGET_S` medido con `clock`. Lo que no
    encuentra lo cierra el relleno a posteriori.
    """
    start = clock()
    needle = tool_use_id.encode("ascii")
    try:
        with opener(path, "rb") as stream:
            stream.seek(0, os.SEEK_END)
            size = stream.tell()
            offset = max(0, size - TAIL_BYTES)
            stream.seek(offset)
            tail = stream.read(size - offset)
    except (OSError, ValueError):
        return None
    lines = tail.split(b"\n")
    if offset > 0:
        lines = lines[1:]  # la primera está cortada por la mitad
    for line in reversed(lines):
        if clock() - start > BUDGET_S:
            return None
        if needle not in line:
            continue
        model = _model_from_line(line, tool_use_id)
        if model:
            return model
    return None


def _supports_effort(model: str) -> bool:
    try:
        entry = pricing.entry(model)
    except Exception:
        return True
    return True if entry is None else bool(entry.get("supports_effort", True))


# --- Instrucciones de delegación ajenas (REQ-045) -----------------------------------------------

#: The managed block of `install` in a CLAUDE.md / AGENTS.md: what is inside is ours, not foreign.
_MANAGED_MD = re.compile(r"<!-- local-delegate:begin -->.*?<!-- local-delegate:end -->", re.DOTALL)
#: A mention of the delegation tools (the server name or one of the `local_*` tool names).
_LOCAL_MENTION = re.compile(
    r"local-delegate|mcp__local"
    r"|\blocal_(?:summarize|classify|extract|boilerplate|delegate|lint_summary|commit_msg"
    r"|translate|explain_code|status|describe_image|job)\b"
)
_INSTRUCTION_FILES = ("CLAUDE.md", "AGENTS.md", ".claude/CLAUDE.md")
_INSTRUCTIONS_MAX_BYTES = 256 * 1024
#: The two booleans of a row (REQ-045); neither the text nor a path is ever written.
FOREIGN_FIELDS = ("foreign_instructions", "personal_agent_with_tools")


def _mentions_outside_block(path: Path) -> bool:
    try:
        if not path.is_file() or path.stat().st_size > _INSTRUCTIONS_MAX_BYTES:
            return False
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return False
    return _LOCAL_MENTION.search(_MANAGED_MD.sub("", text)) is not None


def foreign_instruction_flags(note: dict, *, home: Path | None = None) -> dict:
    """`foreign_instructions` and `personal_agent_with_tools` of a call (REQ-045), or `{}`.

    The first is true when a CLAUDE.md or AGENTS.md of the project (its real path, from the head
    of the transcript) or of the user's Claude folder mentions the `local_*` tools OUTSIDE the
    block `install` manages. The second is true when the calling subagent has a personal
    definition (`.claude/agents/<type>.md`) whose `tools:` list names the server. Only booleans:
    no text and no path leaves this function. Observation: it never raises.
    """
    try:
        config = os.environ.get("CLAUDE_CONFIG_DIR", "").strip()
        base = Path(config) if config else (home or Path.home()) / ".claude"
        transcript = note.get("transcript_path")
        # Only a string: `open(5)` would open (and then close) the file descriptor 5.
        cwd = hook_common.transcript_cwd(transcript) if isinstance(transcript, str) else None
        roots = [Path(cwd)] if cwd else []
        foreign = any(
            _mentions_outside_block(root / name) for root in roots for name in _INSTRUCTION_FILES
        ) or _mentions_outside_block(base / "CLAUDE.md")
        flags = {"foreign_instructions": foreign}
        agent_type = note.get("agent_type")
        if note.get("agent_id") and isinstance(agent_type, str) and agent_type:
            payload = {"agent_type": agent_type, "cwd": cwd}
            tools = hook_common._agent_definition_tools(payload) or []
            flags["personal_agent_with_tools"] = any("local-delegate" in t for t in tools)
        return flags
    except Exception:
        # Observation: a failure here loses the two booleans, never the row or the call.
        return {}


#: The values of the `nudge` field of a subagent row (`hook_common.NUDGE_*`).
NUDGE_MODES = ("prompt", "start_only", "off")


def _hook_kind(tool_use_id: str, agent: object) -> str:
    """The `caller_kind` the hook's note gives a Claude Code call (REQ-067): `subagent` with an
    `agent_id`, `mod` when the plugin's mod asked (`toolu_plugin_…`) from the main thread, `main`
    otherwise. A mod row is priced and counted on the main thread (`thread_of`)."""
    if agent:
        return "subagent"
    return "mod" if tool_use_id.startswith(MOD_TOOL_USE_PREFIX) else "main"


def resolve_call(
    tool_use_id: str | None,
    *,
    notes: Path | None = None,
    now: float | None = None,
    clock: Callable[[], float] = time.monotonic,
    opener: Callable[..., Any] = open,
    projects: Path | None = None,
) -> dict:
    """Los campos `caller_*` de una llamada (REQ-003); `{}` si no hay nota vigente.

    `notes` es el directorio de notas (por defecto, el del hook) y `projects` la raíz de la que
    tiene que colgar el transcript (por defecto, `~/.claude/projects`). Nunca devuelve el id de
    sesión ni nada más del transcript que el modelo: de la sesión solo pasa su clave de un solo
    sentido (`caller_session_key`, `hook_common.session_key`).
    """
    if not tool_use_id or not _valid_id(tool_use_id):
        return {}
    note = read_note(tool_use_id, directory=notes)
    if note is None:
        return {}
    if not _note_fresh(note, time.time() if now is None else now):
        return {}

    agent = note.get("agent_id")
    r: dict = {"caller_kind": _hook_kind(tool_use_id, agent), "caller_src": "hook"}
    entry_type = note.get("agent_type")
    if agent and isinstance(entry_type, str) and entry_type:
        r["caller_agent_type"] = entry_type
    effort = note.get("effort")
    if isinstance(effort, str) and effort:
        r["caller_effort"] = effort
    # T76 (REQ-100): how the subagent was nudged, from the note `hook_common.record_call` left.
    nudge = note.get("nudge")
    if agent and nudge in NUDGE_MODES:
        r["nudge"] = nudge
    # The session as its one-way key (REQ-017 of claude-plugin-and-mods), never the id itself.
    key = _note_session_key(note)
    if key is not None:
        r["caller_session_key"] = key
    # The project of the MAIN session (usage-log-project-and-own-repo-exclusion, REQ-004): the
    # note of a subagent also carries the main transcript's path. Its own `try`: the general one
    # of `server._log_event` would save the line but lose every `caller_*` (REQ-006).
    try:
        r.update(project_identity(note.get("transcript_path"), root=projects or _projects_root()))
    except Exception:
        # Silence on purpose: the project is observation, and observing never breaks a tool.
        pass

    r.update(foreign_instruction_flags(note))

    path = _transcript_de(note, projects or _projects_root())
    model = _find_model(path, tool_use_id, clock=clock, opener=opener) if path is not None else None
    if model:
        r["caller_model"] = pricing.normalize_id(model)
        r["caller_src"] = "hook+transcript"
        if "caller_effort" not in r and not _supports_effort(r["caller_model"]):
            r["caller_effort"] = "n/a"  # Haiku 4.5: no admite esfuerzo y no es un dato que falte
    return r


def _note_fresh(note: dict, instant: float) -> bool:
    """Whether the note still counts (REQ-003): younger than `NOTE_TTL_S`, with a readable `ts`."""
    try:
        return instant - float(note["ts"]) <= NOTE_TTL_S
    except (KeyError, TypeError, ValueError):
        return False


def _note_session_key(note: dict) -> str | None:
    """The session's one-way key the note carries (`hook_common.session_key`), or `None`."""
    key = note.get("session_key")
    if isinstance(key, str) and len(key) == 32 and all(c in "0123456789abcdef" for c in key):
        return key
    return None


def is_codex_row(row: dict) -> bool:
    """Whether Codex asked for the delegation of this row (or event): the ONE rule (#669)."""
    return str(row.get("client") or "") == clients.CODEX_CLIENT


def _is_codex_request() -> bool:
    return clients.current_client() == clients.CODEX_CLIENT


def read_codex_note(call_id: str, *, directory: Path | None = None) -> dict | None:
    """The note `codex-mcp-call` left for that Codex call id, or `None`. Never raises."""
    name = hook_common.codex_note_name(call_id)
    if name is None:
        return None
    base = directory if directory is not None else hook_common.call_notes_dir()
    try:
        note = json.loads((base / name).read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError):
        return None
    if (
        isinstance(note, dict)
        and note.get("tool_use_id") == call_id
        and note.get("client") == "codex"
    ):
        return note
    return None


def resolve_codex_call(
    call_id: str | None,
    session_key: str | None,
    *,
    notes: Path | None = None,
    now: float | None = None,
) -> dict:
    """The `caller_*` fields of a Codex call (#669); `{}` when nothing is known.

    The session comes from `_meta.sessionId` (already a one-way key) and, without it, from the
    note. The note of the `codex-mcp-call` hook adds the thread, the agent type and the Codex model
    (as Codex names it: no Claude price applies). Never the effort (Codex does not send it), the
    project nor anything of a transcript.
    """
    r: dict = {}
    key = session_key if _valid_session_key(session_key) else None
    note = read_codex_note(call_id, directory=notes) if call_id else None
    if note is not None and not _note_fresh(note, time.time() if now is None else now):
        note = None
    if note is not None:
        agent = note.get("agent_id")
        r["caller_kind"] = "subagent" if agent else "main"
        r["caller_src"] = CODEX_HOOK_SRC
        entry_type = note.get("agent_type")
        if agent and isinstance(entry_type, str) and entry_type:
            r["caller_agent_type"] = entry_type
        model = note.get("model")
        if isinstance(model, str) and hook_common.CODEX_MODEL_PATTERN.fullmatch(model):
            r["caller_model"] = model
        if key is None:
            key = _note_session_key(note)
    if key is not None:
        r["caller_session_key"] = key
    return r


def _valid_session_key(key: object) -> bool:
    return _note_session_key({"session_key": key}) is not None


def current_session_key() -> str | None:
    """The one-way key of the session behind the request in course, or `None` (issue #442).

    Only the hook's note, never the transcript: `server._inflight_start` asks for it when a
    delegation starts, when the transcript may not carry the call yet, and it must not memoize a
    resolution without the model for the log line written later (`current_call`). For Codex, the
    key of `_meta.sessionId` and, without it, the note of `codex-mcp-call` (#669).
    """
    if _is_codex_request():
        return resolve_codex_call(
            clients.current_tool_use_id(), clients.current_codex_session_key()
        ).get("caller_session_key")
    tool_use_id = clients.current_tool_use_id()
    if not tool_use_id:
        return None
    note = read_note(tool_use_id)
    if note is None or not _note_fresh(note, time.time()):
        return None
    return _note_session_key(note)


def current_call() -> dict:
    """La atribución de la petición en curso, resuelta UNA vez por petición; `{}` fuera de una.

    Se memoriza en el dict que el middleware pone por petición (`clients.request_memory`),
    nunca en el módulo: en el daemon un dict del módulo crecería sin límite.

    A Codex request goes by `resolve_codex_call` (#669): it may know its session without an id.
    """
    tool_use_id = clients.current_tool_use_id()
    if _is_codex_request():
        memo = clients.request_memory()
        slot = f"codex:{tool_use_id}"
        if memo is not None and slot in memo:
            return memo[slot]
        result = resolve_codex_call(tool_use_id, clients.current_codex_session_key())
        if memo is not None:
            memo[slot] = result
        return result
    if not tool_use_id:
        return {}
    memo = clients.request_memory()
    if memo is not None and tool_use_id in memo:
        return memo[tool_use_id]
    result = resolve_call(tool_use_id)
    if memo is not None:
        memo[tool_use_id] = result
    return result


# --- Relleno a posteriori (REQ-005) -------------------------------------------------------------


def file_keys(rows: Iterable[dict]) -> list[str]:
    """La clave de cada línea del log, en el orden del fichero ENTERO.

    `tool_use_id` si la línea lo trae; si no, `ts|tool|ordinal`, con `ordinal` la posición de la
    línea entre las de su misma `(ts, tool)`. El log solo crece por el final, así que una línea
    nueva no cambia la clave de las anteriores. `(ts, tool)` sola repite: `ts` va en segundos y dos
    subagentes llaman a la vez a la misma tool.
    """
    seen: dict[tuple[str, str], int] = {}
    keys: list[str] = []
    for row in rows:
        tool_use_id = row.get("tool_use_id")
        if isinstance(tool_use_id, str) and tool_use_id:
            keys.append(tool_use_id)
            continue
        pair = (str(row.get("ts", "")), str(row.get("tool", "")))
        ordinal = seen.get(pair, 0)
        seen[pair] = ordinal + 1
        keys.append(f"{pair[0]}|{pair[1]}|{ordinal}")
    return keys


def backfill_path(log_dir: Path, month: str) -> Path:
    """`attribution-AAAAMM.json` junto al log: el único que se escribe (REQ-005)."""
    return Path(log_dir) / f"{legacy_names.ATTRIBUTION_FILE_PREFIXES[1]}{month}.json"


def legacy_backfill_path(log_dir: Path, month: str) -> Path:
    """`atribucion-AAAAMM.json`, el de una versión anterior: solo se lee (REQ-006)."""
    return Path(log_dir) / f"{legacy_names.ATTRIBUTION_FILE_PREFIXES[0]}{month}.json"


def _load_entries(path: Path) -> dict[str, dict] | None:
    """Las entradas de un fichero del relleno, ya en el formato nuevo; `None` si no existe.

    Un fichero que existe pero no se lee cuenta como vacío: así no se siembra desde el viejo
    encima de un nuevo dañado.
    """
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return None
    except OSError:
        return {}
    try:
        data = json.loads(text)
    except ValueError:
        return {}
    return _entries_of(data) or {}


def _entries_of(data: object) -> dict[str, dict] | None:
    """Las entradas de un relleno ya parseado, en el formato nuevo; `None` si no tiene la forma."""
    entries = legacy_names.read_key(data, "entries", "entradas") if isinstance(data, dict) else None
    if not isinstance(entries, dict):
        return None
    return {
        k: legacy_names.normalize("attribution", v)
        for k, v in entries.items()
        if isinstance(v, dict)
    }


def _entries_before_merge(
    path: Path, on_damaged: Callable[[Path], None] | None, *, set_aside: bool = True
) -> dict[str, dict] | None:
    """Como `_load_entries`, pero para fundir y reescribir: no toma «no se pudo leer» por vacío.

    `None` si no existe. Si existe y no se lee tras los reintentos, lanza
    `json_state.UnreadableStateError` y no se escribe nada. Si está dañado, se guarda una copia
    (`json_state.set_aside`) y cuenta como vacío, como hasta ahora.
    """
    previous = json_state.read_before_merge(path)
    if not previous.exists:
        return None
    entries = None if previous.damaged else _entries_of(previous.data)
    if entries is None:
        if set_aside:  # el viejo no se reemplaza nunca: no hace falta copia
            copy = json_state.set_aside(path)
            if on_damaged is not None:
                on_damaged(copy)
        return {}
    return entries


def read_backfill(log_dir: Path, month: str) -> dict[str, dict]:
    """Las entradas del relleno de ese mes (`{clave: entrada}`); `{}` si no hay o no se lee.

    Lee `attribution-AAAAMM.json`. Mientras no exista, lee el `atribucion-AAAAMM.json` de una
    versión anterior, traducido al formato nuevo (REQ-006). En cuanto existe el nuevo, el viejo ya
    no se lee: lo que tenía entró en el nuevo al sembrarlo, una sola vez (`write_backfill`).
    """
    entries = _load_entries(backfill_path(log_dir, month))
    if entries is None:
        entries = _load_entries(legacy_backfill_path(log_dir, month))
    return entries or {}


def _rank(entry: dict) -> int:
    return MATCH_RANK.get(str(entry.get("match")), -1)


def _with_project(old_entry: dict, new_entry: dict) -> dict | None:
    """A copy of `old_entry` with the project fields it lacks taken from `new_entry` of the same
    rank, and no other field touched (REQ-007); `None` if there is nothing to add.

    The pair goes together: the hash is only added on its own when the kinds agree, so an entry
    never ends up with a hash of one project and the kind of another.
    """
    kind = new_entry.get("caller_project_kind")
    if kind not in PROJECT_KINDS:
        return None
    if old_entry.get("caller_project_kind") in (None, ""):
        added = {f: new_entry[f] for f in PROJECT_FIELDS if new_entry.get(f) not in (None, "")}
    elif old_entry.get("caller_project_kind") == kind and old_entry.get("caller_project") in (
        None,
        "",
    ):
        added = {"caller_project": new_entry.get("caller_project")}
        if added["caller_project"] in (None, ""):
            return None
    else:
        return None
    return {**old_entry, **added}


def write_backfill(
    log_dir: Path,
    month: str,
    entries: dict[str, dict],
    *,
    on_damaged: Callable[[Path], None] | None = None,
) -> dict[str, dict]:
    """Funde `entries` con lo que ya hay y lo escribe de forma atómica. Devuelve el resultado.

    Una entrada existente no se borra nunca, y solo la sustituye otra de cruce MEJOR
    (`exact` > `window` = `window+path` > `ambiguous` = `no_match`). Si aún no existe
    `attribution-AAAAMM.json`, «lo que ya hay» es el `atribucion-AAAAMM.json` viejo: el nuevo se
    siembra desde él, con la misma regla, y el viejo queda intacto (REQ-006). Se escribe siempre
    en el formato nuevo, también si `entries` llega con claves o valores viejos.

    «Lo que ya hay» se lee sin tomar un fallo por vacío: si el fichero existe y no se puede leer
    (un antivirus que lo tiene abierto más de lo que duran los reintentos), lanza
    `json_state.UnreadableStateError` y el fichero queda como estaba. Uno dañado se copia aparte
    antes de reemplazarlo y se avisa a `on_damaged` con la ruta de la copia.
    """
    merged = _entries_before_merge(backfill_path(log_dir, month), on_damaged)
    if merged is None:
        legacy = legacy_backfill_path(log_dir, month)
        merged = _entries_before_merge(legacy, on_damaged, set_aside=False) or {}
    for key, new_entry in entries.items():
        new_entry = legacy_names.normalize("attribution", new_entry)
        old_entry = merged.get(key)
        if old_entry is None or _rank(new_entry) > _rank(old_entry):
            merged[key] = new_entry
        elif _rank(new_entry) == _rank(old_entry):
            enriched = _with_project(old_entry, new_entry)
            if enriched is not None:
                merged[key] = enriched
    target = backfill_path(log_dir, month)
    target.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporal = tempfile.mkstemp(dir=target.parent, prefix=".", suffix=".tmp")
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
            json.dump(
                {"version": _BACKFILL_VERSION, "entries": merged},
                stream,
                ensure_ascii=False,
                sort_keys=True,
            )
        os.replace(temporal, target)
    except BaseException:
        try:
            os.unlink(temporal)
        except OSError:
            # Limpieza de mejor esfuerzo: si el temporal ya no está o no se puede borrar, se
            # ignora para que el `raise` de abajo propague el error original y no este.
            pass
        raise
    return merged


# --- Lo que no cuenta y cuánto viven los transcripts ---------------------------------------------


def test_reason(row: dict, backfill_entry: dict | None = None) -> str | None:
    """`"tests"` si la fila es una prueba, o `None`. Es la ÚNICA regla de «esto es una prueba»
    (test-windows-out-of-metrics, REQ-004): la aplican el panel entero, `local_status`, el coste, el
    recálculo y los medidores de `scripts/`.

    Es una prueba si la pidió el cliente `mcp` de los scripts, si es de un transcript de banco
    (`bench` en `backfill_entry` o, si no se pasa, en la propia fila ya fundida), o si `fundir` le
    estampó `test_window` porque su `ts` cae en una ventana de prueba.
    """
    reason = TEST_CLIENTS.get(str(row.get("client") or ""))
    if reason:
        return reason
    bench = backfill_entry.get("bench") if isinstance(backfill_entry, dict) else row.get("bench")
    if bench or row.get("test_window"):
        return "tests"
    return None


#: Prefijo del `tool_use_id` de las llamadas que hace el mod del plugin, no el modelo
#: (claude-plugin-and-mods, REQ-015; medido en vivo: vault
#: `investigacion-mods-claude-code-2026-10-21.md` §3).
MOD_TOOL_USE_PREFIX = "toolu_plugin_"


#: The two threads a call is priced and counted on (REQ-008). `cost.THREADS` is this one.
THREADS = ("main", "subagent")

#: `caller_kind` of a row the plugin's mod asked for (REQ-067). Older rows carry `main` and are
#: told apart by the `tool_use_id` prefix only.
MOD_KIND = "mod"


def is_mod_call(row: dict) -> bool:
    """`True` si la delegación la pidió el mod (`caller_kind: mod` o `tool_use_id`
    `toolu_plugin_…`), no el modelo.

    Es la ÚNICA regla (REQ-015): la usan el panel (`web/metrics.py`) y el script de medición
    (`scripts/measure_plugin_adoption.py`). Una llamada del mod es uso: no se aparta del total,
    se cuenta aparte. Una fila vieja sin `caller_kind: mod` se reconoce por el prefijo (REQ-067).
    """
    if row.get("caller_kind") == MOD_KIND:
        return True
    tool_use_id = row.get("tool_use_id")
    return isinstance(tool_use_id, str) and tool_use_id.startswith(MOD_TOOL_USE_PREFIX)


def thread_of(row: dict) -> str | None:
    """`main`, `subagent` or `None`: the ONE rule of the thread a row is priced and counted on
    (REQ-067). A `mod` row is `main` (the mod runs in the main thread, and so it was priced while
    it arrived as `main`); a value outside `THREADS` is `None`, and each reader keeps its own
    answer for that (the valuation's fallback, the recompute skips it)."""
    kind = row.get("caller_kind")
    if kind == MOD_KIND:
        return "main"
    return kind if kind in THREADS else None


def project_kind(row: dict) -> str:
    """`self`, `other` or `unknown`: the ONE rule of the row's project kind. A row without the
    field (older, Codex, the chat) or with another value is `unknown`, never `self` or `other`."""
    kind = row.get("caller_project_kind")
    return kind if kind in PROJECT_KINDS else "unknown"


def caller_column(row: dict) -> str:
    """`codex`, `mod`, `main`, `subagent` or `unknown`: the ONE rule of who asked (REQ-008), in
    this order.

    `codex` first (#669): every row of Codex has its own column, whatever its thread, and a Codex
    `callId` that happens to start with `toolu_plugin_` is still not the mod. Then `mod` (`is_mod_call`:
    `caller_kind: mod` since REQ-067, the `toolu_plugin_` prefix for the older rows that arrived
    with `caller_kind: main`). Then the row's `caller_kind` only if it is real data:
    the row carries `caller_src` (the hook's note), or its `match` is a real cross. The thread
    `cost.merge_row` fills in as a fallback is not data.
    """
    if is_codex_row(row):
        return "codex"
    if is_mod_call(row):
        return "mod"
    kind = row.get("caller_kind")
    if kind in THREADS and (row.get("caller_src") or row.get("match") in REAL_MATCHES):
        return kind
    return "unknown"


def exclusion_reason(row: dict, backfill_entry: dict | None = None) -> str | None:
    """El motivo por el que la delegación no se valora (REQ-007), o `None` si cuenta.

    `not_claude` (Codex, OpenCode) o `tests` (`test_reason`). Las de esos clientes sí cuentan como
    uso en el panel: solo el coste las deja fuera. REQ-098: `coalesced`, a call that joined an identical
    one in flight; the row of the shared work is the one valued.
    """
    return (
        non_claude_reason(str(row.get("client") or ""))
        or test_reason(row, backfill_entry)
        or (COALESCED if row.get("coalesced") else None)
    )


def cleanup_period_days(claude_dir: Path) -> int:
    """`H`: `cleanupPeriodDays` de `claude_dir/settings.json`, o 30 si falta o no es un entero
    positivo (enmienda 1)."""
    try:
        data = json.loads((Path(claude_dir) / "settings.json").read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return DEFAULT_CLEANUP_DAYS
    value = data.get("cleanupPeriodDays") if isinstance(data, dict) else None
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        return DEFAULT_CLEANUP_DAYS
    return value
