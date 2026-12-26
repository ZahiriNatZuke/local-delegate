"""Utilidades stdlib para hooks de local-delegate.

Hay dos caminos, y la diferencia es el corazon de F1: ``emit()`` **sugiere** y ``deny()``
**bloquea**. Cuatro mediciones seguidas dijeron que sugerir no cambia la conducta —la ultima con
el aviso acertando ya el tipo de fichero—, asi que lo que tenga que delegarse se decide por regla
y no por consejo.

La telemetria es opt-in y nunca escribe prompts, comandos ni paths: solo evento, categoria,
tamaño y banda. El log se activa con ``LD_HOOK_TELEMETRY_LOG``.
"""

from __future__ import annotations

import contextlib
import contextvars
import hashlib
import json
import os
import re
import sys
import tempfile
import threading
import time
import unicodedata
import uuid
from collections.abc import Mapping
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, NamedTuple, TypeGuard, cast

# --- El entorno de quien pide la línea (F4-read-fixes) -------------------------------------------
#
# Un hook corre en su propio proceso y lee `os.environ`. El daemon escribe también la línea de
# `hook record-read` (`POST /api/hook/record-read`) con el entorno que manda el mod, no con el suyo,
# y atiende peticiones a la vez: no puede tocar `os.environ`. Por eso `enabled`, `record` y
# `block_state` miran `current_environ()`, que es `os.environ` salvo dentro de `run_with_environ`.
_ENVIRON: contextvars.ContextVar[Mapping[str, str] | None] = contextvars.ContextVar(
    "local_delegate_hook_environ", default=None
)


def current_environ() -> Mapping[str, str]:
    """El entorno con el que decide el hook: el de `run_with_environ`, si lo hay; si no, el proceso."""
    value = _ENVIRON.get()
    return os.environ if value is None else value


def _call_with_environ(environ: Mapping[str, str], function, args: tuple):
    _ENVIRON.set(environ)
    return function(*args)


def run_with_environ(environ: Mapping[str, str], function, *args):
    """`function(*args)` viendo `environ` como entorno, en un contexto copiado: no toca `os.environ`
    ni el entorno de otra petición que corra a la vez."""
    return contextvars.copy_context().run(_call_with_environ, environ, function, args)


def utf8_stdio() -> None:
    """stdin and stdout in UTF-8, whatever the system code page says.

    Claude Code writes the hook input in UTF-8 and reads the output as UTF-8. With the settings
    delivery the hook runs as `python "<script>"`, and on Windows that `python` opens its pipes in
    the ANSI code page (cp1252): a path with `ñ` arrived as `Ã±`, `getsize` failed and the read
    hook went quiet; `diseño` no longer matched the prompt rules; a byte with no cp1252 character
    (`Á` = C3 81) broke `json.load`. Fixing it here, not in the registered command, covers the
    installs that already exist: `update` recopies the scripts and leaves settings alone.

    Each hook calls it first thing in `main()`, before reading anything: an encoding can only be
    changed before the first read. Never at import time, because the server imports this module
    and its stdio is the MCP transport. Streams without `reconfigure` (tests swap in a `StringIO`)
    are left as they are.
    """
    for stream in (sys.stdin, sys.stdout):
        encoding = str(getattr(stream, "encoding", "") or "").lower().replace("_", "-")
        if encoding in {"utf-8", "utf8"}:
            continue
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is None:
            continue
        with contextlib.suppress(Exception):
            reconfigure(encoding="utf-8", errors="replace")


def enabled() -> bool:
    """Interruptor del EXPERIMENTO, no el de encendido de un hook. La diferencia importa.

    `LD_HOOK_ENABLED=0` es lo que pone una sesion en rama baseline de un A/B: ni sugiere ni
    registra, para que el log de la rama piloto sea solo del piloto. Por eso apaga tambien la
    telemetria, que en cualquier otro contexto seria un error.

    **Solo puede apagar, nunca encender.** Que un hook este activo lo decide el registro
    (`settings.json`), y de ahi no se sale: cuando la unica puerta era una variable de entorno,
    `install --enable-read-hook` registro el script sin ponerla y el hook quedo instalado e
    inerte, en silencio. Esa es la historia que hay detras de `is_enabled()` en
    `suggest_delegate_read.py`, y la razon de que ningun hook nuevo deba mirar aqui para saber
    si nacio encendido.

    Tambien apaga el interruptor general de la delegacion (REQ-027, `delegation_off`) y el
    `/mcp` → disable del proyecto de Claude Code (`claude_mcp_disabled`): con el servidor
    apagado, avisar o bloquear hacia sus tools solo mandaria al agente a un error.
    """
    env = current_environ()
    if str(env.get("LD_HOOK_ENABLED", "1")).strip().lower() in {"0", "false", "no", "off"}:
        return False
    return not (delegation_off(env) or claude_mcp_disabled(env))


def new_id() -> str:
    """Identificador corto de un aviso o un bloqueo, para poder cruzarlo con lo que pase despues.

    Es lo que hace medible el «aceptado» de la telemetria: el hook y el servidor MCP son procesos
    distintos que escriben en ficheros distintos, y hasta ahora la unica forma de saber si un aviso
    acabo en delegacion era cruzarlos a mano.
    """
    return uuid.uuid4().hex[:12]


#: El clasificador unico de lectura (REQ-019), junto a los scripts.
CLASSIFIER_FILE = "read_classifier.py"
#: Donde viven sus reglas: el clasificador y las palabras que comparte con la puerta de politica.
CLASSIFIER_FILES = (CLASSIFIER_FILE, "command_words.py")
#: Hooks cuyas reglas de lectura viven en el clasificador: su huella lo incluye, asi que cambiar una
#: regla abre un tramo nuevo de P-4 aunque el script no cambie. El clasificador no estampa eventos,
#: asi que no entra en `HASHED_HOOKS` (`tests/test_hook_boundaries.py`).
CLASSIFIER_HOOKS = frozenset({"suggest_delegate_read.py", "suggest_delegate_shell.py"})


def version_de(script: str) -> str:
    """Huella del script que REALMENTE corrio: los ocho primeros hex de su sha256.

    Es un numero de version que nadie tiene que acordarse de subir, y sobre todo no es una segunda
    fuente de verdad —el defecto que mas veces ha mordido en este repo—. Lo que hace falta saber al
    leer una medicion no es que release estaba instalada, sino si el script que corrio era el nuevo
    o el viejo, y eso lo dice el contenido.

    Para los hooks de `CLASSIFIER_HOOKS` la huella es la del script **mas** los ficheros de
    `CLASSIFIER_FILES`: las reglas que deciden estan alli.

    Devuelve `""` si el fichero no se puede leer: un evento sin huella es peor que ninguno, pero
    romperle la lectura al usuario por un hash es mucho peor.
    """
    try:
        path = Path(script)
        data = path.read_bytes()
        if path.name in CLASSIFIER_HOOKS:
            for rules in CLASSIFIER_FILES:
                data += (path.parent / rules).read_bytes()
        return hashlib.sha256(data).hexdigest()[:8]
    except OSError:
        return ""


def context_of(payload: dict, script: str) -> dict:
    """Los campos que lleva TODO evento: que script corrio y en que sesion.

    Sin esto una medicion no se puede leer: el 2026-09-09 catorce lecturas se comportaron con el
    umbral viejo despues de cambiarlo, porque una sesion ya abierta hereda el entorno del lanzador,
    y la muestra mezclo dos politicas sin que se notara.

    La hora de arranque de la sesion no se inventa aqui: con ``session_id`` en cada evento, el
    primer evento de esa sesion en el log ya dice cuando empezo, y agrupar por sesion evita mezclar
    dos politicas en la misma muestra.

    Also `project` and `project_kind` (REQ-016), with the rule and from the directory of the usage
    row: a hook takes them from the `transcript_path` of its input, never from the `cwd`; the mod's
    line has no `transcript_path` and takes the ones `hook_entry.record_read` resolved from its
    `session_id` (`run_with_session_project`). Without a valid source, neither field. A rule that
    raises leaves the event without them, never without the event.
    """
    context = {"version": version_de(script), "session_id": str(payload.get("session_id") or "")}
    context.update(_event_project(payload))
    return context


#: The project of the mod's line (`caller_project`/`caller_project_kind` of `project_identity`), set
#: only inside `run_with_session_project`; `context_of` reads it when its input has no
#: `transcript_path`. Holds a hash and a kind, never a path.
_SESSION_PROJECT: contextvars.ContextVar[Mapping[str, str] | None] = contextvars.ContextVar(
    "local_delegate_session_project", default=None
)


def run_with_session_project(fields: Mapping[str, str] | None, function, *args):
    """`function(*args)` with `fields` as the project of the events it records (the mod's line)."""
    token = _SESSION_PROJECT.set(fields)
    try:
        return function(*args)
    finally:
        _SESSION_PROJECT.reset(token)


def _event_project(payload: object) -> dict:
    """`project` and `project_kind` of a hook event, or `{}`; never raises."""
    try:
        if isinstance(payload, dict) and "transcript_path" in payload:
            fields: Mapping[str, str] | None = project_identity(
                payload.get("transcript_path"), cwd=payload.get("cwd")
            )
        else:
            fields = _SESSION_PROJECT.get()
        if not fields:
            return {}
        event: dict = {}
        if "caller_project" in fields:
            event["project"] = fields["caller_project"]
        if "caller_project_kind" in fields:
            event["project_kind"] = fields["caller_project_kind"]
        return event
    except Exception:
        return {}


# --- Añadir una línea entre procesos (telemetria-escritura-concurrente) ---------------------------
#
# Escriben a la vez en el mismo fichero cada hook, los hilos del daemon (`/api/hook/record-read`) y
# el CLI. En Windows el modo «a» del CRT hace «ir al final + escribir», que no es atómico entre
# procesos: con 6 procesos x 300 líneas se perdía entre el 10 y el 16 % y salían líneas partidas.
# `append_line` toma un cerrojo de fichero, comprueba que lo anterior acaba en salto de línea y
# escribe la línea entera con UN `os.write`. Solo stdlib: los hooks no tienen `filelock`.
#
# En Windows el cerrojo de rango es OBLIGATORIO (no consultivo): cerrar el byte 0 haría fallar a
# quien lee el fichero. Se cierra un byte en `_LOCK_OFFSET`, muy lejos de cualquier final, que nadie
# lee ni escribe. En POSIX, `flock` sobre el fichero entero, que es consultivo y no molesta a nadie.

#: Lo más que espera un hook por el cerrojo. Pasado esto la línea se escribe igual (sin cerrojo,
#: como antes): un hook no se cuelga por la telemetría, y perder la línea sería peor.
APPEND_LOCK_WAIT_S = 1.0
_LOCK_OFFSET = 2**62
_LOCK_POLL_S = 0.002

if os.name == "nt":
    import msvcrt

    #: «Lo tiene otro»: con cualquier otro `errno` (un sistema de ficheros sin cerrojos) no se espera.
    _BUSY_ERRNOS = frozenset({13, 36})  # EACCES, EDEADLK

    def _try_lock(fd: int) -> bool:
        os.lseek(fd, _LOCK_OFFSET, os.SEEK_SET)
        try:
            msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
        except OSError as exc:
            if exc.errno in _BUSY_ERRNOS:
                return False
            raise
        return True

    def _unlock(fd: int) -> None:
        os.lseek(fd, _LOCK_OFFSET, os.SEEK_SET)
        msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)

else:
    import errno
    import fcntl

    _BUSY_ERRNOS = frozenset({errno.EAGAIN, errno.EWOULDBLOCK, errno.EACCES})

    def _try_lock(fd: int) -> bool:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            if exc.errno in _BUSY_ERRNOS:
                return False
            raise
        return True

    def _unlock(fd: int) -> None:
        fcntl.flock(fd, fcntl.LOCK_UN)


@contextlib.contextmanager
def _exclusive(fd: int, wait_s: float):
    """El cerrojo de `fd` mientras dura el bloque, esperando como mucho `wait_s`.

    Da `True` si lo tomó y `False` si no (ocupado todo el plazo, o un sistema de ficheros sin
    cerrojos): quien lo usa sigue igual, porque perder la línea sería peor que arriesgarla.
    """
    deadline = time.monotonic() + wait_s
    locked = False
    while True:
        try:
            locked = _try_lock(fd)
        except OSError:
            break  # no hay cerrojos aquí: no tiene sentido esperar
        if locked or time.monotonic() >= deadline:
            break
        time.sleep(_LOCK_POLL_S)
    try:
        yield locked
    finally:
        if locked:
            try:
                _unlock(fd)
            except OSError:
                pass  # al cerrar el descriptor el sistema lo suelta igual


def _open_shared(path: Path, flags: int) -> int:
    # 0o600: en un /tmp compartido (Linux) otro usuario podría abrirlo y retener el cerrojo.
    return os.open(path, flags | os.O_CREAT | getattr(os, "O_BINARY", 0), 0o600)


def _ends_without_newline(fd: int) -> bool:
    size = os.fstat(fd).st_size
    if size == 0:
        return False
    os.lseek(fd, size - 1, os.SEEK_SET)
    return os.read(fd, 1) != b"\n"


def _tail_has(fd: int, needle: bytes) -> bool:
    size = os.fstat(fd).st_size
    os.lseek(fd, max(0, size - RECORD_ID_TAIL_BYTES), os.SEEK_SET)
    return needle in os.read(fd, RECORD_ID_TAIL_BYTES)


def append_line(path: Path, line: str, *, unless: bytes | None = None) -> bool:
    """Añade `line` (sin el salto final) a `path`, entera, aunque escriban otros a la vez.

    Bajo el cerrojo: si el fichero no acaba en salto de línea (una línea partida de antes), se
    añade uno para que la nueva no quede pegada a ella; con `unless`, si esos bytes ya están en la
    cola del fichero (`RECORD_ID_TAIL_BYTES`) no se escribe y devuelve `False`. Lanza el `OSError`
    de abrir o escribir: quien llama decide si se lo traga.
    """
    data = line.encode("utf-8") + b"\n"
    fd = _open_shared(Path(path), os.O_RDWR | os.O_APPEND)
    try:
        with _exclusive(fd, APPEND_LOCK_WAIT_S):
            if unless is not None and _tail_has(fd, unless):
                return False
            if _ends_without_newline(fd):
                data = b"\n" + data
            while data:  # con `O_APPEND`, al final; en un fichero normal, de una vez
                data = data[os.write(fd, data) :]
        return True
    finally:
        os.close(fd)


#: Set only inside `record_or_raise`: `record` then re-raises a write error instead of swallowing it.
_RECORD_STRICT: contextvars.ContextVar[bool] = contextvars.ContextVar(
    "local_delegate_record_strict", default=False
)


def record_or_raise(function, *args):
    """`function(*args)` with `record` raising its `OSError` instead of swallowing it.

    Only the mod's `record-read` road uses it: there the caller (the daemon endpoint or the
    `record-read` CLI) must know the decision line was not written, so the mod retries it or logs
    `ModRecordLost`. A normal hook never runs here and keeps its best-effort telemetry.
    """
    token = _RECORD_STRICT.set(True)
    try:
        return function(*args)
    finally:
        _RECORD_STRICT.reset(token)


def month_telemetry_path(destination: str, when: datetime) -> Path:
    """The month's file for the configured telemetry log: `telemetry.jsonl` -> `telemetry-202611.jsonl`.

    The configured name is the base and the value of `LD_HOOK_TELEMETRY_LOG` itself never changes
    (REQ-068). The readers (`config.hook_telemetry_files`) know the same shape; a test ties both.
    """
    path = Path(destination)
    return path.with_name(f"{path.stem}-{when:%Y%m}{path.suffix}")


def record(event: str, step_aside: str | None = None, **metadata: object) -> None:
    """Una linea de telemetria. Con ``step_aside`` (por que se aparto el hook, p. ej.
    ``STEP_ASIDE_READ_MOD``) la linea dice que el hook NO actuo y por que: ``reason`` pasa a
    ``step_aside`` y ``suggested`` a falso, para que una medicion no la cuente como aviso del hook."""
    if not enabled():
        return
    destination = str(current_environ().get("LD_HOOK_TELEMETRY_LOG", "")).strip()
    if not destination:
        return
    if step_aside is not None:
        metadata = {
            **metadata,
            "suggested": False,
            "reason": "step_aside",
            "step_aside": step_aside,
        }
    now = datetime.now(UTC)
    payload = {"ts": now.isoformat(), "event": event, **metadata}
    # On the mod's road the same decision can arrive by two roads at once (a late daemon and the
    # process fallback): the `id` check and the write are one locked step (`append_line(unless=)`).
    record_id = mod_record_id(payload) if _RECORD_STRICT.get() else None
    try:
        path = month_telemetry_path(destination, now)
        path.parent.mkdir(parents=True, exist_ok=True)
        append_line(
            path,
            json.dumps(payload, ensure_ascii=False),
            unless=_id_needle(record_id) if record_id else None,
        )
    except OSError:
        # La telemetría es best-effort y corre dentro de un hook del agente: si el destino no se
        # puede crear o escribir (permisos, disco lleno, ruta inválida en LD_HOOK_TELEMETRY_LOG),
        # perder una línea de log es preferible a romperle la operación al usuario.
        # On the mod's `record-read` road (`record_or_raise`) the caller must know instead.
        if _RECORD_STRICT.get():
            raise


# --- Decisiones del mod de lectura (`hook record-read`, plan Ola 5) ------------------------------
#
# Cuando el mod de lectura actua, el hook se aparta, pero la serie de P-4 no puede cortarse: el mod
# llama `hook record-read` y se escribe la MISMA linea que habria escrito el hook, mas `decision`
# y `source: "mod"` para poder separar las dos fuentes al medir.

#: Decision del mod -> (`suggested`, `blocked`, `reason`) de la linea del hook equivalente.
#: Los valores son los que manda `mod/read.js`. Un resumen sustituye a la lectura: cuenta como el
#: bloqueo del hook. Leer entero, cerrar el dialogo o un resumen fallido dejan pasar la lectura.
MOD_DECISIONS: dict[str, tuple[bool, bool, str]] = {
    "summarized": (True, True, "large_prose"),  # con dialogo: eligio resumir con el modelo local
    "auto_summarized": (True, True, "large_prose"),  # sin dialogo: el mod resume solo
    # el mod reutiliza el resumen de un fichero sin cambios (#608): la lectura se sustituye igual,
    # pero sin delegacion nueva (ni `tools/call` ni fila en el log de uso)
    "summary_reused": (True, True, "large_prose"),
    "read_whole": (True, False, "large_prose"),  # con dialogo: eligio leer entero
    "dismissed": (True, False, "large_prose"),  # cerro el dialogo sin elegir: la lectura pasa
    "summary_failed": (True, False, "summary_failed"),  # el resumen fallo: la lectura pasa
    "warned": (True, False, "unclassifiable"),  # via no clasificable: solo aviso
    "not_prose": (False, False, "not_prose"),  # grande pero no prosa (codigo, datos): pasa literal
}
#: Decisiones sin nota de bloqueo (`record_block`): no hay delegacion detras que la recoja, y una
#: nota suelta se la quedaria la siguiente delegacion de la misma ruta en `BLOCK_WINDOW_S` (#608).
MOD_NO_BLOCK_NOTE = frozenset({"summary_reused"})
_MOD_DECISION_NAME = re.compile(r"^[a-z_]{1,32}$")


def mod_decision_fields(decision: object) -> dict:
    """Los campos de decision de una linea de `record-read`. Una decision desconocida se registra
    igual (con `reason: mod_decision`): perder la linea cortaria la serie en silencio."""
    name = str(decision or "")
    if name in MOD_DECISIONS:
        suggested, blocked, reason = MOD_DECISIONS[name]
    else:
        suggested, blocked, reason = False, False, "mod_decision"
        name = name if _MOD_DECISION_NAME.match(name) else "other"
    fields: dict = {"suggested": suggested, "reason": reason, "decision": name, "source": "mod"}
    if blocked:
        fields["blocked"] = True
    return fields


#: El `id` que pone el mod a cada decision (F4-live-fixes): 12 hexadecimales, como `new_id`.
_MOD_RECORD_ID = re.compile(r"^[0-9a-f]{12}$")
#: Cuanto se lee de la cola de la telemetria para ver si ese `id` ya esta escrito. El reintento llega
#: en la siguiente llamada a una tool (segundos despues): unas decenas de lineas, muy por debajo.
RECORD_ID_TAIL_BYTES = 64 * 1024


def mod_record_id(entry: Mapping) -> str | None:
    """El `id` que mando el mod para esta decision, o `None` si no hay o no tiene la forma.

    El mod lo pone UNA vez y lo manda por todas sus vias (daemon, proceso y reintento): en vivo
    (2026-10-23) el daemon contesto despues del tope del mod, que dio la linea por perdida y la
    reintento, y la decision quedo escrita dos veces. Con el mismo `id`, la segunda se descarta.
    """
    value = entry.get("id")
    return value if isinstance(value, str) and _MOD_RECORD_ID.match(value) else None


def _id_needle(record_id: str) -> bytes:
    """`"id": "<record_id>"` as `record` writes it (`json.dumps` with its default separators)."""
    return json.dumps({"id": record_id})[1:-1].encode("utf-8")


def already_recorded(record_id: str) -> bool:
    """Si la cola del destino de la telemetria ya tiene una linea con `record_id`. Lee solo los
    ultimos `RECORD_ID_TAIL_BYTES`; sin destino o sin fichero, `False` (se escribe como siempre)."""
    destination = str(current_environ().get("LD_HOOK_TELEMETRY_LOG", "")).strip()
    if not destination:
        return False
    needle = _id_needle(record_id)
    try:
        with month_telemetry_path(destination, datetime.now(UTC)).open("rb") as stream:
            stream.seek(0, os.SEEK_END)
            size = stream.tell()
            stream.seek(max(0, size - RECORD_ID_TAIL_BYTES))
            tail = stream.read()
    except OSError:
        return False
    return needle in tail


# --- El hook se aparta del mod de lectura (REQ-023, decision 10 del plan) -------------------------
#
# Con el mod de lectura encendido actuaban los dos sobre la misma lectura. El hook se aparta SOLO
# cuando el mod va a hacer exactamente lo que habria hecho el, que son cuatro condiciones a la vez:
#
# 1. la opcion `read_mod_enabled` del plugin, que Claude Code pasa a los hooks como
#    `CLAUDE_PLUGIN_OPTION_READ_MOD_ENABLED`. Sale encendida por defecto (0.41): sin valor guardado
#    la variable no llega, y en un hook del plugin (con `CLAUDE_PLUGIN_DATA`) cuenta como encendida.
#    La entrega por settings no tiene ni la opcion ni esa carpeta: alli actua siempre;
# 2. el latido de SU MISMA sesion (`<CLAUDE_PLUGIN_DATA>/heartbeats/<session_id>.json`, decision 9)
#    dice `read_mod_active` y `process_run`, y tiene menos de 24 h;
# 3. la capa *bloquea* en `on`: en «solo registrar» el mod no actua, y si el hook se apartara la
#    lectura no quedaria en ningun sitio;
# 4. la via es clasificable: una lectura con fichero en disco y alcance conocido, por una tool cuyo
#    resultado el mod sabe sustituir. Lo demas (otro MCP, `git show HEAD:x`) el mod lo deja pasar.
#
# Si falta cualquiera, el hook actua como en la 0.40: si el mod se apaga o falla, el hook vuelve.

#: Opcion de la `userConfig` del plugin, tal como llega al entorno de un hook.
READ_MOD_OPTION = "CLAUDE_PLUGIN_OPTION_READ_MOD_ENABLED"
#: Carpeta de datos del plugin, donde el mod escribe los latidos.
PLUGIN_DATA_VARIABLE = "CLAUDE_PLUGIN_DATA"
#: Un latido mas viejo no dice que el mod siga vivo en esta sesion.
HEARTBEAT_MAX_AGE_S = 24 * 3600
#: Motivo con el que se aparta el hook (`record(step_aside=...)`).
STEP_ASIDE_READ_MOD = "read_mod_active"
#: Tools cuyo resultado sustituye el mod (`READ_SUMMARIZABLE_TOOLS` de `mod/read.js`).
READ_MOD_TOOLS = frozenset({"Read", "Bash", "PowerShell"})
#: Alcances que el mod trata; `unclassifiable` lo deja pasar.
READ_MOD_SCOPES = frozenset({"whole", "range", "partial"})
_SESSION_ID = re.compile(r"^[A-Za-z0-9_-]{1,128}$")


def _parse_instant(value: object) -> datetime | None:
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        moment = datetime.fromisoformat(value.strip())
    except ValueError:
        return None
    return moment if moment.tzinfo is not None else moment.replace(tzinfo=UTC)


def read_mod_active(session_id: object, *, now: datetime | None = None) -> bool:
    """Condicion 2: el latido de ESTA sesion dice que el mod de lectura actua y que
    `process.run` respondio, y es de hace menos de `HEARTBEAT_MAX_AGE_S`."""
    session = str(session_id or "")
    folder = os.environ.get(PLUGIN_DATA_VARIABLE, "").strip()
    if not folder or not _SESSION_ID.match(session):
        return False
    try:
        beat = json.loads((Path(folder) / "heartbeats" / f"{session}.json").read_text("utf-8"))
    except (OSError, ValueError):
        return False
    if not isinstance(beat, dict) or beat.get("session_id") != session:
        return False
    if beat.get("read_mod_active") is not True or beat.get("process_run") not in (True, "ok"):
        return False
    # The mod writes whether it is switched on. A beat from a mod that was switched off since (the
    # option changed, the session kept its file) does not say the mod will act on this read.
    if beat.get("read_mod_enabled") is False:
        return False
    written = _parse_instant(beat.get("at"))
    if written is None:
        return False
    age = ((now or datetime.now(UTC)) - written).total_seconds()
    # Un latido del futuro (reloj movido) no prueba nada: se toleran unos minutos de desfase.
    return -300 <= age < HEARTBEAT_MAX_AGE_S


def read_mod_option_on() -> bool:
    """Condicion 1: la opcion del plugin. Con valor, manda el valor; sin el (nadie la guardo, y
    sale encendida por defecto), cuenta como encendida solo en un hook del plugin."""
    value = os.environ.get(READ_MOD_OPTION)
    if value is not None and value.strip():
        return value.strip().lower() in TRUTHY
    return bool(os.environ.get(PLUGIN_DATA_VARIABLE, "").strip())


def read_mod_covers(payload: dict, classified: dict) -> bool:
    """Las cuatro condiciones de la decision 10. `classified` es la respuesta de
    `read_classifier.classify` para esta llamada (la misma que recibe el mod)."""
    if not read_mod_option_on():
        return False
    if block_state() != "on":
        return False
    if str(payload.get("tool_name") or "") not in READ_MOD_TOOLS:
        return False
    if (
        classified.get("kind") != "read"
        or not classified.get("path")
        or classified.get("scope") not in READ_MOD_SCOPES
    ):
        return False
    return read_mod_active(payload.get("session_id"))


def emit(event: str, context: str, **metadata: Any) -> None:
    """Camino CONSULTIVO: le pasa un texto al modelo y el modelo hace lo que quiera con el."""
    if not enabled():
        return
    record(event, suggested=True, **metadata)
    print(
        json.dumps(
            {
                "hookSpecificOutput": {
                    "hookEventName": event,
                    "additionalContext": context,
                }
            },
            ensure_ascii=False,
        )
    )


def deny(event: str, message: str, **metadata: Any) -> None:
    """Camino que BLOQUEA: la tool no llega a ejecutarse y el modelo lee ``message``.

    El contrato es el de ``PreToolUseHookSpecificOutput``: ``permissionDecision`` acepta
    ``allow``, ``deny``, ``ask`` y ``defer``, y ``permissionDecisionReason`` —aqui ``message``— es
    el texto que ve quien recibe el bloqueo. Se llama asi, y no ``reason``, porque ``reason`` es el
    campo con el que la telemetria de los hooks etiqueta cada decision y los dos viajan juntos
    (antes ``motivo``; ver `FILE_NAMES` y `legacy_names`). Ese texto **tiene que nombrar la
    salida**: una regla que dice «no» sin decir por donde se pasa es una regla que se acaba
    apagando.

    No se usa ``updatedInput``, que seria la forma de reescribir la llamada en vez de rechazarla:
    el permiso del usuario se evalua sobre la entrada original, asi que cambiarla por debajo
    ejecuta algo distinto de lo que se autorizo. Esa puerta se cerro con datos en la 0.27.0.
    """
    if not enabled():
        return
    record(event, suggested=True, blocked=True, **metadata)
    print(
        json.dumps(
            {
                "hookSpecificOutput": {
                    "hookEventName": event,
                    "permissionDecision": "deny",
                    "permissionDecisionReason": message,
                }
            },
            ensure_ascii=False,
        )
    )


# --- Nombres en disco (REQ-012) -----------------------------------------------------------------
#
# `(viejo, nuevo)` de cada fichero que comparten los hooks y el daemon. Se ESCRIBE solo el nuevo; el
# viejo se sigue LEYENDO porque un hook o un daemon de una version anterior puede seguir instalado
# (y escribiendo). Es la copia minima de `local_delegate.legacy_names.FILE_NAMES`;
# `tests/test_hook_legacy_names.py` exige que sean iguales.
FILE_NAMES: dict[str, tuple[str, str]] = {
    "block_notes": ("local-delegate-bloqueos.jsonl", "local-delegate-blocks.jsonl"),
    "call_notes_dir": ("local-delegate-llamadas", "local-delegate-calls"),
    "health_prefix": ("local-delegate-salud-", "local-delegate-health-"),
    # En `LOG_DIR`: lo escribe solo el daemon, con el nombre nuevo, y lo lee `cooled_model`. Gana
    # el nuevo; el viejo cubre un daemon de una version anterior.
    "cooldown_state": ("enfriamiento.json", "cooldown.json"),
}

#: Claves viejas -> nuevas del estado de enfriamiento. Copia de
#: `local_delegate.legacy_names.FORMATS["cooldown_state"]["keys"]` (mismo test de igualdad).
COOLDOWN_STATE_KEYS: dict[str, str] = {
    "fallos": "failures",
    "espera_s": "wait_s",
    "hasta": "until",
    "reentradas": "reentries",
}


# --- Salud del backend ------------------------------------------------------------------------
#
# Una regla que bloquea una lectura tiene que saber si hay a donde delegar: si el backend local no
# responde, bloquear deja al agente sin forma de leer el fichero, y eso se apaga el primer dia.
#
# El dato NO puede salir de las delegaciones anteriores, aunque seria lo barato. Seria un circulo
# cerrado: sin delegaciones no hay marca fresca, sin marca fresca no se bloquea, y sin bloqueo no
# hay delegaciones. Con adopcion cero medida cuatro veces, la regla no arrancaria nunca. Asi que el
# hook se lo pregunta el mismo al backend, y guarda la respuesta un rato para no pagarlo en cada
# lectura.


def _health_path() -> Path:
    """Un fichero por endpoint, no uno global.

    Con uno solo, la marca de un backend valdria para otro: basta cambiar
    `LOCAL_DELEGATE_BASE_URL` —o correr un test contra un puerto muerto— para heredar el «esta
    vivo» del anterior. Lo caza un test de instalacion que apuntaba a un puerto donde no hay nadie
    y recibia un bloqueo, porque la marca del backend de verdad seguia fresca.
    """
    base = os.environ.get("LOCAL_DELEGATE_BASE_URL", "http://127.0.0.1:9292/v1")
    digest = hashlib.sha256(base.encode("utf-8", "replace")).hexdigest()[:12]
    return Path(tempfile.gettempdir()) / f"{FILE_NAMES['health_prefix'][1]}{digest}.json"


# Plazo de la sonda según el origen del backend (REQ-033): el hook corre en cada lectura y no puede
# esperar a un servidor lejano, pero con uno remoto sano 0,3 s lo daría por muerto (un VPS por la
# tailnet o una API de pago tardan más que eso solo en el TLS) y apagaría el bloqueo en silencio.
PROBE_TIMEOUT_LOCAL_S = 0.3
PROBE_TIMEOUT_REMOTE_S = 1.5
PROBE_TIMEOUT_PAID_S = 3.0
# A user-set deadline (REQ-006) replaces the three above. Outside this range, or not a number, it is
# ignored: under 0.1 s even a local backend times out, and over 10 s every read would hang on it.
PROBE_TIMEOUT_VARIABLE = "LOCAL_DELEGATE_PROBE_TIMEOUT_S"
PROBE_TIMEOUT_MIN_S = 0.1
PROBE_TIMEOUT_MAX_S = 10.0
_LOCAL_HOST_SUFFIXES = (".local", ".lan", ".ts.net", ".internal", ".home.arpa", ".localdomain")


def _host_is_local(host: str) -> bool:
    """Loopback, red privada o nombre de la red propia: lo mismo que `config.backend_is_llamaswap`.

    Duplicado a propósito: el hook no importa `config` (cargaría el paquete entero en cada lectura).
    """
    import ipaddress

    host = host.lower().rstrip(".")
    if not host or host in {"localhost", "localhost.localdomain"}:
        return True
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return "." not in host or host.endswith(_LOCAL_HOST_SUFFIXES)
    return (
        ip.is_loopback
        or ip.is_private
        or ip.is_link_local
        or ip in ipaddress.ip_network("100.64.0.0/10")
    )


def parse_probe_timeout(raw: str) -> float | None:
    """The deadline written in `LOCAL_DELEGATE_PROBE_TIMEOUT_S`, or None if it is not usable."""
    try:
        value = float(raw.strip())
    except ValueError:
        return None
    # NaN fails both comparisons and infinity the upper one: no separate check needed.
    return value if PROBE_TIMEOUT_MIN_S <= value <= PROBE_TIMEOUT_MAX_S else None


def probe_timeout_s(base_url: str | None = None) -> float:
    """Plazo de la sonda: corto para un backend local, mayor para uno remoto o de pago.

    `LOCAL_DELEGATE_BACKEND_ORIGIN=local|remote` (un túnel) y `LOCAL_DELEGATE_BACKEND_KIND=other`
    (una API de pago en un host que parece local) mandan sobre lo que dice el host, igual que en
    `config`.

    A valid `LOCAL_DELEGATE_PROBE_TIMEOUT_S` wins over all of them.
    """
    override = parse_probe_timeout(os.environ.get("LOCAL_DELEGATE_PROBE_TIMEOUT_S", ""))
    if override is not None:
        return override

    from urllib.parse import urlsplit

    url = base_url or os.environ.get("LOCAL_DELEGATE_BASE_URL", "http://127.0.0.1:9292/v1")
    kind = os.environ.get("LOCAL_DELEGATE_BACKEND_KIND", "auto").strip().lower()
    origin = os.environ.get("LOCAL_DELEGATE_BACKEND_ORIGIN", "auto").strip().lower()
    try:
        host = urlsplit(url).hostname or ""
    except ValueError:
        host = ""
    if kind in {"other", "paid", "api"}:
        return PROBE_TIMEOUT_PAID_S
    if origin == "local":
        return PROBE_TIMEOUT_LOCAL_S
    if origin == "remote":
        return PROBE_TIMEOUT_REMOTE_S
    if _host_is_local(host):
        return PROBE_TIMEOUT_LOCAL_S
    # Un host público sin declarar es una API de pago (como en `config.backend_is_llamaswap`).
    return PROBE_TIMEOUT_REMOTE_S if kind in {"llama-swap", "llamaswap"} else PROBE_TIMEOUT_PAID_S


def _probe(timeout_s: float) -> bool:
    """¿Contesta alguien en el endpoint? Un GET a /models con un plazo muy corto.

    La pregunta es si el backend **esta escuchando**, no si nos autoriza a nosotros: quien delega
    es el servidor MCP, que si tiene la credencial. Por eso un 401 o un 403 cuentan como «si
    esta»: alguien contesto. El hook casi nunca tiene la clave —la tiene el lanzador del daemon,
    y el hook hereda el entorno del cliente—, asi que tratar el 401 como «no hay backend» dejaria
    el bloqueo permanentemente apagado en cualquier maquina con el backend protegido. Medido en
    vivo: aqui `GET /v1/models` sin credencial responde 401, y el backend estaba perfectamente.

    Solo es «no esta» lo que no llega a haber respuesta: conexion rechazada, plazo agotado, o una
    URL que ni siquiera se puede construir.
    """
    # `urllib` aquí y no arriba: cuesta ~25 ms de importación y `hook classify` (una vez por
    # llamada que pasa el prefiltro del mod) importa este módulo sin preguntar nunca al backend.
    import urllib.error
    import urllib.request

    base = os.environ.get("LOCAL_DELEGATE_BASE_URL", "http://127.0.0.1:9292/v1").rstrip("/")
    api_key = os.environ.get("LOCAL_DELEGATE_API_KEY", "").strip()
    try:
        # El `Request` se construye DENTRO del try: con una `LOCAL_DELEGATE_BASE_URL` mal escrita
        # lanza `ValueError` en el constructor, no al abrir, y eso reventaria el hook entero y con
        # el la lectura del usuario.
        request = urllib.request.Request(f"{base}/models", method="GET")
        if api_key:
            request.add_header("Authorization", f"Bearer {api_key}")
        # Sin proxy del entorno: la clave del backend no debe pasar por `HTTP_PROXY` (T87, H2).
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(request, timeout=timeout_s) as response:
            return response.status < 500
    except urllib.error.HTTPError:
        # 401, 403, 404... da igual cual: hubo respuesta, luego hay alguien escuchando.
        return True
    except Exception:
        # Cualquier cosa: conexion rechazada, plazo agotado, 401, una URL invalida en la variable.
        # Ninguna es motivo para romperle la lectura al usuario, y todas significan lo mismo aqui.
        return False


def backend_available(
    *, ttl_s: float = 60.0, timeout_s: float | None = None, marker: Path | None = None
):
    """¿Hay a donde delegar ahora mismo? Ante la duda, **False**, que es lo que no bloquea.

    La respuesta se cachea ``ttl_s`` segundos en un fichero, asi que el sondeo se paga como mucho
    una vez por minuto y no una vez por lectura. Una marca ilegible, corrupta o vieja no se
    interpreta: se vuelve a preguntar.
    """
    marker_file = marker or _health_path()
    now = time.time()
    # Una marca ausente, ilegible, corrupta o con campos raros no se interpreta: se ignora y se
    # vuelve a sondear (son exactamente las excepciones que puede dar leerla y parsearla).
    with contextlib.suppress(OSError, ValueError, KeyError, TypeError):
        data = json.loads(marker_file.read_text(encoding="utf-8"))
        if now - float(data["ts"]) < ttl_s:
            return bool(data["ok"])

    available = _probe(probe_timeout_s() if timeout_s is None else timeout_s)
    try:
        marker_file.write_text(json.dumps({"ts": now, "ok": available}), encoding="utf-8")
    except OSError:
        # Sin cache se sondea mas a menudo; es lento, no incorrecto.
        pass
    return available


# --- Estado del bloqueo (REQ-F1-11) ---------------------------------------------------------------
#
# El apagado en caliente no puede ser una variable de entorno: una sesion abierta hereda el entorno
# del lanzador (medido: catorce lecturas con el umbral viejo), asi que el unico freno que funciona
# sin cerrar nada es algo que el hook lea en cada invocacion y que el usuario pueda tocar a mano.
# Un fichero cumple las dos cosas. La variable sigue siendo la que ENCIENDE; el fichero gana y apaga.

TRUTHY = {"1", "true", "yes", "on"}

#: El fichero que apaga el bloqueo, en `~/.claude/`. Desde la 0.38.0 los hooks leen solo los
#: nombres nuevos: ni aplican ni detectan los viejos; de avisar se encarga `doctor`.
SWITCH_FILE_NAME = "local-delegate-block-off"


def _home(environ: Mapping[str, str]) -> Path:
    """La carpeta personal segun `environ` (lo que mira `Path.home()`); sin ella, la del proceso.
    Espejo de `read_switch.home`: este modulo es stdlib suelto y no puede importarlo."""
    value = str(environ.get("USERPROFILE" if os.name == "nt" else "HOME") or "").strip()
    return Path(value) if value else Path.home()


def switch_path(environ: Mapping[str, str] | None = None) -> Path:
    """Donde vive el fichero que apaga el bloqueo. Fuera de `~/.claude/hooks/local-delegate/`, que
    el instalador reescribe y poda. `environ`: el entorno del cliente (el daemon clasifica con el
    que manda el mod); sin el, el del proceso."""
    env = current_environ() if environ is None else environ
    target = str(env.get("LD_HOOK_READ_SWITCH_FILE") or "").strip()
    return Path(target) if target else _home(env) / ".claude" / SWITCH_FILE_NAME


def switch_on(environ: Mapping[str, str] | None = None) -> bool:
    """¿Esta puesto el fichero que apaga el bloqueo?"""
    return switch_path(environ).exists()


def block_state(environ: Mapping[str, str] | None = None) -> str:
    """`on`, `off_file` u `off_variable` (antes `encendido`, `apagado_fichero` y
    `apagado_variable`). Va en cada evento, para que una medicion sepa en que estado estaba la regla
    cuando decidio. `environ`: el entorno del cliente; sin el, el del proceso."""
    env = current_environ() if environ is None else environ
    if switch_on(env):
        return "off_file"
    if str(env.get("LD_HOOK_READ_BLOCK") or "0").strip().lower() in TRUTHY:
        return "on"
    return "off_variable"


# --- El interruptor general de la delegacion (REQ-027, T25) --------------------------------------
#
# `local-delegate on|off` borra o escribe `delegation-off.json` en la carpeta de datos POR DEFECTO;
# con el fichero puesto no delega nadie: ni los hooks (aqui), ni el mod (`common.js`), ni el
# servidor (`switch.py`). La ruta no mira `LOCAL_DELEGATE_LOG_DIR` (T92, H1): esa variable puede
# valer distinto en cada proceso, y el interruptor tiene que ser el mismo para todos
# (`read_switch.delegation_off_path` lo explica). Este modulo es stdlib suelto y no puede importar
# `read_switch`: lleva su espejo del nombre y de la carpeta, y `tests/test_switch.py` ata los tres.

#: El fichero del interruptor general (`read_switch.DELEGATION_OFF_FILE`).
DELEGATION_OFF_FILE = "delegation-off.json"

#: El nombre del servidor en `~/.claude.json` (`install.SERVER_NAME`).
MCP_SERVER_NAME = "local-delegate"

#: Las listas donde `/mcp` → disable deja el servidor, por proyecto (`checks._CLAUDE_DISABLED_KEYS`).
CLAUDE_DISABLED_KEYS = ("disabledMcpServers", "disabledMcpjsonServers")


def _data_dir_of(environ: Mapping[str, str]) -> Path:
    """La carpeta de datos por defecto segun `environ`, como `read_switch.data_dir`: sin mirar
    `LOCAL_DELEGATE_LOG_DIR` (el daemon decide con el entorno que manda el mod, no con el suyo)."""
    if sys.platform == "win32":
        base = Path(environ.get("LOCALAPPDATA") or _home(environ) / "AppData" / "Local")
    elif sys.platform == "darwin":
        base = _home(environ) / "Library" / "Application Support"
    else:
        xdg = str(environ.get("XDG_DATA_HOME") or "").strip()
        base = Path(xdg) if xdg else _home(environ) / ".local" / "share"
    return base / "local-delegate"


def delegation_off_path(environ: Mapping[str, str] | None = None) -> Path:
    """Donde vive el interruptor general."""
    env = current_environ() if environ is None else environ
    return _data_dir_of(env) / DELEGATION_OFF_FILE


def delegation_off(environ: Mapping[str, str] | None = None) -> bool:
    """¿Esta apagada la delegacion entera? Basta con que el fichero exista."""
    try:
        return delegation_off_path(environ).exists()
    except OSError:
        return False


def _path_key(path: str) -> str:
    return os.path.normcase(os.path.normpath(os.path.abspath(path)))


#: `~/.claude.json` ya leido, por `(ruta, mtime, tamaño)`: un hook llama a `enabled` varias veces.
_CLAUDE_JSON_CACHE: dict[tuple[str, int, int], dict] = {}

#: T92, H9: tope de tamaño de `~/.claude.json` para leerlo en un hook. Cada hook es un proceso
#: nuevo y lo parsearia entero; por encima (hoy pesa unos cientos de KB) no se lee y no se aplica
#: la parte de `/mcp` del proyecto: el hook sigue como si el servidor estuviera habilitado. El mod
#: lleva el mismo tope (`common.js`, `CLAUDE_JSON_MAX_BYTES`).
CLAUDE_JSON_MAX_BYTES = 8 * 1024 * 1024


def _claude_json(environ: Mapping[str, str]) -> dict:
    target = _home(environ) / ".claude.json"
    try:
        info = target.stat()
        if info.st_size > CLAUDE_JSON_MAX_BYTES:
            return {}
        key = (str(target), info.st_mtime_ns, info.st_size)
        cached = _CLAUDE_JSON_CACHE.get(key)
        if cached is None:
            data = json.loads(target.read_text(encoding="utf-8-sig"))
            cached = data if isinstance(data, dict) else {}
            _CLAUDE_JSON_CACHE.clear()
            _CLAUDE_JSON_CACHE[key] = cached
        return cached
    except (OSError, ValueError):
        return {}


def claude_mcp_disabled(environ: Mapping[str, str] | None = None) -> bool:
    """¿Apago `/mcp` nuestro servidor en el proyecto de esta sesion de Claude Code?

    Solo dentro de un hook de Claude Code, que es quien pone `CLAUDE_PROJECT_DIR`: Codex y el
    daemon no lo tienen, y alli no aplica. El proyecto es la entrada de esa carpeta en
    `~/.claude.json` o, sin ella, la de su antecesor mas cercano que tenga una (como `doctor`)."""
    env = current_environ() if environ is None else environ
    project = str(env.get("CLAUDE_PROJECT_DIR") or "").strip()
    if not project:
        return False
    projects = _claude_json(env).get("projects")
    if not isinstance(projects, dict):
        return False
    by_path = {
        _path_key(key): value
        for key, value in projects.items()
        if isinstance(key, str) and isinstance(value, dict)
    }
    start = Path(_path_key(project))
    for candidate in (start, *start.parents):
        entry = by_path.get(_path_key(str(candidate)))
        if entry is None:
            continue
        return any(
            isinstance(entry.get(name), list) and MCP_SERVER_NAME in entry[name]
            for name in CLAUDE_DISABLED_KEYS
        )
    return False


# --- El modelo del resumen en enfriamiento (REQ-F1-10) -------------------------------------------
#
# Bloquear hacia un modelo que el servidor no va a llamar deja al agente peor que antes. El estado lo
# escribe el servidor en `LOG_DIR/cooldown.json`; el hook es stdlib y no puede importar `config`,
# asi que lleva su copia de los defectos, y `tests/test_f1_conformance.py` la ata a `config.py`. Con
# un `LOCAL_DELEGATE_MODEL_*` distinto en el lanzador del daemon y no en el cliente, el hook mira el
# defecto: ante la duda no se entera del enfriamiento y sigue bloqueando, como antes de esta guarda.

DEFAULT_MODELS = {"long": "qwen38-27b", "mechanical": "gemma3-4b"}
LONG_THRESHOLD_CHARS = 6000


def log_dir() -> Path:
    """`LOG_DIR` como lo resuelve `config.py` (`platformdirs.user_data_dir`, sin autor)."""
    target = os.environ.get("LOCAL_DELEGATE_LOG_DIR", "").strip()
    if target:
        return Path(target)
    if sys.platform == "win32":
        return (
            Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local")
            / "local-delegate"
        )
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "local-delegate"
    base = os.environ.get("XDG_DATA_HOME", "").strip()
    return (Path(base) if base else Path.home() / ".local" / "share") / "local-delegate"


# --- The project of a session (usage-log-project-and-own-repo-exclusion, REQ-001 to REQ-003) ------
#
# Every usage row, every hook event and the mod's line say which Claude Code project they came
# from, as a salted one-way hash and a kind: `self` (this repo, `local-delegate`) or `other`. The
# rule lives ONCE and here, because the hooks are loose stdlib scripts that cannot import the
# package; `attribution` re-exports it.
#
# The project is the name of the directory Claude Code keeps the session's transcript in, right
# under `~/.claude/projects` (every path separator of the `cwd` becomes `-`). Nothing is read from
# disk to decide it: the name comes from the transcript path alone, so it also works for a
# directory that no longer exists.
#
# The salt and the list of extra own projects live in `LOG_DIR`, which always comes from the
# PROCESS environment (`log_dir()`, never `current_environ()`): the daemon writes the mod's line
# with the environment the mod sends, and reading `LOG_DIR` from it would let a request create
# files anywhere (the class of failure closed in 0.41.1). Both are read once per process and per
# path; the cache key is the file's path because the suite changes `LOCAL_DELEGATE_LOG_DIR` in
# every test.

#: The public name of this repo: a project whose directory name holds it as a whole segment is
#: `self`. (A constant of the package; the hooks keep their own copy because they cannot import it.)
SELF_PROJECT_NAME = "local-delegate"
#: Prefix of the project hash, so it is never the plain hash of a name someone else hashes.
PROJECT_HASH_PREFIX = "local-delegate-project:"
#: The salt's file in `LOG_DIR`: 64 random hex characters, readable only by the user.
PROJECT_SALT_FILE = "project-salt"
#: The list of extra own projects in `LOG_DIR`: `{"names": ["<name or path>", ...]}`.
SELF_PROJECTS_FILE = "self-projects.json"
#: Above this size the list counts as empty: it is read in every hook event.
SELF_PROJECTS_MAX_BYTES = 64 * 1024
#: An entry with fewer alphanumeric characters than this, once normalized, is ignored.
SELF_PROJECT_MIN_CHARS = 3
#: How long the search of a session's transcript may take (the budget of `attribution`).
PROJECT_SEARCH_BUDGET_S = 0.050

_SALT_SHAPE = re.compile(r"^[0-9a-f]{64}$")
_NOT_ALNUM = re.compile(r"[^A-Za-z0-9]")
#: Claude Code names a main transcript `<session id>.jsonl`, and the id is a UUID (all 353 of this
#: machine on 2026-11-10). Anything else never becomes a path.
_SESSION_UUID = re.compile(
    r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}"
)
_SALTS: dict[str, str] = {}
_SELF_ENTRIES: dict[str, tuple[str, ...]] = {}
_SESSION_TRANSCRIPTS: dict[tuple[str, str], Path | None] = {}


def projects_root() -> Path:
    """`~/.claude/projects` of the PROCESS (`Path.home()`, like `attribution._projects_root`).

    Never the `HOME` or `USERPROFILE` a request brings: the caller would choose which folder is
    walked, and the hash could come from another root than the row's.
    """
    return Path.home() / ".claude" / "projects"


def normalize_project_name(text: str) -> str:
    """Every character outside ASCII `[A-Za-z0-9]` becomes `-`, and all of it lower case.

    The same for a directory name and for a list entry (`Diseño` → `dise-o`), so the comparison
    does not depend on what Claude Code does with those letters.
    """
    return _NOT_ALNUM.sub("-", text).lower()


def _read_salt(path: Path) -> str | None:
    """The salt in `path`; `None` if it is missing (`FileNotFoundError` propagates) or invalid."""
    with open(path, "rb") as stream:
        text = stream.read(4096).decode("ascii", "replace").strip()
    return text if _SALT_SHAPE.match(text) else None


def _new_salt_file(directory: Path) -> tuple[str, str]:
    """A temporary file in `directory` that already holds a fresh salt: `(salt, temporary path)`."""
    salt = os.urandom(32).hex()
    descriptor, temporary = tempfile.mkstemp(dir=directory, prefix=".project-salt.", suffix=".tmp")
    try:
        with os.fdopen(descriptor, "w", encoding="ascii") as stream:
            stream.write(salt)
        with contextlib.suppress(OSError):
            os.chmod(temporary, 0o600)
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(temporary)
        raise
    return salt, temporary


def _repair_salt(path: Path) -> str | None:
    """Replace an empty or invalid salt file with a valid one, under a lock; `None` if it cannot.

    Under the lock it reads again: another process may have repaired it a moment before, and a
    valid salt is never overwritten.
    """
    fd = _open_shared(path.with_name(PROJECT_SALT_FILE + ".lock"), os.O_RDWR)
    try:
        with _exclusive(fd, APPEND_LOCK_WAIT_S) as locked:
            if not locked:
                return None
            try:
                current = _read_salt(path)
            except FileNotFoundError:
                current = None
            if current is not None:
                return current
            salt, temporary = _new_salt_file(path.parent)
            try:
                os.replace(temporary, path)
            except OSError:
                with contextlib.suppress(OSError):
                    os.unlink(temporary)
                return None
            return salt
    finally:
        os.close(fd)


def _create_salt(path: Path) -> str | None:
    """Create the salt atomically and with its content: a temporary file linked to the final
    name, which fails if it already exists. If another process won, its salt is the one."""
    path.parent.mkdir(parents=True, exist_ok=True)
    salt, temporary = _new_salt_file(path.parent)
    try:
        try:
            os.link(temporary, path)
        except FileExistsError:
            existing = _read_salt(path)
            return existing if existing is not None else _repair_salt(path)
        except OSError:
            # No hard links on this file system: the repair path creates it under the lock.
            return _repair_salt(path)
        return salt
    finally:
        with contextlib.suppress(OSError):
            os.unlink(temporary)


def project_salt(directory: Path | None = None) -> str | None:
    """The local salt of the project hash (`LOG_DIR/project-salt`), or `None` if it cannot be read,
    created or repaired. Read once per process and per path; a failure is not cached."""
    path = Path(directory if directory is not None else log_dir()) / PROJECT_SALT_FILE
    key = str(path)
    cached = _SALTS.get(key)
    if cached is not None:
        return cached
    try:
        try:
            salt = _read_salt(path)
        except FileNotFoundError:
            salt = _create_salt(path)
        else:
            if salt is None:
                salt = _repair_salt(path)
    except (OSError, ValueError):
        return None
    if salt is not None:
        _SALTS[key] = salt
    return salt


def self_project_entries(directory: Path | None = None) -> tuple[str, ...]:
    """The normalized entries of `LOG_DIR/self-projects.json`, read once per process and per path.

    A file above `SELF_PROJECTS_MAX_BYTES`, missing, unreadable or with another shape is an empty
    list, without error. Entries that are not text, or that have fewer than
    `SELF_PROJECT_MIN_CHARS` alphanumeric characters once normalized, are ignored. Its content is
    never logged.
    """
    path = Path(directory if directory is not None else log_dir()) / SELF_PROJECTS_FILE
    key = str(path)
    if key in _SELF_ENTRIES:
        return _SELF_ENTRIES[key]
    entries: tuple[str, ...] = ()
    try:
        with open(path, "rb") as stream:
            data = stream.read(SELF_PROJECTS_MAX_BYTES + 1)
        if len(data) <= SELF_PROJECTS_MAX_BYTES:
            parsed = json.loads(data.decode("utf-8-sig"))
            names = parsed.get("names") if isinstance(parsed, dict) else None
            if isinstance(names, list):
                kept = []
                for name in names:
                    if not isinstance(name, str):
                        continue
                    entry = normalize_project_name(name).strip("-")
                    if sum(c.isalnum() for c in entry) >= SELF_PROJECT_MIN_CHARS:
                        kept.append(entry)
                entries = tuple(dict.fromkeys(kept))
    except (OSError, ValueError, RecursionError):
        entries = ()
    _SELF_ENTRIES[key] = entries
    return entries


def _holds_segment(name: str, entry: str) -> bool:
    """Whether `entry` is a whole segment of `name`: a `-` or the start on its left, and a `-` or
    the end on its right (both already normalized)."""
    return f"-{entry}-" in f"-{name}-"


def project_kind_of(name: str, *, directory: Path | None = None) -> str:
    """`self` if the directory name holds the repo's name or an entry of the list as a whole
    segment; `other` otherwise."""
    normalized = normalize_project_name(name)
    if _holds_segment(normalized, SELF_PROJECT_NAME):
        return "self"
    if any(_holds_segment(normalized, entry) for entry in self_project_entries(directory)):
        return "self"
    return "other"


def project_hash(name: str, salt: str) -> str:
    """16 hex characters of `sha256(prefix + salt + ":" + name in lower case)`."""
    data = f"{PROJECT_HASH_PREFIX}{salt}:{name.lower()}".encode("utf-8", "replace")
    return hashlib.sha256(data).hexdigest()[:16]


def project_directory(transcript_path: object, root: Path | None = None) -> str | None:
    """The name of the project directory of a transcript, or `None` if the path is not valid.

    Valid: it hangs from `root` (by default `projects_root()`) at least one directory deep and ends
    in `.jsonl`. The check is lexical and touches nothing on disk: the server calls it on the path
    of every delegation.
    """
    if isinstance(transcript_path, Path):
        transcript_path = str(transcript_path)
    if not isinstance(transcript_path, str) or not transcript_path.strip():
        return None
    path = Path(os.path.abspath(transcript_path.strip()))
    base = Path(os.path.abspath(root if root is not None else projects_root()))
    if path.suffix.lower() != ".jsonl":
        return None
    parts, base_parts = path.parts, base.parts
    if len(parts) < len(base_parts) + 2:
        return None
    if [os.path.normcase(p) for p in parts[: len(base_parts)]] != [
        os.path.normcase(p) for p in base_parts
    ]:
        return None
    return parts[len(base_parts)]


# --- The local names of the projects (dashboard-project-filter) -----------------------------------
#
# The usage log only carries the salted hash, so the dashboard keeps a separate map,
# `LOG_DIR/project-names.json` (`{"version": 2, "names": {"<hash>": {"name", "label", "path"}}}`),
# to show a readable name: `name` is the folder that enters the hash, `label` the last folder of
# the real path and `path` that path, when a `cwd` that encodes to the folder is known. It is written where and when the hash is computed (`project_fields`), by the
# same process and in the same `LOG_DIR` of the process environment (D12 of the earlier change),
# and it never leaves the machine: no usage row, hook event or backfill entry carries the name.
#
# Several processes (the daemon and its threads, the stdio server, one process per hook event,
# `recompute-cost`) may add a name at the same moment. A writer takes a thread lock and a file
# lock (`project-names.json.lock`), reads the map again under them, and replaces it whole with a
# temporary file and `os.replace`: a reader sees the old map or the new one, never half of one.
# Recording a name is best effort: if the lock is busy, the map is unreadable or full, nothing is
# written and the tool, the hook or the backfill goes on (the panel then says "unnamed project").

#: The map's file in `LOG_DIR`.
PROJECT_NAMES_FILE = "project-names.json"
#: Version of the map's document: 2 keeps `{"name", "label", "path"}` per hash; a version 1 entry
#: (a bare name) is still read.
PROJECT_NAMES_VERSION = 2
#: Entries the map keeps at most: a new project beyond this stays without a name.
PROJECT_NAMES_MAX_ENTRIES = 1000
#: Above this size the map counts as empty when read, and is never written this big.
PROJECT_NAMES_MAX_BYTES = 2 * 1024 * 1024
#: A directory name (or a label) longer than this is not recorded (no file system gives longer).
PROJECT_NAME_MAX_CHARS = 255
#: A project path longer than this is not recorded; the label then comes from the folder name.
PROJECT_PATH_MAX_CHARS = 1024
#: How much of the head of a transcript is read, at most, to find its `cwd`.
PROJECT_CWD_MAX_BYTES = 64 * 1024
#: How long a writer waits for the map's lock before giving up this time.
PROJECT_NAMES_LOCK_WAIT_S = 0.25
#: How many times `os.replace` is retried while a reader holds the map open (Windows).
_REPLACE_ATTEMPTS = 5

_PROJECT_HASH_SHAPE = re.compile(r"[0-9a-f]{16}")
#: C0 and C1 controls, line and paragraph separators and the bidirectional overrides: none of them
#: belongs in a folder name, and the last ones could make a name look like another on the panel.
_CONTROL_CHARS = re.compile("[\x00-\x1f\x7f-\x9f\u2028\u2029\u202a-\u202e\u2066-\u2069]")
#: What Claude Code turns into `-` when it names the folder of a project after its path.
_ENCODED_AWAY = re.compile(r"[^A-Za-z0-9]")
#: The drive (`C--`) or root (`-`) prefix of an encoded folder name.
_ENCODED_PREFIX = re.compile(r"^(?:[A-Za-z]--|-+)")
_PATH_SEPARATORS = re.compile(r"[\\/]+")
#: Per map path, the hashes this process already found in the map (or gave up on): the hot path
#: of a delegation reads the map at most once per project.
_NAMES_SEEN: dict[str, set[str]] = {}
_NAMES_LOCK = threading.Lock()


def is_project_hash(value: object) -> TypeGuard[str]:
    """Whether `value` has the shape of `caller_project` (16 lower-case hex characters)."""
    return isinstance(value, str) and _PROJECT_HASH_SHAPE.fullmatch(value) is not None


def _clean_text(text: object, limit: int) -> bool:
    return (
        isinstance(text, str)
        and 0 < len(text) <= limit
        and text.strip() not in {"", ".", ".."}
        and _CONTROL_CHARS.search(text) is None
        and not any(unicodedata.category(c) == "Cf" for c in text)
    )


def _valid_project_name(name: object) -> bool:
    return _clean_text(name, PROJECT_NAME_MAX_CHARS)


def _valid_project_path(path: object) -> TypeGuard[str]:
    return _clean_text(path, PROJECT_PATH_MAX_CHARS)


def path_segments(path: str) -> list[str]:
    """The folders of a path, Windows or POSIX, without the drive (`C:`) or empty pieces."""
    parts = [p for p in _PATH_SEPARATORS.split(path) if p]
    if parts and re.fullmatch(r"[A-Za-z]:", parts[0]):
        parts = parts[1:]
    return parts


def label_of_folder(name: str) -> str:
    """The label of a project known only by its encoded folder: the name without the drive or
    root prefix (`C--work-webshop` → `work-webshop`), or the name itself if nothing is left."""
    rest = _ENCODED_PREFIX.sub("", name)
    return rest if _valid_project_name(rest) else name


def _verified_path(name: str, path: object) -> str | None:
    """`path` if it is the path whose encoding is the folder `name` (the same project), else
    `None`: a hook's `cwd` after a `cd` into a subfolder is another path, never the project's."""
    if not _valid_project_path(path):
        return None
    if _ENCODED_AWAY.sub("-", path).lower() != name.lower():
        return None
    segments = path_segments(path)
    return path if segments and _valid_project_name(segments[-1]) else None


def transcript_cwd(transcript: Any, *, max_bytes: int | None = None) -> str | None:
    """The `cwd` of the first line that carries one in the head of `transcript`, or `None`.

    It reads at most `max_bytes` (by default `PROJECT_CWD_MAX_BYTES`) and keeps nothing else of
    the transcript: only the lines that hold `"cwd"` are parsed, and only that field is returned.
    Never raises.
    """
    if max_bytes is None:
        max_bytes = PROJECT_CWD_MAX_BYTES
    try:
        with open(transcript, "rb") as stream:
            head = stream.read(max_bytes + 1)
    except (OSError, TypeError, ValueError):
        return None
    lines = head.split(b"\n")
    if len(head) > max_bytes:
        lines = lines[:-1]  # the last piece was cut by the cap: never parse half a line
    for line in lines:
        if b'"cwd"' not in line:
            continue
        try:
            entry = json.loads(line.decode("utf-8"))
        except (ValueError, RecursionError):
            continue
        cwd = entry.get("cwd") if isinstance(entry, dict) else None
        if isinstance(cwd, str) and cwd:
            return cwd
    return None


def project_entry(name: str, *, cwd: object = None, transcript: object = None) -> dict:
    """`{"name", "label", "path"}` of the folder `name`: the label is the last folder of the
    project's real path, from `cwd` (the hook's or the call's) or else from the `cwd` of the head
    of `transcript`, whichever encodes to `name`; without one, `label_of_folder(name)` and no path.
    """
    path = _verified_path(name, cwd)
    if path is None and transcript is not None:
        path = _verified_path(name, transcript_cwd(transcript))
    if path is None:
        return {"name": name, "label": label_of_folder(name), "path": None}
    return {"name": name, "label": path_segments(path)[-1], "path": path}


def _entry_of(value: object) -> dict | None:
    """A map entry, version 2 (`{"name", "label", "path"}`) or 1 (the bare name), or `None`."""
    if isinstance(value, str):
        value = {"name": value}
    if not isinstance(value, dict) or not _valid_project_name(value.get("name")):
        return None
    name = value["name"]
    path = value.get("path")
    path = path if _valid_project_path(path) else None
    label = value.get("label")
    if not _valid_project_name(label):
        label = path_segments(path)[-1] if path else label_of_folder(name)
    return {"name": name, "label": label, "path": path}


def read_project_entries(directory: Path | None = None) -> dict[str, dict]:
    """`{hash: {"name", "label", "path"}}` of `LOG_DIR/project-names.json`; `{}` if it is missing,
    too big or corrupt. Only valid entries are kept, at most `PROJECT_NAMES_MAX_ENTRIES`. Never
    raises."""
    path = Path(directory if directory is not None else log_dir()) / PROJECT_NAMES_FILE
    return _load_names(path, strict=False) or {}


def read_project_names(directory: Path | None = None) -> dict[str, str]:
    """`{hash: folder name}` of the map (the name that enters the hash); see
    `read_project_entries`."""
    return {k: v["name"] for k, v in read_project_entries(directory).items()}


def _load_names(path: Path, *, strict: bool) -> dict[str, dict] | None:
    """The map at `path`. Missing, too big or corrupt: `{}`. Any other `OSError` (a file held by
    an antivirus or a backup for a moment): `{}` when reading, `None` when `strict`, so a writer
    never replaces a map it could not read with one that lost the other names."""
    try:
        with open(path, "rb") as stream:
            data = stream.read(PROJECT_NAMES_MAX_BYTES + 1)
    except FileNotFoundError:
        return {}
    except OSError:
        return None if strict else {}
    if len(data) > PROJECT_NAMES_MAX_BYTES:
        return {}
    try:
        parsed = json.loads(data.decode("utf-8-sig"))
    except (ValueError, RecursionError):
        return {}
    names = parsed.get("names") if isinstance(parsed, dict) else None
    if not isinstance(names, dict):
        return {}
    kept: dict[str, dict] = {}
    for key, value in names.items():
        if len(kept) >= PROJECT_NAMES_MAX_ENTRIES:
            break
        entry = _entry_of(value) if is_project_hash(key) else None
        if entry is not None:
            kept[key] = entry
    return kept


def _write_names_atomically(path: Path, names: dict[str, dict]) -> bool | None:
    """Replace `path` whole with the map: `True`; `False` if it cannot be replaced now (a reader
    holds it); `None` if it would be too big, which no retry fixes."""
    data = json.dumps(
        {"version": PROJECT_NAMES_VERSION, "names": names},
        ensure_ascii=False,
        sort_keys=True,
        indent=1,
    ).encode("utf-8")
    if len(data) > PROJECT_NAMES_MAX_BYTES:
        return None
    descriptor, temporary = tempfile.mkstemp(
        dir=path.parent, prefix=".project-names.", suffix=".tmp"
    )
    try:
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(data)
        with contextlib.suppress(OSError):
            os.chmod(temporary, 0o600)
        for attempt in range(_REPLACE_ATTEMPTS):
            try:
                os.replace(temporary, path)
                return True
            except PermissionError:
                # Windows: a reader has the map open without delete sharing. It is a moment.
                if attempt + 1 == _REPLACE_ATTEMPTS:
                    return False
                time.sleep(0.01 * (attempt + 1))
        return False
    finally:
        with contextlib.suppress(OSError):
            os.unlink(temporary)


def _settled(current: dict[str, dict], project: str, entry: dict) -> bool:
    """Whether the map needs nothing from `entry`: the hash has its path already, or `entry`
    brings none to add, or the map is full for a new hash."""
    known = current.get(project)
    if known is not None:
        return known["path"] is not None or entry["path"] is None
    return len(current) >= PROJECT_NAMES_MAX_ENTRIES


def record_project_name(
    project: str,
    name: str,
    *,
    directory: Path | None = None,
    cwd: object = None,
    transcript: object = None,
) -> bool:
    """Add `project → {name, label, path}` to the local map; `True` if this call wrote it.

    A hash already in the map keeps its name (two directories that differ only in case share a
    hash); an entry without a path gains the one a later call verifies (`project_entry`). Never
    raises: the name is a convenience of the dashboard, never a reason to fail.
    """
    if not is_project_hash(project) or not _valid_project_name(name):
        return False
    path = Path(directory if directory is not None else log_dir()) / PROJECT_NAMES_FILE
    key = str(path)
    if project in _NAMES_SEEN.get(key, ()):
        return False  # fast path, without the lock: the daemon's threads never queue for it
    try:
        with _NAMES_LOCK:
            seen = _NAMES_SEEN.setdefault(key, set())
            if project in seen:
                return False
            current = read_project_entries(path.parent)
            known = current.get(project)
            if known is not None and known["path"] is not None:
                seen.add(project)
                return False
            if known is None and len(current) >= PROJECT_NAMES_MAX_ENTRIES:
                seen.add(project)
                return False
            entry = project_entry(name, cwd=cwd, transcript=transcript)
            if _settled(current, project, entry):
                seen.add(project)
                return False
            path.parent.mkdir(parents=True, exist_ok=True)
            fd = _open_shared(path.with_name(PROJECT_NAMES_FILE + ".lock"), os.O_RDWR)
            try:
                with _exclusive(fd, PROJECT_NAMES_LOCK_WAIT_S) as locked:
                    if not locked:
                        return False  # another writer is busy: the next call tries again
                    current = _load_names(path, strict=True)
                    if current is None:
                        return False  # unreadable for a moment: never write over it
                    if _settled(current, project, entry):
                        seen.add(project)
                        return False
                    if project in current:
                        entry = {**entry, "name": current[project]["name"]}
                    current[project] = entry
                    written = _write_names_atomically(path, current)
                    if written is None:
                        seen.add(project)  # too big to ever write: do not retry on every call
                    if not written:
                        return False
                    seen.add(project)
                    return True
            finally:
                os.close(fd)
    except Exception:
        return False


#: How many project directories one backfill pass looks at, and for how long.
PROJECT_NAMES_BACKFILL_MAX_DIRS = 5000
PROJECT_NAMES_BACKFILL_BUDGET_S = 0.5
#: How many entries of one project directory are looked at to find its newest transcript.
PROJECT_NAMES_BACKFILL_MAX_FILES = 2000


def _newest_transcript(folder: str, *, deadline: float, clock) -> str | None:
    """The newest `*.jsonl` right under `folder` (by its modification time), or `None`; it looks
    at most at `PROJECT_NAMES_BACKFILL_MAX_FILES` entries and stops at `deadline`."""
    best: tuple[float, str] | None = None
    try:
        with os.scandir(folder) as entries:
            for count, entry in enumerate(entries):
                if count >= PROJECT_NAMES_BACKFILL_MAX_FILES or clock() > deadline:
                    break
                if not entry.name.lower().endswith(".jsonl"):
                    continue
                try:
                    if not entry.is_file(follow_symlinks=False):
                        continue
                    mtime = entry.stat(follow_symlinks=False).st_mtime
                except OSError:
                    continue
                if best is None or mtime > best[0]:
                    best = (mtime, entry.path)
    except OSError:
        return None
    return best[1] if best else None


def backfill_project_names(
    hashes,
    *,
    root: Path | None = None,
    directory: Path | None = None,
    clock=time.monotonic,
    budget_s: float | None = None,
    outcome: dict | None = None,
) -> int:
    """Name the hashes of `hashes` that the map lacks, from the directory names under `root`.

    For the rows written before the map existed (0.51.0): it walks the NAMES of the directories
    right under `root` (by default `projects_root()`, the process's), hashes each with the local
    salt exactly as `project_fields` does, and records the ones that match. For the label of a
    match it reads only the `cwd` field of the first line that has one in the head of the
    directory's newest transcript (`transcript_cwd`, at most `PROJECT_CWD_MAX_BYTES`), and keeps
    nothing else. It never creates a salt (without one it does nothing), looks at most at
    `PROJECT_NAMES_BACKFILL_MAX_DIRS` entries for at most `budget_s`, and writes the map once,
    under its lock. Returns how many names it added; never raises.

    With `outcome`, `outcome["complete"]` says whether the pass looked at every directory and,
    if it found names, wrote them: `False` after the budget, the cap, a busy lock or a failed
    write, so the caller can try those hashes again later.
    """
    if outcome is not None:
        outcome["complete"] = False
    try:
        wanted = {h for h in hashes if is_project_hash(h)}
        if not wanted:
            return 0
        folder = Path(directory if directory is not None else log_dir())
        try:
            salt = _read_salt(folder / PROJECT_SALT_FILE)
        except FileNotFoundError:
            return 0
        if salt is None:
            return 0
        if budget_s is None:
            budget_s = PROJECT_NAMES_BACKFILL_BUDGET_S
        wanted -= set(read_project_entries(folder))
        found: dict[str, dict] = {}
        complete = True
        start = clock()
        base = Path(root) if root is not None else projects_root()
        with os.scandir(base) as entries:
            for seen, entry in enumerate(entries):
                if not wanted:
                    break
                if seen >= PROJECT_NAMES_BACKFILL_MAX_DIRS or clock() - start > budget_s:
                    complete = False
                    break
                try:
                    if not entry.is_dir(follow_symlinks=False):
                        continue
                except OSError:
                    continue
                digest = project_hash(entry.name, salt)
                if digest in wanted and _valid_project_name(entry.name):
                    newest = _newest_transcript(entry.path, deadline=start + budget_s, clock=clock)
                    found[digest] = project_entry(entry.name, transcript=newest)
                    wanted.discard(digest)
        added = _add_project_names(folder / PROJECT_NAMES_FILE, found) if found else 0
        if outcome is not None:
            outcome["complete"] = complete and added is not None
        return added or 0
    except Exception:
        return 0


def _add_project_names(path: Path, found: dict[str, dict]) -> int | None:
    """Add the entries of `found` the map lacks, in one write under the locks: how many it
    added, or `None` if the lock was busy or the write failed."""
    with _NAMES_LOCK:
        path.parent.mkdir(parents=True, exist_ok=True)
        fd = _open_shared(path.with_name(PROJECT_NAMES_FILE + ".lock"), os.O_RDWR)
        try:
            with _exclusive(fd, PROJECT_NAMES_LOCK_WAIT_S) as locked:
                if not locked:
                    return None
                current = _load_names(path, strict=True)
                if current is None:
                    return None
                added = 0
                for digest, entry in found.items():
                    if digest in current or len(current) >= PROJECT_NAMES_MAX_ENTRIES:
                        continue
                    current[digest] = entry
                    added += 1
                if not added:
                    return 0
                if not _write_names_atomically(path, current):
                    return None
                _NAMES_SEEN.setdefault(str(path), set()).update(
                    d for d, e in found.items() if e["path"] is not None
                )
                return added
        finally:
            os.close(fd)


def project_fields(
    name: str, *, directory: Path | None = None, cwd: object = None, transcript: object = None
) -> dict:
    """`caller_project` and `caller_project_kind` of a project directory name.

    Without a salt there is no hash, never an unsalted one: only the kind. With a hash, the name
    (and its label, from `cwd` or the head of `transcript`) goes to the local map of names
    (`record_project_name`), never to the fields.
    """
    fields: dict = {}
    salt = project_salt(directory)
    if salt is not None:
        fields["caller_project"] = project_hash(name, salt)
        record_project_name(
            fields["caller_project"], name, directory=directory, cwd=cwd, transcript=transcript
        )
    fields["caller_project_kind"] = project_kind_of(name, directory=directory)
    return fields


def project_identity(
    transcript_path: object,
    *,
    root: Path | None = None,
    directory: Path | None = None,
    cwd: object = None,
) -> dict:
    """The ONE project rule (REQ-001): from a valid transcript path, `caller_project` (salted hash
    of the directory name) and `caller_project_kind` (`self` or `other`); `{}` if the path is not
    valid. `directory` is `LOG_DIR` (salt and list); by default, the process's. `cwd` (a hook's)
    only helps the map's label."""
    name = project_directory(transcript_path, root)
    if name is None:
        return {}
    transcript = transcript_path.strip() if isinstance(transcript_path, str) else transcript_path
    return project_fields(name, directory=directory, cwd=cwd, transcript=transcript)


def project_of_session(
    session_id: object,
    *,
    root: Path | None = None,
    clock=time.monotonic,
    budget_s: float | None = None,
) -> Path | None:
    """The only `<root>/*/<session_id>.jsonl`, or `None` (REQ-016, D13, D14).

    `session_id` must have the shape of a UUID: any other shape, separators or `..` included,
    never forms a path. `None` too if it is in no directory, in more than one, or if the search
    takes more than `budget_s` (by default `PROJECT_SEARCH_BUDGET_S`, read at call time so a test
    can widen it: a 50 ms budget is spent by a loaded CI runner). The root is the process's
    (`projects_root()`). A found or ambiguous result is cached per root and session; "not found"
    and a spent budget are not, so a session that shows up later is found the next time.
    """
    if not isinstance(session_id, str) or not _SESSION_UUID.fullmatch(session_id):
        return None
    if budget_s is None:
        budget_s = PROJECT_SEARCH_BUDGET_S
    base = Path(root) if root is not None else projects_root()
    key = (str(base), session_id)
    if key in _SESSION_TRANSCRIPTS:
        return _SESSION_TRANSCRIPTS[key]
    start = clock()
    found: list[Path] = []
    try:
        with os.scandir(base) as entries:
            for entry in entries:
                if clock() - start > budget_s:
                    return None
                try:
                    if not entry.is_dir(follow_symlinks=False):
                        continue
                except OSError:
                    continue
                candidate = Path(entry.path) / f"{session_id}.jsonl"
                if candidate.is_file():
                    found.append(candidate)
                    if len(found) > 1:
                        break
    except OSError:
        return None
    if clock() - start > budget_s or not found:
        return None
    result = found[0] if len(found) == 1 else None
    _SESSION_TRANSCRIPTS[key] = result
    return result


# --- Idioma de la salida (REQ-018, REQ-019, REQ-047; plan D7) ------------------------------------
#
# La regla vive UNA sola vez y aqui: el paquete importa este modulo e `install` lo copia con los
# hooks, que no pueden importar el paquete. El guardian de aislamiento falla si `LANG`, `LC_*`,
# `LANGUAGE` o la API de idioma de Windows aparecen fuera de las tres funciones de abajo.
#
# Los avisos salen como codigos `(codigo, detalle)`, sin prosa: el texto lo pone quien los muestra
# (`doctor`, `local_status`) desde el catalogo, en el idioma que corresponda.

LANGUAGES = ("es", "en")
LANGUAGE_PREFERENCE_FILE = "language.json"
LANGUAGE_GRAMMAR = re.compile(r"^(es|en)([-_]([A-Za-z]{2}|[0-9]{3}))?$", re.IGNORECASE)
# Locales que no declaran idioma, tras quitar `.codificacion` y `@modificador` (`C.UTF-8`, `C.utf8`).
UNDECLARED_LOCALE_NAMES = frozenset({"", "c", "posix"})
_SPANISH = re.compile(r"^es(?![a-z])", re.IGNORECASE)
# Idioma primario de un LANGID de Windows (los 10 bits bajos), por si `windows_locale` no lo trae.
_WINDOWS_PRIMARY_LANGUAGES = {0x0A: "es", 0x09: "en"}

# Textos de los hooks (REQ-030/031). Los hooks no pueden importar el paquete, asi que su catalogo
# vive aqui. En ASCII (i18n, punto 1e): una consola de Windows en cp1252 convertia la raya del
# motivo del bloqueo en basura. `tests/test_i18n_parity.py` exige las mismas claves, marcadores e
# identificadores entre comillas invertidas en los dos idiomas. Las frases "y es prosa" y "de prosa
# al contexto" (y sus equivalentes en ingles) las busca `scripts/_claude_bench.py` para reconocer
# un bloqueo en un transcript: no se cambian sin cambiar alli `BLOCK_MARKERS`.
HOOK_TEXTS: dict[str, dict[str, str]] = {
    "es": {
        "codex.prompt.mechanical": (
            "Oportunidad mecanica detectada ({category}). Si tienes las tools local_* del MCP "
            "`local-delegate`, evalua usar la especifica con path antes de leer contenido grande. "
            "Haz tu mismo cualquier parte que exija criterio, varias fuentes, tools externas o "
            "acciones de riesgo."
        ),
        "codex.subagent.start": (
            "Si tienes las tools `local_*` del MCP `local-delegate`, ante un archivo grande pide a "
            "`local_extract` o `local_explain_code` (con `path`) las lineas que necesitas y lee "
            "solo ese rango; para un resumen, `local_summarize` con `path`."
        ),
        "codex.read.summary.header_budget": (
            "Resumen de `{path}` hecho por el modelo local de `local-delegate`: la lectura no se "
            "ejecuto y este es su resultado (no es el contenido literal). Para modificar el "
            "fichero, lee solo el tramo que vas a cambiar, por ejemplo `sed -n '1,120p'` o "
            "`Get-Content -TotalCount 120`: con una lectura literal ya puedes editarlo. En esta "
            "sesion puedes leer literal hasta {lines} de sus {total} lineas en total; desde el "
            "80 %, cuenta como lectura entera y tambien se resume."
        ),
        "codex.read.summary.header_ranges": (
            "Resumen de `{path}` hecho por el modelo local de `local-delegate`: la lectura no se "
            "ejecuto y este es su resultado (no es el contenido literal). No es por el tamano del "
            "tramo: con el, lo leido del fichero en esta sesion llegaria al {pct} % de sus {total} "
            "lineas, y desde el 80 % cuenta como lectura entera. Llevas {read} lineas leidas "
            "literales; te quedan {left} (el maximo es {lines}). Para modificarlo, lee con "
            "`sed -n '1,120p'` solo el tramo que vas a cambiar."
        ),
        "codex.read.summary.range_omitted": (
            "Las lineas {first}-{last} que pediste no llegaron literales, solo este resumen. Para "
            "tenerlas literales, pidelas en tramos mas cortos que sumen como mucho {left} lineas "
            "que aun no hayas leido."
        ),
        "codex.read.summary.range_omitted_none": (
            "Las lineas {first}-{last} que pediste no llegaron literales, solo este resumen, y en "
            "esta sesion ya no quedan lineas de este fichero para leer literales: otro tramo "
            "tambien se resumiria. En una sesion nueva la cuenta empieza de cero."
        ),
        # The policy gate (`policy_gate.py`, REQ-019).
        "policy.block": (
            "La politica {source} no permite leer `{path}` (regla: {rule}). No intentes llegar a su "
            "contenido por otra via; si lo necesitas, pideselo a la persona."
        ),
        "policy.local_only": (
            "La politica {source} solo deja procesar `{path}` con un modelo local (regla: {rule}): "
            "no se puede leer directamente. Usa una tool `local_*` de `local-delegate` con `path`."
        ),
        "policy.write": (
            "La politica {source} esta en vigor: `{path}` no se puede crear, cambiar ni borrar desde "
            "aqui (regla: {rule}). Lo cambia una persona."
        ),
        "policy.link": (
            "`{path}` esta bajo la politica {source}: desde aqui no se crean enlaces a sus ficheros "
            "(regla: {rule}), porque daria otro nombre a lo que la politica protege."
        ),
        "policy.config": (
            "Esta maquina tiene una politica de local-delegate y `{path}` decide si se consulta o "
            "guarda lo que registra: no se puede crear, cambiar ni borrar desde aqui (regla: "
            "{rule}). Lo cambia una persona."
        ),
        "policy.failed": (
            "`{path}` esta bajo una politica de local-delegate y no se pudo evaluar ({cause}): se "
            "deniega. `local-delegate doctor` dice que falta."
        ),
        "policy.folder": (
            "Esta maquina tiene una politica de local-delegate y `{path}` es la carpeta donde guarda "
            "su estado, o la contiene: no se puede mover, borrar, cubrir ni enlazar desde aqui "
            "(regla: {rule}). Lo hace una persona."
        ),
        "policy.hidden": (
            "Esta maquina tiene una politica de local-delegate y esta orden no dice a la vista lo que "
            "ejecuta o cambia ({cause}): se deniega. Escribela con el programa y la ruta literales, "
            "sin codificar ni construirlos con variables."
        ),
        "policy.unread": (
            "Esta maquina tiene una politica de local-delegate y no se pudo analizar entera esta "
            "llamada ({cause}), asi que no se sabe que cambia: se deniega. Divide la orden en otras "
            "mas simples."
        ),
        "policy.no_provider": (
            "Hay una politica de local-delegate en {source} y ninguna extension instalada que la "
            "evalue: no se esta aplicando."
        ),
        "codex.guard.refused": (
            "`{path}` solo se ha leido resumido: antes de modificarlo, lee literal el tramo que "
            "vas a cambiar, por ejemplo con `sed -n '1,120p'` (con una lectura literal basta; si "
            "lo leido del fichero llega al 80 % de sus lineas, tambien se resume)."
        ),
        "codex.read.warn.large": (
            "Esta lectura de `{path}` ({kb} KB) puede meter mucho texto en el contexto. Si basta "
            "un resumen, usa `local_summarize` con `path`."
        ),
        "codex.read.warn.subagent": (
            "Subagente: `{path}` pesa {kb} KB. En un archivo grande, localiza antes de leer: pide "
            "a `local_extract` o `local_explain_code` (con `path`) las lineas que necesitas y lee "
            "solo ese rango. Citar o editar lineas exactas justifica leer el rango, no el archivo "
            "entero."
        ),
        "prompt.mechanical": (
            "Oportunidad mecanica detectada ({category}). Antes de leer contenido grande, evalua "
            "usar la tool local_* especifica con path. Conserva en Claude cualquier parte que "
            "exija criterio, varias fuentes, tools externas o acciones de riesgo."
        ),
        "read.block": (
            "Este archivo pesa {size_kb} KB y es prosa. Pasalo por una tool local con "
            '`path="{path}"`: `local_summarize` para el contenido, `local_extract` para campos '
            "concretos, `local_translate` o `local_explain_code`. Asi no entra al contexto.\n\n"
            "Si de verdad necesitas el texto literal (lineas exactas para citar o editar), "
            "leelo por franjas con `offset` y `limit`, que no se bloquean."
        ),
        "read.suggest": (
            "{strength}: este archivo pesa {size_kb} KB. Si necesitas una transformacion global "
            "(resumen, campos, traduccion o explicacion), usa {target} para que no entre al "
            "contexto. Leelo directamente si necesitas lineas exactas para razonar o editar."
        ),
        "read.subagent": (
            "Subagente: este archivo pesa {size_kb} KB. Localiza antes de leer: pide a "
            '`local_extract` o `local_explain_code` con `path="{path}"` las lineas que necesitas '
            "y lee solo ese rango con `offset` y `limit`. Citar o editar lineas exactas justifica "
            "leer el rango, no el archivo entero. Si aun no cargaste esas tools: "
            '`ToolSearch("select:mcp__local-delegate__local_extract,'
            'mcp__local-delegate__local_explain_code")`.'
        ),
        "read.image": (
            "{strength}: esta imagen pesa {size_kb} KB. Si te basta saber que muestra o el texto "
            'que contiene, pasala por `local_describe_image` con `path="{path}"` para que no '
            "entre al contexto; leela directamente si necesitas verla tu. Si aun no cargaste esa "
            'tool: `ToolSearch("select:mcp__local-delegate__local_describe_image")`.'
        ),
        "read.strength.strong": "Recomendacion fuerte",
        "read.strength.suggest": "Sugerencia",
        "read.target.any": "una tool local_* con path",
        "read.target.data": "local_extract con path, si lo que buscas son campos concretos",
        "subagent.start": (
            "Si tienes las tools `local_*` del MCP `local-delegate`, son diferidas: cargalas solo "
            'si vas a leer archivos grandes (mas de ~200 lineas), con `ToolSearch("select:mcp__local-delegate__local_extract,'
            'mcp__local-delegate__local_explain_code,mcp__local-delegate__local_summarize")`. '
            "Ante un archivo grande, pide a `local_extract` o `local_explain_code` (con `path`) las "
            "lineas que necesitas y lee solo ese rango con `offset` y `limit`."
        ),
        "subagent.stop.none": "El subagente termino sin llamar a ninguna tool `local_*`.",
        "subagent.stop.one": "El subagente hizo 1 llamada `local_*` ({detail}).",
        "subagent.stop.some": "El subagente hizo {n} llamadas `local_*` ({detail}).",
        "shell.dump_hint": (
            "Si la salida es larga, vuelca la salida a un fichero y pasalo a "
            "`local_lint_summary` con `path`."
        ),
        "shell.block": (
            "Este comando vuelca {size_kb} KB de prosa al contexto. Pasalo por una tool local "
            'con `path="{path}"`: `local_summarize` para el contenido, `local_extract` para '
            "campos concretos.\n\n"
            "Si necesitas el texto literal, pide solo el trozo que te hace falta (`sed -n`, "
            "`head -n`, `Get-Content -TotalCount`), que no se bloquean."
        ),
        "subagent.nudge": (
            "Si vas a leer un fichero de mas de ~200 lineas o una salida larga, antes carga las "
            "tools `local_*` del MCP `local-delegate` con "
            '`ToolSearch("select:mcp__local-delegate__local_extract,'
            'mcp__local-delegate__local_explain_code,mcp__local-delegate__local_summarize")` y '
            "pasa por ellas, con `path`, lo que sea resumir, extraer campos o explicar ese "
            "fichero. Si no lees nada grande, salta este paso. {marker}"
        ),
    },
    "en": {
        "codex.prompt.mechanical": (
            "Mechanical task detected ({category}). If you have the local_* tools of the MCP "
            "`local-delegate`, consider the specific one with path before reading large content. "
            "Do yourself any part that needs judgment, several sources, external tools or risky "
            "actions."
        ),
        "codex.subagent.start": (
            "If you have the `local_*` tools of the MCP `local-delegate`, for a large file ask "
            "`local_extract` or `local_explain_code` (with `path`) for the lines you need and read "
            "only that range; for a summary, `local_summarize` with `path`."
        ),
        "codex.read.summary.header_budget": (
            "Summary of `{path}` made by the local model of `local-delegate`: the read did not "
            "run and this is its result (not the literal content). To modify the file, read only "
            "the part you are going to change, for example `sed -n '1,120p'` or "
            "`Get-Content -TotalCount 120`: one literal read is enough to edit it. In this "
            "session you can read up to {lines} of its {total} lines literally in all; from 80 %, "
            "it counts as reading it whole and is summarized too."
        ),
        "codex.read.summary.header_ranges": (
            "Summary of `{path}` made by the local model of `local-delegate`: the read did not "
            "run and this is its result (not the literal content). Not because of the range's "
            "size: with it, what this session has read of the file would reach {pct} % of its "
            "{total} lines, and from 80 % that counts as reading it whole. You have read {read} "
            "lines literally; {left} are left (the most is {lines}). To modify it, read with "
            "`sed -n '1,120p'` only the part you are going to change."
        ),
        "codex.read.summary.range_omitted": (
            "Lines {first}-{last} you asked for did not come literally, only this summary. To get "
            "them literally, ask for them in shorter ranges that add up to at most {left} lines "
            "you have not read yet."
        ),
        "codex.read.summary.range_omitted_none": (
            "Lines {first}-{last} you asked for did not come literally, only this summary, and "
            "this session has no lines of this file left to read literally: another range would "
            "be summarized too. A new session starts the count over."
        ),
        # The policy gate (`policy_gate.py`, REQ-019).
        "policy.block": (
            "The policy {source} does not allow reading `{path}` (rule: {rule}). Do not try to get "
            "its content another way; if you need it, ask the person."
        ),
        "policy.local_only": (
            "The policy {source} only allows processing `{path}` with a local model (rule: {rule}): "
            "it cannot be read directly. Use a `local_*` tool of `local-delegate` with `path`."
        ),
        "policy.write": (
            "The policy {source} is in force: `{path}` cannot be created, changed or deleted from "
            "here (rule: {rule}). A person changes it."
        ),
        "policy.link": (
            "`{path}` is under the policy {source}: links to its files cannot be made from here "
            "(rule: {rule}), since they would give another name to what the policy protects."
        ),
        "policy.config": (
            "This machine has a local-delegate policy and `{path}` decides whether it is asked or "
            "holds what it records: it cannot be created, changed or deleted from here (rule: "
            "{rule}). A person changes it."
        ),
        "policy.failed": (
            "`{path}` is under a local-delegate policy that could not be evaluated ({cause}): "
            "denied. `local-delegate doctor` says what is missing."
        ),
        "policy.folder": (
            "This machine has a local-delegate policy and `{path}` is the folder where it keeps its "
            "state, or holds it: it cannot be moved, deleted, covered or linked from here (rule: "
            "{rule}). A person does it."
        ),
        "policy.hidden": (
            "This machine has a local-delegate policy and this command does not show what it runs or "
            "changes ({cause}): it is denied. Write it with the program and the path in full, not "
            "encoded nor built with variables."
        ),
        "policy.unread": (
            "This machine has a local-delegate policy and this call could not be analysed whole "
            "({cause}), so nobody knows what it changes: it is denied. Split the command into "
            "simpler ones."
        ),
        "policy.no_provider": (
            "There is a local-delegate policy in {source} and no installed extension to evaluate "
            "it: it is not being applied."
        ),
        "codex.guard.refused": (
            "`{path}` has only been read as a summary: before modifying it, read literally the "
            "part you are going to change, for example with `sed -n '1,120p'` (one literal read "
            "is enough; if what was read of the file reaches 80 % of its lines, it is summarized "
            "too)."
        ),
        "codex.read.warn.large": (
            "This read of `{path}` ({kb} KB) may put a lot of text in the context. If a summary "
            "is enough, use `local_summarize` with `path`."
        ),
        "codex.read.warn.subagent": (
            "Subagent: `{path}` is {kb} KB. For a large file, locate before reading: ask "
            "`local_extract` or `local_explain_code` (with `path`) for the lines you need and "
            "read only that range. Quoting or editing exact lines justifies reading the range, "
            "not the whole file."
        ),
        "prompt.mechanical": (
            "Mechanical task detected ({category}). Before reading large content, consider the "
            "specific local_* tool with path. Keep in Claude any part that needs judgment, "
            "several sources, external tools or risky actions."
        ),
        "read.block": (
            "This file is {size_kb} KB and it is prose. Pass it to a local tool with "
            '`path="{path}"`: `local_summarize` for the content, `local_extract` for specific '
            "fields, `local_translate` or `local_explain_code`. That way it does not enter the "
            "context.\n\n"
            "If you really need the literal text (exact lines to quote or edit), read it in "
            "ranges with `offset` and `limit`, which are not blocked."
        ),
        "read.suggest": (
            "{strength}: this file is {size_kb} KB. If you need a global transformation "
            "(summary, fields, translation or explanation), use {target} so that it does not "
            "enter the context. Read it directly if you need exact lines to reason or edit."
        ),
        "read.subagent": (
            "Subagent: this file is {size_kb} KB. Locate before reading: ask `local_extract` or "
            '`local_explain_code` with `path="{path}"` for the lines you need and read only that '
            "range with `offset` and `limit`. Quoting or editing exact lines justifies reading "
            "the range, not the whole file. If you have not loaded those tools yet: "
            '`ToolSearch("select:mcp__local-delegate__local_extract,'
            'mcp__local-delegate__local_explain_code")`.'
        ),
        "read.image": (
            "{strength}: this image is {size_kb} KB. If knowing what it shows or the text in it "
            'is enough, pass it to `local_describe_image` with `path="{path}"` so that it does '
            "not enter the context; read it directly if you need to see it yourself. If you have "
            'not loaded that tool yet: `ToolSearch("select:mcp__local-delegate__local_describe_image")`.'
        ),
        "read.strength.strong": "Strong recommendation",
        "read.strength.suggest": "Suggestion",
        "read.target.any": "a local_* tool with path",
        "read.target.data": "local_extract with path, if what you need are specific fields",
        "subagent.start": (
            "If you have the `local_*` tools of the MCP `local-delegate`, they are deferred: load "
            'them only if you are going to read large files (over ~200 lines), with `ToolSearch("select:mcp__local-delegate__'
            'local_extract,mcp__local-delegate__local_explain_code,mcp__local-delegate__local_summarize")`. '
            "For a large file, ask `local_extract` or `local_explain_code` (with `path`) for the "
            "lines you need and read only that range with `offset` and `limit`."
        ),
        "subagent.stop.none": "The subagent finished without calling any `local_*` tool.",
        "subagent.stop.one": "The subagent made 1 `local_*` call ({detail}).",
        "subagent.stop.some": "The subagent made {n} `local_*` calls ({detail}).",
        "shell.dump_hint": (
            "If the output is long, dump the output to a file and pass it to "
            "`local_lint_summary` with `path`."
        ),
        "shell.block": (
            "This command dumps {size_kb} KB of prose into the context. Pass it to a local tool "
            'with `path="{path}"`: `local_summarize` for the content, `local_extract` for '
            "specific fields.\n\n"
            "If you need the literal text, ask only for the part you need (`sed -n`, "
            "`head -n`, `Get-Content -TotalCount`), which are not blocked."
        ),
        "subagent.nudge": (
            "If you are going to read a file of more than ~200 lines or a long output, first "
            "load the `local_*` tools of the MCP `local-delegate` with "
            '`ToolSearch("select:mcp__local-delegate__local_extract,'
            'mcp__local-delegate__local_explain_code,mcp__local-delegate__local_summarize")` and '
            "route through them, with `path`, anything that is summarizing, extracting fields or "
            "explaining that file. If you read nothing large, skip this step. {marker}"
        ),
    },
}


def hook_language() -> str:
    """El idioma de los textos del hook: la regla del paquete con el mismo `LOG_DIR` que el daemon."""
    return resolve_language(log_dir()).lang


def hook_text(key: str, /, lang: str | None = None, **values: object) -> str:
    """El texto de `key` en `lang` (por defecto, el vigente), interpolado con nombre.

    Los valores se insertan tal cual: una ruta con llaves no se vuelve a interpretar.
    """
    texts = HOOK_TEXTS.get(lang or hook_language()) or HOOK_TEXTS["en"]
    return texts[key].format(**values)


class LanguageResolution(NamedTuple):
    lang: str  # "es" | "en"
    source: str  # "variable" | "preference" | "system" | "fallback"
    pref_path: Path  # el `language.json` consultado, exista o no (REQ-047)
    warnings: tuple[tuple[str, str], ...]  # (codigo, detalle)
    # Con origen "preference": el origen que `install` guardo en `language.json` ("variable",
    # "system" o "fallback"), o None si no lo guardo. `doctor` lo usa para el remedio de D11.
    stored_source: str | None = None


def parse_language(value: str | None) -> str | None:
    """Un valor de REQ-019 (`es`, `en_US`, `es-419`...) como `es`/`en`; `None` si no es valido."""
    if value is None:
        return None
    match = LANGUAGE_GRAMMAR.match(value.strip())
    return match.group(1).lower() if match else None


def resolve_language(
    data_dir: Path,
    env: Mapping[str, str] = os.environ,
    platform: str = sys.platform,
    ui_lang: str | None = None,
) -> LanguageResolution:
    """El idioma vigente del proceso: variable, preferencia, sistema y reserva, en ese orden."""
    pref_path = Path(data_dir) / LANGUAGE_PREFERENCE_FILE
    warnings: list[tuple[str, str]] = []

    raw = env.get("LOCAL_DELEGATE_LANG", "")
    if raw.strip():
        lang = parse_language(raw)
        if lang:
            return LanguageResolution(lang, "variable", pref_path, tuple(warnings))
        warnings.append(("invalid_variable", raw))

    try:
        data = json.loads(pref_path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        pass
    except (OSError, ValueError):
        warnings.append(("unreadable_preference", str(pref_path)))
    else:
        stored = data.get("lang") if isinstance(data, dict) else None
        lang = parse_language(stored) if isinstance(stored, str) else None
        if lang:
            source = data.get("source")
            stored = source if source in ("variable", "system", "fallback") else None
            return LanguageResolution(lang, "preference", pref_path, tuple(warnings), stored)
        warnings.append(("invalid_preference", str(pref_path)))

    declared = _system_language(env, platform, ui_lang)
    if declared is None:
        return LanguageResolution("en", "fallback", pref_path, tuple(warnings))
    lang = "es" if _SPANISH.match(declared) else "en"
    return LanguageResolution(lang, "system", pref_path, tuple(warnings))


def _system_language(env: Mapping[str, str], platform: str, ui_lang: str | None) -> str | None:
    """Paso 3 de REQ-018: lo que declara el sistema, o `None` si no declara nada o falla."""
    if platform == "win32":
        # En Windows manda el idioma de la INTERFAZ; `LANG` y `LC_*` los ponen Git Bash y MSYS.
        return ui_lang if ui_lang is not None else _windows_ui_language()
    effective = ""
    for name in ("LC_ALL", "LC_MESSAGES", "LANG"):
        effective = env.get(name, "").strip()
        if effective:
            break
    base = effective.split(".", 1)[0].split("@", 1)[0].strip().lower()
    if base in UNDECLARED_LOCALE_NAMES:
        return None
    for item in env.get("LANGUAGE", "").split(":"):
        if item.strip():
            return item.strip()
    return effective


def _windows_ui_language(kernel32: object = None) -> str | None:
    """Idioma de la interfaz de Windows (`GetUserDefaultUILanguage`), nunca el formato regional.

    `kernel32` solo existe para que los tests inyecten uno falso. Cualquier fallo da `None`.
    """
    try:
        import locale

        if kernel32 is None:
            import ctypes

            kernel32 = ctypes.windll.kernel32  # type: ignore[attr-defined]
        langid = int(kernel32.GetUserDefaultUILanguage())  # type: ignore[attr-defined]
        return locale.windows_locale.get(langid) or _WINDOWS_PRIMARY_LANGUAGES.get(langid & 0x3FF)
    except Exception:
        return None


def summary_model(size: int) -> str:
    """El modelo al que iria `local_summarize` con un fichero de `size` bytes (`_role_for_size`)."""
    try:
        threshold = int(
            os.environ.get("LOCAL_DELEGATE_LONG_INPUT_CHARS", "").strip() or LONG_THRESHOLD_CHARS
        )
    except ValueError:
        threshold = LONG_THRESHOLD_CHARS
    role = "long" if size > threshold else "mechanical"
    return (
        os.environ.get(f"LOCAL_DELEGATE_MODEL_{role.upper()}", "").strip() or DEFAULT_MODELS[role]
    )


def _cooldown_until(name: str, model: str, key: str) -> object:
    """El vencimiento del modelo en un fichero de estado, o None si no se puede leer."""
    try:
        data = json.loads((log_dir() / name).read_text(encoding="utf-8"))
        return data[model][key]
    except (OSError, ValueError, KeyError, TypeError):
        return None


def cooled_model(model: str) -> bool:
    """¿Esta ese modelo enfriandose ahora? Ante cualquier duda, False: la guarda solo puede quitar
    un bloqueo con un dato legible y vigente, nunca por un fichero roto.

    Lee `cooldown.json` y, si no existe, `enfriamiento.json` con su clave vieja (un daemon de una
    version anterior). Si existe el nuevo, manda el nuevo aunque no tenga el modelo."""
    old_name, new_name = FILE_NAMES["cooldown_state"]
    new_key = COOLDOWN_STATE_KEYS["hasta"]
    if (log_dir() / new_name).exists():
        until = _cooldown_until(new_name, model, new_key)
    else:
        until = _cooldown_until(old_name, model, "hasta")
    try:
        return isinstance(until, (int, float)) and float(until) > time.time()
    except (OverflowError, ValueError):
        return False


# --- Backend cortado (issue #436, punto 3) -------------------------------------------------------
#
# Tras varios fallos de conexion seguidos el servidor abre un corte en `LOG_DIR/backend-breaker.json`
# (`local_delegate.cooldown.backend_breaker`) y las `local_*` responden al momento que el backend no
# esta. Mientras dure, sugerir delegar solo manda al agente a un error: los hooks callan. Mismo
# criterio que `cooled_model`: ante cualquier duda, False (se sugiere como siempre).

#: Copia de `local_delegate.cooldown.BREAKER_STATE_FILE`; `tests/test_backend_breaker.py` las ata.
BACKEND_BREAKER_FILE = "backend-breaker.json"


def backend_down(environ: Mapping[str, str] | None = None) -> bool:
    """¿Esta abierto el corte por backend inalcanzable? Cualquier entrada vigente basta: el fichero
    solo guarda el backend de esta maquina (`host[:puerto]`). `environ`: el del cliente, que el
    daemon pasa al clasificar; sin el, el del proceso."""
    env = os.environ if environ is None else environ
    target = str(env.get("LOCAL_DELEGATE_LOG_DIR") or "").strip()
    folder = Path(target) if target else log_dir()
    try:
        data = json.loads((folder / BACKEND_BREAKER_FILE).read_text(encoding="utf-8"))
        now = time.time()
        return any(
            isinstance(entry, dict)
            and isinstance(entry.get("until"), (int, float))
            and not isinstance(entry.get("until"), bool)
            and float(entry["until"]) > now
            for entry in data.values()
        )
    except (OSError, ValueError, AttributeError, TypeError, OverflowError):
        return False


# --- Las tools local_* no estan en la sesion (issue #595) ---------------------------------------
#
# La entrada de un hook no dice que servidores MCP tiene la sesion. El transcript si: Claude Code
# escribe un adjunto `deferred_tools_delta` con las tools diferidas que se anaden (`addedNames`) y
# quitan (`removedNames`), y los servidores que aun conectan (`pendingMcpServers`). Es un formato
# interno, asi que solo cuenta como prueba de AUSENCIA cuando todo cuadra; ante cualquier duda, False
# y el hook avisa como siempre. Limite: una tool fijada por el mod (`pinned_tools`) no sale como
# diferida; si se fijaran todas, solo un `tool_use` de una de ellas diria que estan.

#: Lo que lleva el nombre de cualquier tool del servidor, con o sin prefijo de plugin.
LOCAL_TOOL_MARK = "local-delegate__local_"
#: Por encima de este tamano el transcript no se mira (el hook no puede tardar).
TRANSCRIPT_MAX_BYTES = 32 * 1024 * 1024
_DELTA_MARK = b'"deferred_tools_delta"'
_LOCAL_TOOL_USE = re.compile(rb'"name"\s*:\s*"mcp__[^"]*local-delegate__local_[a-z0-9_]+"')
_AGENT_ID = re.compile(r"^[A-Za-z0-9_-]{1,128}$")


def _session_transcript(payload: Mapping) -> Path | None:
    """El transcript de quien llama: el del subagente si lo hay. La entrada de un subagente trae el
    `transcript_path` del principal; el suyo es `<sesion>/subagents/agent-<agent_id>.jsonl`."""
    raw = payload.get("transcript_path")
    if not isinstance(raw, str) or not raw.strip():
        return None
    main = Path(raw.strip())
    agent = payload.get("agent_id")
    if isinstance(agent, str) and agent.strip():
        if not _AGENT_ID.match(agent.strip()):
            return None
        own = main.with_suffix("") / "subagents" / f"agent-{agent.strip()}.jsonl"
        if own.is_file():
            return own
    return main


# --- Subagente con lista cerrada de tools (issue #664) -------------------------------------------
#
# Un agente con `tools:` en su definicion solo ve lo que esa lista nombra: sin `ToolSearch` ni las
# `local_*`, mandarlo a ellas (aviso, bloqueo, recordatorio de SubagentStart) lo deja sin salida. La
# entrada del hook no trae la lista de tools (doc oficial de hooks: solo `agent_id` y `agent_type`), y
# su transcript tampoco sirve: medido en los transcripts de una PC real, uno de lista cerrada SIN las
# `local_*` no tiene ningun `deferred_tools_delta`, pero uno de lista cerrada QUE LAS NOMBRA tampoco
# (se cargan de entrada). La prueba es la definicion: `agent_type` -> `.claude/agents/<...>.md` del
# proyecto (de `cwd` hacia arriba, y `CLAUDE_PROJECT_DIR`) o del usuario. Solo cuenta como ausencia
# un `tools:` explicito sin comodin y sin ninguna tool del servidor; todo lo demas (sin definicion,
# agente de plugin o integrado, `tools:` ausente o ilegible) es duda, y ante la duda, como hoy.

#: Un nombre de agente que se busca: sin `:` (los de plugin viven en su plugin) ni separadores.
_AGENT_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,127}$")
#: Topes de la busqueda: el hook no puede tardar con una carpeta enorme o un fichero gigante.
AGENT_FILE_MAX_BYTES = 256 * 1024
AGENT_DIR_MAX_FILES = 300
#: Of each definition only its head is read: the frontmatter goes first.
AGENT_HEAD_BYTES = 16 * 1024
_AGENT_PARENTS_MAX = 32


def _agent_dirs(payload: Mapping) -> list[Path]:
    """Las carpetas de definiciones, de la mas cercana a la mas general."""
    dirs: list[Path] = []
    project = str(os.environ.get("CLAUDE_PROJECT_DIR") or "").strip()
    if project:
        dirs.append(Path(project) / ".claude" / "agents")
    cwd = payload.get("cwd")
    if isinstance(cwd, str) and cwd.strip():
        here = Path(cwd.strip())
        dirs += [p / ".claude" / "agents" for p in [here, *here.parents][:_AGENT_PARENTS_MAX]]
    config = str(os.environ.get("CLAUDE_CONFIG_DIR") or "").strip()
    dirs.append(Path(config) / "agents" if config else _home(os.environ) / ".claude" / "agents")
    unique: list[Path] = []
    for folder in dirs:
        if folder not in unique:
            unique.append(folder)
    return unique


def _frontmatter(text: str) -> list[str] | None:
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return None
    for index, line in enumerate(lines[1:], start=1):
        if line.strip() == "---":
            return lines[1:index]
    return None


def _unquote(value: str) -> str:
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "'\"":
        return value[1:-1].strip()
    return value


def _frontmatter_value(lines: list[str], key: str) -> list[str] | None:
    """Los valores de `key` (en linea, separados por comas o `[...]`, o como lista YAML `- x`);
    None si la clave no esta, y [] (duda) con una forma que este parser no lee entera: una lista
    `[` partida en varias lineas, un bloque de texto (`>`, `|`) o una lista con lineas raras."""
    for index, line in enumerate(lines):
        if not line.startswith(f"{key}:"):
            continue
        inline = _unquote(line[len(key) + 1 :])
        if inline:
            if inline.startswith(("[", "{")) and inline.endswith(("]", "}")):
                inline = inline[1:-1]
            if inline[:1] in ">|&*!" or any(mark in inline for mark in "[]{}#"):
                return []
            return [item for item in (_unquote(part) for part in inline.split(",")) if item]
        items = []
        for follow in lines[index + 1 :]:
            stripped = follow.strip()
            if not stripped or stripped.startswith("#"):
                continue
            if stripped.startswith("- ") or stripped == "-":
                item = _unquote(stripped[1:])
                if "#" in item:
                    return []
                if item:
                    items.append(item)
                continue
            if follow[:1].isspace():
                return []
            break
        return items
    return None


def _agent_definition_tools(payload: Mapping) -> list[str] | None:
    """El `tools:` de la definicion del agente que llama; None si no hay definicion o no lo trae."""
    name = payload.get("agent_type")
    if not isinstance(name, str) or not _AGENT_NAME.match(name.strip()):
        return None
    name = name.strip()
    for folder in _agent_dirs(payload):
        try:
            if not folder.is_dir():
                continue
            # The usual file first (`<name>.md`), then the rest: the `name:` field rules.
            files = sorted(folder.glob("*.md"), key=lambda f: (f.stem != name, f.name))
            files = files[:AGENT_DIR_MAX_FILES]
        except OSError:
            continue
        for file in files:
            try:
                if not file.is_file() or file.stat().st_size > AGENT_FILE_MAX_BYTES:
                    continue
                with file.open("rb") as handle:
                    head = handle.read(AGENT_HEAD_BYTES)
                text = head.decode("utf-8", errors="replace").lstrip("﻿")
                lines = _frontmatter(text)
            except OSError:
                continue
            if lines is None:
                continue
            declared = _frontmatter_value(lines, "name")
            own = declared[0] if declared else file.stem
            if own == name:
                return _frontmatter_value(lines, "tools")
    return None


def closed_agent_without_local_tools(payload: object) -> bool:
    """¿Es quien llama un subagente cuya definicion cierra la lista de tools sin las `local_*`?"""
    try:
        if not isinstance(payload, Mapping):
            return False
        tools = _agent_definition_tools(payload)
        if not tools:
            return False
        for tool in tools:
            if tool == "*" or (tool.startswith("mcp__") and "*" in tool):
                return False
            if "local-delegate" in tool:
                return False
        return True
    except (OSError, ValueError, TypeError, AttributeError, RecursionError):
        return False


# --- Subagent nudge (T76, REQ-099, REQ-100) -----------------------------------------------------
# The `PreToolUse` hook on `Agent` appends one concrete step to the prompt of the subagent about to
# start (`updatedInput`). The text ends with a fixed marker, so that a later hook (`record_call`)
# can tell from the subagent's own transcript that the prompt was nudged: the row of the usage log
# then carries the mode in `nudge`.

#: Name of the switch (environment variable, read on every call): anything but `0/false/no/off`
#: keeps the nudge on. The same name is declared in `config.HOOK_SUBAGENT_NUDGE`.
NUDGE_ENV = "LD_HOOK_SUBAGENT_NUDGE"
#: Last words of the appended step; also what `nudge_mode` looks for.
NUDGE_MARKER = "[local-delegate:nudge]"
#: The three modes of the `nudge` field of the usage log.
NUDGE_PROMPT, NUDGE_START_ONLY, NUDGE_OFF = "prompt", "start_only", "off"
#: How much of the start of a subagent transcript is searched for the marker.
NUDGE_HEAD_BYTES = 256 * 1024
#: A prompt that already names the tools: the MCP prefix or any `local_<tool>` of the catalog.
_NAMES_LOCAL_TOOLS = re.compile(r"mcp__local-delegate__|\blocal_[a-z][a-z_]+\b")


def nudge_enabled(environ: Mapping[str, str] | None = None) -> bool:
    """¿Esta encendido el empujon al prompt del subagente? Por defecto si (decision 30 del SDD)."""
    env = current_environ() if environ is None else environ
    return str(env.get(NUDGE_ENV, "1")).strip().lower() not in {"0", "false", "no", "off"}


def nudge_skip_reason(payload: object) -> str | None:
    """Por que NO se empuja el prompt de este `Agent`, o `None` si se empuja.

    `no_prompt`: no hay texto que ampliar; `auto_mode`: con `updatedInput` y sin
    `permissionDecision`, el modo auto puede denegar la llamada cambiada (doc de hooks), y un
    `allow` saltaria el permiso del usuario; `already_named`: el prompt ya nombra las tools;
    `closed_agent`: el tipo de agente cierra su lista de tools sin las `local_*`."""
    if not isinstance(payload, Mapping):
        return "no_prompt"
    tool_input = payload.get("tool_input")
    prompt = tool_input.get("prompt") if isinstance(tool_input, Mapping) else None
    if not isinstance(prompt, str) or not prompt.strip():
        return "no_prompt"
    if payload.get("permission_mode") == "auto":
        return "auto_mode"
    if _NAMES_LOCAL_TOOLS.search(prompt):
        return "already_named"
    subagent_type = cast(Mapping, tool_input).get("subagent_type")

    if isinstance(subagent_type, str) and closed_agent_without_local_tools(
        {**payload, "agent_type": subagent_type}
    ):
        return "closed_agent"
    return None


def nudged_input(tool_input: Mapping) -> dict:
    """La entrada de `Agent` con el paso añadido al final del `prompt`; el resto, igual."""
    step = hook_text("subagent.nudge", marker=NUDGE_MARKER)
    return {**tool_input, "prompt": f"{str(tool_input['prompt']).rstrip()}\n\n{step}"}


def _own_transcript(hook_input: Mapping) -> Path | None:
    """El transcript del propio subagente (nunca el del hilo principal), si existe."""
    raw = hook_input.get("agent_transcript_path")
    if isinstance(raw, str) and raw.strip():
        own = Path(raw.strip())
        return own if own.is_file() else None
    derived = _session_transcript(hook_input)
    main = hook_input.get("transcript_path")
    if derived is None or not isinstance(main, str) or derived == Path(main.strip()):
        return None
    return derived if derived.is_file() else None


def nudge_mode(hook_input: Mapping) -> str | None:
    """El modo del empujon de la llamada `local_*` de un SUBAGENTE (`None` en el hilo principal).

    `off`: el interruptor esta apagado; `prompt`: el transcript propio del subagente lleva el
    marcador; `start_only`: ni apagado ni marcado (solo el recordatorio de `SubagentStart`: tipo
    cerrado, prompt que ya nombra las tools, modo auto, o un cliente sin `updatedInput`)."""
    try:
        if not _text(hook_input.get("agent_id")):
            return None
        if not nudge_enabled():
            return NUDGE_OFF
        own = _own_transcript(hook_input)
        if own is None:
            return NUDGE_START_ONLY
        with own.open("rb") as handle:
            head = handle.read(NUDGE_HEAD_BYTES)
        return NUDGE_PROMPT if NUDGE_MARKER.encode() in head else NUDGE_START_ONLY
    except Exception:
        return None


def _own_transcript_shows_local_tools(payload: Mapping) -> bool:
    """¿El transcript PROPIO de quien llama prueba que tiene las `local_*`? Un `tool_use` de una, o un
    `deferred_tools_delta` que las anade: la definicion hallada puede no ser la que cargo Claude Code.
    El de un subagente es el suyo, nunca el del principal (que puede tenerlas); sin `agent_id`
    (`--agent`) el de la sesion es el propio."""
    path = _session_transcript(payload)
    if path is None:
        return False
    agent = payload.get("agent_id")
    if isinstance(agent, str) and agent.strip() and path.name != f"agent-{agent.strip()}.jsonl":
        return False
    if not path.is_file() or path.stat().st_size > TRANSCRIPT_MAX_BYTES:
        return False
    data = path.read_bytes()
    if _LOCAL_TOOL_USE.search(data):
        return True
    start = data.find(_DELTA_MARK)
    while start != -1:
        line_start = data.rfind(b"\n", 0, start) + 1
        line_end = data.find(b"\n", start)
        line_end = len(data) if line_end == -1 else line_end
        start = data.find(_DELTA_MARK, line_end)
        try:
            event = json.loads(data[line_start:line_end])
        except ValueError:
            continue
        delta = event.get("attachment") if isinstance(event, dict) else None
        if not isinstance(delta, dict) or delta.get("type") != "deferred_tools_delta":
            continue
        if any(LOCAL_TOOL_MARK in str(n) for n in delta.get("addedNames") or []):
            return True
    return False


def local_tools_absent(payload: object) -> bool:
    """¿Esta sesion NO tiene las tools `local_*`? True con una de dos pruebas: un subagente cuya
    definicion cierra la lista sin ellas (issue #664) y que no las ha usado, o un transcript con al
    menos un `deferred_tools_delta` legible, ninguna tool del servidor en el conjunto neto de
    diferidas, ningun servidor `local-delegate` pendiente en el ultimo y ningun `tool_use` de una de
    sus tools (issue #595)."""
    try:
        if not isinstance(payload, Mapping):
            return False
        if closed_agent_without_local_tools(payload):
            return not _own_transcript_shows_local_tools(payload)
        path = _session_transcript(payload)
        # Solo un fichero normal: una FIFO o un dispositivo colgarian `read_bytes`.
        if path is None or not path.is_file() or path.stat().st_size > TRANSCRIPT_MAX_BYTES:
            return False
        data = path.read_bytes()
        if _LOCAL_TOOL_USE.search(data):
            return False
        deferred: set[str] = set()
        pending: list = []
        seen = False
        start = data.find(_DELTA_MARK)
        while start != -1:
            line_start = data.rfind(b"\n", 0, start) + 1
            line_end = data.find(b"\n", start)
            line_end = len(data) if line_end == -1 else line_end
            start = data.find(_DELTA_MARK, line_end)
            try:
                event = json.loads(data[line_start:line_end])
            except ValueError:
                continue
            delta = event.get("attachment") if isinstance(event, dict) else None
            if not isinstance(delta, dict) or delta.get("type") != "deferred_tools_delta":
                continue
            seen = True
            deferred |= {n for n in delta.get("addedNames") or [] if isinstance(n, str)}
            deferred -= {n for n in delta.get("removedNames") or [] if isinstance(n, str)}
            pending = delta.get("pendingMcpServers") or []
        if not seen:
            return False
        if any("local-delegate" in str(server) for server in pending):
            return False
        # Sin ninguna tool MCP diferida, las MCP pueden estar cargadas de entrada (tool search
        # apagado o por debajo de su umbral) y el delta solo traer built-ins: no prueba nada.
        if not any(name.startswith("mcp__") for name in deferred):
            return False
        return not any(LOCAL_TOOL_MARK in name for name in deferred)
    except (OSError, ValueError, TypeError, AttributeError, RecursionError):
        return False


# --- Cruce entre el bloqueo y la delegacion que venga despues -----------------------------------
#
# El hook y el servidor MCP son procesos distintos que escriben en ficheros distintos, asi que
# hasta ahora «cuantos avisos acabaron en delegacion» solo se podia responder cruzando los dos
# logs a mano. Aqui el hook deja una nota con el identificador del bloqueo y una huella de la
# ruta, y el servidor la recoge cuando le llega una tool con ese mismo `path`.
#
# El identificador NO viaja por el agente: pedirle que lo pase seria depender de que obedezca, y
# lo que se quiere medir es justamente cuanto obedece.
#
# Se guarda la HUELLA de la ruta, no la ruta: este fichero hereda la regla de la telemetria de
# hooks, que nunca escribe rutas ni contenido.

#: Cuantas notas se conservan. Son el rastro de los ultimos bloqueos, no un historial.
MAX_NOTES = 200


def path_digest(path: str) -> str:
    """Huella estable de una ruta, para poder cruzarla sin guardarla.

    Normaliza may/minusculas y separadores porque Windows da la misma ruta de varias formas y el
    hook la recibe del cliente mientras que el servidor la recibe del agente.
    """
    normal = os.path.normcase(os.path.abspath(path))
    return hashlib.sha256(normal.encode("utf-8", "replace")).hexdigest()[:16]


def block_notes_path() -> Path:
    return Path(tempfile.gettempdir()) / FILE_NAMES["block_notes"][1]


def legacy_block_notes_path() -> Path:
    """Las notas que escribe un hook de una version anterior: el daemon las lee tambien."""
    return Path(tempfile.gettempdir()) / FILE_NAMES["block_notes"][0]


def record_block(block_id: str, path: str, notes: Path | None = None) -> None:
    """Deja la nota del bloqueo. Best-effort: si falla, se pierde la medicion, no la sesion."""
    notes_file = notes or block_notes_path()
    line = json.dumps(
        {"id": block_id, "sha": path_digest(path), "ts": time.time()},
        ensure_ascii=False,
    )
    # Leer, añadir y recortar es un solo paso bajo el cerrojo de `append_line`: dos bloqueos a la
    # vez reescribían el fichero cada uno con lo que leyó, y la nota del primero se perdía. Mientras
    # cabe se añade al final; lleno, se queda la mitad más reciente (una reescritura cada
    # `MAX_NOTES // 2` notas, y no en cada una).
    try:
        fd = _open_shared(notes_file, os.O_RDWR)
        try:
            with _exclusive(fd, APPEND_LOCK_WAIT_S):
                os.lseek(fd, 0, os.SEEK_SET)
                chunks = []
                while chunk := os.read(fd, 1 << 16):
                    chunks.append(chunk)
                previous = b"".join(chunks)
                lines = [x for x in previous.decode("utf-8", "replace").splitlines() if x.strip()]
                if len(lines) < MAX_NOTES:
                    data = line.encode("utf-8") + b"\n"
                    if previous and not previous.endswith(b"\n"):
                        data = b"\n" + data
                    os.lseek(fd, 0, os.SEEK_END)
                else:
                    keep = lines[-(MAX_NOTES // 2 - 1) :]
                    data = ("\n".join([*keep, line]) + "\n").encode("utf-8")
                    os.lseek(fd, 0, os.SEEK_SET)
                end = len(data)
                while data:
                    data = data[os.write(fd, data) :]
                if len(lines) >= MAX_NOTES:
                    os.ftruncate(fd, end)  # después de escribir: nunca queda vacío
        finally:
            os.close(fd)
    except OSError:
        # Best-effort a proposito: perder esta nota cuesta una correlacion en la medicion;
        # romperle la lectura al usuario por no poder escribir un fichero cuesta mucho mas.
        pass


# --- Notas de atribucion: quien pidio cada delegacion (coste-api-y-cuota, REQ-002) ---------------
#
# El hook `record_call.py` (antes `anotar_llamada.py`) deja, por cada `tools/call` de
# local-delegate, una nota con lo que solo trae la entrada del hook (`agent_id`, `agent_type`,
# `effort`) y el `transcript_path`, que es donde el servidor busca despues el modelo. El servidor la recoge por `tool_use_id`
# (`attribution.read_note`): el formato vive en dos sitios y lo ata un test de ida y vuelta.
#
# UNA nota por fichero, y no un fichero con todas como el de los bloqueos: los subagentes llaman en
# paralelo, y dos hooks que reescriben el mismo fichero se pisan. Cada nota se escribe en un
# temporal del mismo directorio y se mueve con `os.replace`, que es atomico: el servidor nunca lee
# una a medias.
#
# Guarda `transcript_path` aunque la telemetria de hooks nunca escribe rutas: esto no es
# telemetria, vive en el temporal y caduca a los diez minutos.

#: Pasado este rato una nota ya no cuenta (REQ-003) y el hook la borra.
NOTE_TTL_S = 600.0

#: Forma de un `tool_use_id`. Se valida ANTES de construir la ruta: el id acaba en un nombre de
#: fichero, y uno con `..` o separadores escribiria fuera del directorio.
TOOL_USE_ID_PATTERN = re.compile(r"^toolu_[A-Za-z0-9_-]{1,64}$")


def call_notes_dir() -> Path:
    """Junto a `block_notes_path()`: el temporal del usuario, que comparten el hook y el daemon."""
    return Path(tempfile.gettempdir()) / FILE_NAMES["call_notes_dir"][1]


def legacy_call_notes_dir() -> Path:
    """Donde deja sus notas un hook `anotar_llamada.py` de una version anterior."""
    return Path(tempfile.gettempdir()) / FILE_NAMES["call_notes_dir"][0]


def _effort_of(hook_input: dict) -> str | None:
    """`effort.level` de la entrada del hook. NUNCA `CLAUDE_EFFORT`: esa variable se hereda del
    proceso padre y no dice el esfuerzo de esta llamada (medido: `--effort low` y el hook vio
    `high`)."""
    effort = hook_input.get("effort")
    level = effort.get("level") if isinstance(effort, dict) else None
    return level if isinstance(level, str) and level else None


def _text(value: object) -> str | None:
    return value if isinstance(value, str) and value else None


#: Prefix of the session key, so the key is never the plain hash of an id someone else hashes.
SESSION_KEY_PREFIX = "local-delegate-session:"


def session_key(session_id: object) -> str | None:
    """One-way key of a Claude Code session (claude-plugin-and-mods, REQ-017), or `None`.

    The note and the log line carry this key and never the id itself (REQ-003 and REQ-072 of
    coste-api-y-cuota). `/api/stats?session=<id>` hashes the id it receives the same way, so the
    mod's status line can ask for the savings of its own session.
    """
    if not isinstance(session_id, str) or not session_id:
        return None
    digest = hashlib.sha256(f"{SESSION_KEY_PREFIX}{session_id}".encode())
    return digest.hexdigest()[:32]


def _prune_notes(directory: Path, now: float) -> None:
    """Borra, best-effort, las notas que ya no cuentan. Sin esto el directorio solo creceria."""
    try:
        stale = [p for p in directory.iterdir() if now - p.stat().st_mtime > NOTE_TTL_S]
    except OSError:
        return
    for stale_note in stale:
        try:
            stale_note.unlink()
        except OSError:
            pass  # otro hook la borro antes, o esta abierta: se intentara la proxima vez


def record_call(hook_input: dict, directory: Path | None = None) -> bool:
    """Escribe la nota de esta llamada. Devuelve si la escribio. Nunca lanza."""
    try:
        tool_use_id = hook_input.get("tool_use_id")
        if not isinstance(tool_use_id, str) or not TOOL_USE_ID_PATTERN.match(tool_use_id):
            return False
        target = directory or call_notes_dir()
        now = time.time()
        note = {
            "tool_use_id": tool_use_id,
            "ts": now,
            "agent_id": _text(hook_input.get("agent_id")),
            "agent_type": _text(hook_input.get("agent_type")),
            "effort": _effort_of(hook_input),
            "transcript_path": _text(hook_input.get("transcript_path")),
            "session_key": session_key(hook_input.get("session_id")),
        }
        mode = nudge_mode(hook_input)
        if mode is not None:
            note["nudge"] = mode
        target.mkdir(parents=True, exist_ok=True)
        descriptor, tmp_name = tempfile.mkstemp(dir=target, prefix=".", suffix=".tmp")
        try:
            with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
                json.dump(note, stream, ensure_ascii=False)
            os.replace(tmp_name, target / f"{tool_use_id}.json")
        except OSError:
            try:
                os.unlink(tmp_name)
            except OSError:
                # Limpieza de mejor esfuerzo: un hook nunca lanza, y el fallo ya se comunica
                # devolviendo False justo debajo.
                pass
            return False
        _prune_notes(target, now)
        return True
    except Exception:
        # Best-effort a proposito: perder la nota deja la delegacion para el relleno; romperle la
        # llamada al usuario por un fichero temporal costaria mucho mas.
        return False


# --- The note of a Codex call (#669) -------------------------------------------------------------
# The Codex hook `codex-mcp-call` (PreToolUse on our MCP tools) leaves one note per call in the same
# directory, under a name of its own (`codex-<call id>.json`), so it never meets a note of Claude
# Code. The server picks it up by the `_meta.callId` Codex sends (`attribution.read_codex_note`).
# It carries what only the hook input has: the model, the subagent and the session, the last as its
# one-way key. Never `cwd`, `transcript_path`, `tool_input` nor the session id itself.

#: File name prefix of a Codex note.
CODEX_NOTE_PREFIX = "codex-"

#: Shape of a Codex `call_id` (`call_...` of the model, `exec-<uuid>` in code mode). Checked before
#: it becomes a file name, like `TOOL_USE_ID_PATTERN`.
CODEX_CALL_ID_PATTERN = re.compile(r"^[A-Za-z0-9_-]{1,128}$")

#: Shape of the model slug kept from the hook input; anything else is dropped.
CODEX_MODEL_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:/-]{0,79}$")

#: Shape of the agent type (the role name of a Codex subagent) kept from the hook input.
CODEX_AGENT_TYPE_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,63}$")


def _shaped(value: object, pattern: re.Pattern) -> str | None:
    """``value`` when it is a string that fully matches ``pattern``, else `None`."""
    text = _text(value)
    return text if text and pattern.fullmatch(text) else None


def codex_note_name(call_id: object) -> str | None:
    """`codex-<id>.json` for a valid Codex call id, else `None`."""
    if not isinstance(call_id, str) or not CODEX_CALL_ID_PATTERN.fullmatch(call_id):
        return None
    return f"{CODEX_NOTE_PREFIX}{call_id}.json"


def record_codex_call(hook_input: dict, directory: Path | None = None) -> bool:
    """Writes the note of this Codex call. Returns whether it did. Never raises."""
    try:
        call_id = hook_input.get("tool_use_id")
        name = codex_note_name(call_id)
        if name is None:
            return False
        target = directory or call_notes_dir()
        now = time.time()
        # Every text field with a bounded shape: what does not fit is dropped, never cut.
        note = {
            "tool_use_id": call_id,
            "ts": now,
            "client": "codex",
            "model": _shaped(hook_input.get("model"), CODEX_MODEL_PATTERN),
            "agent_id": _shaped(hook_input.get("agent_id"), CODEX_CALL_ID_PATTERN),
            "agent_type": _shaped(hook_input.get("agent_type"), CODEX_AGENT_TYPE_PATTERN),
            "session_key": session_key(hook_input.get("session_id")),
        }
        target.mkdir(parents=True, exist_ok=True)
        descriptor, tmp_name = tempfile.mkstemp(dir=target, prefix=".", suffix=".tmp")
        try:
            with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
                json.dump(note, stream, ensure_ascii=False)
            os.replace(tmp_name, target / name)
        except OSError:
            try:
                os.unlink(tmp_name)
            except OSError:
                # Best-effort cleanup: a hook never raises, and False below says it failed.
                pass
            return False
        _prune_notes(target, now)
        return True
    except Exception:
        # Best-effort on purpose: a lost note leaves the row with its session only.
        return False
