"""local-delegate — servidor MCP stdio.

Expone un endpoint LLM local OpenAI-compatible (llama-swap, Ollama, LM Studio, vLLM…)
como herramientas texto->texto para que Claude Code delegue pasos acotados (resumir,
clasificar, extraer, boilerplate) y conserve cuota de la suscripción. Los modelos locales
NO usan tool-calling: el server arma el prompt + guardrails, hace POST al endpoint y
devuelve SOLO texto.

summarize/extract/… pueden leer el archivo del lado del servidor (vía 'path') para que el
input grande NUNCA entre al contexto de Claude.
"""

from __future__ import annotations

import ast
import base64
import contextvars
import email.utils
import functools
import itertools
import json
import math
import os
import re
import signal
import socket
import subprocess
import sys
import threading
import time
from collections.abc import Callable, Collection, Generator, Iterable, Mapping, Sequence
from contextlib import contextmanager, suppress
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, cast

import httpx2
from filelock import FileLock, Timeout
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations

from . import (
    attribution,
    autostart,
    backend_params,
    cancellation,
    chains,
    citations,
    clients,
    coalesce,
    concurrency,
    config,
    cooldown,
    cost,
    cross_fill,
    extensions,
    extract_schema,
    facts,
    failures,
    git_history,
    gpu_contention,
    grounding,
    i18n,
    jobs,
    json_state,
    legacy_names,
    line_check,
    lint_patterns,
    llamaswap_api,
    llamaswap_config,
    locate,
    matrix,
    output_loop,
    pace,
    path_guard,
    polarity,
    questions,
    remote_turn,
    runner_totals,
    secrets_mask,
    sections,
    structured_prefilter,
    switch,
    table_detect,
    test_windows,
    token_source,
    topology,
    transcript_digest,
    turn,
)
from . import budget as call_budget  # REQ-002; `budget` is a local name in several functions
from .version import get_version

# --- Versión del paquete ------------------------------------------------------
# Vive en `version.py`, un módulo hoja que no importa nada del paquete, y este alias se conserva
# porque `daemon`, `web/metrics` y los tests ya lo llaman por aquí. El porqué de sacarlo está en
# el docstring de aquel: el `--version` del CLI necesitaba el mismo dato, y `cli` importando
# `server` cerraba un ciclo (`server.main()` importa `cli` en cuanto hay argumentos).
_get_version = get_version

#: Prefijo de contrato de los errores (no se traduce, REQ-023).
ERROR_PREFIX = "[local-delegate error] "
#: Marcadores de aviso, respaldo y entrada truncada (REQ-010, desde la 0.36.0): valores de
#: máquina en inglés que no cambian con el idioma; el texto que va DETRÁS sí sale del catálogo.
WARNING_MARKER = sections.WARNING_MARKER
FALLBACK_MARKER = "[local-delegate fallback: "
INPUT_TRUNCATED_MARKER = "[local-delegate: input truncated — "


def _machine(value: float, decimals: int | None = 0) -> str:
    """Una cifra de una salida MCP: sin separador de miles y con punto decimal (REQ-026)."""
    return i18n.format_number(value, decimals, machine=True)


# `version=` declara la versión **del paquete**. Sin ella el SDK reporta la suya propia en el
# handshake `initialize`, de modo que un cliente no tenía forma de saber qué local-delegate corre.
#: REQ-027: la descripción del servidor y los títulos de las tools solo en inglés, literales y
#: fuera del catálogo: no dependen de `LOCAL_DELEGATE_LANG` (los ve el cliente MCP, que además
#: los cachea por sesión).
SERVER_DESCRIPTION = (
    "Delegates mechanical text and image tasks to a model, local or paid, through an "
    "OpenAI-compatible endpoint, to save your agent's quota."
)
TOOL_TITLES: dict[str, str] = {
    "local_summarize": "Summarize text or file",
    "local_classify": "Classify into one label",
    "local_extract": "Extract fields as JSON",
    "local_boilerplate": "Generate boilerplate code",
    "local_delegate": "Delegate a generic task",
    "local_lint_summary": "Summarize lint or test output",
    "local_commit_msg": "Draft a commit message",
    "local_translate": "Translate text or file",
    "local_explain_code": "Explain code",
    "local_describe_image": "Describe an image",
    "local_job": "Run a read tool as a background job",
    "local_status": "Local backend diagnostics",
}

mcp = MCPServer(
    "local-delegate",
    title="Local Delegate",
    description=SERVER_DESCRIPTION,
    website_url="https://github.com/ZahiriNatZuke/local-delegate",
    version=_get_version(),
    # El SDK los aplica outermost-first, y el orden es deliberado: «observar primero, habilitar
    # después». Hoy son independientes —el observador solo lee, el otro solo deja el contexto al
    # alcance de las capas de abajo—, pero se fija para que nadie lo cambie creyendo que da igual.
    # El de cancelación (`cancellation.middleware`) va el último, pegado al handler; se añade
    # junto a `_log_cancelled`, que es quien apunta la llamada cancelada.
    middleware=[clients.observe_client, questions.remember_context],
)


def _annotations(title: str, *, writes: bool = False) -> ToolAnnotations:
    """Anotaciones de las tools. Casi todas son de la misma naturaleza; una no.

    `read_only_hint`: por defecto ninguna tool modifica nada del entorno de quien llama. Escriben
    en el log de uso, pero eso es contabilidad interna del propio servidor —lo que alimenta el
    dashboard—, no un efecto sobre los datos del usuario.

    `writes=True` es la excepción, y existe porque `local_boilerplate` **sí** escribe un archivo
    en el disco de quien llama. Anunciarla como read-only sería mentir en el hint que un cliente
    MCP usa para decidir si pide permiso, así que ahí se declara lo que hace de verdad:

    - `destructive_hint=False`: se niega a pisar un archivo existente salvo `overwrite=True`
      explícito, así que la operación por defecto solo crea.
    - `idempotent_hint=False`: repetirla no da lo mismo —el modelo genera otro texto y la segunda
      llamada además choca con el archivo que dejó la primera—.

    Para el resto, esos dos hints se omiten a propósito: el protocolo solo les da sentido cuando
    `read_only_hint` es falso, y ponerlos ahí sería ruido que se contradice con lo anterior.

    `open_world_hint` en falso: el dominio es cerrado y conocido —el endpoint configurado en
    `LOCAL_DELEGATE_BASE_URL` y los archivos bajo las raíces permitidas—. Ninguna tool sale a
    buscar a un mundo abierto, y para un cliente eso es la diferencia entre delegar a tu GPU o a
    algo que puede tocar internet.
    """
    if writes:
        return ToolAnnotations(
            title=title,
            read_only_hint=False,
            destructive_hint=False,
            idempotent_hint=False,
            open_world_hint=False,
        )
    return ToolAnnotations(title=title, read_only_hint=True, open_world_hint=False)


# --- Cliente httpx2 module-level (keep-alive entre delegaciones) -------------
_client: httpx2.Client | None = None
_client_lock = threading.Lock()
_chat_slots = threading.BoundedSemaphore(config.MAX_CONCURRENT_REQUESTS)


# Issue #476: how many calls are waiting for a slot right now, for the saturated queue's message.
class _WaiterCount:
    """A thread-safe count of the calls waiting for a slot."""

    def __init__(self) -> None:
        self._n = 0
        self._lock = threading.Lock()

    def enter(self) -> None:
        with self._lock:
            self._n += 1

    def leave(self) -> None:
        with self._lock:
            self._n -= 1

    def others(self) -> int:
        """How many wait besides the caller (who is counted)."""
        with self._lock:
            return max(0, self._n - 1)


_slot_waiters = _WaiterCount()
# Issue #476 (review): the queue's last sign of life — a backend call that ended, or a slot or a
# turn that changed hands. The saturated-queue limit measures time WITHOUT any of this, not the
# length of the wait: a slow queue that moves never fails the one waiting behind it.
_queue_progress_at = time.monotonic()


def _note_queue_progress() -> None:
    global _queue_progress_at
    _queue_progress_at = time.monotonic()


def _queue_stalled_s(since: float) -> float:
    """Seconds without queue progress, counted from `since` (the start of the wait) at the earliest."""
    return time.monotonic() - max(since, _queue_progress_at)


def _new_client() -> httpx2.Client:
    # REQ-019: solo el plazo de CONEXIÓN baja a 10 s (o al total, si es menor). La espera de carga
    # de un modelo es de lectura y sigue en HTTP_TIMEOUT. Sin esto el kernel decidía: ~21 s en
    # Windows y ~75 s en macOS por cada fallo de la VPN.
    return httpx2.Client(
        timeout=httpx2.Timeout(
            config.HTTP_TIMEOUT,
            connect=min(_connect_timeout_s(), config.HTTP_TIMEOUT),
        ),
        trust_env=False,
    )


def _connect_timeout_s() -> float:
    """Connection deadline: a bit longer for a paid API (DNS and a cold TLS handshake)."""
    if config.backend_is_llamaswap():
        return config.DELEGATION_CONNECT_TIMEOUT
    return max(config.DELEGATION_CONNECT_TIMEOUT, config.PAID_CONNECT_TIMEOUT)


def _get_client() -> httpx2.Client:
    global _client
    if _client is None:
        with _client_lock:
            if _client is None:
                _client = _new_client()
    return _client


#: El cliente propio de UN envío que se puede cortar (una `tools/call`, ver `_send`). Fuera de
#: ahí, `None`: se usa el compartido con keep-alive.
_SEND_CLIENT: contextvars.ContextVar[httpx2.Client | None] = contextvars.ContextVar(
    "local_delegate_send_client", default=None
)


def _cut_client(client: httpx2.Client) -> None:
    """Corta en el acto las conexiones de `client` (un envío cancelado) y lo cierra.

    `close()` solo no basta: en Linux y macOS cerrar un socket no despierta al hilo bloqueado en
    `recv` ni manda el FIN, y el backend seguiría generando. `shutdown` sí, en los tres sistemas;
    llama.cpp ve el cierre y para. El acceso al pool es interno de httpx2/httpcore2: si cambia,
    queda el `close()`.
    """
    try:
        pool = getattr(getattr(client, "_transport", None), "_pool", None)
        for connection in list(getattr(pool, "connections", ()) or ()):
            inner = getattr(connection, "_connection", None)
            stream = getattr(inner, "_network_stream", None)
            sock = stream.get_extra_info("socket") if stream is not None else None
            if isinstance(sock, socket.socket):
                try:
                    sock.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass  # ya cerrado
    except Exception:
        pass  # cortar es una ayuda; el `close()` de abajo va igual
    try:
        client.close()
    except Exception:
        # El hilo del envío puede estar cerrándolo a la vez; si falla, ya no hay nada que cortar.
        pass


# --- Delegaciones en curso (visibilidad multi-proceso vía archivo compartido) ----------------
# El estado vive en LOG_DIR/inflight.json (mismo directorio de datos que el log de uso), no
# solo en memoria: así CUALQUIER proceso MCP que sirva la web (metrics.py) ve las delegaciones
# en curso de TODAS las sesiones de Claude activas en esta máquina, no solo la suya. El
# contador local (_inflight_lock/_inflight_next_id) solo genera ids únicos por proceso; nunca
# toca disco.
_inflight_lock = threading.Lock()
_inflight_next_id = 0
_INFLIGHT_STALE_S = 1800  # red de seguridad: entrada huérfana (proceso muerto a media escritura)
#: Issue #479: the keys of THIS process's delegations that are still running. The TTL above is
#: for orphans; a live one of this process is never dropped, however old: before, a call that
#: went past 1800 s vanished from `/api/inflight` while it still held its place in the turn's
#: queue, and the ones behind it showed a `turn_position` with nobody visible ahead.
_inflight_live: set[str] = set()
#: Completed local calls whose deletion could not be persisted (under _inflight_lock).
_inflight_finished: set[str] = set()


def _call_status(**changes: Any) -> None:
    """Issue #479: the call's phase for the progress heartbeat (`Token.status`). Best-effort."""
    token = cancellation.current()
    if token is None:
        return
    for name, value in changes.items():
        if value is None:
            token.status.pop(name, None)
        else:
            token.status[name] = value


def _inflight_file() -> Path:
    return config.LOG_DIR / "inflight.json"


_STILL_ACTIVE = 259  # GetExitCodeProcess: the process has not exited yet
_ERROR_ACCESS_DENIED = 5
_win_kernel32 = None


def _kernel32():
    """kernel32 of our own, with explicit signatures and `use_last_error` (issue #483).

    A private `WinDLL` rather than `ctypes.windll.kernel32`: the latter is shared by the whole
    process, so setting `argtypes` there would change it for any other caller, and only a library
    loaded with `use_last_error=True` makes `ctypes.get_last_error()` reliable.
    """
    global _win_kernel32
    if _win_kernel32 is None:
        import ctypes
        import ctypes.wintypes

        k32 = ctypes.WinDLL("kernel32", use_last_error=True)  # type: ignore[attr-defined]
        # restype/argtypes explícitos: sin ellos ctypes asume c_int y TRUNCA el HANDLE de
        # 64 bits, con lo que CloseHandle recibe un handle inválido y el daemon acaba
        # filtrando un handle por cada sondeo (el dashboard llama a esto cada 2 s).
        k32.OpenProcess.restype = ctypes.wintypes.HANDLE
        k32.OpenProcess.argtypes = [
            ctypes.wintypes.DWORD,
            ctypes.wintypes.BOOL,
            ctypes.wintypes.DWORD,
        ]
        k32.GetExitCodeProcess.restype = ctypes.wintypes.BOOL
        k32.GetExitCodeProcess.argtypes = [
            ctypes.wintypes.HANDLE,
            ctypes.POINTER(ctypes.wintypes.DWORD),
        ]
        k32.CloseHandle.restype = ctypes.wintypes.BOOL
        k32.CloseHandle.argtypes = [ctypes.wintypes.HANDLE]
        _win_kernel32 = k32
    return _win_kernel32


def _pid_alive_windows(pid: int) -> bool:
    """Issue #483: `OpenProcess` alone is not enough on Windows.

    The process object outlives the process while anyone still holds a handle to it (a parent
    that launched it, an antivirus, a debugger), so `OpenProcess` keeps succeeding on a dead PID
    and its `inflight.json` entries waited the whole `_INFLIGHT_STALE_S`. Only an exit code of
    `STILL_ACTIVE` counts as alive.

    `ERROR_ACCESS_DENIED` on open means the PID exists and belongs to someone we may not query
    (another user, a protected process): a PID that does not exist fails with
    `ERROR_INVALID_PARAMETER` instead. That counts as alive: pruning a live delegation from the
    panel is worse than keeping a dead one until the TTL, which stays as the safety net.
    """
    import ctypes
    import ctypes.wintypes

    k32 = _kernel32()
    handle = k32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
    if not handle:
        return ctypes.get_last_error() == _ERROR_ACCESS_DENIED
    try:
        code = ctypes.wintypes.DWORD()
        if not k32.GetExitCodeProcess(handle, ctypes.byref(code)):
            # Opened but unreadable: it existed a moment ago; the TTL decides, as before #483.
            return True
        # A process that exited with code 259 reads as alive: the TTL covers that rare case.
        return code.value == _STILL_ACTIVE
    finally:
        k32.CloseHandle(handle)


def _pid_alive(pid: int) -> bool:
    """Best-effort: True si el proceso con ese PID sigue vivo. Nunca lanza."""
    if pid == os.getpid():
        return True
    try:
        if sys.platform == "win32":
            return _pid_alive_windows(pid)
        os.kill(pid, 0)
        return True
    except PermissionError:
        # EPERM: the PID exists but belongs to another user; alive, as on Windows (#483).
        return True
    except Exception:
        return False


# La lectura y la escritura atómica viven en `json_state`, compartidas con el estado de
# enfriamiento (F3, tarea 26). Se conservan estos nombres porque el resto del módulo y los tests
# los usan.
_atomic_write_json = json_state.write_json_atomic


_INFLIGHT_LOCK_TIMEOUT_S = 2

#: Warned once per run of broken states: one line in the daemon's error file, not one per delegation.
_inflight_flags = {"broken_warned": False}


def _inflight_mutate(mutate_fn, *, write_on_timeout: bool = True) -> bool:
    """Aplica mutate_fn(dict) al archivo compartido de inflight bajo lock exclusivo.

    Solo escribe si mutate_fn cambió algo: el dashboard sondea cada 2 s y antes reescribía el
    archivo en cada sondeo, generando contención inútil con las delegaciones reales.

    Best-effort como el resto del logging: nunca bloquea ni rompe una delegación. Se escribe
    SIEMPRE con el lock, que se espera `_INFLIGHT_LOCK_TIMEOUT_S` (2 s) como mucho: si no llega,
    se salta la escritura (T86, M-1; una marca que falta se nota menos que una pisada: la de otro
    proceso se perdería, y esperar más frenaba cada alta y baja). Con `write_on_timeout=False`
    (lectura/poda), si no llega, lee y aplica sin escribir. Devuelve True solo si pudo aplicar
    la mutación con el lock (incluido si no hacía falta escribir).

    Un fichero roto (ilegible o que no es un objeto JSON) NO se toma por vacío: no se funde ni se
    reescribe, y queda como está para que alguien lo mire; el daemon deja una línea de aviso. Uno
    de 0 bytes o solo espacios no está roto: es lo que deja una escritura cortada, y se trata como
    ausente (T86, I-1).
    """
    path = _inflight_file()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        try:
            with FileLock(str(path) + ".lock", timeout=_INFLIGHT_LOCK_TIMEOUT_S):
                state = json_state.read_json_state(path)
                if state.broken:
                    if not _inflight_flags["broken_warned"]:
                        _inflight_flags["broken_warned"] = True
                        json_state.warn_broken(
                            path,
                            state.status,
                            "the «in progress» marks are not written until it is fixed or deleted",
                        )
                    return False
                _inflight_flags["broken_warned"] = False
                data = state.data
                before = json.dumps(data, sort_keys=True)
                mutate_fn(data)
                if json.dumps(data, sort_keys=True) != before:
                    _atomic_write_json(path, data)
                return True
        except Timeout:
            if not write_on_timeout:  # read/prune: apply without writing
                mutate_fn(json_state.read_json_state(path).data)
            # else the lock is busy: skip the write
    except OSError:
        pass  # el tracking de inflight es best-effort; jamás rompe una delegación
    return False


def _inflight_start(
    *, tool: str, model: str, source: str, chars_in: int, chunks: int | None = None
) -> int:
    global _inflight_next_id
    with _inflight_lock:
        _inflight_next_id += 1
        entry_id = _inflight_next_id
    pid = os.getpid()
    key = f"{pid}:{entry_id}"
    entry = {
        "tool": tool,
        "model": model,
        "source": source,
        "chars_in": chars_in,
        "started_at": time.time(),
        "pid": pid,
        "backend": config.backend_origin(),
    }
    # REQ-086: an operation run by a background job says which, for the panel's chip.
    job_id = jobs.current_job_id()
    if job_id:
        entry["job"] = job_id
    # Concurrency PC+Mac, step 0: a call that came to this daemon from ANOTHER machine says which
    # (`host`, `host_via`). A local one keeps today's keys: no `host` means this machine.
    with suppress(Exception):
        origin = concurrency.origin_fields()
        if "host_via" in origin:
            entry.update(origin)
    if chunks:
        entry["chunks"] = int(chunks)
        entry["chunk"] = 1
    # Issue #442: which session asked for it, as its one-way key (never the id), so the mod's band
    # of THAT session alone says «delegating». Absent when unknown (no hook note, not Claude Code).
    session_key = _caller_session_key()
    if session_key is not None:
        entry["caller_session_key"] = session_key
    token = cancellation.current()
    if token is not None and token.entry is None:
        # Si la llamada se cancela, su evento de uso sale de aquí (`_log_cancelled`).
        token.entry = {"tool": tool, "model": model, "source": source, "chars_in": chars_in}
        if chunks:
            # Issue #476: an aborted chunked call is logged with the pieces it announced.
            token.entry["pieces"] = int(chunks)

    def _add(data: dict) -> None:
        data[key] = entry

    with _inflight_lock:
        _inflight_live.add(key)
    _call_status(chunks=int(chunks) if chunks else None, chunk=1 if chunks else None)
    _inflight_mutate(_add)
    return entry_id


def _caller_session_key() -> str | None:
    """The asking session's one-way key, or `None`. Observation: it never breaks a delegation."""
    try:
        from . import attribution

        return attribution.current_session_key()
    except Exception:
        return None


def _inflight_progress(entry_id: int, chunk: int) -> None:
    """Marca en qué trozo va una delegación por chunks (visible en el panel 'En curso').

    A new piece is back in the map phase: it drops any `phase` left by a retry (issue #454).
    """
    key = f"{os.getpid()}:{entry_id}"
    _call_status(chunk=int(chunk), phase=None)
    _entry_beat_set(key, chunk=int(chunk), phase=None)

    def _update(data: dict) -> None:
        entry = data.get(key)
        if isinstance(entry, dict):
            entry["chunk"] = int(chunk)
            entry.pop("phase", None)

    _inflight_mutate(_update)


def _inflight_parts(entry_id: int, part: int | None, parts: int | None) -> None:
    """Publish (or, with `None`, clear) which part of a chunk split again is being sent.

    Decision of 2026-10-30: the chunk total (`chunks`) stays the chunks of the document; a chunk
    split again (a cut output or a context overflow) says apart how far its split has got, as
    «chunk 3/4 · split in 3 · part 2». `parts` counts the parts known so far of THAT chunk: it grows when a
    part is split again. Best-effort, like the other inflight updates.
    """
    key = f"{os.getpid()}:{entry_id}"
    clear = part is None or parts is None
    part = None if clear else int(cast(int, part))
    parts = None if clear else int(cast(int, parts))
    _call_status(part=part, parts=parts)
    _entry_beat_set(key, part=part, parts=parts)

    def _update(data: dict) -> None:
        entry = data.get(key)
        if not isinstance(entry, dict):
            return
        if clear:
            entry.pop("part", None)
            entry.pop("parts", None)
        else:
            entry["part"] = part
            entry["parts"] = parts

    _inflight_mutate(_update)


class _ChunkParts:
    """How far the split of ONE chunk has got: the part in sending order and the parts known.

    Split in `k`, a chunk has `k` parts; a part split again in `k` adds `k - 1`. Each part that
    comes back moves the position on, so the next send shows the next number: it never goes back
    and never passes the parts. Nothing is published for a chunk that is not split. The log does
    not see this: `pieces` and `chunks` stay the chunks announced and the backend calls.
    """

    def __init__(self, entry_id: int) -> None:
        self.entry_id = entry_id
        self.part = 1
        self.parts = 0
        self._shown: tuple[int, int] | None = None

    def split(self, k: int) -> None:
        """The piece being sent (the chunk, or one of its parts) is split in `k` parts."""
        if k < 2:
            return
        self.parts = k if self.parts == 0 else self.parts + k - 1
        self._publish()

    def next_part(self) -> None:
        """A part of the split is about to be sent."""
        self._publish()

    def done(self) -> None:
        """A piece came back without being split again: the next send is the next part."""
        if self.parts:
            self.part += 1

    def end(self) -> None:
        """The split of the chunk is over (or the next chunk starts): the parts go."""
        if self._shown is not None:
            _inflight_parts(self.entry_id, None, None)
        self.part, self.parts, self._shown = 1, 0, None

    def _publish(self) -> None:
        shown = (min(self.part, self.parts), self.parts)
        if shown != self._shown:
            self._shown = shown
            _inflight_parts(self.entry_id, *shown)


_INFLIGHT_PHASES = frozenset({"map", "reduce", "retry"})


def _inflight_phase(entry_id: int, phase: str) -> None:
    """Publish the phase of a chunked delegation for the panel (issue #454). Best-effort.

    `map` (the default, stored as absence), `reduce` (reduce and regroup: combining the pieces)
    or `retry` (a truncated piece being split again).
    """
    if phase not in _INFLIGHT_PHASES:
        return
    key = f"{os.getpid()}:{entry_id}"
    _call_status(phase=None if phase == "map" else phase)
    _entry_beat_set(key, phase=phase)

    def _update(data: dict) -> None:
        entry = data.get(key)
        if not isinstance(entry, dict):
            return
        if phase == "map":
            entry.pop("phase", None)
        else:
            entry["phase"] = phase

    _inflight_mutate(_update)


def _inflight_local_wait(entry_id: int, reason: str | None) -> None:
    """Publica (o, con `None`, borra) la espera DENTRO de local-delegate de una delegación.

    REQ-022: mientras una llamada espera aquí —hoy, plaza en `_chat_slots`— el panel la pinta «en
    cola local» y no «esperando turno», que es de llama-swap. El motivo entra como argumento para
    que otra espera local futura (el turno por grupo de `daemon-reparte-el-backend`) reutilice
    esto sin tocar el panel: un motivo que el panel no conoce se pinta tal cual.
    """
    key = f"{os.getpid()}:{entry_id}"
    _call_status(wait=reason)

    def _update(data: dict) -> None:
        entry = data.get(key)
        if not isinstance(entry, dict):
            return
        if reason is None:
            entry.pop("local_wait", None)
            entry.pop("local_wait_since", None)
        else:
            # Issue #547: when this wait began, so the panel shows how long it has waited. A wait
            # that goes on (another reason, or the same again) keeps its start.
            entry.setdefault("local_wait_since", time.time())
            entry["local_wait"] = reason

    _inflight_mutate(_update)


def _inflight_in_backend(entry_id: int, held: bool) -> None:
    """Publish whether a delegation holds a `_chat_slots` place right now (issue #477).

    Written by `_slot`: `True` while the call is at the backend, `False` once it lets the place go.
    The key stays at `False` between calls, so `inflight_snapshot` can tell an operation that
    already reached the backend (between its pieces) from one that never did. Best-effort.
    """
    key = f"{os.getpid()}:{entry_id}"
    _entry_beat_set(key, in_backend=bool(held))

    def _update(data: dict) -> None:
        entry = data.get(key)
        if isinstance(entry, dict):
            entry["in_backend"] = bool(held)

    _inflight_mutate(_update)


#: Concurrency PC+Mac, lot 4 (REQ-022): per inflight key of THIS process, what the remote turn's
#: heartbeat publishes (`in_backend`, `chunk`, `phase`). In memory, so the heartbeat thread never
#: reads `inflight.json`. Under `_inflight_lock`; gone with the entry (`_inflight_end`).
_entry_beat: dict[str, dict[str, Any]] = {}


def _entry_beat_set(key: str, **changes: Any) -> None:
    with _inflight_lock:
        if key not in _inflight_live:
            return  # a late update after `_inflight_end` never brings the state back
        state = _entry_beat.setdefault(key, {})
        for name, value in changes.items():
            if value is None:
                state.pop(name, None)
            else:
                state[name] = value


def _beat_state(entry_id: int) -> dict[str, Any]:
    """What the remote turn's heartbeat says of ONE delegation of this process (REQ-022).

    `in_backend` (it holds a place and is at the backend), `waiting_backend` (`{model: state}` of
    the models llama-swap has while one of its sends waits, lot 1; `True` without detail),
    `chunk` and `phase`.
    """
    key = f"{os.getpid()}:{entry_id}"
    with _inflight_lock:
        state = dict(_entry_beat.get(key, {}))
        waits = _backend_waits.get(key)
        union: dict[str, str] = {}
        if waits:
            for photo in waits.values():
                union.update(photo)
    if waits:
        state["waiting_backend"] = union or True
    return state


#: Concurrency PC+Mac, lot 1 (REQ-001): per inflight key, the sends that wait for llama-swap to
#: switch models, as `{send number: {other model: state}}`. The file holds the same; this copy
#: gives the progress heartbeat the union without reading the file. Under `_inflight_lock`.
_backend_waits: dict[str, dict[int, dict[str, str]]] = {}
_send_numbers = itertools.count(1)


def _backend_wait_loaded(waits: Iterable[dict[str, str]]) -> list[str]:
    """The models that block a wait (REQ-003): `ready` or `starting`, sorted, without repeats."""
    names = {m for w in waits for m, s in w.items() if s in ("ready", "starting")}
    return sorted(names)


def _inflight_backend_wait(entry_id: int, send_no: int, models: dict[str, str] | None) -> None:
    """Mark (or, with `None`, unmark) ONE send of a delegation as waiting inside llama-swap.

    Concurrency PC+Mac, lot 1 (REQ-001/002). Written by that send's `concurrency.SendWatch`: it
    touches only its own sub-key of `backend_wait`, so two sends of the same entry (pieces in
    parallel) never clear each other. `models` are the OTHER models `/running` had. Best-effort.
    """
    key = f"{os.getpid()}:{entry_id}"
    sub = str(int(send_no))
    with _inflight_lock:
        waits = _backend_waits.setdefault(key, {})
        if models is None:
            waits.pop(int(send_no), None)
        else:
            waits[int(send_no)] = dict(models)
        if not waits:
            _backend_waits.pop(key, None)
        loaded = _backend_wait_loaded(waits.values()) if waits else None
    _call_status(backend_wait=loaded)

    def _update(data: dict) -> None:
        entry = data.get(key)
        if not isinstance(entry, dict):
            return
        current = entry.get("backend_wait")
        current = dict(current) if isinstance(current, dict) else {}
        if models is None:
            current.pop(sub, None)
        else:
            current[sub] = dict(models)
        if current:
            entry["backend_wait"] = current
        else:
            entry.pop("backend_wait", None)

    _inflight_mutate(_update)


#: The values of `state` in `/api/inflight` (issue #477; `waiting_backend`, concurrency lot 1).
INFLIGHT_STATES = ("running", "retrying", "queued", "waiting_backend")


def _inflight_state(entry: dict) -> str:
    """`running`, `retrying`, `waiting_backend` or `queued` for one `inflight.json` entry.

    From the real wait and slot, never from the phase's text (issue #477): a call waiting for its
    turn or for a place (`local_wait`) is `queued`; one that never got to the backend (no
    `in_backend` key yet) too. Otherwise it is at the backend or between two of its pieces:
    `waiting_backend` while one of its sends waits for llama-swap to switch models (`backend_wait`,
    REQ-001), also during a retry (issue #508); `retrying` while a cut piece is split again
    (`phase: "retry"`); `running` the rest.
    """
    if entry.get("local_wait") or "in_backend" not in entry:
        return "queued"
    # Issue #508: the wait goes first. A send of a split piece that waits for llama-swap is
    # waiting, not retrying: «retrying» blames the piece's size for what is a model switch.
    if entry.get("backend_wait"):
        return "waiting_backend"
    if entry.get("phase") == "retry":
        return "retrying"
    return "running"


def _inflight_turn(entry_id: int, in_use: Iterable[str] | None, position: int | None) -> None:
    """Publica (o, con `None`, borra) los datos de una espera de turno (REQ-008).

    `turn_in_use` (modelos de `activos`) y `turn_position` (puesto en la cola) son datos aparte:
    no deciden ninguna fila del panel. Lo que decide la fila es `local_wait: "turn"`, que escribe
    `_inflight_local_wait`, el ayudante de siempre.
    """
    key = f"{os.getpid()}:{entry_id}"
    if in_use is None:
        _call_status(position=None, in_use=None)
    else:
        in_use = tuple(in_use)  # read twice: here and in `_update`
        _call_status(position=int(position or 0), in_use=in_use)

    def _update(data: dict) -> None:
        entry = data.get(key)
        if not isinstance(entry, dict):
            return
        if in_use is None:
            entry.pop("turn_in_use", None)
            entry.pop("turn_position", None)
        else:
            entry["turn_in_use"] = list(in_use)
            entry["turn_position"] = int(position or 0)

    _inflight_mutate(_update)


def _inflight_end(entry_id: int) -> None:
    key = f"{os.getpid()}:{entry_id}"

    def _remove(data: dict) -> None:
        data.pop(key, None)

    saved = False
    try:
        saved = _inflight_mutate(_remove)
    finally:
        # Issue #479: whatever the file write does, the call is no longer live: a key left here
        # would keep its entry safe from the orphan TTL for as long as the process runs.
        with _inflight_lock:
            _inflight_live.discard(key)
            if saved:
                _inflight_finished.discard(key)
            else:
                _inflight_finished.add(key)
            _backend_waits.pop(key, None)
            _entry_beat.pop(key, None)


# --- Entries under a given key (concurrency PC+Mac, lot 3: remote operations, REQ-014) -------
# A remote operation has no entry id of this process: its key is `remote:<host>/<op>`, chosen by
# the lease table (`turn_leases`). Same file, same lock and same `_inflight_live` as the rest.


def _inflight_put(key: str, entry: dict) -> None:
    """Write `entry` under `key`, live (safe from the orphan TTL) until `_inflight_drop`."""
    with _inflight_lock:
        _inflight_live.add(key)

    def _add(data: dict) -> None:
        data[key] = dict(entry)

    _inflight_mutate(_add)


def _inflight_patch(key: str, changes: dict[str, Any]) -> None:
    """Set the fields of `changes` on the entry `key`; a `None` value removes that field.

    Without an entry (already dropped), nothing: a late update never brings an entry back.
    """

    def _update(data: dict) -> None:
        entry = data.get(key)
        if not isinstance(entry, dict):
            return
        for name, value in changes.items():
            if value is None:
                entry.pop(name, None)
            else:
                entry[name] = value

    _inflight_mutate(_update)


def _inflight_drop(key: str) -> None:
    """The entry `key` leaves the file and stops being live. Idempotent."""

    def _remove(data: dict) -> None:
        data.pop(key, None)

    try:
        _inflight_mutate(_remove)
    finally:
        with _inflight_lock:
            _inflight_live.discard(key)


def inflight_snapshot() -> list[dict]:
    """Delegaciones en curso de TODOS los procesos MCP activos, con `elapsed_s`.

    Lee/limpia el archivo compartido de inflight (ver _inflight_mutate). Descarta entradas
    huérfanas (TTL vencido o proceso ya muerto) en la misma pasada, así no hace falta un hilo
    de housekeeping aparte. Usada por /api/inflight (web de métricas).
    """
    now = time.time()
    result: list[dict] = []
    finished: frozenset[str] = frozenset()

    def _collect_and_prune(data: dict) -> None:
        nonlocal finished
        result.clear()  # el fallback sin lock puede reejecutar esta función
        with _inflight_lock:
            live = frozenset(_inflight_live)
            finished = frozenset(_inflight_finished)
        stale = []
        for key, v in data.items():
            if not isinstance(v, dict):
                stale.append(key)
                continue
            started_at = v.get("started_at", 0)
            if not isinstance(started_at, int | float):
                stale.append(key)
                continue
            age = now - started_at
            pid = v.get("pid")
            # #777: a missed deletion can leave a live PID. Only prune calls known to have
            # completed; unknown entries still follow the age/process checks from #479.
            if key not in live and (
                key in finished
                or age > _INFLIGHT_STALE_S
                or (pid is not None and not _pid_alive(pid))
            ):
                stale.append(key)
                continue
            entry = {
                "id": key,
                "tool": v.get("tool"),
                "model": v.get("model"),
                "source": v.get("source"),
                "chars_in": v.get("chars_in"),
                "backend": v.get("backend"),
                "elapsed_s": round(age, 1),
            }
            if v.get("chunks"):
                entry["chunks"] = v.get("chunks")
                entry["chunk"] = v.get("chunk")
                # The part of a chunk split again, only while it lasts (`_ChunkParts`).
                if v.get("part") and v.get("parts"):
                    entry["part"] = v.get("part")
                    entry["parts"] = v.get("parts")
                # Issue #454: reduce/retry, so the panel does not stay on «piece n/n».
                if v.get("phase"):
                    entry["phase"] = v.get("phase")
            # REQ-022: la espera DENTRO de local-delegate, solo cuando la hay. Sin copiarla aquí
            # el panel no la vería nunca, aunque esté escrita en el fichero.
            if v.get("local_wait"):
                entry["local_wait"] = v.get("local_wait")
                # Issue #547: how long this wait has lasted, apart from the call's `elapsed_s`.
                since = v.get("local_wait_since")
                if isinstance(since, int | float):
                    entry["wait_s"] = round(max(0.0, now - since), 1)
            # REQ-008: con qué modelos y en qué puesto espera turno. Datos aparte, solo cuando están.
            if "turn_in_use" in v:
                entry["turn_in_use"] = v.get("turn_in_use")
            if "turn_position" in v:
                entry["turn_position"] = v.get("turn_position")
            # Concurrency PC+Mac, lot 1 (REQ-001): the union of the sends that wait inside
            # llama-swap, as `{other model: state}`; only while one waits.
            waits = v.get("backend_wait")
            if isinstance(waits, dict) and waits:
                union: dict[str, str] = {}
                for photo in waits.values():
                    if isinstance(photo, dict):
                        union.update({str(m): str(s) for m, s in photo.items()})
                entry["backend_wait"] = union
            # Issue #477: running / retrying / waiting_backend / queued, from the wait and slot.
            entry["state"] = _inflight_state(v)
            if (
                entry["state"] == "queued"
                and v.get("local_wait") == "turn"
                and "turn_position" in v
            ):
                entry["queue_position"] = v.get("turn_position")
            # Issue #442: the asking session's key, only when known. `/api/inflight` uses it to
            # tell a session its own delegations and never hands it out.
            if v.get("caller_session_key"):
                entry["caller_session_key"] = v.get("caller_session_key")
            # Concurrency PC+Mac, step 0: which machine asked, only when known (old entries).
            for origin_key in ("host", "host_via"):
                if v.get(origin_key):
                    entry[origin_key] = v.get(origin_key)
            # REQ-086: the background job that runs the operation, only for one (`local_job`).
            if v.get("job"):
                entry["job"] = v.get("job")
            result.append(entry)
        for key in stale:
            data.pop(key, None)

    # write_on_timeout=False: sondear el panel jamás debe reescribir el archivo con una
    # foto vieja; si hay contención se pospone la poda al siguiente sondeo.
    if _inflight_mutate(_collect_and_prune, write_on_timeout=False):
        with _inflight_lock:
            _inflight_finished.difference_update(finished)
    result.sort(key=lambda e: -e["elapsed_s"])
    return result


# --- Helpers ----------------------------------------------------------------
class InputError(ToolError, ValueError):
    """Issue #552: the caller's arguments are wrong, and the message says how to fix them.

    The SDK hands the client the text of a `ToolError` only; any other exception becomes a bare
    `Error executing tool <name>`, so a plain `ValueError` hid every `mcp.input.*` message. Raise
    this for input validation only (the text is for the caller): an internal failure stays a
    plain exception and stays masked. Still a `ValueError`, so code and tests that catch one keep
    working.
    """


def _utcnow() -> datetime:
    return datetime.now(UTC)


def _current_log_path() -> Path:
    """Archivo de log activo: fijo si LOCAL_DELEGATE_LOG está seteado, si no rota por mes UTC."""
    if not config.log_rotation_enabled():
        return config.usage_log()
    return config.LOG_DIR / f"usage-{_utcnow():%Y%m}.jsonl"


def _check_protected(path: str, mode: str) -> None:
    """Reject a protected path (credentials; autostart/executable config when writing).

    Runs ALWAYS, with or without `LOCAL_DELEGATE_ALLOWED_DIRS`, and before anything is read or
    any model is called: see `path_guard` for the list and why it exists.
    """
    denial = path_guard.check(path, mode)
    if denial is None:
        return
    kind = i18n.t(f"mcp.input.protected_kind.{denial.kind}")
    key = "mcp.input.protected_read" if mode == path_guard.READ else "mcp.input.protected_write"
    raise InputError(i18n.t(key, kind=kind, rule=denial.rule, path=path))


def _check_path(path: str, mode: str) -> None:
    """Every tool path goes through here: the protected list first, then `ALLOWED_DIRS` and, for a
    read, the policy files that govern it (REQ-019)."""
    _check_protected(path, mode)
    _check_allowed_dir(path)
    if mode == path_guard.READ:
        _enforce_policy(path, _policy_decision(path))


#: The tool call in course with its `path` already decided, so that it is asked, and audited, once.
#: Only the wrapper of the call guards sets it.
_CALL_POLICY: contextvars.ContextVar[tuple[str, str, extensions.PolicyDecision] | None] = (
    contextvars.ContextVar("local_delegate_call_policy", default=None)
)


def _policy_decision(path: str) -> extensions.PolicyDecision:
    known = _CALL_POLICY.get()
    if known is not None and known[1] == path:
        return known[2]
    return extensions.decide(path, tool=known[0] if known else "", origin="mcp")


def _backend_is_own() -> bool:
    """May a `local_only` file go to the backend? Only if somebody declared it as their own: what
    `auto` finds out from the host may be a proxy to a paid API that nobody declared.

    `LOCAL_DELEGATE_BACKEND_KIND=llama-swap` does it (a team server with a public domain too), or
    `LOCAL_DELEGATE_BACKEND_ORIGIN=local` for one on loopback. A declared `remote` origin denies.
    """
    if config.BACKEND_ORIGIN_OVERRIDE == "remote":
        return False
    return config.backend_declared_llamaswap() or (
        config.BACKEND_ORIGIN_OVERRIDE == "local" and _backend_on_loopback()
    )


def _enforce_policy(path: str, decision: extensions.PolicyDecision) -> None:
    """Raises if `decision` stops the read. In `report` it never does: its event is already out."""
    if decision.mode != "enforce" or decision.action == "allow":
        return
    if decision.action == "local_only" and _backend_is_own():
        return
    key = "local_only" if decision.action == "local_only" else "block"
    raise InputError(
        i18n.t(
            f"extensions.policy.{key}",
            source=decision.source or "-",
            rule=decision.rule or "-",
            path=path,
        )
    )


def _check_allowed_dir(path: str) -> None:
    """Si LOCAL_DELEGATE_ALLOWED_DIRS está seteado, rechaza rutas fuera de esas raíces."""
    if not config.ALLOWED_DIRS:
        return
    resolved = Path(path).resolve()
    if not any(resolved.is_relative_to(root) for root in config.ALLOWED_DIRS):
        roots = "; ".join(str(r) for r in config.ALLOWED_DIRS)
        raise InputError(i18n.t("mcp.input.outside_allowed", roots=roots, path=path))


def _refuse_guarded_target(target: str) -> None:
    """Raises for a target no tool of ours writes. Asked before the inference and again right
    before the file is opened: a link put there meanwhile must not be followed."""
    if extensions.is_policy_file(target):
        # REQ-019: a model never writes the rules that hold it, whatever their mode says.
        raise InputError(i18n.t("extensions.policy.target", target=target))
    guarded = extensions.decide_config_write(target, tool="local_boilerplate", origin="mcp")
    if guarded.action == "block":
        # Nor what turns the policy gate off, nor what an extension keeps (its role, its audit
        # log): the gate of the clients leaves our own tools to the server.
        raise InputError(i18n.t("extensions.state.target", target=target))
    _check_path(target, path_guard.WRITE)


def _validate_target(target: str, overwrite: bool) -> Path:
    """Valida la ruta de salida ANTES de gastar backend. Devuelve el Path ya resuelto.

    El orden importa: si el destino es inválido se falla sin llamar al modelo. Al revés se
    pagaría la inferencia para tirar el resultado, que es el peor de los dos errores posibles.

    Exige ruta **absoluta** porque el servidor corre con su propio directorio de trabajo —el del
    daemon, no el de quien llama—, así que una ruta relativa aterrizaría en un sitio que nadie
    eligió. Y se niega a pisar lo que ya está salvo permiso explícito.
    """
    if not target or not target.strip():
        raise InputError(i18n.t("mcp.input.target_required"))
    p = Path(target)
    if not p.is_absolute():
        raise InputError(i18n.t("mcp.input.target_not_absolute", target=target))
    _refuse_guarded_target(target)
    if p.is_dir():
        raise InputError(i18n.t("mcp.input.target_is_dir", target=target))
    # `mkdir(parents=True)` would fail only after the inference was paid: a file standing where a
    # directory has to be is known now.
    for ancestor in p.parents:
        if ancestor.is_file():
            raise InputError(
                i18n.t("mcp.input.target_ancestor_is_file", target=target, ancestor=str(ancestor))
            )
    if p.exists() and not overwrite:
        raise InputError(i18n.t("mcp.input.target_exists", target=target))
    return p


def _write_target(p: Path, content: str, *, event: dict, overwrite: bool = False) -> str:
    """Escribe el contenido y devuelve el recibo corto, que es lo único que entra al contexto.

    `event` es la fila en curso ya fundida (`cost.in_flight_row`): el recibo dice los caracteres
    y los tokens de **Claude** que no entraron (REQ-035).

    `_validate_target` ya miró `exists()`, pero ANTES de una inferencia que puede durar minutos:
    si alguien crea el archivo entretanto, abrirlo con `"w"` lo truncaría sin avisar. Por eso,
    sin `overwrite`, la creación es exclusiva (`"x"`) y un archivo aparecido a destiempo da el
    mismo error de «ya existe». Con `overwrite` se abre con `"w"` sobre el destino, como siempre:
    así se sigue el symlink en vez de sustituirlo, se conservan permisos y enlaces duros, un
    archivo de solo lectura sigue fallando, y en Windows se puede escribir aunque otro proceso
    (IDE, vigilante, antivirus) lo tenga abierto, cosa que un `os.replace` no permite.
    """
    # Salto final garantizado: `_post_chat` y `_strip_fences` hacen `.strip()`, así que el texto
    # llega aquí sin él y el archivo saldría sin newline al final — cosa que la mitad de los
    # linters marca y que ensucia el diff de la primera línea que alguien añada después.
    if content and not content.endswith("\n"):
        content += "\n"
    # The inference may have taken minutes: what the path leads to is asked again.
    _refuse_guarded_target(str(p))
    p.parent.mkdir(parents=True, exist_ok=True)
    # newline explícito: el separador del archivo generado no debe depender de en qué sistema
    # operativo corra el daemon.
    try:
        fh = open(p, "w" if overwrite else "x", encoding="utf-8", newline="\n")  # noqa: SIM115
    except FileExistsError:
        raise InputError(i18n.t("mcp.input.target_exists", target=p)) from None
    with fh:
        fh.write(content)
    receipt = i18n.t(
        "mcp.receipt.written",
        path=p,
        lines=_machine(content.count("\n")),
        chars=_machine(len(content)),
    )
    if config.FEEDBACK_ENABLED:
        tokens = claude_tokens(len(content), kind="output", event=event)
        receipt += i18n.t("mcp.receipt.written_tokens", tokens=_machine(tokens))
    return receipt


# Techo simbólico para leer una entrada COMPLETA: las tools de reducción deciden después si
# el contenido cabe en el modelo o si toca map-reduce, y para eso necesitan el texto entero.
_NO_TRUNCATE = 2**31


#: #672: the encoding a `path` input of the operation in course was read with, when it was not
#: UTF-8 (`"utf-16"`, `"cp1252"`, `"latin-1"`), or `None`. `_read_input` sets it on every call,
#: so a value never outlives the read that produced it; the tools turn it into a notice.
_INPUT_ENCODING: contextvars.ContextVar[str | None] = contextvars.ContextVar(
    "local_delegate_input_encoding", default=None
)

#: #753: the values of secret-named assignments of the `path` input of the operation in course
#: (`secrets_mask.source_values`), or `None` when it has no `path`. `_read_input` sets it on every
#: call; `_hides_source_secrets` reads it to hide them in what the tool hands back.
_SOURCE_SECRETS: contextvars.ContextVar[frozenset[str] | None] = contextvars.ContextVar(
    "local_delegate_source_secrets", default=None
)

#: #672: byte order marks that say, without guessing, that a file is UTF-16 (PowerShell 5 writes
#: redirected output that way). Checked before UTF-8, which would fail on the NUL bytes.
_UTF16_BOMS = (b"\xff\xfe", b"\xfe\xff")


#: #693: signatures of binary formats a text tool cannot read, and whether each is an image (the
#: error then points to `local_describe_image`). Checked on the first bytes, whatever the extension.
_BINARY_SIGNATURES: tuple[tuple[bytes, str, bool], ...] = (
    (b"\x89PNG\r\n\x1a\n", "PNG", True),
    (b"\xff\xd8\xff", "JPEG", True),
    (b"GIF87a", "GIF", True),
    (b"GIF89a", "GIF", True),
    (b"%PDF-", "PDF", False),
    (b"PK\x03\x04", "ZIP", False),
    (b"PK\x05\x06", "ZIP", False),
    (b"\x1f\x8b", "gzip", False),
    (b"7z\xbc\xaf\x27\x1c", "7z", False),
)
#: #693: how many leading bytes the share of control bytes is measured on, and the share above
#: which a file is binary. By share, not by one byte: a log may carry a stray BEL or form feed.
_BINARY_SAMPLE = 64 * 1024
_BINARY_CONTROL_SHARE = 0.10
#: Review of #709: the share of NUL bytes in the sample above which a file is binary (UTF-16 text
#: without BOM is ~50 %, an executable far above 1 %), and the fewest control bytes that make a
#: file binary. Before, one NUL anywhere in a 50 MB log, or one BEL in a 4-byte file, refused it.
_BINARY_NUL_SHARE = 0.01
_BINARY_MIN_CONTROLS = 8
#: C0 control bytes that no text carries: all but backspace (the overstrike of `man` and `less`
#: output, `N\x08NA\x08A`, review of #709), tab, line feed, vertical tab, form feed, carriage
#: return and ESC (the colours of a CLI log, `\x1b[31m`).
_BINARY_CONTROLS = frozenset(range(0x20)) - {0x08, 0x09, 0x0A, 0x0B, 0x0C, 0x0D, 0x1B} | {0x7F}


def _binary_kind(raw: bytes) -> tuple[str, bool] | None:
    """#693: why `raw` is not text, as `(reason, is_image)`, or `None` for text.

    A known signature first (an image goes to `local_describe_image`), then, in the first 64 KiB,
    more than 1 % of NUL bytes (no text carries them, but UTF-16 does, so a file with its BOM is
    text) or more than 10 % of control bytes (and at least `_BINARY_MIN_CONTROLS`). By share: a
    log may carry a stray NUL or BEL. Before, any byte decoded as Latin-1 (#672), and
    `local_extract` on a JPEG went to the model in 6 chunks to answer every field `null`.
    """
    for signature, kind, image in _BINARY_SIGNATURES:
        if raw.startswith(signature):
            return kind, image
    if raw[:4] == b"RIFF" and raw[8:12] == b"WEBP":
        return "WebP", True
    if raw.startswith(_UTF16_BOMS):
        return None
    sample = raw[:_BINARY_SAMPLE]
    if not sample:
        return None
    if sample.count(0) / len(sample) > _BINARY_NUL_SHARE:
        return "nul", False
    controls = sum(1 for byte in sample if byte in _BINARY_CONTROLS)
    if controls >= _BINARY_MIN_CONTROLS and controls / len(sample) > _BINARY_CONTROL_SHARE:
        return "control", False
    return None


def _reject_binary(raw: bytes, path: str) -> None:
    """#693: raise `InputError` when the bytes read from `path` are not text (`_binary_kind`)."""
    found = _binary_kind(raw)
    if found is None:
        return
    kind, image = found
    if image:
        raise InputError(i18n.t("mcp.input.binary_image", path=path, kind=kind))
    if kind in {"nul", "control"}:
        raise InputError(i18n.t(f"mcp.input.binary_{kind}", path=path))
    raise InputError(i18n.t("mcp.input.binary_format", path=path, kind=kind))


def _decode_input_bytes(raw: bytes) -> tuple[str, str | None]:
    """The text of `raw` and the encoding it was read with when it was not UTF-8 (#672).

    Before, every file was decoded as UTF-8 with `errors="replace"`: a Latin-1 file lost its `²`,
    `³` and accents to U+FFFD with no notice, and the check of the summary against that text took
    what the file does hold for invented. Now UTF-8 is tried strictly; a UTF-16 file with its BOM
    is read as UTF-16; anything else falls back to Windows-1252 (Latin-1 plus the `€`, `…`, quotes
    of 0x80-0x9F, what Windows tools write), and to Latin-1, which decodes any byte, for the five
    bytes Windows-1252 leaves undefined. Line ends are normalized as `read_text` did.
    """
    candidates: tuple[tuple[str, str | None], ...]
    if raw.startswith(_UTF16_BOMS):
        candidates = (("utf-16", "utf-16"),)
    else:
        candidates = (("utf-8", None), ("cp1252", "cp1252"), ("latin-1", "latin-1"))
    for codec, label in candidates:
        try:
            decoded = raw.decode(codec)
        except UnicodeDecodeError:
            continue
        return decoded.replace("\r\n", "\n").replace("\r", "\n"), label
    # A UTF-16 BOM over an odd or broken body: what was done before, U+FFFD and all.
    text = raw.decode("utf-8", errors="replace").replace("\r\n", "\n").replace("\r", "\n")
    return text, None


def _input_encoding_notice() -> str:
    """#672: the warning line for a `path` input that was not UTF-8, or `""`."""
    encoding = _INPUT_ENCODING.get()
    if encoding is None:
        return ""
    return f"{WARNING_MARKER}{i18n.t('mcp.warning.input_not_utf8', encoding=encoding)}]"


def _with_citations(summary: str, content: str, path: str | None) -> str:
    """T65, REQ-083: the summary closed with the block «Data with their line» (by program).

    Only an input read by `path` has lines to cite; `LOCAL_DELEGATE_CITATIONS=0` turns it off.
    """
    if not path or not citations.enabled():
        return summary
    block = citations.summary_block(summary, content)
    # Before the savings receipt, which stays the last paragraph of every tool's answer.
    return _before_receipt_lines(summary.rstrip(), block) if block else summary


def _transcript_notice(before: Callable[[str, bool], str], note: str) -> Callable[[str, bool], str]:
    """T68, REQ-088: `before`, then the closing warning that the transcript was condensed."""

    def _notice(text: str, truncated: bool) -> str:
        return _with_notice(before(text, truncated), note)

    return _notice


def _with_input_encoding_notice(result: str) -> str:
    """#672: `result` with the encoding notice on top; an error keeps its prefix first."""
    notice = _input_encoding_notice()
    if not notice or result.startswith(ERROR_PREFIX):
        return result
    return f"{notice}\n{result}"


def _with_input_encoding_meta(meta: dict) -> dict:
    """#672: `local_extract` metadata with the encoding, in its own key and appended to
    `warning` (as #497 does: an earlier warning keeps its exact text). Also on an error.
    """
    encoding = _INPUT_ENCODING.get()
    if encoding is None:
        return meta
    notice = i18n.t("mcp.warning.input_not_utf8", encoding=encoding)
    previous = meta.get("warning")
    return {
        **meta,
        "input_encoding": encoding,
        "warning": f"{previous}; {notice}" if previous else notice,
    }


def _file_size(p: Path, path: str) -> int:
    """`p.stat().st_size`; a file gone between `is_file()` and `stat()` is `InputError` (T86, M-5)."""
    try:
        return p.stat().st_size
    except OSError:
        raise InputError(i18n.t("mcp.input.missing_file", path=path)) from None


def _probe_len(text: str | None, path: str | None) -> int:
    """Size used to pick the role before reading: the file's, or the text's.

    The folder control (`_check_path`) runs BEFORE any `is_file()` or `stat()` on the path, so a
    denied path is never touched.
    """
    if path:
        _check_path(path, path_guard.READ)
        p = Path(path)
        if p.is_file():
            return _file_size(p, path)
    return len(text or "")


def _read_input(text: str | None, path: str | None, max_chars: int) -> tuple[str, bool, int]:
    """Devuelve (contenido, truncado, raw_len). Si viene 'path', lo lee server-side.

    #672: la codificación con que se leyó (si no era UTF-8) queda en `_INPUT_ENCODING`.
    #693: un fichero binario da `InputError` aquí, antes de cualquier llamada al modelo; es el
    único lector de `path` de las tools de texto, así que el control vale para todas.
    """
    _INPUT_ENCODING.set(None)
    _SOURCE_SECRETS.set(None)
    if path:
        _check_path(path, path_guard.READ)
        p = Path(path)
        if not p.is_file():
            raise InputError(i18n.t("mcp.input.missing_file", path=path))
        if config.MAX_INPUT_MB > 0:
            size = _file_size(p, path)
            if size > config.MAX_INPUT_MB * 1024 * 1024:
                raise InputError(
                    i18n.t(
                        "mcp.input.file_too_large",
                        size=_machine(size / 1024 / 1024, 1),
                        max=config.MAX_INPUT_MB,
                    )
                )
        raw = p.read_bytes()
        _reject_binary(raw, path)
        content, encoding = _decode_input_bytes(raw)
        _INPUT_ENCODING.set(encoding)
        _SOURCE_SECRETS.set(secrets_mask.source_values(content))
    elif text is not None:
        content = text
    else:
        raise InputError(i18n.t("mcp.input.text_or_path"))
    raw_len = len(content)
    truncated = raw_len > max_chars
    if truncated:
        content = content[:max_chars] + "\n[...contenido truncado...]"
    return content, truncated, raw_len


def _truncation_prefix(content: str, truncated: bool, raw_len: int) -> str:
    """Aviso visible cuando _read_input truncó la entrada (antes era un truncado silencioso)."""
    if not truncated:
        return ""
    counts = i18n.t(
        "mcp.receipt.input_truncated_counts",
        processed=_machine(len(content)),
        total=_machine(raw_len),
    )
    return f"{INPUT_TRUNCATED_MARKER}{counts}]\n"


def _append_log_line(log_path: Path, line: str) -> None:
    """Escribe una línea al log con lock de archivo (Desktop + Code escribiendo a la vez).

    Si no se consigue el lock en 1s, escribe igual sin él (best-effort: nunca bloquea ni
    rompe la tool por contención).
    """
    lock = FileLock(str(log_path) + ".lock", timeout=1)
    try:
        with lock, log_path.open("a", encoding="utf-8") as f:
            f.write(line)
    except Timeout:
        with log_path.open("a", encoding="utf-8") as f:
            f.write(line)


#: Cuanto vale una nota de bloqueo. Pasado ese rato, la delegacion ya no se le atribuye: el agente
#: hizo otra cosa por el camino y contarla seria inflar la adopcion.
BLOCK_WINDOW_S = 600.0


def _recent_block_id(path: str) -> str | None:
    """El identificador del bloqueo que provoco esta lectura, si lo hubo.

    Las notas las deja el hook (`hook_common.record_block`), que es stdlib pura y no puede
    importar este modulo: el formato vive en dos sitios y por eso hay un test de ida y vuelta que
    escribe con el hook y lee con esto. Es la misma cautela que el espejo JS del panel.

    Nunca lanza: perder la correlacion estropea una medicion, romper la tool estropea el trabajo.
    """
    try:
        from .resources.hooks import hook_common
    except ImportError:
        return None
    try:
        digest = hook_common.path_digest(path)
    except (OSError, ValueError):
        return None
    # El nombre nuevo y el viejo (REQ-012): un hook de una version anterior puede seguir
    # instalado y escribiendo en `local-delegate-bloqueos.jsonl`. Gana la nota mas reciente.
    lines: list[str] = []
    for notes in (hook_common.block_notes_path(), hook_common.legacy_block_notes_path()):
        try:
            lines += notes.read_text(encoding="utf-8").splitlines()
        except (OSError, ValueError):
            continue

    now = _utcnow().timestamp()
    best: tuple[float, str] | None = None
    for line in lines:
        try:
            note = json.loads(line)
            ts = float(note["ts"])
            fresh = note["sha"] == digest and now - ts <= BLOCK_WINDOW_S
            if fresh and (best is None or ts >= best[0]):
                best = (ts, str(note["id"]))
        except (ValueError, KeyError, TypeError):
            continue
    return best[1] if best else None


# --- Espera frente a lentitud (daemon-reparte-el-backend, REQ-024 a REQ-028) -----------------


def _timings_of(data: Any) -> dict | None:
    """Los `timings` de una respuesta de llama-server, o `None` si no vienen (REQ-024)."""
    timings = data.get("timings") if isinstance(data, dict) else None
    return dict(timings) if isinstance(timings, dict) else None


def _timing_sum(timed: Sequence[dict], key: str) -> float | None:
    """La suma de `key` sobre las llamadas con `timings`; `None` si a alguna le falta el dato.

    Un `timings` incompleto omite los campos que dependen de él, nunca los da a medias.
    """
    total = 0.0
    for timings in timed:
        value = timings.get(key)
        if isinstance(value, bool) or not isinstance(value, int | float) or value < 0:
            return None
        total += float(value)
    return total


#: La velocidad normal por modelo (REQ-025): una sola referencia, sin tramos (T3). Se siembra una
#: vez por origen de la siembra (el mes en curso y el anterior, o el log fijo entero) y se alimenta
#: con cada evento.
_pace_lock = threading.Lock()


@dataclass
class _PaceCache:
    """La siembra vigente: de dónde salió y sus referencias (`None` hasta la primera)."""

    entry: tuple[tuple[str, Path], pace.References] | None = None


_pace_cache = _PaceCache()


def _pace_source() -> tuple[str, Path]:
    """De dónde se siembra: el directorio de logs rotados, o el fichero del log fijo."""
    if config.log_rotation_enabled():
        return ("rotated", Path(config.LOG_DIR))
    return ("fixed", Path(config.usage_log()))


def _pace_references() -> pace.References:
    """Las referencias del proceso, sembradas la primera vez que hacen falta (aclaración T14).

    Van atadas a lo que se siembra: si cambia (otro `LOCAL_DELEGATE_LOG_DIR`, otro
    `LOCAL_DELEGATE_LOG`, o un test con su `tmp_path`), se siembran de nuevo desde ahí.
    """
    source = _pace_source()
    with _pace_lock:
        if _pace_cache.entry is not None and _pace_cache.entry[0] == source:
            return _pace_cache.entry[1]
        references = pace.References()
        kind, location = source
        if kind == "rotated":
            pace.seed_from_log(references, location, _utcnow())
        else:
            # Log fijo: no hay meses que leer, se siembra con el fichero entero.
            try:
                references.seed(location.read_text(encoding="utf-8", errors="replace").splitlines())
            except Exception:
                pass  # sembrar es una mejora: sin siembra, la ventana se llena con los eventos
        _pace_cache.entry = (source, references)
        return references


def _slowness_fields(
    attempts: Sequence[Attempt],
    *,
    model: str,
    latency_ms: int,
    ok: bool,
    tokens_in: int | None,
    tokens_out: int | None,
    local_backend: bool,
) -> dict[str, Any]:
    """Los campos de espera y ritmo de un evento (REQ-024 a REQ-026). Puede lanzar: lo envuelve
    `_log_event` (REQ-028).

    `inference_ms` y `wait_ms` suman **todas** las llamadas reales de la operación, saltos
    incluidos; una llamada sin `timings` (un timeout, un 500) cuenta entera como espera. Los ritmos
    (`tok_s`, `prefill_tok_s`) salen solo de las llamadas del modelo **del evento**, el que
    respondió: con un salto, mezclar la velocidad de dos modelos daría un `slow` falso y
    contaminaría la ventana del respaldo (aclaración T14). Sin `timings` en ninguna llamada, `{}`:
    los campos se omiten, nunca valen 0. La referencia se mide **antes** de registrar el evento,
    para que una llamada no se compare consigo misma.
    """
    timed = [a.timings for a in attempts if isinstance(a.timings, dict)]
    if not timed:
        return {}
    fields: dict[str, Any] = {}
    prompt_ms = _timing_sum(timed, "prompt_ms")
    predicted_ms = _timing_sum(timed, "predicted_ms")
    if prompt_ms is not None and predicted_ms is not None:
        inference_ms = round(prompt_ms + predicted_ms)
        fields["inference_ms"] = inference_ms
        fields["wait_ms"] = max(0, int(latency_ms) - inference_ms)
    own = [a.timings for a in attempts if a.model == model and isinstance(a.timings, dict)]
    if own:
        own_predicted_ms = _timing_sum(own, "predicted_ms")
        own_predicted_n = _timing_sum(own, "predicted_n")
        if own_predicted_n is not None and own_predicted_ms:
            fields["tok_s"] = round(own_predicted_n * 1000 / own_predicted_ms, 2)
        own_prompt_ms = _timing_sum(own, "prompt_ms")
        own_prompt_n = _timing_sum(own, "prompt_n")
        if own_prompt_n is not None and own_prompt_ms:
            fields["prefill_tok_s"] = round(own_prompt_n * 1000 / own_prompt_ms, 2)
    if ok and "tok_s" in fields and tokens_out is not None:
        fields.update(
            _pace_references().measure(
                model,
                fields["tok_s"],
                tokens_in,
                threshold=config.SLOW_THRESHOLD,
                tokens_out=tokens_out,
            )
        )
    if fields.get("slow") and local_backend:
        from .web import sysinfo

        ram = sysinfo.ram_stats()
        if ram and ram.get("free_gb") is not None:
            fields["free_ram_mb"] = round(float(ram["free_gb"]) * 1024)
    return fields


def _describe_pace() -> str:
    """REQ-027: la velocidad de referencia de cada modelo y cuántas muestras la forman."""
    rows = _pace_references().summary()
    if not rows:
        return i18n.t("mcp.status.pace.none")
    parts = []
    for row in rows:
        median = row["median"]
        speed = (
            f"{_machine(median, 1)} tok/s"
            if median is not None
            else i18n.t("mcp.status.pace.no_reference")
        )
        parts.append(
            i18n.t("mcp.status.pace.model", model=row["model"], speed=speed, samples=row["samples"])
        )
    return i18n.t("mcp.status.pace.line", parts="; ".join(parts))


#: The `model` of a usage row the program answered alone (`program_only`, #687): no model ran.
PROGRAM_MODEL = "program"


def _log_event(
    *,
    tool: str,
    model: str,
    source: str,
    chars_in: int,
    chars_out: int,
    latency_ms: int,
    ok: bool,
    chars_out_raw: int | None = None,
    error: str | None = None,
    finish_reason: str | None = None,
    tokens_in: int | None = None,
    tokens_out: int | None = None,
    truncated_in: bool = False,
    truncated_out: bool = False,
    raw_len: int | None = None,
    path: str | None = None,
    json_schema: str | None = None,
    chunks: int | None = None,
    pieces: int | None = None,
    input_unit: str = "chars",
    output_to_file: bool = False,
    model_requested: str | None = None,
    fallback_reason: str | None = None,
    fallback_class: str | None = None,
    fallback_detail: str | None = None,
    error_class: str | None = None,
    num_sections: int | None = None,
    focus: bool = False,
    connection_failure: str | None = None,
    read_timeout_cause: str | None = None,
    read_timeout_load_ms: int | None = None,
    read_timeout_piece: int | None = None,
    turn_wait_ms: int | None = None,
    turn: str | None = None,
    turn_yields: int | None = None,
    remote_turn: str | None = None,
    routing: str | None = None,
    affinity_foreign_flight: int | None = None,
    affinity_failed: bool | None = None,
    affinity_dropped: str | None = None,
    affinity_dropped_class: str | None = None,
    attempts: Sequence[Attempt] = (),
    steps: Sequence[dict] | None = None,
    backend_params: dict | None = None,
    backend_params_rejected: bool = False,
    reasoning_skipped: str | None = None,
    cancel_reason: str | None = None,
    slot_wait_ms: int | None = None,
    exception_type: str | None = None,
    concurrency_trace: dict | None = None,
    role_reason: str | None = None,
    program_only: bool = False,
    coalesced: bool = False,
) -> None:
    """Escribe una línea JSONL en el log activo (rotado por mes o fijo). Nunca rompe una tool.

    `program_only` (#687): the program answered the call by itself, with no backend call. The row
    then carries `program_only: true` and `model: PROGRAM_MODEL`, and `_accounting` gives it 0
    backend calls; its reading server-side counts as any other with `path`.

    Los campos del respaldo (F3, REQ-013) son aditivos: `model` sigue siendo el modelo que
    RESPONDIÓ, así que un evento sin salto se escribe igual que antes y el histórico se lee igual.

    `attempts` son las llamadas reales de la operación: de sus `timings` salen la espera, la
    inferencia y el ritmo (REQ-024 a REQ-026), y de sus `reasoning_chars` el del evento (REQ-018).

    `backend_params`, `backend_params_rejected` and `reasoning_skipped` (REQ-018) come from
    `_backend_params_log_fields`; like `reasoning_chars`, each one is omitted when it does not apply.
    """
    try:
        rec: dict = {
            "ts": _utcnow().isoformat(timespec="seconds"),
            "tool": tool,
            "model": model,
            "source": source,  # "path" = leído server-side (no entró al contexto de Claude)
            "chars_in": int(chars_in),
            "chars_out": int(chars_out),
            "latency_ms": int(latency_ms),
            "ok": bool(ok),
            # dónde corrió la INFERENCIA: "local" (backend en esta máquina) o "remote"
            # (p. ej. esta Mac usando el llama-swap de la PC). El MCP y la lectura de 'path'
            # son siempre locales; esto separa el cómputo, no el origen del archivo.
            "backend": config.backend_origin(),
            "backend_host": config.backend_host(),
            # La versión del paquete (desde F1). REQ-041 decide con ella la frontera de medición
            # (`scripts/measurement_boundaries.py`): era el `package_version` propuesto por la spec.
            "v": _get_version(),
            # The same version under the name the P-4 cut reads (REQ-054): `scripts/measure_cooldown.py`
            # keeps the rows of a version lower than 0.57.0; a row without it is older and counts.
            "version": _get_version(),
        }
        # REQ-087: a row written by a background job (`local_job`) carries its id. The job adds no
        # row of its own, so a job counts once, as the tool it ran.
        job_id = jobs.current_job_id()
        if job_id:
            rec["job"] = job_id
        # Concurrency PC+Mac, step 0: the machine of origin on every entry, and the operation's
        # phases and backend observations (`concurrency.Trace`) when it went through the backend.
        with suppress(Exception):
            rec.update(concurrency.origin_fields())
        if concurrency_trace:
            rec["concurrency"] = concurrency_trace
        # Quién pidió la delegación. Sin esto el panel no puede distinguir un mes de smoke tests
        # de un mes de trabajo real: es el hueco que dejó la medición de adopción del 3-ago, donde
        # las 20 líneas de una prueba sólo se separaron cruzando a mano contra los transcripts.
        # Se omite cuando no hay identidad (benchmark, arranque, cliente que no manda clientInfo):
        # una firma inventada sería peor que ninguna. Y va envuelto porque el logging entero es
        # best-effort y observar no puede romper una tool.
        try:
            caller = clients.current_client()
        except Exception:
            caller = None
        if caller:
            rec["client"] = caller
        # REQ-018: the user an extension's authenticator resolved; without one there is no field.
        user = clients.current_user()
        if user:
            rec["user"] = user
        # Quién pidió la delegación por dentro: el `tool_use_id` que manda Claude Code y, con la
        # nota del hook y la cola del transcript, el modelo, el hilo y el esfuerzo de quien llama
        # (coste-api-y-cuota, REQ-001 y REQ-003). Su propio `try ... except Exception`: el general
        # de abajo solo atrapa `OSError`, y un fallo de la resolución no puede llevarse la línea
        # ni salir de esta función. Nunca se escribe el id de sesión.
        try:
            tool_use_id = clients.current_tool_use_id()
            if tool_use_id:
                rec["tool_use_id"] = tool_use_id
            # Codex (#669) may bring its session without a call id: it resolves either way.
            if tool_use_id or caller == clients.CODEX_CLIENT:
                from . import attribution

                rec.update(attribution.current_call())
        except Exception:
            # Silencio intencionado: la atribución es observación. Si falla, la línea se escribe
            # igual sin esos campos; registrar aquí podría fallar otra vez, y observar nunca
            # puede romper la tool que se está anotando.
            pass
        # `chunks` es el número REAL de llamadas al backend, no el de trozos: una operación
        # troceada gasta la GPU N veces y esta es la única huella que queda de ello. Se omite
        # cuando vale 1, así que quien agregue debe leerlo como `chunks or 1`.
        if program_only:
            rec["program_only"] = True
        if coalesced:
            # REQ-098: this call joined an identical one in flight and did no backend work of its
            # own; the work's row counts it once (`coalesce`, `_accounting`).
            rec["coalesced"] = True
        if chunks is not None and chunks > 1:
            rec["chunks"] = int(chunks)
            # Issue #454: the pieces announced to the panel, next to the calls (`chunks`), so
            # «3 pieces · 4 calls» can be told apart. Only on chunked events.
            if pieces is not None and pieces >= 1:
                rec["pieces"] = int(pieces)
        # `chars_in` no siempre son caracteres de texto: en local_describe_image son BYTES de un
        # binario, y estimar tokens dividiéndolos entre 4 da un número disparatado (×46 medido).
        # Solo se escribe cuando NO es texto, para no engordar cada línea del log.
        if input_unit != "chars":
            rec["input_unit"] = input_unit
        if error is not None:
            rec["error"] = error
        if finish_reason is not None:
            rec["finish_reason"] = finish_reason
        if tokens_in is not None:
            rec["tokens_in"] = int(tokens_in)
        if tokens_out is not None:
            rec["tokens_out"] = int(tokens_out)
        if truncated_in:
            rec["truncated_in"] = True
        if truncated_out:
            rec["truncated_out"] = True
        if raw_len is not None:
            rec["raw_len"] = int(raw_len)
        # What the model generated, in characters, BEFORE the post-processing (`_strip_think`,
        # `sections.complete`) and the notices; summed over the calls of a chunked operation.
        # Never the text (the usage log keeps no content). Without it httpcore2 (B2d-2) could not
        # be diagnosed: ~2000 tokens generated and 752 chars delivered, with no way to tell
        # whether they went in the cut, in degenerate whitespace or in hidden reasoning.
        if chars_out_raw is not None:
            rec["chars_out_raw"] = int(chars_out_raw)
        # Una llamada cancelada (`error: "cancelled"`): por qué. `notification` (el cliente mandó
        # `notifications/cancelled`), `disconnect` (cortó la conexión) o `aborted` (se cerró la
        # sesión u otra cancelación del SDK).
        if cancel_reason is not None:
            rec["cancel_reason"] = cancel_reason
        # Issue #476: an aborted call — how long it waited for a slot (only if it waited) and,
        # for an unexpected error, the exception's type (never its message: it may carry content).
        if slot_wait_ms is not None and slot_wait_ms > 0:
            rec["slot_wait_ms"] = int(slot_wait_ms)
        if exception_type is not None:
            rec["exception_type"] = exception_type
        # B2e: each step of a chunked operation (map, regroup, reduce) with what it generated and
        # why it stopped, never its text. Without it a summary that lost something could not tell
        # whether a chunk note had already dropped it or whether the reduce was cut.
        if steps:
            rec["steps"] = [
                {
                    "kind": str(s["kind"]),
                    "chars_out": int(s["chars_out"]),
                    "finish_reason": s.get("finish_reason"),
                    # #455: a step cut by `length` and replaced by its split retry.
                    **({"retried": True} if s.get("retried") else {}),
                }
                for s in steps
            ]
        # REQ-018: the per-role parameters the operation carried (`source` only lists the keys
        # from the variable), how much it reasoned over every real call (failed ones included;
        # never the text), and whether the backend refused the parameters (REQ-015) or a call
        # went without reasoning because it did not fit in the context (REQ-023).
        if backend_params is not None:
            rec["backend_params"] = backend_params
        reasoning_chars = sum(a.reasoning_chars or 0 for a in attempts)
        if reasoning_chars > 0:
            rec["reasoning_chars"] = reasoning_chars
        costs = [a.cost for a in attempts if a.cost is not None]
        if costs:
            rec["backend_cost"] = round(sum(costs), 8)
        if backend_params_rejected:
            rec["backend_params_rejected"] = True
        if reasoning_skipped is not None:
            rec["reasoning_skipped"] = reasoning_skipped
        if source == "path" and path is not None:
            rec["path"] = path
            # Si esta lectura viene de un bloqueo del hook, el evento se queda con su
            # identificador. Es lo que convierte «se ofrecio» y «se acepto» en dos numeros
            # comparables sin cruzar dos logs a mano.
            block_id = _recent_block_id(path)
            if block_id:
                rec["block_id"] = block_id
        if json_schema is not None:
            rec["json_schema"] = json_schema
        # La SALIDA se escribió a un archivo, así que tampoco entró al contexto de quien llama.
        # Se omite cuando es falso: es el caso de casi todos los eventos y engordaría el log.
        if output_to_file:
            rec["output_to_file"] = True
        # Hubo salto: qué modelo se pidió y por qué respondió otro. Es lo que deja a una medición
        # saber si la contaminó un swap ajeno (REQ-013).
        if model_requested is not None:
            rec["model_requested"] = model_requested
        if fallback_reason is not None:
            rec["fallback_reason"] = fallback_reason
        if fallback_class is not None:
            rec["fallback_class"] = fallback_class
        if fallback_detail is not None:
            rec["fallback_detail"] = fallback_detail
        # La clase del fallo como causa propia: una de configuración tiene que verse para que
        # alguien la arregle (REQ-019).
        if error_class is not None:
            rec["error_class"] = error_class
        # Por qué no se pudo conectar (REQ-017): `dns`, `connect_timeout`… Solo en los
        # `connect_error`, para no engordar cada línea; `error` sigue siendo `connect_error`.
        if connection_failure is not None:
            rec["connection_failure"] = connection_failure
        # Concurrency PC+Mac, lot 1 (REQ-005): why a `read_timeout` happened, only when known.
        if read_timeout_cause is not None:
            rec["read_timeout_cause"] = read_timeout_cause
        # Issue #572: where a `read_timeout`'s deadline went, only when known: the model load seen
        # inside it, and the piece of a chunked operation that ran out (0: the reduce), with the
        # pieces announced, which `chunks` leaves out when the first call already failed.
        if read_timeout_load_ms is not None:
            rec["read_timeout_load_ms"] = int(read_timeout_load_ms)
        if read_timeout_piece is not None and pieces is not None and pieces > 1:
            rec["read_timeout_piece"] = int(read_timeout_piece)
            rec.setdefault("pieces", int(pieces))
        # Resumen estructurado (SDD resumen-por-secciones): cuántas secciones del nivel
        # estructural tenía el documento, y si se pidió un enfoque. Nunca el texto del enfoque
        # ni los títulos: el log no guarda contenido.
        if num_sections is not None:
            rec["sections"] = int(num_sections)
        if focus:
            rec["focus"] = True
        # Turno del daemon (REQ-008): cuánto esperó la operación a que le tocara, solo si esperó,
        # y si se le concedió forzado por la red de seguridad (REQ-007).
        if turn_wait_ms is not None and turn_wait_ms > 0:
            rec["turn_wait_ms"] = int(turn_wait_ms)
        if turn is not None:
            rec["turn"] = turn
        # PC+Mac, REQ-032: how many times the operation yielded the turn between chunks, only if any.
        if turn_yields:
            rec["turn_yields"] = int(turn_yields)
        # PC+Mac, lot 4 (REQ-026): how the remote turn went; only for an operation that asked one.
        if remote_turn is not None:
            rec["remote_turn"] = remote_turn
        # Afinidad (REQ-016): respondió un alternativo ya cargado en lugar del modelo del rol
        # (`model_requested`). No es un respaldo ni lleva aviso. `affinity_foreign_flight`: las
        # peticiones de otros clientes contra ese modelo en la foto; `affinity_failed`, sin
        # ninguna y con una espera de backend de 3 s o más en la primera llamada (tuvo que cargar).
        if routing is not None:
            rec["routing"] = routing
        # #586: why the role is not the one the size gives (`"table"`): passed by `_log_stopped`
        # from the call's token, or read from the operation in course (`local_extract`).
        reason = role_reason if role_reason is not None else _ROLE_REASON.get()
        if reason:
            rec["role_reason"] = reason
        if affinity_foreign_flight is not None:
            rec["affinity_foreign_flight"] = int(affinity_foreign_flight)
        if affinity_failed:
            rec["affinity_failed"] = True
        # La afinidad eligió este alternativo, pero un salto la apagó (respondió el rol o su
        # cadena): no es `routing: "affinity"`, y sin esto el evento no diría que se probó.
        if affinity_dropped is not None:
            rec["affinity_dropped"] = affinity_dropped
        if affinity_dropped_class is not None:
            rec["affinity_dropped_class"] = affinity_dropped_class
        # Espera frente a lentitud (REQ-024 a REQ-026). Su propio `try`: el general de abajo solo
        # atrapa `OSError`, y observar no puede romper una tool (REQ-028). Si algo falla, el
        # evento se escribe sin ninguno de estos campos.
        with suppress(Exception):
            rec.update(
                _slowness_fields(
                    attempts,
                    model=model,
                    latency_ms=latency_ms,
                    ok=ok,
                    tokens_in=tokens_in,
                    tokens_out=tokens_out,
                    local_backend=rec["backend"] == "local",
                )
            )
        # #649: an operation that judges its own result afterwards (`local_extract` parses the
        # JSON) holds its rows until then, so a reply it could not use is written as a failure.
        pending = _DEFERRED_EVENTS.get()
        if pending is not None:
            pending.append(rec)
            return
        _write_event(rec)
    except OSError:
        pass  # el logging es best-effort; jamás propaga


def _write_event(rec: dict) -> None:
    """Appends one built usage row to the active log and gives it to the extensions' event sinks,
    also when the log cannot be written. May raise OSError."""
    try:
        _append_event(rec)
    finally:
        _emit_event(extensions.EVENT_USAGE, rec)


def _append_event(rec: dict) -> None:
    """The row to the active log and to the pace window. May raise OSError."""
    log_path = _current_log_path()
    log_path.parent.mkdir(parents=True, exist_ok=True)
    _append_log_line(log_path, json.dumps(rec, ensure_ascii=False) + "\n")
    # Después de medir: el evento entra en la ventana de su modelo (REQ-025).
    if "tok_s" in rec:
        # Registrar la velocidad también es observar: si falla, el evento ya está escrito y la
        # ventana se queda sin él (REQ-028).
        with suppress(Exception):
            _pace_references().record(rec)


@dataclass
class _CallEvents:
    """What the event sinks answered to the events of the tool call in course (REQ-017 c)."""

    count: int = 0
    refused: extensions.Refused | None = None
    #: This call got the result of an identical one (`coalesce`) and writes a row of its own.
    joined: bool = False


_CALL_EVENTS: contextvars.ContextVar[_CallEvents | None] = contextvars.ContextVar(
    "local_delegate_call_events", default=None
)


def _emit_event(kind: str, data: Mapping[str, Any]) -> None:
    """`data` to every event sink. A `Denied` is kept for the wrapper of the call, which withholds
    the answer; it is not raised here, where a best-effort `except` could swallow it."""
    if not extensions.load().registry.event_sinks:
        return
    refused = extensions.emit({**data, "event": kind})
    call = _CALL_EVENTS.get()
    if call is not None:
        call.count += 1
        call.refused = call.refused or refused


#: #649: the rows the operation in course holds until it knows whether its result was usable, or
#: `None` (the rows are written at once). Only `_deferred_usage_rows` sets it.
_DEFERRED_EVENTS: contextvars.ContextVar[list[dict] | None] = contextvars.ContextVar(
    "local_delegate_deferred_events", default=None
)


def _fold_retried_row(index: int | None, *, kind: str = "map", retried: bool = True) -> None:
    """#666: the held row at `index` (a cut call redone split) folded into the last held row.

    T73: the path selection of the prefilter is folded the same way, as a `select` step that
    is not a retry (`kind="select"`, `retried=False`).

    The redo reads the same file again, so two rows would count it twice as read server-side.
    The last row keeps its own fields and adds the folded call: its backend calls (`chunks`),
    latency and tokens, and the cut call as the first step, marked `retried` as the map/reduce
    marks a cut step it redid split. Nothing happens if the rows are not held or there is no redo.
    """
    pending = _DEFERRED_EVENTS.get()
    if pending is None or index is None or not 0 <= index < len(pending) - 1:
        return
    first = pending.pop(index)
    last = pending[-1]
    last["chunks"] = int(last.get("chunks") or 1) + int(first.get("chunks") or 1)
    last["latency_ms"] = int(last.get("latency_ms") or 0) + int(first.get("latency_ms") or 0)
    for key in ("tokens_in", "tokens_out"):
        if first.get(key) is not None:
            last[key] = int(last.get(key) or 0) + int(first[key])
    step: dict[str, Any] = {
        "kind": kind,
        "chars_out": int(first.get("chars_out") or 0),
        "finish_reason": first.get("finish_reason"),
    }
    if retried:
        step["retried"] = True
    last["steps"] = [step, *(last.get("steps") or [])]


#: #649: the `error` of a `local_extract` row whose backend reply came back but was not a JSON
#: object (cut by `max_tokens`, prose, a list): the tool answered `_local_delegate.error`.
EXTRACT_INVALID_JSON = "invalid_json"


def _extract_failed(result: Any) -> bool:
    """True when a `local_extract` result carries no data: `_local_delegate` holds an `error`."""
    meta = result.get("_local_delegate") if isinstance(result, dict) else None
    return isinstance(meta, dict) and "error" in meta


def _deferred_usage_rows(fn: Callable[..., Any]) -> Callable[..., Any]:
    """`fn` (`local_extract`) with its usage rows held until it returns (#649).

    The backend call writes its row before the tool parses the reply, so a 200 the tool could not
    turn into data was logged `ok: true` and counted as saved context. Here the rows wait for the
    result: if it is an `error` answer, the rows that said success become `ok: false` with
    `error: "invalid_json"` and `error_class: "model"` (the model's output was unusable); a row that
    was already a failure keeps its own. The rows are written always, also when `fn` raises.
    """

    @functools.wraps(fn)
    def wrapper(*args: Any, **kwargs: Any) -> Any:
        pending: list[dict] = []
        scope = _DEFERRED_EVENTS.set(pending)
        result: Any = None
        try:
            result = fn(*args, **kwargs)
            return result
        finally:
            _DEFERRED_EVENTS.reset(scope)
            failed = _extract_failed(result)
            for rec in pending:
                if failed and rec.get("ok") is True:
                    rec["ok"] = False
                    rec["error"] = EXTRACT_INVALID_JSON
                    rec["error_class"] = failures.FailureClass.MODEL.value
                with suppress(OSError):
                    _write_event(rec)

    return wrapper


_CLAUDE_TOKEN_KINDS = ("text", "returned", "output", "image")


def claude_tokens(amount: int, *, kind: str, event: dict) -> int:
    """Convierte lo ahorrado o lo devuelto a tokens de **Claude**. Única conversión del paquete.

    `_accounting` (y su espejo JS `claudeTokens`) pasan por aquí para `saved`, `returned` y `net`.
    `event` es la fila **fundida** del log (`cost.merge`, coste-api-y-cuota REQ-006): trae en
    `density[kind]` el `[c100, origen]` ya resuelto por `cost.resolve_density`. Esta función
    no resuelve nada, solo divide (REQ-033):

    - `image`, o una fila sin `density[kind]` (una imagen, o una fila sin fundir): 0. Una fusión
      olvidada da un 0 visible, nunca una cifra con una densidad inventada.
    - si no, `amount × 100 // c100` (`c100` = caracteres por token de Claude, en centésimas).

    Los tokens del modelo LOCAL (`tokens_in`, `tokens_out`, coste local) no pasan por aquí.
    """
    if kind not in _CLAUDE_TOKEN_KINDS:
        raise ValueError(f"unknown_conversion_kind: {kind!r}; valid: {_CLAUDE_TOKEN_KINDS}")
    if kind == "image":
        return 0
    density = event.get("density")
    cell = density.get(kind) if isinstance(density, dict) else None
    if not cell:
        return 0
    return amount * 100 // int(cell[0])


_INTEGER_TEXT = re.compile(r"\s*-?[0-9]+\s*")


def _num(value: Any) -> int:
    """A numeric field of a usage row as an integer; anything that is not a number counts as 0.

    A row can carry a text where a number belongs (`"abc"`, `"12 KB"`, `null`) after a hand edit or
    a bad write; one such row must not take down `/api/stats`. A whole number written as text
    (`"12"`) is its number. Mirror of `num` in `acct` (web/metrics.py), which the parity test ties.
    """
    if isinstance(value, bool):
        return 0
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return int(value) if math.isfinite(value) else 0
    if isinstance(value, str) and _INTEGER_TEXT.fullmatch(value):
        try:
            return int(value)
        except ValueError:  # T86, M-3: more digits than `int` takes (4300): not a number here
            return 0
    return 0


def _accounting(row: dict) -> dict:
    """Contabilidad normalizada de UN evento. Única fuente de las cuentas del panel.

    Implementa letra a letra la «Regla de contabilidad» de la spec `panel-cuentas-y-estados-
    honestos`, que su espejo JS `acct` (en `web/metrics.py`) sigue igual; el test de paridad las
    ata. Separa tres magnitudes:

    - **ahorro bruto** (`saved`): lo que NO entró al contexto de Claude. Es el contenido leído
      server-side contado **una vez**, aunque se troceara (el trabajo extra de trocear lo pagó la
      GPU local, no el contexto), más la salida escrita a un fichero.
    - **devuelto** (`returned`) y **neto** (`net = saved − returned`): lo que la tool sí devolvió
      al contexto en las delegaciones que reclaman ahorro de entrada. El neto puede ser negativo.
    - **coste** (`tokens_in`/`tokens_out`, `backend_calls`): lo que gastó de verdad el backend,
      con el prompt de sistema repetido en cada trozo.

    Un **fallo** (`ok` exactamente `False`) no ahorra, no devuelve, no se estima y no genera: solo
    cuenta sus llamadas y los tokens que reportó el backend (la GPU los gastó). El ahorro y el
    devuelto se convierten a tokens de Claude **solo** con `claude_tokens`; el coste local sigue
    con `CHARS_PER_TOKEN` como respaldo cuando falta el `usage` real (y entonces `estimated`).
    El desglose en caracteres (`chars_saved_text`, `bytes_saved_image`, `chars_saved_output`,
    `chars_returned`) es el contrato con `coste-api-y-cuota`: no depende de la conversión.
    """
    failed = row.get("ok") is False
    chars_in = _num(row.get("chars_in"))
    chars_out = _num(row.get("chars_out"))
    # `chunks` es el número REAL de llamadas al backend y se omite cuando vale 1 (ver
    # `_log_event`). Lo ha sido desde el commit que introdujo el chunking, así que esto
    # contabiliza bien también el histórico ya grabado. También en los fallos: se gastaron.
    # Salvo en un fallo de CONEXIÓN (`connection_failure`: `dns`, `refused`…, issue #436): la
    # petición no llegó al backend, así que no gastó ninguna llamada. Si una troceada cae a mitad,
    # `chunks` cuenta las que sí se hicieron antes (`len(attempts)`), y esas se mantienen; omitido
    # (≤ 1) se lee como 0, que es el caso del backend inalcanzable desde el primer intento.
    connection_failed = failed and bool(row.get("connection_failure"))
    chunks = _num(row.get("chunks"))
    backend_calls = chunks if connection_failed else (chunks or 1)
    if row.get("program_only"):
        # #687: the program answered alone (`local_extract` over a diff): no backend call.
        backend_calls = 0
    # REQ-098: a call that joined an identical one in flight (`coalesced`) did no backend work and
    # claims no saving: the row of the work counts both once.
    joined = bool(row.get("coalesced"))
    if joined:
        backend_calls = 0

    raw_in = row.get("tokens_in")
    raw_out = row.get("tokens_out")

    # `chars_in` no siempre son caracteres: en local_describe_image son BYTES de la imagen.
    # Los eventos anteriores al campo `input_unit` se reconocen por el nombre de la tool.
    unit = row.get("input_unit") or (
        "bytes" if row.get("tool") == "local_describe_image" else "chars"
    )
    estimable = unit == "chars"

    # Coste del modelo LOCAL: no pasa por `claude_tokens`.
    if failed:
        # Solo lo que reportó el backend: estimar sobre el texto de un error inventaría
        # generación, y un fallo no es una estimación.
        tokens_in = _num(raw_in)
        tokens_out = _num(raw_out)
        estimated = False
    else:
        tokens_in = (
            _num(raw_in)
            if raw_in is not None
            else (chars_in // config.CHARS_PER_TOKEN if estimable else 0)
        )
        tokens_out = _num(raw_out) if raw_out is not None else chars_out // config.CHARS_PER_TOKEN
        estimated = raw_in is None or raw_out is None

    from_path = row.get("source") == "path"
    to_file = bool(row.get("output_to_file"))

    chars_saved_text = bytes_saved_image = chars_saved_output = chars_returned = 0
    saved = returned = 0
    if not failed and not joined:
        # Desglose en caracteres (la imagen, en bytes: es lo que guarda el log).
        if from_path and estimable:
            chars_saved_text = chars_in
        if from_path and not estimable:
            bytes_saved_image = chars_in
        if to_file:
            # Ahorro de SALIDA: el texto se escribió en un fichero y quien llamó recibió solo un
            # recibo de dos líneas, cuyo tamaño no se registra (se toma 0 de devuelto).
            chars_saved_output = chars_out
        # Reclama ahorro de entrada si leyó algo server-side: texto con caracteres, o una imagen
        # con token real (sin él no hay bruto, así que tampoco se descuenta la descripción).
        claims = (
            from_path
            and not to_file
            and ((estimable and chars_in > 0) or (not estimable and _num(raw_in) > 0))
        )
        if claims:
            chars_returned = chars_out

        # Tokens de Claude: SOLO con `claude_tokens`.
        if from_path and estimable:
            saved += claude_tokens(chars_saved_text, kind="text", event=row)
        if from_path and not estimable:
            saved += claude_tokens(bytes_saved_image, kind="image", event=row)
        if to_file:
            saved += claude_tokens(chars_saved_output, kind="output", event=row)
        returned = claude_tokens(chars_returned, kind="returned", event=row)

    return {
        "backend_calls": backend_calls,
        "tokens_in": tokens_in,
        "tokens_out": tokens_out,
        "saved": saved,
        "returned": returned,
        "net": saved - returned,  # puede ser negativo: no se recorta
        "estimated": estimated,
        # F3, tarea 29: si respondió un respaldo, y la causa (la del fallo, o la del salto). Un
        # evento anterior a esos campos da `False` y `None`: se lee igual que siempre.
        # T15 (REQ-016): la afinidad también lleva `model_requested`, pero no es un respaldo.
        "fallback": bool(row.get("model_requested")) and row.get("routing") != "affinity",
        # La clase en el formato nuevo aunque la fila sea vieja (REQ-006): el espejo JS traduce
        # igual, con la misma tabla inyectada (`LEGACY_VALUES.failureClass`).
        "cause": legacy_names.new_value(
            legacy_names.FAILURE_CLASS_VALUES,
            row.get("error_class") or row.get("fallback_class") or None,
        ),
        # Contrato con `coste-api-y-cuota`: desglose en caracteres y campos del evento.
        "chars_saved_text": chars_saved_text,
        "bytes_saved_image": bytes_saved_image,
        "chars_saved_output": chars_saved_output,
        "chars_returned": chars_returned,
        "failed": failed,
        # Fallo sin llamada al backend (issue #436): no gasta `backend_calls`.
        "connection_failed": connection_failed,
        "tool": row.get("tool"),
        "model": row.get("model"),
        "source": row.get("source"),
        "unit": unit,
    }


@dataclass
class ChatResult:
    text: str
    ok: bool
    error: str | None = None  # mensaje corto cuando ok=False
    finish_reason: str | None = None  # choices[0].finish_reason
    tokens_in: int | None = None  # usage.prompt_tokens si el backend lo da
    tokens_out: int | None = None  # usage.completion_tokens
    #: `usage.cost` de la respuesta (créditos de una API de pago como OpenRouter), o `None`.
    cost: float | None = None
    #: `Retry-After` de un 429, en segundos (ya convertido, sin tope aplicado), o `None`.
    retry_after_s: float | None = None
    #: La clase del fallo (`failures.FailureClass`) cuando `ok=False`, y `None` cuando salió bien. Es
    #: aditivo: quien solo mire `error` sigue viendo exactamente lo de antes.
    error_class: str | None = None
    #: La causa de un `connect_error` (`failures.ConnectionCause`, como texto), y `None` en cualquier
    #: otro caso. Va al log como `connection_failure` (REQ-017); `error` sigue diciendo `connect_error`.
    connection_failure: str | None = None
    #: Los `timings` de llama-server tal como llegan (`prompt_n`, `prompt_ms`, `predicted_n`,
    #: `predicted_ms`…), o `None` si el backend no los manda (REQ-024).
    timings: dict | None = None
    #: REQ-018: characters of reasoning of the response (`reasoning_content` plus what
    #: `_strip_think` removes from `content`), or `None` without a parsed response. Never the text.
    reasoning_chars: int | None = None
    #: Concurrency PC+Mac, lot 1 (REQ-005): why a `read_timeout` happened, from llama-swap's
    #: `/running`: `model_swap` (another model was loaded and it never switched) or `busy` (the
    #: requested one was loaded). `None` otherwise or when unknown. Goes to the log as is.
    read_timeout_cause: str | None = None
    #: Issue #572: on a `read_timeout`, ms from the send to the moment its watch saw the
    #: requested model `ready` after seeing it load; `None` when no load was seen.
    read_timeout_load_ms: int | None = None
    #: The start of the body of an HTTP error answer (never of an ok one), so the caller can tell WHY
    #: a 400 happened. `None` otherwise. It is not logged.
    error_body: str | None = None
    #: Issue #807: what `_break_output_loop` did to this answer (one of `_LOOP_NOTICES`), or `None`.
    loop: str | None = None


@dataclass(frozen=True)
class Attempt:
    """Una llamada REAL al backend dentro de una llamada lógica: la del modelo pedido o un respaldo.

    `_run_chat` devuelve la lista entera y no solo el último resultado: sin ella, quien cuenta
    llamadas (`chunks` en el log) seguiría viendo una aunque el respaldo hiciera dos.
    """

    model: str
    ok: bool
    error: str | None
    error_class: str | None
    ms: int
    #: Los `timings` de la respuesta (REQ-024): de aquí salen la inferencia y el ritmo del evento.
    #: Fuera de la comparación y del hash: un dict no es hashable.
    timings: dict | None = field(default=None, compare=False)
    #: REQ-018: the reasoning characters of every POST of this call (the REQ-015 probe and the
    #: schema retry included), or `None` when none had a parsed response.
    reasoning_chars: int | None = field(default=None, compare=False)
    #: REQ-006: the short, sanitized cause of the failure (error body excerpt, timeout or connection
    #: cause), or `None`. It travels to the fallback notice and the event (`fallback_detail`).
    detail: str | None = field(default=None, compare=False)
    #: `usage.cost` of this call (paid API), or `None`. It goes to the event as `backend_cost`.
    cost: float | None = field(default=None, compare=False)
    #: Issue #807: `ChatResult.loop` of this call, for the operation's notice.
    loop: str | None = field(default=None, compare=False)


#: Las clases que permiten saltar (tabla de F3). Capacidad solo al residente (REQ-018).
_HOPPABLE_CLASSES = frozenset({failures.FailureClass.MODEL, failures.FailureClass.CAPACITY})


def _cooldown_error(model: str, cooling: cooldown.ActiveCooldown) -> ChatResult:
    """REQ-009: el modelo está enfriándose y no queda candidato. Falla al momento, sin timeout."""
    until = datetime.fromtimestamp(cooling.until, UTC).strftime("%H:%M:%S UTC")
    return ChatResult(
        text=ERROR_PREFIX
        + i18n.t(
            "mcp.error.cooldown",
            model=model,
            until=until,
            remaining=_machine(cooling.remaining_s),
        ),
        ok=False,
        error="cooldown",
    )


def _fallback_info(
    model: str, result: ChatResult, attempts: list[Attempt], affinity: str | None = None
) -> dict | None:
    """Si respondió un modelo distinto del pedido: cuál, en lugar de cuál y por qué (REQ-007).

    `affinity` es el alternativo que eligió la afinidad para el modelo pedido (T15): que responda
    él **no** es un respaldo (REQ-016), y su fallo es el motivo de un salto posterior.
    """
    if not (result.ok and attempts and attempts[-1].model not in (model, affinity)):
        return None
    first = attempts[0]
    if first.model in (model, affinity):
        reason, error_class = first.error, _class_value(first.error_class)
    else:
        # Valor de máquina, como los demás motivos (decisión 6 de B2): lo viejo, «en
        # enfriamiento», se sigue mostrando tal cual si viene del log (REQ-033).
        reason, error_class = COOLDOWN_REASON, "cooldown"
    info = {
        "answered_by": attempts[-1].model,
        "instead_of": model,
        "reason": reason,
        "class": error_class,
    }
    # REQ-006: only with a cause; without one the dict keeps the keys it always had.
    if first.model in (model, affinity) and first.detail:
        info["detail"] = first.detail
    return info


#: El motivo de un salto por enfriamiento (`fallback_reason` del log desde la 0.36.0).
COOLDOWN_REASON = "cooldown"


def _class_value(error_class: str | None) -> str | None:
    """La clase como texto plano para el log (`model`, `configuration`…), o None."""
    return failures.FailureClass(error_class).value if error_class else None


#: REQ-006: the most characters of the failure cause that reach the notice and the event.
_FALLBACK_DETAIL_MAX = 160
_DETAIL_URL_CREDENTIALS = re.compile(r"(?i)\b([a-z][a-z0-9+.-]*://)[^\s/@]+@")
_DETAIL_SECRET = re.compile(
    r"(?i)\b(?:bearer\s+\S+"
    # T86, H4: also `"api_key": "…"` (JSON, quotes around the key and the value).
    r"|(?:api[_-]?key|token|secret|password|authorization)[\"']?\s*[:=]\s*[\"']?"
    r"(?:bearer\s+)?[^\s\"',;&]+"
    r"|sk-[A-Za-z0-9_-]{8,}|(?:ghp|gho|ghs|hf)_[A-Za-z0-9]{20,}|github_pat_\w{20,}"
    r"|xox[abp]-[\w-]{10,}|AKIA[A-Z0-9]{16})"
    # T86, H5: a long run WITHOUT hyphens looks like a secret; a long model id
    # (`Qwen3-Coder-30B-A3B-Instruct-UD-Q4_K_XL`) is made of short hyphenated parts.
    r"|\b[A-Za-z0-9]{32,}\b"
)
#: T86, H4: a credential in the query of a URL (`?key=…`, `&token=…`).
_DETAIL_URL_QUERY = re.compile(
    r"(?i)([?&](?:api[_-]?key|key|token|access_token|auth|secret|password)=)[^\s&#\"']*"
)


def _sanitize_detail(raw: str) -> str | None:
    """A short single-line excerpt of a backend error body, without credentials (REQ-006)."""
    text = raw.strip()
    if not text:
        return None
    try:
        data = json.loads(text)
    except ValueError:
        data = None
    if isinstance(data, dict):
        err = data.get("error", data)
        message = err.get("message") if isinstance(err, dict) else err
        if isinstance(message, str) and message.strip():
            text = message
    text = _DETAIL_URL_CREDENTIALS.sub(r"\1", text)
    text = _DETAIL_URL_QUERY.sub(r"\1…", text)
    # T86, H5: a `]` in the cause would close the `[local-delegate warning: ...]` line early.
    text = text.replace("[", "(").replace("]", ")")
    text = _DETAIL_SECRET.sub("(…)", text)
    text = " ".join(text.split())
    if len(text) > _FALLBACK_DETAIL_MAX:
        text = text[: _FALLBACK_DETAIL_MAX - 1].rstrip() + "…"
    return text or None


def _failure_detail(result: ChatResult) -> str | None:
    """The cause of a failed call that the program knows: HTTP body, timeout cause or connection."""
    if result.ok:
        return None
    if result.error_body:
        return _sanitize_detail(result.error_body)
    return result.read_timeout_cause or result.connection_failure or None


def _fallback_notice(info: dict, origin: str | None = None) -> str:
    """La línea de aviso, siempre DETRÁS del contenido y separada de él."""
    extra = f", {origin}" if origin else ""
    reason = info["reason"]
    if reason == COOLDOWN_REASON:
        reason = i18n.t("mcp.fallback.reason.cooldown")
    elif info.get("detail"):
        reason = i18n.t("mcp.fallback.reason.with_detail", reason=reason, detail=info["detail"])
    notice = i18n.t(
        "mcp.warning.answered_instead",
        answered=info["answered_by"],
        instead=info["instead_of"],
        reason=reason,
    )
    return f"\n\n{WARNING_MARKER}{notice}{extra}]"


def _body_failure(
    model: str,
    error_class: failures.FailureClass,
    timings: dict | None = None,
    reasoning_chars: int | None = None,
) -> ChatResult:
    """El error legible de una respuesta que llegó con 200 y aun así no sirve.

    Antes de esto, un `content` nulo reventaba con `AttributeError` a medio `_post_chat` —el tipo
    no estaba en el `except` de abajo— y se llevaba la tool por delante.

    `reasoning_chars` (REQ-018): a model that spent `max_tokens` reasoning failed, and its
    reasoning still counts in the event.
    """
    if error_class is failures.FailureClass.CONFIGURATION:
        return ChatResult(
            text=ERROR_PREFIX + i18n.t("mcp.error.max_tokens_reasoning", model=model),
            ok=False,
            error="config_max_tokens",
            error_class=error_class,
            timings=timings,
            reasoning_chars=reasoning_chars,
        )
    return ChatResult(
        text=ERROR_PREFIX + i18n.t("mcp.error.empty_response", model=model),
        ok=False,
        error="bad_response",
        error_class=error_class,
        timings=timings,
        reasoning_chars=reasoning_chars,
    )


#: Cuánto antes de vencer el plazo de lectura se muestrea `/running` (REQ-018). Tiene que ser mayor
#: que el tope de la consulta más holgura, para que la muestra esté lista cuando llegue el timeout.
_PROBE_MARGIN_S = 3.0
_PROBE_QUERY_CAP_S = 1.0


def _probe_delay() -> float:
    """Segundos desde que se envía la petición hasta que se muestrea, como el plazo de httpx."""
    return max(0.0, config.HTTP_TIMEOUT - _PROBE_MARGIN_S)


def _llamaswap_state(model: str) -> str | None:
    """Estado de `model` en `/running` de llama-swap (`starting`, `ready`…), o None si no se sabe.

    None cubre todo lo que no es llama-swap o no responde a tiempo —Ollama, LM Studio, un 404, un
    llama-swap caído—, y el clasificador lo lee como carga, que no enfría: fuera de llama-swap, D-2
    no se cumple (enmienda de spec aprobada el 2026-09-15).
    """
    photo = _running_photo()
    if photo is None:
        return None
    state = photo.get(model)
    return state if isinstance(state, str) else None


def _running_photo() -> dict[str, str | None] | None:
    """`/running` of llama-swap as `{model: state}` (`None` state when it is not text), or `None`
    when it does not answer in `_PROBE_QUERY_CAP_S` or is not llama-swap (then no request is made)."""
    if not config.backend_is_llamaswap():
        return None
    base = config.BASE_URL.removesuffix("/v1")
    try:
        with httpx2.Client(timeout=_PROBE_QUERY_CAP_S, trust_env=False) as c:
            r = c.get(f"{base}/running", headers=config.backend_headers())
            if not r.is_success:
                return None
            data = r.json()
    except (httpx2.HTTPError, ValueError):
        return None
    if not isinstance(data, dict):
        return None
    entries = data.get("running")
    photo: dict[str, str | None] = {}
    for entry in entries or []:
        if isinstance(entry, dict) and isinstance(entry.get("model"), str):
            state = entry.get("state")
            photo.setdefault(entry["model"], state if isinstance(state, str) else None)
    return photo


class _LoadProbe:
    """Muestrea si el modelo estaba cargado justo ANTES de que venza el plazo de lectura.

    Consultar después del `ReadTimeout` vería el estado de después: una carga que termina en ese
    hueco saldría `ready` y el fallo se contaría contra un modelo que solo tardaba en montarse. Un
    temporizador por intento muestrea a `HTTP_TIMEOUT - margen` y el timeout usa esa muestra. En el
    camino feliz la petición acaba antes y el temporizador se cancela sin consultar nada.
    """

    def __init__(
        self,
        model: str,
        *,
        delay_s: float,
        query: Callable[[str], str | None] | None = None,
    ) -> None:
        self._model = model
        #: `None`: the default query, which also keeps the whole `/running` photo (REQ-005 of the
        #: concurrency change: the `read_timeout` text names what was loaded). A custom `query`
        #: (tests) gives only the state.
        self._query = query
        self._state: str | None = None
        self._photo: dict[str, str | None] | None = None
        self._fired = threading.Event()
        self._ready = threading.Event()
        self._timer = threading.Timer(delay_s, self._sample)
        self._timer.daemon = True

    def start(self) -> None:
        self._timer.start()

    def cancel(self) -> None:
        self._timer.cancel()

    def _sample(self) -> None:
        self._fired.set()
        try:
            if self._query is None:
                photo = _running_photo()
                self._photo = photo
                state = photo.get(self._model) if photo is not None else None
                self._state = state if isinstance(state, str) else None
            else:
                self._state = self._query(self._model)
        except Exception:  # la sonda nunca puede tumbar la llamada que acompaña
            self._state = None
        finally:
            self._ready.set()

    def photo(self) -> dict[str, str | None] | None:
        """The `/running` photo of the sample, once taken (call after `model_loaded`), or `None`."""
        if not (self._fired.is_set() and self._ready.is_set()):
            return None
        return None if self._photo is None else dict(self._photo)

    def model_loaded(self, *, wait_s: float = _PROBE_QUERY_CAP_S) -> bool | None:
        """True si estaba `ready`, False si `starting`; None si no hubo muestra a tiempo."""
        self._timer.cancel()
        if self._timer.is_alive():
            # Si la consulta está en curso, se espera como mucho su tope; si no llega, no se sabe.
            self._timer.join(wait_s)
        if not (self._fired.is_set() and self._ready.is_set()):
            return None
        if self._state == "ready":
            return True
        if self._state == "starting":
            return False
        return None


def _read_timeout_photo(probe: _LoadProbe) -> dict[str, Any] | None:
    """`/running` for the `read_timeout` text (REQ-005): the probe's sample first (the one that
    decided `error_class`, so text and class agree), then the cached `/running`, then the
    operation's own sample from the log trace. `None` when none is known."""
    with suppress(Exception):
        photo = probe.photo()
        if photo is not None:
            return photo
    with suppress(Exception):
        loaded = concurrency.loaded_models()
        if loaded is not None:
            return dict(loaded)
    with suppress(Exception):
        trace = concurrency.current()
        if trace is not None and trace.backend_models is not None:
            return dict(trace.backend_models)
    return None


def _read_timeout_text(model: str, probe: _LoadProbe) -> tuple[str, str | None]:
    """The message of a `read_timeout` and its `read_timeout_cause` (REQ-005).

    `model_swap`: the requested model was not loaded and llama-swap had another one `ready` or
    `starting`, named in the text with the machines that were using it when the daemon saw them
    (`inflight_seen`). `busy`: the requested one was `ready`. Otherwise today's text and `None`.

    Without topology (a remote backend: the Mac) an alias cannot be resolved, so a requested name
    that is not in `/running` may well be the loaded model under its real id: then nothing is
    blamed on a swap and today's text goes, as `waiting_backend` does (REQ-001).
    """
    seconds = _machine(config.HTTP_TIMEOUT)
    photo = _read_timeout_photo(probe)
    if photo is not None:
        resolved = None
        with suppress(Exception):
            resolved = _resolved_model_name(model)
        names = {model} | ({resolved} if resolved else set())
        if any(photo.get(name) == "ready" for name in names):
            return (
                i18n.t("mcp.error.read_timeout_busy", model=model, seconds=seconds),
                "busy",
            )
        if resolved is None and not any(name in photo for name in names):
            # Undecidable: maybe an alias of what is loaded. The prudent text, no cause.
            return i18n.t("mcp.error.read_timeout", model=model, seconds=seconds), None
        loaded = sorted(
            m for m, s in photo.items() if m not in names and s in ("ready", "starting")
        )
        if loaded:
            hosts = ""
            with suppress(Exception):
                trace = concurrency.current()
                seen = (trace.inflight_seen if trace is not None else None) or []
                found = sorted(
                    {str(r["host"]) for r in seen if r.get("model") in loaded and r.get("host")}
                )
                if found:
                    hosts = i18n.t("mcp.error.read_timeout_from", host=", ".join(found))
            return (
                i18n.t(
                    "mcp.error.read_timeout_swap",
                    model=model,
                    seconds=seconds,
                    loaded=", ".join(loaded),
                    hosts=hosts,
                ),
                "model_swap",
            )
    return i18n.t("mcp.error.read_timeout", model=model, seconds=seconds), None


def _read_timeout_explained(model: str, text: str, cause: str | None) -> tuple[str, int | None]:
    """Issue #572: what the server already knows of where the read deadline went.

    The deadline (`HTTP_TIMEOUT`) is per send: it starts with the POST, so the daemon's turn and
    slot waits are outside it, but llama-swap loading the model is inside. Two facts, each added
    only when known, so without them the text is exactly `_read_timeout_text`'s:

    * the send's `waiting_backend` watch saw the requested model loading and then `ready`: the
      text says when, and how much of the deadline was left. With cause `busy` it REPLACES the
      busy text, whose «it was loaded» is false for this send (#572: `starting` at 3 s, `ready`
      at the deadline). The watch samples every 10 s, so a model that got ready after its last
      sample is seen `ready` only by the deadline's probe: then the text says it was ready only
      at the end, and the load is the probe's moment (an upper bound). With cause `model_swap`
      nothing is added (the model was not ready at the deadline, whatever the watch saw).
      Returns that load in ms for the usage event.
    * the operation waited 1 s or more in all for the daemon's turn or a slot before its sends
      (`concurrency.QUEUE_PHASES`: also a remote turn attempt with its daemon unusable and the
      wait for the blind place without a turn, #579).
    """
    load_ms: int | None = None
    with suppress(Exception):
        watch = _SEND_WATCH.get()
        if watch is not None and watch.loading_seen and cause != "model_swap":
            values: dict[str, Any] = {"model": model, "seconds": _machine(config.HTTP_TIMEOUT)}
            if watch.ready_after_s is not None:
                load_s = float(watch.ready_after_s)
                values["load"] = round(load_s)
                values["left"] = max(0, round(config.HTTP_TIMEOUT - load_s))
                key = "loaded_late" if cause == "busy" else "loaded_note"
                text = _with_load_text(text, key, cause, values)
                load_ms = int(load_s * 1000)
            elif cause == "busy":
                # Ready only in the deadline's probe (#572's likely case): ready at the very end.
                text = i18n.t("mcp.error.read_timeout_loaded_at_end", **values)
                load_ms = int(_probe_delay() * 1000)
    with suppress(Exception):
        trace = concurrency.current()
        queued_ms = trace.phase_ms(*concurrency.QUEUE_PHASES) if trace is not None else 0
        if queued_ms >= 1000:
            text += " " + i18n.t("mcp.error.read_timeout_queued", queued=round(queued_ms / 1000))
    return text, load_ms


def _with_gpu_contention(text: str) -> str:
    """Issue #750: the text plus the other compute processes on the backend's GPU, when any.

    Best-effort and capped (`gpu_contention.probe`): it never raises and adds nothing for a
    remote backend, without `nvidia-smi` or when every compute process is the backend's own.
    """
    with suppress(Exception):
        found = gpu_contention.probe()
        if found is not None and found.foreign:
            items = "; ".join(
                f"{f.name} (PID {f.pid}" + (f", {f.mib} MiB" if f.mib is not None else "") + ")"
                for f in found.foreign
            )
            key = "gpu_full" if found.full else "gpu_foreign"
            return f"{text} " + i18n.t(
                f"mcp.error.read_timeout_{key}", pct=found.used_pct, items=items
            )
    return text


def _with_load_text(text: str, key: str, cause: str | None, values: dict[str, Any]) -> str:
    """The `busy` text replaced by the load one, or the load note after any other text."""
    said = i18n.t(f"mcp.error.read_timeout_{key}", **values)
    return said if cause == "busy" else f"{text} {said}"


def _backend_on_loopback() -> bool:
    """¿El host REAL de BASE_URL es de loopback? Lo que pide la regla 7 del clasificador.

    El host va SIN puerto: `config.backend_host()` lo lleva, y `_is_loopback_host("127.0.0.1:9292")`
    da `False`, así que la regla no se aplicaría nunca. Y es el host real, no el override de
    origen: un túnel en loopback hacia una máquina remota rechaza como loopback.
    """
    return config._is_loopback_host(config._split_host_port(config.BASE_URL)[0])


def _log_stopped(token: cancellation.Token, **fields: Any) -> None:
    """The usage event of a call that stopped before writing its own: `ok: false` (issue #476).

    It carries what the call measured until then: its duration, the turn and slot waits, and its
    real backend calls (`chunks`, and `wait_ms`/`inference_ms` from their timings), so the panel
    counts it in Errors and the log says where the time went.
    """
    entry = token.entry or {}
    attempts = list(token.attempts)
    trace = None
    with suppress(Exception):
        if token.concurrency_trace is not None:
            trace = token.concurrency_trace.log_fields()
    _log_event(
        tool=str(entry.get("tool") or token.tool or ""),
        model=str(entry.get("model") or ""),
        source=str(entry.get("source") or "inline"),
        chars_in=int(entry.get("chars_in") or 0),
        chars_out=0,
        latency_ms=int((time.monotonic() - token.started) * 1000),
        ok=False,
        chunks=len(attempts),
        pieces=entry.get("pieces"),
        attempts=attempts,
        turn_wait_ms=token.turn_wait_ms,
        slot_wait_ms=token.slot_wait_ms,
        concurrency_trace=trace,
        # #586: from the token, not from the operation: the middleware writes this row on the
        # event loop, outside the tool's thread and its context.
        role_reason=getattr(token, "role_reason", None),
        # REQ-098: a call that left a shared piece of work others still wait for did none of it.
        coalesced=bool(getattr(token, "coalesced", False)),
        **fields,
    )


def _log_cancelled(token: cancellation.Token) -> None:
    """El evento de uso de una llamada cancelada: `ok: false`, `error: "cancelled"` y el motivo.

    La operación no llega a escribir el suyo (sale con `CallCancelled` antes), así que sin esto
    la llamada no constaría, o constaría como éxito si el hilo seguía hasta el final. The daemon's
    own deadline (issue #476) is one more reason: `cancel_reason: "deadline"`.
    """
    _log_stopped(
        token, error="cancelled", cancel_reason=token.reason or cancellation.REASON_ABORTED
    )


def _log_aborted(token: cancellation.Token) -> None:
    """Issue #476: the event of an operation that ended with an exception before writing its own.

    `error: "queue_saturated"` for a wait past `QUEUE_MAX_WAIT_S`; any other exception is
    `error: "exception"` with its type. Before, such a call left no line and the panel showed
    0 % errors with real failures in the same hour.
    """
    failure = token.failure
    if isinstance(failure, QueueSaturated):
        _log_stopped(token, error="queue_saturated")
    elif isinstance(failure, RemoteTurnDown):
        _log_stopped(token, error="remote_turn_unreachable", remote_turn=remote_turn.UNREACHABLE)
    else:
        _log_stopped(token, error="exception", exception_type=type(failure).__name__)


class QueueSaturated(ToolError):
    """Issue #476: one wait for the turn or for a slot went past `config.QUEUE_MAX_WAIT_S`.

    A `ToolError`, so the caller gets the message (and the SDK logs one INFO line); the usage
    event is written by `_log_aborted` with `error: "queue_saturated"`.
    """


def _cuts_remote_turn(error: str | None) -> bool:
    """Issue #577: the failures of an attempt without a turn that the remote turn's cut counts
    and whose error says there was no turn: a read deadline, nothing else."""
    return error == "read_timeout"


class RemoteTurnDown(ToolError):
    """Issue #577: no remote turn and the remote turn's cut is open, so the call was not sent.

    The last operation that went to the backend without a turn ran out of time there: the backend
    is busy with something this machine cannot see. The event is written by `_log_aborted` with
    `error: "remote_turn_unreachable"`.
    """


def _note_failure(exc: BaseException) -> None:
    """Issue #476: an operation that had started ends with `exc` before writing its event.

    Kept in the call's token so `cancellation.middleware` logs it (`_log_aborted`). A
    cancellation is not kept here: `_log_cancelled` already writes it. The first one wins.
    """
    token = cancellation.current()
    if token is None or token.failure is not None:
        return
    if isinstance(exc, cancellation.CallCancelled):
        return
    token.failure = exc


def _queue_limit_s() -> float:
    return max(0.0, float(config.QUEUE_MAX_WAIT_S))


# El último de la cadena, pegado al handler: da a cada `tools/call` su token y lo cancela si el
# cliente deja de esperarla (aviso, sesión cerrada, conexión cortada), o al agotar el plazo propio
# del daemon (`LOCAL_DELEGATE_CALL_MAX_S`, issue #476).
mcp.middleware.append(
    cancellation.middleware(
        _log_cancelled,
        on_failed=_log_aborted,
        deadline_s=lambda: config.CALL_MAX_S,
        # Issue #479: the heartbeat that keeps the client from cutting a queued or long call.
        progress_interval_s=lambda: config.PROGRESS_INTERVAL_S,
    )
)


def _retry_after_seconds(value: str | None) -> float | None:
    """`Retry-After` as seconds: delta-seconds or an HTTP date. `None` when absent or unreadable."""
    if not value or not value.strip():
        return None
    text = value.strip()
    try:
        seconds = float(text)
    except ValueError:
        try:
            when = email.utils.parsedate_to_datetime(text)
        except (TypeError, ValueError, IndexError):
            return None
        if when.tzinfo is None:
            when = when.replace(tzinfo=UTC)
        seconds = (when - datetime.now(UTC)).total_seconds()
    if math.isnan(seconds) or math.isinf(seconds):
        return None
    return max(0.0, seconds)


def _wait_cancellable(seconds: float) -> bool:
    """Sleep `seconds` in short slices; False when the call was cancelled meanwhile."""
    deadline = time.monotonic() + seconds
    while True:
        token = cancellation.current()
        if token is not None and token.cancelled:
            return False
        left = deadline - time.monotonic()
        if left <= 0:
            return True
        time.sleep(min(0.25, left))


def _post_chat(model: str, payload: dict) -> ChatResult:
    """POST to /chat/completions; a 429 is retried with a cap (`Retry-After` when it comes).

    The provider preferences (zero retention) go into the body of an OpenRouter call unless the
    caller already set `provider`. A wait longer than `RATE_LIMIT_MAX_WAIT_S` is not taken: the
    429 comes back as the error, with how long the backend asked for. A 402 is never retried.
    """
    prefs = config.provider_preferences()
    if prefs is not None and "provider" not in payload:
        payload = {**payload, "provider": prefs}
    result = _post_chat_once(model, payload)
    for n in range(config.RATE_LIMIT_RETRIES):
        if result.error != "http_429":
            break
        wait = result.retry_after_s if result.retry_after_s is not None else 1.0 * (n + 1)
        if wait > config.RATE_LIMIT_MAX_WAIT_S or not _wait_cancellable(wait):
            break
        result = _post_chat_once(model, payload)
    return result


def _post_chat_once(model: str, payload: dict) -> ChatResult:
    """One POST al endpoint /chat/completions con reintento opcional si el backend está caído."""
    headers = config.backend_headers()
    client = _SEND_CLIENT.get() or _get_client()
    for attempt in (1, 2):
        # Una sonda por intento: el plazo de lectura vuelve a contar en cada envío.
        probe = _LoadProbe(model, delay_s=_probe_delay())
        probe.start()
        try:
            r = client.post(f"{config.BASE_URL}/chat/completions", json=payload, headers=headers)
            r.raise_for_status()
            data = r.json()
            # La respuesta pasa por el clasificador ANTES de tocarla: un 200 puede traer
            # `content: null`, o venir de un modelo que gastó `max_tokens` razonando.
            error_class = failures.classify(
                failures.BackendResponse(
                    status=r.status_code,
                    data=data if isinstance(data, dict) else None,
                    text=r.text[:300],
                )
            )
            reasoning_chars = _reasoning_chars_of(data)
            if error_class is not None:
                # Un 200 inservible también ocupó la GPU: su inferencia cuenta en el evento.
                return _body_failure(model, error_class, _timings_of(data), reasoning_chars)
            choice = data["choices"][0]
            usage = data.get("usage") or {}
            return ChatResult(
                text=choice["message"]["content"].strip(),
                ok=True,
                finish_reason=choice.get("finish_reason"),
                tokens_in=usage.get("prompt_tokens"),
                tokens_out=usage.get("completion_tokens"),
                cost=_usage_cost(usage),
                timings=_timings_of(data),
                reasoning_chars=reasoning_chars,
            )
        except httpx2.HTTPError as e:
            token = cancellation.current()
            # Lo cortó `_cut_client` porque la llamada se canceló: no hay backend que ofrecer
            # arrancar. Sale por el error genérico de abajo, y nadie lee ya ese resultado.
            cut = token is not None and token.cancelled
            # Un solo `except` para toda la familia, y la diferencia la marca el clasificador.
            # Antes había tres, y `ConnectTimeout` se colaba por el genérico: no es subclase de
            # `ConnectError` —son ramas hermanas—, así que un plazo de conexión agotado se
            # clasificaba como `http_error` y nadie ofrecía arrancar el backend.
            if isinstance(e, httpx2.ReadTimeout):
                # La señal de REQ-018 es la muestra tomada al vencer, no una consulta ahora.
                error_class = failures.classify(e, model_loaded=probe.model_loaded())
            else:
                error_class = failures.classify(e)
            if failures.is_backend_missing(e) and not cut:
                # REQ-018: un backend REMOTO no se arranca desde aquí, así que ni se pregunta ni
                # se intenta, valga AUTOSTART lo que valga. Con origen local, como siempre.
                local = config.backend_origin() == "local"
                # No hay nadie escuchando. Si el auto-arranque está activo, intenta levantarlo
                # (opt-in, específico de llama-swap) y reintenta una vez.
                if (
                    attempt == 1
                    and local
                    and config.AUTOSTART
                    and autostart.ensure_backend(wait=30)
                ):
                    continue
                # Sin auto-arranque, preguntar antes de rendirse. No contradice el «backend
                # opt-in»: sigue sin arrancar nada sin permiso, solo que ahora ese permiso se
                # puede dar en caliente. Si no hay a quién preguntar, o dicen que no, cae al
                # error de siempre.
                if attempt == 1 and local and not config.AUTOSTART:
                    answer = questions.ask(
                        i18n.t("mcp.question.start_backend.message", host=config.backend_host()),
                        questions.StartBackend,
                    )
                    if answer is not None and answer.start and autostart.ensure_backend(wait=30):
                        continue
                # REQ-017: la causa, con el texto único de `failures`, en vez de suponer que el
                # backend no está corriendo (con una VPN caída, lo está).
                cause = failures.connection_cause(e, loopback=_backend_on_loopback())
                return ChatResult(
                    text=ERROR_PREFIX
                    + i18n.t(
                        "mcp.error.connect",
                        detail=failures.detail(cause, host=config.backend_host(), exception=e),
                    ),
                    ok=False,
                    error="connect_error",
                    error_class=error_class,
                    connection_failure=cause.value,
                )
            if isinstance(e, httpx2.HTTPStatusError):
                status = e.response.status_code
                retry_after = (
                    _retry_after_seconds(e.response.headers.get("retry-after"))
                    if status == 429
                    else None
                )
                if status == 401:
                    # Diagnose the actual request, not a second read of the environment or
                    # keychain. A backend's error body may contain the credential it rejected.
                    key = (
                        "mcp.error.backend_auth_rejected"
                        if e.request.headers.get("authorization")
                        else "mcp.error.backend_auth_missing"
                    )
                    text = i18n.t(key, host=config.backend_host())
                elif status == 402:
                    text = i18n.t(
                        "mcp.error.payment_required",
                        host=config.backend_host(),
                        body=e.response.text[:300],
                    )
                elif status == 429:
                    text = i18n.t(
                        "mcp.error.rate_limited",
                        model=model,
                        wait=(
                            i18n.t("mcp.error.rate_limited_wait", seconds=math.ceil(retry_after))
                            if retry_after is not None
                            else ""
                        ),
                        body=e.response.text[:300],
                    )
                else:
                    text = i18n.t(
                        "mcp.error.http_status",
                        model=model,
                        status=status,
                        body=e.response.text[:300],
                    )
                return ChatResult(
                    text=ERROR_PREFIX + text,
                    ok=False,
                    error=f"http_{status}",
                    error_class=error_class,
                    error_body=text if status == 401 else e.response.text[:2000],
                    retry_after_s=retry_after,
                )
            if isinstance(e, httpx2.ReadTimeout):
                # El backend SÍ aceptó la conexión. Arrancar otro backend no arregla nada aquí.
                # Concurrency PC+Mac, lot 1 (REQ-005): the text names what llama-swap had
                # loaded, from the same sample that decided `error_class` above.
                text, cause = _read_timeout_text(model, probe)
                # Issue #572: and where the deadline went (load, earlier wait), when known.
                text, load_ms = _read_timeout_explained(model, text, cause)
                text = _with_gpu_contention(text)
                return ChatResult(
                    text=ERROR_PREFIX + text,
                    ok=False,
                    error="read_timeout",
                    error_class=error_class,
                    read_timeout_cause=cause,
                    read_timeout_load_ms=load_ms,
                )
            return ChatResult(
                text=ERROR_PREFIX + i18n.t("mcp.error.endpoint", url=config.display_url(), error=e),
                ok=False,
                error="http_error",
                error_class=error_class,
            )
        except (KeyError, IndexError, ValueError) as e:
            return ChatResult(
                text=ERROR_PREFIX + i18n.t("mcp.error.unexpected_response", model=model, error=e),
                ok=False,
                error="bad_response",
                error_class=failures.FailureClass.MODEL,
            )
        finally:
            probe.cancel()
    # Aquí había un `retry_exhausted` que no se alcanzaba nunca: los dos intentos terminan
    # siempre en un `return`, porque los dos `continue` viven bajo `attempt == 1`. No se
    # dedujo leyendo, se midió: se enumeraron las 16 formas de terminar el `try` y ninguna
    # llegó hasta aquí, y con la guarda del intento quitada el mismo experimento sí la
    # alcanzaba —control positivo—. Lo que antes prometía esa línea lo garantiza ahora
    # `tests/test_post_chat_paths.py`, que sí se ejecuta. Este `raise` deja escrito ese invariante
    # (y que la función nunca cae al final con un `None` implícito).
    raise AssertionError("_post_chat: unreachable")


_THINK_RE = re.compile(r"<think(?:ing)?>.*?</think(?:ing)?>", re.IGNORECASE | re.DOTALL)
_THINK_UNCLOSED_RE = re.compile(r"^\s*<think(?:ing)?>.*", re.IGNORECASE | re.DOTALL)


def _strip_think(s: str) -> str:
    """Quita bloques <think>/<thinking> (modelos razonadores tipo Qwen3, R1-distill).

    Cubre también el bloque sin cerrar al inicio (p. ej. truncado por max_tokens a mitad
    del razonamiento): en ese caso no queda contenido útil que rescatar.
    """
    s = _THINK_RE.sub("", s)
    s = _THINK_UNCLOSED_RE.sub("", s)
    return s.strip()


def _think_chars(content: str) -> int:
    """The characters of the `<think>` blocks that `_strip_think` removes (the surrounding
    whitespace it strips is not reasoning, so it does not count)."""
    kept = _THINK_UNCLOSED_RE.sub("", _THINK_RE.sub("", content))
    return len(content) - len(kept)


def _usage_cost(usage: Any) -> float | None:
    """`usage.cost` (OpenRouter's credits for the call) as a float, or `None` when absent or odd."""
    cost = usage.get("cost") if isinstance(usage, dict) else None
    if isinstance(cost, bool) or not isinstance(cost, (int, float)):
        return None
    if math.isnan(cost) or math.isinf(cost) or cost < 0:
        return None
    return float(cost)


def _reasoning_chars_of(data: Any) -> int | None:
    """REQ-018: how many characters of reasoning ONE backend response carried, never the text.

    `len(message.reasoning_content)` plus the `<think>` blocks in `content` (Qwen and R1-style
    models that do not split it). `None` when the response has no message to look at.
    """
    try:
        message = data["choices"][0]["message"]
    except (KeyError, IndexError, TypeError):
        return None
    if not isinstance(message, dict):
        return None
    reasoning = message.get("reasoning_content")
    content = message.get("content")
    count = len(reasoning) if isinstance(reasoning, str) else 0
    if isinstance(content, str):
        count += _think_chars(content)
    return count


# --- Turno por conjunto de modelos compatibles (daemon-reparte-el-backend, REQ-002 a REQ-009) ---
# Una operación (una llamada a una tool, con todos sus trozos y saltos) pide turno ANTES que la
# plaza y lo conserva de principio a fin; las que usan modelos que chocan en llama-swap esperan a
# que les toque en vez de quitarse el modelo una a otra. El núcleo vive en `turn.py` y la
# relación de choques en `topology.py`; aquí solo se conectan.

#: Motivo de REQ-002 cuando el backend no es de loopback (la Mac contra la PC): sin turno. El valor
#: vive en `topology` para que `topology.reason_text` lo diga en el idioma vigente (B2a).
NO_TURN_REMOTE_BACKEND = topology.REMOTE_BACKEND


def _refresh_topology() -> None:
    """Gancho por tic de cada espera de turno: relee la topología (REQ-009, REQ-003 punto 5).

    Sin esto, una espera ya en cola seguiría con la relación de choques vieja hasta que alguien
    llegara o saliera. `foto()` no toca el disco si la `mtime` y el tamaño no cambian. Nunca
    lanza: un fallo aquí no puede tumbar una espera.
    """
    try:
        _topology()
    except Exception:  # la relectura es una mejora; la espera sigue con la relación que tenía
        pass
    # Concurrency PC+Mac, lot 3 (REQ-012): each tick of a local wait also reaps the expired leases
    # of remote operations, so a dead Mac never holds a local wait past `TURN_LEASE_S`.
    for hook in tuple(TURN_TICK_HOOKS):
        try:
            hook()
        except Exception:  # same rule: a hook never breaks a wait
            pass


#: Called on each tick of a local turn wait, after the topology is reread (`_refresh_topology`).
#: `turn_leases` registers its reaper here on the first lease.
TURN_TICK_HOOKS: list[Callable[[], None]] = []


def _new_turn() -> turn.Turn:
    # La relación de choques real llega con la primera foto (`_on_snapshot_seen`), antes de que nadie
    # pida turno; la de partida no decide nada.
    return turn.Turn(
        lambda _a, _b: False,
        turn_max_s=config.TURN_MAX_S,
        on_tick=_refresh_topology,
        yield_s=config.TURN_YIELD_S,
        overtake=turn.Overtake.from_config(),
    )


_turn = _new_turn()
_turn_lock = threading.Lock()


@dataclass
class _TurnVersion:
    """La versión de la foto de topología que rige en `_turn` (REQ-009); `None` sin foto aún."""

    value: int | None = None


_turn_version = _TurnVersion()


def _reset_turn() -> None:
    """El estado del turno, a cero, con el `TURN_MAX_S` y el `TURN_YIELD_S` vigentes (tests)."""
    global _turn
    with _turn_lock:
        _turn = _new_turn()
        _turn_version.value = None


def _on_snapshot_seen(snapshot: topology.Snapshot) -> None:
    """REQ-009: una foto de versión nueva rige desde la siguiente concesión.

    Solo hacia delante: dos hilos que leen fotos distintas pueden llegar aquí en orden inverso, y
    la más vieja no puede pisar a la nueva.
    """
    with _turn_lock:
        if _turn_version.value is None or snapshot.version > _turn_version.value:
            _turn.topology_change(snapshot.clashes)
            _turn_version.value = snapshot.version


def _topology() -> topology.Snapshot | topology.NoTopology:
    """La foto de topología, o el motivo de que no haya turno (REQ-002).

    Cualquier `NoTopology`, sea cual sea su motivo, es «sin turno». Un backend que no es de
    loopback va sin turno aunque haya config: su llama-swap no es el de `LLAMASWAP_CONFIG`.
    """
    if not _backend_on_loopback():
        return topology.NoTopology(NO_TURN_REMOTE_BACKEND)
    snapshot = topology.snapshot()
    if isinstance(snapshot, topology.Snapshot):
        _on_snapshot_seen(snapshot)
    return snapshot


def _operation_topology() -> topology.Snapshot | topology.NoTopology:
    """The topology an operation of THIS process asks its turn with (`_OperationTurn`).

    The same as `_topology`; apart only so the in-process tests of the remote turn (lot 4) can
    play a Mac (no topology, remote backend) while the lease table of the same process plays the
    PC's daemon (topology on loopback).
    """
    return _topology()


def _remote_turn_url(snapshot: topology.Snapshot | topology.NoTopology) -> str | None:
    """The daemon to ask for a remote turn, or `None` (REQ-020/021).

    A local topology rules (REQ-020: with topology and backend on loopback, the local turn even
    with `TURN_URL`). Without one, `remote_turn.turn_url` decides: `auto` asks only when the
    backend is another machine's; local-only use gets `None` here, so it never sends a request
    (REQ-040).
    """
    if isinstance(snapshot, topology.Snapshot):
        return None
    return remote_turn.turn_url(remote_backend=snapshot.reason == NO_TURN_REMOTE_BACKEND)


def _real_model_name(model: str) -> str:
    """The id llama-swap shows in `/running` for `model` (an alias resolves to its model), or
    `model` itself without topology (remote backend, no config): then names are compared as sent."""
    if not _backend_on_loopback():
        return model
    snapshot = topology.snapshot()
    if isinstance(snapshot, topology.Snapshot):
        return snapshot.resolve(model) or model
    return model


# --- Afinidad (REQ-010 a REQ-017 y los miembros de `loaded` de REQ-019, T15) -------------------
# Un alternativo con celda aprobada y vigente (`matrix`) que ya está cargado responde en lugar del
# modelo del rol. Solo en local (el turno exige topología y loopback: `_topology`), nunca con modelo
# explícito, y solo en la primera llamada de la operación: los trozos siguientes siguen en él.

#: Lo que puede fallar al tomar la foto de REQ-013: cualquiera deja el dato como «no se sabe».
_AFFINITY_QUERY_ERRORS = (llamaswap_api.QueryError, httpx2.HTTPError, ValueError, OSError)
#: Espera de backend en la primera llamada a partir de la cual, sin vuelo ajeno, la afinidad
#: se apunta como fallida: el modelo tuvo que cargarse (las cargas medidas, de 6 a 14 s; REQ-016).
_AFFINITY_FAILED_WAIT_MS = 3000
#: Tope de cada consulta de la foto de REQ-013, conexión incluida: se hace con la plaza en la mano
#: y REQ-004 solo deja esperar cosas externas con tope (1 s por consulta).
_AFFINITY_QUERY_CAP_S = 1.0

#: Llamadas al backend en vuelo de ESTE daemon, por modelo: la foto de `/api/events` las cuenta
#: también, y `affinity_foreign_flight` solo quiere las de otros clientes (REQ-016).
_own_calls: dict[str, int] = {}
_own_calls_lock = threading.Lock()


@contextmanager
def _own_call(model: str) -> Generator[None, None, None]:
    with _own_calls_lock:
        _own_calls[model] = _own_calls.get(model, 0) + 1
    try:
        yield
    finally:
        with _own_calls_lock:
            _own_calls[model] -= 1


def _own_calls_of(model: str) -> int:
    with _own_calls_lock:
        return _own_calls.get(model, 0)


def _affinity_prompt(tool: str) -> str | None:
    """El prompt de la huella de una tool, construido con el código VIGENTE (REQ-010).

    Los mismos parámetros que usó el corpus de la evaluación (`matrix.PROMPT_INPUTS`) pasan por
    las mismas funciones que usa la tool: si cambia `_guard` o el texto de la tool, cambia la
    huella y la celda queda «sin base». `None` si la tool no tiene celda posible.
    """
    builders: dict[str, Callable[[Any], str]] = {
        "local_translate": _translate_system,
        "local_lint_summary": _lint_system,
        "local_delegate": _guard,
    }
    inputs = matrix.PROMPT_INPUTS.get(tool)
    builder = builders.get(tool)
    if inputs is None or builder is None:
        return None
    return matrix.joined_prompt([builder(value) for value in inputs])


def _model_config(snapshot: topology.Snapshot, model: str) -> dict[str, Any] | None:
    """La entrada de `model` en la config de llama-swap, reducida a lo que mira la huella."""
    if snapshot.resolve(model) is None:
        return None
    return {"cmd": snapshot.cmd(model) or ""}


def _approved_alternatives(
    tool: str | None,
    role_name: str | None,
    role_model: str,
    snapshot: topology.Snapshot,
    size: int = 0,
) -> tuple[str, ...]:
    """Los alternativos de la matriz para esta tool y este rol: aprobados, en una dirección de
    REQ-011, vigentes (huella) y que admiten el tamaño (REQ-014). Sin red: solo config y disco."""
    if tool is None or role_name is None:
        return ()
    roles = config.models_by_role()
    prompt = _affinity_prompt(tool)
    language = i18n.response_language().value
    found: list[str] = []
    for cell in matrix.CELLS:
        if cell.tool != tool or cell.alternative in found or cell.compared_role != role_model:
            continue
        if not matrix.applies_to_language(cell, language):
            continue  # measured with the prompt of another response language
        if not matrix.allowed_direction(cell, role_name, roles):
            continue
        if cell.alternative not in config.ALLOWED_MODELS:
            continue
        if size > config.max_chars_for(cell.alternative):
            continue
        if not matrix.is_current(cell, _model_config(snapshot, cell.alternative), prompt):
            continue
        found.append(cell.alternative)
    return tuple(found)


def _activity_end(row: dict[str, Any] | None) -> float | None:
    """La hora de fin de la última petición (`timestamp` de v255, ISO con zona y truncada al
    segundo: T2 (a)), en segundos del reloj del sistema. `None` si no se puede leer."""
    stamp = row.get("timestamp") if row else None
    if not isinstance(stamp, str):
        return None
    try:
        return datetime.fromisoformat(stamp).timestamp()
    except ValueError:
        return None


def _affinity_observe(
    alternatives: Collection[str], snapshot: topology.Snapshot
) -> matrix.Observed:
    """La foto `observado` de REQ-013, con la plaza ya en la mano y tope de 1 s por consulta.

    En orden: `/running`, la foto `inflight` de `/api/events` y, la última y solo si hace falta,
    `/api/metrics/activity` del id real de cada alternativo. Lo que falla queda sin dato y ese
    alternativo no cuenta como cargado con margen. `ahora` sale de `time.time()` (REQ-013).
    """
    backend = llamaswap_api.local_backend()
    cap = _AFFINITY_QUERY_CAP_S

    def real(model: str) -> str:
        return snapshot.resolve(model) or model

    observed = matrix.Observed(
        now=time.time(),
        margin_s=config.AFFINITY_MARGIN_S,
        clashes=snapshot.clashes,
        alias={model: real(model) for model in alternatives},
    )
    try:
        running = llamaswap_api.running(backend, cap_s=cap)
    except _AFFINITY_QUERY_ERRORS:
        return observed
    ttl: dict[str, int] = {}
    for entry in running:
        value = entry["ttl"]
        if value is None or value < 0:
            value = snapshot.effective_ttl(entry["id"])
        if value is not None:
            ttl[real(entry["id"])] = value
    ready = frozenset(real(e["id"]) for e in running if e["state"] == "ready")
    observed = replace(observed, ready=ready, ttl=ttl)
    try:
        requests = llamaswap_api.in_flight_requests(backend, cap_s=cap, connect_s=cap)
    except _AFFINITY_QUERY_ERRORS:
        return observed
    # Step 0 of concurrency PC+Mac: the requests seen, with their machine when they say it.
    concurrency.note_inflight(requests)
    counts: dict[str, int] = {}
    for request in requests:
        name = str(request["model"])
        counts[name] = counts.get(name, 0) + 1
    in_flight: dict[str, int] = {}
    for model, count in counts.items():
        in_flight[real(model)] = in_flight.get(real(model), 0) + count
    observed = replace(observed, in_flight=in_flight)
    last_end: dict[str, float] = {}
    for model in alternatives:
        if not observed.needs_activity(model):
            continue
        try:
            end = _activity_end(llamaswap_api.activity(backend, real(model), cap_s=cap))
        except _AFFINITY_QUERY_ERRORS:
            continue
        if end is not None:
            last_end[real(model)] = end
    return replace(observed, last_end=last_end)


def _affinity_loaded_provider(
    tool: str | None,
    has_failed: str,
    own_items: frozenset[str],
    nobody_else: bool,
    role_name: str | None,
) -> tuple[str, ...]:
    """Los miembros de `loaded` (REQ-019): los alternativos aprobados y vigentes para la tool,
    distintos del que falló, que están en `propios` o, si el daemon no tiene a nadie más en
    `activos`, todos (el «cargado con margen» lo decide REQ-012 al conceder, con la plaza y la
    foto). Sin topología no hay celda vigente: `()` sin tocar la red."""
    snapshot = _topology()
    role_model = config.models_by_role().get(role_name or "")
    if not isinstance(snapshot, topology.Snapshot) or role_model is None:
        return ()
    return tuple(
        model
        for model in _approved_alternatives(tool, role_name, role_model, snapshot)
        if model != has_failed and (model in own_items or nobody_else)
    )


chains.register_loaded_provider(_affinity_loaded_provider)


class _OperationTurn:
    """El turno de UNA operación (REQ-003): se pide antes que la plaza y dura toda la operación.

    `ensure(modelo)` va justo antes de pedir la plaza de cada llamada. Si la operación ya tiene
    turno para ese modelo, no hace nada; si no —la primera llamada, o un salto de respaldo—, suelta
    el que tuviera y pide uno al final de la cola (REQ-006). Sin topología, con backend remoto o
    con un modelo que la config no conoce, no pide nada (REQ-002).

    Con afinidad (T15), la primera llamada pide `A = {rol} ∪ alternativos aprobados`; si la
    concesión trae varios, el modelo se elige con la plaza ya en la mano (`pick`, REQ-003
    «Elección» y REQ-012). Un salto a `loaded` pide turno con sus miembros y `direct` vacío
    (`ensure_loaded`).
    """

    def __init__(
        self,
        entry_id: int,
        role_model: str,
        tool: str | None = None,
        *,
        role_name: str | None = None,
        explicit: bool = False,
    ) -> None:
        self.entry_id = entry_id
        #: La tool de la operación: los miembros de `loaded` dependen de ella (REQ-019).
        self.tool = tool
        self.op_id = f"{os.getpid()}:{entry_id}"
        #: El modelo del rol de la operación: decide el de una concesión forzada (REQ-007).
        self.role = role_model
        #: El nombre del rol (`mechanical`…): las direcciones de la afinidad dependen de él.
        self.role_name = role_name
        #: Un modelo pedido por quien llama nunca usa afinidad (REQ-011).
        self.explicit = explicit
        #: El modelo para el que se pidió turno por última vez (o se decidió ir sin él).
        self.model: str | None = None
        self.wait_ms = 0
        self.forced = False
        #: Veces que la operación cedió el turno entre dos trozos (PC+Mac, REQ-030 y REQ-032).
        self.yields = 0
        self._turn: turn.Turn | None = None
        #: The turn held in the daemon of the backend's machine (PC+Mac, lot 4), if any.
        self._remote: remote_turn.RemoteLease | None = None
        #: `remote_turn` of the usage event (REQ-026): `None` for a local operation.
        self.remote_turn: str | None = None
        #: The turn URL whose blind place this operation holds (#577): it goes to the backend
        #: without a turn because that daemon is unreachable, one operation at a time.
        self._blind: str | None = None
        self._snapshot: topology.Snapshot | None = None
        self._chain: tuple[str, ...] = ()
        #: La reserva concedida tiene que reducirse eligiendo con la plaza en la mano.
        self._pending = False
        #: El turno pendiente es el de un salto a `loaded` (REQ-019).
        self._loaded_hop = False
        #: Ya hubo una primera llamada: la afinidad solo se decide en ella.
        self._started = False
        #: Tras ceder el turno (PC+Mac, REQ-030), la siguiente petición decide la afinidad de nuevo.
        self._decide_again = False
        #: El alternativo que eligió la afinidad mientras siga siendo el modelo de la operación.
        self.affinity: str | None = None
        #: El alternativo que eligió la afinidad, aunque después un salto la apagara: el motivo de
        #: un respaldo posterior es su fallo (REQ-015) y el evento deja rastro de él.
        self.affinity_tried: str | None = None
        self.affinity_foreign_flight: int | None = None
        #: La clase con la que falló el alternativo cuando un salto apagó la afinidad.
        self._dropped_class: str | None = None
        self._first_wait_ms: int | None = None
        #: Phases and backend observations of the operation, for the usage log (step 0).
        self.trace = concurrency.start(role_model)
        token = cancellation.current()
        if token is not None:
            # A call that stops before writing its event (`_log_stopped`) logs these phases too.
            token.concurrency_trace = self.trace

    # --- pedir turno -------------------------------------------------------------------------

    def _on_wait_factory(self) -> tuple[Callable[[int, tuple[str, ...]], None], list[bool]]:
        waiting = [False]

        def on_wait(position: int, in_use: tuple[str, ...]) -> None:
            # Los datos primero: el panel nunca ve `local_wait: "turn"` sin `turn_in_use`.
            _inflight_turn(self.entry_id, in_use, position)
            if not waiting[0]:
                waiting[0] = True
                _inflight_local_wait(self.entry_id, "turn")

        return on_wait, waiting

    def _waiting_for(
        self,
        turn_state: turn.Turn | None,
        wait: Callable[[turn.OnWait, Callable[[], bool] | None], turn.Grant],
        *,
        remote: remote_turn.RemoteLease | None = None,
    ) -> turn.Grant:
        """Una espera de turno con su contabilidad: `turn_wait_ms` y las claves del panel.

        Si la llamada se cancela mientras espera, sale de la cola en el acto (`CallCancelled`).
        With `remote` (PC+Mac, lot 4) the wait is in another machine's daemon: the same
        accounting, the progress text names that machine (REQ-023) and the saturated queue is
        measured with that daemon's clock (REQ-024).
        """
        on_wait_marks, waiting = self._on_wait_factory()
        token = cancellation.current()
        wake = remote.wake if remote is not None else getattr(turn_state, "wake", None)
        remove = token.on_cancel(wake) if token is not None and wake is not None else (lambda: None)
        t0 = time.monotonic()
        # Issue #476: the queue is saturated when this ONE wait goes past `QUEUE_MAX_WAIT_S`.
        limit = _queue_limit_s()
        seen: dict[str, Any] = {"position": None, "in_use": (), "saturated": False}

        def stalled() -> float:
            return remote.stalled_s(t0) if remote is not None else _queue_stalled_s(t0)

        def on_wait(position: int, in_use: tuple[str, ...]) -> None:
            seen["position"], seen["in_use"] = position, in_use
            on_wait_marks(position, in_use)

        def stop() -> bool:
            if token is not None and token.is_cancelled():
                return True
            if limit > 0 and stalled() > limit:
                seen["saturated"] = True
                return True
            if remote is not None and limit > 0 and time.monotonic() - t0 > 2 * limit:
                # Our own cap (review of #502): a daemon that keeps saying `stalled_s: 0` does
                # not hold the operation past twice the limit.
                seen["saturated"] = True
                return True
            return False

        if remote is not None:
            _call_status(turn_host=remote.daemon_host)
        try:
            try:
                if remote is None:
                    with concurrency.phase("turn"):
                        grant = wait(on_wait, stop)
                else:
                    grant = self._remote_wait(wait, on_wait, stop)
            except turn.AbandonedWait:
                cancellation.checkpoint()
                if seen["saturated"]:
                    fields = {
                        "stalled": round(stalled()),
                        "waited": round(time.monotonic() - t0),
                        "position": seen["position"] or 1,
                        "models": ", ".join(seen["in_use"]) or "-",
                    }
                    if remote is not None:
                        message = i18n.t(
                            "mcp.error.queue_saturated_remote_turn",
                            host=remote.daemon_host,
                            **fields,
                        )
                    else:
                        message = i18n.t("mcp.error.queue_saturated_turn", **fields)
                    raise QueueSaturated(message) from None
                raise
        finally:
            remove()
            if remote is not None:
                _call_status(turn_host=None)
            if waiting[0]:
                # Al conceder (o al salir por error), las tres claves fuera (REQ-008).
                waited_ms = int((time.monotonic() - t0) * 1000)
                self.wait_ms += waited_ms
                if token is not None:
                    token.turn_wait_ms += waited_ms
                _inflight_local_wait(self.entry_id, None)
                _inflight_turn(self.entry_id, None, None)
        _note_queue_progress()  # the turn changed hands (issue #476)
        if grant.forced:
            self.forced = True
        return grant

    @staticmethod
    def _remote_wait(
        wait: Callable[[turn.OnWait, Callable[[], bool] | None], turn.Grant],
        on_wait: turn.OnWait,
        stop: Callable[[], bool],
    ) -> turn.Grant:
        """A remote turn wait, timed as the `turn` phase (REQ-026) unless the daemon is unusable.

        An unusable daemon means no turn, as before this lot: its event keeps the phases it had
        (no `turn`), and only `remote_turn` says why. That attempt stays in the trace as the
        unpublished `turn_unusable` phase, so a read deadline's text still counts it.
        """
        trace = concurrency.current()
        ts0, t0 = time.time(), time.monotonic()
        name = "turn"
        try:
            return wait(on_wait, stop)
        except remote_turn.Unusable:
            name = concurrency.TURN_UNUSABLE_PHASE
            raise
        finally:
            if trace is not None:
                with suppress(Exception):  # observing never breaks the call it observes
                    trace.record(name, ts0, time.time(), int((time.monotonic() - t0) * 1000))

    def _reset(self) -> None:
        self.release_slot()
        # `model` se fija solo al conceder o al decidir «sin turno»: si `request` sale con error,
        # la operación no queda creyéndose con un turno que no tiene.
        self.model = None
        self._pending = False
        self._loaded_hop = False

    def ensure(
        self, model: str, chain: Sequence[str] = (), *, hop: bool = False, size: int = 0
    ) -> None:
        if not hop and self._turn is not None and self._turn.must_yield(self.op_id):
            # PC+Mac, REQ-030: ceder entre dos trozos, antes de las dos salidas tempranas de
            # abajo. Los trozos de una operación van en serie y `ensure` corre sin plaza, así que
            # no queda ningún envío propio en vuelo. Suelta el turno, olvida la afinidad y vuelve
            # a pedirlo al final de la cola (la espera suma en `turn_wait_ms` y en la fase `turn`).
            # La afinidad se decide de nuevo al volver (REQ-030): ceder no es un fallo del
            # alternativo, así que tampoco deja `affinity_dropped` en el evento. Si un salto ya la
            # había apagado por un fallo (`affinity_tried` sin `affinity`), no se vuelve a probar.
            if self.affinity is not None:
                self.affinity_tried = None
                self.affinity_foreign_flight = None
            self._decide_again = self.affinity_tried is None
            self.affinity = None
            self._reset()
            self.yields += 1
        if not hop and self._remote is not None:
            # PC+Mac, lot 4: the remote turn's flags, read before each send. `yield` (REQ-030):
            # give it back and ask again at the end of the queue, like a local yield. `lost`
            # (`expired`, REQ-025 case 3): the call that was running is not repeated, but the next
            # send asks for the turn again before going to the backend.
            if self._remote.yield_requested.is_set():
                self._reset()
                self.yields += 1
            elif self._remote.lost.is_set():
                self._reset()
        if not hop and self._blind is not None and remote_turn.blind_contended(self._blind):
            # Issue #577: a long chunked operation without a turn does not keep the blind place
            # for all its chunks while others wait: it gives it back between two chunks and
            # queues again behind them, as a local turn yields (REQ-030).
            self._reset()
        if not hop and self.affinity is not None and model == self.role:
            return  # los trozos siguientes siguen en el alternativo que eligió la afinidad
        if hop:
            self.affinity = None
        if self.model == model and not self._pending:
            return
        self._reset()
        snapshot = _operation_topology()
        if not isinstance(snapshot, topology.Snapshot) or snapshot.resolve(model) is None:
            url = _remote_turn_url(snapshot)
            if url is not None:
                self._remote_grant(url, model, chain)
                return
            # Sin turno para todo lo que quede con este modelo, también si el motivo era pasajero
            # (un `ilegible` por un `OSError`): REQ-002, cualquier `NoTopology` es «sin turno».
            self.model = model
            return
        acceptable = {model}
        decide = not self._started or self._decide_again
        self._decide_again = False
        if not hop and decide and not self.explicit and model == self.role:
            acceptable.update(
                _approved_alternatives(self.tool, self.role_name, self.role, snapshot, size)
            )
        # Aclarado el 2026-10-07: el destino de un salto entra en `A'` como el rol (`direct`),
        # y `role` sigue siendo el original, que es el que mira una concesión forzada.
        request = turn.PendingRequest(
            self.op_id,
            frozenset(acceptable),
            self.role,
            chain_order=tuple(chain),
            direct=frozenset({model}),
            tool=self.tool,
        )
        self._grant(request, snapshot, chain, requested=model)

    def ensure_loaded(self, members: Sequence[str], chain: Sequence[str] = ()) -> bool:
        """El salto a `loaded` (REQ-019): turno con sus miembros y `direct` vacío; el modelo se
        elige al conceder (`pick`). `False` sin topología: entonces el salto va al primer miembro,
        como a un destino suelto (T12)."""
        self.affinity = None
        self._reset()
        snapshot = _operation_topology()
        known = [
            m for m in members if isinstance(snapshot, topology.Snapshot) and snapshot.resolve(m)
        ]
        if not isinstance(snapshot, topology.Snapshot) or not known:
            return False
        request = turn.PendingRequest(
            self.op_id, frozenset(known), self.role, chain_order=tuple(chain), tool=self.tool
        )
        self._loaded_hop = True
        self._grant(request, snapshot, chain, requested=None)
        return True

    def _grant(
        self,
        request: turn.PendingRequest,
        snapshot: topology.Snapshot,
        chain: Sequence[str],
        *,
        requested: str | None,
    ) -> None:
        turn_state = _turn
        grant = self._waiting_for(
            turn_state,
            lambda on_wait, stop: turn_state.request(request, on_wait, should_stop=stop),
        )
        self._turn = turn_state
        self._snapshot = snapshot
        self._chain = tuple(chain)
        if grant.model is not None and not self._loaded_hop:
            # Con un solo modelo en `A'`, ese (REQ-003, «Elección»).
            self.model = grant.model
            if requested is not None and grant.model != requested:
                self.affinity = self.affinity_tried = grant.model
        else:
            self._pending = True

    def _remote_grant(self, url: str, model: str, chain: Sequence[str]) -> None:
        """The turn for `model` in the daemon at `url` (PC+Mac, lot 4, REQ-022..025).

        Granted: the lease is kept (`release_slot` gives it back). Unusable, `no_turn` or `self`:
        the operation goes on without a turn for this model, as before, and the event says why.
        `QueueSaturated` and `CallCancelled` leave as in a local wait, with the lease released.
        """
        token = cancellation.current()
        entry = (token.entry if token is not None else None) or {}
        entry_id = self.entry_id
        lease = remote_turn.RemoteLease(
            url,
            # `-` and not `:`: the daemon cleans names to `[A-Za-z0-9._-]`, and `12:34` and
            # `1:234` would both become `1234`.
            op=f"{os.getpid()}-{entry_id}",
            host=config.machine_name(),
            tool=self.tool or "unknown",
            model=model,
            role=self.role_name or "",
            chain=tuple(chain),
            chars_in=int(entry.get("chars_in") or 0),
            chunks=entry.get("pieces"),
            beat=lambda: _beat_state(entry_id),
        )
        granted = False
        try:
            grant = self._waiting_for(
                None, lambda on_wait, stop: lease.acquire(on_wait, stop), remote=lease
            )
            granted = True
        except remote_turn.Unusable as unusable:
            self.remote_turn = unusable.reason
            if unusable.reason == remote_turn.UNREACHABLE:
                self._go_blind(url)
            self.model = model
            return
        finally:
            if not granted:
                lease.release()  # cancelled, saturated or unusable: nothing stays at the daemon
        self._remote = lease
        self.model = model
        self.remote_turn = remote_turn.FORCED if grant.forced else remote_turn.GRANTED
        with suppress(Exception):  # the cut never breaks a call
            # The turn answers again: whatever made the backend run out of time is coordinated.
            cooldown.remote_turn_cut().record_success(cooldown.backend_key())

    def _go_blind(self, url: str) -> None:
        """Without a turn because its daemon is unreachable (#577): one operation at a time.

        Waits for the blind place of `url` (cancellable, counted as a turn wait and as the trace's
        `blind` phase). With the remote turn's cut open, before or while waiting, the call is not
        sent: `RemoteTurnDown`.
        """
        cut = cooldown.remote_turn_cut()
        key = cooldown.backend_key()
        token = cancellation.current()
        t0 = time.monotonic()
        waiting = [False]

        def cut_open() -> bool:
            try:
                return cut.lookup(key) is not None
            except Exception:  # an unreadable cut is no cut, as in `cooldown`
                return False

        def on_wait() -> None:
            waiting[0] = True
            _inflight_local_wait(self.entry_id, "turn")

        limit = _queue_limit_s()
        saturated: list[tuple[float, int]] = []

        def stop() -> bool:
            if token is not None and token.is_cancelled():
                return True
            stalled = remote_turn.blind_stalled_s(url, t0)
            if limit > 0 and stalled > limit:
                # Issue #476 for this queue too: a place that does not change hands is said now.
                saturated.append((stalled, remote_turn.blind_position(url, self.op_id)))
                return True
            return False

        try:
            # Timed in the trace too (unpublished `blind` phase): a read deadline's text counts it.
            with concurrency.phase(concurrency.BLIND_PHASE):
                remote_turn.hold_blind(
                    url,
                    self.op_id,
                    should_stop=stop,
                    cut_open=cut_open,
                    on_wait=on_wait,
                )
        except turn.AbandonedWait:
            cancellation.checkpoint()
            if saturated:
                stalled, position = saturated[0]
                raise QueueSaturated(
                    i18n.t(
                        "mcp.error.queue_saturated_remote_turn",
                        host=remote_turn.daemon_host(url),
                        stalled=round(stalled),
                        waited=round(time.monotonic() - t0),
                        position=position,
                        models="-",
                    )
                ) from None
            raise
        except remote_turn.BlindCut:
            raise RemoteTurnDown(self._remote_turn_down_text(url, cut, key)) from None
        finally:
            if waiting[0]:
                waited_ms = int((time.monotonic() - t0) * 1000)
                self.wait_ms += waited_ms
                if token is not None:
                    token.turn_wait_ms += waited_ms
                _inflight_local_wait(self.entry_id, None)
        self._blind = url

    @staticmethod
    def _remote_turn_down_text(url: str, cut: cooldown.CooldownState, key: str) -> str:
        active = None
        with suppress(Exception):
            active = cut.lookup(key)
        until = active.until if active is not None else time.time()
        return ERROR_PREFIX + i18n.t(
            "mcp.error.remote_turn_down",
            host=remote_turn.daemon_host(url),
            until=datetime.fromtimestamp(until, UTC).strftime("%H:%M:%S UTC"),
            remaining=_machine(active.remaining_s if active is not None else 0.0),
        )

    def blind_note(self) -> str | None:
        """The note a failed attempt made without a turn carries (#577), or `None`."""
        if self._blind is None:
            return None
        return i18n.t("mcp.error.no_remote_turn_note", host=remote_turn.daemon_host(self._blind))

    # --- elegir con la plaza en la mano ------------------------------------------------------

    def pick(self) -> tuple[str | None, bool]:
        """El modelo de esta llamada, ya con la plaza (REQ-003, «Elección»; REQ-012).

        `(modelo, False)` para enviar; `(None, False)` si la operación volvió a la cabeza de la
        cola (tras una forzada ajena): quien llama suelta la plaza y espera con `wait_again`;
        `(None, True)` si el salto a `loaded` no tiene ya ningún miembro que cumpla REQ-012: se
        salta sin gastar salto (REQ-019).
        """
        if not self._pending:
            return self.model, False
        assert self._turn is not None and self._snapshot is not None
        state = self._turn.snapshot()
        mine = state.active(self.op_id)
        reserve = mine.reserve if mine is not None else frozenset()
        others = [a for a in state.actives if a.id != self.op_id]
        own = frozenset(a.chosen for a in others if a.chosen is not None)
        observed = None
        if matrix.needs_snapshot(reserve, self.role, own):
            observed = _affinity_observe(reserve - {self.role}, self._snapshot)
        choice = matrix.choose(
            reserve,
            self.role,
            observed,
            own,
            approved=reserve - {self.role},
            chain_order=self._chain,
        )
        if choice is None:
            self._reset()
            return None, True
        candidates = [choice]
        if self.role in reserve and choice != self.role:
            candidates.append(self.role)
        model = self._turn.choose_without_waiting(self.op_id, candidates)
        if model is None:
            return None, False
        self._pending = False
        self.model = model
        if not self._loaded_hop and model != self.role:
            self.affinity = self.affinity_tried = model
            if observed is not None and observed.in_flight is not None:
                in_flight = observed.in_flight.get(observed.real(model), 0)
                self.affinity_foreign_flight = max(0, in_flight - _own_calls_of(model))
        self._loaded_hop = False
        return model, False

    def wait_again(self) -> None:
        """Sin plaza: espera la nueva concesión tras volver a la cabeza (REQ-004)."""
        assert self._turn is not None
        turn_state = self._turn
        self._waiting_for(
            turn_state,
            lambda on_wait, stop: turn_state.wait_for_grant(self.op_id, on_wait, should_stop=stop),
        )

    def note_attempt(self, attempt: Attempt) -> None:
        """La primera llamada al alternativo: su espera de backend decide `affinity_failed`."""
        self._started = True
        if attempt.model == self.affinity_tried and not attempt.ok and self._dropped_class is None:
            self._dropped_class = _class_value(attempt.error_class)
        if self._blind is not None:
            # Issue #577: an attempt made without a turn because its daemon is unreachable feeds
            # the remote turn's cut; a success clears it. Only a read deadline counts, whatever
            # its class (`capacity_or_load` with the model not loaded): a 5xx at once (a model
            # that failed to load, an OOM, a 503 "loading") says nothing of a busy backend.
            # Its cause (`busy`/`model_swap`) is not looked at: this process sends one attempt
            # at a time here, and without the turn daemon nobody can say whose the load was.
            with suppress(Exception):  # the cut never breaks a call
                cut, key = cooldown.remote_turn_cut(), cooldown.backend_key()
                if attempt.ok:
                    cut.record_success(key)
                elif _cuts_remote_turn(attempt.error):
                    cut.record_failure(key, failures.FailureClass.READ_TIMEOUT)
        if self._first_wait_ms is None and attempt.model == self.affinity:
            timings = attempt.timings or {}
            inference = sum(v for v in (timings.get("prompt_ms"), timings.get("predicted_ms")) if v)
            self._first_wait_ms = max(0, int(attempt.ms - inference))

    def release_slot(self) -> None:
        """Sale de `actives`. Idempotente; va en el `finally` de cada operación (REQ-007)."""
        if self._turn is not None:
            self._turn.release_slot(self.op_id)
            self._turn = None
            _note_queue_progress()  # the turn changed hands (issue #476)
        if self._remote is not None:
            # PC+Mac, lot 4 (REQ-022): the remote lease goes in the same `finally`.
            lease, self._remote = self._remote, None
            lease.release()
        if self._blind is not None:
            # Issue #577: the blind place goes in the same `finally` too.
            url, self._blind = self._blind, None
            remote_turn.release_blind(url, self.op_id)

    def log_fields(self) -> dict:
        fields: dict[str, Any] = {
            "turn_wait_ms": self.wait_ms,
            "turn": "forced" if self.forced else None,
        }
        if self.remote_turn is not None:
            fields["remote_turn"] = self.remote_turn  # REQ-026; absent for a local operation
        if self.yields:
            fields["turn_yields"] = self.yields
        if self.affinity is not None:
            fields["routing"] = "affinity"
            fields["affinity_foreign_flight"] = self.affinity_foreign_flight
            fields["affinity_failed"] = (
                self.affinity_foreign_flight == 0
                and self._first_wait_ms is not None
                and self._first_wait_ms >= _AFFINITY_FAILED_WAIT_MS
            ) or None
        elif self.affinity_tried is not None:
            fields["affinity_dropped"] = self.affinity_tried
            fields["affinity_dropped_class"] = self._dropped_class
        with suppress(Exception):
            fields["concurrency_trace"] = self.trace.log_fields()
        return fields


def _take_slot(
    slots: threading.BoundedSemaphore,
    entry_id: int | None,
    waiters: _WaiterCount,
    capacity: int,
) -> None:
    token = cancellation.current()
    if token is not None:
        token.check()
    if slots.acquire(blocking=False):
        return
    if entry_id is not None:
        _inflight_local_wait(entry_id, "slot")
    t0 = time.monotonic()
    limit = _queue_limit_s()
    waiters.enter()
    try:
        if token is None and limit <= 0:
            slots.acquire()
        else:
            while not slots.acquire(timeout=cancellation.POLL_S):
                if token is not None:
                    token.check()
                stalled = _queue_stalled_s(t0)
                if limit > 0 and stalled > limit:
                    raise QueueSaturated(
                        i18n.t(
                            "mcp.error.queue_saturated_slot",
                            stalled=round(stalled),
                            waited=round(time.monotonic() - t0),
                            busy=capacity,
                            waiting=waiters.others(),
                        )
                    )
    finally:
        waiters.leave()
        if token is not None:
            token.slot_wait_ms += int((time.monotonic() - t0) * 1000)
        if entry_id is not None:
            _inflight_local_wait(entry_id, None)


@contextmanager
def _slot(entry_id: int | None) -> Generator[None, None, None]:
    """Hold one global backend slot and publish the local wait until it is acquired."""
    slots = _chat_slots
    token = cancellation.current()
    with concurrency.phase("slot"):
        _take_slot(
            slots,
            entry_id,
            _slot_waiters,
            getattr(slots, "_initial_value", None) or config.MAX_CONCURRENT_REQUESTS,
        )
    # Concurrency PC+Mac, lot 1: the sends made with this place, so `_send` knows its entry and
    # the place can stop their `waiting_backend` watches when it is let go (REQ-002).
    watches: list[concurrency.SendWatch] = []
    slot_ctx = _SLOT_SENDS.set((entry_id, watches))
    try:
        if token is not None:
            token.check()
        if entry_id is not None:
            _inflight_in_backend(entry_id, True)  # issue #477: `state: running` in /api/inflight
        with turn.slot_taken():
            yield
    finally:
        with suppress(ValueError):  # another context (never expected): the value dies with it
            _SLOT_SENDS.reset(slot_ctx)
        for watch in watches.copy():  # an abandoned send may remove its own meanwhile
            watch.stop()  # safety net: an abandoned send's watch writes nothing more
        if entry_id is not None:
            _inflight_in_backend(entry_id, False)
        slots.release()
        _note_queue_progress()  # a slot changed hands (issue #476)


#: Concurrency PC+Mac, lot 1: the entry and the watches of the place `_slot` holds right now.
_SLOT_SENDS: contextvars.ContextVar[tuple[int | None, list[concurrency.SendWatch]] | None] = (
    contextvars.ContextVar("local_delegate_slot_sends", default=None)
)


def _resolved_model_name(model: str) -> str | None:
    """The id llama-swap shows for `model`, or `None` when it cannot be known (REQ-001).

    Unlike `_real_model_name`, it does not fall back to the name as sent: without topology (a
    remote backend, the Mac) an alias cannot be told apart, and `waiting_backend` must not guess.
    """
    if not _backend_on_loopback():
        return None
    snapshot = topology.snapshot()
    if isinstance(snapshot, topology.Snapshot):
        return snapshot.resolve(model)
    return None


@contextmanager
def _backend_wait_watch(model: str) -> Generator[None, None, None]:
    """The `waiting_backend` watch of one send (REQ-001/002), only inside a delegation's place."""
    held = _SLOT_SENDS.get()
    entry_id = held[0] if held is not None else None
    if held is None or entry_id is None:
        yield
        return
    watches = held[1]
    send_no = next(_send_numbers)

    def on_wait(models: dict[str, str] | None) -> None:
        _inflight_backend_wait(entry_id, send_no, models)

    def register(watch: concurrency.SendWatch) -> None:
        watches.append(watch)

    with concurrency.send_watch(model, _resolved_model_name, on_wait, register=register) as watch:
        # Issue #572: `_post_chat` reads what this watch saw when its read deadline runs out.
        current_watch = _SEND_WATCH.set(watch)
        try:
            yield
        finally:
            with suppress(ValueError):
                _SEND_WATCH.reset(current_watch)
            with suppress(ValueError):
                watches.remove(watch)


#: Issue #572: the `waiting_backend` watch of the send in progress in this context, if any.
_SEND_WATCH: contextvars.ContextVar[concurrency.SendWatch | None] = contextvars.ContextVar(
    "local_delegate_send_watch", default=None
)


@dataclass
class _ModelSendLane:
    slot: threading.BoundedSemaphore = field(default_factory=lambda: threading.BoundedSemaphore(1))
    waiters: _WaiterCount = field(default_factory=_WaiterCount)
    users: int = 0


_model_send_lanes: dict[str, _ModelSendLane] = {}
_model_send_lanes_lock = threading.Lock()


@contextmanager
def _model_send_slot(model: str) -> Generator[None, None, None]:
    """#775: queue before POST when local llama-swap explicitly has one slot for this model.

    No guessing upstream capacity for unknown or remote models. This lives inside the actual
    sender so cancellation cannot give the slot away before the interrupted POST unwinds.
    """
    held = _SLOT_SENDS.get()
    real = None
    if held is not None and _backend_on_loopback() and config.backend_is_llamaswap():
        snapshot = topology.snapshot()
        if isinstance(snapshot, topology.Snapshot):
            real = snapshot.single_slot_model(model)
    if real is None or held is None:
        yield
        return
    with _model_send_lanes_lock:
        lane = _model_send_lanes.setdefault(real, _ModelSendLane())
        lane.users += 1
    try:
        with concurrency.phase("slot"):
            _take_slot(lane.slot, held[0], lane.waiters, 1)
        try:
            cancellation.checkpoint()
            yield
        finally:
            lane.slot.release()
            _note_queue_progress()
    finally:
        with _model_send_lanes_lock:
            lane.users -= 1
            if not lane.users:
                _model_send_lanes.pop(real, None)


def _send(model: str, body: dict) -> ChatResult:
    """UN envío al backend, dentro de `in_flight()` y contado como llamada propia.

    En una `tools/call` el envío va por un cliente propio y se puede cortar: si la llamada se
    cancela, `CallCancelled` sale ya (`cancellation.run_abandonable`) y `_cut_client` cierra la
    conexión de ESE envío, para que el backend deje de generar (medido en vivo el 2026-10-22: sin
    el corte, llama-swap no cambiaba de modelo hasta acabar el trozo abandonado, ~30 s). Un cliente
    propio y no el compartido porque cerrar el compartido cortaría los envíos de otras llamadas.
    El contador de vuelo y el de llamadas propias siguen el envío real.
    """
    turn_state = _turn
    token = cancellation.current()
    if token is None:
        with (
            _model_send_slot(model),
            turn_state.in_flight(),
            _own_call(model),
            concurrency.backend_phase(model, _real_model_name),
            _backend_wait_watch(model),  # after the log's sample: it may reuse its `/running`
        ):
            return _post_chat(model, body)

    own = _new_client()
    remove = token.on_cancel(lambda: _cut_client(own))

    def post() -> ChatResult:
        _SEND_CLIENT.set(own)
        try:
            with (
                _model_send_slot(model),
                turn_state.in_flight(),
                _own_call(model),
                concurrency.backend_phase(model, _real_model_name),
                _backend_wait_watch(model),  # after the log's sample: it may reuse its `/running`
            ):
                return _post_chat(model, body)
        finally:
            remove()
            own.close()

    return cancellation.run_abandonable(post)


def _call_model(
    model: str,
    payload: dict,
    json_schema_fallback: bool,
    role_params: _RoleParams | None = None,
) -> tuple[ChatResult, str | None, int]:
    """Una llamada a UN modelo, con el reintento sin schema de siempre si el backend dio 400.

    Cada envío va dentro de `in_flight()`, también sin turno: el reloj de la red de seguridad no
    corre mientras el daemon tiene alguna llamada al backend en vuelo (REQ-007).

    Layer 2 of REQ-012 is applied here, on a new dict: `payload` is shared by every attempt of the
    operation (fallback, chunks) and is never mutated. Without `role_params` the body is today's.

    REQ-015: the first `http_400` of the operation on a body that carries the role's parameters is
    retried ONCE with the tool's body (no role keys, the tool's `temperature` and `max_tokens`,
    `response_format` kept), before the schema retry. If that works the parameters are off for the
    rest of the operation; if not, nothing is marked and today's flow goes on with them. Both POST
    belong to this one call, so to the same `Attempt`, and so does the `reasoning_chars` of every
    POST (REQ-018), whichever result is returned.
    """
    t0 = time.monotonic()
    request_body = {"model": model, **payload}
    tool_body = request_body
    if role_params is not None:
        request_body = role_params.body_for(model, request_body)
    result = _send(model, request_body)
    responses = [result]
    if (
        not result.ok
        and result.error == "http_400"
        and role_params is not None
        and request_body != tool_body
        and role_params.claim_probe()
    ):
        retry = _send(model, tool_body)
        responses.append(retry)
        if retry.ok:
            role_params.mark_rejected()
            request_body, result = tool_body, retry
    json_schema_status = "used" if "response_format" in request_body else None
    if (
        json_schema_status
        and not result.ok
        and result.error == "http_400"
        and _400_asks_for_free_mode(result.error_body)
    ):
        if json_schema_fallback:
            # El backend no soporta response_format con schema: reintenta en modo libre.
            request_body.pop("response_format", None)
            result = _send(model, request_body)
            responses.append(result)
            json_schema_status = "fallback"
        else:
            json_schema_status = "error"
    if result.ok and _LOOP_GUARD.get() is not None:
        result, retried = _break_output_loop(model, request_body, result)
        responses.extend(retried)
    counted = [r.reasoning_chars for r in responses if r.reasoning_chars is not None]
    if counted and sum(counted) != result.reasoning_chars:
        result = replace(result, reasoning_chars=sum(counted))
    costs = [r.cost for r in responses if r.cost is not None]
    if costs and sum(costs) != result.cost:
        result = replace(result, cost=sum(costs))
    return result, json_schema_status, int((time.monotonic() - t0) * 1000)


#: Issue #807: how the loop guard reads the answer of the call in progress, or `None` when it
#: must not (`_run_chat` turns it off for JSON answers, which have their own validation).
_LOOP_GUARD: contextvars.ContextVar[str | None] = contextvars.ContextVar(
    "local_delegate_loop_guard", default="text"
)
_JSON_TOOLS = frozenset({"local_extract", "local_classify"})
#: Tools whose answer follows the shape of the input: equal rows in, equal rows out.
_MIRROR_TOOLS = frozenset({"local_translate", "local_delegate"})
#: Tools whose answer is not a reading of a text that could vouch for its repetition (ten equal
#: rows of generated code, a table read from an image): only an answer that ran out of tokens
#: while repeating is taken for a loop.
_MADE_UP_TOOLS = frozenset({"local_boilerplate", "local_describe_image"})
#: The brake of the one retry after a loop. `frequency_penalty` is the OpenAI field that llama.cpp
#: and the paid APIs both take; if a backend rejects it, the trimmed answer is delivered.
_LOOP_FREQUENCY_PENALTY = 0.5
#: A loop that fills more than this share of an answer not cut by `max_tokens` is retried too.
_LOOP_RETRY_SHARE = 1 / 3
#: The values of `ChatResult.loop`, worst first: each is an `mcp.warning.<value>` notice.
_LOOP_NOTICES = ("output_loop_retry_trimmed", "output_loop", "output_loop_retry_ok")


def _break_output_loop(
    model: str, body: dict, result: ChatResult
) -> tuple[ChatResult, list[ChatResult]]:
    """Issue #807: never hand out an answer that ends in a repetition loop.

    Returns the answer to use and the responses of the extra POST, if any. The repetition is
    trimmed; an answer cut by `max_tokens`, or mostly repetition, is asked once more with a
    repetition penalty, and that one is used if it is free of loops.
    """
    source = "\n".join(_message_texts(body))
    text = _strip_think(result.text)
    mode = _LOOP_GUARD.get()
    if mode == "made_up" and result.finish_reason != "length":
        return result, []
    mirrors = mode == "mirror"
    loop = output_loop.find_loop(text, source, mirrors)
    if loop is None:
        return result, []
    trimmed = output_loop.trim(text, loop)
    if result.finish_reason != "length" and loop.share <= _LOOP_RETRY_SHARE:
        return replace(result, text=trimmed, loop="output_loop"), []
    penalty = max(body.get("frequency_penalty", 0), _LOOP_FREQUENCY_PENALTY)
    retry = _send(model, {**body, "frequency_penalty": penalty})
    if retry.ok and output_loop.find_loop(_strip_think(retry.text), source, mirrors) is None:
        return replace(retry, loop="output_loop_retry_ok"), [retry]
    return replace(result, text=trimmed, loop="output_loop_retry_trimmed"), [retry]


def _message_texts(body: dict) -> Generator[str, None, None]:
    """The text of the user messages of a request body (content blocks included)."""
    for message in body.get("messages", ()):
        content = message.get("content")
        if message.get("role") != "user":
            continue
        if isinstance(content, str):
            yield content
        elif isinstance(content, list):
            yield from (block["text"] for block in content if block.get("type") == "text")


def _loop_notice(attempts: list[Attempt]) -> str:
    """The notice of the worst loop among the calls of one operation, or ""."""
    seen = {attempt.loop for attempt in attempts}
    for kind in _LOOP_NOTICES:
        if kind in seen:
            return f"\n\n{WARNING_MARKER}{i18n.t(f'mcp.warning.{kind}')}]"
    return ""


#: What a 400 body says when the backend rejects the structured-output part of the request.
_SCHEMA_REJECTION_HINTS = ("response_format", "schema", "grammar")


def _400_asks_for_free_mode(body: str | None) -> bool:
    """True when the body of a 400 blames the schema (`response_format`, grammar...).

    Any other 400 (a bad `model`, a malformed body, a context that does not fit) would fail the same
    without the schema: retrying it only wastes a call and, worse, shows up as `fallback`.
    """
    if body is None or not body.strip():
        # No body to read (a result built without one, or a 400 that came with an empty one):
        # today's behavior, the retry. T86, I-2: the empty `str` is the case that really arrives.
        return True
    lowered = body.lower()
    return any(hint in lowered for hint in _SCHEMA_REJECTION_HINTS)


def _attempt(
    model: str,
    payload: dict,
    json_schema_fallback: bool,
    state: cooldown.CooldownState,
    attempts: list[Attempt],
    role_params: _RoleParams | None = None,
) -> tuple[ChatResult, str | None]:
    """UNA llamada y su reintento sin schema, DENTRO de la plaza; anota el intento y el estado."""
    result, schema, ms = _call_model(model, payload, json_schema_fallback, role_params)
    _note_queue_progress()  # a backend call ended: the queue moves (issue #476)
    attempt = Attempt(
        model,
        result.ok,
        result.error,
        result.error_class,
        ms,
        result.timings,
        result.reasoning_chars,
        _failure_detail(result),
        result.cost,
        result.loop,
    )
    attempts.append(attempt)
    token = cancellation.current()
    if token is not None:
        # Issue #476: if the call is aborted later, its event still has its real backend calls.
        token.attempts.append(attempt)
    if result.ok:
        state.record_success(model)
    elif result.error_class is not None:
        state.record_failure(model, result.error_class)
    _note_backend_reach(result)
    return result, schema


def _note_backend_reach(result: ChatResult) -> None:
    """El corte por backend inalcanzable (issue #436): un fallo de CONEXIÓN suma; cualquier otra
    respuesta (un éxito, un 5xx, un plazo de lectura, un error del modelo) dice que el backend
    responde y lo deja limpio. `record_success` sin entrada no escribe nada."""
    breaker = cooldown.backend_breaker()
    if result.connection_failure:
        breaker.record_failure(cooldown.backend_key(), failures.FailureClass.ENDPOINT)
    else:
        breaker.record_success(cooldown.backend_key())


def _delegation_off_text() -> str | None:
    """REQ-027: with delegation switched off, the answer a tool gives AT ONCE, without calling the
    backend or logging a delegation; `None` if it may delegate. Off is the general switch
    (`local-delegate off`, every client) or, for a call from Claude Code, our plugin disabled in
    `/plugin` (`enabledPlugins`). Reading it can never break a tool: a failure lets it delegate.
    """
    try:
        reason = switch.off_reason(clients.current_client())
    except Exception:
        return None
    if reason is None:
        return None
    key = (
        "mcp.error.plugin_disabled" if reason == switch.REASON_PLUGIN else "mcp.error.switched_off"
    )
    return ERROR_PREFIX + i18n.t(key)


def _backend_down_text() -> str | None:
    """Con el corte abierto, el error que devuelve la tool AL MOMENTO, sin llamar al backend ni
    registrar una delegación; `None` si hay que llamarlo (cerrado, o vencido: la llamada es la
    prueba). Deja una línea `skip` en `backend-breaker-events.jsonl` para poder contarlas.
    """
    breaker = cooldown.backend_breaker()
    key = cooldown.backend_key()
    cut = breaker.lookup(key)
    if cut is None:
        return None
    breaker.record_skip(key)
    now = time.time()
    since = cut.since if cut.since is not None else now
    return ERROR_PREFIX + i18n.t(
        "mcp.error.backend_down",
        host=config.backend_host(),
        minutes=_machine(max(0.0, now - since) / 60),
        until=datetime.fromtimestamp(cut.until, UTC).strftime("%H:%M:%S UTC"),
        remaining=_machine(cut.remaining_s),
    )


def _next_hop(
    steps: Sequence[str],
    since: int,
    *,
    model: str,
    size: int,
    capacity: bool,
    state: cooldown.CooldownState,
    hops: int,
    last: ChatResult | None,
    loaded_members: Callable[[], Sequence[str]],
    attempted: Collection[str] = (),
) -> tuple[int, tuple[str, ...]] | None:
    """La decisión de saltar, FUERA de la plaza: (índice del paso, destinos), o `None`.

    Los destinos son uno, el del paso, salvo en el paso `loaded`: ahí son todos sus miembros que
    valen, y el salto pide turno con ese conjunto y elige al conceder (REQ-019, T15).

    - tras un salto fallido, solo sigue un fallo del modelo, y nunca tras uno de capacidad;
    - nunca más de `FALLBACK_MAX_HOPS` saltos;
    - con un fallo de capacidad solo vale el paso `loaded` (REQ-021);
    - el paso `loaded` se resuelve aquí, en el momento del salto (`loaded_members`, REQ-019); sin
      miembros que valgan se salta **sin gastar salto**;
    - un candidato fuera del catálogo, enfriado o cuyo tope no admite la entrada se salta sin
      llamarlo (REQ-003), y no gasta salto;
    - un candidato ya intentado en esta llamada (`intentados`: el pedido y cada destino) tampoco se
      vuelve a llamar: un miembro de `loaded` que repite un paso posterior no se llama dos veces.
    """
    if last is not None and (capacity or last.error_class != failures.FailureClass.MODEL):
        return None
    if hops >= config.FALLBACK_MAX_HOPS:
        return None
    for i in range(since, len(steps)):
        step = steps[i]
        if step == chains.LOADED:
            candidates: Sequence[str] = loaded_members()
        elif capacity:
            continue
        else:
            candidates = (step,)
        valid = tuple(
            candidate
            for candidate in candidates
            if not (
                candidate == model
                or candidate in attempted
                or candidate not in config.ALLOWED_MODELS
                or size > config.max_chars_for(candidate)
                or state.lookup(candidate) is not None
            )
        )
        if valid:
            return i, valid
    return None


def _loaded_members(op: _OperationTurn | None, has_failed: str) -> tuple[str, ...]:
    """Los miembros del paso `loaded` para este salto (REQ-019), con lo que el daemon sabe de sí.

    `own_items` son los modelos elegidos por las demás operaciones de este daemon en `actives`, y
    `nobody_else` si no hay ninguna otra. Sin proveedor registrado `chains` devuelve `()` sin
    consultar nada. Con turno, el salto pide turno con el conjunto (`direct` vacío) y elige al
    conceder (`_OperationTurn.ensure_loaded` y `pick`); sin turno va al primero que vale (T12).
    """
    op_id = op.op_id if op is not None else None
    others = [a for a in _turn.snapshot().actives if a.id != op_id]
    own_items = frozenset(a.chosen for a in others if a.chosen is not None)
    tool = op.tool if op is not None else None
    role_name = op.role_name if op is not None else None
    return chains.loaded_members(tool, has_failed, own_items, not others, role_name)


def _first(result: ChatResult | None) -> ChatResult:
    """La primera llamada de una operación nunca es un salto a `loaded`, así que siempre trae
    resultado (`call` vuelve al rol si la afinidad se queda sin modelo). Por si acaso, un error
    limpio en vez de un `AssertionError`."""
    if result is None:
        return ChatResult(
            text=ERROR_PREFIX + i18n.t("mcp.error.no_model_left"),
            ok=False,
            error="no_model",
        )
    return result


def _with_fallback(
    model: str,
    payload: dict,
    *,
    role: str | None,
    explicit: bool,
    size: int,
    json_schema_fallback: bool,
    op: _OperationTurn | None = None,
    entry_id: int | None = None,
    role_params: _RoleParams | None = None,
) -> tuple[ChatResult, str | None, list[Attempt]]:
    """El modelo pedido y, si su fallo lo permite, los candidatos de la cadena de su rol.

    Reglas, en el orden en que se aplican:
    - un modelo explícito se envía aunque esté enfriado, y sin respaldo (REQ-005);
    - el modelo pedido en enfriamiento no se llama: se va directo a la cadena (REQ-009);
    - solo saltan los fallos del modelo y los de capacidad, y estos solo a `loaded` y sin
      segundo salto (REQ-002, REQ-018 de F3 enmendado por REQ-021);
    - el resto de la decisión, en `_next_hop`.

    Cada llamada toma y suelta su propia plaza (`_attempt` va dentro, la decisión fuera). Un salto
    suelta la plaza del intento anterior, cambia el turno de la operación al destino y solo
    después pide plaza (REQ-006, que enmienda REQ-017 de F3). El tope de
    `MAX_CONCURRENT_REQUESTS` se sigue cumpliendo: la plaza es el mismo semáforo.

    La cadena se resuelve aquí, y solo si hace falta: resolverla antes leería la config de
    llama-swap en cada delegación, también en el camino feliz.
    """
    state = cooldown.from_config()
    attempts: list[Attempt] = []
    schema: str | None = None

    def call(
        target_model: str,
        chain: Sequence[str] = (),
        *,
        hop: bool = False,
        members: Sequence[str] = (),
    ) -> ChatResult | None:
        """Una llamada: el turno siempre ANTES que la plaza (REQ-004) y, con varios modelos en la
        reserva, la elección con la plaza en la mano (REQ-003, «Elección»). `None`: el salto a
        `loaded` se queda sin miembro que cumpla REQ-012 y se salta sin gastar salto (REQ-019)."""
        nonlocal schema
        if op is not None:
            if not members:
                op.ensure(target_model, chain, hop=hop, size=size)
            elif not op.ensure_loaded(members, chain):
                op.ensure(members[0], chain, hop=True)
        while True:
            retry_role = False
            with _slot(entry_id):
                if op is None:
                    target, skip = (members[0] if members else target_model), False
                else:
                    target, skip = op.pick()
                if skip and members:
                    return None
                if skip:
                    # La afinidad se quedó sin modelo al elegir (sin el rol en `A'` y sin foto):
                    # fuera de la plaza, la operación pide turno para el rol, sin afinidad.
                    retry_role = True
                elif target is not None:
                    result, schema = _attempt(
                        target, payload, json_schema_fallback, state, attempts, role_params
                    )
                    if op is not None:
                        op.note_attempt(attempts[-1])
                        note = op.blind_note() if _cuts_remote_turn(result.error) else None
                        if note is not None:
                            # Issue #577: the error says there was no turn; `error` and its
                            # class stay as they were.
                            result = replace(result, text=f"{result.text} {note}")
                    return result
            assert op is not None
            if retry_role:
                op.ensure(target_model, chain, hop=True, size=size)
                continue
            # Volvió a la cabeza de la cola tras una forzada ajena: sin plaza, a esperar.
            op.wait_again()

    if explicit:
        return _first(call(model)), schema, attempts

    cooling = state.lookup(model)
    original: ChatResult | None = None
    error_class: str | None = None
    served = model
    if cooling is None:
        original = _first(call(model))
        if original.ok or original.error_class not in _HOPPABLE_CLASSES:
            return original, schema, attempts
        error_class = original.error_class
        served = attempts[-1].model if attempts else model

    steps = chains.resolve(role).steps if role and config.FALLBACK else ()
    # El orden de la cadena para una concesión forzada (REQ-007): solo modelos concretos.
    chain = tuple(step for step in steps if step != chains.LOADED)
    if served != model:
        # Falló el alternativo que eligió la afinidad: el primer candidato es el modelo del rol, y
        # después su cadena, con el tope de saltos de siempre (REQ-015).
        steps = (model, *steps)
    hops = 0
    start = 0
    last: ChatResult | None = None
    has_failed = served
    attempted = {served}
    while True:
        next_step = _next_hop(
            steps,
            start,
            model=served,
            size=size,
            # Un fallo de capacidad solo salta a `loaded` (REQ-021), salvo el del alternativo que
            # eligió la afinidad: la eligió el daemon, no quien llama, así que se prueba el rol y
            # su cadena (REQ-015; decisión del usuario del 2026-10-07).
            capacity=error_class == failures.FailureClass.CAPACITY and served == model,
            state=state,
            hops=hops,
            last=last,
            loaded_members=lambda f=has_failed: _loaded_members(op, f),
            attempted=attempted,
        )
        if next_step is None:
            break
        index, targets = next_step
        start = index + 1
        if steps[index] == chains.LOADED:
            result = call(targets[0], chain, hop=True, members=targets)
        else:
            result = call(targets[0], chain, hop=True)
        if result is None:
            continue  # `loaded` sin miembro al conceder: sin gastar salto (REQ-019)
        hop_target = attempts[-1].model
        attempted.add(hop_target)
        if failures.is_unknown_model(result.error, result.error_body):
            # T37: the backend does not serve that step (a 26B missing from the catalog): it is
            # skipped as `loaded` without members is, no hop spent, and the chain goes on.
            continue
        hops += 1
        has_failed = hop_target
        last = result
        if last.ok:
            return last, schema, attempts

    base = original if original is not None else _cooldown_error(model, cast(Any, cooling))
    tried = [i for i in attempts if i.model != model]
    if not tried:
        return base, schema, attempts
    # REQ-008: el error del modelo pedido, igual que hoy, y una línea con lo que se probó.
    tried_list = ", ".join(f"{i.model} ({i.error})" for i in tried)
    return (
        ChatResult(
            text=(
                f"{base.text}\n{FALLBACK_MARKER}"
                f"{i18n.t('mcp.fallback.also_failed', models=tried_list)}]"
            ),
            ok=False,
            error=base.error,
            finish_reason=base.finish_reason,
            tokens_in=base.tokens_in,
            tokens_out=base.tokens_out,
            error_class=base.error_class,
            connection_failure=base.connection_failure,
            read_timeout_cause=base.read_timeout_cause,
            read_timeout_load_ms=base.read_timeout_load_ms,
        ),
        schema,
        attempts,
    )


def _run_chat(
    model: str,
    system: str,
    user: str | list[dict],
    max_tokens: int,
    temperature: float,
    *,
    response_format: dict | None = None,
    json_schema_fallback: bool = False,
    role: str | None = None,
    explicit: bool = False,
    size: int | None = None,
    entry_id: int | None = None,
    op: _OperationTurn | None = None,
    role_params: _RoleParams | None = None,
) -> tuple[ChatResult, int, str | None, list[Attempt]]:
    """UNA llamada lógica al endpoint bajo el semáforo de concurrencia, con su respaldo.

    Devuelve (resultado, latency_ms, estado_json_schema, intentos): `attempts` son las llamadas
    reales al backend, en orden. No registra nada en el log ni toca el inflight: de eso se
    encargan _chat (una llamada = un evento) y _chat_chunked (N llamadas = un evento con `chunks`).

    Cada llamada al backend toma su plaza y la suelta al terminar; el salto va FUERA de la plaza
    (REQ-006, que enmienda REQ-017 de F3) y DESPUÉS del reintento sin schema (REQ-002), y el
    mecanismo nunca supera `MAX_CONCURRENT_REQUESTS`. `size` es la entrada que se valida contra
    el tope de cada candidato; sin él, el largo de `user`.

    `entry_id` es la entrada en vuelo de la delegación: si no hay plaza libre, la espera se publica
    en ella como `local_wait: "slot"` y se borra al conseguirla (REQ-022). Con plaza libre no se
    escribe nada de más. `op` es el turno de la operación: se asegura antes de cada plaza. La
    latencia incluye las esperas de turno y de plaza, como incluía la de plaza.

    `role_params` are the per-role backend parameters of the operation (REQ-012), resolved once by
    whoever starts it; this function builds layers 1 and 3 as before and `_call_model` adds layer 2.
    """
    payload: dict[str, Any] = {
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
        "max_tokens": max_tokens,
        "temperature": temperature,
        "stream": False,
    }
    if response_format is not None:
        payload["response_format"] = response_format
    if size is None:
        size = len(user) if isinstance(user, str) else 0

    t0 = time.monotonic()
    tool = op.tool if op is not None else ""
    reading = "mirror" if tool in _MIRROR_TOOLS else "made_up" if tool in _MADE_UP_TOOLS else "text"
    guard = _LOOP_GUARD.set(None if response_format is not None or tool in _JSON_TOOLS else reading)
    try:
        result, json_schema_status, attempts = _with_fallback(
            model,
            payload,
            role=role,
            explicit=explicit,
            size=size,
            json_schema_fallback=json_schema_fallback,
            op=op,
            entry_id=entry_id,
            role_params=role_params,
        )
    finally:
        _LOOP_GUARD.reset(guard)
    return result, int((time.monotonic() - t0) * 1000), json_schema_status, attempts


class _RoleParams:
    """The per-role backend parameters of ONE operation (REQ-009, REQ-012).

    Resolved once, when the operation starts, with the role it started with, and kept apart from
    `_CurrentModel.role` (which becomes `None` after a hop): every real call of the operation
    (attempt, schema retry, fallback, chunk, map/reduce step) carries the same values. The flags
    are REQ-015 (rejection) and REQ-023 (context), and go to the event with
    `_backend_params_log_fields` (REQ-018); the reasoning characters travel in each `Attempt`.
    The chunks and the map/reduce steps run one after the other today; the lock is a cheap
    defence, there is no race to chase.
    """

    def __init__(self, role: str, resolved: backend_params.Effective) -> None:
        self.role = role
        #: The effective values of the role, in catalog order, after REQ-011.
        self.values: dict[str, object] = dict(resolved.values)
        self.source: dict[str, str] = dict(resolved.source)
        self.warnings: list[backend_params.Warning] = list(resolved.warnings)
        thinking = self.values.get("enable_thinking")
        self.thinking: bool | None = thinking if isinstance(thinking, bool) else None
        budget = self.values.get("reasoning_budget_tokens")
        self.budget: int | None = cast("int | None", budget) if self.thinking is True else None
        #: REQ-015: the call without parameters was already tried in this operation (once, however
        #: it went) and, if it worked, the parameters are off for the rest of the operation.
        self.probed = False
        self.rejected = False
        #: REQ-023: `"context"` once a call of the operation went without reasoning, else `None`.
        self.reasoning_skipped: str | None = None
        self.lock = threading.Lock()

    def body_for(self, model: str, body: dict) -> dict:
        """The body of ONE real call to `model` (the real target: affinity and fallback included).

        After a rejection (REQ-015) it is `body` itself, the tool's. Otherwise layer 2, with the
        reasoning off for this call alone when it does not fit in the context of `model` (REQ-023).
        """
        with self.lock:
            if self.rejected:
                return body
        # code-role-inkling (REQ-004): the values of the role's model follow the real target.
        values = backend_params.values_for_model(self.values, self.source, model)
        if not values:
            return body
        # A model that always reasons is never switched off by the context check: `enable_thinking`
        # false would not stop it reasoning, it would only take the budget off the cap (and with
        # the estimated 8 192 of a machine without the llama-swap config, almost every call).
        thinking_allowed = model in backend_params.MODEL_DEFAULTS or self._reasoning_fits(
            model, body, values
        )
        if not thinking_allowed:
            with self.lock:
                self.reasoning_skipped = "context"
        return self.apply(body, thinking_allowed=thinking_allowed, values=values)

    def _reasoning_fits(self, model: str, body: dict, values: dict | None = None) -> bool:
        """REQ-023: `ceil(chars × MARGIN / CHARS_PER_TOKEN) + tool cap + budget ≤ n_ctx`.

        `chars` are the system prompt plus the whole user message. Without reasoning on there is
        nothing to check, and `vision` is left out: its input is an image, not characters. The
        budget is the one of this call (`values`, the target's), the operation's without them.
        """
        budget = self.budget if values is None else _budget_of(values)
        if budget is None or self.role == "vision":
            return True
        texts = [message.get("content") for message in body.get("messages", ())]
        chars = sum(len(text) for text in texts if isinstance(text, str))
        estimate = math.ceil(chars * config.REASONING_CONTEXT_MARGIN / config.CHARS_PER_TOKEN)
        n_ctx, _estimated = llamaswap_config.model_context_size(model)
        return estimate + body["max_tokens"] + budget <= n_ctx

    def claim_probe(self) -> bool:
        """True for the first `http_400` of the operation only (REQ-015: one probe, at most)."""
        with self.lock:
            if self.probed:
                return False
            self.probed = True
            return True

    def mark_rejected(self) -> None:
        """The backend took the call without the parameters: off for the rest of the operation."""
        with self.lock:
            self.rejected = True

    def apply(
        self, body: dict, *, thinking_allowed: bool = True, values: dict | None = None
    ) -> dict:
        """Layer 2 of REQ-012 on a NEW dict, keeping the key order of `body` (REQ-022).

        `temperature` and `max_tokens` are replaced in place (the role's temperature wins over the
        tool's, REQ-010; the budget is added to the tool's cap, REQ-011); the role's other keys go
        at the end. A key already in `body` is a contract key (layer 3) and is never replaced.
        `values` are the ones of this call's target (`body_for`); the operation's without them.
        """
        overrides, extra = backend_params.to_body(
            self.values if values is None else values,
            tool_temperature=body["temperature"],
            tool_max_tokens=body["max_tokens"],
            thinking_allowed=thinking_allowed,
        )
        merged = dict(body)
        for key, value in overrides.items():
            merged[key] = value
        for key, value in extra.items():
            if key not in merged:
                merged[key] = value
        return merged


def _budget_of(values: dict) -> int | None:
    """The reasoning budget that `values` turn on, or `None` (the rule of `_RoleParams`)."""
    budget = values.get("reasoning_budget_tokens")
    return budget if values.get("enable_thinking") is True and isinstance(budget, int) else None


def _role_params_for(role: str | None, explicit: bool) -> _RoleParams | None:
    """The parameters of one operation, or `None`: then the body is exactly today's (REQ-022).

    `None` with a model chosen by the caller (REQ-013), without a role, or when the role has no
    effective key. Read on every operation; `backend_params` caches by the file's stat and the
    variable, so a change is seen by the next operation without a restart (REQ-009).
    """
    # code-role-inkling (REQ-004): a model that brings its own values (`MODEL_DEFAULTS`) gets them
    # wherever the call lands, also as the fallback of a role without values or as the explicit
    # model of `local_delegate`. Those calls carry no ROLE value (REQ-013): only the target's, and
    # a target without its own values gets exactly today's body (`body_for`).
    # A call can only land on a configured or allowed model (roles, chains, `local_delegate`):
    # without one that brings values, nothing changes (`None`, today's body).
    reachable = any(model in config.ALLOWED_MODELS for model in backend_params.MODEL_DEFAULTS)
    if explicit or role is None:
        if not reachable:
            return None
        return _RoleParams(role or "", backend_params.Effective({}, {}, []))
    resolved = backend_params.effective(role)
    if not resolved.values and not reachable:
        return None
    return _RoleParams(role, resolved)


def _backend_params_log_fields(
    role_params: _RoleParams | None, answered_by: str | None = None
) -> dict:
    """The REQ-018 fields of the event, as `_log_event` keywords; `{}` without parameters.

    `backend_params` lists what the operation was resolved with, also after a rejection (the
    values that were tried). Only accepted values reach `_RoleParams`, so a dropped entry (and its
    value) can never be here (REQ-006).

    `answered_by` is the model that answered when a hop happened (F-3): a role without values that
    hopped to a model with its own (`MODEL_DEFAULTS`) logs those, from source `model`.
    """
    if role_params is None:
        return {}
    values, source = role_params.values, role_params.source
    if not values:
        values = backend_params.values_for_model({}, {}, answered_by) if answered_by else {}
        if not values:
            return {}  # no values at all: the event is today's
        source = dict.fromkeys(values, backend_params.SOURCE_MODEL)
    with role_params.lock:
        rejected = role_params.rejected
        skipped = role_params.reasoning_skipped
    params: dict = {"role": role_params.role, "values": dict(values)}
    # The file is the implicit source; the variable and the model are named (code-role-inkling).
    from_env = {
        key: origin
        for key, origin in source.items()
        if origin in (backend_params.SOURCE_ENV, backend_params.SOURCE_MODEL) and key in values
    }
    if from_env:
        params["source"] = from_env
    fields: dict = {"backend_params": params}
    if rejected:
        fields["backend_params_rejected"] = True
    if skipped is not None:
        fields["reasoning_skipped"] = skipped
    return fields


class _CurrentModel:
    """El modelo de una operación de varios trozos, que cambia como mucho una vez (REQ-006).

    En cuanto un trozo lo responde un respaldo, los siguientes van directos a ese respaldo y sin
    otra cadena: la salida no alterna modelos y no se vuelve a llamar al que acaba de fallar.
    """

    def __init__(
        self,
        model: str,
        role: str | None,
        explicit: bool,
        entry_id: int | None = None,
        op: _OperationTurn | None = None,
        role_params: _RoleParams | None = None,
    ) -> None:
        #: La entrada en vuelo de la operación, para publicar su espera local (REQ-022).
        self.entry_id = entry_id
        #: The per-role parameters of the operation, resolved once with the role it started with.
        #: Kept apart from `role`, which becomes `None` after a hop (REQ-012).
        self.role_params = role_params
        #: El turno de la operación: tras un salto queda en el destino, que es el que siguen
        #: usando los trozos de después (REQ-006).
        self.op = op
        self.requested = model
        self.model = model
        self.role = None if explicit else role
        self.explicit = explicit
        #: El trozo en curso; `None` fuera de los trozos (la reducción de map-reduce).
        self.chunk: int | None = None
        self.hop: dict | None = None
        #: El estado del schema JSON de la primera llamada que lo pidió (`local_extract` troceado).
        self.json_schema: str | None = None
        #: Issue #572: the piece of the last `read_timeout` (0: the reduce), `None` without one.
        self.timeout_piece: int | None = None

    def timeout_note(self, failed: ChatResult | None, pieces: int) -> str:
        """Issue #572: « It failed on piece X of N.» for a chunked `read_timeout`, else ""."""
        if failed is None or failed.error != "read_timeout" or pieces <= 1:
            return ""
        if self.timeout_piece is None:
            return ""
        if self.timeout_piece == 0:
            return " " + i18n.t("mcp.error.read_timeout_reduce", pieces=pieces)
        return " " + i18n.t("mcp.error.read_timeout_piece", piece=self.timeout_piece, pieces=pieces)

    def call(
        self,
        system: str,
        user: str,
        max_tokens: int,
        temperature: float,
        *,
        size: int,
        response_format: dict | None = None,
        json_schema_fallback: bool = False,
    ) -> tuple[ChatResult, int, list[Attempt]]:
        result, ms, schema, attempts = _run_chat(
            self.model,
            system,
            user,
            max_tokens,
            temperature,
            response_format=response_format,
            json_schema_fallback=json_schema_fallback,
            role=self.role,
            explicit=self.explicit,
            size=size,
            entry_id=self.entry_id,
            op=self.op,
            role_params=self.role_params,
        )
        if self.json_schema is None:
            self.json_schema = schema
        if not result.ok and result.error == "read_timeout":
            # Issue #572: the piece whose send ran out of time; 0 outside the pieces (the reduce).
            self.timeout_piece = self.chunk or 0
        info = _fallback_info(self.model, result, attempts, self.affinity_tried)
        if info is not None:
            if self.hop is None:
                self.hop = {**info, "instead_of": self.requested, "chunk": self.chunk}
            self.model = info["answered_by"]
            self.role = None
        return result, ms, attempts

    @property
    def affinity(self) -> str | None:
        """El alternativo que eligió la afinidad para el modelo pedido, si sigue vigente (T15)."""
        return self.op.affinity if self.op is not None else None

    @property
    def affinity_tried(self) -> str | None:
        return self.op.affinity_tried if self.op is not None else None

    @property
    def served(self) -> str:
        """El modelo que responde: el alternativo de la afinidad en lugar del del rol (REQ-016)."""
        if self.affinity is not None and self.model == self.requested:
            return self.affinity
        return self.model

    def log_fields(self, failed: ChatResult | None) -> dict:
        """Los campos del respaldo para el evento de la operación entera (REQ-013)."""
        fields: dict = {
            "error_class": _class_value(failed.error_class) if failed else None,
            # REQ-017: la causa de un `connect_error` también en las delegaciones troceadas.
            "connection_failure": failed.connection_failure if failed else None,
            "read_timeout_cause": failed.read_timeout_cause if failed else None,
            "read_timeout_load_ms": failed.read_timeout_load_ms if failed else None,
            "read_timeout_piece": (
                self.timeout_piece
                if failed is not None and failed.error == "read_timeout"
                else None
            ),
        }
        if self.hop is not None:
            fields["model_requested"] = self.requested
            fields["fallback_reason"] = self.hop["reason"]
            fields["fallback_class"] = self.hop["class"]
            fields["fallback_detail"] = self.hop.get("detail")
        elif self.affinity is not None:
            fields["model_requested"] = self.requested
        if self.op is not None:
            fields.update(self.op.log_fields())
        fields.update(
            _backend_params_log_fields(
                self.role_params, self.hop["answered_by"] if self.hop is not None else None
            )
        )
        return fields

    def notice(self, multiple: bool) -> str:
        if self.hop is None:
            return ""
        origin = None
        if multiple:
            chunk = self.hop["chunk"]
            origin = (
                i18n.t("mcp.warning.origin.chunk", chunk=chunk)
                if chunk is not None
                else i18n.t("mcp.warning.origin.reduce")
            )
        return _fallback_notice(self.hop, origin)


#: Unidades de la línea de ahorro: código → clave del catálogo.
_FEEDBACK_UNITS = {
    "chars": "mcp.receipt.unit.chars",
    "image_bytes": "mcp.receipt.unit.image_bytes",
}


def _savings_feedback(chars_in: int, label: str, *, event: dict) -> str:
    """Línea de ahorro que se anexa al resultado cuando la entrada se leyó server-side.

    `event` es la fila en curso ya fundida (`cost.in_flight_row`): los tokens son de **Claude**
    (`claude_tokens`, REQ-035), nunca el `tokens_in` del modelo local. Una imagen dice solo los
    bytes: sin dimensiones no hay forma de saber sus tokens de Claude (REQ-038).
    """
    unit = i18n.t(_FEEDBACK_UNITS[label])
    if cost.is_image(event):
        return "\n\n" + i18n.t("mcp.receipt.read_server_side", amount=_machine(chars_in), unit=unit)
    tokens = claude_tokens(chars_in, kind="text", event=event)
    return "\n\n" + i18n.t(
        "mcp.receipt.read_server_side_tokens",
        amount=_machine(chars_in),
        unit=unit,
        tokens=_machine(tokens),
    )


def _chat(
    model: str,
    system: str,
    user: str | list[dict],
    max_tokens: int,
    temperature: float = 0.2,
    *,
    tool: str = "local_delegate",
    chars_in: int = 0,
    source: str = "inline",
    truncated_in: bool = False,
    raw_len: int | None = None,
    path: str | None = None,
    response_format: dict | None = None,
    json_schema_fallback: bool = False,
    feedback_label: str = "chars",
    feedback: bool = True,
    input_unit: str = "chars",
    strip_fences: bool = False,
    write_to: Path | None = None,
    write_overwrite: bool = False,
    role: str | None = None,
    explicit: bool = False,
    fallback: dict | None = None,
    postprocess: Callable[[str, bool], str] | None = None,
    num_sections: int | None = None,
    focus: bool = False,
    report: dict | None = None,
    trim_cut: Callable[[str], str | None] | None = None,
) -> str:
    """POST al endpoint. Devuelve solo texto y registra la llamada en USAGE_LOG.

    `role` habilita el respaldo de ese rol; `explicit` lo apaga para un modelo elegido por quien
    llama (REQ-005). Con `fallback`, el aviso de que respondió otro modelo se deja en ese dict en
    vez de pegarlo al texto: lo usa quien parsea el resultado (REQ-007). Con `report`, lo mismo
    para el aviso de salida truncada: va a `report["truncated_out"]` y no al texto (B2c).

    #580: with `trim_cut`, an answer cut by `max_tokens` goes through it before the postprocess;
    when it returns a shorter text, that is what is returned and the notice says it was cut back.

    `user` acepta un `str` (texto->texto) o una lista de bloques de contenido
    OpenAI-compatible (p. ej. `[{"type":"text",...},{"type":"image_url",...}]` para
    local_describe_image).
    """
    down = _delegation_off_text() or _backend_down_text()
    if down is not None:
        return down
    entry_id = _inflight_start(tool=tool, model=model, source=source, chars_in=chars_in)
    # Turno por operación (REQ-003): una llamada simple (también la de imagen) es una operación.
    op = _OperationTurn(entry_id, model, tool, role_name=role, explicit=explicit)
    try:
        # Resolved once per operation (REQ-009); `None` keeps today's body (REQ-022).
        role_params = _role_params_for(role, explicit)
        result, latency_ms, json_schema_status, attempts = _run_chat(
            model,
            system,
            user,
            max_tokens,
            temperature,
            response_format=response_format,
            json_schema_fallback=json_schema_fallback,
            role=role,
            explicit=explicit,
            size=chars_in or None,
            entry_id=entry_id,
            op=op,
            role_params=role_params,
        )
    except BaseException as exc:
        _note_failure(exc)  # issue #476: logged by the middleware, never silently lost
        raise
    finally:
        op.release_slot()
        _inflight_end(entry_id)

    text = _strip_think(result.text) if result.ok else result.text
    # Quitar los fences aquí y no en quien llama es lo que permite escribir a disco el código ya
    # limpio: hacerlo fuera dejaría dentro del archivo las ``` que el modelo a veces añade.
    if strip_fences and result.ok:
        text = _strip_fences(text)
    truncated_out = result.finish_reason == "length"
    # #580: never on a write to disk, whose content is the model's answer and nothing else.
    trimmed = None
    if trim_cut is not None and truncated_out and result.ok and write_to is None:
        trimmed = trim_cut(text)
        if trimmed is not None:
            text = trimmed
    # El postproceso trabaja sobre la salida PURA del modelo: antes del aviso de truncado, del de
    # respaldo, de `chars_out` y de la coletilla de ahorro. Hacerlo después dejaría lo que inserta
    # detrás de esos avisos (resumen-por-secciones, revisión del plan B3).
    if postprocess is not None and result.ok:
        text = postprocess(text, truncated_out)
    notice_key = (
        "mcp.warning.output_trimmed" if trimmed is not None else "mcp.warning.output_truncated"
    )
    truncation_notice = f"\n\n{WARNING_MARKER}{i18n.t(notice_key)}]"
    # Con `write_to` el aviso viaja en el RECIBO, no dentro del archivo: lo que se escribe es lo
    # que generó el modelo y nada más.
    if report is not None:
        report["truncated_out"] = truncated_out
    elif truncated_out and write_to is None:
        text += truncation_notice
    loop_notice = _loop_notice(attempts) if result.ok else ""
    if write_to is None:
        text += loop_notice
    fallback_info = _fallback_info(model, result, attempts, op.affinity_tried)
    # La afinidad (T15) no es un respaldo ni lleva aviso: queda en el log (REQ-016).
    served = fallback_info["answered_by"] if fallback_info else (op.affinity or model)
    fallback_notice = ""
    if fallback_info is not None:
        if fallback is not None:
            fallback.update(fallback_info)
        else:
            fallback_notice = _fallback_notice(fallback_info)
    if write_to is None:
        text += fallback_notice
    # Un fallo del backend NO se escribe al archivo: `result.text` trae el mensaje de error, y
    # dejarlo en disco con nombre de código fuente sería peor que no escribir nada. Se devuelve
    # tal cual, igual que en cualquier otra tool.
    # La escritura va ANTES del registro para que `output_to_file` diga lo que pasó de verdad:
    # si falla (el destino apareció durante la inferencia, o el sistema no deja escribir), la fila no
    # cuenta como ahorro una salida que nunca llegó a disco. El error se relanza tras registrar.
    receipt: str | None = None
    write_error: Exception | None = None
    # A model that answers with nothing (or only fences or reasoning) must not leave an empty file
    # behind that looks like a success: nothing is written and the row is a failure.
    empty_write = write_to is not None and result.ok and not text.strip()
    if write_to is not None and result.ok and not empty_write:
        try:
            receipt = _write_target(
                write_to,
                text,
                event=cost.in_flight_row(tool=tool, source=source, path=path),
                overwrite=write_overwrite,
            )
        except Exception as exc:
            write_error = exc
    _log_event(
        tool=tool,
        model=served,
        source=source,
        chars_in=chars_in,
        chars_out=len(text),
        chars_out_raw=len(result.text) if result.ok else None,
        latency_ms=latency_ms,
        ok=result.ok and write_error is None and not empty_write,
        error=(
            "write_failed"
            if write_error is not None
            else "empty_output"
            if empty_write
            else result.error
        ),
        finish_reason=result.finish_reason,
        tokens_in=result.tokens_in,
        tokens_out=result.tokens_out,
        truncated_in=truncated_in,
        truncated_out=truncated_out,
        raw_len=raw_len,
        path=path if source == "path" else None,
        json_schema=json_schema_status,
        input_unit=input_unit,
        output_to_file=receipt is not None,
        chunks=len(attempts),
        model_requested=model if fallback_info or op.affinity else None,
        fallback_reason=fallback_info["reason"] if fallback_info else None,
        fallback_class=fallback_info["class"] if fallback_info else None,
        fallback_detail=fallback_info.get("detail") if fallback_info else None,
        error_class=None if result.ok else _class_value(result.error_class),
        num_sections=num_sections,
        focus=focus,
        connection_failure=None if result.ok else result.connection_failure,
        read_timeout_cause=None if result.ok else result.read_timeout_cause,
        read_timeout_load_ms=None if result.ok else result.read_timeout_load_ms,
        attempts=attempts,
        **op.log_fields(),
        **_backend_params_log_fields(
            role_params, fallback_info["answered_by"] if fallback_info else None
        ),
    )
    if write_error is not None:
        raise write_error
    if empty_write:
        return ERROR_PREFIX + i18n.t("mcp.error.empty_output", target=str(write_to))
    if receipt is not None:
        notices = (truncation_notice if truncated_out else "") + loop_notice
        return receipt + notices + fallback_notice
    # `feedback=False` lo usa quien va a PARSEAR el resultado: anexar la línea de ahorro al texto
    # rompería un JSON válido. Ver `local_extract`, que la recoloca dentro de `_local_delegate`.
    if feedback and source == "path" and result.ok and config.FEEDBACK_ENABLED:
        event = cost.in_flight_row(tool=tool, source=source, path=path, input_unit=input_unit)
        text += _savings_feedback(chars_in, feedback_label, event=event)
    return text


# --- Chunking por límites naturales (local_translate / local_delegate) --------
# Las tools que transforman el texto ENTERO producen tanta salida como entrada, así que una
# sola llamada choca contra max_tokens y devuelve el documento cortado. Partimos la entrada
# por el límite natural más grueso que sirva (headers Markdown -> párrafos -> líneas -> corte
# duro) y traducimos/transformamos cada trozo por separado.
#
# Invariante: "".join(_chunk_text(t, n)) == t. Cada trozo conserva el separador original con
# el que terminaba, así las costuras se reensamblan sin inventar ni perder saltos de línea.
def _split_by_diff_files(text: str) -> list[str]:
    """Corta un diff unificado justo ANTES de la cabecera de cada archivo.

    Un diff no tiene headers Markdown, así que sin esto cae a párrafos y los trozos empiezan a
    mitad de un hunk: líneas `+` huérfanas cuya cabecera —la que dice de qué archivo son— quedó
    en el trozo anterior. Medido sobre un diff de 44 archivos: 1 de 11 trozos empezaba en
    frontera de archivo.

    Se **autoinhibe** si el texto no empieza por una cabecera de diff: así un Markdown que
    incluya un diff dentro de un fence se sigue partiendo por headers, y este splitter no puede
    degradar a `local_translate` ni a `local_summarize` sobre documentos normales.

    El respaldo `--- `/`+++ ` (diffs sin `--git`) solo se usa cuando NO hay ningún `diff --git`:
    en un diff `--git` cada archivo trae también su `--- a/x`, y cortar por las dos cabeceras
    partiría cada archivo en dos, dejando piezas que empiezan en `---` sin decir de qué archivo.
    """
    stripped = text.lstrip()
    if not (stripped.startswith("diff --git ") or re.match(r"--- \S", stripped)):
        return [text]
    if re.search(r"(?m)^diff --git ", text):
        pattern = r"(?m)(?=^diff --git )"
    else:
        pattern = r"(?m)(?=^--- \S.*\n\+\+\+ )"
    return [p for p in re.split(pattern, text) if p]


def _split_by_headers(text: str) -> list[str]:
    """Corta justo ANTES de cada header Markdown (`# `…`###### `)."""
    return [p for p in re.split(r"(?m)(?=^#{1,6} )", text) if p]


def _split_by_paragraphs(text: str) -> list[str]:
    """Corta DESPUÉS de cada línea en blanco (cada trozo conserva su `\\n\\n`)."""
    return [p for p in re.split(r"(?<=\n\n)", text) if p]


def _split_by_lines(text: str) -> list[str]:
    """Corta después de cada `\\n` (cada trozo conserva su salto)."""
    return [p for p in re.split(r"(?<=\n)", text) if p]


_SPLITTERS = (_split_by_diff_files, _split_by_headers, _split_by_paragraphs, _split_by_lines)


# --- Inventario de un diff (local_commit_msg) --------------------------------
# Medido: el `--stat` completo de un diff de 164 585 chars son 2 987 — cabe entero donde el diff
# no cabe. Y con solo ese inventario el modelo ya nombra el cambio real, mientras que con los
# primeros 20 000 chars del diff nombra el primer archivo por orden alfabético. Por eso el paso
# que redacta el mensaje lo recibe SIEMPRE, y por eso se calcula aquí y no se le pide al modelo:
# es un conteo, no un juicio.
@dataclass
class _DiffFile:
    """What a diff says about one file, computed without a model (#461)."""

    path: str
    status: str = "M"  # A (added), M (modified), D (deleted), R (renamed)
    added: int = 0
    removed: int = 0
    plus_symbols: list[str] = field(default_factory=list)
    minus_symbols: list[str] = field(default_factory=list)

    def symbols(self) -> tuple[list[str], list[str], list[str]]:
        """`(added, removed, changed)` top-level names; changed = on both `+` and `-` lines."""
        plus, minus = set(self.plus_symbols), set(self.minus_symbols)
        added = [n for n in dict.fromkeys(self.plus_symbols) if n not in minus]
        removed = [n for n in dict.fromkeys(self.minus_symbols) if n not in plus]
        changed = [n for n in dict.fromkeys(self.plus_symbols) if n in minus]
        return added, removed, changed


# A top-level definition on a `+`/`-` line: column 0 (no indentation), so methods, nested
# functions and locals stay out. Covers Python, JS/TS, Rust, Go and the like; what it misses is
# simply not listed, it never invents a name.
_DIFF_SYMBOL = re.compile(
    r"(?:export\s+(?:default\s+)?)?(?:pub(?:\([\w:]+\))?\s+)?(?:declare\s+)?(?:abstract\s+)?"
    r"(?:async\s+)?"
    r"(?:def|class|function\*?|interface|type|enum|const|let|var|fn|func|struct|trait|mod)"
    r"\s+([A-Za-z_$][\w$]*)"
)


def _diff_facts(diff: str) -> list[_DiffFile]:
    """Per file of the diff: path, A/M/D/R status, `+`/`-` line counts and top-level names.

    El conteo distingue las cabeceras `--- `/`+++ ` de las líneas de contenido por su posición
    —solo son cabecera antes del primer `@@` del archivo— y no por su texto. Mirando el texto,
    borrar una línea que empiece por `--` se registraría como cabecera y no se contaría.
    """
    files: list[_DiffFile] = []
    current: _DiffFile | None = None
    in_hunk = False

    for line in diff.splitlines():
        if line.startswith("diff --git "):
            rest = line[len("diff --git ") :]
            pair = re.match(r"a/(.+) b/\1$", rest)
            current = _DiffFile(pair.group(1) if pair else rest.split(" b/", 1)[-1].lstrip("b/"))
            files.append(current)
            in_hunk = False
        elif current is None:
            continue
        elif line.startswith("@@"):
            in_hunk = True
        elif not in_hunk:
            # Zona de cabecera: `+++ b/x` manda sobre el nombre adivinado de `diff --git`, salvo
            # en un borrado (`+++ /dev/null`), donde el nombre bueno es el de `--- a/x`.
            if line.startswith("+++ "):
                if line[4:] == "/dev/null":
                    current.status = "D"
                else:
                    current.path = line[4:].removeprefix("b/")
            elif line.startswith("--- "):
                if line[4:] == "/dev/null":
                    current.status = "A"
                else:
                    current.path = line[4:].removeprefix("a/")
            elif line.startswith("new file mode"):
                current.status = "A"
            elif line.startswith("deleted file mode"):
                current.status = "D"
            elif line.startswith("rename from "):
                current.status = "R"
            elif line.startswith("rename to "):
                current.path = line[len("rename to ") :]
        elif line.startswith("+"):
            current.added += 1
            if symbol := _DIFF_SYMBOL.match(line, 1):
                current.plus_symbols.append(symbol.group(1))
        elif line.startswith("-"):
            current.removed += 1
            if symbol := _DIFF_SYMBOL.match(line, 1):
                current.minus_symbols.append(symbol.group(1))
    return files


def _diff_inventory(diff: str) -> list[tuple[str, int, int]]:
    """Devuelve `(ruta, líneas añadidas, líneas quitadas)` por archivo del diff."""
    return [(f.path, f.added, f.removed) for f in _diff_facts(diff)]


def _format_inventory(files: list[tuple[str, int, int]], max_chars: int) -> str:
    """Rinde el inventario como texto, colapsado por directorio si no cabe en `max_chars`.

    Sin el colapso, un diff de cientos de archivos desplazaría del prompt final justo el material
    que el modelo tiene que resumir.
    """
    if not files:
        return ""
    added_total = sum(m for _, m, _ in files)
    removed_total = sum(n for _, _, n in files)
    header = f"Archivos del cambio ({len(files)} en total, +{added_total} -{removed_total}):"
    detail = "\n".join(f"  {path} | +{added} -{removed}" for path, added, removed in files)
    if len(header) + 1 + len(detail) <= max_chars:
        return f"{header}\n{detail}"

    by_root: dict[str, list[int]] = {}
    for path, added, removed in files:
        root = path.split("/", 1)[0] if "/" in path else "(raíz)"
        totals = by_root.setdefault(root, [0, 0, 0])
        totals[0] += 1
        totals[1] += added
        totals[2] += removed
    detail = "\n".join(
        f"  {root}/ | {n} archivos, +{added} -{removed}"
        for root, (n, added, removed) in by_root.items()
    )
    return f"{header} agrupados por directorio porque la lista completa no cabía\n{detail}"


def _format_diff_symbols(facts: list[_DiffFile], max_chars: int) -> str:
    """The top-level names each file adds (+), removes (-) or touches (~), within `max_chars`.

    Files that do not fit are counted, not silently dropped: the model must know the list is
    partial and must not read its end as «nothing else changed».
    """
    header = (
        "Definiciones de primer nivel en las líneas +/- del diff (+ añadida, - quitada, ~ tocada):"
    )
    rows: list[str] = []
    for fact in facts:
        added, removed, changed = fact.symbols()
        parts = [
            f"{mark} {', '.join(names)}"
            for mark, names in (("+", added), ("-", removed), ("~", changed))
            if names
        ]
        if parts:
            rows.append(f"  {fact.path}: {'; '.join(parts)}")
    if not rows:
        return ""
    kept: list[str] = []
    used = len(header)
    for row in rows:
        omitted_note = 60  # room for the «N more» line below
        if used + 1 + len(row) + omitted_note > max_chars:
            break
        kept.append(row)
        used += 1 + len(row)
    if not kept:
        return ""
    if len(kept) < len(rows):
        kept.append(
            f"  (y {len(rows) - len(kept)} archivos más con definiciones, omitidos por espacio)"
        )
    return "\n".join([header, *kept])


def _format_diff_facts(facts: list[_DiffFile], max_chars: int) -> str:
    """Inventory with A/M/D/R status plus top-level names, the ground truth of the reduce (#461).

    The file list goes first and keeps the collapse of `_format_inventory`; the names use what is
    left of `max_chars`.
    """
    if not facts:
        return ""
    added_total = sum(f.added for f in facts)
    removed_total = sum(f.removed for f in facts)
    header = (
        f"Archivos del cambio ({len(facts)} en total, +{added_total} -{removed_total}; "
        "A añadido, M modificado, D borrado, R renombrado):"
    )
    detail = "\n".join(f"  {f.status} {f.path} | +{f.added} -{f.removed}" for f in facts)
    files_block = f"{header}\n{detail}"
    if len(files_block) > max_chars:
        files_block = _format_inventory([(f.path, f.added, f.removed) for f in facts], max_chars)
    symbols_block = _format_diff_symbols(facts, max_chars - len(files_block) - 2)
    return f"{files_block}\n\n{symbols_block}" if symbols_block else files_block


# --- Sense and type of a chunked diff (#636) -----------------------------------------------------
# Measured on the diff of the issue (27 KB, 3 parts): the condition lived in one part, and the reduce
# that wrote the message saw only the notes of the parts plus the file inventory, not one literal
# line of the condition and no hint of the type. The message said «ask /running on network
# errors», the opposite of the change, and typed a fix as `feat`. Both facts below are read off the
# diff without a model: the changed condition lines, copied, and the type the diff points to.
_CONDITION = re.compile(r"\b(?:if|elif|while|unless|until|when|and|or|not)\b|&&|\|\||\?\?|[!=]==?")
_CODE_PUNCTUATION = re.compile(r"[()\[\]{}=:?&|!]")
_COMMENT_PREFIXES = ("#", "//", "/*", "*", "--", "<!--")
_DOC_SUFFIXES = (".md", ".rst", ".txt", ".adoc")
_DATA_SUFFIXES = (".json", ".lock", ".csv", ".svg")
_CONDITION_LINE_MAX = 160
_CONDITION_LINES_PER_CHANGE = 6


def _is_test_path(path: str) -> bool:
    name = path.rsplit("/", 1)[-1]
    return (
        path.startswith(("tests/", "test/"))
        or "/tests/" in path
        or "/test/" in path
        or name.startswith("test_")
        or ".test." in name
        or ".spec." in name
        or name.rsplit(".", 1)[0].endswith("_test")
    )


def _is_doc_path(path: str) -> bool:
    return path.lower().endswith(_DOC_SUFFIXES) or path.startswith("docs/")


def _is_changelog_path(path: str) -> bool:
    return path.rsplit("/", 1)[-1].upper().startswith(("CHANGELOG", "CHANGES", "HISTORY", "NEWS"))


def _diff_file_sections(diff: str) -> list[tuple[str, list[str]]]:
    """`(path, lines)` of each `diff --git` section; the path is the one `_diff_facts` gives."""
    sections: list[list[str]] = []
    for line in diff.splitlines():
        if line.startswith("diff --git "):
            sections.append([])
        if sections:
            sections[-1].append(line)
    out = []
    for lines in sections:
        facts = _diff_facts("\n".join(lines))
        if facts:
            out.append((facts[0].path, lines))
    return out


def _hunk_lines(lines: list[str]) -> Iterable[str]:
    """The lines of a file section from its first `@@` on (headers left out)."""
    in_hunk = False
    for line in lines:
        if line.startswith("@@"):
            in_hunk = True
        if in_hunk:
            yield line


def _condition_line(content: str) -> bool:
    text = content.strip()
    if not text or text.startswith(_COMMENT_PREFIXES):
        return False
    return bool(_CONDITION.search(text)) and bool(_CODE_PUNCTUATION.search(text))


@dataclass
class _ConditionChange:
    """One run of `-`/`+` lines of a file that changes a condition (#636)."""

    path: str
    removed: list[str]
    added: list[str]
    order: int

    def rank(self) -> tuple[int, int, int]:
        # Code before its tests, and a condition changed on both sides before one only added.
        return (int(_is_test_path(self.path)), int(not (self.removed and self.added)), self.order)

    def lines(self) -> list[str]:
        def _cut(text: str) -> str:
            text = text.strip()
            if len(text) > _CONDITION_LINE_MAX:
                return text[: _CONDITION_LINE_MAX - 1] + "…"
            return text

        rows = [f"- {_cut(t)}" for t in self.removed] + [f"+ {_cut(t)}" for t in self.added]
        return rows[:_CONDITION_LINES_PER_CHANGE]


def _diff_condition_changes(diff: str) -> list[_ConditionChange]:
    """The changed condition lines of the diff, code first, copied as they are (#636).

    Docs and data files are left out (their prose and strings say «if» and «or» without being a
    condition), and so are comment lines.
    """
    changes: list[_ConditionChange] = []
    for path, lines in _diff_file_sections(diff):
        if _is_doc_path(path) or path.lower().endswith(_DATA_SUFFIXES):
            continue
        for removed, added in _condition_runs(lines):
            changes.append(_ConditionChange(path, removed, added, len(changes)))
    return sorted(changes, key=_ConditionChange.rank)


def _condition_runs(lines: list[str]) -> list[tuple[list[str], list[str]]]:
    """`(removed, added)` condition lines of each run of `-`/`+` lines of one file section."""
    runs: list[tuple[list[str], list[str]]] = []
    removed: list[str] = []
    added: list[str] = []
    for line in [*_hunk_lines(lines), " "]:  # the trailing context line closes the last run
        if line.startswith("-") and _condition_line(line[1:]):
            removed.append(line[1:])
        elif line.startswith("+") and _condition_line(line[1:]):
            added.append(line[1:])
        elif not line.startswith(("-", "+")):
            if removed or added:
                runs.append((removed, added))
            removed, added = [], []
    return runs


def _format_condition_changes(
    diff: str, max_chars: int, header: bool = True, omitted: str | None = None
) -> str:
    """The changed conditions within `max_chars`, grouped by file; `""` if there are none.

    What does not fit is counted, not silently dropped: `omitted` (with `{count}`) says so in the
    warning's language; without it, in the Spanish of the prompt.
    """
    changes = _diff_condition_changes(diff)
    if not changes:
        return ""
    title = "Condiciones cambiadas, copiadas tal cual del diff (- antes, + después):"
    rows: list[str] = [title] if header else []
    used = sum(len(r) + 1 for r in rows)
    omitted_note = 70
    kept = 0
    last_path = None
    for change in changes:
        block = [] if change.path == last_path else [f"  {change.path}:"]
        block += [f"    {row}" for row in change.lines()]
        size = sum(len(r) + 1 for r in block)
        if used + size + omitted_note > max_chars:
            break
        rows += block
        used += size
        kept += 1
        last_path = change.path
    if not kept:
        return ""
    if kept < len(changes):
        note = omitted or "(y {count} cambios de condición más, omitidos por espacio)"
        rows.append(f"  {note.format(count=len(changes) - kept)}")
    return "\n".join(rows)


_COMMIT_TYPES = frozenset(
    {"feat", "fix", "docs", "test", "refactor", "perf", "chore", "ci", "build", "style", "revert"}
)
_BRANCH_TYPE_ALIASES = {
    "bugfix": "fix",
    "hotfix": "fix",
    "feature": "feat",
    "doc": "docs",
    "tests": "test",
}
_FIX_SECTIONS = frozenset(
    {"fixed", "fixes", "bug fixes", "bugfixes", "corregido", "arreglado", "correcciones"}
)
_FEAT_SECTIONS = frozenset({"added", "features", "new", "añadido", "nuevo", "novedades"})
_SECTION_HEADING = re.compile(r"^#{2,4}[ \t]+(\S.*)$")  # linear: no lazy group before `\s*$`


def _changelog_type(lines: list[str]) -> tuple[str, str] | None:
    """`(type, section)` when every entry a CHANGELOG section adds sits under one fix or one feat
    heading (`### Corregido`, `### Added`…); None if mixed, elsewhere or unknown."""
    section = ""
    kinds: set[str] = set()
    named = ""
    for line in _hunk_lines(lines):
        if line.startswith("@@"):
            tail = line.split("@@", 2)[-1].strip()
            if heading := _SECTION_HEADING.match(tail):
                section = heading.group(1)
            continue
        text = line[1:] if line[:1] in "+- " else line
        if heading := _SECTION_HEADING.match(text):
            if not line.startswith("-"):
                section = heading.group(1)
            continue
        if line.startswith("+") and text.strip():
            key = section.strip().lower()
            kind = "fix" if key in _FIX_SECTIONS else "feat" if key in _FEAT_SECTIONS else "other"
            kinds.add(kind)
            named = section.strip()
    if len(kinds) == 1 and kinds <= {"fix", "feat"}:
        return next(iter(kinds)), named
    return None


def _branch_type(path: str | None) -> tuple[str, str] | None:
    """`(type, branch)` when the repo holding the diff file is on a `fix/…`-like branch."""
    if not path:
        return None
    try:
        git_dir = _git_dir_above(Path(path).expanduser().resolve().parent)
    except (OSError, RuntimeError, ValueError):
        return None
    branch = git_history.head_branch(git_dir) if git_dir is not None else None
    if not branch or "/" not in branch:
        return None
    prefix = branch.split("/", 1)[0].lower()
    kind = _BRANCH_TYPE_ALIASES.get(prefix, prefix)
    return (kind, branch) if kind in _COMMIT_TYPES else None


def _commit_type_signal(diff: str, path: str | None) -> tuple[str, str, str] | None:
    """`(type, reason, detail)`: the Conventional Commits type the diff itself points to (#636).

    In order: a `fix/…` branch of the repo holding `path`, a diff of only tests, of only docs, and
    the CHANGELOG section its entries are added under. None when nothing says it clearly.
    """
    if branch := _branch_type(path):
        return branch[0], "branch", branch[1]
    paths = [p for p, _ in _diff_file_sections(diff)]
    if not paths:
        return None
    if all(_is_test_path(p) for p in paths):
        return "test", "tests", ""
    if all(_is_doc_path(p) for p in paths):
        return "docs", "docs", ""
    for p, lines in _diff_file_sections(diff):
        if _is_changelog_path(p) and (found := _changelog_type(lines)):
            return found[0], "changelog", found[1]
    return None


_COMMIT_TYPE_REASONS_PROMPT = {
    "branch": "la rama es «{detail}»",
    "tests": "el diff solo toca tests",
    "docs": "el diff solo toca documentación",
    "changelog": "el CHANGELOG añade su entrada en «{detail}»",
}
_CONVENTIONAL_HEAD = re.compile(r"^([A-Za-z]+)(\([^)\n]*\))?(!)?:[ \t]")


def _with_commit_type(message: str, signal: tuple[str, str, str]) -> tuple[str, str | None]:
    """`(message, old type)`: the first line's type set to the one of `signal` (#636).

    Only the type word changes; scope, `!` and summary stay. A first line that is not
    `type(scope): …` is left as it is, and so is one that already has the type.
    """
    match = _CONVENTIONAL_HEAD.match(message)
    if not match or match.group(1).lower() == signal[0]:
        return message, None
    return signal[0] + message[match.end(1) :], match.group(1)


def _commit_chunked_notices(
    message: str, diff: str, signal: tuple[str, str, str] | None, old_type: str | None
) -> str:
    """The warnings of a chunked message: always the review one, plus the type one (#636)."""
    omitted = i18n.t("mcp.warning.commit_conditions_omitted", count="{count}")
    conditions = _format_condition_changes(diff, 900, header=False, omitted=omitted)
    if conditions:
        review = i18n.t("mcp.warning.commit_chunked_conditions", conditions=conditions)
    else:
        review = i18n.t("mcp.warning.commit_chunked")
    notices = [f"{WARNING_MARKER}{review}]"]
    if signal and old_type:
        reason = i18n.t(f"mcp.warning.commit_type_reason.{signal[1]}", detail=signal[2])
        notices.append(
            f"{WARNING_MARKER}"
            + i18n.t("mcp.warning.commit_type_set", old=old_type, new=signal[0], reason=reason)
            + "]"
        )
    return _before_receipt_lines(message, "\n\n".join(notices))


# --- Troceado de código por definiciones (local_explain_code, B2c) -----------------------------
# Medido (revisión del 2026-10-14): con el truncado a 20 000 chars, la explicación de `cli.py` (32 %
# leído) dio por completa una lista de subcomandos a la que faltaban `doctor`, `benchmark` y
# `llamaswap`. Se trocea por definiciones de primer nivel, para que ninguna quede partida, y el
# paso final recibe SIEMPRE el inventario de nombres, calculado aquí como el del diff.
_TOP_LEVEL_START = re.compile(r"(?:@|async\s+def\s|def\s|class\s)")
_TOP_LEVEL_NAME = re.compile(r"(?m)^(?:async\s+def|def|class)\s+(\w+)")


def _split_by_top_level_defs(text: str) -> list[str]:
    """Corta justo ANTES de cada `def`/`class` de primer nivel (columna 0).

    Los decoradores se pegan a la definición que sigue (también los de varias líneas); lo
    anterior a la primera definición es un trozo. Invariante: `"".join(...) == text`.
    """
    pieces: list[str] = []
    current = ""
    in_decorator = False
    for line in text.splitlines(keepends=True):
        if _TOP_LEVEL_START.match(line):
            # Tras un decorador no se corta: la definición (o el siguiente decorador) va con él.
            if not in_decorator and current:
                pieces.append(current)
                current = ""
            in_decorator = line.startswith("@")
        current += line
    if current:
        pieces.append(current)
    return pieces


def _code_pieces(text: str, budget: int) -> list[str] | None:
    """Trozos de <= `budget` por definiciones de primer nivel; `None` si no hay ninguna."""
    if not _TOP_LEVEL_NAME.search(text):
        return None
    chunks: list[str] = []
    for chunk in _pack(_split_by_top_level_defs(text), budget):
        chunks.extend(_chunk_text(chunk, budget) if len(chunk) > budget else [chunk])
    return chunks


# --- Números de línea (#460) ---------------------------------------------------------------------
# Sin números, «¿en qué línea está X?» no tenía respuesta: el modelo veía el código pelado y, al
# trocear, cada trozo empezaba sin saber dónde caía. Con `path` cada línea llega como `N| línea`, con
# N el número ABSOLUTO del fichero (el que usa `Read offset`), también dentro de cada trozo. Se
# numera ANTES de empaquetar, así el presupuesto en chars mide lo que de verdad viaja.
LINE_PREFIX_SEP = "| "
#: #582: the `N| ` of `_number_lines` at a line start, to know which lines a numbered piece holds.
_PIECE_LINE = re.compile(r"(?m)^(\d{1,7})\| ")


def _number_lines(text: str, start: int = 1) -> str:
    """`text` con `N| ` delante de cada línea, contando desde `start` y cortando solo en `\\n`.

    Solo `\\n`, como `Read` (y `read_text` ya convirtió `\\r\\n`): `splitlines` cortaría también en
    `\\f` o `\\u2028` y desfasaría la cuenta respecto al fichero.
    """
    lines = text.split("\n")
    tail = lines.pop() if lines else ""
    out = [f"{n}{LINE_PREFIX_SEP}{line}\n" for n, line in enumerate(lines, start)]
    if tail:  # última línea sin salto final
        out.append(f"{start + len(lines)}{LINE_PREFIX_SEP}{tail}")
    return "".join(out)


def _numbered_code_pieces(text: str, budget: int) -> list[str]:
    """Trozos numerados de <= `budget` chars, cada uno con su numeración absoluta del fichero.

    Las unidades se cortan sobre el texto SIN numerar (las definiciones de primer nivel, como
    `_code_pieces`, o los párrafos si no hay ninguna: con prefijo ya no quedan líneas en blanco
    que buscar), se numeran con su desplazamiento y luego se empaquetan; una unidad numerada que
    no cabe se parte por líneas, que conservan su prefijo.
    """
    if _TOP_LEVEL_NAME.search(text):
        units = _split_by_top_level_defs(text)
    else:
        units = _split_by_paragraphs(text)
    numbered: list[str] = []
    line = 1
    for unit in units:
        numbered.append(_number_lines(unit, line))
        line += unit.count("\n")
    chunks: list[str] = []
    for chunk in _pack(numbered, budget):
        chunks.extend(_chunk_text(chunk, budget) if len(chunk) > budget else [chunk])
    return chunks


def _top_level_names_with_lines(text: str) -> list[str]:
    """Las definiciones de primer nivel como `nombre:línea` (línea absoluta del fichero)."""
    return [
        f"{m.group(1)}:{text.count(chr(10), 0, m.start()) + 1}"
        for m in _TOP_LEVEL_NAME.finditer(text)
    ]


#: #460: lo que se le dice al modelo del prefijo, en todos los pasos de `local_explain_code` con
#: `path`. Va antes de la orden de idioma, que cierra el system.
_LINE_NUMBERS_CLAUSE = (
    " Cada línea del código empieza por su número de línea en el fichero seguido de «| »; ese "
    "prefijo no es parte del código. Cuando ubiques o cites algo, da ese número de línea."
)

# #582: asked for the lines of each file of a 32-file diff, the model gave 242–257 for a file at
# lines 1–23 of the patch: exactly the `+242,16` of a hunk header. The `N| ` numbering was right;
# the model read the header's numbers (lines of the file before and after) as lines of the patch.
_DIFF_LINES_CLAUSE = (
    " En este diff, ese número es la línea del propio parche; los números de las cabeceras "
    "«@@ -a,b +c,d @@» son líneas de los ficheros antes y después del cambio, no del parche: no "
    "los des como líneas del parche."
)

#: #582: files of a diff listed with their lines at the end of a chunked `local_explain_code`
#: whose question asks for files or lines (`line_check.asks_for_files`) ...
DIFF_INDEX_MAX_FILES = 200
#: ... and for any other question, or none: the index costs the caller's context.
DIFF_INDEX_SHORT_FILES = 50
#: #582: files of the diff named in the hint of one map chunk.
DIFF_HINT_MAX_FILES = 20


def _diff_index_lines(
    ranges: list[tuple[int, int, str]],
    max_chars: int | None = None,
    limit: int = DIFF_INDEX_MAX_FILES,
    more_key: str = "mcp.explain.occurrences_more",
) -> str:
    """`- path: first–last` per file of the diff, cut at `limit` files or `max_chars`."""
    out: list[str] = []
    size = 0
    for first, last, path in ranges[:limit]:
        line = f"- {path}: {first}–{last}"
        if max_chars is not None and size + len(line) + 1 > max_chars:
            break
        out.append(line)
        size += len(line) + 1
    rest = len(ranges) - len(out)
    if rest > 0:
        out.append(i18n.t(more_key, count=rest).strip())
    return "\n".join(out)


def _diff_hint_files(held: list[tuple[int, int, str]]) -> str:
    """#582: the files of one chunk for its map hint, at most `DIFF_HINT_MAX_FILES` of them."""
    listed = ", ".join(
        f"{path} (líneas {first}–{last})" for first, last, path in held[:DIFF_HINT_MAX_FILES]
    )
    rest = len(held) - DIFF_HINT_MAX_FILES
    return listed + (i18n.t("mcp.explain.occurrences_more", count=rest) if rest > 0 else "")


def _diff_hint_reserve(ranges: list[tuple[int, int, str]]) -> int:
    """#582: the most a chunk's diff hint can take, to leave it room in the chunk's budget."""
    longest = sorted(ranges, key=lambda r: len(r[2]), reverse=True)[:DIFF_HINT_MAX_FILES]
    return len(_diff_hint_files(longest)) + 200 if ranges else 0


def _verified_lines(answer: str, question: str, content: str, truncated: bool = False) -> str:
    """#460: `answer` plus what the program checked of its line numbers against the whole file.

    The model cites wrong lines even seeing the `N| ` prefix, so the numbers are not left to it:
    citations whose line holds none of the identifiers they refer to get a warning, and each
    code-like identifier of the question gets its exact lines, found by whole-word search. The
    prose is not touched; with nothing to report, `answer` comes back byte for byte.
    """
    result = line_check.check(answer, question, content, truncated)
    extra: list[str] = []
    # #527: an answer that says there is nothing to answer with, while the question's identifiers
    # are in the file, contradicts the exact search below: it is flagged, not presented as valid.
    found_any = [name for name, lines in result.found if lines]
    if found_any and line_check.claims_no_information(answer):
        names = ", ".join(f"`{name}`" for name in found_any)
        extra.append(f"{WARNING_MARKER}{i18n.t('mcp.explain.contradiction', names=names)}]")
    if result.mismatched:
        cited = ", ".join(c.label() for c in result.mismatched)
        extra.append(f"{WARNING_MARKER}{i18n.t('mcp.explain.lines_unverified', lines=cited)}]")
    # #538: a word of the question that the file does not hold, asserted by the answer in a
    # sentence that neither negates it nor stands on the code, may be the question's premise
    # confirmed («implicit retention» of backups that are never deleted): flagged, not judged.
    premises = line_check.unsupported_premises(answer, question, content, truncated)
    if premises:
        terms = ", ".join(f"«{term}»" for term in premises)
        extra.append(f"{WARNING_MARKER}{i18n.t('mcp.explain.premise_unsupported', terms=terms)}]")
    # #538 (reopened): the same kind of word asserted only beside real code («the split by
    # subagent is done in `by_side` (line 9)»): the file never names it, so it gets a notice.
    beside = line_check.premises_beside_code(answer, question, content, truncated)
    if beside:
        terms = ", ".join(f"«{term}»" for term in beside)
        extra.append(i18n.t("mcp.explain.premise_beside_code", terms=terms))
    for name, lines in result.found:
        if not lines:
            extra.append(i18n.t("mcp.explain.occurrences_none", name=name))
            continue
        shown = ", ".join(str(n) for n in lines[: line_check.MAX_OCCURRENCES])
        rest = len(lines) - line_check.MAX_OCCURRENCES
        if rest > 0:
            shown += i18n.t("mcp.explain.occurrences_more", count=rest)
        extra.append(i18n.t("mcp.explain.occurrences", name=name, lines=shown))
    if not extra:
        return answer
    return answer.rstrip() + "\n\n" + "\n".join(extra)


def _format_names(names: list[str], max_chars: int, with_lines: bool = False) -> str:
    """El inventario de definiciones de primer nivel, recortado con su cuenta si no cabe."""
    if not names:
        return ""
    count = f"{len(names)} en total, como nombre:línea" if with_lines else f"{len(names)} en total"
    header = f"Definiciones de primer nivel del fichero ({count}):"
    shown: list[str] = []
    used = len(header)
    for name in names:
        if used + len(name) + 2 > max_chars:
            break
        shown.append(name)
        used += len(name) + 2
    rest = len(names) - len(shown)
    tail = f" y {rest} más" if rest else ""
    return f"{header} {', '.join(shown)}{tail}"


# B2e: lo que una función REGISTRA no es una definición de primer nivel. Medido en vivo (B2d) y con
# la sonda de `evidence/B2e/probes/`: `cli.py` da 4 trozos, `build_parser` registra 16 subcomandos
# con `add_parser("…")` (y `benchmark` con `benchmark.add_parser(sub)`, sin el literal), y la
# explicación final perdió `doctor` y `benchmark` porque dependían de que el modelo los copiara dos
# veces, en la nota del trozo y en el reduce. Se calculan aquí con `ast`, como el inventario.
#: Las llamadas que registran un nombre con su primer argumento (`sub.add_parser("doctor")`).
_REGISTERING_CALLS = ("add_parser",)


def _registered_names(text: str) -> list[tuple[str | None, list[str], list[str]]]:
    """(función, nombres literales, módulos) de cada función que registra algo, en orden.

    `nombres` son los primeros argumentos literales de `X.add_parser("…")`; `módulos`, la `X` de
    `X.add_parser(sub)` sin literal (el módulo registra lo suyo). La función es la más interna que
    contiene la llamada (`None` en el nivel del módulo). `[]` si `ast` no puede leer el fichero.
    """
    try:
        tree = ast.parse(text)
    except (SyntaxError, ValueError):
        return []
    found: dict[str | None, tuple[list[str], list[str]]] = {}

    def _visit(node: ast.AST, owner: str | None) -> None:
        for child in ast.iter_child_nodes(node):
            inner = owner
            if isinstance(child, ast.FunctionDef | ast.AsyncFunctionDef):
                inner = child.name
            elif (
                isinstance(child, ast.Call)
                and isinstance(child.func, ast.Attribute)
                and child.func.attr in _REGISTERING_CALLS
                and child.args
            ):
                first = child.args[0]
                names, modules = found.setdefault(owner, ([], []))
                if isinstance(first, ast.Constant) and isinstance(first.value, str):
                    if first.value not in names:
                        names.append(first.value)
                elif isinstance(child.func.value, ast.Name) and child.func.value.id not in modules:
                    modules.append(child.func.value.id)
            _visit(child, inner)

    _visit(tree, None)
    return [(owner, names, modules) for owner, (names, modules) in found.items()]


def _format_registered(
    registered: list[tuple[str | None, list[str], list[str]]], max_chars: int
) -> str:
    """El inventario de lo que registra cada función, recortado con su cuenta si no cabe."""
    if not registered:
        return ""
    header = "Nombres que registran las funciones del fichero (llamadas a add_parser):"
    lines = [header]
    used = len(header)
    for owner, names, modules in registered:
        label = f"- {owner}" if owner else "- nivel del módulo"
        parts = list(names) + [f"lo que registra el módulo `{m}`" for m in modules]
        shown: list[str] = []
        line_used = len(label) + 2
        for part in parts:
            # Sitio para la cola « y N más», que también cuenta.
            if used + line_used + len(part) + 2 + len(" y 9999 más") > max_chars:
                break
            shown.append(part)
            line_used += len(part) + 2
        if not shown:
            break
        rest = len(parts) - len(shown)
        tail = f" y {rest} más" if rest else ""
        lines.append(f"{label}: {', '.join(shown)}{tail}")
        used += line_used + 1
    return "\n".join(lines) if len(lines) > 1 else ""


def _pack(pieces: list[str], max_chars: int) -> list[str]:
    """Agrupa piezas consecutivas en trozos de <= max_chars (sin partir ninguna pieza)."""
    packed: list[str] = []
    current = ""
    for piece in pieces:
        if current and len(current) + len(piece) > max_chars:
            packed.append(current)
            current = piece
        else:
            current += piece
    if current:
        packed.append(current)
    return packed


def _chunk_text(text: str, max_chars: int, _level: int = 0) -> list[str]:
    """Parte `text` en trozos de <= max_chars por el límite natural más grueso posible."""
    if len(text) <= max_chars:
        return [text]
    if _level >= len(_SPLITTERS):
        # Sin ningún límite natural utilizable (p. ej. un solo párrafo gigantesco): corte duro.
        return [text[i : i + max_chars] for i in range(0, len(text), max_chars)]
    pieces = _SPLITTERS[_level](text)
    if len(pieces) <= 1:
        return _chunk_text(text, max_chars, _level + 1)
    chunks: list[str] = []
    for chunk in _pack(pieces, max_chars):
        if len(chunk) > max_chars:
            chunks.extend(_chunk_text(chunk, max_chars, _level + 1))
        else:
            chunks.append(chunk)
    return chunks


def _reattach_separator(chunk: str, output: str) -> str:
    """Devuelve la salida del trozo con el separador original del final del trozo.

    Conserva el formato en la costura: si el trozo terminaba en línea en blanco, la salida
    también; si terminaba en un simple `\\n` (mitad de una lista o de un bloque de código),
    no se inyecta un párrafo que no estaba en el original.
    """
    trailing = chunk[len(chunk.rstrip()) :]
    return output.strip() + trailing


def _chat_chunked(
    model: str,
    system: str,
    content: str,
    build_user,
    *,
    tool: str,
    source: str,
    temperature: float = 0.2,
    truncated_in: bool = False,
    raw_len: int | None = None,
    path: str | None = None,
    chunk_chars: int | None = None,
    role: str | None = None,
    explicit: bool = False,
) -> str:
    """Procesa `content` por trozos y concatena las salidas EN ORDEN.

    Una llamada al backend por trozo (cada una con su propio `max_tokens <= CHUNK_MAX_TOKENS`),
    un único evento en el log con `chunks: N`, y una sola entrada en "En curso" que va marcando
    el trozo en proceso. Si un trozo aun así sale truncado, se vuelve a partir y se reintenta:
    el resultado final llega completo en vez de con el aviso `[salida truncada]`.
    """
    down = _delegation_off_text() or _backend_down_text()
    if down is not None:
        return down
    chunk_chars = chunk_chars or config.CHUNK_CHARS
    chunks = _chunk_text(content, chunk_chars)
    # Issue #479: resolved before the operation registers as in flight, so nothing between
    # `_inflight_start` and the `try` whose `finally` calls `_inflight_end` can raise.
    role_params = _role_params_for(role, explicit)
    outputs: list[str] = []
    calls = 0
    latency_ms = 0
    tokens_in: int | None = None
    tokens_out: int | None = None
    failed: ChatResult | None = None
    truncated_out = False
    # Las llamadas reales de toda la operación, saltos incluidos (REQ-024).
    all_attempts: list[Attempt] = []

    def _accumulate(result: ChatResult, ms: int, attempts: list[Attempt]) -> None:
        nonlocal calls, latency_ms, tokens_in, tokens_out
        all_attempts.extend(attempts)
        calls += len(attempts)
        latency_ms += ms
        if result.tokens_in is not None:
            tokens_in = (tokens_in or 0) + result.tokens_in
        if result.tokens_out is not None:
            tokens_out = (tokens_out or 0) + result.tokens_out

    def _process(piece: str, depth: int = 0) -> str | None:
        """Devuelve el texto del trozo, o None si el backend falló (aborta la operación)."""
        nonlocal failed, truncated_out
        max_tokens = min(len(piece) // 2 + 128, config.CHUNK_MAX_TOKENS)
        result, ms, attempts = current.call(
            system, build_user(piece.strip()), max_tokens, temperature, size=len(piece)
        )
        _accumulate(result, ms, attempts)
        if not result.ok:
            failed = result
            return None
        if result.finish_reason == "length" and depth < 2 and len(piece) > config.CHUNK_MIN_CHARS:
            # El trozo seguía siendo demasiado grande para el techo de tokens: pártelo y
            # reintenta en vez de devolver la salida cortada.
            halves = _chunk_text(piece, max(config.CHUNK_MIN_CHARS, len(piece) // 2))
            if len(halves) > 1:
                _inflight_phase(entry_id, "retry")
                split.split(len(halves))
                parts: list[str] = []
                for half in halves:
                    split.next_part()
                    out = _process(half, depth + 1)
                    if out is None:
                        return None
                    parts.append(_reattach_separator(half, out))
                if depth == 0:
                    # Issue #508: the split of this chunk is over; the rest is plain map again.
                    _inflight_phase(entry_id, "map")
                    split.end()
                return "".join(parts).strip()
        split.done()
        if result.finish_reason == "length":
            truncated_out = True
        return _strip_think(result.text)

    entry_id = _inflight_start(
        tool=tool, model=model, source=source, chars_in=len(content), chunks=len(chunks)
    )
    split = _ChunkParts(entry_id)
    # Turno por operación (REQ-003): todos los trozos bajo el mismo turno.
    op = _OperationTurn(entry_id, model, tool, role_name=role, explicit=explicit)
    # The role's parameters, resolved once for every chunk and step (REQ-009, REQ-012).
    current = _CurrentModel(model, role, explicit, entry_id, op, role_params=role_params)
    try:
        for index, piece in enumerate(chunks, start=1):
            _inflight_progress(entry_id, index)
            current.chunk = index
            output = _process(piece)
            if output is None:
                break
            outputs.append(_reattach_separator(piece, output))
    except BaseException as exc:
        _note_failure(exc)  # issue #476: logged by the middleware, never silently lost
        raise
    finally:
        op.release_slot()
        _inflight_end(entry_id)

    if failed is not None:
        text = failed.text + current.timeout_note(failed, len(chunks))  # issue #572
        ok = False
        error = failed.error
        finish_reason = failed.finish_reason
    else:
        text = "".join(outputs).strip()
        ok = True
        error = None
        finish_reason = "length" if truncated_out else "stop"
        if truncated_out:
            text += f"\n\n{WARNING_MARKER}{i18n.t('mcp.warning.output_truncated')}]"
        text += _loop_notice(all_attempts)
        text += current.notice(len(chunks) > 1)

    _log_event(
        tool=tool,
        model=current.served if ok or current.affinity else model,
        source=source,
        chars_in=len(content),
        chars_out=len(text),
        latency_ms=latency_ms,
        ok=ok,
        error=error,
        finish_reason=finish_reason,
        tokens_in=tokens_in,
        tokens_out=tokens_out,
        truncated_in=truncated_in,
        truncated_out=truncated_out,
        raw_len=raw_len,
        path=path if source == "path" else None,
        chunks=calls,
        pieces=len(chunks),
        attempts=all_attempts,
        **current.log_fields(failed),
    )
    if source == "path" and ok and config.FEEDBACK_ENABLED:
        event = cost.in_flight_row(tool=tool, source=source, path=path)
        text += _savings_feedback(len(content), "chars", event=event)
    if ok and calls > 1 and config.FEEDBACK_ENABLED:
        text += "\n\n" + i18n.t("mcp.receipt.chunked", calls=calls)
    return text


# Marcas inequívocas: códigos de error y frases que solo aparecen en un desborde.
_OVERFLOW_MARKERS = (
    "exceed_context_size",  # tipo de error de llama.cpp
    "context_length_exceeded",  # código de OpenAI/vLLM
    "context window",
    "prompt is too long",
)
# Fuera de esas, se exige una palabra de «contexto» Y una de «exceso». Ninguna de las dos por
# separado dice nada —`context shift` y `maximum tokens` son opciones normales del backend—,
# juntas sí.
_OVERFLOW_CONTEXT_WORDS = ("context", "contexto")
_OVERFLOW_EXCESS_WORDS = (
    "exceed",  # cubre exceeds / exceeded / exceeding
    "too long",
    "too large",
    "too many tokens",
    "overflow",
    "maximum",
)


def _is_context_overflow(result: ChatResult | None) -> bool:
    """True si el backend rechazó la llamada por no caber en el contexto del modelo.

    Los presupuestos de troceado están en CARACTERES y el límite del modelo en TOKENS, y la
    relación entre los dos depende del contenido: la prosa de un `.md` da 3,12 chars/token y
    `uv.lock` —hashes y URLs— da 1,57, medido. Un presupuesto en chars que sirve para un
    documento revienta con otro, así que el que manda tiene que ser el límite real, no la
    estimación: ver `_chat_map_reduce`.

    La detección **no puede ser una lista de literales de un proveedor**. Esto comparaba contra
    tres marcas y el backend de referencia dice `Context size has been exceeded.`, que no casa
    con ninguna: el reintento adaptativo llevaba anulado desde entonces y `local_summarize` se
    rendía con el `CHANGELOG.md` del propio repo. El catálogo son endpoints OpenAI-compatible
    distintos (llama-swap, Ollama, LM Studio, vLLM) y cada uno lo dice a su manera.

    La asimetría manda hacia el lado generoso: un falso positivo cuesta como mucho dos
    reintentos con trozos más pequeños, un falso negativo anula el mecanismo entero.
    """
    if result is None:
        return False
    text = result.text.lower()
    if any(marker in text for marker in _OVERFLOW_MARKERS):
        return True
    mentions_context = any(c in text for c in _OVERFLOW_CONTEXT_WORDS)
    mentions_excess = any(e in text for e in _OVERFLOW_EXCESS_WORDS)
    return mentions_context and mentions_excess


def _role_for_size(probe_len: int) -> tuple[str, str]:
    """(rol, modelo) de las tools que enrutan por tamaño: largo por encima del umbral, si no mecánico.

    Devuelve el ROL además del modelo porque el tope de entrada es del rol: con dos roles sobre el
    mismo modelo, preguntar el tope por el nombre del modelo daría el de otro rol.
    """
    role = "long" if probe_len > config.LONG_INPUT_CHARS else "mechanical"
    return role, config.models_by_role()[role]


def _map_budget(max_chars: int) -> int:
    """Caracteres por trozo del map: el 80 % del tope, para dejar sitio al prompt y a la salida."""
    return max(config.CHUNK_MIN_CHARS, int(max_chars * 0.8))


#: #497: a regroup level must leave at most this share of the material it was given; one that
#: does not is not converging, and the map/reduce stops regrouping instead of repeating the level.
REGROUP_MIN_SHRINK = 0.8

#: #497: backend calls per chunk a map/reduce may reach and still split-retry a cut output (map
#: and regroup): one split per chunk with one more level on average. The calls that do not retry
#: (one per chunk, per regroup group and the reduce) are never refused.
MAP_REDUCE_RETRY_CALLS_PER_PIECE = 4


def _monotonic() -> float:
    """#596: the clock of the map's time budget (one name, so a test can drive it)."""
    return time.monotonic()


def _call_started() -> float | None:
    """#596: when the tool call started (its cancellation token); `None` outside a tool call.

    Outside one (a measurement script against the backend) there is no client limit to keep, so
    the map reads every chunk, as always.
    """
    token = cancellation.current()
    return token.started if token is not None else None


def _map_time_left(
    budget_s: float, call_seconds: list[float], started: float, calls_ahead: int = 2
) -> bool:
    """#596: whether `calls_ahead` more backend calls still fit `budget_s` seconds of the call.

    Each call is estimated by the slowest of the calls made after the first: the first also pays
    the model load and the wait for the turn, which do not repeat. With fewer than two calls made
    there is no estimate yet and the work goes on. The callers count the reduce among the calls
    ahead: the next chunk and the reduce (2), a split retry and the reduce, a regroup level and
    the reduce.
    """
    if len(call_seconds) < 2:
        return True
    per_call = max(call_seconds[1:])
    return _monotonic() - started + calls_ahead * per_call <= budget_s


def _pieces_chars(pieces: list) -> int:
    """#596: the characters of `pieces` (text, or the `.text` of a section piece)."""
    return sum(len(p if isinstance(p, str) else getattr(p, "text", "")) for p in pieces)


#: #598: the cap multiplier of the one retry of a cut regroup step that a split cannot halve.
REGROUP_WIDEN_FACTOR = 2


def _widened_cap(model: str, cap: int, prompt_chars: int) -> int:
    """#598: the cap of the widened regroup retry: twice `cap`, within what the backend accepts.

    No more than `CHUNK_MAX_TOKENS` (the cap of any chunked call) nor than the room the prompt
    leaves in the model's context (estimated as `_reasoning_fits` does), so the retry is not a
    call the backend is bound to reject. At most `cap` means there is no wider retry to make.
    """
    n_ctx, _estimated = llamaswap_config.model_context_size(model)
    prompt_tokens = math.ceil(
        prompt_chars * config.REASONING_CONTEXT_MARGIN / config.CHARS_PER_TOKEN
    )
    return min(cap * REGROUP_WIDEN_FACTOR, config.CHUNK_MAX_TOKENS, n_ctx - prompt_tokens)


def _regroup_widen_shrinks(group_chars: int, cut_chars: int) -> bool:
    """#598: whether a retry with `REGROUP_WIDEN_FACTOR` times the cap still shrinks the group.

    In the worst case the wider output is cut too, at `REGROUP_WIDEN_FACTOR × cut_chars`; it must
    still leave at most `REGROUP_MIN_SHRINK` of the group, or the level stops converging (#497).
    """
    return REGROUP_WIDEN_FACTOR * cut_chars <= group_chars * REGROUP_MIN_SHRINK


def _regroup_split_shrinks(group_chars: int, cut_chars: int, parts: int) -> bool:
    """#497: whether splitting a cut regroup step can still halve its group.

    The parts are asked with the same cap as the cut step, so in the worst case each of them is
    cut too, at about `cut_chars`.
    """
    return parts * cut_chars * 2 <= group_chars


def _split_in_two(text: str) -> list[str]:
    """Halves of `text` for a split retry of the map/reduce (#455), in two parts when it can.

    #497: packing by lines up to exactly half often leaves a third scrap of a few dozen
    characters, which costs one more backend call. Only then is a 60 % cap tried, and kept if it
    gives two parts; otherwise the split stays as before.
    """
    parts = _chunk_text(text, max(config.CHUNK_MIN_CHARS, len(text) // 2))
    if len(parts) > 2:
        wider = _chunk_text(text, max(config.CHUNK_MIN_CHARS, len(text) * 3 // 5))
        if len(wider) == 2:
            return wider
    return parts


def _piece_lines(content: str, piece: Any) -> tuple[int, int] | None:
    """#455: first and last line of `piece` in `content`, or None if it is not found only once."""
    text = piece if isinstance(piece, str) else getattr(piece, "text", None)
    if not isinstance(text, str) or not isinstance(content, str):
        return None
    text = text.strip()
    if not text or content.count(text) != 1:
        return None
    first = content.count("\n", 0, content.find(text)) + 1
    return first, first + text.count("\n")


def _truncated_piece_entries(content: str, truncated: list[tuple[Any, Any]]) -> list[dict]:
    """#455: `{"piece": n}` per map partial left cut, with `"lines": [a, b]` when known."""
    entries: list[dict] = []
    for number, piece in truncated:
        entry: dict = {"piece": number}
        lines = _piece_lines(content, piece)
        if lines is not None:
            entry["lines"] = list(lines)
        entries.append(entry)
    return entries


def _truncated_pieces_notice(entries: list[dict]) -> str:
    """#455: the tail of the truncation notice that names the pieces; empty without them."""
    if not entries:
        return ""
    items = ", ".join(
        i18n.t(
            "mcp.warning.truncated_piece_lines",
            piece=e["piece"],
            first=e["lines"][0],
            last=e["lines"][1],
        )
        if "lines" in e
        else str(e["piece"])
        for e in entries
    )
    return i18n.t("mcp.warning.truncated_pieces", pieces=items)


def _truncated_calls_notice(truncated: int, calls: int, retried: int = 0) -> str:
    """The «output truncated in N of M calls» notice of a chunked operation.

    #487: `truncated` only counts the cuts left in the result; the cut calls that were split and
    retried (`retried`) are named apart, so the notice adds up to the `length` steps of the log.
    """
    notice = i18n.t("mcp.warning.output_truncated_calls", truncated=truncated, calls=calls)
    if retried:
        notice += i18n.t("mcp.warning.retried_calls", retried=retried)
    return notice


def _combine_cut_notice(steps: list[dict], retried: int = 0, widened: int = 0) -> str:
    """#598: the tail of the truncation notice, right after «truncated in N of M calls».

    First how many of the cuts left are regroup steps: a cut map partial loses part of one chunk,
    a cut regroup loses the notes of whole chunks, so an answer built on it may deny what those
    notes said. Then the split retries of #487 (`retried`) and the cut regroup steps redone with a
    wider cap (`widened`), named apart so the notice adds up to the `length` steps of the log.
    """
    combine = sum(
        1
        for s in steps
        if s.get("kind") == "regroup"
        and s.get("finish_reason") == "length"
        and not s.get("retried")
    )
    notice = i18n.t("mcp.warning.combine_cut", count=combine) if combine else ""
    if retried:
        notice += i18n.t("mcp.warning.retried_calls", retried=retried)
    if widened:
        notice += i18n.t("mcp.warning.widened_calls", widened=widened)
    return notice


def _dump_chunk_notes(
    folder: str, tool: str, entry_id: int, steps: list[dict], texts: list[str]
) -> None:
    """B2e: the output of every step of a chunked operation, to a LOCAL file, for a measurement.

    Only with `LOCAL_DELEGATE_DUMP_CHUNK_NOTES=<dir>` (off by default). It writes to the disk of
    this machine and nothing else: the usage log keeps the steps without their text. Best effort,
    like the log: a folder that cannot be written never breaks the tool.
    """
    # Best effort, like the usage log: a folder that cannot be written never breaks the tool.
    with suppress(OSError, ValueError):
        stamp = _utcnow().strftime("%Y%m%dT%H%M%S%fZ")
        target = Path(folder) / f"{tool}-{stamp}-{entry_id}.json"
        target.parent.mkdir(parents=True, exist_ok=True)
        data = {
            "tool": tool,
            "steps": [dict(step, text=text) for step, text in zip(steps, texts, strict=False)],
        }
        target.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _chat_map_reduce(
    model: str,
    system: str,
    content: str,
    build_user,
    *,
    max_chars: int,
    tool: str,
    source: str,
    max_words: int,
    temperature: float = 0.2,
    raw_len: int | None = None,
    path: str | None = None,
    reduce_system: str | None = None,
    build_reduce=None,
    partial_max_words: int | None = None,
    role: str | None = None,
    explicit: bool = False,
    pieces: list | None = None,
    system_for: Callable[[Any], str] | None = None,
    user_for: Callable[[Any], str] | None = None,
    words_for: Callable[[Any], int] | None = None,
    tokens_for: Callable[[Any, int], int] | None = None,
    split_for: Callable[[Any], list] | None = None,
    reduce: str = "model",
    reduce_extra: str = "",
    postprocess: Callable[[str, bool], str] | None = None,
    num_sections: int | None = None,
    focus: bool = False,
    response_format: dict | None = None,
    json_schema_fallback: bool = False,
    reduce_shortcut: Callable[[list[str]], str | None] | None = None,
    map_partial_for: Callable[[Any, str], str] | None = None,
    report: dict | None = None,
    max_tokens_for: Callable[[int], int] | None = None,
    final_max_tokens_for: Callable[[int], int] | None = None,
    time_budget_s: float | None = None,
    time_report: dict | None = None,
    widen_cut_regroup: bool = False,
    concat_retry: Callable[[str, bool], tuple[str, str, int, Callable[[str], str]] | None]
    | None = None,
) -> str:
    """Resume un documento que no cabe en el modelo: resume por trozos y luego los resúmenes.

    El chunking de `_chat_chunked` sirve para *transformar* (traducir, reescribir): concatenar
    las salidas es correcto porque cada trozo se corresponde con su parte del resultado. Para
    **reducir** —un único resumen de todo— concatenar no vale: haría falta un resumen por trozo
    pegado con otro, no un resumen global. De ahí el map-reduce.

    Hasta ahora estas tools simplemente *truncaban* la entrada y avisaban, que en un documento
    grande significa resumir el principio e ignorar el resto en silencio útil. Ahora se lee
    entero.

    El reduce es jerárquico: si los resúmenes parciales tampoco caben, se vuelven a resumir por
    niveles (tope de 3, suficiente para cualquier archivo realista y con final garantizado).
    Como en `_chat_chunked`: N llamadas, **un** evento de log con `chunks: N`.

    **Modo por trozo** (resumen-por-secciones): quien llama trae los trozos hechos (`pieces`) y
    cómo tratar cada uno —`system_for`, `user_for`, `words_for`, `tokens_for` y `split_for`, que
    valen también para los subtrozos del reintento por desborde—. Con `reduce="concat"` no hay
    reduce por el modelo: los parciales ya están en su formato final y se unen en orden. Sin esos
    parámetros, el comportamiento es el de siempre, byte a byte.

    **Salida que se parsea** (`local_extract` troceado, B2c): `response_format` va en cada paso;
    `reduce_shortcut` puede dar el resultado sin llamar al modelo (devuelve `None` si no puede); y
    con `report` no se pega nada al texto —ni el aviso de truncado, ni el de respaldo, ni el
    ahorro, ni el recibo—: esos datos quedan en `report` para que quien parsea los recoloque.

    `max_tokens_for(words)` replaces the shared `2·w+64` cap of every step (map, regroup and
    reduce) for a tool that needs its own (lint, B2d-2). `final_max_tokens_for(words)`, when
    given, replaces it only in the steps that combine partials (reduce and regroup): the map keeps
    `max_tokens_for` (lint, B2e).

    #596: with `time_budget_s`, the map stops before a chunk that would leave no time for itself
    and the reduce within that many seconds of the tool call (`_map_time_left`); the reduce works
    on the chunks read, and the answer says how many were (`time_report` gets the figures).
    Without it, every chunk is read, as always. #598: `widen_cut_regroup` turns on the widened
    retry of a cut regroup step and the note-combining tail of the truncation notice.

    #691: with `reduce="concat"`, `concat_retry(joined, truncated)` may ask for one more step over
    the joined partials: it returns `(system, user, max_tokens, merge)` or `None`. That step runs
    once, in the same operation (`kind: "sections_retry"` in `steps`); `merge(answer)` gives the
    new text. A failed retry is not an error: the joined partials stay as they were.
    """
    down = _delegation_off_text() or _backend_down_text()
    if down is not None:
        return down
    budget = _map_budget(max_chars)
    if pieces is None:
        pieces = _chunk_text(content, budget)
    # Issue #479: resolved before the operation registers as in flight, so nothing between
    # `_inflight_start` and the `try` whose `finally` calls `_inflight_end` can raise.
    role_params = _role_params_for(role, explicit)
    calls = 0
    latency_ms = 0
    tokens_in: int | None = None
    tokens_out: int | None = None
    failed: ChatResult | None = None
    truncated_calls = 0  # llamadas que acabaron por `length`: un parcial cortado ya perdió material
    # #487: calls cut by `length` and replaced by their split retry (`retried` in `steps`).
    retried_calls = 0
    # #598: cut regroup steps redone with a wider cap (`retried` in `steps` too), named apart.
    widened_calls = 0
    # #596: chunks read before the time budget ran out; `None` while every chunk is read.
    time_cut: int | None = None
    # #497: the regroup stopped before the reduce (a level that did not shrink, or three levels):
    # the result is the regrouped notes joined, not one combined answer.
    unreduced = False
    # Las llamadas reales de toda la operación, saltos incluidos (REQ-024).
    all_attempts: list[Attempt] = []

    raw_chars = 0  # what the model generated, before `_strip_think` and the post-processing
    # B2e: one entry per step (map, regroup, reduce) for the usage log, without the text; the text
    # goes only to the local dump of `LOCAL_DELEGATE_DUMP_CHUNK_NOTES` when it is on.
    steps: list[dict] = []
    step_texts: list[str] = []
    dump_dir = config.dump_chunk_notes_dir()

    # #596: the seconds of each backend step and when the tool call started (`None` outside one,
    # or without a time budget: then nothing is ever stopped for time).
    call_seconds: list[float] = []
    call_started: float | None = _call_started() if time_budget_s else None
    # #596: a cut kept, or notes cut before the reduce, because the time budget ran short.
    time_short = False

    def _time_fits(calls_ahead: int) -> bool:
        if call_started is None or not time_budget_s:
            return True
        return _map_time_left(time_budget_s, call_seconds, call_started, calls_ahead)

    def _one(sys_prompt: str, user: str, max_tokens: int, kind: str = "map") -> str | None:
        nonlocal calls, latency_ms, tokens_in, tokens_out, failed, truncated_calls, raw_chars
        step_started = _monotonic()
        result, ms, attempts = current.call(
            sys_prompt,
            user,
            max_tokens,
            temperature,
            size=len(user),
            response_format=response_format,
            json_schema_fallback=json_schema_fallback,
        )
        call_seconds.append(_monotonic() - step_started)
        all_attempts.extend(attempts)
        calls += len(attempts)
        latency_ms += ms
        if result.tokens_in is not None:
            tokens_in = (tokens_in or 0) + result.tokens_in
        if result.tokens_out is not None:
            tokens_out = (tokens_out or 0) + result.tokens_out
        steps.append(
            {
                "kind": kind,
                "chars_out": len(result.text) if result.ok else 0,
                "finish_reason": result.finish_reason,
            }
        )
        if dump_dir:
            step_texts.append(result.text if result.ok else "")
        if not result.ok:
            failed = result
            return None
        raw_chars += len(result.text)
        if result.finish_reason == "length":
            truncated_calls += 1
        return _strip_think(result.text)

    def _last_cut() -> bool:
        """#455: whether the step `_one` just ran (and returned text) ended by `length`."""
        return bool(steps) and steps[-1]["finish_reason"] == "length"

    def _discard_last() -> None:
        """#455: the last step was cut and is retried split: it stops counting as truncated."""
        nonlocal truncated_calls, raw_chars, retried_calls
        steps[-1]["retried"] = True
        truncated_calls -= 1
        # #487: still counted apart, so the notice adds up to the `length` steps of the log.
        retried_calls += 1
        raw_chars -= steps[-1]["chars_out"]

    # #455: (number of the top-level piece, the piece) of each map partial still cut after the
    # retries, to say in the notice which part of the input may be missing.
    truncated_pieces: list[tuple[int, Any]] = []

    def _tokens(words: int) -> int:
        if max_tokens_for is not None:
            return max_tokens_for(words)
        return int(words * 2) + 64

    def _final_tokens(words: int) -> int:
        if final_max_tokens_for is not None:
            return final_max_tokens_for(words)
        return _tokens(words)

    # Cada parcial se deja algo más largo que el resumen final: el reduce necesita material
    # con el que trabajar, y un parcial demasiado corto ya habría perdido lo que importa.
    #
    # `partial_max_words` existe porque hay reduces cuyo resultado es MUCHO más corto que su
    # material: un mensaje de commit son ~250 palabras como mucho, pero el parte de los archivos de
    # un trozo no cabe en eso y saldría cortado por `finish_reason=length`. Perder material en el map
    # es el mismo defecto que el truncado de la entrada, un nivel más adentro.
    partial_words = partial_max_words if partial_max_words is not None else max(80, max_words)
    custom_reduce = reduce_system
    if reduce_system is None:
        # `reduce_extra` (el enfoque de local_summarize) va sobre el reduce POR DEFECTO sin
        # convertirlo en uno propio: así la rama «un solo parcial» y el reagrupado no cambian.
        reduce_system = (
            _guard(
                "un ÚNICO resumen global en prosa clara, sin repetir ni enumerar los fragmentos",
                max_words,
            )
            + reduce_extra
        )
    if build_reduce is None:

        def build_reduce(joined: str) -> str:
            return (
                "Estos son resúmenes parciales y EN ORDEN de un mismo documento. "
                f"Redacta un único resumen global:\n\n{joined}"
            )

    # Cuando los parciales tampoco caben se reagrupan, y ese paso intermedio produce más
    # material para el reduce —no el resultado final—. Con un reduce propio hay que reagrupar
    # con el system del MAP: hacerlo con el del reduce emitiría mensajes de commit intermedios
    # que luego se resumirían entre sí. Sin reduce propio se mantiene el comportamiento de hoy.
    regroup_system = system if custom_reduce is not None else reduce_system

    def _map_system(piece) -> str:
        return system_for(piece) if system_for is not None else system

    def _map_user(piece) -> str:
        return user_for(piece) if user_for is not None else build_user(piece.strip())

    def _map_tokens(piece) -> int:
        words = words_for(piece) if words_for is not None else partial_words
        return tokens_for(piece, words) if tokens_for is not None else _tokens(words)

    def _split(piece) -> list:
        if split_for is not None:
            return split_for(piece)
        return _split_in_two(piece)

    def _map_piece(piece, depth: int = 0, floor_tokens: int = 0) -> list[str] | None:
        """Resume un trozo; si el backend dice que no cabe, lo parte y reintenta.

        El presupuesto en chars es una estimación de cuántos tokens ocupará el trozo, y con
        contenido denso se queda corta. En vez de calibrar la estimación a ojo —que no acota
        nada: un diff de un fichero base64 baja de 0,75 chars/token— se deja que responda el
        backend y se reintenta más pequeño. Dos niveles: un trozo que no cabe partido en cuatro
        no es un problema de presupuesto.

        #487: `floor_tokens` is the cap of the cut call this piece comes from. A cap that grows
        with the piece (`_explain_map_max_tokens`) halved with it, so both halves were asked for
        the same notes per character that had already not fitted and were cut again, down to the
        depth limit. Each part keeps at least its parent's cap: the parent's input plus that cap
        fitted the context, so a smaller part with the same cap fits too.
        """
        nonlocal failed, time_short
        max_tokens = max(_map_tokens(piece), floor_tokens)
        out = _one(_map_system(piece), _map_user(piece), max_tokens)
        if out is not None:
            if _last_cut():
                # #455: the OUTPUT was cut (`length`): split and retry like `_chat_chunked`,
                # instead of handing the reduce a partial that already lost material.
                parts = _split(piece) if depth < 2 and _can_split(piece) else []
                if len(parts) >= 2 and _retry_fits(len(parts)):
                    # #596: the parts and the reduce must fit the time budget; if not, the cut
                    # output stays (and is named), instead of passing the client's limit.
                    if _time_fits(len(parts) + 1):
                        _discard_last()
                        return _map_parts(parts, depth, max_tokens)
                    time_short = True
                truncated_pieces.append((cast(int, current.chunk), piece))
            split.done()
            # A tool that reads each piece's answer against the piece itself (extract, REQ-013).
            return [map_partial_for(piece, out) if map_partial_for is not None else out]
        if depth >= 2 or not _is_context_overflow(failed):
            return None
        parts = _split(piece)
        if len(parts) < 2:
            return None  # indivisible: el error se queda como está
        failed = None  # el desborde deja de ser terminal en cuanto hay con qué reintentar
        return _map_parts(parts, depth)

    def _map_parts(parts: list, depth: int, floor_tokens: int = 0) -> list[str] | None:
        # Only reached when a piece is split again (cut output or context overflow): #454.
        _inflight_phase(entry_id, "retry")
        split.split(len(parts))
        outputs: list[str] = []
        for part in parts:
            split.next_part()
            sub = _map_piece(part, depth + 1, floor_tokens)
            if sub is None:
                return None
            outputs.extend(sub)
        if depth == 0:
            # Issue #508: the split of this chunk is over; the rest is plain map again.
            _inflight_phase(entry_id, "map")
            split.end()
        return outputs

    # #497: the split retries of cut outputs (map and regroup) share one budget of backend calls
    # for the whole operation. Each retry multiplies the steps, and a model that fills any cap
    # it is given is cut again at every depth: 28 map calls for 4 chunks. Past the budget the cut
    # output is kept, and counted as truncated. The split of an input that overflows the context
    # is not counted against it: without that split the operation fails.
    retry_budget = MAP_REDUCE_RETRY_CALLS_PER_PIECE * len(pieces)

    # Two known limits of this budget, accepted: (1) it is checked when a split starts, so the
    # sibling parts still pending when it runs out make their own first call; the map of a piece
    # ends at most two calls past it (one sibling per depth). (2) `calls` counts every attempt,
    # so a step answered by the fallback model counts twice and leaves less room for retries.
    def _retry_fits(parts: int) -> bool:
        return calls + parts <= retry_budget

    def _can_split(piece) -> bool:
        # The guard of `_chat_chunked`: a piece this small is not cut by its size.
        text = piece if isinstance(piece, str) else getattr(piece, "text", None)
        return not isinstance(text, str) or len(text) > config.CHUNK_MIN_CHARS

    def _regroup(group: str, depth: int = 0) -> list[str] | None:
        """One regroup step; if its output is cut (`length`), the group is split and retried.

        #497: only while the split can still shrink the material. Every part is asked with the
        same cap, so a split returns up to `len(parts) × cut` characters: when that is not under
        half the group, the parts come back as long as the group they replace, the level stops
        shrinking and the next one regroups the same again (65 calls and 18 minutes for a 48 000
        character file). The cut output is kept instead, and counted as truncated.
        """
        nonlocal failed, widened_calls, truncated_calls, raw_chars, time_short
        cap = _final_tokens(partial_words)
        user = build_user(group.strip())
        out = _one(regroup_system, user, cap, "regroup")
        if out is None:
            return None
        if _last_cut() and depth < 2 and len(group) > config.CHUNK_MIN_CHARS:
            halves = _split_in_two(group)
            if (
                len(halves) >= 2
                and _regroup_split_shrinks(len(group), len(out), len(halves))
                and _retry_fits(len(halves))
                and (_time_fits(len(halves) + 1) or _note_time_short())
            ):
                _discard_last()
                outputs: list[str] = []
                for half in halves:
                    sub = _regroup(half, depth + 1)
                    if sub is None:
                        return None
                    outputs.extend(sub)
                return outputs
        wide_cap = _widened_cap(model, cap, len(regroup_system) + len(user))
        if (
            widen_cut_regroup
            and _last_cut()
            and wide_cap > cap
            and _regroup_widen_shrinks(len(group), len(out))
            and _retry_fits(1)
            and (_time_fits(2) or _note_time_short())
        ):
            # #598: a cut group that a split cannot halve was kept cut, and the answer built on
            # it denied what the lost notes said. One retry with a wider cap (twice, within what
            # the backend accepts), only while that still shrinks the group (#497's rule),
            # replaces it; cut again, it is kept as before.
            cut_step = steps[-1]
            wide = _one(regroup_system, user, wide_cap, "regroup")
            if wide is None:
                # The retry is optional: whatever made it fail (the wider cap did not fit the
                # context, a timeout, a 5xx), the cut output stays, as before.
                failed = None
                return [out]
            # The cut step is the one redone: it stops counting as truncated (#487's bookkeeping).
            cut_step["retried"] = True
            truncated_calls -= 1
            raw_chars -= cut_step["chars_out"]
            widened_calls += 1
            return [wide]
        return [out]

    def _note_time_short() -> bool:
        """#596: record that a retry was left out for time; always False (it is not made)."""
        nonlocal time_short
        time_short = True
        return False

    entry_id = _inflight_start(
        tool=tool, model=model, source=source, chars_in=len(content), chunks=len(pieces)
    )
    split = _ChunkParts(entry_id)
    # Turno por operación (REQ-003): map, reagrupados y reduce bajo el mismo turno.
    op = _OperationTurn(entry_id, model, tool, role_name=role, explicit=explicit)
    # The role's parameters, resolved once for every chunk and step (REQ-009, REQ-012).
    current = _CurrentModel(model, role, explicit, entry_id, op, role_params=role_params)
    try:
        summaries: list[str] = []
        for index, piece in enumerate(pieces, start=1):
            # #596: this chunk and the reduce must fit the time budget of the call.
            if index > 1 and not _time_fits(2):
                time_cut = index - 1
                break
            _inflight_progress(entry_id, index)
            current.chunk = index
            outs = _map_piece(piece)
            if outs is None:
                break
            summaries.extend(outs)

        # #473: the map partials in chunk order, before any regroup replaces them.
        map_partials = list(summaries)
        current.chunk = None
        text = ""
        if failed is None:
            # Con un solo parcial y sin reduce propio, ese parcial YA es el resultado. Con un
            # reduce propio no: el parcial está en el formato del map —para un commit, un parte
            # por archivo— y saltarse el reduce devolvería eso en vez de un mensaje. Pasa con un
            # `CHUNK_MIN_CHARS` alto, que es configurable.
            if reduce == "concat":
                # Los parciales ya están en el formato final (una sección tras otra): unirlos en
                # orden ES el resultado. Un reduce por el modelo los volvería a aplanar en prosa.
                text = "\n\n".join(s.strip() for s in summaries if s.strip())
                request = concat_retry(text, truncated_calls > 0) if concat_retry else None
                if request is not None and _time_fits(1):
                    retry_system, retry_user, retry_tokens, merge = request
                    _inflight_phase(entry_id, "retry")
                    out = _one(retry_system, retry_user, retry_tokens, "sections_retry")
                    if out is None:
                        failed = None  # #691: optional; the partials stay as they were
                    else:
                        text = merge(out)
            elif len(summaries) == 1 and custom_reduce is None:
                text = summaries[0]
            elif reduce_shortcut is not None and (shortcut := reduce_shortcut(summaries)):
                # Los parciales ya dan el resultado sin juicio (un solo trozo trae datos): sin
                # llamada extra.
                text = shortcut
            else:
                _inflight_phase(entry_id, "reduce")
                for _level in range(3):
                    joined = "\n\n".join(summaries)
                    prompt = build_reduce(joined)
                    # Se mide el prompt ARMADO, no los parciales pelados: lo que se envía puede
                    # llevar delante material fijo (el inventario del diff, p. ej.), y medir sin
                    # él desbordaría el contexto justo en la llamada que produce el resultado.
                    if len(prompt) <= budget:
                        out = _one(reduce_system, prompt, _final_tokens(max_words), "reduce")
                        text = out or ""
                        break
                    # Ni los parciales caben: se reducen por grupos y se repite.
                    groups = _chunk_text(joined, budget)
                    if not _time_fits(len(groups) + 1):
                        # #596: no time for a regroup level and the reduce: the reduce gets the
                        # notes that fit it, in order, and the answer says notes were left out.
                        room = max(0, budget - len(build_reduce("")))
                        head = joined[:room]
                        summaries = [head[: head.rfind("\n")] if "\n" in head else head]
                        time_short = True
                        continue
                    grouped: list[str] = []
                    for group in groups:
                        outs = _regroup(group)
                        if outs is None:
                            break
                        grouped.extend(outs)
                    if failed is not None:
                        break
                    summaries = grouped
                    # #497: a level that does not shrink the material would be followed by
                    # another one over the same: stop and return what there is, marked. Only
                    # when the notes still do not fit the reduce: a small shrink that makes them
                    # fit is a legitimate convergence, and the next turn of the loop reduces.
                    regrouped = "\n\n".join(summaries)
                    if (
                        len(build_reduce(regrouped)) > budget
                        and len(regrouped) > len(joined) * REGROUP_MIN_SHRINK
                    ):
                        text = regrouped
                        unreduced = True
                        break
                else:
                    # #497: three levels and still no room for the reduce: marked as well.
                    text = "\n\n".join(summaries)
                    unreduced = True
    except BaseException as exc:
        _note_failure(exc)  # issue #476: logged by the middleware, never silently lost
        raise
    finally:
        op.release_slot()
        _inflight_end(entry_id)

    ok = failed is None
    if failed is not None:  # `not ok`
        text, error, finish_reason = failed.text, failed.error, failed.finish_reason
        text += current.timeout_note(failed, len(pieces))  # issue #572: which piece ran out
        if _is_context_overflow(failed):
            # Aquí el reintento adaptativo ya partió el trozo y siguió sin caber. El error crudo
            # del backend no dice ni que el problema es el tamaño ni qué se puede tocar, así que
            # se antepone lo accionable y se conserva detrás la respuesta original.
            detail = failed.text.removeprefix(ERROR_PREFIX)
            text = ERROR_PREFIX + i18n.t(
                "mcp.error.context_overflow",
                model=model,
                chunk=config.CHUNK_MIN_CHARS,
                detail=detail,
            )
            error = "context_overflow"
    else:
        error, finish_reason = None, "stop"
        if postprocess is not None:
            text = postprocess(text, truncated_calls > 0)
        # Antes un parcial cortado por `length` se aceptaba en silencio y el evento decía `stop`:
        # el resumen perdía parte de un trozo sin que nadie lo supiera (revisión del plan, B6).
        if truncated_calls or unreduced or time_short:
            finish_reason = "length"
        if report is None:
            if truncated_calls:
                if widen_cut_regroup:
                    notice = i18n.t(
                        "mcp.warning.output_truncated_calls", truncated=truncated_calls, calls=calls
                    ) + _combine_cut_notice(steps, retried_calls, widened_calls)
                else:
                    notice = _truncated_calls_notice(truncated_calls, calls, retried_calls)
                notice += _truncated_pieces_notice(
                    _truncated_piece_entries(content, truncated_pieces)
                )
                text += f"\n\n{WARNING_MARKER}{notice}]"
            if unreduced:
                notice = i18n.t("mcp.warning.regroup_stopped", calls=calls)
                text += f"\n\n{WARNING_MARKER}{notice}]"
            if time_short:
                notice = i18n.t(
                    "mcp.warning.time_budget_retries", seconds=_machine(round(time_budget_s or 0))
                )
                text += f"\n\n{WARNING_MARKER}{notice}]"
            if time_cut is not None:
                notice = i18n.t(
                    "mcp.warning.time_budget",
                    seconds=_machine(round(time_budget_s or 0)),
                    read=time_cut,
                    total=len(pieces),
                    chars=_machine(_pieces_chars(pieces[:time_cut])),
                    total_chars=_machine(len(content)),
                )
                text += f"\n\n{WARNING_MARKER}{notice}]"
            text += _loop_notice(all_attempts)
            text += current.notice(len(pieces) > 1)

    _log_event(
        tool=tool,
        model=current.served if ok or current.affinity else model,
        source=source,
        chars_in=len(content),
        chars_out=len(text),
        chars_out_raw=raw_chars if ok else None,
        latency_ms=latency_ms,
        ok=ok,
        error=error,
        finish_reason=finish_reason,
        tokens_in=tokens_in,
        tokens_out=tokens_out,
        # El sentido de todo esto es que ya no se trunca; salvo #596: el tiempo dejó trozos sin leer.
        truncated_in=ok and time_cut is not None,
        truncated_out=ok and (truncated_calls > 0 or unreduced or time_short),
        raw_len=raw_len,
        path=path if source == "path" else None,
        chunks=calls,
        pieces=len(pieces),
        num_sections=num_sections,
        focus=focus,
        json_schema=current.json_schema if response_format is not None else None,
        attempts=all_attempts,
        steps=steps,
        **current.log_fields(failed),
    )
    if dump_dir:
        _dump_chunk_notes(dump_dir, tool, entry_id, steps, step_texts)
    if time_report is not None and ok and time_cut is not None:
        time_report.update(
            read=time_cut, pieces=len(pieces), chars=_pieces_chars(pieces[:time_cut])
        )
    if report is not None:
        report.update(
            truncated_calls=truncated_calls if ok else 0,
            # #487: the cut calls redone split, for the same notice as the text path.
            retried_calls=retried_calls if ok else 0,
            # #497: the regroup stopped before the reduce; the text is the joined notes.
            unreduced=ok and unreduced,
            # #455: which map pieces stayed cut (number and, when found, lines of `content`).
            truncated_pieces=_truncated_piece_entries(content, truncated_pieces) if ok else [],
            calls=calls,
            pieces=len(pieces),
            partials=map_partials if ok else [],
            # Las claves del contrato de `fallback` (REQ-010), sin el trozo interno.
            fallback=(
                {k: v for k, v in current.hop.items() if k != "chunk"}
                if current.hop is not None
                else None
            ),
        )
        return text
    if source == "path" and ok and config.FEEDBACK_ENABLED:
        event = cost.in_flight_row(tool=tool, source=source, path=path)
        text += _savings_feedback(len(content), "chars", event=event)
    if ok and calls > 1 and config.FEEDBACK_ENABLED:
        read = len(pieces) if time_cut is None else time_cut  # #596: the parts actually read
        text += "\n\n" + i18n.t("mcp.receipt.map_reduce", parts=read, calls=calls)
    return text


def _strip_fences(s: str) -> str:
    """Quita fences markdown (```json / ```python / ```) que a veces envuelven la salida."""
    s = s.strip()
    if s.startswith("```"):
        lines = s.splitlines()
        lines = lines[1:]  # descarta la línea de apertura del fence
        if lines and lines[-1].strip().startswith("```"):
            lines = lines[:-1]
        s = "\n".join(lines).strip()
    return s


def _extract_kinds(fields: list[str], by_path: bool) -> dict[str, extract_schema.Kind]:
    """#692: the kind of each requested field (`extract_schema.field_kind`), in request order."""
    return {
        name: extract_schema.field_kind(name, by_path)
        for name in dict.fromkeys(fields)
        if isinstance(name, str) and name != _EXTRACT_META_KEY
    }


def _json_schema_payload(
    fields: list[str],
    by_path: bool = False,
    singular: Iterable[str] = (),
    names: Mapping[str, list[str]] | None = None,
) -> dict:
    """response_format json_object+schema para local_extract (ver doc de llama-server).

    #692: each property has the type of its field's kind (`extract_schema`): a list never admits
    a boolean, and no kind admits a free nested object (gemma3-4b nested the value,
    `{"campo": {"valor": "x"}}` instead of `{"campo": "x"}`).
    """
    return extract_schema.payload(_extract_kinds(fields, by_path), singular=singular, names=names)


# Códigos de idioma que se traducen a un nombre legible en la orden de `local_commit_msg`. Un mapa
# corto a propósito: lo que no esté aquí se usa tal cual lo escribió quien configuró la variable
# (`LOCAL_DELEGATE_COMMIT_LANGUAGE=catalán` ya funciona sin tocar nada).
_LANGUAGE_NAMES: dict[str, str] = {
    "es": "español",
    "en": "inglés",
    "fr": "francés",
    "pt": "portugués",
    "de": "alemán",
    "it": "italiano",
}


#: El valor explícito de `LOCAL_DELEGATE_COMMIT_LANGUAGE` que conserva la regla de antes: el
#: idioma predominante de los textos del diff.
COMMIT_LANGUAGE_DIFF = "diff"

# Topes de `local_commit_msg` desde B2c: el cuerpo obligatorio no cabe en los de antes (256 tokens
# en la llamada única y 90 palabras en el paso final del troceado).
_COMMIT_BODY_BULLETS = "2 a 6"
COMMIT_MAX_TOKENS = 700
COMMIT_REDUCE_MAX_WORDS = 250
#: #596: seconds of the tool call a chunked `local_commit_msg` gives its map and reduce. A 125 KB
#: diff took 124 s (7 chunks in series plus the model load) and the client cancelled the tool at
#: 120 s; past this the map stops and the message is drafted from the chunks read and the whole
#: inventory, with a warning. A margin under the 120 s for the estimate's error.
COMMIT_TIME_BUDGET_S = 95.0


# --- Commit language from the repository's own history (#461) ---------------------------------
# A commit message follows the repo's convention, not the user's. The daemon's cwd is not the
# user's repo, so the only anchor is the diff's `path`: if that file lives inside a work tree, the
# subjects of its recent commits are read from the commits on HEAD (`git_history`, #548) or, when
# the object store cannot be read, from the reflog (`logs/HEAD`, plain text) — no `git`
# subprocess, so nothing in the repo's config or hooks can run. A diff dumped to a temp folder has
# no repo above it and keeps the rule of before.
_REFLOG_COMMIT = re.compile(r"^commit(?: \([^)]*\))?: (.+)$")
_CONVENTIONAL_PREFIX = re.compile(r"^\w+(?:\([^)]*\))?!?:\s*")
_ES_MARKERS = frozenset(
    [
        "de",
        "la",
        "el",
        "los",
        "las",
        "que",
        "para",
        "con",
        "por",
        "del",
        "una",
        "un",
        "al",
        "sin",
        "se",
        "y",
        "o",
        "lo",
        "su",
        "ya",
        "cuando",
        "añade",
        "agrega",
        "quita",
        "arregla",
        "corrige",
        "usa",
        "evita",
        "mueve",
        "actualiza",
    ]
)
_EN_MARKERS = frozenset(
    [
        "the",
        "to",
        "for",
        "and",
        "of",
        "in",
        "with",
        "from",
        "on",
        "by",
        "when",
        "is",
        "are",
        "add",
        "adds",
        "fix",
        "fixes",
        "remove",
        "removes",
        "update",
        "updates",
        "use",
        "uses",
        "avoid",
        "move",
        "moves",
        "bump",
        "drop",
        "handle",
    ]
)
_REPO_LANGUAGE_MIN_VOTES = 5
_REPO_LANGUAGE_MIN_SHARE = 0.7
_REFLOG_TAIL_BYTES = 65_536


def _is_network_path(text: str) -> bool:
    """A UNC path (`\\\\server\\share`, `//server/share`), checked as text before any `resolve()`.

    The paths in `.git` files and in `commondir` are disk input: following one to a network share
    would make the server open a remote location (and, on Windows, send credentials to it).
    """
    return text.startswith(("\\\\", "//"))


def _is_git_dir(folder: Path) -> bool:
    """`folder` is itself a git dir: a repo's `.git`, a submodule's or a linked worktree's."""
    try:
        return (folder / "HEAD").is_file() and (
            (folder / "objects").is_dir() or (folder / "commondir").is_file()
        )
    except OSError:
        return False


def _git_dir_above(start: Path) -> Path | None:
    """The git dir of the work tree that contains `start`, following a worktree's `.git` file.

    A diff file saved inside a git dir (the `/local-commit` command of the mod does that) gets
    that git dir itself, so a submodule or a linked worktree reads its own HEAD (and reflog).
    """
    if _is_git_dir(start):
        return start
    for folder in (start, *start.parents):
        dot_git = folder / ".git"
        try:
            if dot_git.is_dir():
                return dot_git
            if dot_git.is_file():
                text = dot_git.read_text(encoding="utf-8", errors="replace").strip()
                if text.startswith("gitdir:"):
                    raw = text[len("gitdir:") :].strip()
                    if _is_network_path(raw):
                        return None
                    target = Path(raw)
                    target = target if target.is_absolute() else folder / target
                    return target if target.is_dir() else None
                return None
        except OSError:
            return None
    return None


def _recent_commit_subjects(git_dir: Path, limit: int = 20) -> list[str]:
    """The subjects of the last `limit` commits made in this clone, newest last."""
    reflog = git_dir / "logs" / "HEAD"
    try:
        with reflog.open("rb") as handle:
            handle.seek(0, os.SEEK_END)
            size = handle.tell()
            handle.seek(max(0, size - _REFLOG_TAIL_BYTES))
            tail = handle.read().decode("utf-8", errors="replace")
    except OSError:
        return []
    subjects = []
    for line in tail.splitlines():
        _, _, message = line.partition("\t")
        if match := _REFLOG_COMMIT.match(message):
            subjects.append(match.group(1).strip())
    return subjects[-limit:]


def _language_votes(subjects: Sequence[str]) -> dict[str, int]:
    """How many subjects vote Spanish and how many English (see `_guess_language`)."""
    votes = {"es": 0, "en": 0}
    for subject in subjects:
        text = _CONVENTIONAL_PREFIX.sub("", subject).lower()
        words = re.findall(r"[a-záéíóúüñ]+", text)
        es = sum(w in _ES_MARKERS for w in words) + len(re.findall(r"[áéíóúñ¿¡]", text))
        en = sum(w in _EN_MARKERS for w in words)
        if es != en:
            votes["es" if es > en else "en"] += 1
    return votes


def _common_git_dir(git_dir: Path) -> Path | None:
    """The shared git dir of a linked worktree's git dir, or `None` (#548).

    A linked worktree's git dir is `<common>/worktrees/<name>` and holds a `commondir` file with
    the path to `<common>`, relative or absolute. That file is disk input: it is read with a size
    cap, must be one plain line, and is followed only when it resolves to exactly the folder two
    levels above `git_dir` (the layout git itself creates) and that folder holds a `HEAD`.
    """
    try:
        with (git_dir / "commondir").open("rb") as handle:
            raw = handle.read(4096).decode("utf-8", errors="strict").strip()
        if not raw or "\n" in raw or "\x00" in raw or _is_network_path(raw):
            return None
        target = Path(raw)
        target = (target if target.is_absolute() else git_dir / target).resolve()
        here = git_dir.resolve()
        if here.parent.name != "worktrees" or target != here.parent.parent:
            return None
        return target if (target / "HEAD").is_file() else None
    except (OSError, RuntimeError, ValueError):
        return None


def _guess_language(subjects: Sequence[str]) -> str | None:
    """`"es"` or `"en"` when the subjects clearly agree; `None` when they are few or mixed.

    Each subject votes by counting marker words (the Conventional prefix aside); an accented
    letter counts as Spanish. Ties and subjects without markers do not vote.
    """
    votes = _language_votes(subjects)
    total = votes["es"] + votes["en"]
    if total < _REPO_LANGUAGE_MIN_VOTES:
        return None
    winner = max(votes, key=lambda k: votes[k])
    return winner if votes[winner] / total >= _REPO_LANGUAGE_MIN_SHARE else None


#: Where the language of `local_commit_msg` came from (#546). The last four are the product
#: language reached by default: with a `path` and no repo above it, with a repo whose readable
#: history has too few commits to tell (a new repo, a shallow clone), with a repo whose commits are split
#: between languages, or with an inline diff (no `path`, so no repo to look at).
COMMIT_LANGUAGE_FROM_VARIABLE = "variable"
COMMIT_LANGUAGE_FROM_DIFF = "diff"
COMMIT_LANGUAGE_FROM_REPO = "repo"
COMMIT_LANGUAGE_FROM_NO_REPO = "no_repo"
COMMIT_LANGUAGE_FROM_SHORT_HISTORY = "short_history"
COMMIT_LANGUAGE_FROM_MIXED_REPO = "mixed_repo"
COMMIT_LANGUAGE_FROM_INLINE = "inline"


def _repo_commit_language(path: str | None) -> str | None:
    """The language of the recent commits of the repo that holds the diff file, if clear."""
    return _repo_commit_language_lookup(path)[0]


def _repo_commit_language_lookup(path: str | None) -> tuple[str | None, str]:
    """`(language, source)`: the repo's commit language, if clear, and why or why not.

    #546: the source tells «no repo above the diff file» (`no_repo`) from «a history with too few
    commits» (`short_history`) and «commits split between languages» (`mixed_repo`), so the tool
    can say truthfully why it fell back to the product language.
    """
    if not path:
        return None, COMMIT_LANGUAGE_FROM_INLINE
    try:
        start = Path(path).expanduser().resolve().parent
    except (OSError, RuntimeError, ValueError):
        return None, COMMIT_LANGUAGE_FROM_NO_REPO
    git_dir = _git_dir_above(start)
    if git_dir is None:
        return None, COMMIT_LANGUAGE_FROM_NO_REPO
    common = _common_git_dir(git_dir)
    # #548 (reopened): the reflog records what was typed in one clone, not the repo's history. A
    # checkout that gets `main` through `git pull` has `pull: Fast-forward` lines with no subject
    # and a few old `commit:` lines, so it voted «mixed» on an English repo. The subjects of the
    # commits on HEAD, read from the object store without running `git`, come first. When they
    # give too few votes (the store could not be read, or was read only in part: a shallow clone,
    # alternates, a damaged object), the reflog fills the rest, as before.
    history = git_history.head_commit_subjects(git_dir, common)
    subjects = history
    if sum(_language_votes(history).values()) < _REPO_LANGUAGE_MIN_VOTES:
        reflog = _recent_commit_subjects(git_dir)
        # #548: a freshly made linked worktree has only `reset:`/`checkout:` lines in its own
        # reflog; the history lives in the shared git dir's. It is read only when the worktree's
        # own reflog does not give enough votes, and its subjects go before the worktree's.
        if common is not None and sum(_language_votes(reflog).values()) < _REPO_LANGUAGE_MIN_VOTES:
            reflog = (_recent_commit_subjects(common) + reflog)[-20:]
        # A commit read from the history is often also a `commit:` line of the reflog: it votes once.
        seen = set(history)
        extra = [s for s in reflog if s not in seen]
        subjects = extra[len(history) - 20 :] + history if len(history) < 20 else history
    language = _guess_language(subjects)
    if language:
        return language, COMMIT_LANGUAGE_FROM_REPO
    if sum(_language_votes(subjects).values()) < _REPO_LANGUAGE_MIN_VOTES:
        return None, COMMIT_LANGUAGE_FROM_SHORT_HISTORY
    return None, COMMIT_LANGUAGE_FROM_MIXED_REPO


def _commit_language_choice(path: str | None = None) -> tuple[str, str]:
    """`(code, source)`: the commit language (or `diff`) and where it came from (#546).

    Same precedence as `_commit_language_instruction`, which is built on it: the variable, then
    the repo that holds `path`, then the product language.
    """
    code = config.commit_language()
    if code.lower() == COMMIT_LANGUAGE_DIFF:
        return code, COMMIT_LANGUAGE_FROM_DIFF
    if code:
        return code, COMMIT_LANGUAGE_FROM_VARIABLE
    repo_code, source = _repo_commit_language_lookup(path)
    if repo_code:
        return repo_code, source
    return i18n.lang(), source


def _commit_language_notice(path: str | None) -> str:
    """#546: a visible warning when a `path` was given but its repo did not set the language.

    The diff is usually dumped to a temp folder outside the repo, and the message then came out in
    the product language with no sign of why. The warning goes after the message, in the same
    `[local-delegate warning: …]` block as the other warnings, so it is not mistaken for part of
    the message. Inline diffs get none: without a `path` there is never a repo to look at, and the
    docstring says so.
    """
    code, source = _commit_language_choice(path)
    if source == COMMIT_LANGUAGE_FROM_NO_REPO:
        key = "mcp.warning.commit_language_no_repo"
    elif source == COMMIT_LANGUAGE_FROM_SHORT_HISTORY:
        key = "mcp.warning.commit_language_short_history"
    elif source == COMMIT_LANGUAGE_FROM_MIXED_REPO:
        key = "mcp.warning.commit_language_mixed_repo"
    else:
        return ""
    notice = i18n.t(key, language=code, variable="LOCAL_DELEGATE_COMMIT_LANGUAGE")
    return f"{WARNING_MARKER}{notice}]"


def _with_commit_language_notice(message: str, path: str | None) -> str:
    """`message` with the language warning, if any, after the content and before the receipts.

    Same place as the other warnings (`_before_receipt_lines`): the receipts `(leído server-side:
    …)` and `(alcance: …)` stay last, and the turn wait notice (#537) lands next to this one.
    """
    notice = _commit_language_notice(path)
    return _before_receipt_lines(message, notice) if notice else message


def _commit_language_instruction(path: str | None = None) -> str:
    """La orden de idioma del prompt de sistema de `local_commit_msg` (REQ-044, REQ-028).

    Medido en la tanda de afinidad (2026-10-07): con el prompt de antes, que no pedía idioma, el
    26B escribió 17 de 30 mensajes en inglés y Qwen3.6 6 de 30, sobre un repo documentado en
    español. Precedencia (enmienda del 2026-10-14, decisión del usuario): la variable
    `LOCAL_DELEGATE_COMMIT_LANGUAGE` si está puesta; si no, el idioma vigente del producto. La regla
    de antes, «el idioma predominante del diff», queda solo como el valor explícito `diff`: en repos
    bilingües el modelo elegía uno u otro. `LOCAL_DELEGATE_OUTPUT_LANGUAGE` no entra aquí.
    #461: between the variable and the product language goes the language of the recent commits
    of the repo that holds `path`, when its history says it clearly (`_repo_commit_language`).
    """
    code, source = _commit_language_choice(path)
    if source == COMMIT_LANGUAGE_FROM_DIFF:
        return (
            "Escribe el mensaje de commit entero (primera línea y cuerpo) en el idioma "
            "predominante de los textos del diff (comentarios, documentación y mensajes)."
        )
    name = _language_name(code)
    return f"Escribe el mensaje de commit entero (primera línea y cuerpo) en {name}."


def _language_name(code: str) -> str:
    """Un código de idioma con su nombre legible para el prompt; lo que no se conoce, tal cual.

    `es-CU` y `es_ES` se reconocen por su primera parte.
    """
    first_part = code.lower().replace("_", "-").split("-")[0]
    return _LANGUAGE_NAMES.get(first_part, code)


def _response_language_clause() -> str:
    """La orden de idioma de las 4 tools de texto libre (REQ-028), que va DETRÁS de `_guard`.

    Sale de `i18n.response_language()`, la única regla (variable de salida → idioma vigente), y se
    lee en cada llamada. Los prompts no se traducen: solo se añade esta orden.
    """
    name = _language_name(i18n.response_language().value)
    return f" Responde en {name}, aunque el contenido esté en otro idioma."


def _written_language_clause() -> str:
    """The hardened language order of `local_summarize` and `local_lint_summary` (REQ-028, B2d).

    Same place and same rule as `_response_language_clause`, which explain_code and describe_image
    keep (10/10 in the live sample). Here the plain order gave 34/40 over the four tools, with
    summarize 8/10 and lint_summary 6/10, and none of the failures was in the opposite language:
    they were mixed. The model translated the frame and kept fragments of the input as they were
    ("Múltiples `if` statements", "Restoration successful."), writing noun phrases instead of
    sentences. So the order now says what is written in the requested language (every
    sentence, also the description of each error or rule, in full sentences and not copied from
    the input) and the only things that stay verbatim (requested headings, paths, code,
    identifiers and rule or error codes).

    B2d-2: the order also names the bold labels, as `_lint_language_clause` does since B2d-fix. In
    set 3 the model copied the document's subheadings as `**…**` labels in the other language (5
    in batch 1 and 4 in batch 2): the order listed "the headings asked for verbatim" as what stays
    as it is, and the model took the labels of the subsections for them. Only the `## ` lines of
    the list are asked for verbatim; the labels are text to write in the requested language.
    """
    name = _language_name(i18n.response_language().value)
    return _written_language_head(name) + (
        f" También van en {name} las etiquetas en negrita, también las que nombran una "
        "subsección: tradúcelas aunque en el contenido aparezcan en otro idioma. Solo se quedan "
        "tal cual los títulos de las líneas '## ' que se piden literales, las rutas, el código, "
        "los identificadores y los códigos de regla o de error."
    )


def _written_language_head(name: str) -> str:
    """What both hardened orders share: every sentence is written in `name`, not copied."""
    return (
        f" Escribe toda la respuesta en {name}, aunque el contenido esté en otro idioma: redacta "
        f"en {name} cada frase, también la descripción de cada error o regla, con frases "
        "completas y sin copiar frases del contenido."
    )


def _lint_language_clause() -> str:
    """The language order of `local_lint_summary`: the hardened one, plus its labels (B2d-fix).

    In the live probe X (`evidence/B2d-fix/live-probe-X.json`) the model wrote its sentences in
    English but copied 5-8 bold labels and check names of the Spanish `doctor` report as they were
    ("Cadenas de respaldo", "Coste y relleno", "Servicios"), which the plain hardened order allowed:
    it said nothing about labels, and it listed "the headings asked for verbatim", which a lint
    summary does not have and the model could take for its labels. So here the labels, section
    names and check names are named explicitly as text to write in the requested language, and
    the verbatim list is only paths, code, identifiers and rule or error codes. `local_summarize`
    keeps `_written_language_clause`: its `##` headings must stay verbatim.
    """
    name = _language_name(i18n.response_language().value)
    return _written_language_head(name) + (
        f" También van en {name} las etiquetas en negrita, los nombres de sección y los nombres "
        "de cada chequeo o prueba: tradúcelos aunque en el contenido aparezcan en otro idioma. "
        "Solo se quedan tal cual las rutas, el código, los identificadores y los códigos de regla "
        "o de error."
    )


def _guard(output_format: str, max_words: int | None = None) -> str:
    limit = f" Máximo {max_words} palabras." if max_words else ""
    return (
        "Responde directo desde el input. NO uses herramientas, NO busques en internet. "
        f"Output EXACTO: {output_format}.{limit} Nada fuera del formato."
    )


#: #455: chars of code per output token allowed in a map step of the chunked `local_explain_code`.
#: With the shared `2·350+64 = 764` tokens, 15 of 15 chunked runs (October log) cut some map note,
#: at ~3 100-3 200 characters (~4.2 per token) for chunks of ~12 000: the notes needed more than
#: 27 % of the chunk. `len // 8` gives 1 500 tokens (~6 300 characters, half the chunk, twice the
#: observed need) for 12 000 and 2 000 at the 16 000 of the `code` budget, under
#: `CHUNK_MAX_TOKENS` (2 048); that chunk (~5 300 tokens at 3 chars/token) plus 2 000 asks the
#: model about as much as the single call already does (20 000 characters plus 700 tokens). The reduce prompt is still
#: measured against `budget`, and longer notes regroup instead of overflowing.
EXPLAIN_MAP_CHARS_PER_TOKEN = 8


def _explain_map_max_tokens(piece: str, words: int) -> int:
    """The cap of each map step of the chunked `local_explain_code`; never below the shared one."""
    shared = int(words * 2) + 64
    return max(shared, min(len(piece) // EXPLAIN_MAP_CHARS_PER_TOKEN, config.CHUNK_MAX_TOKENS))


# Output caps of `local_lint_summary` (B2d-2). Before: `2·w+96` in the single call (496 tokens for
# the default 200 words) and the shared `2·w+64` of the chunking. With the hardened language order
# (71846c1) `gemma4-26b-a4b` went from 3 of 22 truncated lint answers to 3 of 4, all stopped at
# exactly 496: a lint summary carries paths, codes and counts, which cost more tokens per word
# than prose. PROVISIONAL values, to be confirmed by the live measurement of
# `evidence/B2d-2/live-plan.md` (0 truncated gemma4 lint answers on the sample).
LINT_TOKENS_PER_WORD = 3
LINT_TOKENS_BASE = 128
LINT_CHUNK_TOKENS_BASE = 96


def _lint_max_tokens(words: int) -> int:
    """The cap of the single `local_lint_summary` call for `words` words."""
    return int(words * LINT_TOKENS_PER_WORD) + LINT_TOKENS_BASE


#: B2f (rule (2) of the user, 2026-10-18): the single call of the `long` role doubles its cap.
#: With the inventory in front of the log, `gemma4-26b-a4b` names every rule code with its
#: description, and the ruff logs with the most codes ended in `length` at 728 tokens in 3 of 3
#: repetitions (`evidence/B2f/live.md`). The `mechanical` role keeps `_lint_max_tokens`.
LINT_LONG_SINGLE_TOKENS_FACTOR = 2


def _lint_single_max_tokens(words: int, role: str) -> int:
    """The cap of the single `local_lint_summary` call: twice as much with the `long` role."""
    factor = LINT_LONG_SINGLE_TOKENS_FACTOR if role == "long" else 1
    return factor * _lint_max_tokens(words)


def _lint_chunk_max_tokens(words: int) -> int:
    """The base cap of the steps of the chunked `local_lint_summary` (map and final steps)."""
    return int(words * LINT_TOKENS_PER_WORD) + LINT_CHUNK_TOKENS_BASE


#: Wave lint-large-logs (limit step, 2026-10-19): the map of the chunked lint doubles its cap
#: (1 392 tokens for 200 words). Even with the terse format (one line per listed file, only its
#: codes) the map steps of a ruff log of 180 k characters reach ~3 000 characters, ten files with
#: dozens of codes each, and 696 tokens cut them (`evidence/lint-large-logs/plan.md`, iteration 2).
LINT_MAP_TOKENS_FACTOR = 2


def _lint_map_max_tokens(words: int) -> int:
    """The cap of each map step of the chunked `local_lint_summary`."""
    return LINT_MAP_TOKENS_FACTOR * _lint_chunk_max_tokens(words)


# B2e (user decision of 2026-10-18): the cap of the FINAL steps of the chunked lint (reduce and
# regroup) is three times the map cap: 2 088 tokens for the default 200 words, against 696
# before. With 696 the final step of the logs of 6 and 8 chunks (L1-L3) ended in `length` in the
# 18 calls of the branch, at 2 023-2 850 characters (~4 per token): the lint format asks for one
# entry per file, and those logs name 40-109 files, so ~60-70 characters per entry needs
# ~1 800-2 050 tokens for the longest. The single call keeps its caps (`_lint_max_tokens`), and
# the map keeps `_lint_chunk_max_tokens`. With the reduce prompt within `_map_budget` (38 400
# characters for `long`), prompt plus output stays under the 38 400 tokens of `gemma4-26b-a4b`.
# Wave lint-large-logs (limit step, 2026-10-19): four times, 2 784 tokens. With the entries bounded
# to the 10 most named files, the final step of a ruff log with 91 codes still ended in `length`
# at ~6 000 characters (~3 per token) in 2 of 3, its section of totals naming every code.
LINT_FINAL_TOKENS_FACTOR = 4


def _lint_final_max_tokens(words: int) -> int:
    """The cap of the steps that combine partials (reduce and regroup) of the chunked lint."""
    return LINT_FINAL_TOKENS_FACTOR * _lint_chunk_max_tokens(words)


def _lint_count_clause() -> str:
    """The count rule of `local_lint_summary` (B2d-3), in the single call and in the reduce.

    The format asked for "the count per error type/rule" with no condition, and when the log had
    no figures the model made them up: in the live measurement of B2d-2 `fidelity_total` went from
    9 to 12 over the 10 logs of set 3, with per-item counts in parentheses ("Claude Code Client
    (3)") that the log does not carry. A count now comes only from the log: the one it writes (a
    total line or a written count) or the one obtained by counting lines it repeats; otherwise no
    number at all.

    Step 1b (2026-10-17): a total line of the log ("Found 10 errors.", "57 passed") is copied as
    it is. In the live measurement of step 1 the answers of `ruff` lost theirs ("Found 10
    errors.", "Found 7 errors."; `evidence/B2d-3/live.md`). The examples carry no figures, so
    that the model has none to copy from the prompt; with no total line, no total.

    B2d-4 (second round, 2026-10-17): no sentence of its own for the compacted block. The marker
    of `compact_repeated_lines` writes both figures ("y N más", "M en total"), so it is a count the
    content writes, which this rule already covers. With a sentence of its own, in the first round
    the model of A12 counted the lines it saw instead of copying N (`evidence/B2d-4/live.md`).
    """
    return (
        " La cantidad sale solo del contenido: la que el contenido escribe (una línea de total o "
        "un recuento) o la que cuentas tú con las líneas que el contenido repite. Si el contenido "
        "no la da y no se puede contar, no pongas ningún número: nada de recuentos entre "
        "paréntesis. Si el contenido trae una línea de total (la que dice cuántos errores, "
        "avisos o tests hay, como «Found … errors.» o «… passed»), cópiala tal cual, con sus "
        "cifras; si no la trae, no inventes ninguna."
    )


# B2d-4: lines with the same problem are compacted BEFORE the model sees them. With the count rule
# of B2d-3 (step 1b) the 89-line `corpus affinity --check` log (B35) was cut by `max_tokens` in
# the 3 repetitions: the model named one by one the 80-odd `commit-…` items with the same message,
# and the step 1c rule ("one line that names them together") named them all in one line and was
# cut too. A prompt rule depends on the model obeying it; here the program does it and counts N
# itself, so the model cannot list what it does not see nor make up how many there are.
#: A group of lines this large (equal but for one token) is compacted.
LINT_REPEAT_MIN = 10
#: How many lines of a compacted group reach the model, in their place in the log.
LINT_REPEAT_KEEP = 3
#: Members of a group further apart than this many lines start another group.
LINT_REPEAT_GAP = 3
#: A token with a path or a file location: a line that has one never groups (a lint log with the
#: same rule in many files, or many times in one file, keeps every diagnostic).
_LOCATION_TOKEN = re.compile(r"[/\\]|\.[A-Za-z]{1,5}(?::\d+)*:?$|:\d+")
#: A token that is only a figure: never the one that changes either (figures are what the count
#: rule and the control of the live measurement protect).
_FIGURE_TOKEN = re.compile(r"[\d.,:;%()<>=+~-]+")


def _repeat_keys(tokens: list[str]) -> list[tuple[str, ...]]:
    """The templates of a line: the line with ONE token masked, for each token that may change."""
    if any(_LOCATION_TOKEN.search(token) for token in tokens):
        return []  # a diagnostic tied to a place in a file is never compacted
    keys = []
    for i, token in enumerate(tokens):
        if _FIGURE_TOKEN.fullmatch(token):
            continue
        keys.append((str(i), *tokens[:i], "\0", *tokens[i + 1 :]))
    return keys


def compact_repeated_lines(text: str) -> tuple[str, list[int]]:
    """Compact the groups of lines that are equal but for one token (`local_lint_summary`, B2d-4).

    A dense block (members at most `LINT_REPEAT_GAP` lines apart) of `LINT_REPEAT_MIN` lines or
    more keeps its first `LINT_REPEAT_KEEP` lines where they are, and after the last of them a
    line says how many more there are and how many in all, counted here. Lines with
    fewer than three tokens never group (a list of bare hashes is not "the same problem"), nor a
    line with a path or a file location, and a bare figure is never the token that changes. Returns the text and the sizes
    of the compacted groups (for the tests and the fidelity counter).
    """
    lines = text.splitlines()
    split = [line.split() for line in lines]
    keys = [_repeat_keys(tokens) if len(tokens) >= 3 else [] for tokens in split]
    counts: dict[tuple[str, ...], int] = {}
    for line_keys in keys:
        for key in set(line_keys):
            counts[key] = counts.get(key, 0) + 1
    # Each line goes to its largest template (ties: the first token that may change).
    chosen = [max(k, key=lambda key: counts[key]) if k else None for k in keys]
    positions: dict[tuple[str, ...], list[int]] = {}
    for index, key in enumerate(chosen):
        if key is not None:
            positions.setdefault(key, []).append(index)
    # A group is a dense block (B35: two templates interleaved line by line), not lines that come
    # back far apart: the same hint repeated under each diagnostic of a Biome log stays as it is.
    blocks: list[list[int]] = []
    for members in positions.values():
        block = [members[0]]
        for index in members[1:]:
            if index - block[-1] > LINT_REPEAT_GAP:
                blocks.append(block)
                block = []
            block.append(index)
        blocks.append(block)
    blocks = [block for block in blocks if len(block) >= LINT_REPEAT_MIN]
    if not blocks:
        return text, []
    dropped = {index for block in blocks for index in block[LINT_REPEAT_KEEP:]}
    # The marker gives both figures, counted here: how many more and how many in all. With only N
    # (first round of B2d-4) the model of A12 counted the lines it saw ("6 instances") instead.
    markers = {block[LINT_REPEAT_KEEP - 1]: len(block) for block in blocks}
    out: list[str] = []
    for index, line in enumerate(lines):
        if index in dropped:
            continue
        out.append(line)
        if index in markers:
            indent = line[: len(line) - len(line.lstrip())]
            size = markers[index]
            more = size - LINT_REPEAT_KEEP
            out.append(f"{indent}… y {more} líneas más como las anteriores ({size} en total)")
    tail = "\n" if text.endswith("\n") else ""
    return "\n".join(out) + tail, sorted(len(block) for block in blocks)


def _lint_inventory_line(header: str, items: list[str], max_chars: int) -> str:
    """Una línea del inventario del lint troceado, recortada SIN cifras («y otros»)."""
    if not items:
        return ""
    shown: list[str] = []
    used = len(header) + len(" y otros")
    for item in items:
        if used + len(item) + 2 > max_chars:
            break
        shown.append(item)
        used += len(item) + 2
    if not shown:
        return ""
    tail = " y otros" if len(shown) < len(items) else ""
    return f"{header} {', '.join(shown)}{tail}"


def _lint_inventory(
    log: str, max_chars: int, with_counts: bool = False, with_files: bool = True
) -> str:
    """B2e: los ficheros y códigos de regla del log, calculados por programa, sin recuentos.

    En el lint troceado el reduce solo veía los parciales, y en vivo (B2d-2, tanda C) devolvió dos
    párrafos de prosa sin un código ni un fichero. Las expresiones son las del contador de
    fidelidad (`lint_patterns`); los más nombrados van primero y no se dice cuántos: una cifra que
    el log no escribe es justo lo que la regla de la cantidad prohíbe.

    Wave lint-counts (2026-10-18): with `with_counts` each code carries how many times the whole
    log names it (`lint_patterns.code_counts`), counted here. Only the single call of the `long`
    role asks for it, where the model sees the whole log: in the live pass of 0.36.0 the Spanish
    summary of a ruff log of 14 k characters got 2 of 15 figures wrong (D101 6 instead of 5, D400
    4 instead of 3) by counting them itself (`evidence/lint-counts/live.md`). The chunked reduce
    keeps the inventory without figures.

    Issue #641: without `with_files` there is no line of files. On a pytest log with failures the
    model gets those as facts (`_lint_failure_facts`); the list of every file the log names put a
    file cited in an assertion message first and invited one entry per clean file.
    """
    half = max_chars // 2
    files = (
        _lint_inventory_line(
            "Ficheros que nombra el log (los más nombrados primero):",
            lint_patterns.reported_files(log),
            half,
        )
        if with_files
        else ""
    )
    if with_counts:
        header = (
            "Códigos de regla o error que nombra el log, con las veces que aparece cada uno en "
            "todo el log (contadas por el programa; los más frecuentes primero):"
        )
        items = [f"{code}: {count}" for code, count in lint_patterns.code_counts(log)]
    else:
        header = "Códigos de regla o error que nombra el log (los más frecuentes primero):"
        items = lint_patterns.codes_by_frequency(log)
    codes = _lint_inventory_line(header, items, max_chars - len(files) - 1)
    return "\n".join(line for line in (files, codes) if line)


def _lint_not_mentioned(
    answer: str, log: str, failures: list[lint_patterns.PytestFailure] | None = None
) -> str:
    """B2e fallback: what of the inventory the summary does not name, added by the program.

    One line and no figures, so that the reader knows which files and rules of the log were left
    out. B2e put it in the chunked lint; B2f also in the single call of the `long` role. Issue
    #641: on a pytest log with `failures`, only their files count, not the clean ones.
    """
    files = _lint_failing_files(failures) if failures else None
    missing = lint_patterns.not_mentioned(answer, log, files=files)
    if not missing:
        return answer
    line = i18n.t("mcp.lint.not_mentioned", items=", ".join(missing))
    return f"{answer.rstrip()}\n\n{line}"


def _lint_invented(answer: str, log: str) -> str:
    """Issue #525: a visible warning when the summary names files the log does not carry.

    The reverse of `_lint_not_mentioned`, in every call of the tool (both roles, single and
    chunked): with an input it had nothing to take from, the `mechanical` model wrote errors in
    `src/main.js` and `tests/main.test.js`, and the answer carried no sign of it.
    """
    invented = lint_patterns.invented_files(answer, log)
    if not invented:
        return answer
    warning = i18n.t("mcp.warning.lint_invented_files", files=", ".join(invented))
    return f"{answer.rstrip()}\n\n{WARNING_MARKER}{warning}]"


def _lint_check_clean(
    answer: str, log: str, failures: list[lint_patterns.PytestFailure] | None = None
) -> str:
    """Issue #688: a visible warning when the summary gives an entry to a clean pytest file.

    The program knows which files pytest names only in progress lines without failures
    (`lint_patterns.clean_files`); the inventory left them out and the small model, live, still
    gave each one an entry it read from the log. With `failures` the check of #641 already flags
    an entry for a file without failures, so this one stays quiet. A matching answer, and any log
    that is not pytest, come back as they were.
    """
    if failures:
        return answer
    clean = lint_patterns.clean_file_entries(answer, log)
    if not clean:
        return answer
    reported = lint_patterns.reported_files(log)
    warning = i18n.t("mcp.warning.lint_clean_entries", files=_lint_capped(clean))
    if reported:
        warning += i18n.t("mcp.warning.lint_clean_entries_reported", files=_lint_capped(reported))
    return f"{answer.rstrip()}\n\n{WARNING_MARKER}{warning}]"


#: Issue #641: how many failures the facts of the prompt name one by one (the rest are counted).
LINT_FACT_FAILURES = 10
#: Issue #641: how many items each list of the mismatch warning names (the rest are counted).
LINT_WARNING_ITEMS = 5


def _lint_failing_files(failures: list[lint_patterns.PytestFailure]) -> list[str]:
    """The files with failures, each once, in the order of the failures."""
    return list(dict.fromkeys(failure.file for failure in failures))


def _lint_failure_item(failure: lint_patterns.PytestFailure) -> str:
    return f"{failure.node} ({failure.location})" if failure.location else failure.node


def _lint_failure_facts(failures: list[lint_patterns.PytestFailure]) -> str:
    """Issue #641: the failures of a pytest log, read by the program, as facts for the model.

    In place of the list of every file the log names: with that list the model of the issue gave
    a failure to the file cited in the assertion message (named more than the failing one) and an
    entry to each of the 22 clean files until `max_tokens` cut it. Not alone: the answer is then
    checked against the same failures (`_lint_check_failures`), since a prompt rule that passed
    tests and review failed live before (#621, reverted in #624).
    """
    lines = [f"- {_lint_failure_item(f)}" for f in failures[:LINT_FACT_FAILURES]]
    if len(failures) > LINT_FACT_FAILURES:
        lines.append(f"- y {len(failures) - LINT_FACT_FAILURES} fallos más")
    return (
        "Fallos reales del log, leídos por el programa en el resumen de pytest "
        f"({len(failures)} en total; «nodo (fichero:línea)»):\n"
        + "\n".join(lines)
        + "\nSon los únicos tests que fallan. Da una entrada solo a sus ficheros, con el número "
        "de fallos de esta lista. Un fichero que sale dentro del mensaje de un fallo es contexto "
        "de ese fallo, no es un fallo propio. Los ficheros sin fallos no se listan."
    )


def _lint_capped(items: list[str]) -> str:
    """The first `LINT_WARNING_ITEMS` items, and how many more there are."""
    shown = ", ".join(items[:LINT_WARNING_ITEMS])
    more = len(items) - LINT_WARNING_ITEMS
    if more > 0:
        shown += i18n.t("mcp.warning.lint_failures_more", count=more)
    return shown


def _lint_check_failures(answer: str, failures: list[lint_patterns.PytestFailure]) -> str:
    """Issue #641: a visible warning when the summary does not match the failures of the log.

    The program read them (`lint_patterns.pytest_failures`); the summary is checked against them
    (`lint_patterns.failure_mismatch`): an entry for a file without failures (the cited file of
    the issue, a clean one), a failing file it does not name, or another number of failures for a
    file. The warning gives the real failures, so the reader has them even when the model failed.
    A matching answer, and any log without pytest failures, come back as they were.
    """
    if not failures:
        return answer
    mismatch = lint_patterns.failure_mismatch(answer, failures)
    details = ""
    if mismatch.phantom:
        details += i18n.t("mcp.warning.lint_failures_phantom", files=_lint_capped(mismatch.phantom))
    if mismatch.missing:
        details += i18n.t("mcp.warning.lint_failures_missing", files=_lint_capped(mismatch.missing))
    if mismatch.miscounted:
        details += i18n.t(
            "mcp.warning.lint_failures_miscounted", files=", ".join(mismatch.miscounted)
        )
    if not details:
        return answer
    warning = i18n.t(
        "mcp.warning.lint_failures_mismatch",
        count=len(failures),
        failures=_lint_capped([_lint_failure_item(f) for f in failures]),
        details=details,
    )
    return f"{answer.rstrip()}\n\n{WARNING_MARKER}{warning}]"


def _lint_no_findings(verdict: str, path: str | None, chars_in: int) -> str:
    """Issue #525: the answer of `local_lint_summary` to an input with nothing to summarize.

    A fixed sentence, with the line of the log that says the run was clean when there is one
    (`lint_patterns.clean_verdict`), and the usual receipt of a read made server-side. No model
    is called, so no delegation is logged, as with the open backend breaker
    (`_backend_down_text`): the usage log counts calls to the backend.
    """
    if verdict:
        text = i18n.t("mcp.lint.no_findings_log", line=verdict)
    else:
        text = i18n.t("mcp.lint.no_findings")
    if path and config.FEEDBACK_ENABLED:
        event = cost.in_flight_row(tool="local_lint_summary", source="path", path=path)
        text += _savings_feedback(chars_in, "chars", event=event)
    return text


def _lint_clean_by_program(log: str, read: facts.Facts, path: str | None, chars_in: int) -> str:
    """T42, REQ-002, #738: the answer to a run whose totals the program read and are all clean.

    The lines of the program (`_lint_facts_first`: totals and tests per module) and a note that
    says so. No model is called, so no delegation is logged (as `_lint_no_findings`).
    """
    text = _lint_facts_first(log, "", "", read).rstrip()
    text += "\n\n" + i18n.t("mcp.lint.clean_by_program")
    if path and config.FEEDBACK_ENABLED:
        event = cost.in_flight_row(tool="local_lint_summary", source="path", path=path)
        text += _savings_feedback(chars_in, "chars", event=event)
    return text


def _lint_single_user(
    content: str,
    log: str,
    role: str,
    failures: list[lint_patterns.PytestFailure] | None = None,
    read: facts.Facts | None = None,
) -> str:
    """The user prompt of the single `local_lint_summary` call.

    B2f: with the `long` role the inventory of files and rule codes of the log (computed by the
    program, without counts, as in the chunked reduce of B2e) goes in front of the log. In the live
    measurement of B2-affinity `gemma4-26b-a4b`, the model of that role, named no rule code in 9 of
    9 Spanish answers ("Línea demasiado larga" instead of `E501`), and `evidence/B2f/live.md`
    measured the same in the logs of 8-34 k characters it summarizes in one call. B2f left the
    `mechanical` role as it was (`gemma3-4b` copies the codes).

    Wave lint-counts: each code of that inventory carries its count in the whole log, and the
    prompt says to copy it (`_LINT_COUNTS_CLAUSE`).

    Affinity by language (2026-10-18): the `mechanical` role gets the same inventory. The
    affinity cell `local_lint_summary -> gemma4-26b-a4b` serves the mechanical call with the
    26B and the mechanical prompt, and without the inventory the 26B named no rule code in 9 of
    9 Spanish answers (`evidence/B2-affinity/live.md`); `evidence/affinity-by-language/live.md`.

    Issue #641: on a pytest log with `failures`, those go first as facts and the line of files
    goes away (`_lint_failure_facts`). Any other log gets the prompt of before.

    #738 (REQ-001): when the program reads figures from the log (`facts.read`: runner totals,
    counts per file and code, tests per module), the prompt asks for none
    (`_LINT_NO_FIGURES_CLAUSE`): the program puts them in front of the answer. The inventory keeps
    the counts of each code, read by the program.
    """
    found = facts.read(log) if read is None else read
    base = f"Resume la siguiente salida de linter/tests:\n\n{content}"
    budget = int(_map_budget(config.max_chars_for_role(role)) * 0.25)
    inventory = _lint_inventory(log, budget, with_counts=True, with_files=not failures)
    if failures:
        failure_facts = _lint_failure_facts(failures)
        inventory = f"{failure_facts}\n{inventory}" if inventory else failure_facts
    if not inventory:
        return f"{_LINT_NO_FIGURES_CLAUSE.strip()} {base}" if found else base
    clause = _LINT_NO_FIGURES_CLAUSE if found else _LINT_COUNTS_CLAUSE
    return f"{inventory}\n\nLa lista de arriba sale del log de abajo.{clause} {base}"


#: Wave lint-large-logs: how many files get an entry in the chunked lint (map and final step).
#: The same 10 as the "not mentioned" line (`lint_patterns.not_mentioned`). With one entry per
#: file, the final step of logs naming 50-130 files wrote 6-8 k characters and ended in `length`
#: in 7 of 9 calls even with 2 088 tokens (`evidence/B2e/live.md`); the rest is a line counted by
#: the program.
LINT_TOP_FILES = 10


def _lint_map_user(piece: str) -> str:
    """The user prompt of each map step (and regroup) of the chunked lint (wave lint-large-logs).

    No figures per file: a chunk sees only part of each file, and in B2e the model counted the
    tests per file of a pytest log chunk by chunk and got them wrong (`evidence/B2e/live.md`). The
    final step gets the counts of the whole log from the program. With more files than
    `LINT_TOP_FILES`, only the most named of the chunk get an entry, so the output stays bounded.

    Iteration 2: a terse format, one line per file with only its codes or kinds of problem. In
    iteration 1 the map wrote one sentence per rule and an entry for every file of the chunk, and
    38 of the 66 map steps ended in `length` (`evidence/lint-large-logs/plan.md`).
    """
    per_file = lint_patterns.per_file_code_counts(piece)
    if per_file:
        # #738 (REQ-001): the files and codes of the chunk are the program's (`_lint_map_partial`
        # puts them in the partial); the model only describes each code.
        codes = list(_lint_chunk_codes(per_file))[:LINT_MAP_CODES]
        head = (
            "Esto es un trozo de un log mayor. Responde en formato escueto: una línea por código, "
            "«código: qué problema es, en pocas palabras», sin ficheros y sin cifras (los "
            "ficheros, los códigos de cada uno y las cifras los pone el programa). Códigos del "
            f"trozo: {', '.join(codes)}."
        )
        return f"{head}\n\nResume la siguiente salida de linter/tests:\n\n{piece}"
    files = lint_patterns.reported_files(piece)
    head = (
        "Esto es un trozo de un log mayor. Responde en formato escueto: una línea por fichero, "
        "«fichero: códigos o tipos de problema separados por comas», sin explicarlos y sin "
        "cifras (las cifras las pone el programa en el paso final)."
    )
    if len(files) > LINT_TOP_FILES:
        head += (
            f" El trozo nombra {len(files)} ficheros: da entrada solo a estos, los más nombrados, "
            f"y a ningún otro: {', '.join(files[:LINT_TOP_FILES])}."
        )
    return f"{head}\n\nResume la siguiente salida de linter/tests:\n\n{piece}"


#: #738: how many codes of a chunk the map asks to describe (the most frequent first).
LINT_MAP_CODES = 15


def _lint_chunk_codes(per_file: Mapping[str, Mapping[str, int]]) -> dict[str, int]:
    """The codes of `per_file` with their count, the most frequent first (stable)."""
    totals: dict[str, int] = {}
    for counts in per_file.values():
        for code, n in counts.items():
            totals[code] = totals.get(code, 0) + n
    return dict(sorted(totals.items(), key=lambda item: -item[1]))


def _lint_map_partial(piece: str, out: str) -> str:
    """#738 (REQ-001): the partial of a map step, with the files and codes of the chunk merged by
    the program in front of the descriptions of the model. A chunk whose format does not say the
    file of each code keeps the model's partial as it is."""
    per_file = lint_patterns.per_file_code_counts(piece) if isinstance(piece, str) else None
    if not per_file:
        return out
    entries = [
        f"- {file}: {', '.join(counts)}" for file, counts in list(per_file.items())[:LINT_TOP_FILES]
    ]
    if len(per_file) > LINT_TOP_FILES:
        entries.append(f"- (y {len(per_file) - LINT_TOP_FILES} ficheros más)")
    head = "Ficheros y códigos del trozo (leídos por el programa):"
    return f"{head}\n" + "\n".join(entries) + f"\nQué es cada código:\n{out.strip()}"


def _lint_final_inventory(
    log: str,
    max_chars: int,
    failures: list[lint_patterns.PytestFailure] | None = None,
    no_figures: bool = False,
) -> tuple[str, int]:
    """The inventory of the final step of the chunked lint, and how many files are left out.

    Wave lint-large-logs: the `LINT_TOP_FILES` most named files (with their number of diagnostics
    when the format lets the program count it) and the codes of the whole log with their count.
    The prompt asks for one entry per listed file only; `_lint_other_files` adds the rest.

    Issue #641: on a pytest log with `failures`, the facts of those failures in place of the
    files, and no file is "left out": the others are clean, or only cited in a message.
    """
    code_header = (
        "Códigos de regla o error del log entero, con las veces que aparece cada uno (contadas "
        "por el programa; los más frecuentes primero):"
    )
    if failures:
        failure_facts = _lint_failure_facts(failures)
        codes = _lint_inventory_line(
            code_header,
            [f"{code}: {count}" for code, count in lint_patterns.code_counts(log)],
            max_chars - len(failure_facts) - 1,
        )
        return "\n".join(line for line in (failure_facts, codes) if line), 0
    files = lint_patterns.reported_files(log)
    top = files[:LINT_TOP_FILES]
    per_file = lint_patterns.per_file_code_counts(log)
    totals = {f.lower(): sum(c.values()) for f, c in (per_file or {}).items()}
    if per_file is not None:
        header = (
            f"Los {len(top)} ficheros más nombrados del log (de {len(files)}), con su número de "
            "diagnósticos contado por el programa:"
        )
        items = [f"{f} {totals[f.lower()]}" if f.lower() in totals else f for f in top]
    else:
        header = f"Los {len(top)} ficheros más nombrados del log (de {len(files)}):"
        items = top
    lines = [f"{header} {', '.join(items)}"] if top else []
    rule = ""
    if top:
        rule = (
            f"Escribe una entrada solo para los {len(top)} ficheros de la lista, en ese orden"
            + (
                "; el programa añade al final cuántos más hay. Ninguna entrada más tras el último."
                if len(files) > len(top)
                else "."
            )
        )
        if no_figures:
            # #738 (REQ-001): the program puts the counts in front of the answer.
            rule += _LINT_NO_FIGURES_CLAUSE
        elif per_file is not None:
            rule += (
                " El total de cada fichero es el de la lista. Las cifras por código son del log "
                "entero: van en un apartado final de totales, nunca dentro de la entrada de un "
                "fichero."
            )
        else:
            rule += (
                " El log no da cifras por fichero: no pongas ninguna en las entradas. Las cifras "
                "por código, si la lista las da, son del log entero y van en un apartado final de "
                "totales."
            )
    # The rule goes first in the budget and the codes line takes what is left: the reduce prompt
    # is measured whole, and one over the budget regroups instead of reducing (B2e).
    code_items = [f"{code}: {count}" for code, count in lint_patterns.code_counts(log)]
    codes = _lint_inventory_line(
        code_header,
        code_items,
        max_chars - sum(len(line) + 1 for line in lines) - len(rule) - 1,
    )
    if codes:
        lines.append(codes)
    if rule:
        lines.append(rule)
    return "\n".join(lines), len(files) - len(top)


def _lint_other_files(answer: str, left_out: int) -> str:
    """Wave lint-large-logs: the line of the program with how many files got no entry."""
    if left_out <= 0:
        return answer
    return f"{answer.rstrip()}\n\n{i18n.t('mcp.lint.other_files', count=left_out)}"


#: Wave lint-counts: what the single `long` call is told about the figures of its inventory.
_LINT_COUNTS_CLAUSE = (
    " Las cifras de los códigos están contadas por el programa en todo el log: nombra cada regla "
    "por su código, tal cual aparece en la lista, y cuando des su cantidad en total copia esa "
    "cifra en vez de contar tú."
)

#: #738 (REQ-001): what every call of `local_lint_summary` is told when the program read the
#: figures of the log (`facts.read`). The model wrote per-module counts of a `unittest -v` log
#: that the log does not carry, and a cut by `max_tokens` ate the total it wrote last.
_LINT_NO_FIGURES_CLAUSE = (
    " No des cifras ni recuentos: el programa los pone delante de tu resumen. Nombra cada regla "
    "por su código."
)


def _lint_system(max_words: int) -> str:
    """El prompt de sistema de `local_lint_summary`. También entra en la huella (T15). Con la orden
    de idioma de REQ-028 depende del idioma de respuesta; B2-affinity lo midió en `es` y en `en`
    y la celda de afinidad de lint no llegó al criterio (ni con el 26B ni con Qwen3.6: dejan de
    nombrar los códigos de regla), así que salió de `matrix.CELLS`. Volvió con la afinidad por
    idioma (2026-10-19): una celda por idioma, con el inventario también en la llamada mecánica
    (`_lint_single_user`). B2d-3: la cantidad, solo cuando se puede saber
    (`_lint_count_clause`)."""
    return (
        _guard(
            "un resumen de los problemas agrupados por archivo, con la cantidad por tipo de "
            "error/regla cuando se pueda saber y los más relevantes primero",
            max_words,
        )
        + _lint_count_clause()
        + _lint_language_clause()
    )


def _translate_system(target_lang: str) -> str:
    """El prompt de sistema de `local_translate`. También entra en la huella (T15)."""
    return _guard(f"la traducción fiel al {target_lang}, conservando el formato y sin comentarios")


# --- Validación de imagen (local_describe_image, F6) -------------------------
_IMAGE_MIME: dict[str, str] = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".gif": "image/gif",
}


def _validate_image_path(path: str) -> str:
    """Valida la ruta de una imagen para local_describe_image. Devuelve su mime type.

    Orden: raíces permitidas -> extensión soportada (sin tocar disco) -> el archivo existe
    -> tamaño <= MAX_IMAGE_MB (con stat(), sin leer el archivo completo solo para rechazarlo).
    """
    _check_path(path, path_guard.READ)
    p = Path(path)
    suffix = p.suffix.lower()
    if suffix not in _IMAGE_MIME:
        raise InputError(
            i18n.t("mcp.input.image_extension", suffix=suffix, valid=sorted(_IMAGE_MIME))
        )
    if not p.is_file():
        raise InputError(i18n.t("mcp.input.missing_file", path=path))
    size = _file_size(p, path)
    max_bytes = config.MAX_IMAGE_MB * 1024 * 1024
    if size > max_bytes:
        raise InputError(
            i18n.t(
                "mcp.input.image_too_large",
                size=_machine(size / 1024 / 1024, 1),
                max=config.MAX_IMAGE_MB,
            )
        )
    return _IMAGE_MIME[suffix]


# --- Resumen estructurado (local_summarize, SDD resumen-por-secciones) ------------------------
# En el piloto de T5 la tool nombró entre el 0 % y el 27 % de los títulos aunque Claude pidió
# 450-600 palabras: el prompt pedía «prosa clara» y el modelo aplanaba el documento. Aquí el
# servidor detecta las secciones (`sections.detect`), se las da al modelo en orden y después
# completa las que falten (`sections.complete`).
#
# El presupuesto por sección va EXPLÍCITO en la lista, y en proporción al tamaño de cada sección
# (v3). La primera versión pedía «1 a 3 frases» y con el CHANGELOG (46 secciones, 500 palabras) el
# modelo escribió el doble y se cortó (etapa 1); la v2 repartía a partes iguales y las secciones
# con subsecciones se quedaban cortas: Claude las releía (etapa 2, 3/9).
_MIN_WORDS_PER_SECTION = 8
_TOKEN_SLACK_PER_SECTION = 24
_STRUCTURED_FORMAT = (
    "un resumen que sigue la estructura del documento: por cada sección de la lista, en ese "
    "orden, una línea '## ' con el título tal cual y debajo lo que dice, en las palabras que "
    "indica la lista; si la sección trae subsecciones, nombra cada una en negrita al empezar la "
    "frase que la resume"
)
_STRUCTURED_NOTE = (
    " Los títulos no cuentan en el límite de palabras; si no alcanzan para todas, deja solo el "
    "título en las últimas."
)

# #499: how to read a unified diff. Without it the model mixed hunks of different files and took
# context lines (no `+`/`-`) for changes. Only when `sections.is_unified_diff` says so: the prompt
# of every other input stays byte for byte.
_DIFF_NOTE = (
    " El contenido es un diff unificado: cada fichero empieza en una línea 'diff --git a/… b/…' "
    "(o '--- '/'+++ '), las líneas que empiezan por '+' se añaden, las que empiezan por '-' se "
    "quitan y las que empiezan por un espacio son contexto sin cambios. Atribuye cada cambio al "
    "fichero de su cabecera y no describas el contexto como si fuera un cambio."
)


def _focus_clause(focus: str | None) -> str:
    """El enfoque, ya saneado, delimitado como dato dentro del prompt de sistema."""
    if not focus:
        return ""
    return (
        f" Prioriza este aspecto: «{focus}». Conserva literales los datos concretos que tengan que "
        "ver con él (cifras, nombres, decisiones). Si el texto no trata algo del aspecto, dilo "
        "(«el texto no menciona X»): nunca lo des por hecho ni lo inventes."
    )


def _focus_note(text: str, terms: list[str]) -> str:
    """#558: the sections of `text` that treat the focus, named in the user message ("" if none).

    The clause in the system prompt was not enough: the list of sections and the word allocation
    weighed more, and the model summarized the big sections and left out the one of the focus.
    It is computed on the text of each call, so a chunk names only the sections it holds.
    """
    found = sections.focus_sections(text, terms)
    if not found:
        return ""
    named = ", ".join(f"«{heading}»" for heading in found)
    return (
        f"Secciones que tratan el aspecto prioritario: {named}. Resúmelas sin omitirlas y "
        "conserva sus datos concretos.\n\n"
    )


#: #558: lines of the input whose words vote its language (enough to tell, cheap on a big file).
_FOCUS_LANGUAGE_LINES = 400
#: A heading line of the summary: copying a title is not summarizing its section.
_SUMMARY_HEADING_LINE = re.compile(r"^ {0,3}#{1,6}[ \t].*$", re.MULTILINE)
#: #593: words a heading's own body needs, outside parentheses, for the heading to count: a
#: placeholder such as «(sin datos)» or «(sin resumir)» is no summary of the section.
_HEADING_BODY_MIN_WORDS = 3
_PARENTHESIZED = re.compile(r"\([^()]*\)")
#: A word of a heading's body: letters or digits, so the `_` of «_(sin datos)_» is none.
_BODY_WORD = re.compile(r"[^\W_]+")
#: A level-1 heading: the title of the whole summary, which copies the document's, never a section.
_TOP_HEADING = re.compile(r" {0,3}#[ \t]")


def _without_bare_headings(summary: str) -> str:
    """`summary` without the heading lines that are no mention of their section (#593, REQ-064).

    A heading of level 2 or more counts when its own body has `_HEADING_BODY_MIN_WORDS` words
    outside parentheses; a level-1 heading never does. Its body runs to the next heading of its
    own level or a higher one, so the text under its sub-headings counts too (a `## term` whose
    text sits only under `### child` is not bare). The heading lines inside the body say nothing
    by themselves: a heading with only bare children stays bare.
    """
    matches = list(_SUMMARY_HEADING_LINE.finditer(summary))
    levels = [len(m.group().lstrip().split(maxsplit=1)[0]) for m in matches]
    kept: list[str] = []
    last = 0
    for i, match in enumerate(matches):
        # The next heading of the same level or a higher one closes the body of this heading.
        stop = next((j for j in range(i + 1, len(matches)) if levels[j] <= levels[i]), None)
        end = matches[stop].start() if stop is not None else len(summary)
        region = _SUMMARY_HEADING_LINE.sub(" ", summary[match.end() : end])
        body = _PARENTHESIZED.sub(" ", region)
        kept.append(summary[last : match.start()])
        if (
            not _TOP_HEADING.match(match.group())
            and len(_BODY_WORD.findall(body)) >= _HEADING_BODY_MIN_WORDS
        ):
            kept.append(match.group())
        last = match.end()
    kept.append(summary[last:])
    return "".join(kept)


def _summary_language() -> str:
    """The language the summary is written in (REQ-028); a seam for the tests."""
    return i18n.response_language().value


def _input_language(content: str) -> str | None:
    """`"es"`, `"en"` or `None`: the vote of the commit-language markers over the input's lines."""
    lines = [line for line in content.splitlines() if line.strip()][:_FOCUS_LANGUAGE_LINES]
    return _guess_language(lines)


def _focus_missing(
    summary: str, content: str, terms: list[str], literal: set[str] | frozenset[str] = frozenset()
) -> list[str]:
    """#558: the focus terms the input holds when the summary mentions none of them, else [].

    A word of the focus is judged only when the summary can carry it as it is: a literal token
    (`literal`: `cp1252`, `utf8`, `config.json`, which the model copies), or any word when the input
    is in the language the summary is written in. Otherwise an English input summarized in Spanish
    says «riesgos de seguridad» for the focus «security risks», and that is no miss.
    """
    in_input = sections.focus_terms_in(content, terms)
    if any(term not in literal for term in in_input) and (
        _input_language(content) != _summary_language()
    ):
        in_input = [term for term in in_input if term in literal]
    if not in_input:
        return []
    # Copying a title is not summarizing its section: a heading line counts as a mention only when
    # its own body says something (#593).
    if sections.focus_terms_in(_without_bare_headings(summary), in_input):
        return []
    return in_input


def _with_focus_warning(text: str, missing: list[str]) -> str:
    if not missing:
        return text
    notice = i18n.t("mcp.warning.focus_not_in_summary", terms=", ".join(missing))
    return f"{text.rstrip()}\n\n{WARNING_MARKER}{notice}]"


def _with_notice(text: str, notice: str) -> str:
    """`text` with `notice` as a closing warning paragraph; `text` as it is without one."""
    if not notice:
        return text
    return f"{text.rstrip()}\n\n{WARNING_MARKER}{notice}]"


def _words_over_notice(answer: str, max_words: int) -> str:
    """REQ-002: the warning when the model wrote more than 1.5 × `max_words`, else "".

    Counted on what the model wrote (`answer`), without its headings and before the program adds
    anything: the figure lines, warnings and receipts of the program are outside its budget.
    """
    written = call_budget.words_over(answer, max_words)
    if written is None:
        return ""
    return i18n.t("mcp.warning.words_over", written=written, max_words=max_words)


def _structured_system(max_words: int, extra: str) -> str:
    return _guard(_STRUCTURED_FORMAT, max_words) + _STRUCTURED_NOTE + extra


def _section_list(sections_, max_words: int, words: list[int] | None = None) -> str:
    """Una línea por sección con sus palabras, y sus subsecciones anidadas debajo.

    REQ-002: `words` are the words the plan (`budget.plan_call`) gave each section; without them,
    `max_words` is shared here by size, as always.
    """
    allocation = (
        words
        if words is not None
        else sections.allocate_by_size(
            [s.content_size for s in sections_], max_words, minimum=_MIN_WORDS_PER_SECTION
        )
    )
    lines = []
    for section, words_ in zip(sections_, allocation, strict=True):
        note = " (el texto antes de la primera sección)" if section.synthetic else ""
        if section.merged > 1:
            # REQ-002: a group of neighbouring sections the budget could not pay one by one.
            note = f" ({section.merged} secciones seguidas, resumidas juntas)"
        if section.empty:
            # B2d-2: no words for a section with nothing under it, so nothing is invented.
            lines.append(f"- {section.heading} (vacía en el documento: solo el título)")
        else:
            lines.append(f"- {section.heading}{note} (unas {words_} palabras)")
        lines.extend(f"  - {sub}" for sub in section.subheadings)
    return "\n".join(lines)


def _structured_user(
    sections_,
    max_words: int,
    content: str,
    continues_from: str | None = None,
    focus_note: str = "",
    words: list[int] | None = None,
) -> str:
    parts = []
    if continues_from:
        parts.append(
            f"El fragmento empieza a mitad de la sección «{continues_from}»: resume primero ese "
            "principio en 1 o 2 frases, sin línea de título; después, las secciones de la lista."
        )
    parts.append(f"Secciones, en orden:\n{_section_list(sections_, max_words, words)}")
    if focus_note:
        parts.append(focus_note.rstrip())
    parts.append(f"Resume el siguiente contenido:\n\n{content}")
    return "\n\n".join(parts)


def _structured_max_tokens(words: int, sections_) -> int:
    """Sitio para los títulos y subtítulos, que no cuentan en `max_words` (REQ-202), y margen.

    3 tokens por palabra pedida y no 2: con muchas secciones el modelo se pasa del presupuesto, y
    un corte por `max_tokens` a mitad de un trozo deja secciones enteras sin resumir, que es peor
    que un resumen algo más largo (etapa 1: 3 de 5 trozos del CHANGELOG cortados con 2).
    """
    headings = [s.heading for s in sections_] + [t for s in sections_ for t in s.subheadings]
    # Y un colchón por sección: con el reparto por tamaño a una sección pequeña le tocan 8
    # palabras y el modelo escribe al menos una frase entera; sin colchón, el CHANGELOG (47
    # secciones) volvía a cortarse por `max_tokens` (etapa 1 de la v3).
    slack = _TOKEN_SLACK_PER_SECTION * len(sections_)
    return int(words * 3) + 64 + sum(len(t) // 2 + 8 for t in headings) + slack


def _structured_summary(
    *,
    model: str,
    role: str,
    content: str,
    structure,
    max_words: int,
    extra: str,
    focus: bool,
    source: str,
    truncated_in: bool,
    raw_len: int | None,
    path: str | None,
    after: Callable[[str, bool], str] | None = None,
    focus_terms: list[str] | None = None,
    focus_literal: set[str] | None = None,
) -> str:
    plan = sections.sections_for_summary(content, structure)
    max_chars = config.max_chars_for_role(role)
    # REQ-002: the words per section come from the common plan. When `max_words` cannot give each
    # section the minimum (#739: 40 words over ~100 sections asked «unas 1 palabras» of each),
    # neighbouring sections are grouped until every group reaches it (decision 9, option 1), and
    # the answer says how many. The focus is not taken out of the chunk: `sanitize_focus` caps it
    # at `FOCUS_MAX` characters, well inside the 20 % `_map_budget` leaves for the prompt.
    call_plan = call_budget.plan_call(
        budget=_map_budget(max_chars),
        chunk_min=config.CHUNK_MIN_CHARS,
        max_words=max_words,
        sizes=[s.content_size for s in plan],
        minimum=_MIN_WORDS_PER_SECTION,
    )
    grouped_notice = ""
    if call_plan.grouped:
        grouped_notice = i18n.t(
            "mcp.warning.sections_grouped",
            max_words=max_words,
            sections=len(plan),
            minimum=_MIN_WORDS_PER_SECTION,
            grouped=call_plan.grouped,
            groups=sum(1 for g in call_plan.groups if len(g) > 1),
        )
        plan = sections.merge_sections(plan, call_plan.groups)
    allocation = list(call_plan.words)
    headings = [s.heading for s in plan]
    empty_in_document = frozenset(i for i, s in enumerate(plan) if s.empty)
    terms = focus_terms or []
    literal = focus_literal or set()
    # REQ-003 (#739): the partials where the model says it got no text are taken out, and counted.
    no_text_dropped = 0

    def _drop_no_text(_piece, out: str) -> str:
        nonlocal no_text_dropped
        kept, dropped = sections.strip_no_text_replies(out)
        no_text_dropped += dropped
        return kept

    def _complete(text: str, truncated: bool, *, name_missing: bool = False) -> str:
        # #558: judged on what the model wrote, before `complete` puts back a missing heading
        # (with the focus term in it) as «(sin resumir)».
        missing = _focus_missing(text, content, terms, literal)
        # REQ-002: and the words, on what the model wrote, before the program adds anything.
        over = _words_over_notice(text, max_words)
        text = sections.complete(
            text,
            headings,
            truncated=truncated,
            empty_in_document=empty_in_document,
            name_missing=name_missing,
        ).text
        text = after(text, truncated) if after is not None else text
        text = _with_notice(_with_notice(text, grouped_notice), over)
        if no_text_dropped:
            text = _with_notice(text, i18n.t("mcp.warning.no_text_replies", count=no_text_dropped))
        degraded = sections.degraded_sections(text)
        if degraded:
            text = _with_notice(
                text, i18n.t("mcp.warning.degraded_sections", items=_listed(degraded))
            )
        overlapping = sections.overlapping_sections(text, content)
        if overlapping:
            text = _with_notice(
                text, i18n.t("mcp.warning.overlapping_sections", items=_listed(overlapping))
            )
        without_data = sections.sections_without_data(text, content, plan)
        if without_data:
            text = _with_notice(
                text, i18n.t("mcp.warning.sections_without_data", items=_listed(without_data))
            )
        return _with_focus_warning(text, missing)

    if len(content) <= max_chars:
        system = _structured_system(max_words, extra)
        user = _structured_user(
            plan, max_words, content, focus_note=_focus_note(content, terms), words=allocation
        )
        return _chat(
            model,
            system,
            user,
            # #580: the same room for a big input as the flat single call.
            max_tokens=_single_call_cap(
                _structured_max_tokens(max_words, plan), len(content), model, system, user
            ),
            tool="local_summarize",
            role=role,
            chars_in=len(content),
            source=source,
            truncated_in=truncated_in,
            raw_len=raw_len,
            path=path,
            postprocess=_complete,
            num_sections=len(plan),
            focus=focus,
        )

    # Documento largo: se trocea SOLO al principio de las secciones (nunca en un `#` de una valla
    # de código), cada trozo se resume con sus secciones y su parte de `max_words`, y los
    # parciales se concatenan en orden: ya están en el formato final.
    # REQ-002: each chunk gets the words of its sections, not a share by size with 40 at least.
    chunks = sections.words_by_sections(
        sections.chunks_by_sections(content, plan, call_plan.piece_chars, _chunk_text),
        plan,
        allocation,
        minimum=_MIN_WORDS_PER_SECTION,
    )

    def _chunk_words(chunk) -> list[int]:
        """The words of the sections that start in `chunk`, in its order (REQ-002)."""
        by_start = sections.section_words_in(
            chunk.start,
            chunk.start + len(chunk.text),
            plan,
            allocation,
            minimum=_MIN_WORDS_PER_SECTION,
        )
        return [by_start[s.start] for s in chunk.sections]

    def _chunk_system(chunk) -> str:
        if chunk.sections:
            return _structured_system(chunk.words, extra)
        return _guard("un resumen en prosa clara", chunk.words) + extra

    def _chunk_user(chunk) -> str:
        text = chunk.text.strip()
        note = _focus_note(text, terms)
        if chunk.sections:
            return _structured_user(
                chunk.sections,
                chunk.words,
                text,
                chunk.continues_from,
                focus_note=note,
                words=_chunk_words(chunk),
            )
        if chunk.continues_from:
            return note + (
                f"Este fragmento continúa la sección «{chunk.continues_from}». Resume solo este "
                f"fragmento en 1 a 3 frases, sin línea de título:\n\n{text}"
            )
        return note + f"Resume el siguiente contenido:\n\n{text}"

    def _retry_missing(joined: str, truncated: bool):
        """#691: one more call for the sections the chunks left out or empty, or `None`.

        The sections go in document order with their own text, as many as fit one chunk; what is
        left out (or not summarized again) is named once in the notice by `complete`.
        """
        base = sections.without_cut_heading(joined, headings) if truncated else joined
        targets = sections.retry_targets(base, headings, empty_in_document=empty_in_document)
        room = call_plan.piece_chars
        chosen: list[int] = []
        used = 0
        for k in targets:
            size = plan[k].end - plan[k].start + 2
            if used + size <= room:
                chosen.append(k)
                used += size
        if not chosen:
            return None
        asked = [plan[k] for k in chosen]
        text = "\n\n".join(content[s.start : s.end].strip() for s in asked)
        words = sum(allocation[k] for k in chosen)
        user = _structured_user(
            asked,
            words,
            text,
            focus_note=_focus_note(text, terms),
            words=[allocation[k] for k in chosen],
        )
        return (
            _structured_system(words, extra),
            user,
            _structured_max_tokens(words, asked),
            lambda answer: sections.merge_retry(base, headings, answer),
        )

    return _chat_map_reduce(
        model,
        _structured_system(max_words, extra),
        content,
        lambda piece: f"Resume el siguiente contenido:\n\n{piece}",
        max_chars=max_chars,
        tool="local_summarize",
        role=role,
        source=source,
        max_words=max_words,
        raw_len=raw_len,
        path=path,
        pieces=chunks,
        system_for=_chunk_system,
        user_for=_chunk_user,
        words_for=lambda chunk: chunk.words,
        tokens_for=lambda chunk, words: _structured_max_tokens(words, chunk.sections),
        split_for=lambda chunk: sections.words_by_sections(
            sections.split_chunk(chunk, content, plan, _chunk_text),
            plan,
            allocation,
            minimum=_MIN_WORDS_PER_SECTION,
        ),
        reduce="concat",
        map_partial_for=_drop_no_text,
        postprocess=lambda text, truncated: _complete(text, truncated, name_missing=True),
        num_sections=len(plan),
        focus=focus,
        concat_retry=_retry_missing,
    )


def _source_kind(path: str | None) -> str:
    """What `path` holds by its extension, for #539: "code", "prose" or "unknown" (also inline).

    It reuses the classes of the panel (`cost.CLASS_BY_EXTENSION`); an extension they do not list
    (`.vue`, `.svelte`, `.lua`…) is "unknown".
    """
    kind = cost.CLASS_BY_EXTENSION.get(Path(path).suffix.lower()) if path else None
    return kind if kind in {"code", "prose"} else "unknown"


def _string_literal_notice(content: str, *, kind: str) -> Callable[[str, bool], str]:
    """#539: a postprocess that warns when a summary heading copies a string literal line.

    The summary is not changed: the heading may still be a fair label for its part, but the caller
    must know it comes from data (a fixture in a template literal), not from the structure of the
    file. It runs as the `postprocess` of the call, so the notice goes before the savings receipt,
    like the other warnings, and never on a backend error.
    """

    def _notice(text: str, _truncated: bool) -> str:
        copied = sections.string_literal_headings(text, content, kind=kind)
        if not copied:
            return text
        notice = i18n.t(
            "mcp.warning.headings_from_string_literals",
            headings=", ".join(f"«{heading}»" for heading in copied),
        )
        return f"{text.rstrip()}\n\n{WARNING_MARKER}{notice}]"

    return _notice


#: #630/#650: the table formats on which the figures of a summary are judged (see below).
_FIGURE_TABLE_FORMATS = frozenset({"html", "aria", "markdown"})


#: #817: how many tables the fact of the prompt names one by one.
_TABLE_FACT_ITEMS = 10


def _table_rows_clause(content: str) -> str:
    """#817: the rows of each table of `content`, counted by the program, as a fact of the prompt:
    what the program can count is not asked of the model. `""` without a table."""
    sizes = table_detect.table_sizes(content)
    if not sizes:
        return ""
    counted = "; ".join(
        f"tabla {index}: {rows} filas de datos"
        for index, (rows, _columns) in enumerate(sizes[:_TABLE_FACT_ITEMS], start=1)
    )
    return (
        "\n\nDato ya contado por el programa sobre el contenido entero (si das un número de "
        f"filas, usa este y no lo recuentes): {counted}."
    )


def _grounding_notice(
    content: str, before: Callable[[str, bool], str], focus: str | None = None
) -> Callable[[str, bool], str]:
    """#630: `before`, then a warning when the summary holds data the input does not.

    `grounding.check` looks, by program and against the whole input, for an acronym expansion,
    a figure and a word of another language that the input does not hold. The summary is not
    changed: the caller is told what to check against the source. Judged on what the model wrote,
    before the other notices add their own text. The figures are judged only on an input with a
    table: elsewhere a summary counts on its own («3 errores» of a lint log) and the warning would
    be noise (36 of 90 stored live summaries, all counts; 0 of the 20 with a table). Those 20
    were HTML or Markdown tables: #650 keeps the figures to those formats (and ARIA, HTML too),
    so a CI log with tabs, read as TSV, does not bring the counting noise back.
    """
    figures = table_detect.table_format(content, delimited=False) in _FIGURE_TABLE_FORMATS

    def _notice(text: str, truncated: bool) -> str:
        found = grounding.check(
            text, content, language=_summary_language(), figures=figures, focus=focus
        )
        text = before(text, truncated)
        if not found:
            return text
        if found.excluded_figures:
            # #752: the figures are the input's, not made up: the focus asked for none.
            text = _with_notice(
                text,
                i18n.t("mcp.warning.excluded_figures", items=_listed(found.excluded_figures)),
            )
        parts = [
            i18n.t(key, items=_listed(items))
            for key, items in (
                ("mcp.warning.ungrounded_acronyms", found.acronyms),
                ("mcp.warning.ungrounded_numbers", found.numbers),
                (
                    "mcp.warning.ungrounded_row_counts",
                    [
                        i18n.t("mcp.warning.ungrounded_row_count_item", written=w, counts=c)
                        for w, c in found.row_counts
                    ],
                ),
                ("mcp.warning.ungrounded_foreign_words", found.foreign_words),
                ("mcp.warning.ungrounded_names", found.names),
                ("mcp.warning.ungrounded_focus_terms", found.focus_only),
            )
            if items
        ]
        if not parts:
            return text
        notice = i18n.t("mcp.warning.summary_ungrounded", details="; ".join(parts))
        return f"{text.rstrip()}\n\n{WARNING_MARKER}{notice}]"

    return _notice


def _test_totals_notice(
    content: str, before: Callable[[str, bool], str]
) -> Callable[[str, bool], str]:
    """#684: `before`, then a warning when the summary denies what a test runner counted.

    `runner_totals.denied` reads the totals line of pytest, jest, cargo or go in the input and
    looks, in the summary, for a negation of a category (failures, skips) the runner counted above
    zero («No se reportaron fallos ni saltos» over `750 passed, 2 skipped`). The figure is in the
    input, so `_grounding_notice` has nothing to say. The summary is not changed. Judged on what
    the model wrote, before the other notices add their own text (some of them say «sin»).
    """

    def _notice(text: str, truncated: bool) -> str:
        found = runner_totals.denied(text, content)
        answer = text
        text = _test_figures(content, answer, before(text, truncated))
        if not found:
            return text
        details = "; ".join(
            i18n.t(f"mcp.warning.denied_{category}", clause=clause, count=count)
            for category, clause, count in found
        )
        # #714 (F3 of #684): the line that counts the first denied category, not the last one.
        counted = runner_totals.totals(content)
        line = counted.line_for.get(found[0][0], counted.lines[-1])[:200]
        notice = i18n.t("mcp.warning.summary_denies_test_totals", details=details, line=line)
        return f"{text.rstrip()}\n\n{WARNING_MARKER}{notice}]"

    return _notice


#: #714: how many totals lines the program line lists before saying how many more there are.
_TEST_FACTS_LINES = 3


def _test_figures(content: str, answer: str, text: str) -> str:
    """#714: `text`, then the figures of a test output, read by the program, and a warning when
    `answer` (what the model wrote) names another Python version than the pytest header.

    The model rewrote them live («Python 3.11.5» for 3.11.15, «Veintiocho» tests for 216): what
    the program can read is not asked of the model. The line gives the `N outcome` parts of each
    totals line of pytest, jest or cargo as the runner wrote them and, with a pytest header, the
    Python and pytest versions. Nothing is added without a totals line, nor when the answer already
    quotes every totals part verbatim and names no other Python version. The figures of the prose
    are not compared (a «3 fallos en test_a.py» of one file is fair): the line sits next to them.
    """
    line, notice = _test_figures_parts(content, answer)
    # Review of #717 (R6): right after the summary, before the warnings, as the lint counts.
    out = _before_warnings(text, line) if line else text
    return f"{out}\n\n{WARNING_MARKER}{notice}]" if notice else out


def _test_figures_parts(content: str, answer: str) -> tuple[str, str]:
    """The program line of `_test_figures` and its warning (each `""` when there is none)."""
    counted = runner_totals.totals(content)
    if not counted.parts:
        return "", ""
    other = runner_totals.python_versions(answer, content)
    if not other and runner_totals.quotes_parts(answer, counted.parts):
        return "", ""  # the answer already carries the runner's own totals, verbatim
    totals = " | ".join(counted.parts[:_TEST_FACTS_LINES])
    rest = len(counted.parts) - _TEST_FACTS_LINES
    if rest > 0:
        totals += i18n.t("mcp.test_facts.more", count=rest)
    header = runner_totals.pytest_header(content)
    versions = (
        i18n.t("mcp.test_facts.versions", python=header[0], pytest=header[1]) if header else ""
    )
    line = i18n.t("mcp.test_facts.line", totals=totals, versions=versions)
    notice = ""
    if other and header is not None:
        notice = i18n.t(
            "mcp.warning.summary_other_python",
            written=", ".join(f"«Python {version}»" for version in other),
            python=header[0],
        )
    return line, notice


def _before_warnings(text: str, line: str) -> str:
    """`text` with `line` after its body and before the warnings other checks added (#717).

    The lines of the program (`_test_figures`, `_lint_counts`) go together right after the
    summary, in the order they are added; the warnings keep closing the answer, as they did.
    """
    body, marker, warnings = text.rstrip().partition(f"\n\n{WARNING_MARKER}")
    return f"{body.rstrip()}\n\n{line}" + (f"{marker}{warnings}" if marker else "")


#: #717: how many files and codes the line of the counts lists before saying how many more.
_LINT_COUNTS_ITEMS = 10


def _lint_counts_parts(
    per_file: dict[str, Any] | None, answer: str
) -> tuple[str, str, list[facts.Mismatch]]:
    """#717: the counts line of the log (per file and per code), its warning (each `""` when
    there is none) and the figures of `answer` that are not the program's, to mark them in line
    (#738)."""
    if not per_file:
        return "", "", []
    totals = _lint_chunk_codes(per_file)
    files = " | ".join(
        f"{file} {sum(counts.values())} ({', '.join(f'{c} {n}' for c, n in counts.items())})"
        for file, counts in list(per_file.items())[:_LINT_COUNTS_ITEMS]
    )
    if len(per_file) > _LINT_COUNTS_ITEMS:
        files += i18n.t("mcp.lint_counts.more_files", count=len(per_file) - _LINT_COUNTS_ITEMS)
    ranked = list(totals.items())
    codes = ", ".join(f"{code} {n}" for code, n in ranked[:_LINT_COUNTS_ITEMS])
    if len(ranked) > _LINT_COUNTS_ITEMS:
        codes += i18n.t("mcp.lint_counts.more_codes", count=len(ranked) - _LINT_COUNTS_ITEMS)
    line = i18n.t("mcp.lint_counts.line", files=files, codes=codes)
    found = lint_patterns.count_mismatches(answer, per_file)
    if not found:
        return line, "", []
    details = []
    wrong: list[facts.Mismatch] = []
    for item in found:
        if item.written is None:
            continue
        if item.code is None:
            wrong.append(facts.Mismatch(item.file or "", item.written, item.real))
        else:
            wrong.append(facts.Mismatch(item.code, item.written, item.real, item.file or ""))
    for item in found[: grounding.MAX_ITEMS]:
        if item.file is None:
            key = "code"
        elif item.code is None:
            key = "file_total"
        elif item.written is None:
            key = "foreign_code"
        else:
            key = "file_code"
        details.append(
            i18n.t(
                f"mcp.lint_counts.{key}",
                file=item.file,
                code=item.code,
                written=item.written,
                real=item.real,
            )
        )
    rest = len(found) - grounding.MAX_ITEMS
    joined = "; ".join(details)
    if rest > 0:
        joined += i18n.t("mcp.warning.ungrounded_more", count=rest)
    return line, i18n.t("mcp.warning.summary_lint_counts", details=joined), wrong


def _module_counts_parts(
    per_module: dict[str, dict[str, int]], answer: str
) -> tuple[str, str, list[facts.Mismatch]]:
    """#738: the line of the tests per module of a `unittest -v` log, read by the program, its
    warning when `answer` gives a module another figure, and those figures, to mark them."""
    if not per_module:
        return "", "", []
    items = []
    for module, counts in list(per_module.items())[:_LINT_COUNTS_ITEMS]:
        failing = counts.get("failed", 0) + counts.get("errors", 0)
        extra = [i18n.t("mcp.facts.module_failed", count=failing)] if failing else []
        if counts.get("skipped"):
            extra.append(i18n.t("mcp.facts.module_skipped", count=counts["skipped"]))
        items.append(f"{module} {counts['tests']}" + (f" ({', '.join(extra)})" if extra else ""))
    modules = " | ".join(items)
    if len(per_module) > _LINT_COUNTS_ITEMS:
        modules += i18n.t("mcp.facts.more_modules", count=len(per_module) - _LINT_COUNTS_ITEMS)
    line = i18n.t("mcp.facts.modules_line", modules=modules)
    wrong = facts.module_mismatches(answer, per_module)
    if not wrong:
        return line, "", []
    details = "; ".join(
        i18n.t("mcp.facts.module_total", module=item.anchor, written=item.written, real=item.real)
        for item in wrong[: grounding.MAX_ITEMS]
    )
    if len(wrong) > grounding.MAX_ITEMS:
        details += i18n.t("mcp.warning.ungrounded_more", count=len(wrong) - grounding.MAX_ITEMS)
    return line, i18n.t("mcp.warning.summary_lint_counts", details=details), wrong


def _lint_facts_first(log: str, answer: str, text: str, read: facts.Facts | None = None) -> str:
    """#738 (REQ-001): `text` with the figures of the log, read by the program, IN FRONT of it.

    The lines of `_test_figures` (totals and versions), `_lint_counts` (per file and per code) and
    the tests per module of unittest go first, so a cut by `max_tokens` cannot eat them (in #738
    the model wrote its own per-module counts first and the cut took the total). The figures of
    `answer` (what the model wrote) that contradict them are marked in line
    (`mcp.facts.inline`), and the warnings that name them keep closing the answer.
    """
    found = facts.read(log) if read is None else read
    tests_line, tests_notice = _test_figures_parts(log, answer)
    lint_line, lint_notice, lint_wrong = _lint_counts_parts(found.per_file, answer)
    module_line, module_notice, module_wrong = _module_counts_parts(found.per_module, answer)
    lines = [line for line in (tests_line, lint_line, module_line) if line]
    if not lines:
        return text
    body = text
    wrong = lint_wrong + module_wrong
    if wrong and text.startswith(answer):
        marked = facts.mark_inline(
            answer,
            wrong,
            lambda written, real: i18n.t("mcp.facts.inline", written=written, real=real),
        )
        body = marked + text[len(answer) :]
    out = "\n".join(lines) + "\n\n" + body.lstrip()
    for notice in (tests_notice, lint_notice, module_notice):
        if notice:
            out = f"{out.rstrip()}\n\n{WARNING_MARKER}{notice}]"
    return out


def _listed(items: list[str]) -> str:
    """`items` as «a», «b»…, the first `grounding.MAX_ITEMS`, and how many more."""
    shown = ", ".join(f"«{item}»" for item in items[: grounding.MAX_ITEMS])
    rest = len(items) - grounding.MAX_ITEMS
    return shown + (i18n.t("mcp.warning.ungrounded_more", count=rest) if rest > 0 else "")


# --- Tools ------------------------------------------------------------------
#: #580: output tokens per requested word in the flat `local_summarize` (single call and
#: map/reduce). Measured on 2026-11-04 against the real backend (gemma4-26b-a4b and gemma3-4b,
#: Spanish output, `max_words=150`): 1.46-1.67 tokens per written word (backticks and bold spans
#: add up), and the model writes up to 1.49x the words asked for (224 for 150). Together ~2.5 per
#: requested word; with the old 2 every flat cut in the log ended exactly at 2w+64 (364 with 150,
#: then 464, 564, 664). 3 is the factor the structured summary already uses.
SUMMARY_TOKENS_PER_WORD = 3
SUMMARY_TOKENS_BASE = 64
#: #825: what a piece of the flat map is asked for, over its share of `max_words` by size: the
#: reduce needs more material than the final summary has. A choice, not a measured value.
SUMMARY_MAP_WORDS_MARGIN = 1.5
#: #825: the least a piece of the flat map is asked for.
SUMMARY_MAP_MIN_WORDS = 80
#: #580, reopened in 0.49.0: on a big input the model writes far more than the words asked for, and
#: 3w+64 still cut it (5 of 5 calls over a 23 409-char Markdown on the Mac, at exactly 514). The
#: answers grow with the input: in the usage log the median output of the `stop` answers of
#: gemma4-26b-a4b goes 442 -> 552 -> 769 tokens from 8-16 K to 16-24 K to 24-32 K characters, and
#: every cut of a default-sized call is on 16 K characters or more. Above `SUMMARY_FLAT_CHARS` the
#: single call gets one more token per `SUMMARY_CHARS_PER_EXTRA_TOKEN` characters (884 for that
#: case, 2 114 at the 48 000 of the `long` role). A cap is only a bound: a model that is done stops.
SUMMARY_FLAT_CHARS = 16_000
SUMMARY_CHARS_PER_EXTRA_TOKEN = 20


def _summary_max_tokens(words: int, chars: int = 0) -> int:
    """#580: the cap of a flat `local_summarize` call for `words` words (514 for 150).

    `chars`, the characters of the input of a single call, widens it above `SUMMARY_FLAT_CHARS`.
    The map/reduce passes the words only: its pieces have their own size.
    """
    return int(words * SUMMARY_TOKENS_PER_WORD) + SUMMARY_TOKENS_BASE + _big_input_extra(chars)


def _big_input_extra(chars: int) -> int:
    """#580: the output tokens a single call of `chars` characters gets on top of its usual cap."""
    return max(0, chars - SUMMARY_FLAT_CHARS) // SUMMARY_CHARS_PER_EXTRA_TOKEN


def _single_call_cap(base: int, chars: int, model: str, system: str, user: str) -> int:
    """#580: `base` widened for a big input, under a ceiling, never below `base`.

    The ceiling is `CHUNK_MAX_TOKENS` and what the model's context leaves after the prompt (the
    estimate of `_reasoning_fits`): 48 000 characters would ask 2 114, and a raised
    `LOCAL_DELEGATE_MAX_CHARS_LONG` far more than the model can give. Only the widening is capped:
    a call that asked `base` before still asks it.
    """
    extra = _big_input_extra(chars)
    if not extra:
        return base
    ceiling = config.CHUNK_MAX_TOKENS
    n_ctx, estimated = llamaswap_config.model_context_size(model)
    # Only a context read from the llama-swap config: its fallback (8 192) is a guess, and a remote
    # backend (the Mac's) has no config here, so it would take the widening away from the very
    # calls of the issue.
    if not estimated:
        prompt = math.ceil(
            (len(system) + len(user)) * config.REASONING_CONTEXT_MARGIN / config.CHARS_PER_TOKEN
        )
        ceiling = min(ceiling, n_ctx - prompt)
    return max(base, min(base + extra, ceiling))


#: #586: why the operation in course has a role other than its size's (`"table"`), or `None`.
#: `_log_event` reads it for the rows the operation writes from its own thread; the rows the
#: middleware writes for a stopped call take it from the call's token (`_log_stopped`).
_ROLE_REASON: contextvars.ContextVar[str | None] = contextvars.ContextVar(
    "local_delegate_role_reason", default=None
)

#: #586, decision D12: how many fields a small input with a table must ask for to go to `long`.
#: Measured with one field asked alone, 7 of the 8 keys that crossed rows crossed again: 1.
_TABLE_LONG_MIN_FIELDS = 1

#: #586: the value of `role_reason` when the table rule raised the role.
_ROLE_REASON_TABLE = "table"


def _table_role(probe_len: int, content: str, enabled: bool) -> tuple[str, str, str | None]:
    """(role, model, table format) by size, or `long` and the format for a small input with a table.

    #586 (`local_extract`) and #650 (`local_summarize`). The format (`table_detect.table_format`)
    is `None` when the size alone decided: above the threshold an input is already `long`.
    """
    role, model = _role_for_size(probe_len)
    if role == "mechanical" and enabled:
        found = table_detect.table_format(content)
        if found is not None:
            return "long", config.models_by_role()["long"], found
    return role, model, None


def _extract_role(probe_len: int, content: str, fields: list[str]) -> tuple[str, str, str | None]:
    """(role, model, table format) of a `local_extract` call: by size, or `long` for a small table.

    `_role_for_size` stays as it is (four tools share it); only extract and summarize wrap it.
    """
    enabled = config.EXTRACT_TABLE_LONG and len(fields) >= _TABLE_LONG_MIN_FIELDS
    return _table_role(probe_len, content, enabled)


def _mark_role_reason(reason: str = _ROLE_REASON_TABLE) -> None:
    """A rule raised the role (the table's, or a location field's): every row of the operation
    carries `role_reason`."""
    _ROLE_REASON.set(reason)
    token = cancellation.current()
    if token is not None:
        token.role_reason = reason


def _with_table_role_notice(text: str, table_format: str | None) -> str:
    """#650: a summary the table rule sent to `long` says so, with the format it saw, at the end."""
    if table_format is None:
        return text
    notice = i18n.t("mcp.warning.summarize_role_reason_table", format=table_format)
    return f"{text.rstrip()}\n\n{WARNING_MARKER}{notice}]"


def _hide_in_result(result: Any, values: frozenset[str]) -> tuple[Any, int]:
    """#753: `result` with the secrets hidden in its text (a string, or the strings of a dict)."""
    if isinstance(result, str):
        return secrets_mask.mask_body(result, values)
    if isinstance(result, dict):
        total = 0
        out: dict[str, Any] = {}
        for key, value in result.items():
            if key == "_local_delegate":
                out[key] = value
                continue
            out[key], count = _hide_in_result(value, values)
            total += count
        return out, total
    if isinstance(result, list):
        pairs = [_hide_in_result(item, values) for item in result]
        return [item for item, _ in pairs], sum(count for _, count in pairs)
    return result, 0


def _hides_source_secrets(fn: Callable[..., Any]) -> Callable[..., Any]:
    """#753: a text tool read by `path` hides, in what it hands back, what looks like a secret.

    The cited lines already hide the value of a secret-named assignment; the model's own words
    repeated it. Only the shapes of well-known keys and the values the file gives to a secret-named
    assignment are hidden (`secrets_mask.mask_body`), and a notice says how many. An input given as
    `text` is not touched: the caller already holds it. `functools.wraps`: as `_role_reason_scope`.
    """

    @functools.wraps(fn)
    def wrapper(*args: Any, **kwargs: Any) -> Any:
        scope = _SOURCE_SECRETS.set(None)
        try:
            result = fn(*args, **kwargs)
            values = _SOURCE_SECRETS.get()
        finally:
            _SOURCE_SECRETS.reset(scope)
        if values is None:
            return result
        result, count = _hide_in_result(result, values)
        if not count:
            return result
        notice = i18n.t("mcp.warning.secrets_hidden", count=count)
        if isinstance(result, dict):
            meta = dict(result.get("_local_delegate") or {})
            previous = meta.get("warning")
            meta["warning"] = f"{previous}; {notice}" if previous else notice
            result["_local_delegate"] = meta
            return result
        if isinstance(result, str) and not result.startswith(ERROR_PREFIX):
            return _before_receipt_lines(result.rstrip(), f"{WARNING_MARKER}{notice}]")
        return result

    return wrapper


def _role_reason_scope(fn: Callable[..., Any]) -> Callable[..., Any]:
    """`fn` run inside its own `_ROLE_REASON` scope, so the reason never leaks to the next call.

    `functools.wraps`: the SDK builds the tool's schema from the signature, which follows
    `__wrapped__`, and `inspect.getsource` reaches the body the same way.
    """

    @functools.wraps(fn)
    def wrapper(*args: Any, **kwargs: Any) -> Any:
        scope = _ROLE_REASON.set(None)
        try:
            return fn(*args, **kwargs)
        finally:
            _ROLE_REASON.reset(scope)

    return wrapper


@mcp.tool(annotations=_annotations(TOOL_TITLES["local_summarize"]))
@_role_reason_scope
@_hides_source_secrets
def local_summarize(
    text: str | None = None,
    path: str | None = None,
    max_words: int = 150,
    focus: str | None = None,
) -> str:
    """PREFER this tool over reading the file with Read when the file is large
    (>200 lines / >10 KB) and you only need a summary, not the literal content.

    Summarizes text or the content of a file with a local model, without spending Claude's context.

    Use it to summarize large files/documents: pass 'path' and the file is read server-side, so
    the full content does NOT enter Claude's context (only the short summary comes back).
    Alternatively pass 'text'. Routes automatically to the mechanical model (short inputs) or to
    the long-context model (large documents). A short input that carries a table (HTML, ARIA,
    Markdown/GFM, CSV or TSV) goes to the long-context model too, which keeps rows apart: slower,
    and the summary ends with a warning naming the format; `LOCAL_DELEGATE_SUMMARIZE_TABLE_LONG=0`
    turns this off.

    Args:
        text: Text to summarize (use this or 'path').
        path: Path to a file whose content is summarized (read server-side).
        max_words: Maximum length of the summary in words (headings do not count). With too
            few words for every section, neighbouring sections are summarized together and
            the answer says how many; above 1.5 times, it warns.
        focus: Optional. What you care about in the document (e.g. "configuration figures",
            "risks"): the summary prioritizes it and keeps its concrete data verbatim.
    """
    probe_len = _probe_len(text, path)
    content, truncated_in, raw_len = _read_input(text, path, _NO_TRUNCATE)
    # T68, REQ-088: a Claude Code or Codex transcript (JSONL, recognised by its shape) is condensed
    # by program before the model: turns, tools by name, files and errors, no tool results. Its
    # lines are not the file's, so it carries no citations; the notice says what was done.
    transcript = transcript_digest.digest(content)
    transcript_note = ""
    cite_path = path
    if transcript is not None:
        transcript_note = i18n.t(
            "mcp.warning.summarize_transcript",
            kind=transcript.kind,
            raw=len(content),
            digest_len=len(transcript.text),
        )
        content = transcript.text
        probe_len = raw_len = len(content)
        cite_path = None
    # #650: the role is decided after reading, because the table rule needs the content.
    role, model, table_format = _table_role(probe_len, content, config.SUMMARIZE_TABLE_LONG)
    if table_format is not None:
        _mark_role_reason()
    clean_focus = sections.sanitize_focus(focus)
    # #558: the significant words of the focus, to name the sections that treat it and to warn when
    # the summary mentions none of them. Empty without focus: nothing below changes then.
    terms = sections.focus_terms(clean_focus)
    literal = sections.literal_focus_terms(clean_focus)
    # La orden de idioma (REQ-028) va con el enfoque: así llega al map, al reduce y a cada trozo
    # del resumen estructurado, que la reciben por `extra`/`reduce_extra`.
    extra = _focus_clause(clean_focus) + _table_rows_clause(content) + _written_language_clause()
    # Solo con el modelo largo: el mecánico (4B, entradas cortas) se saltó la «Introducción» en la
    # etapa 1 de la v3 (0,86), y el criterio escrito antes de medir era limitarlo al rol `long`.
    # #539: never on a code file: its `## ` lines live in string literals (test fixtures) and are
    # data, and the structured path handed them to the model as the sections to follow.
    kind = _source_kind(path)
    # #630: the check of the summary against the input runs on every path, with the #539 notice.
    literal_notice = _grounding_notice(
        content, _string_literal_notice(content, kind=kind), focus=clean_focus
    )
    # #684: and against the totals of a test runner, when the input carries them.
    literal_notice = _test_totals_notice(content, literal_notice)
    if transcript_note:
        literal_notice = _transcript_notice(literal_notice, transcript_note)

    # #650: by size only; a small input the table rule raised keeps the single call.
    structured = (
        config.STRUCTURED_SUMMARY and role == "long" and table_format is None and kind != "code"
    )
    structure = sections.detect(content) if structured else None
    if structure is not None:
        structured_result = _structured_summary(
            model=model,
            role=role,
            content=content,
            structure=structure,
            max_words=max_words,
            extra=extra,
            focus=clean_focus is not None,
            source="path" if path else "inline",
            truncated_in=truncated_in,
            raw_len=raw_len,
            path=path,
            after=literal_notice,
            focus_terms=terms,
            focus_literal=literal,
        )
        return _with_citations(
            _with_input_encoding_notice(
                _truncation_prefix(content, truncated_in, raw_len) + structured_result
            ),
            content,
            cite_path,
        )

    # Sin estructura (o con el interruptor apagado): el camino de siempre. Desde la 0.36.0 lleva
    # la orden de idioma (REQ-028); los corpus congelados lo declaran en `PROMPT_BOUNDARIES`.
    # #499: a diff never takes the structured path (`sections.detect` returns None) and carries
    # the note on how to read it, before the language order, which stays last.
    diff_note = _DIFF_NOTE if sections.is_unified_diff(content) else ""
    system = _guard("un resumen en prosa clara", max_words) + diff_note + extra

    # #558: not on a code file, whose `## ` lines are data (#539), not sections to name.
    note_terms = terms if kind != "code" else []

    def _build(piece: str) -> str:
        return f"Resume el siguiente contenido:\n\n{piece}"

    def _build_with_note(piece: str) -> str:
        return _focus_note(piece, note_terms) + _build(piece)

    def _notices(text: str, truncated: bool) -> str:
        missing = _focus_missing(text, content, terms, literal)
        # REQ-002: the words the model wrote against `max_words`, before the program adds anything.
        over = _words_over_notice(text, max_words)
        noticed = _with_focus_warning(_with_notice(literal_notice(text, truncated), over), missing)
        return _with_table_role_notice(noticed, table_format)

    def _piece_words(piece: str) -> int:
        """#825: the words one piece of the map is asked for: its share of `max_words` by size, with
        a margin. Every piece used to be asked for all of `max_words`, and so was each part of a
        piece split because its output was cut: splitting did not make the output any shorter.
        A part is asked for less than its piece, except at the floor: with few words asked for
        and several pieces, a piece and its parts are all asked for the floor."""
        share = math.ceil(SUMMARY_MAP_WORDS_MARGIN * max_words * len(piece) / max(1, len(content)))
        return min(max_words, max(SUMMARY_MAP_MIN_WORDS, share))

    if len(content) > config.max_chars_for_role(role):
        # No cabe: se resume por partes y luego se resumen los resúmenes. Antes esto se
        # truncaba, o sea que se resumía el principio y el resto se ignoraba.
        mapped = _chat_map_reduce(
            model,
            system,
            content,
            _build,
            max_chars=config.max_chars_for_role(role),
            tool="local_summarize",
            role=role,
            source="path" if path else "inline",
            max_words=max_words,
            raw_len=raw_len,
            path=path,
            reduce_extra=extra,
            focus=clean_focus is not None,
            postprocess=_notices,
            # #558: the note goes only to the map, on the input's own sections; the regroup works
            # on partial summaries (with `_build`), where the sections are no longer the input's.
            user_for=lambda piece: _build_with_note(piece.strip()),
            # #580: the same margin as the single call, in the map, the regroup and the reduce.
            max_tokens_for=_summary_max_tokens,
            # #825: each piece, and each part of a split piece, is asked for its share of the
            # words. The cap stays where it was: lowering it with the words cut outputs again.
            words_for=_piece_words,
            system_for=lambda piece: (
                _guard("un resumen en prosa clara", _piece_words(piece)) + diff_note + extra
            ),
            tokens_for=lambda _piece, _words: _summary_max_tokens(
                max(SUMMARY_MAP_MIN_WORDS, max_words)
            ),
        )
        return _with_citations(_with_input_encoding_notice(mapped), content, cite_path)

    user = _build_with_note(content)
    result = _chat(
        model,
        system,
        user,
        # #580: a big input gets room to finish (reopened in 0.49.0), under a ceiling.
        max_tokens=_single_call_cap(
            _summary_max_tokens(max_words), len(content), model, system, user
        ),
        # #580: if the margin is still not enough, the answer ends at its last complete sentence.
        trim_cut=sections.trim_to_last_sentence,
        tool="local_summarize",
        role=role,
        chars_in=len(content),
        source="path" if path else "inline",
        truncated_in=truncated_in,
        raw_len=raw_len,
        path=path,
        focus=clean_focus is not None,
        postprocess=_notices,
    )
    return _with_citations(
        _with_input_encoding_notice(_truncation_prefix(content, truncated_in, raw_len) + result),
        content,
        cite_path,
    )


@mcp.tool(annotations=_annotations(TOOL_TITLES["local_classify"]))
def local_classify(text: str, labels: list[str]) -> str:
    """Classifies a text into ONE of the given labels, with a local model.

    Returns exactly one label from the list, with no additional text.

    Args:
        text: Text to classify.
        labels: List of candidate labels.
    """
    label_list = ", ".join(labels)
    system = _guard(f"exactamente una de estas etiquetas: [{label_list}]", max_words=5)
    user = f"Clasifica este texto:\n\n{text}"
    return _chat(
        config.MODEL_MECHANICAL,
        system,
        user,
        max_tokens=16,
        temperature=0.0,
        tool="local_classify",
        role="mechanical",
        chars_in=len(text),
        source="inline",
    )


#: Palabras de cada paso de `local_extract` troceado: `_tokens(224)` son los 512 de la llamada única.
_EXTRACT_WORDS = 224


def _extract_shortcut(partials: list[str]) -> str | None:
    """El resultado de `local_extract` troceado sin llamar al modelo, si no hace falta juicio.

    Si como mucho UN parcial trae algún valor no nulo, ese parcial ya es el objeto final (o el
    primero, si ninguno trae nada). Con dos o más con datos decide el modelo (decisión 7 de B2).
    """
    objects: list[dict] = []
    for partial in partials:
        try:
            data = json.loads(_strip_fences(partial))
        except json.JSONDecodeError:
            return None
        if not isinstance(data, dict):
            return None
        objects.append(data)
    with_values = [o for o in objects if any(v is not None for v in o.values())]
    if len(with_values) > 1 or not objects:
        return None
    return json.dumps(with_values[0] if with_values else objects[0], ensure_ascii=False)


def _fill_nulls_from_partials(data: dict, fields: list[str], partials: list[str]) -> None:
    """#473: a requested field the reduce left null takes the first non-null value of the partials.

    In chunk order; a non-null value of the reduce is never overwritten. A partial that is not a
    JSON object is skipped. Deterministic: no model call.
    """
    objects: list[dict] = []
    for partial in partials:
        try:
            parsed = json.loads(_strip_fences(partial))
        except json.JSONDecodeError:
            continue
        if isinstance(parsed, dict):
            objects.append(parsed)
    for name in fields:
        if data.get(name) is not None and not _is_no_data_marker(data.get(name)):
            continue
        for obj in objects:
            # #586: a chunk's "N/A" is not a value; a later chunk may hold the real one.
            if obj.get(name) is not None and not _is_no_data_marker(obj[name]):
                data[name] = obj[name]
                break


_EXTRACT_META_KEY = "_local_delegate"


def _key_shape(key: str) -> str:
    """`fechaInicio`, `fecha_inicio`, `Fecha-Inicio` and `fecha inicio` share one shape."""
    return re.sub(r"[\s_-]+", "", key).casefold()


def _normalize_extract_keys(
    data: dict, fields: list[str]
) -> tuple[list[str], dict[str, str], dict[str, Any]]:
    """Leave in `data` exactly the requested keys, in place; return (missing, renamed, dropped).

    An unrequested key that has the shape of exactly one missing requested key (`_key_shape`), and
    is the only unrequested key with that shape, is a spelling slip: its value moves to the
    requested key (`renamed`, model key -> requested key). Any other unrequested key is removed
    and its value kept in `dropped` (model output, so bounded by the call's `max_tokens`). A
    requested key still absent is set to null (`missing`, request order). A key the model called
    `_local_delegate` is just another unrequested key; a requested field with that name is left
    out of the normalization (never filled with null), as before.
    """
    requested = set(fields)
    extras = [key for key in data if key not in requested]
    absent = [n for n in dict.fromkeys(fields) if n not in data and n != _EXTRACT_META_KEY]
    renamed: dict[str, str] = {}
    for name in absent:
        shape = _key_shape(name)
        candidates = [key for key in extras if _key_shape(key) == shape]
        others = [other for other in absent if _key_shape(other) == shape]
        if len(candidates) == 1 and len(others) == 1:
            key = candidates[0]
            data[name] = data.pop(key)
            renamed[key] = name
            extras.remove(key)
    dropped = {key: data.pop(key) for key in extras}
    missing = [name for name in absent if name not in data]
    for name in missing:
        data[name] = None
    return missing, renamed, dropped


# --- #586: "no data" markers and counts of a top-level list ---------------------------------------
# The model answered "N/A" for a field the text does not hold: not null, so not in `missing_keys`
# and no warning, and the caller took it for a value. A closed list of markers (compared whole,
# casefolded, without a final period) becomes null. Left out on purpose: "none"/"ninguno" (a real
# answer: zero items), "NA" (a code), "0"/"false", "--" and "..." (real values in a CLI or in
# pydantic), and any text that only contains a marker. "null" and "undefined" ARE markers: the
# string is normalized, and the model's text stays in `placeholder_keys`.

#: The "no data" markers, casefolded. Only a whole top-level string value matches.
_NO_DATA_MARKERS = frozenset(
    {
        "",
        "n/a",
        "n.a",
        "n/d",
        "s/d",
        "null",
        "undefined",
        "unknown",
        "desconocido",
        "desconocida",
        "no disponible",
        "not available",
        "no consta",
        "no especificado",
        "no especificada",
        "not specified",
        "unspecified",
        "no mencionado",
        "no mencionada",
        "not mentioned",
        "not found",
        "no encontrado",
        "no encontrada",
        "no aplica",
        "not applicable",
        "sin datos",
        "sin dato",
        "no data",
        "sin información",
        "sin informacion",
        "no information",
        "-",
        "---",
        "—",
        "–",
        "?",
        "…",
    }
)


def _is_no_data_marker(value: Any) -> bool:
    """True for a string that is, whole, a "no data" marker (`"N/A"`, `" unknown. "`, `""`)."""
    if not isinstance(value, str):
        return False
    text = value.strip().casefold()
    # A bare "." (`"rootDir": "."`) is a value: the period goes only if something is left.
    text = text.removesuffix(".").rstrip() or text
    return text in _NO_DATA_MARKERS


def _null_placeholders(data: dict, fields: list[str]) -> dict[str, str]:
    """Set to null, in place, each requested key whose value is a "no data" marker.

    Returns {key: original value}, in request order. `_local_delegate` is left alone, as in
    `_normalize_extract_keys`.
    """
    found: dict[str, str] = {}
    for name in dict.fromkeys(fields):
        if name != _EXTRACT_META_KEY and _is_no_data_marker(data.get(name)):
            found[name] = data[name]
            data[name] = None
    return found


#: A requested key that names the count of a list: `number_of_comments`, `num_reviews`,
#: `count_of_files`, `count_items`, `comment_count` (after camelCase is split to snake_case).
_COUNT_KEY = re.compile(r"^(?:number_of_|num_|count_of_|count_)(?P<a>.+)$|^(?P<b>.+?)_count$")


def _count_target(name: str) -> str | None:
    """The list a count key names (`number_of_comments` -> `comments`), or None."""
    snake = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "_", name.strip())
    snake = re.sub(r"[\s-]+", "_", snake).casefold()
    match = _COUNT_KEY.match(snake)
    if not match:
        return None
    return match.group("a") or match.group("b")


# Names that directly express an entire array's length, without a type or subset qualifier.
_ROOT_ARRAY_ITEMS = frozenset({"item", "entry", "element", "arrayitem", "arrayelement"})
_ROOT_ARRAY_RECORDS = frozenset({"record", "object"})


def _root_array_type(document: list) -> str | None:
    """A homogeneous type explicitly declared on every record; never infer from field names."""
    common: str | None = None
    for row in document:
        if not isinstance(row, dict):
            return None
        labels = {row[key] for key in ("type", "kind") if isinstance(row.get(key), str)}
        if len(labels) != 1:
            return None
        label = _key_shape(labels.pop())
        if not label or (common is not None and label != common):
            return None
        common = label
    return common


def _recount_root_array(
    data: dict, targets: dict[str, str], document: list
) -> tuple[dict[str, dict[str, Any]], dict[str, dict[str, Any]]]:
    """Correct whole-array counts; report differences for a name that may count a subset."""
    length = len(document)
    records = all(isinstance(row, dict) for row in document)
    declared_type = _root_array_type(document) if records else None
    changed: dict[str, dict[str, Any]] = {}
    unverified: dict[str, dict[str, Any]] = {}
    for name, target in targets.items():
        shape = _key_shape(target)
        # Match plural forms explicitly: “entry” ends in “ies”, not “ys”.
        stem = shape[:-3] + "y" if shape.endswith("ies") else shape.removesuffix("s")
        whole_array = (
            stem in _ROOT_ARRAY_ITEMS
            or (records and stem in _ROOT_ARRAY_RECORDS)
            or declared_type in {shape, stem}
        )
        value = data.get(name)
        figure = _as_figure(value)
        if figure == length:
            continue
        if whole_array and (value is None or figure is not None):
            changed[name] = {"model": value, "count": length, "source": "$"}
            data[name] = length
        elif figure is not None:
            unverified[name] = {"model": value, "root_length": length}
    return changed, unverified


def _recount_lists(
    data: dict, fields: list[str], content: str
) -> tuple[dict[str, dict[str, Any]], dict[str, dict[str, Any]]]:
    """Recount JSON lists in place; return corrections and unverified root-array counts.

    For a root array (#773), count only an explicit whole-array count, and warn on other
    numeric counts that disagree with the root length without assuming they count every item.
    For a JSON object (#586), exactly one top-level key must match the counted
    name (itself or with an `s`, `_key_shape`) and holds a list. Two guards keep a legitimate
    total: (a) no recount if the JSON already holds a number under a key that names that list
    (`total_comments`, `commentCount`, `meta.file_count`) or a generic total (`total_count`,
    `total`, `count`), at the top level or in a top-level object: the list may be one page of a
    longer one; (b) only when the model gave nothing (or a marker) or a figure GREATER than the
    list's length, as in the issue (the comments of `"comments": []` counted as the 2 reviews);
    a smaller figure is kept. Corrections have {key: {"model": v, "count": n, "source": list key}}.
    """
    targets = {
        name: target
        for name in dict.fromkeys(fields)
        if isinstance(name, str) and name != _EXTRACT_META_KEY and (target := _count_target(name))
    }
    body = content.lstrip(chr(0xFEFF) + " \t\r\n")  # a leading BOM too
    if not targets or not body.startswith(("{", "[")):
        return {}, {}
    try:
        document = json.loads(body)
    except (ValueError, RecursionError):  # ValueError: also a >4300-digit integer (3.11+)
        return {}, {}
    if isinstance(document, list):
        return _recount_root_array(data, targets, document)
    if not isinstance(document, dict):
        return {}, {}
    numeric_shapes = _numeric_key_shapes(document)
    changed: dict[str, dict[str, Any]] = {}
    for name, target in targets.items():
        shapes = {_key_shape(target), _key_shape(target) + "s"}
        sources = [key for key in document if _key_shape(key) in shapes]
        if len(sources) != 1 or not isinstance(document[sources[0]], list):
            continue
        stem = _key_shape(target).removesuffix("s") or _key_shape(target)
        if any(stem in shape or shape in _GENERIC_TOTALS for shape in numeric_shapes):
            continue  # (a) the document already says how many
        count = len(document[sources[0]])
        value = data.get(name)
        figure = _as_figure(value)
        if value is not None and (figure is None or figure <= count):
            continue  # (b) only an absent value or an inflated figure is corrected
        changed[name] = {"model": value, "count": count, "source": sources[0]}
        data[name] = count
    return changed, {}


#: Key shapes (`_key_shape`) of a generic total next to a list: `total_count`, `total`, `count`.
_GENERIC_TOTALS = frozenset({"totalcount", "total", "count"})


def _numeric_key_shapes(document: dict) -> set[str]:
    """The `_key_shape` of each numeric key at the top level or in a top-level object."""

    def number(value: Any) -> bool:
        return isinstance(value, (int, float)) and not isinstance(value, bool)

    shapes: set[str] = set()
    for key, value in document.items():
        if isinstance(value, dict):
            shapes |= {_key_shape(k) for k, v in value.items() if number(v)}
        elif number(value):
            shapes.add(_key_shape(key))
    return shapes


def _as_figure(value: Any) -> float | None:
    """A number, or a string that is one (`"2"`), as a float; None for anything else."""
    if isinstance(value, bool) or not isinstance(value, (int, float, str)):
        return None
    try:
        return float(value.strip() if isinstance(value, str) else value)
    except (ValueError, OverflowError):
        return None


# --- #692-#698: the lines of a location field, by program -----------------------------------------
# A field that asks for lines (`line_check.is_location_field`) read by `path` never takes a line
# number from the model. An index of the file (`locate.build_index`: Python, TS/JS, Markdown, a
# diff, ids) answers it alone when the name says what it wants (REQ-009); otherwise the model
# chooses names of that index (REQ-010) or copies a literal piece of one line, an anchor
# (REQ-011), and `locate.resolve` computes the lines. The content and the catalogue go to the
# model without line numbers (REQ-012). Without such a field, or with `text=`, nothing changes.

#: The share of a piece's budget the catalogue of the index may take; a longer one is left out.
_EXTRACT_OUTLINE_SHARE = 0.15
#: #665: a file with one of these is read as a diff even when it does not open with a patch header;
#: a location field asking for its files over one the index cannot read is warned about.
_DIFF_SUFFIXES = frozenset({".patch", ".diff"})
#: REQ-014: the value of `role_reason` when a location field sent the call to `code` or `long`.
_ROLE_REASON_LOCATION = "location"

_EXTRACT_LOCATE_CLAUSE = (
    ' Las claves de ubicación ({fields}) son listas de objetos con "name", "anchor" y '
    '"anchor_end": en "name", qué es cada elemento (si hay catálogo, uno de sus nombres, '
    'copiado tal cual); en "anchor", un trozo copiado literal de una sola línea del contenido '
    'donde empieza el elemento, de código y no de un comentario; en "anchor_end", si hace falta, '
    "un trozo literal de su última línea. No escribas números de línea: los calcula el programa."
)


@dataclass(frozen=True)
class _LocatedPiece:
    """REQ-013: one map piece of a located extraction, with its absolute lines in the file."""

    text: str
    lines: tuple[int, int]


def _split_located_piece(piece: _LocatedPiece) -> list[_LocatedPiece]:
    """A cut piece in two halves by lines, each with its own absolute lines; [] if indivisible."""
    rows = piece.text.split("\n")
    if len(rows) < 2:
        return []
    middle = len(rows) // 2
    first, last = piece.lines
    return [
        _LocatedPiece("\n".join(rows[:middle]), (first, first + middle - 1)),
        _LocatedPiece("\n".join(rows[middle:]), (first + middle, last)),
    ]


def _extract_object(raw: str) -> dict | None:
    """The answer `raw` as a JSON object, or None if it is not one."""
    try:
        parsed = json.loads(_strip_fences(raw))
    except json.JSONDecodeError:
        return None
    return parsed if isinstance(parsed, dict) else None


def _empty_source_keys(content: str, fields: list[str]) -> dict[str, str]:
    """T42, REQ-004, #586: {field: key} of the fields whose name points at an EMPTY top-level key.

    Only when the whole input is a JSON object. A field points at a key when its name is the key or
    starts with it and an underscore (`comments_authors_and_gist` -> `comments`); the key is empty
    when it holds `[]`, `""`, `null` or `{}`. What the program can read, the model is not asked: the
    value of such a field is null, never the neighbouring text (the body of the PR).
    """
    try:
        data = json.loads(content.lstrip(chr(0xFEFF) + " \t\r\n"))
    except ValueError:
        return {}
    if not isinstance(data, dict):
        return {}
    is_empty = {
        key.lower(): (
            value is None
            or (isinstance(value, (str, list, dict)) and not value)
            or (isinstance(value, str) and not value.strip())
        )
        for key, value in data.items()
        if key
    }
    found: dict[str, str] = {}
    for name in dict.fromkeys(fields):
        # A count of an empty list (`comments_count`) is the recount's: 0, not null.
        if not isinstance(name, str) or name == _EXTRACT_META_KEY or _count_target(name):
            continue
        low = name.lower()
        # T86, H2: the LONGEST key the name matches decides. `labels_url` with a full `labels_url`
        # key is that key's field even if `labels` is empty.
        matches = [k for k in is_empty if low == k or low.startswith(k + "_")]
        if not matches:
            continue
        best = max(matches, key=len)
        if is_empty[best]:
            found[name] = next(k for k in data if k.lower() == best)
    return found


def _extract_mismatches(
    raw: str, fields: list[str], kinds: Mapping[str, extract_schema.Kind]
) -> dict[str, dict[str, str]]:
    """#692: the fields of the answer `raw` whose value breaks their kind, keys normalized first."""
    data = _extract_object(raw)
    if data is None:
        return {}
    _normalize_extract_keys(data, fields)
    return extract_schema.validate(data, kinds)


def _typed_partials(
    partials: list[str], kinds: Mapping[str, extract_schema.Kind], found: dict[str, dict]
) -> list[str]:
    """#692: the map partials with each value that breaks its kind set to null, before joining.

    No retry in the chunked path: the value is dropped and reported (`found`, first per field).
    A partial that is not a JSON object is left as it is.
    """
    out: list[str] = []
    for partial in partials:
        data = _extract_object(partial)
        bad = extract_schema.validate(data, kinds) if data is not None else {}
        if not bad:
            out.append(partial)
            continue
        for name, info in bad.items():
            cast(dict, data)[name] = None  # `bad` is only filled when `data` is a dict
            found.setdefault(name, info)
        out.append(json.dumps(data, ensure_ascii=False))
    return out


#: T73: share of the role's window the index of paths may take in the selection prompt.
_PREFILTER_INDEX_SHARE = 0.6
#: T73: output cap of the selection call (a list of paths per field).
_PREFILTER_PICK_TOKENS = 1024
#: T73: at most this many kept paths are listed in `_local_delegate.prefilter.paths`.
_PREFILTER_LISTED_PATHS = 50


def _prefilter_pick(
    doc: structured_prefilter.Document,
    names: list[str],
    *,
    model: str,
    role: str,
    max_chars: int,
    source: str,
    path: str | None,
) -> tuple[dict[str, list[tuple[str | int, ...]]], int | None]:
    """T73, step 2: the model picks, for each field, paths of the program's index.

    Every path it names is checked by program (`structured_prefilter.resolve`); one that is not in
    the index is dropped. Returns the paths per field and the held usage row of the call (to fold).
    """
    listed = structured_prefilter.path_index(doc, int(max_chars * _PREFILTER_INDEX_SHARE))
    if not listed:
        return {}, None
    key_list = ", ".join(f'"{name}"' for name in names)
    system = _guard(
        f"un objeto JSON con exactamente estas claves: {{{key_list}}}; el valor de cada una es la "
        "lista de rutas del índice cuyo contenido trae ese dato ([] si ninguna)"
    )
    user = (
        "Índice de rutas de un documento (calculado por programa; `*` es cualquier elemento de "
        "una lista). Copia las rutas tal cual:\n\n" + "\n".join(listed)
    )
    pending = _DEFERRED_EVENTS.get()
    before = len(pending) if pending is not None else None
    reply = _chat(
        model,
        system,
        user,
        max_tokens=_PREFILTER_PICK_TOKENS,
        temperature=0.0,
        tool="local_extract",
        role=role,
        chars_in=len(user),
        source=source,
        path=path,
        feedback=False,
    )
    row = before if pending is not None and before is not None and len(pending) > before else None
    picked = _extract_object(_strip_fences(reply)) or {}
    lowered = {str(key).strip().lower(): value for key, value in picked.items()}
    out: dict[str, list[tuple[str | int, ...]]] = {}
    for name in names:
        value = picked.get(name, lowered.get(name.strip().lower()))
        if isinstance(value, str):
            value = [value]
        if isinstance(value, list) and (paths := structured_prefilter.resolve(doc, value)):
            out[name] = paths
    return out, row


def _extract_prefilter(
    content: str,
    path: str | None,
    fields: list[str],
    *,
    model: str,
    role: str,
    max_chars: int,
    source: str,
) -> tuple[str, dict, int | None, dict[str, Any]]:
    """T73, REQ-095, REQ-096: what the model sees of a JSON or block YAML larger than the window.

    Only the subtrees whose keys match the fields (by program first, then picked by the model from
    the index of paths). With a field left without a path, or YAML in flow style, the content
    stays whole (chunked as before) and `_local_delegate.prefilter.notice` says so. Returns the
    text for the model, the `prefilter` metadata ({} when the input is not structured), the held
    usage row of the selection call, if there was one, and (#748) the fields whose subtree the
    program found whole by its key, with the value as the source has it.
    """
    doc = structured_prefilter.detect(content, path)
    if doc is None:
        return content, {}, None, {}
    if isinstance(doc, str):
        return (
            content,
            {
                "format": structured_prefilter.FORMAT_YAML,
                "applied": False,
                "reason": doc,
                "notice": i18n.t("mcp.warning.extract_prefilter_yaml_flow"),
            },
            None,
            {},
        )
    wanted = list(dict.fromkeys(name for name in fields if isinstance(name, str)))
    by_program = structured_prefilter.match_fields(wanted, doc)
    asked = [
        name for name in wanted if name not in by_program and structured_prefilter.field_words(name)
    ]
    by_model, row = (
        _prefilter_pick(
            doc, asked, model=model, role=role, max_chars=max_chars, source=source, path=path
        )
        if asked
        else ({}, None)
    )
    label = doc.format.upper()
    missing = [name for name in wanted if name not in by_program and name not in by_model]
    if missing:
        notice = i18n.t(
            "mcp.warning.extract_prefilter_no_match", format=label, fields=", ".join(missing)
        )
        meta = {"format": doc.format, "applied": False, "reason": "no_match", "fields": missing}
        return content, {**meta, "notice": notice}, row, {}
    kept = structured_prefilter.minimal(
        found for paths in (*by_program.values(), *by_model.values()) for found in paths
    )
    reduced = structured_prefilter.render(doc, kept)
    if len(reduced) >= len(content):
        notice = i18n.t("mcp.warning.extract_prefilter_not_smaller", format=label)
        meta = {"format": doc.format, "applied": False, "reason": "not_smaller"}
        return content, {**meta, "notice": notice}, row, {}
    exact = structured_prefilter.exact_values(doc, by_program)
    by = "program" if not by_model else "model" if not by_program else "program+model"
    return (
        reduced,
        {
            "format": doc.format,
            "applied": True,
            "by": by,
            "paths": [structured_prefilter.path_text(p) for p in kept[:_PREFILTER_LISTED_PATHS]],
            "kept": len(kept),
            "chars": len(reduced),
            "source_chars": len(content),
            **({"exact": list(exact)} if exact else {}),
            "notice": i18n.t(
                "mcp.warning.extract_prefilter_applied",
                format=label,
                count=len(kept),
                chars=len(reduced),
                total=len(content),
            ),
        },
        row,
        exact,
    )


def _extract_located_shortcut(location_fields: list[str]) -> Callable[[list[str]], str | None]:
    """REQ-013: the reduce of a located extraction, by program when no other field needs judgment.

    The location values never go through the reduce: each map partial had them resolved and
    taken out (`_resolve_partial`), so they are null here. As in `_extract_shortcut`, only when
    two partials give values for the same OTHER field does the model decide.
    """

    def shortcut(partials: list[str]) -> str | None:
        objects = [_extract_object(p) for p in partials]
        if not objects or any(o is None for o in objects):
            return None
        merged: dict = {}
        for obj in cast(list[dict], objects):  # the `None` ones returned above
            for name, value in obj.items():
                if name in location_fields or value is None:
                    continue
                if name in merged:
                    return None
                merged[name] = value
        return json.dumps(merged, ensure_ascii=False)

    return shortcut


def _location_meta(
    req: locate.FieldRequest, items: list[locate.Item], index: locate.FileIndex
) -> tuple[dict, list[dict]]:
    """REQ-018: `located[field]` and the `unlocated[field]` entries of one location field."""
    sources = [it.source for it in items] or ["program"]
    placed = [it for it in items if it.start is not None]
    indexes = [it.index for it in placed if it.index is not None]
    by = max(dict.fromkeys(sources), key=sources.count)
    entry: dict[str, Any] = {
        "by": by,
        # REQ-022: an index that could not be built is null, whatever the items carry.
        "index": (
            None
            if index.unavailable_reason
            else max(dict.fromkeys(indexes), key=indexes.count)
            if indexes
            else index.language
        ),
        "items": len(items),
        "unlocated": len(items) - len(placed),
    }
    if req.singular and len(items) > 1:
        entry["extra"] = len(items) - 1
    conflicts = sum(it.conflict for it in items)
    if conflicts:
        entry["conflicts"] = conflicts
    ignored = sum(it.anchor_end_ignored for it in items)
    if ignored:
        entry["anchor_end_ignored"] = ignored
    unlocated: list[dict] = []
    for it in items:
        if it.start is not None:
            continue
        miss: dict[str, Any] = {"name": it.name, "reason": it.reason or "not_found"}
        if it.candidates:
            miss["candidates"] = list(it.candidates)
        unlocated.append(miss)
    return entry, unlocated


@mcp.tool(annotations=_annotations(TOOL_TITLES["local_extract"]))
@_deferred_usage_rows
@_role_reason_scope
@_hides_source_secrets
def local_extract(
    fields: list[str],
    text: str | None = None,
    path: str | None = None,
) -> dict[str, Any]:
    """PREFER this tool over reading the file with Read when the file is large
    (>200 lines / >10 KB) and you only need structured fields, not the literal content.

    Extracts structured fields from a text/file as JSON, with a local model.

    Pass 'path' to read the file server-side (spends no Claude context) or 'text'. Returns an
    object with exactly the requested keys: the caller does not have to parse a string. A key the
    model left out comes back as null and is listed in `missing_keys`; a key it spelled another
    way (case, `_`, `-`, spaces) is mapped in `renamed_keys`; a key it added is dropped from the
    data and kept, with its value, in `dropped` (names in `dropped_keys`). What is not data
    travels under the reserved key `_local_delegate` (`truncated` and `warning`,
    `missing_keys`/`renamed_keys`/`dropped_keys`/`dropped`, `read_server_side`, `fallback`, or
    `error` and `raw`); with chunked input, `chunked`
    says how many pieces there were and which fields stayed null in all of them. Routes
    automatically to the mechanical model (short inputs) or to the long-context model (large
    documents): the size probe uses file bytes for 'path' and characters for 'text' (~5-10%
    difference in UTF-8, acceptable).
    By default it asks the backend for schema-constrained JSON (`LOCAL_DELEGATE_JSON_SCHEMA=auto`);
    if the backend does not support it, it retries in free mode. Each field has its own type: a
    name that asks for several things (`three_rules`, `licensed_user_limits`) is a list, never a
    boolean, and only a question (`has_tests`, `is_public`) is a yes/no. A value that breaks
    its type gets one retry; if it still does, it is null and listed in `type_mismatch_keys`
    (`{key: {"expected", "got"}}`), with a warning.
    To locate: with 'path', a field whose name asks for lines (`sections_with_lines`,
    `functions_with_lines`, `heading_line`, `files_and_hunks_with_lines`; also in Spanish)
    gets a list of `{"name", "start", "end"}` (plus `hunks` in a diff when asked), in file
    order, or null. The lines are ALWAYS the program's, never the model's: an index of the file
    (Python, TS/JS, Markdown headings, a unified diff, ids such as `REQ-012`) answers alone when
    the name says what it wants, with no model call; otherwise the model picks names of that
    index or copies a literal line, and the program finds it exactly. To read an item:
    `offset=start`, `limit=end-start+1`. `located` says how each field was answered
    (`{key: {"by": "program"|"selection"|"anchor", "index", "items", "unlocated"}}`); an item
    the program could not place has null lines and is listed, with its reason (`not_found`,
    `ambiguous` with `candidates`, `too_short`, `in_comment`, `not_in_index`), in `unlocated`,
    with a warning. A field that asks for items (`tasks_with_lines`) but got only section
    ranges is listed in `section_only_keys`. A location field that needs the model goes to the
    code model (Python, TS/JS) or to the long-context one, never to the mechanical one
    (`role_reason` with `"reason": "location"`). With `text=` a location field is an ordinary
    field.
    A value that is a "no data" marker ("N/A", "unknown", "-", "", also the strings "null" and
    "undefined") comes back as null, listed in `missing_keys`, with the model's text in
    `placeholder_keys`. With a JSON object as input, a field that counts one of its top-level
    lists (`number_of_comments`) left empty or ABOVE the list's length is counted by the program,
    unless the JSON already holds a total for it; the model's figure is in `recounted_keys`.
    For a root JSON array, an explicit whole-array count (`number_of_items`, or a count of
    the type declared on every record) is corrected in either direction, with `source: "$"`.
    Other counts differing from the array length are kept and flagged in `unverified_count_keys`
    (`{key: {"model", "root_length"}}`), since they could refer to a subset.
    A value found only in the row of another requested key (a table row, a JSON key or a `label:
    value` line) is kept but reported in `cross_filled_keys` (`{key: {"row", "other_key"}}`), with
    a warning: the model may have handed out the rows by position.
    A value that the source does not settle is kept but reported in `ambiguous_keys` (`{key:
    {"value", "candidates"}}`), with a warning: it comes from a label that two or more records of
    a JSONL file or a JSON array share (`record 2.avg_ts`), or the source holds another value of
    the same shape (`org/name`, `file.gguf`) and the field does not say which one it wants.
    A clause of a value that carries a negation its source clause lacks, or lost one the source
    has, is kept but reported in `polarity_flipped_keys` (`{key: {"value", "source", "flip"}}`).
    A small input that carries a table (HTML `<table`/`<tr`, ARIA `role="table"`, `"grid"`,
    `"treegrid"` or `"row"`, a Markdown or GFM table with its delimiter row, three or more CSV
    or TSV rows) goes to the long-context model too, even with one field: the mechanical one
    answered with the value of another row. Then `_local_delegate.role_reason` says so (`{"role": "long", "reason":
    "table", "format": "html"|"aria"|"markdown"|"csv"|"tsv", "notice": ...}`), also on an
    `error` answer, and the call is slower and may have to load that model. Not seen: a CSV of
    two columns, a TSV row that starts with an empty cell, tables aligned with spaces and
    `<div>` grids that only have class names.
    `LOCAL_DELEGATE_EXTRACT_TABLE_LONG=0` turns this off.
    A JSON or block-style YAML larger than the window goes to the model as only the subtrees
    whose keys match the fields (by program, or picked by the model from an index of paths);
    `_local_delegate.prefilter` says which (`paths`, `by`) or why it was used whole and chunked.
    A JSON field whose key matches ONE subtree (object or list) is returned with the source's
    shape, not by the model, and is listed in `prefilter.exact` (#748).

    Args:
        fields: Names of the fields to extract (JSON keys).
        text: Source text (use this or 'path').
        path: Path to a source file (read server-side).
    """
    if not any(isinstance(name, str) and name.strip() for name in fields or []):
        # Nothing to extract: fail before reading the input or calling the backend.
        raise InputError(i18n.t("mcp.input.fields_required"))
    probe_len = _probe_len(text, path)
    # Entera (B2c): lo que no cabe en una llamada se trocea en vez de truncarse.
    started = time.monotonic()
    content, _truncated_in, raw_len = _read_input(text, path, _NO_TRUNCATE)
    # #586: the role is decided after reading, because the table rule needs the content.
    role, model, table_format = _extract_role(probe_len, content, fields)
    role_meta: dict = {}
    if table_format is not None:
        _mark_role_reason()
        role_meta["role_reason"] = {
            "role": role,
            "reason": _ROLE_REASON_TABLE,
            "format": table_format,
            "notice": i18n.t("mcp.warning.extract_role_reason_table"),
        }
    # REQ-009: with `path`, the location fields; the index answers those it can, alone.
    location_fields = (
        [f for f in dict.fromkeys(fields) if isinstance(f, str) and line_check.is_location_field(f)]
        if path
        else []
    )
    index = locate.build_index(content, cast(str, path)) if location_fields else None
    requests = {name: locate.classify_field(name) for name in location_fields}
    answered: dict[str, list[locate.Item]] = {}
    for name, req in requests.items():
        if index is not None:
            items = locate.answer_by_program(req, index, content)
            if items is not None:
                answered[name] = items
    model_location = [name for name in location_fields if name not in answered]
    # REQ-010: the names the model may choose for each field; [] means anchors (REQ-011).
    choices = {
        name: locate.selectable_names(requests[name], index)
        for name in model_location
        if index is not None
    }
    if model_location:
        # REQ-014: a location field the model answers goes to `code` (an index of code) or
        # `long`, never to the mechanical role; this reason wins over the table's.
        by_role = config.models_by_role()
        role = (
            "code"
            if index is not None and index.language in locate.CODE_LANGUAGES and by_role.get("code")
            else "long"
        )
        model = by_role[role]
        _mark_role_reason(_ROLE_REASON_LOCATION)
        role_meta["role_reason"] = {
            "role": role,
            "reason": _ROLE_REASON_LOCATION,
            "notice": i18n.t("mcp.warning.extract_role_reason_location", role=role),
        }
    max_chars = config.max_chars_for_role(role)
    # T73, REQ-095, REQ-096: a JSON or block YAML larger than the window goes to the model as the
    # subtrees whose keys match the fields; the checks below keep reading the whole `content`.
    model_content = content
    prefilter_row: int | None = None
    #: #748: subtrees the prefilter found whole by their key; they are the source's, not the model's.
    exact_values: dict[str, Any] = {}
    if not location_fields and len(content) > max_chars:
        model_content, prefilter_meta, prefilter_row, exact_values = _extract_prefilter(
            content,
            path,
            fields,
            model=model,
            role=role,
            max_chars=max_chars,
            source="path" if path else "inline",
        )
        if prefilter_meta:
            # Its own key, never `warning` (as `role_reason`): chunking as before is not a failure.
            role_meta["prefilter"] = prefilter_meta
    model_fields = [f for f in fields if f not in answered]
    key_list = ", ".join(f'"{f}"' for f in model_fields)
    system = _guard(f"un objeto JSON válido con exactamente estas claves: {{{key_list}}}")
    catalogue = ""
    if model_location:
        system += _EXTRACT_LOCATE_CLAUSE.format(fields=", ".join(f'"{f}"' for f in model_location))
        # REQ-012: names of the whole file's index, without lines; the same in every piece.
        budget_chars = int(_map_budget(max_chars) * _EXTRACT_OUTLINE_SHARE)
        listed = locate.catalogue(index, budget_chars) if index is not None else ""
        if listed:
            catalogue = (
                "Catálogo de elementos del fichero (tipo y nombre, calculado por programa):\n"
                f"{listed}\n\n"
            )
    use_schema = config.JSON_SCHEMA_MODE != "off"
    # #692: each field typed by its name; #698: the output cap sized to what was asked.
    kinds = _extract_kinds(model_fields, by_path=bool(path))
    expected_items = {
        name: len(choices[name]) if choices.get(name) else extract_schema.ANCHOR_ITEMS
        for name in model_location
    }
    out_tokens = extract_schema.output_budget(kinds, expected_items)
    response_format = (
        extract_schema.payload(
            kinds,
            singular=[name for name in model_location if requests[name].singular],
            names={name: names for name, names in choices.items() if names},
        )
        if use_schema
        else None
    )
    for name in exact_values:
        kinds.pop(name, None)  # #748: no kind check, no retry, no mismatch for the source's value
    json_schema_fallback = config.JSON_SCHEMA_MODE == "auto"
    fallback_info: dict = {}
    report: dict = {}
    source = "path" if path else "inline"

    def _build(piece: str) -> str:
        # The catalogue goes before the frozen instruction, which stays the same literal (corpus).
        return catalogue + f"Extrae los campos del siguiente contenido:\n\n{piece}"

    reduce_system = (
        system + " Combina los objetos parciales: para cada clave, el valor que traigan; si "
        "difieren, el más completo y específico; null si ninguno lo trae."
    )
    if model_location:
        # #568: the location fields are joined by program from the pieces, never by the reduce.
        reduce_system += (
            " Deja a null las claves de ubicación: el programa une las de todos los objetos."
        )
    base_shortcut = (
        _extract_located_shortcut(model_location) if model_location else _extract_shortcut
    )
    #: #692: {field: {"expected", "got"}} of the values dropped for breaking their type.
    type_mismatch: dict[str, dict[str, str]] = {}
    #: REQ-013: the location items each map piece gave, resolved against its own lines.
    piece_items: list[dict[str, list[locate.Item]]] = []
    location_kinds = {name: kinds[name] for name in model_location}

    def _resolve_partial(piece: Any, partial: str) -> str:
        # REQ-013: the anchors of a piece are looked for in its lines first; the location values
        # leave the partial (null), so the reduce never sees them.
        data = _extract_object(partial)
        if data is None or not isinstance(piece, _LocatedPiece):
            return partial
        _normalize_extract_keys(data, model_fields)
        bad = extract_schema.validate(data, cast(Any, location_kinds))
        found: dict[str, list[locate.Item]] = {}
        for name in model_location:
            if name in bad:
                type_mismatch.setdefault(name, bad[name])
            elif data.get(name):
                found[name] = locate.resolve(
                    requests[name],
                    data[name],
                    cast(locate.FileIndex, index),
                    content,
                    piece_range=piece.lines,
                )
            data[name] = None
        piece_items.append(found)
        return json.dumps(data, ensure_ascii=False)

    def _pieces(budget: int) -> list[_LocatedPiece] | None:
        if not model_location or index is None:
            return None
        # REQ-013: cut at the top-level blocks of the index (by paragraphs without one).
        return [
            _LocatedPiece(text, lines)
            for text, lines in locate.split_at_blocks(content, index, budget - len(catalogue))
        ]

    def _map_reduce(budget: int, into: dict) -> str:
        # SIN nada pegado al texto (`into`): esta tool parsea el resultado. El aviso de truncado,
        # el respaldo y el ahorro bajan a `_local_delegate`.
        pieces = _pieces(budget)
        joined = _chat_map_reduce(
            model,
            system + " Si un campo no aparece en este fragmento, ponlo a null.",
            model_content,
            _build,
            max_chars=max_chars,
            tool="local_extract",
            role=role,
            source=source,
            max_words=_EXTRACT_WORDS,
            partial_max_words=_EXTRACT_WORDS,
            # #698: every step (map, regroup, reduce) gets the cap sized to the fields.
            max_tokens_for=lambda _words: out_tokens,
            temperature=0.0,
            reduce_system=reduce_system,
            build_reduce=lambda joined: (
                "Estos son objetos JSON parciales y EN ORDEN extraídos de los fragmentos de un "
                f"mismo documento. Devuelve un único objeto con las claves pedidas:\n\n{joined}"
            ),
            # #692: a partial's value that breaks its field's type is dropped before joining.
            reduce_shortcut=lambda partials: base_shortcut(
                _typed_partials(partials, kinds, type_mismatch)
            ),
            raw_len=raw_len,
            path=path,
            pieces=pieces,
            user_for=(lambda piece: _build(piece.text.strip())) if pieces is not None else None,
            split_for=_split_located_piece if pieces is not None else None,
            map_partial_for=_resolve_partial if pieces is not None else None,
            response_format=response_format,
            json_schema_fallback=json_schema_fallback,
            report=into,
        )
        if into.get("partials"):
            into["partials"] = _typed_partials(into["partials"], kinds, type_mismatch)
        return joined

    # REQ-009 (#687): every field asked is answered by program, so there is no backend call. The
    # row of the usage log is still written (`program_only`), at the end, so the panel sees it.
    program_only = bool(location_fields) and not model_fields
    if program_only:
        # REQ-014: a call the program answers alone has no role, so no role reason either.
        role_meta.clear()
        _ROLE_REASON.set(None)
        token = cancellation.current()
        if token is not None:
            token.role_reason = None
        raw = "{}"
        truncated_calls = retried_calls = calls = 0
        pieces = 1
        unreduced = False
    elif len(model_content) > max_chars:
        raw = _map_reduce(_map_budget(max_chars), report)
        truncated_calls = report.get("truncated_calls", 0)
        retried_calls = report.get("retried_calls", 0)
        calls = report.get("calls", 0)
        pieces = report.get("pieces", 0)
        # #497: the regroup stopped before the reduce; `raw` is the joined partials.
        unreduced = bool(report.get("unreduced"))
        if report.get("fallback"):
            fallback_info.update(report["fallback"])
    else:
        single_user = _build(model_content)

        def _single(user: str, into: dict, cap: int = out_tokens) -> str:
            return _chat(
                model,
                system,
                user,
                max_tokens=cap,
                temperature=0.0,
                tool="local_extract",
                role=role,
                fallback=fallback_info,
                chars_in=len(model_content),
                source=source,
                raw_len=raw_len,
                path=path,
                response_format=response_format,
                json_schema_fallback=json_schema_fallback,
                # SIN la línea de ahorro pegada al texto: esta tool parsea el resultado, y ese
                # sufijo convertía un JSON perfecto en uno imparseable. El dato no se pierde, baja
                # unas líneas más abajo a `_local_delegate`, que es donde va lo que no son datos.
                feedback=False,
                report=into,
            )

        raw = _single(single_user, report)
        truncated_calls = 1 if report.get("truncated_out") else 0
        retried_calls = 0
        calls = 1
        pieces = 1
        unreduced = False
        if (
            model_location
            and index is not None
            and truncated_calls
            and len(content) > 2 * config.CHUNK_MIN_CHARS
        ):
            # #666: a location answer cut by `max_tokens` (a long list) was a JSON cut in two,
            # with the error as the only answer. Redone in halves (the map/reduce splits again
            # what is still cut), and the location items are joined by program.
            split_report: dict = {}
            pending_rows = _DEFERRED_EVENTS.get()
            first_row = len(pending_rows) - 1 if pending_rows else None
            raw = _map_reduce(len(content) // 2 + 1 + len(catalogue), split_report)
            # One tool call, one usage row: the cut call is folded into the row of its redo, so
            # the file read server-side is counted once (`_accounting`), as the map/reduce does.
            _fold_retried_row(first_row)
            report = split_report
            truncated_calls = report.get("truncated_calls", 0)
            retried_calls = 1 + report.get("retried_calls", 0)
            calls = 1 + report.get("calls", 0)
            pieces = report.get("pieces", 0)
            unreduced = bool(report.get("unreduced"))
            if report.get("fallback"):
                fallback_info.update(report["fallback"])
        elif not truncated_calls and (mismatches := _extract_mismatches(raw, model_fields, kinds)):
            # #692: a value that breaks its field's type (`true` in a list field): ONE retry that
            # says which field and what type, folded into the same usage row. A cut answer is
            # not retried here: see the two branches around this one.
            pending_rows = _DEFERRED_EVENTS.get()
            first_row = len(pending_rows) - 1 if pending_rows else None
            retry_report: dict = {}
            again = _single(single_user + extract_schema.retry_message(mismatches), retry_report)
            _fold_retried_row(first_row)
            calls = 2
            if _extract_object(again) is not None:
                raw, report = again, retry_report
                truncated_calls = 1 if report.get("truncated_out") else 0
        elif (
            truncated_calls
            and out_tokens < extract_schema.MAX_OUTPUT_TOKENS
            and _extract_object(raw) is None
            and any(
                kinds.get(name) in ("list", "scalar")
                for name in model_fields
                if name not in model_location
            )
        ):
            # #819: a list or a table that did not fit its cap was a JSON cut in two. ONE retry
            # with the ceiling, folded into the same usage row; still cut, the answer says so.
            pending_rows = _DEFERRED_EVENTS.get()
            first_row = len(pending_rows) - 1 if pending_rows else None
            retry_report = {}
            again = _single(single_user, retry_report, extract_schema.MAX_OUTPUT_TOKENS)
            _fold_retried_row(first_row)
            calls = 2
            retried_calls = 1
            if _extract_object(again) is not None:
                raw, report = again, retry_report
                truncated_calls = 1 if report.get("truncated_out") else 0
    if prefilter_row is not None:
        # T73: one tool call, one usage row: the path selection is a step of the extraction's row.
        _fold_retried_row(prefilter_row, kind="select", retried=False)
    result = _strip_fences(raw)

    # `truncated`/`warning` significan desde B2c «salida truncada en un trozo» (REQ-010): la
    # entrada ya no se trunca nunca.
    truncation: dict = {}
    if truncated_calls:
        truncation = {
            "truncated": True,
            "warning": _truncated_calls_notice(truncated_calls, calls)
            # #455: which pieces stayed cut, from `report` (the chunked path only).
            + _truncated_pieces_notice(report.get("truncated_pieces") or []),
        }
        # #487: the cut calls redone split go in their own field, not in `warning`, whose text is
        # part of the extract contract (REQ-010): `truncated_calls`-in-`warning` plus this one add
        # up to the `length` steps of the log.
        if retried_calls:
            truncation["retried_calls"] = retried_calls
    if unreduced:
        # #497: the log says `truncated_out`; the client hears it too. Appended to the warning
        # of the cut calls, if any, so that text keeps its exact form (REQ-010).
        stopped = i18n.t("mcp.warning.regroup_stopped", calls=calls)
        truncation["truncated"] = True
        previous = truncation.get("warning")
        truncation["warning"] = f"{previous}; {stopped}" if previous else stopped

    # #665: with a field answered by program, a reply the tool cannot use is not the whole answer:
    # the error travels in `model_error` beside the program's values instead of replacing them.
    by_program = bool(answered) or any(piece_items)
    model_error: dict = {}
    try:
        data = json.loads(result)
    except json.JSONDecodeError:
        # #666: a JSON cut by `max_tokens` says so in the error itself, not only in `warning`.
        error_key = "mcp.extract.not_json_cut" if truncated_calls else "mcp.extract.not_json"
        if pieces > 1 and any(_extract_object(p) is not None for p in report.get("partials") or []):
            # #568: a reduce cut (or not JSON) does not lose what the pieces found: the fields
            # are filled from the partials by program, below.
            data = {}
        elif by_program:
            # The pieces' items and the index's answers do not depend on the reply; the rest
            # stays null.
            data = {}
            model_error = {"error": i18n.t(error_key), "raw": result}
        else:
            # El modelo devolvió algo que no es JSON, o el backend falló y `result` trae el aviso
            # de error. Degradar con la carga cruda es mejor que lanzar: quien llama ve qué pasó
            # en vez de recibir una excepción de protocolo.
            # #586: whoever waited for the long model and got an error hears why it went there.
            error: dict = {"error": i18n.t(error_key), "raw": result}
            return {
                "_local_delegate": _with_input_encoding_meta({**error, **truncation, **role_meta})
            }
    if not isinstance(data, dict):
        if not by_program:
            error = {"error": i18n.t("mcp.extract.not_object"), "raw": result}
            return {
                "_local_delegate": _with_input_encoding_meta({**error, **truncation, **role_meta})
            }
        data, model_error = {}, {"error": i18n.t("mcp.extract.not_object"), "raw": result}

    if pieces > 1:
        _fill_nulls_from_partials(
            data, [f for f in fields if f not in location_fields], report.get("partials") or []
        )
    # The contract is "exactly the requested keys": in free mode (`LOCAL_DELEGATE_JSON_SCHEMA=off`,
    # or `auto` after the backend refused the schema) nothing forces the model to it. Normalize
    # always, here, before `_local_delegate` is added (so it is never counted as an extra key).
    missing_keys, renamed_keys, dropped = _normalize_extract_keys(data, fields)
    # #748: a subtree found whole by its key keeps the shape it has in the source (object, pairs).
    data.update(exact_values)
    missing_keys = [name for name in missing_keys if name not in exact_values]
    # #692: what still breaks its type after the one retry (or a reduce that wrote it) is null.
    for name, info in extract_schema.validate(data, kinds).items():
        data[name] = None
        type_mismatch.setdefault(name, info)
    # T42, REQ-004, #586: a field of an empty key of the JSON input is null, whatever the model took
    # from the neighbouring text.
    empty_source_keys = _empty_source_keys(content, [f for f in fields if f not in location_fields])
    for name in empty_source_keys:
        data[name] = None
    # REQ-001/REQ-002: every location value is built here, from the index or the anchors; a
    # number the model wrote never reaches it.
    located: dict[str, dict] = {}
    unlocated: dict[str, list[dict]] = {}
    section_only: list[str] = []
    for name in location_fields:
        req = requests[name]
        if name in answered:
            items = answered[name]
        elif pieces > 1 or piece_items:
            items = locate.merge([found.get(name, []) for found in piece_items])
        elif isinstance(data.get(name), list):
            items = locate.resolve(req, data[name], cast(locate.FileIndex, index), content)
        else:
            items = []
        data[name] = locate.to_value(req, items)
        if not items:
            continue
        located[name], misses = _location_meta(req, items, cast(locate.FileIndex, index))
        if misses:
            unlocated[name] = misses
        if locate.section_only(req, items, cast(locate.FileIndex, index)):
            section_only.append(name)
    missing_keys = [
        name
        for name in dict.fromkeys(fields)
        if (name in missing_keys and name not in location_fields)
        or (name in location_fields and data.get(name) is None)
    ]
    # #586: a "no data" marker is null (and counts as missing); a count of a JSON input's list is
    # the program's, not the model's.
    placeholders = _null_placeholders(data, [f for f in fields if f not in location_fields])
    recounted, unverified_counts = _recount_lists(
        data, [f for f in fields if f not in location_fields], content
    )
    for name in recounted:
        if name in placeholders:
            # What the model wrote, not the null it was turned into a line above.
            recounted[name]["model"] = placeholders.pop(name)
    omitted = [
        name for name in missing_keys if name not in recounted and name not in location_fields
    ]
    missing_keys = [
        name
        for name in dict.fromkeys(fields)
        if name in omitted
        or name in placeholders
        or (name in location_fields and data.get(name) is None)
    ]
    # #650: a value that sits only in the row of another requested key; a warning, never a null.
    cross_filled = cross_fill.cross_filled(content, fields, data, skip=location_fields)
    # #735, #736: a value the source does not settle (a label shared by several records, or
    # another value of the same shape); a warning, never a change.
    ambiguous = cross_fill.ambiguous(content, fields, data, skip=location_fields)
    # #667: a clause whose negation the source does not carry (or lost); a warning, never a change.
    flipped = polarity.flipped(content, fields, data, skip=location_fields)
    meta: dict = dict(truncation)
    # #586: its own key, never `warning`: going to `long` is not a failure (as `chunked.notice`).
    meta.update(role_meta)
    # #473: a chunked document where some field stayed null in every chunk. No chunk saw the
    # whole document, so that null may mean "not seen", not "absent": say so, with the count
    # of chunks and the fields, instead of returning it silently.
    null_fields = [f for f in fields if data.get(f) is None] if pieces > 1 else []
    if null_fields:
        notice = i18n.t(
            "mcp.warning.extract_null_in_chunks", pieces=pieces, fields=", ".join(null_fields)
        )
        meta["chunked"] = {"pieces": pieces, "null_fields": null_fields, "notice": notice}
        # A truncation warning keeps its exact text (#455 contract); it already says that
        # material may be missing, and the detail stays in `chunked`.
        meta.setdefault("warning", notice)
    if missing_keys:
        meta["missing_keys"] = missing_keys
    if omitted or renamed_keys or dropped:
        notices = []
        if omitted:
            notices.append(i18n.t("mcp.warning.extract_missing_keys", fields=", ".join(omitted)))
        if renamed_keys:
            meta["renamed_keys"] = renamed_keys
            pairs = ", ".join(f"{key} -> {name}" for key, name in renamed_keys.items())
            notices.append(i18n.t("mcp.warning.extract_renamed_keys", pairs=pairs))
        if dropped:
            # The names in `dropped_keys`; the values are not lost, they travel in `dropped`.
            meta["dropped_keys"] = list(dropped)
            meta["dropped"] = dropped
            notices.append(i18n.t("mcp.warning.extract_dropped_keys", fields=", ".join(dropped)))
        # An earlier warning (truncation, chunked nulls) keeps its exact text (#455 contract).
        meta.setdefault("warning", "; ".join(notices))
    late_notices = []
    if placeholders:
        # #586: appended, as #497 does: an earlier warning keeps its exact text (#455 contract).
        meta["placeholder_keys"] = placeholders
        late_notices.append(
            i18n.t("mcp.warning.extract_placeholder_keys", fields=", ".join(placeholders))
        )
    if recounted:
        meta["recounted_keys"] = recounted
        pairs = ", ".join(
            f"{name} = {info['count']} ({info['source']})" for name, info in recounted.items()
        )
        late_notices.append(i18n.t("mcp.warning.extract_recounted_keys", pairs=pairs))
    if unverified_counts:
        meta["unverified_count_keys"] = unverified_counts
        pairs = ", ".join(
            f"{name} = {info['model']} ({info['root_length']})"
            for name, info in unverified_counts.items()
        )
        late_notices.append(i18n.t("mcp.warning.extract_unverified_count_keys", pairs=pairs))
    if section_only:
        meta["section_only_keys"] = section_only
        late_notices.append(
            i18n.t("mcp.warning.extract_section_only", fields=", ".join(section_only))
        )
    if located:
        # REQ-018: its own key, never `warning`: a value by program is not a failure.
        meta["located"] = located
    if index is not None and index.unavailable_reason is not None:
        # REQ-022: an index that could not be built (a syntax error, unbalanced braces) leaves the
        # anchors without blocks; say so instead of a silent change of answer.
        late_notices.append(
            i18n.t(
                "mcp.warning.extract_index_unavailable",
                fields=", ".join(location_fields),
                reason=index.unavailable_reason,
            )
        )
    asks_files = [name for name in location_fields if "files" in requests[name].categories]
    if (
        asks_files
        and path
        and Path(path).suffix.lower() in _DIFF_SUFFIXES
        and (index is None or not any(block.kind == "file" for block in index.blocks))
    ):
        # #665: a `.patch`/`.diff` where the program found no file: say so, never a silent null.
        late_notices.append(
            i18n.t("mcp.warning.extract_diff_unparsed", fields=", ".join(asks_files))
        )
    if model_error:
        # #665: the model's reply (or the backend's error) was not usable; the program's values
        # stand, the rest is null, and the caller hears why instead of a silent null.
        meta["model_error"] = model_error
        late_notices.append(model_error["error"])
    if cross_filled:
        meta["cross_filled_keys"] = cross_filled
        pairs = ", ".join(
            f"{name} <- {info['row']} ({info['other_key']})" for name, info in cross_filled.items()
        )
        late_notices.append(i18n.t("mcp.warning.extract_cross_filled_keys", pairs=pairs))
    if ambiguous:
        meta["ambiguous_keys"] = ambiguous
        late_notices.append(
            i18n.t("mcp.warning.extract_ambiguous_keys", fields=", ".join(ambiguous))
        )
    if flipped:
        meta["polarity_flipped_keys"] = flipped
        late_notices.append(
            i18n.t("mcp.warning.extract_polarity_flipped_keys", fields=", ".join(flipped))
        )
    if empty_source_keys:
        meta["empty_source_keys"] = empty_source_keys
        late_notices.append(
            i18n.t(
                "mcp.warning.extract_empty_source_keys",
                fields=", ".join(f"{name} ({key})" for name, key in empty_source_keys.items()),
            )
        )
    if type_mismatch:
        # #692: an earlier warning keeps its exact text (#455).
        meta["type_mismatch_keys"] = type_mismatch
        late_notices.append(
            i18n.t("mcp.warning.extract_type_mismatch", fields=", ".join(type_mismatch))
        )
    if late_notices:
        previous = meta.get("warning")
        joined = "; ".join(late_notices)
        meta["warning"] = f"{previous}; {joined}" if previous else joined
    if unlocated:
        # REQ-018: appended last, as `lines_unverified` was: an earlier warning keeps its text.
        meta["unlocated"] = unlocated
        names = ", ".join(
            f"{name}: {miss['name']} ({miss['reason']})"
            for name, misses in unlocated.items()
            for miss in misses
        )
        notice = i18n.t("mcp.warning.extract_unlocated", items=names)
        previous = meta.get("warning")
        meta["warning"] = f"{previous}; {notice}" if previous else notice
    meta = _with_input_encoding_meta(meta)
    if path and config.FEEDBACK_ENABLED:
        # Tokens de Claude de la fila en curso (REQ-035), no del modelo local.
        event = cost.in_flight_row(tool="local_extract", source="path", path=path)
        meta["read_server_side"] = {
            "chars": len(content),
            "approx_tokens": claude_tokens(len(content), kind="text", event=event),
        }
    if fallback_info:
        # Con el resto de metadatos, nunca dentro de los campos que el agente usa tal cual.
        meta["fallback"] = fallback_info
    if path and citations.enabled():
        # T65, REQ-084: the line of each scalar value found literally in the file, by program.
        cited = citations.for_extract(data, content, skip=location_fields)
        if cited:
            meta["citations"] = cited
    if meta:
        data["_local_delegate"] = meta
    if program_only:
        # #687: every delegation is in the usage log. No model ran: `PROGRAM_MODEL`, 0 tokens and
        # 0 backend calls (`_accounting`); the reading server-side counts as with any `path`.
        _log_event(
            tool="local_extract",
            model=PROGRAM_MODEL,
            source=source,
            chars_in=len(content),
            chars_out=len(json.dumps(data, ensure_ascii=False)),
            latency_ms=int((time.monotonic() - started) * 1000),
            ok=True,
            tokens_in=0,
            tokens_out=0,
            raw_len=raw_len,
            path=path,
            program_only=True,
        )
    return data


@mcp.tool(annotations=_annotations(TOOL_TITLES["local_boilerplate"], writes=True))
def local_boilerplate(spec: str, language: str, target: str, overwrite: bool = False) -> str:
    """Generates boilerplate code from a specification, with a local code model.

    **Writes the code to `target`** and returns only a two-line receipt (path, size). The generated
    code never enters your context: that is where the saving is, and that is why `target` is not
    optional. To see it, open the file; to use it, it is already in place.

    Args:
        spec: Description of what the code must do.
        language: Programming language (e.g. 'python', 'typescript').
        target: ABSOLUTE path of the file to write. Missing directories are created.
        overwrite: Overwrite `target` if it already exists. By default it fails, and it fails
            BEFORE generating anything.
    """
    target_path = _validate_target(target, overwrite)
    system = _guard(f"solo código {language} válido, sin explicaciones ni ```")
    user = f"Genera {language} para: {spec}"
    return _chat(
        config.MODEL_CODE,
        system,
        user,
        max_tokens=1536,
        temperature=0.1,
        tool="local_boilerplate",
        role="code",
        chars_in=len(spec),
        source="inline",
        strip_fences=True,
        write_to=target_path,
        write_overwrite=overwrite,
    )


@mcp.tool(annotations=_annotations(TOOL_TITLES["local_delegate"]))
def local_delegate(
    task: str,
    input: str,
    output_format: str,
    model: str | None = None,
    chunk: str = "auto",
) -> str:
    """Generic escape tool: delegates a text->text task to a local model.

    Use it when no specific tool fits. Builds the prompt with guardrails and returns text.

    With long inputs it splits the input at natural boundaries (Markdown headers, paragraphs),
    applies the SAME task to each chunk and concatenates the outputs in order. That is right for
    transforming the whole text (translate, rewrite, reformat) but NOT for reduction tasks over the
    whole (counting, picking the maximum, a single global summary): for those pass `chunk='off'` or
    use `local_summarize`.

    Args:
        task: Task instruction (one sentence with an explicit output format).
        input: Content to operate on.
        output_format: Exact expected output format.
        model: Model to use; one of the ids configured in the catalog. Defaults to the mechanical one.
        chunk: 'auto' (splits only if the input is long), 'on' (splits whenever possible),
            'off' (a single call; a long input may come back truncated).
    """
    chosen = model or config.MODEL_MECHANICAL
    # Un modelo pedido por quien llama —o elegido por una persona en la pregunta de abajo— no
    # usa respaldo (REQ-005): lo eligió alguien, y cambiarlo en silencio sería desobedecer.
    explicit = model is not None
    if chosen not in config.ALLOWED_MODELS:
        # La lista de válidos ya iba en el error, así que el servidor siempre supo la respuesta.
        # Se ofrece en vez de solo enunciarla. Ojo con la consecuencia, que es real: con respuesta,
        # una llamada que hoy falla al instante y sin gastar backend pasa a ejecutar inferencia.
        # Sin respuesta —mecanismo apagado, cliente sin soporte, plazo agotado, negativa— se
        # devuelve el error de hoy tal cual y no se toca el backend.
        valid = sorted(config.ALLOWED_MODELS)
        model_answer = questions.ask(
            i18n.t("mcp.question.choose_model.message", model=chosen, valid=", ".join(valid)),
            questions.ChooseModel,
        )
        if model_answer is None or model_answer.model not in config.ALLOWED_MODELS:
            return ERROR_PREFIX + i18n.t("mcp.error.invalid_model", model=chosen, valid=valid)
        chosen = model_answer.model
    if chunk not in {"auto", "on", "off"}:
        return ERROR_PREFIX + i18n.t("mcp.error.invalid_chunk", chunk=chunk)
    if not output_format.strip():
        # El parámetro es obligatorio, así que nunca falta — pero nadie comprobaba que trajera algo,
        # y con la cadena vacía el guardrail se queda sin formato y el modelo improvisa. Si no hay
        # quien responda, se sigue como hasta ahora.
        format_answer = questions.ask(
            i18n.t("mcp.question.choose_format.message"),
            questions.ChooseFormat,
        )
        if format_answer is not None and format_answer.format.strip():
            output_format = format_answer.format.strip()
    system = _guard(output_format)
    if chunk == "on" or (chunk == "auto" and len(input) > config.CHUNK_CHARS):
        return _chat_chunked(
            chosen,
            system,
            input,
            lambda piece: f"{task}\n\nInput:\n{piece}",
            tool="local_delegate",
            role="mechanical",
            explicit=explicit,
            source="inline",
        )
    return _chat(
        chosen,
        system,
        f"{task}\n\nInput:\n{input}",
        max_tokens=config.CHUNK_MAX_TOKENS,
        tool="local_delegate",
        role="mechanical",
        explicit=explicit,
        chars_in=len(input),
        source="inline",
    )


@mcp.tool(annotations=_annotations(TOOL_TITLES["local_lint_summary"]))
@_hides_source_secrets
def local_lint_summary(
    path: str | None = None,
    text: str | None = None,
    max_words: int = 200,
) -> str:
    """PREFER this tool over reading the file with Read when the file is large
    (>200 lines / >10 KB) and you only need a grouped summary, not the literal content. If you ran
    a command with long output, dump it to a file and pass 'path'.

    Summarizes linter/test/CI output with a local model, without spending Claude's context.

    Meant for long, noisy logs (ESLint, clippy, pytest, tsc, CI). Pass 'path' and the file is read
    server-side, so the full log does NOT enter Claude's context: only a summary grouped by file
    comes back, with the count per error type/rule and the most important first. Alternatively
    pass 'text'. Routes automatically to the mechanical model (short) or the long-context model
    (long).

    Args:
        path: Path to the lint/test output file (read server-side). Use this or 'text'.
        text: Lint/test output as text.
        max_words: Maximum length of the summary in words. The figure lines the program reads
            from the log and puts first are outside it; above 1.5 times, it warns.
    """
    probe_len = _probe_len(text, path)
    role, model = _role_for_size(probe_len)
    content, truncated_in, raw_len = _read_input(text, path, _NO_TRUNCATE)
    log = content
    # Issue #525: with nothing to summarize the model invented errors in files that do not exist.
    # Such an input is answered by the program, before the backend.
    verdict = lint_patterns.clean_verdict(log)
    if verdict is not None:
        return _with_input_encoding_notice(_lint_no_findings(verdict, path, len(log)))
    # B2d-4: the program, not the model, compacts the lines with the same problem and counts them.
    content, _groups = compact_repeated_lines(content)
    system = _lint_system(max_words)
    # Issue #641: the failing tests of a pytest log, read by the program: facts for the model and
    # the check of its answer. `[]` for any other log, which then goes as before.
    failures = lint_patterns.pytest_failures(log)
    # #738 (REQ-001): the figures of the log, read once by the program (`facts`): with them the
    # prompts ask for none and the answer opens with them (`_lint_facts_first`).
    read = facts.read(log)
    # T42, REQ-002, #738: the program read the totals and nothing is above zero: its lines are the
    # whole answer. Asking the model for words over «Ran 15 tests: OK» only fills the budget.
    if facts.is_clean_run(log, read):
        return _with_input_encoding_notice(_lint_clean_by_program(log, read, path, len(log)))

    if len(content) > config.max_chars_for_role(role):
        # Un log de CI es justo el caso donde truncar duele: los errores interesantes suelen
        # estar al final, y era exactamente lo que se descartaba.
        # B2e: el paso final lleva el formato de la tool (`system`, con la regla de la cantidad y
        # la del idioma) y no el reduce por defecto, que pedía prosa «sin enumerar»; con reduce
        # propio el reagrupado usa también el `system` de lint. Delante de los parciales, el
        # inventario de ficheros y códigos del log entero, por programa y sin recuentos.
        # Wave lint-large-logs: the final step gets an entry only for the most named files, with
        # the counts of the program, and the program adds how many files are left out.
        inventory, left_out = _lint_final_inventory(
            log,
            int(_map_budget(config.max_chars_for_role(role)) * 0.25),
            failures,
            no_figures=bool(read),
        )
        # #738: the reduce of a log with figures asks for none, also without a list of files.
        no_figures = (
            _LINT_NO_FIGURES_CLAUSE if read and _LINT_NO_FIGURES_CLAUSE not in inventory else ""
        )

        def _build_reduce(joined: str) -> str:
            head = f"{inventory}{no_figures}".strip()
            head = f"{head}\n\n" if head else ""
            return (
                f"{head}Estos son resúmenes parciales y EN ORDEN de un mismo log de linter/tests. "
                "La lista de arriba sale del log entero; los parciales pueden no cubrirla. Un "
                "fichero que aparece en varios parciales va en una sola entrada. Redacta un único "
                f"resumen de todo el log:\n\n{joined}"
            )

        def _add_not_mentioned(answer: str, _truncated: bool) -> str:
            # B2e, respaldo decidido por el usuario el 2026-10-17 (la primera medición no llegó):
            # lo del inventario que el resumen no nombra lo añade el programa, en una línea y sin
            # cifras, para que el lector sepa qué ficheros y reglas del log quedaron fuera.
            # Issue #525: and the reverse, the files the summary names that the log does not.
            checked = _lint_invented(answer, log)
            checked = _lint_not_mentioned(_lint_other_files(checked, left_out), log, failures)
            # Issue #688: and an entry for a file pytest names only in clean progress lines.
            checked = _lint_check_clean(_lint_check_failures(checked, failures), log, failures)
            # #714: and the totals and versions of the test output, by program.
            # #717: and the counts per file and per code of the log, by program.
            # #738: in front of the answer, with the wrong figures of the model marked in line.
            # REQ-002: the model's words against `max_words`; the program's lines are outside.
            return _with_notice(
                _lint_facts_first(log, answer, checked, read),
                _words_over_notice(answer, max_words),
            )

        lint_mapped = _chat_map_reduce(
            model,
            system,
            content,
            _lint_map_user,
            max_chars=config.max_chars_for_role(role),
            tool="local_lint_summary",
            role=role,
            source="path" if path else "inline",
            max_words=max_words,
            raw_len=raw_len,
            path=path,
            reduce_system=system,
            build_reduce=_build_reduce,
            max_tokens_for=_lint_map_max_tokens,
            final_max_tokens_for=_lint_final_max_tokens,
            postprocess=_add_not_mentioned,
            # #738: the files and codes of each chunk, merged by the program.
            map_partial_for=_lint_map_partial,
        )
        return _with_input_encoding_notice(lint_mapped)

    # B2f: con el rol largo, el inventario delante del log y la línea «sin mencionar» detrás, como
    # en el troceado; el rol mecánico, como antes.
    user = _lint_single_user(content, log, role, failures, read)
    result = _chat(
        model,
        system,
        user,
        max_tokens=_lint_single_max_tokens(max_words, role),
        tool="local_lint_summary",
        role=role,
        chars_in=len(content),
        source="path" if path else "inline",
        truncated_in=truncated_in,
        raw_len=raw_len,
        path=path,
        # Issue #525: both roles flag the files the summary names that the log does not.
        # Issue #641: and an answer that does not match the failures of a pytest log.
        # Issue #688: and an entry for a file pytest names only in clean progress lines.
        # #714: and the totals and versions of the test output, by program.
        # #717: and the counts per file and per code of the log, by program.
        # #738: in front of the answer, with the wrong figures of the model marked in line.
        # REQ-002: and the model's words against `max_words`, outside the program's lines.
        postprocess=lambda answer, _t: _with_notice(
            _lint_facts_first(
                log,
                answer,
                _lint_check_clean(
                    _lint_check_failures(
                        (
                            _lint_not_mentioned(_lint_invented(answer, log), log, failures)
                            if role == "long"
                            else _lint_invented(answer, log)
                        ),
                        failures,
                    ),
                    log,
                    failures,
                ),
                read,
            ),
            _words_over_notice(answer, max_words),
        ),
    )
    return _with_input_encoding_notice(_truncation_prefix(content, truncated_in, raw_len) + result)


@mcp.tool(annotations=_annotations(TOOL_TITLES["local_commit_msg"]))
def local_commit_msg(
    diff: str | None = None,
    path: str | None = None,
    style: str = "conventional",
) -> str:
    """PREFER this tool over reading the file with Read when the file is large
    (>200 lines / >10 KB) and you only need a commit message, not the literal content.

    Drafts a commit message from a diff, with a local code model.

    Pass 'path' to a diff file (e.g. the output of `git diff` dumped to a file) and it is read
    server-side, so the full diff does NOT enter Claude's context. Alternatively pass 'diff' as
    text. ALWAYS review the message before using it.

    The language follows the recent commits of the git repo that holds the 'path' file (so dump
    the diff inside the repo), unless LOCAL_DELEGATE_COMMIT_LANGUAGE is set.

    Args:
        diff: The diff as text (use this or 'path').
        path: Path to a file with the diff (read server-side).
        style: 'conventional' (Conventional Commits) or 'plain'.
    """
    if style not in {"conventional", "plain"}:
        return ERROR_PREFIX + i18n.t("mcp.error.invalid_style", style=style)
    content, truncated_in, raw_len = _read_input(diff, path, _NO_TRUNCATE)
    if not content.strip():
        return ERROR_PREFIX + i18n.t("mcp.error.empty_diff")
    # El cuerpo es OBLIGATORIO (B2c). Con «cuerpo opcional» y un tope de 256 tokens el modelo
    # paraba solo tras la primera línea: medido el 2026-10-14, `chars_out` 53–66 en 8 de 10 filas,
    # todas con `finish_reason=stop`.
    if style == "conventional":
        fmt = (
            "un mensaje de commit estilo Conventional Commits: primera línea "
            "'tipo(scope): resumen' en imperativo y <=72 caracteres; una línea en blanco y un "
            f"cuerpo OBLIGATORIO de {_COMMIT_BODY_BULLETS} viñetas '- ' que digan qué cambia y "
            "para qué"
        )
    else:
        fmt = (
            "un mensaje de commit: primera línea imperativa <=72 caracteres; una línea en "
            f"blanco y un cuerpo OBLIGATORIO de {_COMMIT_BODY_BULLETS} viñetas '- ' que digan "
            "qué cambia y para qué"
        )
    # El idioma va solo donde se REDACTA el mensaje: este `system` es el de la llamada única y el
    # del reduce del map-reduce (`reduce_system=system`). El map y el reagrupado de partes usan
    # `map_system`, que produce notas intermedias que nadie lee y no lleva la orden.
    system = f"{_guard(fmt)} {_commit_language_instruction(path)}"
    user = f"Escribe el mensaje de commit para este diff:\n\n{content}"

    if len(content) > config.max_chars_for_role("code"):
        # El diff no cabe en una llamada. Antes se truncaba: medido sobre un diff de 164 585
        # chars y 44 archivos, el modelo veía 20 027 chars —7 archivos, todos de `.sdd/`— y
        # devolvía `chore: update GitHub Actions pages artifact version`, o sea el primer
        # archivo por orden alfabético de rutas. Ahora entra entero: parte por archivo, un
        # parte por trozo, y el mensaje se redacta sobre esos partes MÁS el inventario completo.
        # #461: the inventory carries the A/M/D/R status and the top-level names of each file,
        # computed here without a model. With only per-chunk notes, a vague note («date
        # utilities») let the reduce fill in neighbouring concepts («time zones») absent from
        # the diff; these facts are what the reduce is told to stay within.
        facts = _diff_facts(content)
        files = [(f.path, f.added, f.removed) for f in facts]
        budget = max(config.CHUNK_MIN_CHARS, int(config.max_chars_for_role("code") * 0.8))
        inventory = _format_diff_facts(facts, int(budget * 0.25))
        # #636: the changed condition lines and the type the diff points to, also without a model.
        # The part that saw the condition wrote a note in prose, and the reduce turned «also when
        # the backend took the connection, never when it is not there» into «on network errors».
        conditions = _format_condition_changes(content, int(budget * 0.1))
        type_signal = _commit_type_signal(content, path) if style == "conventional" else None
        # El formato del map NO se describe con una plantilla del tipo `- ruta: qué cambió`:
        # medido, el modelo la devuelve copiada tal cual —`- ruta: qué cambió y para qué`— y ese
        # trozo se pierde entero. Se ancla con los nombres reales de los archivos, que ya se
        # conocen sin preguntarle a nadie.
        map_system = _guard(
            "una viñeta por archivo, empezando por su ruta literal seguida de dos puntos y de "
            "qué cambia en él y para qué. Sé concreto: nombra las funciones, clases, "
            "componentes o claves que aparecen en el fragmento y no generalices ni menciones "
            "nada que no esté en él. Describe los cambios; no repitas estas instrucciones "
            "ni redactes ningún mensaje de commit todavía"
        )
        # Un archivo más grande que el presupuesto se subdivide, y las piezas 2..N no llevan
        # cabecera `diff --git`: sin decirles a qué archivo pertenecen, el modelo se inventa la
        # ruta (medido: `archivo.py`). Las piezas llegan en orden, así que basta con arrastrar
        # la última vista.
        current_file: dict[str, str | None] = {"file": None}

        def _build_map(piece: str) -> str:
            piece_facts = _diff_facts(piece)
            piece_paths = [fact.path for fact in piece_facts]
            names = _format_diff_symbols(piece_facts, 800)
            names_block = f"\n{names}" if names else ""
            if piece_paths:
                current_file["file"] = piece_paths[-1]
                header = (
                    f"Archivos de este fragmento: {', '.join(piece_paths)}.\n"
                    f"Usa esas rutas literales, una viñeta por archivo."
                )
            elif current_file["file"]:
                header = (
                    f"Este fragmento CONTINÚA el archivo {current_file['file']} y no repite su "
                    f"cabecera. Escribe una sola viñeta, para {current_file['file']}."
                )
            else:
                header = "Escribe una viñeta por archivo, con su ruta literal."
            return f"{header}{names_block}\n\nDi qué cambia en este fragmento de diff:\n\n{piece}"

        def _build_reduce(joined: str) -> str:
            head = f"{inventory}\n\n" if inventory else ""
            if conditions:
                head += (
                    f"{conditions}\n\nEl sentido del mensaje sale de esas líneas: lo que hacen "
                    "las + (el después) frente a las - (el antes); si una nota dice otra cosa, "
                    "mandan las líneas.\n\n"
                )
            if type_signal:
                reason = _COMMIT_TYPE_REASONS_PROMPT[type_signal[1]].format(detail=type_signal[2])
                head += (
                    f"Según el propio diff, el tipo: {type_signal[0]} ({reason}). Úsalo en la "
                    "primera línea.\n\n"
                )
            return (
                f"{head}Estas son notas EN ORDEN sobre los archivos de un mismo cambio. La "
                "lista de arriba es el inventario COMPLETO del diff; las notas pueden no "
                "cubrirlo entero ni estar todas bien. Menciona SOLO lo que respalden esa lista, "
                "sus definiciones o las notas: no añadas funciones, conceptos ni temas que no "
                "aparezcan ahí; si una nota es general, quédate en lo general y no la completes "
                "con conceptos afines. El resumen describe el comportamiento que "
                "cambia y para qué, no el número de archivos ni los tests que lo acompañan, y "
                "el scope es un ámbito lógico, nunca un nombre de fichero. Escribe el mensaje "
                "de commit del cambio completo, con su primera línea y un cuerpo de "
                f"{_COMMIT_BODY_BULLETS} viñetas:\n\n"
                f"{joined}"
            )

        time_report: dict = {}
        commit_message = _chat_map_reduce(
            config.MODEL_CODE,
            map_system,
            content,
            _build_map,
            max_chars=config.max_chars_for_role("code"),
            tool="local_commit_msg",
            role="code",
            source="path" if path else "inline",
            max_words=COMMIT_REDUCE_MAX_WORDS,
            # Los partes son material intermedio y hay varios archivos por trozo: con el tope
            # del mensaje final saldrían cortados por `finish_reason=length`.
            partial_max_words=350,
            reduce_system=system,
            build_reduce=_build_reduce,
            raw_len=raw_len,
            path=path,
            time_budget_s=COMMIT_TIME_BUDGET_S,
            time_report=time_report,
        )
        if not commit_message.startswith(ERROR_PREFIX):
            # #636: the type the diff points to replaces a different one, and a chunked message
            # always says so and lists the changed conditions to check its sense against.
            old_type = None
            if type_signal:
                commit_message, old_type = _with_commit_type(commit_message, type_signal)
            commit_message = _commit_chunked_notices(commit_message, content, type_signal, old_type)
            if time_report:
                # #596: not every chunk was read: the receipt does not claim the whole diff.
                scope = i18n.t(
                    "mcp.receipt.commit_scope_partial",
                    files=len(files),
                    kept=_machine(time_report["chars"]),
                    chars=_machine(len(content)),
                )
            else:
                scope = i18n.t(
                    "mcp.receipt.commit_scope", files=len(files), chars=_machine(len(content))
                )
            commit_message += "\n\n" + scope
            commit_message = _with_commit_language_notice(commit_message, path)
        return _with_input_encoding_notice(commit_message)

    result = _chat(
        config.MODEL_CODE,
        system,
        user,
        max_tokens=COMMIT_MAX_TOKENS,
        temperature=0.2,
        tool="local_commit_msg",
        role="code",
        chars_in=len(content),
        source="path" if path else "inline",
        truncated_in=truncated_in,
        raw_len=raw_len,
        path=path,
    )
    if not result.startswith(ERROR_PREFIX):
        result = _with_commit_language_notice(result, path)
    return _with_input_encoding_notice(_truncation_prefix(content, truncated_in, raw_len) + result)


@mcp.tool(annotations=_annotations(TOOL_TITLES["local_translate"]))
@_hides_source_secrets
def local_translate(
    target_lang: str,
    text: str | None = None,
    path: str | None = None,
) -> str:
    """PREFER this tool over reading the file with Read when the file is large
    (>200 lines / >10 KB) and you only need the translation, not the literal content.

    Translates text or the content of a file with a local model, without spending Claude's context.

    Pass 'path' to read the file server-side (the original does not enter Claude's context) or
    'text'. Keeps the format of the original and returns ONLY the translation. Routes
    automatically to the mechanical model (short) or the long-context model (long).

    Long documents are split at natural boundaries (Markdown headers, paragraphs) and each chunk
    is translated in its own call; the result comes back complete and in order, without the
    truncated-output warning.

    Args:
        target_lang: Target language (e.g. 'Spanish', 'English', 'French').
        text: Text to translate (use this or 'path').
        path: Path to a file whose content is translated (read server-side).
    """
    probe_len = _probe_len(text, path)
    role, model = _role_for_size(probe_len)
    content, truncated_in, raw_len = _read_input(text, path, config.max_chars_for_role(role))
    system = _translate_system(target_lang)
    result = _chat_chunked(
        model,
        system,
        content,
        lambda piece: f"Traduce al {target_lang} el siguiente texto:\n\n{piece}",
        tool="local_translate",
        role=role,
        source="path" if path else "inline",
        truncated_in=truncated_in,
        raw_len=raw_len,
        path=path,
    )
    return _with_input_encoding_notice(_truncation_prefix(content, truncated_in, raw_len) + result)


@mcp.tool(annotations=_annotations(TOOL_TITLES["local_explain_code"]))
@_hides_source_secrets
def local_explain_code(
    code: str | None = None,
    path: str | None = None,
    question: str | None = None,
) -> str:
    """PREFER this tool over reading the file with Read when the file is large
    (>200 lines / >10 KB) and you only need an explanation, not the literal content.

    Explains in prose what a code snippet/file does, with a local code model.

    Pass 'path' to read the file server-side (the full code does NOT enter Claude's context; only
    the explanation comes back) or 'code'. Optionally focus the explanation with 'question'.
    With 'path' the model sees the file's line numbers, so it can answer where something is
    ("name: line") and you can then Read only that range with offset/limit. With 'path' and a
    'question', the server then checks those numbers against the file: cited lines that do not
    contain what they are cited for get a warning, and each code identifier of the question
    (`name`, name(), camelCase, snake_case) gets its exact lines, found by whole-word search.
    Review the explanation: a local model writes it; the occurrence lines are exact.

    Args:
        code: Code to explain (use this or 'path').
        path: Path to a code file (read server-side).
        question: Concrete question or focus (optional).
    """
    # Entera (B2c): antes se truncaba al tope del rol y la explicación daba por completo lo leído.
    content, _truncated_in, raw_len = _read_input(code, path, _NO_TRUNCATE)
    max_chars = config.max_chars_for_role("code")
    # REQ-002: the question goes in every prompt (system and user of each map step, regroup and
    # reduce), so one over `QUESTION_MAX_CHARS` is cut here, for every step, and the answer says so.
    question, question_chars = call_budget.cap_question(question)
    question_notice = (
        i18n.t(
            "mcp.warning.question_cut",
            chars=question_chars,
            limit=call_budget.QUESTION_MAX_CHARS,
        )
        if question is not None and len(question) < question_chars
        else ""
    )
    extra = f" Enfócate en: {question}." if question else ""
    language = _response_language_clause()
    # #460: con `path`, el modelo ve cada línea con su número absoluto del fichero, para que
    # «¿en qué línea está X?» tenga respuesta y el agente lea luego solo ese rango con `Read`.
    # Con `code=` no: quien llama ya tiene el texto delante y no hay fichero al que remitir, así
    # que el texto en línea sigue igual byte a byte y sin el ~10-15 % de chars del prefijo.
    numbered = bool(path)
    # #582: with `path` and a unified diff, each file's lines in the patch, by program; the model
    # is told the `@@` numbers are not lines of the patch. Every other input: byte for byte.
    diff_ranges = (
        line_check.diff_file_ranges(content)
        if numbered and sections.is_unified_diff(content)
        else []
    )
    lines_clause = _LINE_NUMBERS_CLAUSE if numbered else ""
    if diff_ranges:
        lines_clause += _DIFF_LINES_CLAUSE + _DIFF_NOTE
    model_content = _number_lines(content) if numbered else content
    system = (
        _guard(
            f"una explicación clara en prosa de qué hace el código y cómo.{extra}", max_words=250
        )
        + lines_clause
        + language
    )
    source = "path" if path else "inline"
    # #460: the model cites wrong lines even seeing the prefix, so with `path` and a question the
    # program checks them against the file and lists the question's identifiers where they really
    # are. Without `path` (no file, no reliable numbers) or without a question, nothing is added.
    # #531: with `path`, the `N| ` the model copies onto a line of prose is dropped first, so the
    # check verifies (and the caller gets) the answer as it is returned; fenced code and echoed
    # file lines keep it, and with it their citation.
    check_lines: Callable[[str, bool], str] | None = None
    if numbered:

        def check_lines(answer: str, truncated: bool) -> str:
            answer = line_check.strip_line_prefixes(answer, content)
            if not question:
                return answer
            return _verified_lines(answer, question, content, truncated)

    # Trocear o no se decide sobre el fichero PELADO, como antes: el prefijo no hace trocear un
    # fichero que cabía (el corpus de calidad `explicar-install-20k` sigue siendo una llamada).
    # La llamada única crece lo que pesa el prefijo (~5-6 chars por línea en un fichero de
    # 20 000, ~15 %), holgado frente al contexto del modelo: el tope del rol es de calidad, no de
    # contexto. En el troceado, en cambio, cada trozo se mide YA numerado contra el presupuesto.
    if len(content) > max_chars:
        # No cabe: notas por definición en cada trozo y la explicación sobre las notas MÁS el
        # inventario de nombres de primer nivel, con la pregunta y la orden de idioma (REQ-028).
        budget = _map_budget(max_chars)
        # REQ-002: the chunk is what is left of the map budget once the question is in its two
        # prompts (system and user); without a question, the budget as always.
        call_plan = call_budget.plan_call(
            budget=budget,
            chunk_min=config.CHUNK_MIN_CHARS,
            question=question,
            question_copies=2,
        )
        piece_chars = call_plan.piece_chars
        # B2e: lo registrado va primero dentro del mismo tope; sin registros, el inventario de
        # siempre, byte a byte.
        inventory_cap = int(budget * 0.25)
        registrations = _registered_names(content)
        registered = _format_registered(registrations, inventory_cap)
        names_cap = inventory_cap - len(registered) - 2 if registered else inventory_cap
        # #460: con `path` el inventario lleva la línea de cada definición, calculada por programa:
        # aunque una nota del map la pierda, el reduce la tiene.
        if numbered:
            names = _format_names(_top_level_names_with_lines(content), names_cap, with_lines=True)
        else:
            names = _format_names(_TOP_LEVEL_NAME.findall(content), names_cap)
        if registered:
            names = f"{names}\n{registered}" if names else registered
        # #504: with a question, the map asked for one bullet per definition (an index of the
        # file), the regroup reused it and the reduce was told to explain the whole file, so the
        # answer was an index and the question only reached a clause of the reduce system. Now
        # every step carries the question: each chunk notes what answers it, and the reduce
        # answers it or says the notes do not. Without a question, every prompt is unchanged.
        if diff_ranges:
            # #582: a diff has files, not top-level definitions (its lines start with `+`, `-` or
            # a space), so «one bullet per function» left most chunks with «Nada relevante» and
            # the files out of the answer. One bullet per file, every file of the chunk.
            if question:
                map_format = (
                    f"notas para responder a la pregunta «{question}»: una viñeta por CADA "
                    "fichero del diff de este fragmento, sin omitir ninguno, empezando por su ruta "
                    "y sus líneas del parche, como «ruta (líneas A–B):», seguido de lo que cambia "
                    "en él que sirva para responder. No respondas todavía la pregunta"
                )
            else:
                map_format = (
                    "una viñeta por CADA fichero del diff de este fragmento, sin omitir ninguno, "
                    "empezando por su ruta y sus líneas del parche, como «ruta (líneas A–B):», "
                    "seguido de qué cambia en él. No expliques todavía el diff entero"
                )
        elif question:
            where = (
                "su nombre literal y el número de línea donde empieza, como «nombre (línea N):»"
                if numbered
                else "su nombre literal seguido de dos puntos"
            )
            map_format = (
                f"solo lo de este fragmento que sirva para responder a la pregunta «{question}»: "
                "una viñeta por cada función, clase o método que tenga que ver con ella, "
                f"empezando por {where}, seguido de lo que aporta a la respuesta. Que el código "
                "muestre que algo de lo que plantea la pregunta NO ocurre también sirve: anótalo. "
                "Si nada del fragmento sirve, responde solo «Nada relevante en este fragmento». "
                "No respondas todavía la pregunta"
            )
        elif numbered:
            map_format = (
                "una viñeta por cada función, clase o método de este fragmento, empezando por su "
                "nombre literal y el número de línea donde empieza, como «nombre (línea N):», "
                "seguido de qué hace. No expliques todavía el fichero entero"
            )
        else:
            map_format = (
                "una viñeta por cada función o clase de este fragmento, empezando por su nombre "
                "literal seguido de dos puntos y de qué hace. No expliques todavía el fichero "
                "entero"
            )
        map_system = _guard(map_format) + lines_clause + language

        # #527: a chunk holding `summarizable()` answered «Nada relevante» like the others, and the
        # reduce concluded there was no information while the exact search found the name. The
        # question carried a premise the code does not meet ("before redirecting to …"), and the
        # map was free to discard the chunk. With `path`, each chunk is now told, by program, which
        # of the question's identifiers it holds and on which lines, and the reduce gets the exact
        # lines of the whole file, so an empty note no longer reads as "the code does not do it".
        def _map_hint(piece: str) -> str:
            hits = line_check.piece_hits(piece, question) if numbered and question else []
            if not hits:
                return ""
            found = "; ".join(
                f"`{name}` en las líneas {', '.join(map(str, lines[: line_check.MAX_OCCURRENCES]))}"
                for name, lines in hits
            )
            # Same paragraph as the order, so the code still starts after the first blank line.
            return (
                ". Identificadores de la pregunta que aparecen en este fragmento (búsqueda exacta, "
                f"por programa): {found}. Anota qué hace el código en esas líneas respecto a la "
                "pregunta; este fragmento no es «Nada relevante». Fragmento"
            )

        def _diff_hint(piece: str) -> str:
            # #582: the files of the diff this chunk holds, with their lines, by program.
            numbers = [int(m.group(1)) for m in _PIECE_LINE.finditer(piece)]
            if not diff_ranges or not numbers:
                return ""
            low, high = numbers[0], numbers[-1]
            held = [r for r in diff_ranges if r[0] <= high and r[1] >= low]
            if not held:
                return ""
            return (
                ". Ficheros del diff que hay en este fragmento, con sus líneas del parche "
                f"(por programa, fiables): {_diff_hint_files(held)}"
            )

        def _hints(piece: str) -> str:
            diff, ids = _diff_hint(piece), _map_hint(piece)
            return f"{diff}. Fragmento" if diff and not ids else diff + ids

        def _build_map(piece: str) -> str:
            if question:
                return (
                    "Toma notas de este fragmento de código para responder a la pregunta "
                    f"«{question}»{_hints(piece)}:\n\n{piece}"
                )
            if hint := _diff_hint(piece):
                return f"Toma notas de este fragmento de un diff{hint}. Fragmento:\n\n{piece}"
            return f"Toma notas de este fragmento de código:\n\n{piece}"

        exact_lines = ""
        if numbered and question:
            found_all = line_check.check("", question, content).found
            shown = [
                f"`{name}`: {', '.join(map(str, lines[: line_check.MAX_OCCURRENCES]))}"
                for name, lines in found_all
                if lines
            ]
            if shown:
                exact_lines = (
                    "Líneas del fichero donde aparecen los identificadores de la pregunta "
                    f"(búsqueda exacta, por programa; fiables): {'; '.join(shown)}. Una nota "
                    "«Nada relevante» no significa que el código no trate de ellos.\n\n"
                )

        diff_head = (
            "Índice COMPLETO de los ficheros del diff, con sus líneas del parche (por programa, "
            f"fiable):\n{_diff_index_lines(diff_ranges, inventory_cap)}\n\n"
            if diff_ranges
            else ""
        )

        def _build_reduce(joined: str) -> str:
            head = f"{names}\n\n" if names else ""
            if diff_ranges:
                # #582: the reduce was told «no enumeres sus partes» and had an empty inventory (a
                # diff has no top-level definitions), so an index question kept 5 of 32 files.
                task = (
                    f"Responde a la pregunta «{question}» con lo que digan las notas y el índice; "
                    "si pide los ficheros o sus líneas, usa el índice entero. Si no bastan para "
                    "responderla, dilo claramente"
                    if question
                    else "Explica el cambio completo"
                )
                return (
                    f"{diff_head}{head}{exact_lines}Estas son notas EN ORDEN sobre los fragmentos "
                    "de un mismo diff unificado. El índice de arriba es COMPLETO y sus líneas son "
                    "exactas; las notas pueden no cubrirlo entero. Los números de línea son del "
                    "parche, no de las cabeceras @@: consérvalos, y si se pregunta dónde está "
                    f"algo, responde con «ruta: líneas». {task}:\n\n{joined}"
                )
            if question:
                where = (
                    " Las notas y la lista dan números de línea del fichero: consérvalos, y si "
                    "se pregunta dónde está algo, responde con «nombre: línea»."
                    if numbered
                    else ""
                )
                # REQ-002: with a selection, the notes cover only part of the file, and it says so.
                if selected_notice:
                    head += (
                        "Solo se tomaron notas de los fragmentos que contienen los identificadores "
                        "de la pregunta y de sus vecinos.\n\n"
                    )
                return (
                    f"{head}{exact_lines}Estas son notas EN ORDEN sobre los fragmentos de un "
                    "mismo fichero de código, tomadas para responder a una pregunta. La lista de arriba es el "
                    "inventario COMPLETO de sus definiciones de primer nivel; las notas pueden no "
                    f"cubrirlo entero.{where} Responde a la pregunta «{question}» con lo que digan "
                    "las notas y la lista. Si no bastan para responderla, dilo claramente; no "
                    f"expliques el fichero entero ni enumeres sus partes:\n\n{joined}"
                )
            also = (
                " y de los nombres que registran sus funciones; nómbralos todos en la explicación"
                if registered
                else ""
            )
            keep_lines = (
                " Las notas y la lista dan números de línea del fichero: consérvalos, y si se "
                "pregunta dónde está algo, responde con «nombre: línea»."
                if numbered
                else ""
            )
            return (
                f"{head}Estas son notas EN ORDEN sobre los fragmentos de un mismo fichero de "
                "código. La lista de arriba es el inventario COMPLETO de sus definiciones de "
                f"primer nivel{also}; las notas pueden no cubrirlo entero.{keep_lines} Explica el "
                f"fichero completo:\n\n{joined}"
            )

        registered_items = [
            item for _o, found, modules in registrations for item in found + modules
        ]

        def _add_not_mentioned(answer: str, truncated: bool) -> str:
            # B2e, the fallback of decision 3 of 2026-10-17 (the explain round of 2026-10-18 did
            # not reach): what the file registers and the explanation does not name is added by
            # the program, in one line, as in the chunked lint. Without registrations, nothing.
            if check_lines is not None:  # #531: the copied `N| ` prefixes go first
                answer = check_lines(answer, truncated)
            missing = [n for n in registered_items if not lint_patterns.mentions(n, answer)]
            if not missing:
                return answer
            line = i18n.t("mcp.explain.not_mentioned", items=", ".join(missing))
            return f"{answer.rstrip()}\n\n{line}"

        if diff_ranges:
            # #582: the diff hint travels with each chunk, so it comes out of the chunk's budget.
            piece_budget = max(
                config.CHUNK_MIN_CHARS, piece_chars - _diff_hint_reserve(diff_ranges)
            )
            pieces = _numbered_code_pieces(content, piece_budget)
        else:
            pieces = (
                _numbered_code_pieces(content, piece_chars)
                if numbered
                else _code_pieces(content, piece_chars)
            )
        if pieces is None:  # what `_chat_map_reduce` does without `pieces`, so the count is known
            pieces = _chunk_text(model_content, piece_chars)
        # REQ-002: on a big file, only the chunks that hold the question's identifiers (exact
        # search, by program) and their neighbours go to the map; the answer says how many were
        # left out. Fewer chunks, or no hit, and every chunk goes, as before.
        total_pieces = len(pieces)
        selected_notice = ""
        if numbered and question and not diff_ranges:
            hit_names = [
                [name for name, _lines in line_check.piece_hits(p, question)] for p in pieces
            ]
            keep = call_budget.select_pieces([bool(h) for h in hit_names])
            if len(keep) < total_pieces:
                pieces = [pieces[i] for i in keep]
                named = sorted({n for h in hit_names for n in h})
                selected_notice = i18n.t(
                    "mcp.explain.pieces_selected",
                    sent=len(pieces),
                    total=total_pieces,
                    names=", ".join(f"`{n}`" for n in named),
                    skipped=total_pieces - len(pieces),
                )
        # #504: an answer to a question is not an inventory; appending the registered names it
        # does not mention would turn it back into one. #460: with `path`, its line numbers are
        # checked at the end, on the whole answer and against the whole file.
        finish = check_lines if question else _add_not_mentioned
        chunked_notice = i18n.t("mcp.explain.chunked", pieces=len(pieces))

        def _postprocess(answer: str, truncated: bool) -> str:
            # #582: an answer to a question, or about a diff, built from chunks says so, feedback
            # on or off, right after the prose and before what the program adds (exact lines,
            # the diff's index). A plain explanation of a file keeps its output byte for byte
            # (frozen by `test_without_a_question_the_prompts_are_unchanged`). With the feedback
            # on, the receipt already says the parts and passes, so the notice is left out.
            if (question or diff_ranges) and not config.FEEDBACK_ENABLED:
                answer = f"{answer.rstrip()}\n\n{chunked_notice}"
            # REQ-002: the chunks left out by the selection, feedback on or off (the receipt
            # counts the calls made, not the chunks never sent).
            if selected_notice:
                answer = f"{answer.rstrip()}\n\n{selected_notice}"
            if finish is not None:
                answer = finish(answer, truncated)
            if diff_ranges:
                # The whole index only when the question asks for files or lines; otherwise a
                # short one that says how to get the rest.
                whole = line_check.asks_for_files(question)
                listing = _diff_index_lines(
                    diff_ranges,
                    limit=DIFF_INDEX_MAX_FILES if whole else DIFF_INDEX_SHORT_FILES,
                    more_key="mcp.explain.occurrences_more" if whole else "mcp.explain.diff_more",
                )
                header = i18n.t("mcp.explain.diff_index", count=len(diff_ranges))
                answer = f"{answer.rstrip()}\n\n{header}\n{listing}"
            return _with_notice(answer, question_notice)

        explained = _chat_map_reduce(
            config.MODEL_CODE,
            map_system,
            model_content,
            _build_map,
            max_chars=max_chars,
            tool="local_explain_code",
            role="code",
            source=source,
            max_words=250,
            partial_max_words=350,
            reduce_system=system,
            build_reduce=_build_reduce,
            raw_len=raw_len,
            path=path,
            pieces=pieces,
            tokens_for=_explain_map_max_tokens,
            postprocess=_postprocess,
            # #598: only with a question, where an inventory answer denied what cut notes held;
            # without one, #504 keeps every prompt and the answer byte for byte.
            widen_cut_regroup=bool(question),
        )
        return _with_input_encoding_notice(explained)

    explained = _chat(
        config.MODEL_CODE,
        system,
        f"Explica el siguiente código:\n\n{model_content}",
        max_tokens=700,
        tool="local_explain_code",
        role="code",
        chars_in=len(model_content),
        source=source,
        raw_len=raw_len,
        path=path,
        postprocess=(
            check_lines
            if not question_notice
            else lambda answer, truncated: _with_notice(
                check_lines(answer, truncated) if check_lines is not None else answer,
                question_notice,
            )
        ),
    )
    return _with_input_encoding_notice(explained)


#: #663: words, in Spanish and English, of a question or an answer about what only a measurement
#: settles: alignment, pixels, offsets, sizes compared, spacing, line wraps. Plain alternatives of
#: literals (and one `\d\s?px`), so it cannot backtrack on the answer, which is not trusted.
_MEASUREMENT_TERMS = re.compile(
    # Alignment and offsets.
    r"\b(?:des)?alin[eé]a|\balign|misalign|\blines? up\b|\blined up\b"
    r"|\bcent(?:ered|red)\b|\b(?:des)?centrad|\bdesplazad[oa]s?\b|\boffset|\bshifted\b"
    # Pixels and distances.
    r"|p[ií]xel|\d\s?px\b|\bdistanc|\bmargin|\bmargen|\bespaciado|\bspacing|\bpadding"
    # Sizes compared.
    r"|\bmism[oa]s? (?:ancho|alto|altura|anchura|tamaño)|\bsame (?:height|width|size)"
    r"|\b(?:wider|taller|narrower)\b|\bmás (?:ancho|alto|estrecho)|\bdifferent sizes?\b"
    r"|\bdistinto tamaño"
    # Line wraps.
    r"|\bsaltos? de l[ií]nea|\bsalta (?:de|a) (?:otra |la )?l[ií]nea|\bse (?:corta|part)"
    r"|\botra l[ií]nea|\bdos l[ií]neas|\bwrap(?!per)|\bline ?breaks?\b|\bnext line\b"
    r"|\btwo lines\b",
    re.IGNORECASE,
)


#: #774: localized warnings for visually ambiguous interface claims. Keep alternatives bounded
#: and use word boundaries: the output of the vision model is untrusted.
_IMAGE_CONFIDENCE_TERMS = re.compile(
    r"\b(?:tema|modo|paleta)\s+(?:clar[oa]|oscur[oa])\b"
    r"|\b(?:light|dark)[ -](?:theme|mode|palette)\b"
    r"|\b(?:truncad[oa]s?|cortad[oa]s?|ilegibles?|truncated|cropped|clipped|illegible|unreadable)\b"
    r"|\b(?:cut|clipped) off\b",
    re.IGNORECASE,
)
_IMAGE_UI_QUESTION = re.compile(
    r"\b(?:interfaz|interface|accesibilidad|accessibility|ui audit)\b",
    re.IGNORECASE,
)


@mcp.tool(annotations=_annotations(TOOL_TITLES["local_describe_image"]))
def local_describe_image(
    path: str,
    question: str | None = None,
    max_words: int = 200,
) -> str:
    """PREFER this tool over attaching or reading the image yourself when you only need a
    description, the visible text (simple OCR) or a specific answer about an image, not the image
    itself in your context.

    Describes an image (or answers a question about it) with a local vision model. The image is
    read server-side: it NEVER enters Claude's context, only the text answer comes back.

    Scope guardrail: ONLY image->text (describe, read visible text, answer a specific question
    about the image). This tool NEVER generates or edits images.

    It does NOT measure: use it for content and overall layout, never to verify alignment, sizes,
    distances, spacing or whether a text wraps to another line at the pixel level. The vision model
    asserts misalignments and wraps that the DOM disproves; measure instead (on a web page,
    `getBoundingClientRect` or `Range.getClientRects`). When the question or the answer uses the
    usual words for that (Spanish or English), a warning follows the model's answer.

    Light/dark theme and apparently clipped or unreadable text are visual estimates, not verified
    accessibility or layout defects. Check the main content background and the original UI before
    acting on them.

    Args:
        path: Path to the image (png/jpg/jpeg/webp/gif), read server-side.
        question: Concrete question or focus about the image (optional; by default it describes
            it).
        max_words: Maximum length of the answer in words.
    """
    try:
        mime = _validate_image_path(path)
    except ValueError as e:
        return f"{ERROR_PREFIX}{e}"
    raw_bytes = Path(path).read_bytes()
    raw_len = len(raw_bytes)
    b64 = base64.b64encode(raw_bytes).decode("ascii")
    prompt = question or "Describe esta imagen con detalle."
    # Keep the established multimodal system prompt; add guidance only for a UI-specific question.
    if question and (
        _IMAGE_UI_QUESTION.search(question) or _IMAGE_CONFIDENCE_TERMS.search(question)
    ):
        prompt += "\n\n" + i18n.t("mcp.vision.ui_grounding")
    system = (
        _guard("una respuesta en prosa clara sobre la imagen", max_words)
        + _response_language_clause()
    )
    content = [
        {"type": "text", "text": prompt},
        {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{b64}"}},
    ]

    def _vision_notices(answer: str, _truncated: bool) -> str:
        notices = []
        if _MEASUREMENT_TERMS.search(question or "") or _MEASUREMENT_TERMS.search(answer):
            notices.append(i18n.t("mcp.warning.image_not_a_measurement"))
        if _IMAGE_CONFIDENCE_TERMS.search(question or "") or _IMAGE_CONFIDENCE_TERMS.search(answer):
            notices.append(i18n.t("mcp.warning.image_low_confidence"))
        if not notices:
            return answer
        return answer.rstrip() + "".join(f"\n\n{WARNING_MARKER}{notice}]" for notice in notices)

    return _chat(
        config.MODEL_VISION,
        system,
        content,
        max_tokens=int(max_words * 2) + 64,
        tool="local_describe_image",
        role="vision",
        chars_in=raw_len,
        source="path",
        raw_len=raw_len,
        path=path,
        feedback_label="image_bytes",
        input_unit="bytes",
        postprocess=_vision_notices,
    )


def _port_listening(host: str, port: int) -> bool:
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.settimeout(0.5)
            return s.connect_ex((host, port)) == 0
    except OSError:
        return False


def backend_kind() -> str:
    """`llama-swap` o `paid` (API de pago): lo que el panel y `local_status` enseñan depende de esto."""
    return "llama-swap" if config.backend_is_llamaswap() else "paid"


def _vram_info() -> str | None:
    """Libre/total de VRAM vía nvidia-smi (best-effort; None si el binario no está)."""
    try:
        out = subprocess.run(
            autostart.resolve_argv(
                ["nvidia-smi", "--query-gpu=memory.used,memory.total", "--format=csv,noheader"]
            ),
            capture_output=True,
            text=True,
            timeout=2,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    if out.returncode != 0 or not out.stdout.strip():
        return None
    line = out.stdout.strip().splitlines()[0]
    parts = [p.strip() for p in line.split(",")]
    if len(parts) != 2:
        return line
    used, total = parts
    try:
        free_mb = float(total.replace("MiB", "").strip()) - float(used.replace("MiB", "").strip())
        warn = i18n.t("mcp.status.low_memory") if free_mb < 2048 else ""
    except ValueError:
        warn = ""
    return i18n.t("mcp.status.vram", used=used, total=total, warning=warn)


def _ram_info() -> str | None:
    """Usado/total de RAM DE SISTEMA (best-effort, F7.9; None si no se pudo leer).

    Portable sin dependencias nuevas: Windows vía ctypes (GlobalMemoryStatusEx, sin lanzar
    procesos), Linux vía /proc/meminfo. macOS no está implementado (devuelve None; nunca
    rompe local_status). Motivo: llama-server mapea el GGUF también en RAM (mmap) aunque el
    cómputo sea 100% GPU, así que un catálogo que cabe en VRAM puede igual agotar la RAM.
    """
    try:
        if sys.platform == "win32":
            import ctypes

            class _MemoryStatusEx(ctypes.Structure):
                _fields_ = [
                    ("dwLength", ctypes.c_ulong),
                    ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_ulonglong),
                    ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong),
                    ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong),
                    ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("sullAvailExtendedVirtual", ctypes.c_ulonglong),
                ]

            stat = _MemoryStatusEx()
            stat.dwLength = ctypes.sizeof(_MemoryStatusEx)
            if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(stat)):
                return None
            total_gb = stat.ullTotalPhys / 1024**3
            free_gb = stat.ullAvailPhys / 1024**3
        elif sys.platform.startswith("linux"):
            info: dict[str, str] = {}
            with open("/proc/meminfo", encoding="utf-8") as f:
                for line in f:
                    key, _, rest = line.partition(":")
                    info[key] = rest.strip()
            total_gb = float(info["MemTotal"].split()[0]) / 1024**2
            avail_raw = info.get("MemAvailable", info.get("MemFree", "0"))
            free_gb = float(avail_raw.split()[0]) / 1024**2
        else:
            return None
    except Exception:
        return None
    used_gb = total_gb - free_gb
    warn = i18n.t("mcp.status.low_memory") if free_gb < 2 else ""
    return i18n.t(
        "mcp.status.ram", used=_machine(used_gb, 1), total=_machine(total_gb, 1), warning=warn
    )


def _llamaswap_groups() -> str | None:
    """Nombres de los groups activos en LLAMASWAP_CONFIG (best-effort, F7).

    Requiere el extra opcional [llamaswap] (pyyaml) y que LLAMASWAP_CONFIG apunte a un
    config.yaml con 'groups:'. Nunca rompe local_status: cualquier fallo (extra ausente,
    archivo inexistente, YAML inválido) devuelve None y la línea simplemente no aparece.
    """
    cfg_path = config.llamaswap_config_path()
    if not cfg_path:
        return None
    try:
        from . import llamaswap_config as lc

        data = lc.load_config(Path(cfg_path))
    except Exception:
        return None
    groups = data.get("groups")
    if not groups:
        return None
    return ", ".join(sorted(groups))


def _model_status_value(m: dict) -> str | None:
    """Estado de un modelo del campo `status` de /v1/models (#901 de llama-swap).

    llama-swap lo expone como objeto anidado ``{"value": "loaded"|"unloaded"}`` (verificado en
    vivo). Se tolera también un string plano; otros backends (Ollama, llama-swap < v236) no lo
    traen y devuelven None, en cuyo caso simplemente no se muestra el estado.
    """
    st = m.get("status")
    if isinstance(st, dict):
        val = st.get("value")
        return val if isinstance(val, str) else None
    return st if isinstance(st, str) else None


def _probe_timeout() -> httpx2.Timeout:
    """El plazo de TODO sondeo de estado (REQ-013): 3 s para conectar y 2 s para leer.

    Para conectar no vale menos: en Windows un puerto cerrado tarda ~2,1 s en rechazarse, y con 1 s
    llegaba como `ConnectTimeout` y se leía como una VPN (medido en el paso 0 de T3).
    """
    return httpx2.Timeout(config.PROBE_READ_TIMEOUT, connect=config.PROBE_CONNECT_TIMEOUT)


@dataclass(frozen=True)
class BackendState:
    """Lo que dice un sondeo de `/v1/models` (REQ-012).

    `cause` es un valor de `failures.ConnectionCause` como texto, y `detail` su texto; los dos `None`
    cuando el backend está disponible. Con un fallo, `models` es la última lista buena de ESTA
    `BASE_URL` (o vacía), con `status: None` en cada modelo y `models_stale=True`.
    """

    available: bool
    models: list[dict]
    models_stale: bool
    cause: str | None
    detail: str | None
    status_http: int | None


#: La última lista buena de `/v1/models`, por `BASE_URL` (REQ-021). Por URL y no en una sola ranura:
#: si cambia el backend, la lista del anterior no es de este. En memoria: no sobrevive al proceso.
_LAST_GOOD_LISTS: dict[str, list[dict]] = {}


def probe_backend() -> BackendState:
    """Sondea `GET /v1/models` y dice si el backend está disponible y, si no, por qué. Nunca lanza.

    `available` exige un 2xx cuyo cuerpo sea un objeto con una lista `data`; cualquier otra forma
    se trata como `ValueError` y sale `invalid_response` (antes, un 2xx sin `data` daba
    «disponible sin modelos»). Dentro de `data`, la tolerancia de siempre: una entrada que no es un
    objeto se ignora y un `id` ausente se pinta `"?"`.
    """
    url = config.BASE_URL
    endpoint = f"{url}/models"
    # Todo dentro del `try`, también armar la lista: un `id` que no se puede ordenar, o cualquier
    # otra sorpresa del cuerpo, sale como causa y no como excepción hacia el panel o `local_status`.
    try:
        with httpx2.Client(timeout=_probe_timeout(), trust_env=False) as c:
            r = c.get(endpoint, headers=config.backend_headers())
        if not r.is_success:
            cause = failures.connection_cause(r.status_code, loopback=_backend_on_loopback())
            return _failed_probe(url, cause, status=r.status_code, status_http=r.status_code)
        body = r.json()
        data = body.get("data") if isinstance(body, dict) else None
        if not isinstance(data, list):
            # `ValueError` y no `TypeError` a propósito: es la regla 10 del clasificador
            # (`invalid_response`), la misma que un cuerpo que no es JSON (REQ-012).
            raise ValueError(  # noqa: TRY004
                "models_body_without_data_list"
            )
        models = [
            {"id": m.get("id", "?"), "status": _model_status_value(m)}
            for m in data
            if isinstance(m, dict)
        ]
        models.sort(key=lambda x: x["id"])
    except Exception as exc:  # el sondeo nunca lanza: lo que no se espera también tiene causa
        cause = failures.connection_cause(exc, loopback=_backend_on_loopback())
        return _failed_probe(
            url, cause, endpoint=f"{config.display_url(url)}/models", exception=exc
        )
    _LAST_GOOD_LISTS[url] = models
    # El sondeo barato que cierra el corte (issue #436): `local_status` o el panel ven el backend.
    cooldown.backend_breaker().record_success(cooldown.backend_key())
    return BackendState(True, models, False, None, None, r.status_code)


def _failed_probe(
    url: str,
    cause: failures.ConnectionCause,
    *,
    status: int | None = None,
    status_http: int | None = None,
    endpoint: str | None = None,
    exception: BaseException | None = None,
) -> BackendState:
    saved = [{**m, "status": None} for m in _LAST_GOOD_LISTS.get(url, [])]
    text = failures.detail(
        cause,
        host=config.backend_host(url),
        status=status,
        endpoint=endpoint,
        exception=exception,
    )
    return BackendState(False, saved, True, cause.value, text, status_http)


def _models_with_status() -> tuple[bool, list[dict]]:
    """(backend_up, [{"id","status"}]) desde GET /v1/models; status None si el backend no lo da.

    Envoltorio de :func:`probe_backend` para quien solo necesita esas dos cosas. Con el backend
    caído, la lista es la última buena de esta URL, sin estado (REQ-021).
    """
    state = probe_backend()
    return state.available, state.models


def _llamaswap_running() -> str | None:
    """Modelos montados vía GET {base sin /v1}/running de llama-swap (best-effort)."""
    if not config.backend_is_llamaswap():
        return None
    base = config.BASE_URL.removesuffix("/v1")
    try:
        with httpx2.Client(timeout=_probe_timeout(), trust_env=False) as c:
            r = c.get(f"{base}/running", headers=config.backend_headers())
            if not r.is_success:
                return None
            data = r.json()
    except (httpx2.HTTPError, ValueError):
        return None
    entries = data.get("running") if isinstance(data, dict) else None
    if not entries:
        return i18n.t("mcp.status.running_none")
    parts = [
        f"{e.get('model', '?')} ({e.get('state', '?')})" for e in entries if isinstance(e, dict)
    ]
    return ", ".join(parts) if parts else i18n.t("mcp.status.running_none")


def _describe_switch() -> str:
    """REQ-027: the general switch and, for Claude Code, the plugin's own, in one line."""
    try:
        reason = switch.off_reason(clients.current_client())
        since = switch.since() if reason == switch.REASON_SWITCH else None
    except Exception:
        return i18n.t("mcp.status.switch.on")
    if reason == switch.REASON_SWITCH:
        return i18n.t("mcp.status.switch.off", since=since or "?")
    if reason == switch.REASON_PLUGIN:
        return i18n.t("mcp.status.switch.plugin_disabled")
    return i18n.t("mcp.status.switch.on")


def _describe_summary_path() -> str:
    """#825: the two summary paths behave differently, and nothing said which one a process uses."""
    key = "mcp.status.summary.sections" if config.STRUCTURED_SUMMARY else "mcp.status.summary.flat"
    return i18n.t(key)


def _describe_config_warnings() -> list[str]:
    """REQ-062, REQ-063: a port that does not listen (beyond loopback without a token), and numeric
    variables that were written badly and fell back to their default. Never prints a secret's value.

    The token is the one the daemon reads; one that only the registry holds means this process is
    older than the token, which is said apart."""
    lines: list[str] = []
    try:
        token = token_source.daemon_token()
    except Exception:
        token = config.WEB_TOKEN
    if config.web_host_open_without_token(token):
        try:
            stale = bool(token_source.web_token())
        except Exception:
            stale = False
        key = "mcp.status.warn.host_stale" if stale else "mcp.status.warn.host"
        lines.append(i18n.t(key, host=config.WEB_HOST))
    if config.is_ipv6_host(config.WEB_HOST):
        lines.append(i18n.t("mcp.status.warn.ipv6", host=config.WEB_HOST))
    for item in config.ignored_variables():
        key = "written" if item.written is not None else "hidden"
        lines.append(
            i18n.t(
                f"mcp.status.warn.number_{key}",
                name=item.name,
                expected=item.expected,
                written=item.written,
                used=item.used,
            )
        )
    return lines


def _describe_extensions() -> list[str]:
    """REQ-017: every installed extension with its version and state, and the hooks that failed
    while running. Nothing without extensions."""
    loaded = extensions.load()
    lines = [
        i18n.t(
            "extensions.status.ok" if e["ok"] else "extensions.status.broken",
            name=e["name"],
            version=e["version"] or "?",
            error=e["error"] or "",
        )
        for e in loaded.extensions
    ]
    lines.extend(i18n.t("extensions.status.failure", **row) for row in loaded.failure_rows())
    return lines


def _describe_backend_breaker() -> list[str]:
    """El corte por backend inalcanzable (issue #436): su configuración y, si está abierto, cuánto
    le queda. `local_status` sondea antes, así que con el backend de vuelta ya sale cerrado."""
    if not config.BACKEND_BREAKER:
        return [i18n.t("mcp.status.breaker.off")]
    lines = [
        i18n.t(
            "mcp.status.breaker.on",
            failures=config.BACKEND_BREAKER_FAILURES,
            seconds=_machine(config.BACKEND_BREAKER_S),
            cap=_machine(config.BACKEND_BREAKER_MAX_S),
        )
    ]
    cut = cooldown.backend_breaker().lookup(cooldown.backend_key())
    if cut is not None:
        lines.append(i18n.t("mcp.status.breaker.open", remaining=_machine(cut.remaining_s)))
    return lines


def _describe_cooldown() -> list[str]:
    """REQ-013: los modelos enfriados, lo que les queda y cuántas veces seguidas han entrado."""
    if not config.COOLDOWN:
        return [i18n.t("mcp.status.cooldown.off")]
    lines = [
        i18n.t(
            "mcp.status.cooldown.on",
            failures=config.COOLDOWN_FAILURES,
            seconds=_machine(config.COOLDOWN_S),
            cap=_machine(config.COOLDOWN_MAX_S),
        )
    ]
    active = cooldown.from_config().active()
    if not active:
        lines.append(i18n.t("mcp.status.cooldown.none"))
    for model, cooldown_entry in sorted(active.items()):
        times = (
            i18n.t("mcp.status.cooldown.times_one")
            if cooldown_entry.reentries == 1
            else i18n.t("mcp.status.cooldown.times_many", n=cooldown_entry.reentries)
        )
        lines.append(
            i18n.t(
                "mcp.status.cooldown.model",
                model=model,
                remaining=_machine(cooldown_entry.remaining_s),
                times=times,
            )
        )
    return lines


def _clashes_by_groups(snapshot: topology.Snapshot) -> str:
    """La relación de choques por grupos de la config (REQ-008): cada grupo con sus banderas.

    Con las banderas se lee la regla de REQ-001: dentro de un grupo `swap` chocan entre sí; un grupo
    `exclusivo` choca con los demás que no son `persistente`. Los grupos vacíos no salen.
    """
    parts = []
    for name, group in snapshot.groups.items():
        if not group.members:
            continue
        flags = [
            i18n.t("mcp.status.group.swap" if group.swap else "mcp.status.group.no_swap"),
            i18n.t(
                "mcp.status.group.exclusive"
                if group.exclusive
                else "mcp.status.group.not_exclusive"
            ),
        ]
        if group.persistent:
            flags.append(i18n.t("mcp.status.group.persistent"))
        parts.append(f"{name} [{', '.join(flags)}]: {', '.join(group.members)}")
    return " | ".join(parts) if parts else i18n.t("mcp.status.group.none")


def _describe_turn() -> str:
    """REQ-008 y REQ-002: si hay turno, qué choca, qué está en uso y cuántos esperan; si no, por qué."""
    snapshot = _topology()
    if not isinstance(snapshot, topology.Snapshot):
        return i18n.t("mcp.status.turn.no", reason=topology.reason_text(snapshot.reason))
    state = _turn.snapshot()
    in_use = ", ".join(_turn.in_use()) or i18n.t("mcp.status.turn.nothing")
    return i18n.t(
        "mcp.status.turn.yes",
        clashes=_clashes_by_groups(snapshot),
        in_use=in_use,
        waiting=len(state.queue),
    )


def _describe_remote_turn() -> list[str]:
    """PC+Mac, REQ-027: the remote turn's line, only for a process that could ask for one.

    Without a local topology: with one, the local turn rules (REQ-020) and there is no line.
    Local-only use (loopback backend, `TURN_URL=auto`) has no line either, and no request is sent.
    """
    try:
        snapshot = _topology()
        if isinstance(snapshot, topology.Snapshot):
            return []
        line = remote_turn.status_line(remote_backend=snapshot.reason == NO_TURN_REMOTE_BACKEND)
    except Exception:  # a diagnostic line never breaks `local_status`
        return []
    return [line] if line else []


#: Las causas en las que ALGUIEN contesta: no es «caído» (el ámbar del badge, REQ-014/REQ-015).
_CAUSES_WITH_RESPONSE = frozenset(
    {
        failures.ConnectionCause.HTTP_ERROR.value,
        failures.ConnectionCause.INVALID_RESPONSE.value,
        failures.ConnectionCause.NO_RESPONSE.value,
    }
)


def _backend_state_text(state: BackendState) -> str:
    """El estado de la línea `Backend:` de `local_status`, con el criterio del badge (REQ-015)."""
    if state.available:
        return i18n.t("mcp.status.backend.up")
    if state.cause == failures.ConnectionCause.CREDENTIAL.value:
        return i18n.t("mcp.status.backend.no_access", detail=state.detail)
    if state.cause in _CAUSES_WITH_RESPONSE:
        return i18n.t("mcp.status.backend.error", detail=state.detail)
    return i18n.t("mcp.status.backend.down", detail=state.detail)


#: REQ-087: never as a job, whatever their schema says: they write to the caller's disk.
_JOB_REFUSED_ARGUMENTS = frozenset({"target"})


def _job_tools() -> dict[str, Any]:
    """The tools a job may run (REQ-086): read-only (`_annotations`) and with a `path` argument.

    Computed from the registry, so a new read tool with `path` is a job tool without touching
    this list, and a tool that writes (`local_boilerplate`) never is.
    """
    out: dict[str, Any] = {}
    for registered in mcp._tool_manager.list_tools():
        hints = registered.annotations
        if registered.name == "local_job" or hints is None or not hints.read_only_hint:
            continue
        if "path" not in (registered.parameters.get("properties") or {}):
            continue
        out[registered.name] = registered
    return out


def _job_answer(job: jobs.Job) -> str:
    return json.dumps(jobs.snapshot(job), ensure_ascii=False)


def _job_start(tool: str | None, arguments: dict[str, Any] | None) -> str:
    allowed = _job_tools()
    if not tool or tool not in allowed:
        return ERROR_PREFIX + i18n.t(
            "mcp.job.error.tool", tool=tool or "-", tools=", ".join(sorted(allowed))
        )
    given = dict(arguments or {})
    if _JOB_REFUSED_ARGUMENTS & set(given):
        return ERROR_PREFIX + i18n.t("mcp.job.error.target")
    registered = allowed[tool]
    try:
        kwargs = registered.fn_metadata.validate_arguments(given)
    except ValueError as exc:
        # The SDK's validation error (a `ValueError`): only where the arguments fail, never their
        # values, which may carry the input.
        errors = cast(Any, exc).errors() if callable(getattr(exc, "errors", None)) else []

        where = ", ".join(".".join(str(p) for p in e.get("loc", ())) for e in errors)
        return ERROR_PREFIX + i18n.t("mcp.job.error.arguments", tool=tool, detail=where or "-")
    # REQ-027 (T25/T92): with delegation switched off a job does not start.
    off = _delegation_off_text()
    if off is not None:
        return off
    fn = registered.fn
    try:
        job = jobs.REGISTRY.start(
            tool,
            lambda: fn(**kwargs),
            deadline_s=config.CALL_MAX_S,
            on_stopped=_log_cancelled,
            on_failed=_log_aborted,
        )
    except jobs.TooManyJobs:
        return ERROR_PREFIX + i18n.t("mcp.job.error.too_many", count=jobs.REGISTRY.max_active)
    return _job_answer(job)


@mcp.tool(annotations=_annotations(TOOL_TITLES["local_job"]))
def local_job(
    action: str,
    tool: str | None = None,
    arguments: dict[str, Any] | None = None,
    job_id: str | None = None,
    wait_s: float = 20,
) -> str:
    """Runs a read tool as a background job, so a long call (a big file, many chunks) neither
    holds the conversation nor gets cut by the client's timeout.

    - action="start": `tool` is a read tool that takes `path` (local_summarize, local_extract,
      local_lint_summary, local_commit_msg, local_translate, local_explain_code,
      local_describe_image) and `arguments` its arguments as an object, e.g.
      {"path": "...", "max_words": 200}. Returns {"job_id", "state": "running"} at once.
    - action="status": `job_id`; waits up to `wait_s` seconds (20 at most) for the job to end.
      Returns its `state`: "running" with `progress`, "done" with `result` (what the tool
      returns on a direct call), "failed" or "cancelled" with `error`.
    - action="cancel": `job_id`; stops the job and frees its place in the queue.

    A finished job is kept 30 minutes. A job counts once in the usage log, as its tool.
    Tools that write (local_boilerplate) and arguments with `target` are refused.

    Args:
        action: "start", "status" or "cancel".
        tool: For "start": the read tool to run.
        arguments: For "start": the tool's arguments, as on a direct call.
        job_id: For "status" and "cancel": the id "start" returned.
        wait_s: For "status": seconds to wait for the job to end (0 to 20).
    """
    if action == "start":
        return _job_start(tool, arguments)
    if action not in ("status", "cancel"):
        return ERROR_PREFIX + i18n.t("mcp.job.error.action", action=action)
    if not job_id:
        return ERROR_PREFIX + i18n.t("mcp.job.error.job_id")
    job = jobs.REGISTRY.cancel(job_id) if action == "cancel" else jobs.REGISTRY.get(job_id)
    if job is None:
        return ERROR_PREFIX + i18n.t(
            "mcp.job.error.not_found", job_id=job_id, minutes=round(jobs.REGISTRY.ttl_s / 60)
        )
    if action == "status":
        jobs.REGISTRY.wait(job, wait_s)
    return _job_answer(job)


@mcp.tool(annotations=_annotations(TOOL_TITLES["local_status"]))
def local_status() -> str:
    """Read-only diagnostics of the local backend and the model catalog.

    Use it to find out which local models are available and to check that the backend is alive
    before delegating in bulk, or to diagnose why a local_* tool failed.
    """
    lines: list[str] = [f"local-delegate v{_get_version()}"]
    lines.extend(_describe_language())
    lines.append("")

    state = probe_backend()
    backend_up, models = state.available, state.models
    origin = i18n.t(
        "mcp.status.origin.local"
        if config.backend_origin() == "local"
        else "mcp.status.origin.remote"
    )
    lines.append(
        i18n.t(
            "mcp.status.backend.line", url=config.display_url(), state=_backend_state_text(state)
        )
    )
    lines.append(i18n.t("mcp.status.compute", origin=origin, host=config.backend_host()))
    # REQ-032: the kind is decided once; a paid API has no VRAM, residency or `/running` to show.
    paid = backend_kind() == "paid"
    if paid:
        lines.append(i18n.t("mcp.status.kind.paid"))
    if backend_up:
        if models:
            shown = ", ".join(
                f"{m['id']} ({m['status']})" if m["status"] else m["id"] for m in models
            )
        else:
            shown = i18n.t("mcp.status.models_none")
        lines.append(i18n.t("mcp.status.models", models=shown))

    lines.append("")
    lines.append(i18n.t("mcp.status.roles"))
    for role, model in (
        ("mechanical", config.MODEL_MECHANICAL),
        ("long", config.MODEL_LONG),
        ("code", config.MODEL_CODE),
    ):
        lines.append(f"  {role}: {model} (max_chars={config.max_chars_for_role(role)})")
    lines.append(f"  vision: {config.MODEL_VISION} (max_image_mb={config.MAX_IMAGE_MB})")
    lines.extend(_describe_backend_params())
    lines.extend(chains.describe())
    lines.append(i18n.t("mcp.status.concurrency", n=config.MAX_CONCURRENT_REQUESTS))
    lines.append(_describe_turn())
    lines.extend(_describe_remote_turn())
    lines.extend(_describe_cooldown())
    lines.extend(_describe_backend_breaker())
    lines.append(_describe_switch())
    lines.append(_describe_summary_path())
    lines.extend(_describe_config_warnings())
    lines.extend(_describe_extensions())

    current_log = _current_log_path()
    n_events = 0
    n_tests = 0
    backend_calls = 0
    saved_tokens = 0
    net_tokens = 0
    spend_rows: list[dict] = []
    if current_log.is_file():
        records: list[dict] = []
        with current_log.open(encoding="utf-8") as f:
            for raw_line in f:
                raw_line = raw_line.strip()
                if not raw_line:
                    continue
                try:
                    records.append(json.loads(raw_line))
                except json.JSONDecodeError:
                    continue
        # Misma fusión y misma contabilidad que el dashboard (coste-api-y-cuota, REQ-006): sin
        # fundir, la fila no trae su densidad y esta tool daría 0 donde el panel da la cifra.
        # Filas viejas y nuevas al mismo formato antes de contar (REQ-006).
        records = [
            legacy_names.normalize("usage", r) if isinstance(r, dict) else r for r in records
        ]
        for rec in cost.merge(records, log_dir=config.LOG_DIR):
            # El gasto es dinero de verdad: cuenta tambien lo que el panel aparta como prueba.
            spend_rows.append(rec)
            # Las pruebas no cuentan, con la misma regla que el panel (test-windows-out-of-metrics,
            # REQ-018): cliente `mcp`, banco o ventana de prueba.
            if attribution.test_reason(rec):
                n_tests += 1
                continue
            n_events += 1
            acc = _accounting(rec)
            backend_calls += acc["backend_calls"]
            saved_tokens += acc["saved"]
            net_tokens += acc["net"]
    lines.append("")
    lines.append(i18n.t("mcp.status.log.path", path=current_log))
    lines.append(
        # REQ-005: el neto (lo leído server-side menos lo devuelto al contexto), como el KPI del
        # panel, y el bruto entre paréntesis. Los fallos no suman a ninguno de los dos.
        i18n.t(
            "mcp.status.log.events",
            events=n_events,
            calls=backend_calls,
            net=net_tokens,
            gross=saved_tokens,
        )
        + (i18n.t("mcp.status.log.tests_out", n=n_tests) if n_tests else "")
    )
    if paid:
        lines.extend(_describe_backend_spend(spend_rows))
    for window in test_windows.load(config.LOG_DIR).open_windows():
        lines.append(
            i18n.t(
                "mcp.status.test_window",
                id=window.id,
                start=test_windows.format_instant(window.start),
            )
        )
    # REQ-027: la velocidad normal de cada modelo. Observar no rompe la tool (REQ-028): si no se
    # puede describir, el informe sale sin esa línea.
    with suppress(Exception):
        lines.append(f"  {_describe_pace()}")

    lines.append("")
    if config.WEB_ENABLED:
        web_up = _port_listening(config.WEB_HOST, config.WEB_PORT)
        lines.append(
            i18n.t(
                "mcp.status.web.line",
                state=i18n.t("mcp.status.web.active" if web_up else "mcp.status.web.inactive"),
                host=config.WEB_HOST,
                port=config.WEB_PORT,
            )
        )
    else:
        lines.append(i18n.t("mcp.status.web.disabled"))

    vram = _vram_info() if not paid else None
    if vram:
        lines.append("")
        lines.append(i18n.t("mcp.status.vram_line", info=vram))

    ram = _ram_info()
    if ram:
        lines.append(i18n.t("mcp.status.ram_line", info=ram))

    # REQ-013: `/running` solo si `/models` respondió. Con el backend inalcanzable, un plazo de
    # conexión y no dos.
    running = _llamaswap_running() if backend_up and not paid else None
    if running:
        lines.append(i18n.t("mcp.status.running", running=running))

    groups = _llamaswap_groups() if not paid else None
    if groups:
        lines.append(i18n.t("mcp.status.groups", groups=groups))

    lines.extend(_describe_deprecated_names())
    return "\n".join(lines)


def _describe_backend_spend(rows: list[dict]) -> list[str]:
    """REQ-032: el gasto del backend de pago en el mes del log, con lo que no se pudo valuar.

    Los mismos numeros que el bloque «gasto del backend» del panel (`valuation.backend_spend_block`).
    Observar no rompe la tool: sin la tabla o con una fila rara, el informe sale sin estas lineas.
    """
    from . import valuation

    try:
        block = valuation.backend_spend_block(rows)
    except Exception:
        return []
    lines = [
        i18n.t(
            "mcp.status.spend",
            total=f"{block['total']:.4f}",
            reported=block["n_reported"],
            estimated=block["n_estimated"],
        )
    ]
    if block["unpriced"]["n"]:
        lines.append(
            i18n.t(
                "mcp.status.spend.unpriced",
                n=block["unpriced"]["n"],
                ids=", ".join(block["unpriced"]["ids"][:5]),
            )
        )
    return lines


def _describe_language() -> list[str]:
    """REQ-019: el idioma de ESTE proceso servidor (el daemon corre sin la shell del usuario), su
    origen y el `language.json`, con sus avisos. Los mismos datos que la cabecera de `doctor`."""
    report = i18n.language_report()
    lines = [
        i18n.t("mcp.status.language.line", lang=report.lang, source=report.source, path=report.path)
    ]
    lines.extend(i18n.t("mcp.status.language.warning", detail=d) for d in report.warnings)
    if report.follow_system:
        lines.append(i18n.t("mcp.status.language.follow_system", path=report.path))
    # REQ-028 (issue #260): el idioma en que las tools de texto libre piden responder al modelo.
    value, source, warning = i18n.response_language_lines()
    lines.append(i18n.t("mcp.status.output_language.line", value=value, source=source))
    if warning:
        lines.append(i18n.t("mcp.status.language.warning", detail=warning))
    return lines


def _describe_backend_params() -> list[str]:
    """REQ-016/023 (SDD backend-extra-params, T14): the per-role parameters of THIS process.

    The daemon's file and its own `LOCAL_DELEGATE_BACKEND_PARAMS` (which may differ from the
    user's shell, the blind spot of `doctor`): one line per role with keys, values and source,
    and the warnings of `backend_params.report()`, context ones included. Only accepted values;
    a dropped entry shows its role, key and code, never its value (REQ-006). Without parameters
    or warnings, no line at all, so the report stays the one of before.
    """
    rows = [row for row in backend_params.report() if row.values or row.warnings]
    if not rows:
        return []
    lines = [i18n.t("mcp.status.backend_params.line", path=backend_params.path())]
    origin = {
        backend_params.SOURCE_ENV: i18n.t("mcp.status.backend_params.from_env"),
        backend_params.SOURCE_FILE: i18n.t("mcp.status.backend_params.from_file"),
        backend_params.SOURCE_MODEL: i18n.t("mcp.status.backend_params.from_model"),
    }
    for row in rows:
        if row.values:
            params = ", ".join(
                f"{key}={backend_params.format_param_value(value)} "
                + origin[row.source.get(key, backend_params.SOURCE_FILE)]
                for key, value in row.values.items()
            )
            lines.append(i18n.t("mcp.status.backend_params.role", role=row.role, params=params))
        lines.extend(
            i18n.t("mcp.status.backend_params.warning", detail=backend_params.warning_text(w))
            for w in row.warnings
        )
    return lines


def _describe_deprecated_names() -> list[str]:
    """Old variable names with a successor that are set in THIS process's environment.

    `doctor` looks at the shell it runs in and at the `env` of `settings.json`, but not at the
    daemon's environment nor the stdio server's: only the process itself knows, through
    `config.DEPRECATED_ENV_VALUES` (read only to warn; the old names have no effect). The value is
    never printed.
    """
    from . import deprecation_notices, deprecations

    entries = [
        entry
        for name, value in sorted(config.DEPRECATED_ENV_VALUES.items())
        if value is not None
        and (entry := deprecations.find(name)) is not None
        and entry.new is not None
    ]
    if not entries:
        return []
    return ["", i18n.t("mcp.status.deprecated")] + [
        f"  {deprecation_notices.warning_text(e)}" for e in entries
    ]


def prepare_ctrl_break() -> None:
    """Hace que Ctrl+Break se pare como Ctrl+C. Solo hace algo en Windows.

    Windows tiene **dos** eventos de consola y Python solo convierte uno en `KeyboardInterrupt`:
    `CTRL_C_EVENT` sí, `CTRL_BREAK_EVENT` (o sea `SIGBREAK`) no. Con el handler por defecto la CRT
    mata el proceso, y eso se midió en los dos caminos del paquete: `serve` salía con **3** y el
    MCP stdio con **0xC000013A** (`STATUS_CONTROL_C_EXIT`), este último sin llegar a imprimir nada.

    En `serve` el 3 no venía de nuestro código, y esa parte importa para entender por qué el arreglo
    es este y no un `except` más. uvicorn captura `SIGINT`, `SIGTERM` y `SIGBREAK`; al terminar
    **restaura el handler original y vuelve a lanzar la señal** (`Server.capture_signals`). Para
    `SIGINT` el original es `default_int_handler`, así que la re-emisión produce el
    `KeyboardInterrupt` que `serve` ya cazaba —de ahí su comentario— y para `SIGBREAK` el original
    era `SIG_DFL` y la re-emisión mataba el proceso a mitad del apagado: se midió que `serve()`
    nunca retornaba y que `atexit` nunca corría, con el gestor de sesiones del SDK ya cerrado.

    Por eso el arreglo no es capturar más excepciones sino **cambiar cuál es el handler original**:
    puesto `default_int_handler` en `SIGBREAK`, Ctrl+Break desemboca en el mismo camino que Ctrl+C,
    que ya está probado.

    Dos cuidados deliberados:

    - Solo se pisa `SIG_DFL`. Si alguien ya instaló un handler propio, el suyo manda.
    - `signal.signal` solo vale en el hilo principal; fuera de él lanza `ValueError` y aquí eso
      significa «no toca hacer nada», no un fallo.
    """
    sigbreak = getattr(signal, "SIGBREAK", None)
    if sigbreak is None:  # POSIX: Ctrl+C ya es SIGINT y no hay nada que igualar
        return
    try:
        if signal.getsignal(sigbreak) is signal.SIG_DFL:
            signal.signal(sigbreak, signal.default_int_handler)
    except (ValueError, OSError):
        # `signal.signal` solo vale en el hilo principal, y fuera de él lanza `ValueError`. Eso
        # aquí no es un fallo: significa que no toca hacer nada. Igualar Ctrl+Break a Ctrl+C es
        # una mejora del cierre, no un requisito para servir, así que no poder hacerlo jamás debe
        # impedir que el servidor arranque.
        pass


# --- Turn wait made visible (issue #537) ------------------------------------------------------


def _turn_wait_notice() -> tuple[int, str] | None:
    """The seconds this call waited for the common turn and their notice, or `None`.

    `None` below `config.TURN_WAIT_NOTICE_S` (`0`: never) or outside a tool call. The wait is the
    one the call's token summed over all its operations (`turn_wait_ms`, the same as the log).
    """
    threshold = config.TURN_WAIT_NOTICE_S
    token = cancellation.current()
    if threshold <= 0 or token is None:
        return None
    waited_s = token.turn_wait_ms / 1000
    if waited_s < threshold:
        return None
    seconds = round(waited_s)
    return seconds, i18n.t("mcp.warning.turn_wait", seconds=_machine(seconds))


#: The receipt lines a tool appends after its notices: `(leído server-side: …)`, `(resumido de …)`…
_RECEIPT_KEYS = (
    "mcp.receipt.read_server_side",
    "mcp.receipt.read_server_side_tokens",
    "mcp.receipt.chunked",
    "mcp.receipt.map_reduce",
    "mcp.receipt.commit_scope",
)

#: Tools whose answer is consumed exactly, so a notice would break it: `local_classify` returns one
#: label of the list, and whoever compares it with the labels fails if a line is added. `local_job`
#: answers a JSON object, and the tool it ran already carries its own notice in `result`.
_TURN_WAIT_NOTICE_EXCLUDED = frozenset({"local_classify", "local_job"})


def _before_receipt_lines(text: str, notice: str) -> str:
    """`text` with `notice` as a paragraph after the content and before the trailing receipts.

    A receipt is a trailing paragraph that starts like one of `_RECEIPT_KEYS` in the current
    language (the text before its first placeholder), so model text is never taken for one unless
    it ends with exactly such a paragraph.
    """
    prefixes = tuple(
        p
        for key in _RECEIPT_KEYS
        if (p := i18n.t(key, **dict.fromkeys(_RECEIPT_FIELDS, "\x00")).split("\x00")[0])
    )
    paragraphs = text.split("\n\n")
    cut = len(paragraphs)
    while cut > 1 and paragraphs[cut - 1].startswith(prefixes):
        cut -= 1
    return "\n\n".join([*paragraphs[:cut], notice, *paragraphs[cut:]])


_RECEIPT_FIELDS = ("amount", "unit", "tokens", "calls", "parts", "files", "chars")


def _add_turn_wait_notice(result: Any) -> Any:
    """Add a notice for a long turn wait or a call lasting at least 20 minutes (#537, #775).

    Text: a `WARNING_MARKER` paragraph with the other notices, before the trailing receipt lines
    (`_RECEIPT_KEYS`). A dict (`local_extract`): `_local_delegate.turn_wait`, and `warning` only if
    none is there (another warning keeps its exact text). Anything else, or any failure building
    it, returns the result untouched.

    An error (`ERROR_PREFIX`) gets nothing: the notice says the time was the queue and not the
    model, which would contradict an error such as a `read_timeout`; the error text already says
    what failed, and the wait stays in the log (`turn_wait_ms`).
    """
    try:
        if isinstance(result, str) and result.startswith(ERROR_PREFIX):
            return result
        found = _turn_wait_notice()
        token = cancellation.current()
        elapsed = time.monotonic() - token.started if token is not None else 0
        slow = (
            (round(elapsed), i18n.t("mcp.warning.long_call", seconds=round(elapsed)))
            if elapsed >= 1200
            else None
        )
        notices = [
            (name, data) for name, data in (("turn_wait", found), ("long_call", slow)) if data
        ]
        if not notices:
            return result
        if isinstance(result, str):
            warning = "\n\n".join(f"{WARNING_MARKER}{notice}]" for _, (_, notice) in notices)
            return _before_receipt_lines(result, warning)
        if isinstance(result, dict):
            meta = result.get("_local_delegate")
            meta = dict(meta) if isinstance(meta, dict) else {}
            for name, (seconds, notice) in notices:
                meta[name] = {"seconds": seconds, "notice": notice}
                meta.setdefault("warning", notice)
            return {**result, "_local_delegate": meta}
    except Exception:
        pass  # a notice never breaks the answer
    return result


def _with_turn_wait_notice(fn: Callable[..., Any]) -> Callable[..., Any]:
    """`fn` returning its result through `_add_turn_wait_notice`.

    No `functools.wraps`: the SDK built the tool's schema from `fn` already, and `__wrapped__` is
    enough to reach the original.
    """

    def wrapper(*args: Any, **kwargs: Any) -> Any:
        return _add_turn_wait_notice(fn(*args, **kwargs))

    wrapper.__wrapped__ = fn  # type: ignore[attr-defined]
    wrapper.__turn_wait_notice__ = True  # type: ignore[attr-defined]
    return wrapper


def _install_turn_wait_notice() -> None:
    """Wraps every registered tool once, after registration (issue #537).

    The schema was built from the original function at `@mcp.tool`, so it does not change; only
    what runs does. One place for every tool, and the tool bodies stay as they are. The module-level
    functions stay unwrapped: a direct call (tests, hooks) has no call token and no notice anyway.
    The tools of `_TURN_WAIT_NOTICE_EXCLUDED` are left as they are.
    """
    for tool in mcp._tool_manager.list_tools():
        if tool.name in _TURN_WAIT_NOTICE_EXCLUDED:
            continue
        if tool.is_async or getattr(tool.fn, "__turn_wait_notice__", False):
            continue
        tool.fn = _with_turn_wait_notice(tool.fn)


def _log_joined(
    tool: str, path: str | None, result: Any, entry: dict | None, elapsed_s: float
) -> None:
    """REQ-098: the row of a call that got the result of an identical one in flight.

    `coalesced: true`, with no backend call, no local tokens and no saving (`_accounting`): the
    work's own row already counts them. `ok` follows the result, so a failure reaches every caller
    in the log as well.
    """
    call = _CALL_EVENTS.get()
    if call is not None:
        call.joined = True
    entry = entry or {}
    text = (
        result if isinstance(result, str) else json.dumps(result, ensure_ascii=False, default=str)
    )
    _log_event(
        tool=tool,
        model=str(entry.get("model") or ""),
        source=str(entry.get("source") or "inline"),
        chars_in=int(entry.get("chars_in") or 0),
        chars_out=len(text),
        latency_ms=int(elapsed_s * 1000),
        ok=not text.startswith(ERROR_PREFIX),
        tokens_in=0,
        tokens_out=0,
        path=path,
        coalesced=True,
    )


def _with_coalescing(tool: str, fn: Callable[..., Any]) -> Callable[..., Any]:
    """`fn` sharing its work with identical calls in flight (REQ-098, `coalesce`).

    Only a tool call with a cancellation token joins (a `tools/call` or a `local_job`); a direct
    call of the function (CLI, hooks, tests) runs on its own, as before.
    """

    def wrapper(*args: Any, **kwargs: Any) -> Any:
        key = None
        if not args and cancellation.current() is not None:
            # T37: a client with delegation switched off (its plugin disabled) never shares a
            # flight with one that has it on: each gets its own answer.
            key = coalesce.call_key(tool, kwargs, variant=_delegation_off_text())
        if key is None:
            return fn(*args, **kwargs)
        path = kwargs.get("path") if isinstance(kwargs.get("path"), str) else None
        return coalesce.REGISTRY.run(
            key,
            tool,
            lambda: fn(**kwargs),
            on_joined=lambda result, entry, elapsed: _log_joined(
                tool, path, result, entry, elapsed
            ),
        )

    wrapper.__wrapped__ = fn  # type: ignore[attr-defined]
    wrapper.__coalesced__ = True  # type: ignore[attr-defined]
    return wrapper


def _install_coalescing() -> None:
    """Wraps every registered tool once (REQ-098), inside the turn-wait notice.

    Inside, so the notice reads the wait the caller's token got from the shared work.
    `coalesce.EXCLUDED_TOOLS` and calls with `target` run on their own (`coalesce.call_key`).
    """
    for tool in mcp._tool_manager.list_tools():
        if tool.name in coalesce.EXCLUDED_TOOLS:
            continue
        if tool.is_async or getattr(tool.fn, "__coalesced__", False):
            continue
        tool.fn = _with_coalescing(tool.name, tool.fn)


# --- Call guards and event sinks of the extensions (REQ-016, REQ-017 c) -----------------------


class CallRefused(ToolError):
    """An extension stopped a call or withheld its answer. A `ToolError`: the caller reads why."""


def _refusal(refused: extensions.Refused, *, withheld: bool) -> CallRefused:
    moment = "withheld" if withheld else "stopped"
    if refused.reason is not None:
        text = i18n.t(
            f"extensions.call.{moment}", extension=refused.extension, reason=refused.reason
        )
    else:
        text = i18n.t(
            "extensions.call.guard_failed", extension=refused.extension, cause=refused.cause
        )
    return CallRefused(ERROR_PREFIX + text)


def _path_argument(kwargs: Mapping[str, Any]) -> str | None:
    path = kwargs.get("path")
    return path if isinstance(path, str) else None


def _settle_events(tool: str, kwargs: Mapping[str, Any], call: _CallEvents, result: Any) -> None:
    """Every answer reaches the sinks: with its usage row or, if it wrote none, with a `call`
    event. Raises `CallRefused` if a sink refused any of them."""
    if call.count == 0:
        event: dict[str, Any] = {
            "ts": _utcnow().isoformat(timespec="seconds"),
            "tool": tool,
            "ok": not (
                result.startswith(ERROR_PREFIX)
                if isinstance(result, str)
                else _extract_failed(result)
            ),
        }
        fields = {
            "path": _path_argument(kwargs),
            "client": clients.current_client(),
            "user": clients.current_user(),
        }
        event.update({name: value for name, value in fields.items() if value})
        scope = _CALL_EVENTS.set(call)
        try:
            _emit_event(extensions.EVENT_CALL, event)
        finally:
            _CALL_EVENTS.reset(scope)
    if call.refused is not None:
        raise _refusal(call.refused, withheld=True)


def _with_event_sinks(tool: str, fn: Callable[..., Any]) -> Callable[..., Any]:
    """`fn` giving its answer only if no event sink refuses what it did.

    Inside the coalescing: the work of identical calls runs once, and if its row is refused none of
    them gets the answer.
    """

    def wrapper(*args: Any, **kwargs: Any) -> Any:
        if not extensions.load().registry.event_sinks:
            return fn(*args, **kwargs)
        call = _CallEvents()
        scope = _CALL_EVENTS.set(call)
        try:
            result = fn(*args, **kwargs)
        finally:
            _CALL_EVENTS.reset(scope)
        _settle_events(tool, kwargs, call, result)
        return result

    wrapper.__wrapped__ = fn  # type: ignore[attr-defined]
    wrapper.__event_sinks__ = True  # type: ignore[attr-defined]
    return wrapper


def _with_call_guards(tool: str, fn: Callable[..., Any]) -> Callable[..., Any]:
    """`fn` behind every call guard, outside the coalescing: each caller is asked about, also the
    one that would only get the result of another. That one's own row is settled here too.

    The policy of its `path` is also decided and enforced here, for the same reason: the caller that
    joins the work of another never reaches `_check_path`."""

    def wrapper(*args: Any, **kwargs: Any) -> Any:
        if not extensions.load().watches_calls:
            return fn(*args, **kwargs)
        path, target = _path_argument(kwargs), kwargs.get("target")
        decision = extensions.decide(path, tool=tool, origin="mcp") if path else None
        intent = {
            "tool": tool,
            "path": path,
            "user": clients.current_user(),
            "backend": config.backend_origin(),
            "policy": decision,
        }
        if isinstance(target, str):
            intent["target"] = target  # the file the tool is going to write
        try:
            extensions.run_guards(intent)
        except extensions.Refused as refused:
            raise _refusal(refused, withheld=False) from refused
        if path and decision:
            _enforce_policy(path, decision)
        call = _CallEvents()
        scope = _CALL_EVENTS.set(call)
        known = _CALL_POLICY.set((tool, path, decision) if path and decision else None)
        try:
            result = fn(*args, **kwargs)
        finally:
            _CALL_POLICY.reset(known)
            _CALL_EVENTS.reset(scope)
        if call.joined:
            _settle_events(tool, kwargs, call, result)
        return result

    wrapper.__wrapped__ = fn  # type: ignore[attr-defined]
    wrapper.__call_guards__ = True  # type: ignore[attr-defined]
    return wrapper


def _wrap_every_tool(wrap: Callable[[str, Callable[..., Any]], Callable[..., Any]]) -> None:
    """The one place the extensions wrap the tools: all the registered ones, with no exception list.

    What `tools/call` and `local_job` run is `tool.fn`. An `async` tool would escape a synchronous
    wrapper, so it stops the import instead of going out unguarded.
    """
    for tool in mcp._tool_manager.list_tools():
        if tool.is_async:
            raise RuntimeError(f"async_tool_not_covered: {tool.name}")
        tool.fn = wrap(tool.name, tool.fn)


# From the inside out: sinks, coalescing, guards and the turn-wait notice.
_wrap_every_tool(_with_event_sinks)
_install_coalescing()
_wrap_every_tool(_with_call_guards)
_install_turn_wait_notice()
