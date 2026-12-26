#!/usr/bin/env python3
"""Banco de la medición de control: cuánto delega una instalación LIMPIA y por defecto (REQ-009).

Compara cuatro brazos sobre 15 tareas, cada una en un proyecto ajeno al repo con un fichero grande y
un hecho plantado. El prompt nunca menciona delegar. **El perfil de la persona no se redirige nunca**
(`HOME`, `USERPROFILE`, `APPDATA`, `LOCALAPPDATA`, `CLAUDE_CONFIG_DIR`): cada corrida usa la sesión
ya iniciada con `--setting-sources project` y `--strict-mcp-config`, así que no carga la memoria, los
hooks ni los plugins del usuario, y monta en su carpeta lo que instalaría
`local-delegate install --clients claude`:

- `control`: nada de local-delegate (sin MCP, sin plugin, sin skill, sin bloque de `CLAUDE.md`).
- `default`: el plugin (hooks y mod, `--plugin-dir`, opciones por `--settings`, `pinned_tools` con
  sus 4 tools), la skill y el bloque gestionado en `.claude/` del proyecto, y la entrada MCP stdio
  (`--mcp-config`); el bloqueo de lectura queda como lo deja la instalación (no se activa).
- `no_pinned`: como `default`, con `pinned_tools: []` en las opciones del plugin.
  Desde el resultado de 2026-12-26 las tools fijas vienen vacías: con esa versión los dos brazos son
  iguales y el banco se niega a gastar; para repetir la comparación, `--install-command` de la 0.58.2.
- `no_memory`: como `default`, sin el bloque de `CLAUDE.md` (lo que hace `install --no-memory`).

Las piezas las genera el paquete instalado con `uv tool` (`_bench_pieces.py`) y se cotejan con
`local-delegate install --clients claude --dry-run`. Lo que una sesión enseñe y no sea de su brazo
(MCP, plugin, skill, agente, memoria, hook) aborta el banco.

El MCP del banco necesita la clave del backend y este script no la ve: con `--mcp-command` (la orden
completa, o un array JSON) los brazos con local-delegate usan ese MCP stdio en lugar de la entrada
instalada; sin esa opción se hereda el entorno.

Antes y después de cada fase se comparan, en el `~/.claude.json` y el `~/.claude/settings.json`
reales, las partes que escribe una instalación (servidores MCP, también los de cada proyecto, hooks y
plugins): si alguna cambia, sale con 1. Lo demás de esos ficheros lo reescribe cualquier sesión abierta.

    python scripts/control_measurement.py --bench D:\\ld-control --dry-run
    python scripts/control_measurement.py --bench D:\\ld-control --check
    python scripts/control_measurement.py --bench D:\\ld-control [--tasks 1] [--resume]
    python scripts/control_measurement.py --report-only D:\\ld-control\\results.jsonl

`--check` no gasta cuota: lanza cada brazo con un modelo que no existe y mira qué cargó la sesión.
`--bench` va fuera del repo y sin ningún `CLAUDE.md` ni `.claude` en sus carpetas superiores.
"""

from __future__ import annotations

import argparse
import json
import random
import shutil
import sys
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
#: A model that does not exist: the session loads everything, then the API refuses it at no cost.
CHECK_MODEL = "claude-bench-check"
#: Permissions of `claude -p`, the same for every arm: a user would accept these prompts.
ALLOWED_TOOLS = "Read,Glob,Grep,mcp__local-delegate"
DOCUMENT_BYTES = 48 * 1024
BenchError = bench.BenchError


def log_dir(root: Path, arm: str) -> Path:
    return root / "logs" / arm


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


def make_task(root: Path, task: dict, seed: int) -> tuple[Path, Path, str]:
    """A fresh project for one run: (folder, big file, planted value). Same text in every arm."""
    folder = bench.run_folder(root)
    rng = random.Random(f"{seed}-{task['id']}")
    text, _connector, value = adoption.plant(
        filler(f"{seed}-{task['id']}", task["style"]), task["style"], rng
    )
    file = folder / ("service.log" if task["style"] == "log" else "notes.md")
    file.write_text(text, encoding="utf-8")
    return folder, file, value


# --- One run -------------------------------------------------------------------------------------


def claude_run(
    root: Path,
    arm: str,
    folder: Path,
    prompt: str,
    args: argparse.Namespace,
    pieces: bench.Pieces,
    *,
    model: str = "",
    max_turns: int = 12,
) -> bench.Run:
    """One `claude -p` of `arm` in `folder`, with what an install of that arm mounts."""
    bench.mount(pieces, folder, arm)
    log_dir(root, arm).mkdir(parents=True, exist_ok=True)
    config = root / "config" / arm
    env = {"LOCAL_DELEGATE_LOG_DIR": str(log_dir(root, arm))}
    return bench.run(
        prompt,
        folder,
        bench.arm_settings(pieces, arm, config / "settings.json"),
        model=model or args.model,
        max_turns=max_turns,
        env=bench.bench_env(log_dir(root, arm)),
        mcp_config=bench.arm_mcp_config(pieces, arm, config / "mcp.json", args.mcp_command, env),
        plugin_dir=None if arm == "control" else pieces.plugin_dir,
        allowed_tools=ALLOWED_TOOLS,
    )


def state_problems(
    pieces: bench.Pieces, arm: str, folder: Path, run: bench.Run, events: list[dict]
) -> list[str]:
    """What the session lacks of its arm: MCP, plugin, skill, memory block and pinned tools."""
    tool_names = run.init.get("tools") or []
    has_local = any(str(t).startswith(bench.LOCAL_PREFIX) for t in tool_names)
    plugins = [str(p.get("source")) for p in run.init.get("plugins") or [] if isinstance(p, dict)]
    wanted = arm != "control"
    problems = []
    if has_local != wanted:
        problems.append("mcp")
    if (bench.INLINE_PLUGIN_ID in plugins) != wanted:
        problems.append("plugin")
    if (bench.SKILL_NAME in (run.init.get("skills") or [])) != wanted:
        problems.append("skill")
    if bool(bench.instruction_files(events)) != (arm in ("default", "no_pinned")):
        problems.append("claude_md")
    pinned = sorted(n.removeprefix("local_") for n in pieces.default_pinned)
    expected = pinned if arm in ("default", "no_memory") else []
    loaded = sorted(n.removeprefix("local_") for n in bench.loaded_local_tools(events))
    if loaded != expected:
        problems.append("pinned_tools")
    return problems


def session_events(folder: Path, run: bench.Run) -> list[dict]:
    return bench.read_transcript(folder, run.session_id)


def checked(
    pieces: bench.Pieces, arm: str, folder: Path, run: bench.Run, events: list[dict]
) -> list[str]:
    """`state_problems` of a run; a session with anything foreign to its arm stops the bench."""
    foreign = bench.leaks(pieces, arm, folder, run, events)
    if foreign:
        raise BenchError(f"el brazo {arm} cargó algo que no es suyo: {', '.join(foreign)}")
    return state_problems(pieces, arm, folder, run, events)


def usage_rows(root: Path, arm: str) -> list[dict]:
    rows = []
    for path in sorted(log_dir(root, arm).glob("usage*.jsonl")):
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


def one_run(
    root: Path, arm: str, task: dict, args: argparse.Namespace, pieces: bench.Pieces
) -> dict:
    """The row of a run: only ids, arm, task and metrics. Retries while it is not valid."""
    spent = 0.0
    reason = ""
    for attempt in range(RETRIES + 1):
        folder, file, value = make_task(root, task, args.seed)
        before = len(usage_rows(root, arm))
        run = claude_run(root, arm, folder, adoption.question(file, task["style"]), args, pieces)
        spent += run.cost_usd
        if run.error or not run.session_id:
            reason = "run_error"
            continue
        try:
            events = session_events(folder, run)
            seen = bench.analyze(bench.without_mod_summaries(events), file)
            problems = checked(pieces, arm, folder, run, events)
        except (bench.UnknownFormat, ValueError):
            reason = "format"
            continue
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


#: What still differs from a person's install; it goes in every report.
DIFFERENCES = (
    "el bloque de CLAUDE.md va en `.claude/CLAUDE.md` del proyecto, no en el del usuario",
    "la skill va en `.claude/skills/` del proyecto, no en la del usuario",
    (
        "el plugin se carga con `--plugin-dir` (id `local-delegate@inline`) y sus opciones por "
        "`--settings`, sin marketplace"
    ),
    (
        "el MCP entra con `--mcp-config`; con `--mcp-command` es esa orden y no la entrada instalada "
        "(`uvx --from local-delegate-mcp`)"
    ),
    (
        "el mod no llega al daemon de la máquina (sin token): clasifica con un proceso, como en una "
        "instalación sin daemon"
    ),
    (
        "`claude -p` no interactivo: no se ejercen la banda de estado ni las órdenes del mod, y los "
        "permisos van por `--allowedTools`"
    ),
    "se leen de la carpeta de datos de la persona el idioma y el interruptor de delegación",
    (
        "las transcripciones quedan en `~/.claude/projects` de la persona (carpetas `…-work-…`); "
        "la marca del mod se borra al terminar cada corrida"
    ),
    "la sesión es la de la persona: el motor le da al modelo el correo de la cuenta en todos los brazos",
)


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
        "differences_from_a_real_install": list(DIFFERENCES),
        "arms": arms,
        "default_vs_control": savings,
        "pinned_tools": compare(rows, "no_pinned"),
        "claude_md_block": compare(rows, "no_memory"),
    }


# --- Phases --------------------------------------------------------------------------------------


def check_arms(root: Path, args: argparse.Namespace, pieces: bench.Pieces) -> None:
    """One refused call per arm (no quota): what the session loads is exactly its arm."""
    failed = []
    for arm in ARMS:
        folder = bench.run_folder(root)
        run = claude_run(root, arm, folder, "Reply OK.", args, pieces, model=CHECK_MODEL)
        if not run.session_id or CHECK_MODEL not in run.result:
            failed.append(f"{arm}: la llamada no llegó a la API ({run.error or 'sin sesión'})")
            continue
        try:
            problems = checked(pieces, arm, folder, run, session_events(folder, run))
        except (bench.UnknownFormat, ValueError) as exc:
            failed.append(f"{arm}: transcript ilegible ({exc})")
            continue
        if problems:
            failed.append(f"{arm}: la sesión no corresponde al brazo ({', '.join(problems)})")
            continue
        print(f"{arm}: ok")
    if failed:
        raise BenchError("; ".join(failed))


def execute(args: argparse.Namespace) -> int:
    root = args.bench
    results = root / "results.jsonl"
    chosen = {t["id"] for t in tasks()[: args.tasks]}
    pending = [
        (arm, task)
        for arm, task in pending_runs(results, args.seed, resume=args.resume)
        if task["id"] in chosen
    ]
    estimate = adoption.estimate(len(pending), args.cost_per_run)
    spends = not (args.dry_run or args.check)
    if spends and results.is_file() and not args.resume:
        raise BenchError("ya hay results.jsonl en el banco: usa --resume o un --bench nuevo")
    if spends and not bench.confirm(len(pending), args.cost_per_run, yes=args.yes):
        print("Cancelado.")
        return 1
    with bench.guard("prepare"):
        pieces = bench.prepare(root, python=args.tool_python, install_command=args.install_command)
    print(f"piezas de local-delegate {pieces.version} ({pieces.language})", file=sys.stderr)
    if spends and not pieces.default_pinned:
        raise BenchError(
            "esa versión no fija ninguna tool: `default` y `no_pinned` son el mismo brazo"
        )
    if args.dry_run:
        print(json.dumps({"arms": len(ARMS), "tasks": len(chosen), **estimate}, indent=2))
        return 0
    with bench.guard("check"):
        check_arms(root, args, pieces)
    if args.check:
        return 0
    with bench.guard("run"):
        for arm, task in pending:
            row = one_run(root, arm, task, args, pieces)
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


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    parser.add_argument("--bench", type=Path, help="carpeta persistente del banco, fuera del repo")
    parser.add_argument("--mcp-command", help="orden completa (o array JSON) del MCP stdio")
    parser.add_argument("--install-command", help="orden de local-delegate (la de `uv tool`)")
    parser.add_argument("--tool-python", type=Path, help="intérprete del entorno de `uv tool`")
    parser.add_argument("--model", default="opus")
    parser.add_argument("--seed", type=int, default=20261224)
    parser.add_argument("--cost-per-run", type=float, default=0.21)
    parser.add_argument("--dry-run", action="store_true", help="monta las piezas y estima el coste")
    parser.add_argument("--tasks", type=int, default=TASK_COUNT, help="solo las N primeras tareas")
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--yes", action="store_true", help="no preguntar antes de gastar cuota")
    parser.add_argument(
        "--check", action="store_true", help="comprueba qué carga cada brazo, sin gastar cuota"
    )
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
    above = bench.contaminating_ancestors(args.bench)
    if above:
        parser.error(f"--bench tiene memoria o ajustes de Claude por encima: {above[0]}")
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
