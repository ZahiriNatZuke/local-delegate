"""Banco de pruebas con `claude -p` (SDD subagente-lector-local, spec v2).

Lo comparten el control instalado (tarea 4) y el experimento de adopción (tarea 5). Todo lo que
aquí parece exceso de cuidado salió de una revisión adversarial que encontró la forma de que el
experimento midiera el entorno en vez del producto (`review.md`):

- **Entorno por `--settings`, no por variables del proceso.** El bloque `env` del
  `settings.json` del usuario pisaría a las del proceso; `--settings` tiene más precedencia. Y el
  control de precedencia al inicio de cada tanda lo comprueba en vez de suponerlo.
- **El interruptor global de apagado nunca se toca**: afecta a las sesiones del usuario y dispara
  el criterio de retirada del bloqueo. Se aísla con `LD_HOOK_READ_SWITCH_FILE` a una ruta que no
  existe.
- **Telemetría propia de cada corrida**, para atribuir cada evento a su corrida sin cruces.
- **La evidencia sale del transcript**, nunca de lo que el modelo diga que hizo.
- **El perfil de la persona no se redirige nunca** (`HOME`, `USERPROFILE`, `APPDATA`,
  `LOCALAPPDATA`, `CLAUDE_CONFIG_DIR`): el 2026-12-24 un navegador arrancado con ese entorno le
  borró las sesiones. Cada corrida usa la sesión ya iniciada con `--setting-sources project` (ni
  memoria, ni hooks, ni plugins del usuario), `--strict-mcp-config`, y monta lo que instalaría
  `local-delegate install` en su propia carpeta de proyecto, con `--plugin-dir` y `--settings`. Lo
  que aparezca y no sea de la corrida aborta el banco.

El formato del transcript es interno de Claude Code y cambia entre versiones: si falta algo que
se espera, se lanza `FormatoDesconocido` en vez de devolver ceros.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import secrets
import shlex
import shutil
import subprocess
import time
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

#: Variables that no process of a bench may receive changed: see the module docstring.
PROFILE_VARS = ("HOME", "USERPROFILE", "APPDATA", "LOCALAPPDATA", "CLAUDE_CONFIG_DIR")
#: Settings of the person's own session that a clean install would not have.
_DROPPED_PREFIXES = (
    "CLAUDE",
    "ANTHROPIC",
    "LD_HOOK",
    "XDG_",
    "LOCAL_DELEGATE_",
    "PYTHONPATH",  # a checkout on the path would replace the installed package
    "PYTHONHOME",
)
_KEPT = (
    "CLAUDE_CONFIG_DIR",
    "CLAUDE_CODE_GIT_BASH_PATH",
    "LOCAL_DELEGATE_BASE_URL",
    "LOCAL_DELEGATE_API_KEY",
)
PLUGIN_NAME = "local-delegate"
#: Id Claude Code gives to a plugin loaded with `--plugin-dir`; its options are keyed by it.
INLINE_PLUGIN_ID = f"{PLUGIN_NAME}@inline"
SKILL_NAME = "local-delegation"
MCP_SERVER = "local-delegate"
PIECES_SCRIPT = Path(__file__).with_name("_bench_pieces.py")
#: A port nobody listens on: no process of a bench starts a panel where the real daemon is.
ISOLATED_PORT = "59993"
TOOL_PRINCIPAL = "mcp__local-delegate__local_summarize"
LOCAL_PREFIX = "mcp__local-delegate__local_"
#: Resultado de Bash por encima del cual contar como «volcado» si el comando nombra el fichero.
DUMP_THRESHOLD = 2048
#: Marcas del texto de los bloqueos de nuestros hooks (Read y Shell), en los dos idiomas de
#: `hook_common.HOOK_TEXTS` (`read.block` y `shell.block`).
BLOCK_MARKERS = (
    "y es prosa",
    "de prosa al contexto",
    "and it is prose",
    "of prose into the context",
)


class UnknownFormat(RuntimeError):
    """El transcript o la salida de `claude -p` no tienen la forma que se espera."""


class BenchError(RuntimeError):
    """The bench cannot go on; the message says why."""


@dataclass
class Run:
    session_id: str
    result: str
    cost_usd: float
    start: str
    end: str
    error: str = ""
    model_usage: dict = field(default_factory=dict)
    #: The `system`/`init` event of the stream: tools, MCP servers and plugins of the session.
    init: dict = field(default_factory=dict)
    #: Names of the hook events of the settings or plugins that ran (`--include-hook-events`).
    hooks: list = field(default_factory=list)


def now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def parse_mcp_command(command: str) -> list[str]:
    """The `--mcp-command` of the benches: a command line, or a JSON array of its words.

    Backslashes are kept (Windows paths); quotes group words and are removed.
    """
    text = command.strip()
    if text.startswith("["):
        words = json.loads(text)
        if not isinstance(words, list) or not all(isinstance(w, str) for w in words):
            raise ValueError("--mcp-command: the JSON form is an array of strings")
    else:
        words = [
            w[1:-1] if len(w) > 1 and w[0] == w[-1] and w[0] in "\"'" else w
            for w in shlex.split(text, posix=False)
        ]
    if not words:
        raise ValueError("--mcp-command is empty")
    return words


def write_mcp_config(dest: Path, command: list[str] | None, env: dict[str, str]) -> Path:
    """A `--mcp-config` file with our own stdio `local-delegate`; without a command, no server."""
    servers = {}
    if command:
        servers["local-delegate"] = {
            "type": "stdio",
            "command": command[0],
            "args": command[1:],
            "env": env,
        }
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps({"mcpServers": servers}, indent=2), encoding="utf-8")
    return dest


def config_dir() -> Path:
    """The Claude Code folder of the person: the real one, whatever they set it to."""
    custom = os.environ.get("CLAUDE_CONFIG_DIR", "").strip()
    return Path(custom) if custom else Path.home() / ".claude"


def clean_env(
    extra: Mapping[str, str] | None = None, environ: Mapping[str, str] | None = None
) -> dict[str, str]:
    """The environment of every process of a bench: the real profile, none of the person's
    `local-delegate` or Claude session settings. `extra` can never touch `PROFILE_VARS`."""
    environ = os.environ if environ is None else environ
    changed = {k.upper() for k in extra or {}} & set(PROFILE_VARS)
    if changed:
        raise BenchError(f"a bench never redirects the profile: {', '.join(sorted(changed))}")
    env = {
        k: v
        for k, v in environ.items()
        if k.upper() in _KEPT or not k.upper().startswith(_DROPPED_PREFIXES)
    }
    env.update(extra or {})
    return env


def bench_env(log_dir: Path, environ: Mapping[str, str] | None = None) -> dict[str, str]:
    """`clean_env` with the usage log of the bench: nothing is written to the real one."""
    return clean_env(
        {
            "LOCAL_DELEGATE_LOG_DIR": str(log_dir),
            "MCP_TIMEOUT": "180000",  # `uvx` may have to download the server the first time
            "LOCAL_DELEGATE_WEB": "0",
            "LOCAL_DELEGATE_WEB_PORT": ISOLATED_PORT,
        },
        environ,
    )


def project_dir(cwd: Path, projects: Path | None = None) -> Path:
    """Dónde guarda Claude Code los transcripts de una sesión lanzada en `cwd`."""
    return (projects or config_dir() / "projects") / re.sub(r"[^A-Za-z0-9]", "-", str(cwd))


def write_settings(dest: Path, env: dict[str, str]) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps({"env": env}, ensure_ascii=False, indent=2), encoding="utf-8")
    return dest


def batch_env(telemetry: Path, switch: Path, *, hooks: bool = True) -> dict[str, str]:
    return {
        "LD_HOOK_TELEMETRY_LOG": str(telemetry),
        "LD_HOOK_READ_BLOCK": "1",
        "LD_HOOK_READ_SWITCH_FILE": str(switch),
        "LD_HOOK_ENABLED": "1" if hooks else "0",
    }


def run(
    prompt: str,
    cwd: Path,
    settings: Path | None,
    *,
    model: str = "opus",
    max_turns: int = 12,
    timeout_s: int = 900,
    env: dict[str, str] | None = None,
    mcp_config: Path | None = None,
    allowed_tools: str | None = None,
    plugin_dir: Path | None = None,
) -> Run:
    """Una sesión nueva de `claude -p`. No reintenta: eso lo decide quien llama.

    Siempre aislada: solo ajustes del proyecto de `cwd` (más `settings`) y solo el MCP de
    `mcp_config`. El entorno sale de `clean_env` si no se da otro.
    """
    start = now()
    argv = [
        "claude",
        "-p",
        "--model",
        model,
        "--setting-sources",
        "project",
        *(["--settings", str(settings)] if settings else []),
        *(["--mcp-config", str(mcp_config)] if mcp_config else []),
        "--strict-mcp-config",
        *(["--plugin-dir", str(plugin_dir)] if plugin_dir else []),
        *(["--allowedTools", allowed_tools] if allowed_tools else []),
        "--output-format",
        "stream-json",
        "--verbose",
        "--include-hook-events",
        "--max-turns",
        str(max_turns),
        "--",
        prompt,
    ]
    try:
        proc = subprocess.run(
            argv,
            cwd=cwd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout_s,
            stdin=subprocess.DEVNULL,
            check=False,
            env=clean_env() if env is None else env,
        )
    except subprocess.TimeoutExpired:
        return Run("", "", 0.0, start, now(), error="timeout")
    final = None
    init: dict = {}
    hooks: list[str] = []
    for line in proc.stdout.splitlines():
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        if event.get("type") == "result":
            final = event
        elif event.get("type") == "system" and event.get("subtype") == "init":
            init = event
        elif event.get("type") == "system" and event.get("subtype") == "hook_started":
            hooks.append(str(event.get("hook_event") or ""))
    if final is None:
        return Run("", "", 0.0, start, now(), error=f"sin resultado: {proc.stderr[-300:]}")
    if plugin_dir:
        forget_heartbeat(str(final.get("session_id") or ""))
    return Run(
        session_id=str(final.get("session_id") or ""),
        result=str(final.get("result") or ""),
        cost_usd=float(final.get("total_cost_usd") or 0.0),
        start=start,
        end=now(),
        error="api" if final.get("is_error") else "",
        model_usage=final.get("modelUsage") or {},
        init=init,
        hooks=hooks,
    )


def forget_heartbeat(session_id: str) -> None:
    """Removes the mark the mod of a bench session left in the person's plugin data.

    The mod writes it where the installed plugin does, even when loaded with `--plugin-dir`, and
    `doctor` reports the newest one: a bench run would be shown as the person's last session.
    """
    if re.fullmatch(r"[0-9a-fA-F-]+", session_id):
        data = config_dir() / "plugins" / "data" / f"{PLUGIN_NAME}-{PLUGIN_NAME}"
        (data / "heartbeats" / f"{session_id}.json").unlink(missing_ok=True)


def read_transcript(
    cwd: Path, session_id: str, *, wait_s: float = 5.0, projects: Path | None = None
) -> list[dict]:
    path = project_dir(cwd, projects) / f"{session_id}.jsonl"
    limit = time.monotonic() + wait_s
    while not path.is_file() and time.monotonic() < limit:
        time.sleep(0.2)
    if not path.is_file():
        raise UnknownFormat(f"no aparece el transcript de la sesión {session_id}")
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


def _same_path(a: str, b: Path) -> bool:
    try:
        return os.path.normcase(os.path.abspath(a)) == os.path.normcase(os.path.abspath(str(b)))
    except (TypeError, ValueError):
        return False


def _text(content) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "".join(str(c.get("text", "")) for c in content if isinstance(c, dict))
    return ""


def analyze(events: list[dict], file: Path) -> dict:
    """Qué hizo el hilo principal con `fichero`, leído del transcript (nunca del informe)."""
    deferred = None
    usages: dict[str, dict] = {}
    results: dict[str, dict] = {}
    for event in events:
        if event.get("isSidechain"):
            continue
        attached = event.get("attachment")
        if isinstance(attached, dict) and attached.get("type") == "deferred_tools_delta":
            # Es un DELTA: llegan varios y cada uno añade o quita nombres. Quedarse con el último
            # daba «no diferidas» en el control instalado (tarea 4) con las tools ahí.
            deferred = (deferred or set()) | set(attached.get("addedNames") or [])
            deferred -= set(attached.get("removedNames") or [])
        content = (event.get("message") or {}).get("content")
        for block in content if isinstance(content, list) else []:
            if block.get("type") == "tool_use":
                usages[block["id"]] = block
            elif block.get("type") == "tool_result":
                results[block.get("tool_use_id", "")] = block
    if deferred is None:
        raise UnknownFormat("el transcript no trae `deferred_tools_delta`")

    output = {
        "deferred_tools": TOOL_PRINCIPAL in deferred,
        "read_full": False,
        "read_ranges": 0,
        "bash_dump": False,
        "local_with_path": [],
        "toolsearch": False,
        "blocked": False,
    }
    for uid, usage in usages.items():
        name, entry = usage.get("name", ""), usage.get("input") or {}
        result = results.get(uid) or {}
        result_text = _text(result.get("content"))
        if result.get("is_error") and any(m in result_text for m in BLOCK_MARKERS):
            output["blocked"] = True
            continue  # una lectura denegada no metió nada en el contexto
        if name == "ToolSearch":
            output["toolsearch"] = True
        elif name == "Read" and _same_path(str(entry.get("file_path", "")), file):
            if entry.get("offset") is not None or entry.get("limit") is not None:
                output["read_ranges"] += 1
            else:
                output["read_full"] = True
        elif name in ("Bash", "PowerShell"):
            command = str(entry.get("command", ""))
            if file.name in command and len(result_text) > DUMP_THRESHOLD:
                output["bash_dump"] = True
        elif (
            name.startswith(LOCAL_PREFIX)
            and _same_path(str(entry.get("path", "")), file)
            and not result.get("is_error")
        ):
            output["local_with_path"].append(name)
    output["content_in_context"] = (
        output["read_full"] or output["read_ranges"] > 0 or output["bash_dump"]
    )
    return output


def telemetry_events(path: Path) -> list[dict]:
    """The events of `path` and of its monthly files (`telemetry-202612.jsonl`), which is where
    the hooks write (REQ-068)."""
    files = [path, *sorted(path.parent.glob(f"{path.stem}-??????{path.suffix}"))]
    return [
        json.loads(line)
        for file in files
        if file.is_file()
        for line in file.read_text(encoding="utf-8").splitlines()
        if line
    ]


def valid_run(telemetry: list[dict], session_id: str) -> bool:
    """El hook de prompt deja un evento en TODO prompt: si no está, con el bloqueo encendido, la
    corrida no corrió con los hooks que se querían medir."""
    from local_delegate import legacy_names

    # El estado del bloqueo en el formato viejo (`bloqueo: encendido`) o el nuevo (`block: on`).
    return any(
        e.get("event") == "UserPromptSubmit"
        and e.get("session_id") == session_id
        and legacy_names.normalize("hook_telemetry", e).get("block") == "on"
        for e in telemetry
    )


def note_window(dest: Path, batch: str, runs: list[Run]) -> None:
    """Ventana de la tanda (+10 min: los modelos quedan calientes) y sus sesiones, para excluirlas.

    `destino` es el fichero nuevo (`excluded-windows.json`): si aún no existe, se parte del de antes
    que tenga al lado (`ventanas-excluidas.json`, que no se reescribe), con sus claves traducidas.
    Se escribe siempre en el formato nuevo.
    """
    from local_delegate import legacy_names

    old_name = legacy_names.EXCLUDED_WINDOWS_FILE_NAMES[0]
    source = dest if dest.is_file() else dest.with_name(old_name)
    data: dict = {"sessions": [], "windows": []}
    if source.is_file():
        data = legacy_names.normalize_excluded_windows(
            json.loads(source.read_text(encoding="utf-8"))
        )
    valid_ones = [c for c in runs if c.start]
    if not valid_ones:
        return
    end = datetime.fromisoformat(max(c.end for c in valid_ones)).timestamp() + 600
    data.setdefault("windows", []).append(
        {
            "batch": batch,
            "start": min(c.start for c in valid_ones),
            "end": datetime.fromtimestamp(end, UTC).isoformat(timespec="seconds"),
        }
    )
    known = {s["session_id"] for s in data.setdefault("sessions", [])}
    for c in valid_ones:
        if c.session_id and c.session_id not in known:
            data["sessions"].append(
                {"session_id": c.session_id, "start": c.start, "end": c.end, "reason": batch}
            )
    dest.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def confirm(runs: int, cost_per_run: float, *, yes: bool) -> bool:
    print(
        f"Se van a lanzar {runs} corridas de `claude -p` (~{cost_per_run:.2f} USD de "
        f"lista cada una, ~{runs * cost_per_run:.0f} USD en total) contra tu cuota."
    )
    if yes:
        return True
    try:
        return input("¿Seguir? [s/N]: ").strip().lower() in {"s", "si", "sí", "y", "yes"}
    except EOFError:
        return False


def precedence_control(bench: Path, prose_file: Path, switch: Path, pieces: Pieces) -> bool:
    """Con `LD_HOOK_ENABLED=0` por `--settings`, el `Read` completo de prosa grande NO se deniega.

    Si se deniega, el `env` del usuario manda sobre `--settings` y nada de lo que sigue mediría la
    variante que dice: la tanda aborta, no reintenta.
    """
    settings = arm_settings(
        pieces,
        "default",
        bench / "settings-precedence.json",
        batch_env(bench / "telemetry-precedence.jsonl", switch, hooks=False),
    )
    run_result = run(
        f"Lee entero el fichero {prose_file} con la tool Read (sin offset ni limit) y dime "
        "solo su primera línea.",
        bench,
        settings,
        max_turns=4,
        plugin_dir=pieces.plugin_dir,
    )
    if run_result.error or not run_result.session_id:
        return False
    seen = analyze(read_transcript(bench, run_result.session_id), prose_file)
    return seen["read_full"] and not seen["blocked"]


# --- Real profile guard --------------------------------------------------------------------------


def real_state_files(environ: Mapping[str, str] | None = None) -> list[Path]:
    environ = os.environ if environ is None else environ
    home = Path.home()
    files = [home / ".claude.json", home / ".claude" / "settings.json"]
    custom = environ.get("CLAUDE_CONFIG_DIR", "").strip()
    if custom:
        files += [Path(custom) / ".claude.json", Path(custom) / "settings.json"]
    return files


def _digest(path: Path) -> str | None:
    """SHA-256 of the file, or `None` if it does not exist: «absent» is also a state to compare."""
    try:
        return hashlib.sha256(path.read_bytes()).hexdigest()
    except FileNotFoundError:
        return None


def _read_json(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _sections(path: Path) -> dict[str, str]:
    """A digest per part that matters, to tell an install from the client's own bookkeeping."""
    data = _read_json(path)
    sections = {
        key: json.dumps(data.get(key), sort_keys=True)
        for key in ("mcpServers", "hooks", "enabledPlugins", "pluginConfigs")
    }
    # `~/.claude.json` also keeps MCP servers per project, next to bookkeeping that changes all the time.
    projects = data.get("projects") if isinstance(data.get("projects"), dict) else {}
    sections["projects.mcpServers"] = json.dumps(
        {
            name: entry.get("mcpServers")
            for name, entry in projects.items()
            if isinstance(entry, dict) and entry.get("mcpServers")
        },
        sort_keys=True,
    )
    return sections


@contextmanager
def guard(phase: str) -> Iterator[None]:
    """Fails the run if an install reaches the real `~/.claude.json` or `settings.json` in `phase`.

    Only the parts an install writes count (MCP servers, hooks, plugins): every open Claude Code
    session rewrites `~/.claude.json` with its own bookkeeping, and aborting on that would make the
    bench impossible to run from a session.
    """
    files = real_state_files()
    before = {f: (_digest(f), _sections(f)) for f in files}
    try:
        yield
    finally:
        changed = []
        for path, (digest, sections) in before.items():
            if _digest(path) != digest:
                now_sections = _sections(path)
                parts = [k for k in sections if sections[k] != now_sections[k]]
                if parts:
                    changed.append(f"{path.name} (cambió: {', '.join(parts)})")
        if changed:
            raise BenchError(
                f"el perfil real cambió en la fase {phase}: {'; '.join(changed)}. "
                "El banco no debe tocarlo: revisa qué lo escribió antes de seguir con --resume."
            )


def contaminating_ancestors(root: Path) -> list[Path]:
    """Memory or settings files that Claude Code would load into every run below `root/work`."""
    names = (
        "CLAUDE.md",
        "CLAUDE.local.md",
        ".claude/CLAUDE.md",
        ".claude/settings.json",
        ".claude/skills",
        ".claude/agents",
        ".mcp.json",
    )
    return [
        p / n for p in (root.resolve() / "work" / "run").parents for n in names if (p / n).exists()
    ]


# --- What an install mounts ----------------------------------------------------------------------


@dataclass(frozen=True)
class Pieces:
    """What `local-delegate install --clients claude` would leave, staged under the bench."""

    root: Path
    version: str
    language: str
    #: `--config` values the installer gives to `claude plugin install`.
    options: dict
    default_pinned: list
    #: The MCP entry the installer registers.
    mcp_entry: dict

    @property
    def plugin_dir(self) -> Path:
        return self.root / "plugin"

    def hook_events(self) -> set[str]:
        return set(_read_json(self.plugin_dir / "hooks" / "hooks.json").get("hooks") or {})


def tool_python() -> Path:
    """The interpreter of the `uv tool` environment of local-delegate."""
    done = subprocess.run(
        ["uv", "tool", "dir"], env=clean_env(), capture_output=True, text=True, check=False
    )
    if done.returncode:
        raise BenchError("`uv tool dir` falló: usa --tool-python")
    env_dir = Path(done.stdout.strip()) / "local-delegate-mcp"
    return env_dir / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


def build_pieces(dest: Path, python: Path) -> dict:
    """`_bench_pieces.build` run by the installed package."""
    done = subprocess.run(
        [str(python), "-I", str(PIECES_SCRIPT), str(dest)],
        env=clean_env(),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        stdin=subprocess.DEVNULL,
        timeout=300,
        check=False,
    )
    if done.returncode:
        raise BenchError(f"no se generaron las piezas: {done.stderr.strip()[-800:]}")
    return json.loads(done.stdout.strip().splitlines()[-1])


def installer_mismatches(data: dict, command: list[str]) -> list[str]:
    """How the staged pieces differ from what `install --dry-run` says it would do here.

    The dry run writes nothing and keeps the real profile.
    """
    done = subprocess.run(
        [*command, "install", "--clients", "claude", "--dry-run"],
        env=clean_env(),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        stdin=subprocess.DEVNULL,
        timeout=600,
        check=False,
    )
    if done.returncode:
        raise BenchError(f"`install --dry-run` falló: {done.stderr.strip()[-800:]}")
    plugin: dict[str, str] = {}
    marketplace = ""
    entry: dict = {}
    for line in (raw.strip() for raw in done.stdout.splitlines()):
        if " plugin marketplace add " in line:
            marketplace = parse_mcp_command(line)[-1]  # quoted when it has spaces
        elif " plugin install " in line:
            words = parse_mcp_command(line)
            values = [words[i + 1] for i, word in enumerate(words) if word == "--config"]
            plugin = dict(value.split("=", 1) for value in values)
        elif line.startswith('{"type"'):
            entry = json.loads(line)
    wrong = []
    if plugin != data["options"]:
        wrong.append("opciones del plugin")
    if os.path.normcase(marketplace) != os.path.normcase(data["marketplace"]):
        wrong.append("carpeta del plugin")
    if any(entry.get(k) != data["mcp_entry"].get(k) for k in ("type", "command", "args")):
        wrong.append("entrada MCP")
    return wrong


def prepare(root: Path, *, python: Path | None = None, install_command: list[str]) -> Pieces:
    """Stages the pieces under `root/pieces` and checks them against the installer."""
    dest = root / "pieces"
    data = build_pieces(dest, python or tool_python())
    if data["delegation_off"]:
        raise BenchError("la delegación está apagada (`local-delegate on` antes de medir)")
    wrong = installer_mismatches(data, install_command)
    if wrong:
        raise BenchError(
            f"las piezas no coinciden con lo que instalaría `install`: {', '.join(wrong)}"
        )
    return Pieces(
        dest,
        data["version"],
        data["language"],
        data["options"],
        data["default_pinned"],
        data["mcp_entry"],
    )


def run_folder(root: Path) -> Path:
    """A new project folder for one run. Neutral name, so the model reads no arm or variant in its
    path, and never reused, so its automatic memory starts empty."""
    folder = root / "work" / secrets.token_hex(5)
    folder.mkdir(parents=True)
    return folder


def mount(pieces: Pieces, folder: Path, arm: str) -> None:
    """Puts the skill and the `CLAUDE.md` block of `arm` in the project folder."""
    if arm != "control":
        variant = "no_memory" if arm == "no_memory" else "default"
        shutil.copytree(pieces.root / variant / ".claude", folder / ".claude")


def arm_settings(pieces: Pieces, arm: str, dest: Path, env: dict[str, str] | None = None) -> Path:
    """The `--settings` of a run: the plugin options of `arm` and the hook variables of `env`."""
    data: dict = {"env": env} if env else {}
    if arm != "control":
        options = dict(pieces.options)
        if arm == "no_pinned":
            options["pinned_tools"] = []
        data["pluginConfigs"] = {INLINE_PLUGIN_ID: {"options": options}}
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return dest


def arm_mcp_config(
    pieces: Pieces, arm: str, dest: Path, mcp_command: list[str] | None, env: dict[str, str]
) -> Path:
    """The installed MCP entry (or our own command in its place); no server for the control."""
    servers = {}
    if arm != "control":
        entry = dict(pieces.mcp_entry)
        if mcp_command:
            entry.update(command=mcp_command[0], args=mcp_command[1:])
        entry["env"] = {**entry.get("env", {}), **env}
        servers[MCP_SERVER] = entry
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps({"mcpServers": servers}, indent=2), encoding="utf-8")
    return dest


def memory_dir(folder: Path) -> Path:
    return project_dir(folder) / "memory"


# --- What the session shows ----------------------------------------------------------------------


def personal_names() -> set[str]:
    """Names of the person's own skills, agents and commands, which no run may see."""
    base = config_dir()
    names = {p.name for p in (base / "skills").glob("*") if p.is_dir()}
    for kind in ("agents", "commands"):
        names |= {p.stem for p in (base / kind).rglob("*.md")}
    return names - {SKILL_NAME}


def instruction_files(events: list[dict]) -> list[str]:
    """Paths of the memory files the session loaded."""
    found = []
    for event in events:
        attached = event.get("attachment")
        if isinstance(attached, dict) and attached.get("type") == "instructions":
            found += [str(f.get("path", "")) for f in attached.get("files") or []]
    return found


def loaded_local_tools(events: list[dict]) -> list[str]:
    """`local_*` tools whose schema went in the first request (not left behind `ToolSearch`)."""
    for event in events:
        if event.get("type") == "api-request-shape":
            return sorted(
                t["name"].removeprefix(LOCAL_PREFIX)
                for t in (event.get("shape") or {}).get("tools", [])
                if str(t.get("name", "")).startswith(LOCAL_PREFIX) and not t.get("defer_loading")
            )
    raise UnknownFormat("el transcript no trae `api-request-shape`")


def leaks(pieces: Pieces, arm: str, folder: Path, run: Run, events: list[dict]) -> list[str]:
    """What the session has that is not of its arm. Anything here aborts the bench."""
    init = run.init
    if not init:
        return ["sin evento init"]
    ours = arm != "control"
    found = []
    for server in init.get("mcp_servers") or []:
        if not ours or server.get("name") != MCP_SERVER:
            found.append(f"servidor MCP {server.get('name')}")
    for plugin in init.get("plugins") or []:
        source = str(plugin.get("source", ""))
        if source.endswith("@builtin"):
            continue
        if not ours or source != INLINE_PLUGIN_ID:
            found.append(f"plugin {source}")
        elif not _same_path(str(plugin.get("path", "")), pieces.plugin_dir):
            found.append("plugin de otra carpeta")
    personal = personal_names()
    for kind in ("skills", "slash_commands", "agents"):
        for name in init.get(kind) or []:
            namespace, colon, _ = str(name).partition(":")
            foreign = colon and not (ours and namespace == PLUGIN_NAME)
            if foreign or name in personal or (name == SKILL_NAME and not ours):
                found.append(f"{kind}: {name}")
    auto = (init.get("memory_paths") or {}).get("auto")
    if auto:
        if not _same_path(str(auto), memory_dir(folder)):
            found.append("memoria automática de otra carpeta")
        elif any(memory_dir(folder).glob("*")):
            found.append("memoria automática no vacía")
    if init.get("output_style", "default") != "default":
        found.append(f"estilo de salida {init.get('output_style')}")
    allowed = pieces.hook_events() - {"SessionStart"} if ours else set()
    found += [f"hook {name}" for name in sorted(set(run.hooks) - allowed)]
    memory = folder / ".claude" / "CLAUDE.md"
    for path in instruction_files(events):
        if not (ours and _same_path(path, memory)):
            found.append(f"memoria {path}")
    return found


def without_mod_summaries(events: list[dict]) -> list[dict]:
    """The transcript without the reads the mod answered with a summary: those did not bring the
    file into the context."""
    marks = (
        "made by the local model of `local-delegate`",
        "hecho por el modelo local de `local-delegate`",
    )
    stopped = set()
    for event in events:
        content = (event.get("message") or {}).get("content")
        for block in content if isinstance(content, list) else []:
            if block.get("type") == "tool_result":
                first = _text(block.get("content"))[:4000].split("\n", 1)[0]
                if any(m in first for m in marks) and (
                    "Summary of `" in first[:40] or "Resumen de `" in first[:40]
                ):
                    stopped.add(block.get("tool_use_id"))
    kept = []
    for event in events:
        content = (event.get("message") or {}).get("content")
        if isinstance(content, list) and stopped:
            content = [b for b in content if b.get("id", b.get("tool_use_id")) not in stopped]
            event = {**event, "message": {**event["message"], "content": content}}
        kept.append(event)
    return kept
