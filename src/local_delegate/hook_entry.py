"""`hook <nombre>`: los hooks de la entrega por plugin, en proceso y sin cargar el servidor (REQ-003).

El plugin declara cada hook como `<python del entorno de uv tool> -I -m local_delegate.hook <nombre>`
(vía B de T0, `evidence/T0.md`); `local-delegate hook <nombre>` llega aquí por el mismo camino. Lo
que corre es **el mismo script** de `resources/hooks/` que usa la entrega por settings, ejecutado en
este proceso con `runpy` y con su ruta empaquetada como `__file__`: así la huella de telemetría
(`hook_common.version_de`) es idéntica en las dos entregas y la serie de la ventana P-4 no se corta.

Tres reglas, y las tres existen porque Claude Code bloquea el prompt o la tool con el código 2:

- un nombre desconocido sale con 0 y sin texto (un plugin más nuevo que el paquete);
- cualquier fallo de un hook sale con 0 y deja una línea en `LOG_DIR/hook-failures.jsonl`, solo con el tipo;
- `local_delegate.hook` envuelve todo esto y sale con 0 en todo hook de `hooks.json`.

The mod subcommands below are not hooks of `hooks.json`: a failed `classify`, `record-read` or
`record-failure` exits with 1 (never 2), so the mod knows the answer or the line did not come
(`record-read`: it then retries the decision and asks `record-failure` for the `ModRecordLost` line,
so the mod never rewrites `hook-failures.jsonl` itself).

`read`, `mcp-read` and `shell` ask the policy gate first (`policy_gate`, REQ-019), whatever the
read switch says. Con la capa «activo» del hook de lectura apagada salen después, tras importar solo
`read_switch`: en la entrega por plugin esas entradas van siempre declaradas.
`policy-gate` is the gate alone, which `install` registers in `settings.json` when a policy
provider is installed or a policy is required (`install.register_policy_gate`).

Dos subcomandos más no son hooks de `hooks.json`: los llama el mod de lectura por `$.process.run`
(plan, Ola 5, «Contrato de `hook classify`»):

- `hook classify`: stdin, la entrada de un hook `PreToolUse` (`tool_name`, `tool_input`, `cwd`,
  `session_id`); stdout, `{"kind", "path", "scope", "bytes", "range", "via", "read_switch"}` de
  `read_classifier.classify`. `hook classify --list-tools` da la lista JSON de tools que pueden
  leer o escribir (`mcp__*` es un prefijo); `hook classify --config`, los datos del prefiltro del
  mod (`read_classifier.prefilter_config`: tools, extensiones de prosa, umbral en bytes y primeros
  tokens inofensivos), que el mod pide una vez al empezar la sesión.

El mod lanza los dos por `python -I -m local_delegate.hook`, nunca por `-m local_delegate hook`:
esa vía entra por `entrypoint`, que importa el servidor y el SDK de MCP (654 ms de importación
medidos en `evidence/F4-live.md`, frente a ~75 ms de esta).
El mod pregunta antes al daemon (`POST /api/hook/classify` y `/api/hook/classify-config`, en
`web/metrics.py`), que responde con las mismas `classify_text` (en `hook_classify`) y `config_text` de aquí y con el
entorno que manda el mod (`CLASSIFY_ENV`); el proceso queda de respaldo (F4-classify-daemon).

- `hook record-read`: stdin, la salida de `classify` más `decision` y `session_id`; escribe en la
  telemetría de los hooks la misma línea que habría escrito el hook de esa vía, más `decision` y
  `source: "mod"` (`hook_common.MOD_DECISIONS`). No escribe nada en stdout. El mod lo pide antes
  al daemon (`POST /api/hook/record-read`), que escribe con la misma `record_read` de aquí y con el
  entorno que manda el mod (`RECORD_ENV`); el proceso queda de respaldo (F4-read-fixes: tras el
  diálogo del mod, la vía del proceso se perdía en silencio).
"""

from __future__ import annotations

import os
import re
import sys

#: Type checkers take the name for true. At run time it is whatever `typing` says if something
#: already loaded it, and false otherwise: `typing` is never imported just to ask.
TYPE_CHECKING = getattr(sys.modules.get("typing"), "TYPE_CHECKING", False)
if TYPE_CHECKING:  # `pathlib` alone takes longer to load than the policy gate to answer
    from pathlib import Path
    from typing import Self

#: Nombre del hook → (script de `resources/hooks/`, ¿depende de la capa «activo» de lectura?).
#: Es el contrato con `hooks.json` del plugin (decisión 2 del plan).
HOOKS: dict[str, tuple[str, bool]] = {
    "prompt": ("suggest_delegate_prompt.py", False),
    "record-call": ("record_call.py", False),
    "read": ("suggest_delegate_read.py", True),
    "mcp-read": ("suggest_delegate_read.py", True),
    "shell": ("suggest_delegate_shell.py", True),
    "subagent-start": ("subagent_start.py", False),
    "subagent-stop": ("subagent_stop.py", False),
    "subagent-nudge": ("subagent_nudge.py", False),
}

#: The policy gate alone (REQ-019). Not in `HOOKS`: `hooks.json` of the plugin does not declare it.
POLICY_GATE = "policy-gate"

#: Prefix of the Codex hooks (`codex_hooks.NAMES`), written to `~/.codex/hooks.json` by `install`.
#: They run in this process, not as scripts of `resources/hooks/` (#669).
CODEX_PREFIX = "codex-"

#: Subcomandos del mod de lectura (no son hooks de `hooks.json`). Salen con 0, o con 1 si fallan.
COMMANDS = ("classify", "record-read", "record-failure")

#: Opción de `classify` que lista las tools en vez de clasificar.
LIST_TOOLS_FLAG = "--list-tools"
#: Opción de `classify` que da los datos del prefiltro del mod (`read_classifier.prefilter_config`).
CONFIG_FLAG = "--config"

#: Las variables de entorno que leen `classify` y `classify --config`, y solo esas: la capa «activo»
#: (`read_switch`: la variable y el fichero `LOG_DIR/read-hook.json`), la de bloqueo
#: (`hook_common.block_state`: la variable y `~/.claude/local-delegate-block-off`), el umbral bajo
#: (`read_classifier.summarizable`) y lo que sitúa `LOG_DIR` y la carpeta personal (`~` de las rutas).
#: El daemon no tiene el entorno de Claude Code, así que el mod de lectura manda estas en la petición
#: (`POST /api/hook/classify`) y el endpoint usa esas en vez de las de su proceso. El mod las lee
#: una por una; `test_mod_static.py` ata su lista a esta.
CLASSIFY_ENV = (
    "LD_HOOK_READ_ENABLED",
    "LD_HOOK_READ_BLOCK",
    "LD_HOOK_READ_SWITCH_FILE",
    "LD_HOOK_READ_SUGGEST_KB",
    "LOCAL_DELEGATE_LOG_DIR",
    "LOCALAPPDATA",
    "XDG_DATA_HOME",
    "USERPROFILE",
    "HOME",
)

#: Las de `record-read`: las de `classify` (el estado del bloqueo y `~`) más el destino de la
#: telemetría, el interruptor del experimento (`hook_common.record`/`enabled`) y el umbral de la banda
#: fuerte (`LD_HOOK_READ_STRONG_KB`, que decide `band` de la línea). El mod las manda en
#: `POST /api/hook/record-read`; `test_mod_static.py` ata la lista del mod a esta.
RECORD_ENV = (
    *CLASSIFY_ENV,
    "LD_HOOK_TELEMETRY_LOG",
    "LD_HOOK_ENABLED",
    "LD_HOOK_READ_STRONG_KB",
)

#: Log de fallos de los hooks, en `LOG_DIR`. Una línea por fallo: hora, hook y tipo de excepción.
FAILURE_LOG = "hook-failures.jsonl"

#: Tope del log de fallos: pasado este tamaño no se escribe más (un hook roto en bucle no llena
#: el disco; con una línea ya se sabe que falla).
FAILURE_LOG_MAX_BYTES = 256 * 1024


_HOOKS_DIR = os.path.join(os.path.dirname(os.path.realpath(__file__)), "resources", "hooks")


def hooks_dir() -> Path:
    """La carpeta de los scripts empaquetados (la misma que copia la entrega por settings)."""
    from pathlib import Path

    return Path(_HOOKS_DIR)


def _utf8_streams() -> None:
    """stdin y stdout en UTF-8: con `-I` Python ignora `PYTHONUTF8` y `PYTHONIOENCODING`, y en una
    tubería de Windows saldría cp1252. Claude Code manda y espera UTF-8; un carácter fuera de esa
    tabla tumbaba el aviso entero."""
    for stream in (sys.stdin, sys.stdout):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is None:
            continue
        try:
            reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError, OSError):
            continue  # un flujo ya leído o cerrado: se queda como estaba


def _run_script(script: Path, args: list[str]) -> None:
    """Corre el script como `__main__`, como lo correría `python <script> <args>`."""
    import runpy

    saved_argv, saved_path = sys.argv, list(sys.path)
    sys.argv = [str(script), *args]
    # Los scripts importan `hook_common` (y `shell`, `suggest_delegate_read`) como módulos sueltos.
    sys.path.insert(0, str(script.parent))
    try:
        runpy.run_path(str(script), run_name="__main__")
    except SystemExit as exc:
        if exc.code not in (None, 0):
            raise
    finally:
        sys.argv, sys.path[:] = saved_argv, saved_path


def _read_stdin() -> str:
    """The whole input of the hook as text; a test may have put a plain text stream there."""
    buffer = getattr(sys.stdin, "buffer", None)
    return buffer.read().decode("utf-8", "replace") if buffer is not None else sys.stdin.read()


def _policy_answered(raw: str, origin: str) -> bool:
    """Asks the policy gate; whether it printed the answer of this hook."""
    return _load_hook_module("policy_gate").run(raw, origin=origin)


class _Contained:
    """`with _Contained() as kept:` a block that only `KeyboardInterrupt` gets out of.

    A gate that breaks has to deny, and an extension may raise anything: `SystemExit`,
    `GeneratorExit` or a class of its own that is not an `Exception`. What was raised is in
    `kept.error`, and the caller answers for it or raises it again."""

    def __init__(self) -> None:
        self.error: BaseException | None = None

    def __enter__(self) -> Self:
        return self

    def __exit__(self, _kind: object, error: BaseException | None, _trace: object) -> bool:
        if isinstance(error, KeyboardInterrupt):
            return False
        self.error = error
        return True


def _denied_by_failure(name: str, exc: BaseException) -> bool:
    """The hook `name` broke before the policy gate answered: whether that denies the call, with the
    denial already printed (`hook.deny`)."""
    from . import hook

    if not hook.denies_on_failure(name):
        return False
    hook.deny()
    _log_failure(name, exc)
    return True


def _load_hook_module(name: str):
    """Un módulo suelto de `resources/hooks/` (como lo importan los scripts entre sí)."""
    import importlib

    if _HOOKS_DIR not in sys.path:
        # Al final: en el daemon `sys.path` es de todos, y ningún nombre de la carpeta tapa a otro.
        sys.path.append(_HOOKS_DIR)
    return importlib.import_module(name)


def classify_text(payload: object, environ) -> str:
    """`hook_classify.classify_text`, imported only when asked (the inactive hooks import nothing).

    The implementation lives in `hook_classify`, which `codex_reads` imports too: so `codex_reads`
    does not import this module, which imports `codex_hooks`, which imports `codex_reads`.
    """
    from .hook_classify import classify_text as classify

    return classify(payload, environ)


def config_text(environ) -> str:
    """La respuesta de `hook classify --config` (sin el salto final); como `classify_text`."""
    import json

    from .resources.hooks import read_classifier

    return json.dumps(read_classifier.prefilter_config(environ))


def _classify(args: list[str]) -> None:
    import json

    if LIST_TOOLS_FLAG in args:
        print(json.dumps(_load_hook_module("read_classifier").list_tools()))
        return
    if CONFIG_FLAG in args:
        print(config_text(os.environ))
        return
    try:
        payload = json.load(sys.stdin)
    except ValueError:
        payload = {}
    print(classify_text(payload, os.environ))


def record_read(entry: object, environ) -> None:
    """Escribe la línea de `hook record-read` para `entry`, con `environ` como entorno.

    La única implementación: la usan el CLI (con `os.environ`) y el endpoint del daemon
    `POST /api/hook/record-read` (con el entorno que manda el mod, `RECORD_ENV`). Corre el
    `record_decision` del script de esa vía, el mismo que escribe la línea del hook, viendo
    `environ` por `hook_common.run_with_environ`: no lee ni toca `os.environ` cuando le pasan otro.

    The line carries the project of its session (REQ-016, D13): the entry has no `transcript_path`,
    so `hook_common.project_of_session` finds the session's transcript from its `session_id` under
    the PROCESS's projects root, and `project_identity` hashes it with the PROCESS's `LOG_DIR` salt,
    as the usage row does. Neither comes from `environ`, which the mod sends.
    """
    if not isinstance(entry, dict):
        return
    via = str(entry.get("via") or "")
    script = "suggest_delegate_shell" if via.startswith("shell_") else "suggest_delegate_read"
    module = _load_hook_module(script)
    # El `hook_common` que importó el script (módulo suelto), no el del paquete: es el que lee.
    common = _load_hook_module("hook_common")
    common.run_with_environ(environ, _record_decision, common, module, entry)


def _session_project(common, session_id: object) -> dict:
    """`caller_project`/`caller_project_kind` of the session's transcript, or `{}`; never raises."""
    try:
        transcript = common.project_of_session(session_id)
        return {} if transcript is None else common.project_identity(transcript)
    except Exception:
        return {}


def _record_decision(common, module, entry: dict) -> None:
    # The variable goes into the LOOSE `hook_common`, the one `record_decision` and `context_of` read.
    project = _session_project(common, entry.get("session_id"))
    # `record_or_raise`: a line that cannot be written raises here instead of passing for written,
    # so the endpoint answers 500 and the CLI exits 1 (the mod then retries or logs the loss).
    common.record_or_raise(common.run_with_session_project, project, module.record_decision, entry)


def _record_read(state: dict) -> None:
    import json

    state["entry"] = json.load(sys.stdin)
    record_read(state["entry"], os.environ)


def _record_failure(state: dict) -> None:
    import json

    state["entry"] = json.load(sys.stdin)
    record_failure(state["entry"])


#: What a decision or via name may look like in `hook-failures.jsonl`; anything else is `other`.
_FAILURE_NAME = re.compile(r"^[a-z0-9_]{1,40}$")


def _failure_name(value: object) -> str:
    return value if isinstance(value, str) and _FAILURE_NAME.fullmatch(value) else "other"


def _append_failure(name: str, error: str, entry: object = None, *, with_via: bool = True) -> None:
    """Appends one line to `hook-failures.jsonl` under the lock; raises what the write raises.

    A file past `FAILURE_LOG_MAX_BYTES` takes no more lines (not an error). With the `record-read`
    entry, also its `decision` and `via` (short names, checked against `_FAILURE_NAME`).
    """
    import json
    from datetime import UTC, datetime

    from .read_switch import log_dir
    from .resources.hooks import hook_common

    target = log_dir() / FAILURE_LOG
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists() and target.stat().st_size > FAILURE_LOG_MAX_BYTES:
        return
    line = {"ts": datetime.now(UTC).isoformat(), "hook": name, "error": error}
    if isinstance(entry, dict):
        line["decision"] = _failure_name(entry.get("decision"))
        if with_via:
            line["via"] = _failure_name(entry.get("via"))
    # Locked single-write append: several hooks can fail at once (telemetria-escritura-concurrente).
    hook_common.append_line(target, json.dumps(line))


def _log_failure(name: str, exc: BaseException, entry: object = None) -> None:
    """Best-effort: ni rutas ni mensajes, que pueden llevar contenido del usuario; solo el tipo.

    With the `record-read` entry, also its `decision` and `via` (short names, checked against
    `_FAILURE_NAME`), so the lost decision can be told apart.
    """
    try:
        _append_failure(name, type(exc).__name__, entry)
    except Exception:
        # un hook nunca lanza; perder la línea es el mal menor
        pass


#: The `error` of the line the mod asks for when a `record-read` line was lost (REQ-065).
MOD_RECORD_LOST = "ModRecordLost"


def record_failure(entry: object) -> None:
    """The `ModRecordLost` line for a decision the mod could not record (REQ-065).

    The mod no longer writes `hook-failures.jsonl` itself: it asks here (the CLI, or the daemon's
    `POST /api/hook/record-failure`), so the append is locked, capped and shaped like every other
    line (`ts`, `hook`, `error`, `decision`; never a path or content). Only the decision's name is
    taken from `entry`. Raises when the line cannot be written, so the mod tries the next road.
    """
    decision = entry.get("decision") if isinstance(entry, dict) else None
    _append_failure("record-read", MOD_RECORD_LOST, {"decision": decision}, with_via=False)


def main(argv: list[str]) -> int:
    """Despacha un hook. Devuelve 0 y no lanza (salvo `KeyboardInterrupt` del todo); 1 solo para
    un `classify` o `record-read` que falló (no son hooks de `hooks.json`)."""
    name = argv[0] if argv else ""
    if name in COMMANDS:
        state: dict = {}
        try:
            _utf8_streams()
            if name == "classify":
                _classify(argv[1:])
            elif name == "record-failure":
                _record_failure(state)
            else:
                _record_read(state)
        except (Exception, SystemExit) as exc:
            _log_failure(name, exc, state.get("entry"))
            return 1
        return 0
    if name.startswith(CODEX_PREFIX):
        try:
            with _Contained() as kept:
                from . import codex_hooks
            if kept.error is not None:
                if _denied_by_failure(name, kept.error):
                    return 0
                raise kept.error

            if name in codex_hooks.NAMES:
                _utf8_streams()
                with _Contained() as kept:
                    codex_hooks.run(name, _load_hook_module)
                if kept.error is not None:
                    # `codex_reads` has already answered for the ordinary ones.
                    odd = not isinstance(kept.error, (Exception, SystemExit))
                    if odd and _denied_by_failure(name, kept.error):
                        return 0
                    raise kept.error
        except (Exception, SystemExit) as exc:  # incluye SystemExit(2): nunca bloquear
            _log_failure(name, exc)
        return 0
    if name == POLICY_GATE:
        with _Contained() as kept:
            _utf8_streams()
            _policy_answered(_read_stdin(), "claude-settings")
        if kept.error is not None:  # whatever it is: this hook fails closed
            _denied_by_failure(name, kept.error)
        return 0
    entry = HOOKS.get(name)
    if entry is None:
        return 0
    script, gated = entry
    try:
        args: list[str] = []
        if gated:
            import io

            from . import read_switch

            _utf8_streams()
            raw = _read_stdin()
            with _Contained() as kept:
                if _policy_answered(raw, "claude-plugin"):
                    return 0
            if kept.error is not None:
                if _denied_by_failure(name, kept.error):
                    return 0
                raise kept.error
            # The script reads the same input again.
            sys.stdin = io.TextIOWrapper(io.BytesIO(raw.encode("utf-8")), encoding="utf-8")

            if not read_switch.enabled(environ=os.environ):
                return 0
            # El script mira `--enabled` o la variable; la capa ya está decidida aquí.
            args = [read_switch.ENABLED_FLAG]
        _utf8_streams()
        _run_script(hooks_dir() / script, args)
    except (Exception, SystemExit) as exc:  # incluye SystemExit(2): nunca bloquear
        _log_failure(name, exc)
    return 0
