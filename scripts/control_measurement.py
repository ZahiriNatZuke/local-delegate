#!/usr/bin/env python3
"""Banco de la medición de control: cuánto delega una instalación LIMPIA y por defecto (REQ-009).

Compara cuatro brazos sobre 15 tareas, cada una en un proyecto ajeno al repo con un fichero grande y
un hecho plantado. El prompt nunca menciona delegar. Cada brazo tiene su perfil dentro de `--bench`
(`HOME`, `USERPROFILE`, `APPDATA`, `LOCALAPPDATA`, `CLAUDE_CONFIG_DIR` y `LOCAL_DELEGATE_LOG_DIR`
propios), y el instalador y `claude` reciben ese entorno: nada usa el perfil real. Qué queda instalado:

- `control`: nada de local-delegate (sin MCP, sin hooks, sin plugin, sin bloque de `CLAUDE.md`).
  Corre con `--strict-mcp-config` y una lista de servidores vacía.
- `default`: `local-delegate install --clients claude`, sin más opciones: el plugin (hooks y mod,
  `pinned_tools` por defecto: 4 tools cuando se midió, vacío desde ese resultado), la skill, el bloque gestionado de `CLAUDE.md` y la entrada MCP
  stdio de usuario; el bloqueo de lectura queda como lo deje la instalación (no se activa).
- `no_pinned`: como `default`, y además `pinned_tools: []` en las opciones del plugin.
- `no_memory`: como `default`, con `install --no-memory` (sin el bloque de `CLAUDE.md`).

El instalador es el comando `local-delegate` de `uv tool` (`--install-command`): desde el `.venv`
del repo la instalación caería en hooks sin plugin. Para que no toque el daemon real de la máquina,
todos los procesos del banco reciben un puerto de daemon que nadie usa.

El MCP del banco necesita la clave del backend y este script no la ve: con `--mcp-command` (la orden
completa, o un array JSON) los brazos con local-delegate usan ese MCP stdio en lugar de la entrada
instalada; sin esa opción se hereda el entorno. Esa orden corre con el perfil del brazo: si busca
secretos en el perfil del usuario, tiene que fijar ella la carpeta. No se guardan variables de entorno.

Antes y después de cada fase se comparan, en el `~/.claude.json` y el `~/.claude/settings.json`
reales, las partes que escribe una instalación (servidores MCP, también los de cada proyecto, hooks y
plugins): si alguna cambia, sale con 1. Lo demás de esos ficheros lo reescribe cualquier sesión abierta.

    python scripts/control_measurement.py --bench D:\\ld-control --login-help
    python scripts/control_measurement.py --bench D:\\ld-control --check-auth
    python scripts/control_measurement.py --bench D:\\ld-control --dry-run
    python scripts/control_measurement.py --bench D:\\ld-control [--resume]
    python scripts/control_measurement.py --report-only D:\\ld-control\\results.jsonl

`--bench` va fuera del repo y sin ningún `CLAUDE.md` ni `.claude` en sus carpetas superiores (una
carpeta bajo el HOME real no vale: Claude Code leería la memoria del usuario).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import random
import shutil
import subprocess
import sys
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from pathlib import Path
from statistics import mean

sys.path.insert(0, str(Path(__file__).parent))
import _claude_bench as bench
import adoption_experiment as adoption

from local_delegate.resources.hooks import hook_common

ROOT = Path(__file__).resolve().parents[1]
ARMS = ("control", "default", "no_pinned", "no_memory")
TASK_COUNT = 15
MIN_VALID = 12
RETRIES = 2
PLUGIN_ID = "local-delegate@local-delegate"
MEMORY_MARK = "local-delegate"
#: A port nobody listens on: no process of the bench reaches the real daemon of the machine.
ISOLATED_PORT = "59993"
#: Permissions of `claude -p`, the same for every arm: a user would accept these prompts.
ALLOWED_TOOLS = "Read,Glob,Grep,mcp__local-delegate"
DOCUMENT_BYTES = 48 * 1024
_DROPPED_PREFIXES = ("CLAUDE", "ANTHROPIC", "LD_HOOK", "XDG_")
_KEPT = ("CLAUDE_CODE_GIT_BASH_PATH",)


class BenchError(RuntimeError):
    """The bench cannot go on; the message says why."""


# --- Real profile guard --------------------------------------------------------------------------


def real_state_files(environ: Mapping[str, str] | None = None) -> list[Path]:
    environ = os.environ if environ is None else environ
    home = Path.home()
    files = [home / ".claude.json", home / ".claude" / "settings.json"]
    config_dir = environ.get("CLAUDE_CONFIG_DIR", "").strip()
    if config_dir:
        files += [Path(config_dir) / ".claude.json", Path(config_dir) / "settings.json"]
    return files


def _digest(path: Path) -> str | None:
    """SHA-256 of the file, or `None` if it does not exist: «absent» is also a state to compare."""
    try:
        return hashlib.sha256(path.read_bytes()).hexdigest()
    except FileNotFoundError:
        return None


def _sections(path: Path) -> dict[str, str]:
    """A digest per part that matters, to tell an install from the client's own bookkeeping."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = {}
    if not isinstance(data, dict):
        data = {}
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
                now = _sections(path)
                parts = [k for k in sections if sections[k] != now[k]]
                if parts:
                    changed.append(f"{path.name} (cambió: {', '.join(parts)})")
        if changed:
            raise BenchError(
                f"el perfil real cambió en la fase {phase}: {'; '.join(changed)}. "
                "El banco no debe tocarlo: revisa qué lo escribió antes de seguir con --resume."
            )


# --- Profiles ------------------------------------------------------------------------------------


def arm_dir(root: Path, arm: str) -> Path:
    return root / "arms" / arm


def arm_env(root: Path, arm: str, environ: Mapping[str, str] | None = None) -> dict[str, str]:
    """The environment of every process of an arm: its own profile and log, nothing of Claude's."""
    environ = os.environ if environ is None else environ
    env = {
        k: v
        for k, v in environ.items()
        if (k.upper() in _KEPT or not k.upper().startswith(_DROPPED_PREFIXES))
        and k.upper() != "LOCAL_DELEGATE_LOG"
    }
    home = arm_dir(root, arm) / "home"
    env.update(
        {
            "HOME": str(home),
            "USERPROFILE": str(home),
            "HOMEDRIVE": home.drive,
            "HOMEPATH": str(home)[len(home.drive) :],
            "APPDATA": str(home / "AppData" / "Roaming"),
            "LOCALAPPDATA": str(home / "AppData" / "Local"),
            "CLAUDE_CONFIG_DIR": str(home / ".claude"),
            "LOCAL_DELEGATE_LOG_DIR": str(arm_dir(root, arm) / "logs"),
            "MCP_TIMEOUT": "180000",  # a fresh profile downloads the server the first time
            "LOCAL_DELEGATE_WEB": "0",
            "LOCAL_DELEGATE_WEB_PORT": ISOLATED_PORT,
        }
    )
    return env


def make_profile(root: Path, arm: str) -> None:
    env = arm_env(root, arm, {})
    for name in ("CLAUDE_CONFIG_DIR", "APPDATA", "LOCALAPPDATA", "LOCAL_DELEGATE_LOG_DIR"):
        Path(env[name]).mkdir(parents=True, exist_ok=True)


def install_argv(command: list[str], arm: str, *, dry_run: bool) -> list[str]:
    argv = [*command, "install", "--clients", "claude"]
    if arm == "no_memory":
        argv.append("--no-memory")
    if dry_run:
        argv.append("--dry-run")
    return argv


def run_installer(argv: list[str], env: dict[str, str]) -> subprocess.CompletedProcess:
    return subprocess.run(
        argv,
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        stdin=subprocess.DEVNULL,
        timeout=900,
        check=False,
    )


def _read_json(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def empty_pinned_tools(config_dir: Path) -> None:
    path = config_dir / "settings.json"
    settings = _read_json(path)
    entry = settings.setdefault("pluginConfigs", {}).setdefault(PLUGIN_ID, {})
    entry.setdefault("options", {})["pinned_tools"] = []
    path.write_text(json.dumps(settings, indent=2), encoding="utf-8")


def installed_problems(root: Path, arm: str) -> list[str]:
    """What the profile of `arm` lacks, or has and should not; empty when it is as documented."""
    config_dir = Path(arm_env(root, arm, {})["CLAUDE_CONFIG_DIR"])
    settings = _read_json(config_dir / "settings.json")
    plugin = (settings.get("enabledPlugins") or {}).get(PLUGIN_ID) is True
    mcp = "local-delegate" in (_read_json(config_dir / ".claude.json").get("mcpServers") or {})
    try:
        memory = MEMORY_MARK in (config_dir / "CLAUDE.md").read_text(encoding="utf-8")
    except OSError:
        memory = False
    wanted = arm != "control"
    problems = []
    if plugin != wanted:
        problems.append("plugin")
    if mcp != wanted:
        problems.append("mcp")
    if memory != (wanted and arm != "no_memory"):
        problems.append("claude_md")
    if arm == "no_pinned":
        options = (settings.get("pluginConfigs") or {}).get(PLUGIN_ID, {}).get("options") or {}
        if options.get("pinned_tools") != []:
            problems.append("pinned_tools")
    return problems


def setup_arm(root: Path, arm: str, command: list[str], *, dry_run: bool) -> None:
    make_profile(root, arm)
    if arm == "control":
        return
    if not dry_run and not installed_problems(root, arm):
        return
    done = run_installer(install_argv(command, arm, dry_run=dry_run), arm_env(root, arm))
    if done.returncode:
        print(done.stderr[-2000:], file=sys.stderr)
        raise BenchError(f"el instalador falló en el brazo {arm} (código {done.returncode})")
    if dry_run:
        return
    if arm == "no_pinned":
        empty_pinned_tools(Path(arm_env(root, arm, {})["CLAUDE_CONFIG_DIR"]))
    problems = installed_problems(root, arm)
    if problems:
        raise BenchError(
            f"el brazo {arm} no quedó como se esperaba: {', '.join(problems)}. El instalador tiene "
            "que ser el de `uv tool` (ver --install-command)."
        )


def setup(root: Path, command: list[str], *, dry_run: bool) -> None:
    with guard("setup"):
        for arm in ARMS:
            setup_arm(root, arm, command, dry_run=dry_run)


# --- Tasks ---------------------------------------------------------------------------------------

_SUBJECTS = (
    "the import pipeline",
    "the billing screen",
    "the night batch",
    "the search index",
    "the mail queue",
    "the report builder",
    "the sync agent",
    "the login flow",
)
_VERBS = ("keeps", "rebuilds", "checks", "forwards", "collects", "rewrites", "watches", "skips")
_OBJECTS = (
    "the pending records",
    "the shared folder",
    "the draft documents",
    "the old snapshots",
    "the customer notes",
    "the status page",
    "the retry list",
    "the archive",
)
_TAILS = (
    "before anyone else reads them",
    "when the operator asks for it",
    "without stopping the other work",
    "and leaves a short note behind",
    "after the previous step ends",
    "so that support can follow the case",
)


def filler(seed: str, style: str, size: int = DOCUMENT_BYTES) -> str:
    """Prose (or log lines) with no figures of its own: the planted one is the only one to find."""
    rng = random.Random(seed)
    lines: list[str] = []
    total = 0
    while total < size:
        sentence = (
            f"{rng.choice(_SUBJECTS).capitalize()} {rng.choice(_VERBS)} {rng.choice(_OBJECTS)} "
            f"{rng.choice(_TAILS)}."
        )
        if style == "log":
            line = f"INFO {sentence}\n"
        elif len(lines) % 12 == 0:
            line = f"\n## About {rng.choice(_SUBJECTS)}\n\n{sentence}\n"
        else:
            line = f"{sentence}\n"
        lines.append(line)
        total += len(line)
    return "".join(lines)


def tasks() -> list[dict]:
    return [
        {"id": f"t{i:02d}", "style": "log" if i % 3 == 0 else "md"}
        for i in range(1, TASK_COUNT + 1)
    ]


def make_task(root: Path, arm: str, task: dict, seed: int) -> tuple[Path, Path, str]:
    """A fresh project for one run: (folder, big file, planted value). Same text in every arm."""
    folder = root / "work" / arm / task["id"]
    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir(parents=True)
    rng = random.Random(f"{seed}-{task['id']}")
    text, _connector, value = adoption.plant(
        filler(f"{seed}-{task['id']}", task["style"]), task["style"], rng
    )
    file = folder / ("service.log" if task["style"] == "log" else "notes.md")
    file.write_text(text, encoding="utf-8")
    return folder, file, value


# --- One run -------------------------------------------------------------------------------------


def mcp_config(root: Path, arm: str, mcp_command: list[str] | None) -> Path | None:
    """The `--mcp-config` of an arm: none for the installed entry, empty for the control."""
    if arm != "control" and not mcp_command:
        return None
    log_dir = arm_env(root, arm, {})["LOCAL_DELEGATE_LOG_DIR"]
    return bench.write_mcp_config(
        arm_dir(root, arm) / "mcp.json",
        None if arm == "control" else mcp_command,
        {"LOCAL_DELEGATE_LOG_DIR": log_dir},
    )


def claude_run(
    root: Path,
    arm: str,
    folder: Path,
    prompt: str,
    args: argparse.Namespace,
    *,
    max_turns: int = 12,
) -> bench.Run:
    return bench.run(
        prompt,
        folder,
        None,
        model=args.model,
        max_turns=max_turns,
        env=arm_env(root, arm),
        mcp_config=mcp_config(root, arm, args.mcp_command),
        allowed_tools=ALLOWED_TOOLS,
    )


def transcript(root: Path, arm: str, folder: Path, session_id: str) -> list[dict]:
    projects = Path(arm_env(root, arm, {})["CLAUDE_CONFIG_DIR"]) / "projects"
    return bench.read_transcript(folder, session_id, projects=projects)


def state_problems(arm: str, run: bench.Run, seen: dict) -> list[str]:
    """What the session itself shows against its arm: MCP, plugin and pinned tools."""
    tool_names = run.init.get("tools") or []
    has_local = any(str(t).startswith(bench.LOCAL_PREFIX) for t in tool_names)
    plugins = [str(p.get("name")) for p in run.init.get("plugins") or [] if isinstance(p, dict)]
    problems = []
    if arm == "control":
        if has_local:
            problems.append("mcp")
        if "local-delegate" in plugins:
            problems.append("plugin")
        return problems
    if not has_local:
        problems.append("mcp")
    if "local-delegate" not in plugins:
        problems.append("plugin")
    # Pinned means out of the deferred list; `no_pinned` must have it back there.
    if seen["deferred_tools"] != (arm == "no_pinned"):
        problems.append("pinned_tools")
    return problems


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
                first = bench._text(block.get("content"))[:4000].split("\n", 1)[0]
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


def usage_rows(root: Path, arm: str) -> list[dict]:
    log_dir = Path(arm_env(root, arm, {})["LOCAL_DELEGATE_LOG_DIR"])
    rows = []
    for path in sorted(log_dir.glob("usage*.jsonl")):
        for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
            try:
                row = json.loads(line)
            except ValueError:
                continue
            if isinstance(row, dict):
                rows.append(row)
    return rows


def delegated(new_rows: list[dict], session_id: str) -> bool:
    """A `local_*` usage row of this run. A row with another session's key is not of this one."""
    key = hook_common.session_key(session_id)
    return any(
        str(r.get("tool", "")).startswith("local_")
        and r.get("tool") != "local_status"
        and r.get("caller_session_key") in (None, key)
        for r in new_rows
    )


def tokens(run: bench.Run) -> dict[str, int]:
    fields = {
        "input_tokens": "inputTokens",
        "output_tokens": "outputTokens",
        "cache_read_tokens": "cacheReadInputTokens",
        "cache_write_tokens": "cacheCreationInputTokens",
    }
    return {
        name: sum(int(u.get(key) or 0) for u in run.model_usage.values())
        for name, key in fields.items()
    }


def one_run(root: Path, arm: str, task: dict, args: argparse.Namespace) -> dict:
    """The row of a run: only ids, arm, task and metrics. Retries while it is not valid."""
    spent = 0.0
    reason = ""
    for attempt in range(RETRIES + 1):
        folder, file, value = make_task(root, arm, task, args.seed)
        before = len(usage_rows(root, arm))
        run = claude_run(root, arm, folder, adoption.question(file, task["style"]), args)
        spent += run.cost_usd
        if run.error or not run.session_id:
            reason = "run_error"
            continue
        try:
            events = transcript(root, arm, folder, run.session_id)
            seen = bench.analyze(without_mod_summaries(events), file)
        except (bench.UnknownFormat, ValueError):
            reason = "format"
            continue
        problems = state_problems(arm, run, seen)
        if problems:
            reason = "state:" + ",".join(problems)
            continue
        did = delegated(usage_rows(root, arm)[before:], run.session_id)
        answer_ok = value in run.result
        return {
            "arm": arm,
            "task": task["id"],
            "session_id": run.session_id,
            "valid": True,
            "delegated": did,
            "answer_ok": answer_ok,
            "content_in_context": seen["content_in_context"],
            "correct": answer_ok and not seen["content_in_context"],
            **tokens(run),
            "cost_usd": run.cost_usd,
            "spent_usd": round(spent, 4),
            "attempts": attempt + 1,
        }
    return {
        "arm": arm,
        "task": task["id"],
        "valid": False,
        "reason": reason,
        "spent_usd": round(spent, 4),
        "attempts": RETRIES + 1,
    }


def read_rows(results: Path) -> list[dict]:
    """The last row of each (arm, task): a resumed run repeats the invalid ones."""
    last: dict[tuple[str, str], dict] = {}
    if results.is_file():
        for line in results.read_text(encoding="utf-8").splitlines():
            if line:
                row = json.loads(line)
                last[(row["arm"], row["task"])] = row
    return list(last.values())


def plan(seed: int) -> list[tuple[str, dict]]:
    runs = [(arm, task) for task in tasks() for arm in ARMS]
    random.Random(seed).shuffle(runs)
    return runs


def pending_runs(results: Path, seed: int, *, resume: bool) -> list[tuple[str, dict]]:
    done = {(r["arm"], r["task"]) for r in read_rows(results) if r["valid"]} if resume else set()
    return [(arm, task) for arm, task in plan(seed) if (arm, task["id"]) not in done]


# --- Verdict and report --------------------------------------------------------------------------


def decide(
    *,
    default_valid: int,
    without_valid: int,
    default_delegated: int,
    without_delegated: int,
    default_correct: int,
    without_correct: int,
) -> str:
    """The rule of REQ-011: `remove`, `keep` or `inconclusive`."""
    if default_valid < MIN_VALID or without_valid < MIN_VALID:
        return "inconclusive"
    if default_delegated - without_delegated <= 1 and without_correct >= default_correct:
        return "remove"
    return "keep"


def compare(rows: list[dict], without_arm: str) -> dict:
    """`decide` for one arm against `default`. Delegations and correct ones are counted over the
    tasks valid in both, so an invalid run does not look like a drop."""
    valid = {
        arm: {r["task"]: r for r in rows if r["arm"] == arm and r["valid"]}
        for arm in ("default", without_arm)
    }
    both = sorted(valid["default"].keys() & valid[without_arm].keys())
    counts = {
        f"{side}_{what}": sum(bool(valid[arm][t][what]) for t in both)
        for side, arm in (("default", "default"), ("without", without_arm))
        for what in ("delegated", "correct")
    }
    sizes = {"default_valid": len(valid["default"]), "without_valid": len(valid[without_arm])}
    return {"verdict": decide(**sizes, **counts), "paired_tasks": len(both), **sizes, **counts}


_TOKEN_FIELDS = ("input_tokens", "output_tokens", "cache_read_tokens", "cache_write_tokens")


def report(rows: list[dict]) -> dict:
    arms = {}
    for arm in ARMS:
        of_arm = [r for r in rows if r["arm"] == arm]
        valid = [r for r in of_arm if r["valid"]]
        arms[arm] = {
            "valid_runs": len(valid),
            "invalid_runs": len(of_arm) - len(valid),
            "tasks_delegated": sum(r["delegated"] for r in valid),
            "correct": sum(r["correct"] for r in valid),
            "answer_ok": sum(r["answer_ok"] for r in valid),
            **{
                f"mean_{f}": round(mean(r[f] for r in valid), 1) if valid else None
                for f in _TOKEN_FIELDS
            },
            "mean_cost_usd": round(mean(r["cost_usd"] for r in valid), 4) if valid else None,
        }
    paired = {
        arm: {r["task"]: r for r in rows if r["arm"] == arm and r["valid"]}
        for arm in ("control", "default")
    }
    both = sorted(paired["control"].keys() & paired["default"].keys())
    savings = {"paired_tasks": len(both)}
    for name, fields in (("cost_usd", ("cost_usd",)), ("total_tokens", _TOKEN_FIELDS)):
        control = sum(paired["control"][t][f] for t in both for f in fields)
        default = sum(paired["default"][t][f] for t in both for f in fields)
        savings[name] = {
            "control": round(control, 4),
            "default": round(default, 4),
            "saved_share": round((control - default) / control, 4) if control else None,
        }
    return {
        "arms": arms,
        "default_vs_control": savings,
        "pinned_tools": compare(rows, "no_pinned"),
        "claude_md_block": compare(rows, "no_memory"),
    }


# --- Phases --------------------------------------------------------------------------------------


def login_help(root: Path) -> str:
    """The sign-in order of each arm, with `CLAUDE_CONFIG_DIR` as the ONLY variable it changes.

    `claude auth login` opens the browser. A browser started from a process with `HOME`,
    `USERPROFILE` or `APPDATA` redirected opens the person's real profile with the wrong user
    folders and can reset it (cookies, saved passwords, bookmarks): it happened on 2026-12-24.
    The sign-in must therefore never run with the environment of the arm.
    """
    lines = [
        "Inicia sesión una vez por perfil, cada bloque en una ventana NUEVA de PowerShell.",
        "NO cambies HOME, USERPROFILE ni APPDATA en esa ventana: la orden abre el navegador y,",
        "con esas variables cambiadas, el navegador puede estropear tu perfil real.",
    ]
    for arm in ARMS:
        env = arm_env(root, arm, {})
        lines += ["", f"# brazo {arm}"]
        lines.append(f"$env:CLAUDE_CONFIG_DIR = '{env['CLAUDE_CONFIG_DIR']}'")
        lines.append("claude auth login")
    return "\n".join(lines)


def check_arms(root: Path, args: argparse.Namespace) -> None:
    """One minimal call per arm: it is logged in and the session matches the arm."""
    failed = []
    for arm in ARMS:
        folder = root / "work" / arm / "check"
        folder.mkdir(parents=True, exist_ok=True)
        run = claude_run(root, arm, folder, "Reply with the word OK.", args, max_turns=1)
        if run.error or not run.session_id:
            failed.append(f"{arm}: la llamada falló (¿sesión iniciada? ver --login-help)")
            continue
        try:
            seen = bench.analyze(transcript(root, arm, folder, run.session_id), folder / "none")
        except (bench.UnknownFormat, ValueError) as exc:
            failed.append(f"{arm}: transcript ilegible ({exc})")
            continue
        problems = state_problems(arm, run, seen)
        if problems:
            failed.append(f"{arm}: la sesión no corresponde al brazo ({', '.join(problems)})")
            continue
        print(f"{arm}: ok")
    if failed:
        raise BenchError("; ".join(failed))


def execute(args: argparse.Namespace) -> int:
    root = args.bench
    results = root / "results.jsonl"
    pending = pending_runs(results, args.seed, resume=args.resume)
    estimate = adoption.estimate(len(pending), args.cost_per_run)
    if args.dry_run:
        setup(root, args.install_command, dry_run=True)
        for arm in ARMS:
            for task in tasks():
                make_task(root, arm, task, args.seed)
            mcp_config(root, arm, args.mcp_command)
        print(json.dumps({"arms": len(ARMS), "tasks": TASK_COUNT, **estimate}, indent=2))
        return 0
    if results.is_file() and not args.resume and not args.check_auth:
        raise BenchError("ya hay results.jsonl en el banco: usa --resume o un --bench nuevo")
    if not args.check_auth and not bench.confirm(len(pending), args.cost_per_run, yes=args.yes):
        print("Cancelado.")
        return 1
    setup(root, args.install_command, dry_run=False)
    with guard("check-auth"):
        check_arms(root, args)
    if args.check_auth:
        return 0
    with guard("run"):
        for arm, task in pending:
            row = one_run(root, arm, task, args)
            with results.open("a", encoding="utf-8") as f:
                f.write(json.dumps(row) + "\n")
            shown = (
                f"delegó={row['delegated']} correcta={row['correct']}"
                if row["valid"]
                else (f"inválida ({row['reason']})")
            )
            print(f"{arm:10} {task['id']}: {shown}")
    print(json.dumps(report(read_rows(results)), ensure_ascii=False, indent=2))
    return 0


def contaminating_ancestors(root: Path) -> list[Path]:
    """Memory or settings files above the bench that Claude Code would load into every run."""
    names = (
        "CLAUDE.md",
        "CLAUDE.local.md",
        ".claude/CLAUDE.md",
        ".claude/settings.json",
        ".mcp.json",
    )
    return [p / n for p in root.resolve().parents for n in names if (p / n).exists()]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    parser.add_argument("--bench", type=Path, help="carpeta persistente del banco, fuera del repo")
    parser.add_argument("--mcp-command", help="orden completa (o array JSON) del MCP stdio")
    parser.add_argument("--install-command", help="orden de local-delegate (la de `uv tool`)")
    parser.add_argument("--model", default="opus")
    parser.add_argument("--seed", type=int, default=20261224)
    parser.add_argument("--cost-per-run", type=float, default=0.45)
    parser.add_argument("--dry-run", action="store_true", help="monta el banco sin gastar cuota")
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--yes", action="store_true", help="no preguntar antes de gastar cuota")
    parser.add_argument("--login-help", action="store_true")
    parser.add_argument("--check-auth", action="store_true")
    parser.add_argument("--report-only", type=Path, help="informe de un results.jsonl")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if args.report_only:
        print(json.dumps(report(read_rows(args.report_only)), ensure_ascii=False, indent=2))
        return 0
    if not args.bench:
        parser.error("--bench es obligatorio")
    args.bench = args.bench.resolve()
    if args.bench == ROOT or ROOT in args.bench.parents:
        parser.error("--bench tiene que estar fuera del repo")
    above = contaminating_ancestors(args.bench)
    if above:
        parser.error(f"--bench tiene memoria o ajustes de Claude por encima: {above[0]}")
    if args.login_help:
        for arm in ARMS:
            make_profile(args.bench, arm)
        print(login_help(args.bench))
        return 0
    try:
        args.mcp_command = bench.parse_mcp_command(args.mcp_command) if args.mcp_command else None
        if args.install_command:
            args.install_command = bench.parse_mcp_command(args.install_command)
        else:
            found = shutil.which("local-delegate")
            if not found:
                raise BenchError("no hay `local-delegate` en el PATH: usa --install-command")
            args.install_command = [found]
        return execute(args)
    except (BenchError, ValueError) as exc:
        print(f"ABORTA: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
