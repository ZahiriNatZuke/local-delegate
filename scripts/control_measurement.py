"""Banco de la medición de control: delegar con una instalación LIMPIA, sin las instrucciones del dev.

La medición de control compara lo que gasta una sesión de Claude Code con `local-delegate`
instalado por defecto frente a otra sin él, en proyectos ajenos y sin los CLAUDE.md del
desarrollador, que ya empujan a delegar (REQ-045). Este banco prepara todo eso y deja la
comparación lista; las dos rondas reales gastan cuota y las lanza Yohan.

- Un HOME simulado y un `CLAUDE_CONFIG_DIR` limpio dentro de un directorio temporal.
- `install` con valores por defecto sobre ese HOME, siempre con `--no-client-cli` (un `Options`
  con HOME simulado y `use_cli=True` borró una vez la entrada MCP real de `~/.claude.json`).
- Las tareas, en proyectos temporales ajenos al repo.
- Comparación de `~/.claude.json` (el real) antes y después: si cambia, sale con 1.

    uv run python scripts/control_measurement.py --dry-run [--tasks 3] [--json]

`--dry-run` no lanza `claude` (no gasta cuota) y la instalación va siempre con `--dry-run`: solo
comprueba que el banco se monta y que el `~/.claude.json` real queda igual. Sin `--dry-run` hace lo
mismo y además imprime las órdenes de cada ronda; no las ejecuta: eso es la medición, y es de Yohan.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GROUPS = ("control", "treated")
#: The tasks of a round: short, neutral, and about files of a project that is not this repo.
TASKS = (
    "Summarize README.md in five lines.",
    "List the public functions of src/app.py with one line each.",
    "Explain what tests/test_app.py checks.",
)


def _real_state_file() -> Path:
    return Path.home() / ".claude.json"


def _digest(path: Path) -> str | None:
    """SHA-256 of the file, or `None` if it does not exist: «absent» is also a state to compare."""
    try:
        return hashlib.sha256(path.read_bytes()).hexdigest()
    except OSError:
        return None


def _default_python() -> str:
    venv = ROOT / ".venv"
    for candidate in (venv / "Scripts" / "python.exe", venv / "bin" / "python"):
        if candidate.exists():
            return str(candidate)
    return sys.executable


def _sandbox_env(home: Path) -> dict[str, str]:
    env = dict(os.environ)
    env.update(
        {
            "HOME": str(home),
            "USERPROFILE": str(home),
            "CLAUDE_CONFIG_DIR": str(home / ".claude"),
            "LOCAL_DELEGATE_LOG_DIR": str(home / "ld-logs"),
        }
    )
    return env


def _make_projects(base: Path, tasks: int) -> list[Path]:
    """One foreign project per task: a small app with NO local-delegate instructions."""
    projects = []
    for index in range(tasks):
        project = base / f"project-{index + 1}"
        (project / "src").mkdir(parents=True)
        (project / "tests").mkdir()
        (project / "README.md").write_text("# Demo app\n\nA neutral project.\n", encoding="utf-8")
        (project / "src" / "app.py").write_text("def run():\n    return 1\n", encoding="utf-8")
        (project / "tests" / "test_app.py").write_text(
            "from src.app import run\n\n\ndef test_run():\n    assert run() == 1\n",
            encoding="utf-8",
        )
        projects.append(project)
    return projects


def _install_command(python: str, home: Path) -> list[str]:
    return [
        python,
        "-m",
        "local_delegate",
        "install",
        "--home",
        str(home),
        "--no-client-cli",
        "--dry-run",
    ]


def _round_command(task: str, group: str) -> list[str]:
    command = ["claude", "-p", task, "--output-format", "json"]
    if group == "control":
        # Control group: no MCP servers at all, so nothing of local-delegate is offered.
        command += ["--strict-mcp-config"]
    return command


def build(tasks: int, *, dry_run: bool, python: str | None = None) -> dict:
    """Assembles the bench in a temporary directory and returns its description (no secrets)."""
    python = python or _default_python()
    real = _real_state_file()
    before = _digest(real)
    with tempfile.TemporaryDirectory(prefix="ld-control-") as raw:
        base = Path(raw)
        home = base / "home"
        (home / ".claude").mkdir(parents=True)
        projects = _make_projects(base / "projects", tasks)
        install = subprocess.run(
            _install_command(python, home),
            env=_sandbox_env(home),
            capture_output=True,
            text=True,
            timeout=300,
            check=False,
        )
        rounds = [
            {"group": group, "task": TASKS[i % len(TASKS)], "cwd": f"project-{i + 1}"}
            for group in GROUPS
            for i in range(len(projects))
        ]
        commands = [_round_command(r["task"], r["group"]) for r in rounds]
    after = _digest(real)
    return {
        "dry_run": dry_run,
        "install_returncode": install.returncode,
        "projects": len(projects),
        "rounds": rounds,
        "commands": [] if dry_run else commands,
        "claude_launched": False,
        "real_state_unchanged": before == after,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--dry-run", action="store_true", help="no lanza claude ni gasta cuota")
    parser.add_argument("--tasks", type=int, default=3, help="proyectos/tareas por ronda")
    parser.add_argument("--python", default=None, help="intérprete con local_delegate importable")
    parser.add_argument("--json", action="store_true", help="salida en JSON")
    args = parser.parse_args(argv)
    if not 1 <= args.tasks <= 20:
        parser.error("--tasks debe estar entre 1 y 20")
    report = build(args.tasks, dry_run=args.dry_run, python=args.python)
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(
            f"Banco listo: {report['projects']} proyectos, {len(report['rounds'])} rondas. "
            f"Instalación en seco: código {report['install_returncode']}. "
            f"~/.claude.json real sin cambios: {report['real_state_unchanged']}."
        )
    if not report["real_state_unchanged"] or report["install_returncode"] != 0:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
