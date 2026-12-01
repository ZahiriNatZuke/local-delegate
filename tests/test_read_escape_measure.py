"""`scripts/measure_read_escapes.py` (REQ-024): qué lecturas grandes escapan al bloqueo.

Cada escenario arma un `LOG_DIR` y un `~/.claude/projects` de mentira en `tmp_path`: la suite nunca
lee los reales.
"""

from __future__ import annotations

import importlib.util
import json
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).parents[1]
NOW = datetime(2026, 11, 20, 12, 0, tzinfo=UTC)


def _load():
    spec = importlib.util.spec_from_file_location(
        "measure_read_escapes", ROOT / "scripts" / "measure_read_escapes.py"
    )
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules["measure_read_escapes"] = module
    spec.loader.exec_module(module)
    return module


escapes = _load()


class _Session:
    def __init__(self, tmp_path: Path) -> None:
        self.tmp = tmp_path
        self.projects = tmp_path / "projects"
        self.logs = tmp_path / "logs"
        self.logs.mkdir()
        (self.projects / "p").mkdir(parents=True)
        self.docs = tmp_path / "docs"
        self.docs.mkdir()
        self.lines: list[str] = []
        self.count = 0

    def file(self, name: str, kb: int) -> Path:
        path = self.docs / name
        path.write_text("x" * kb * 1024, encoding="utf-8")
        return path

    def call(self, tool: str, tool_input: dict, *, blocked: bool = False) -> None:
        self.count += 1
        ts = (NOW - timedelta(minutes=self.count)).isoformat()
        uid = f"u{self.count}"
        use = {"type": "tool_use", "id": uid, "name": tool, "input": tool_input}
        self.lines.append(
            json.dumps({"timestamp": ts, "cwd": str(self.docs), "message": {"content": [use]}})
        )
        text = "PreToolUse hook error: bloqueado" if blocked else "contenido"
        result = {"type": "tool_result", "tool_use_id": uid, "content": text, "is_error": blocked}
        self.lines.append(json.dumps({"timestamp": ts, "message": {"content": [result]}}))

    def shell(self, command: str, **kw) -> None:
        self.call("Bash", {"command": command}, **kw)

    def measure(self, threshold: float = 0.05) -> dict:
        (self.projects / "p" / "s.jsonl").write_text("\n".join(self.lines) + "\n", encoding="utf-8")
        return escapes.measure(
            self.projects, self.logs, NOW - timedelta(days=30), NOW + timedelta(days=1), threshold
        )


def _row(report: dict, via: str) -> dict:
    return next(r for r in report["by_via"] if r["via"] == via)


def test_a_via_above_five_percent_is_a_gap_and_only_if_it_dumps_the_whole_file(tmp_path):
    s = _Session(tmp_path)
    big = s.file("big.md", 40)
    for _ in range(10):
        s.shell(f"cat {big} | head -n 50000")  # escape: trae el fichero entero por una tubería
    for _ in range(8):
        s.shell(f"sed -n 1,20p {big}")  # dirigida: lo que pide el mensaje de bloqueo
    s.call("Read", {"file_path": str(big)})  # entero: lo bloquea el hook
    report = s.measure()
    pipe = _row(report, "shell_cat_pipe")
    assert pipe["kind"] == "escape" and pipe["gap"] is True
    assert _row(report, "shell_sed")["kind"] == "range"
    assert _row(report, "shell_sed")["gap"] is False, "una lectura dirigida no es un hueco"
    assert report["gaps"] == ["shell_cat_pipe"]
    assert report["large_reads"] == 19


def test_a_small_escape_stays_below_the_threshold(tmp_path):
    s = _Session(tmp_path)
    big = s.file("big.md", 40)
    s.shell(f"cat {big} | head -n 50000")
    for _ in range(39):
        s.shell(f"sed -n 1,20p {big}")
    report = s.measure()
    row = _row(report, "shell_cat_pipe")
    assert row["share_of_large_reads"] == 0.025
    assert report["gaps"] == []
    assert report["escape_share"] == 0.025


def test_small_files_and_blocked_reads_do_not_count_as_escapes(tmp_path):
    s = _Session(tmp_path)
    big = s.file("big.md", 40)
    small = s.file("small.md", 1)
    for _ in range(5):
        s.shell(f"cat {small} | head -n 100")  # fichero pequeño: no es una lectura grande
    s.shell(f"cat {big} | head -n 100", blocked=True)  # lo frenó un hook: no llegó al contexto
    s.shell(f"cat {big}")
    report = s.measure()
    assert report["large_reads"] == 2
    pipe = _row(report, "shell_cat_pipe")
    assert (pipe["large_reads"], pipe["reached_context"], pipe["blocked"]) == (1, 0, 1)
    assert report["gaps"] == []


def test_the_report_has_no_paths_or_commands(tmp_path):
    s = _Session(tmp_path)
    big = s.file("private-report.md", 40)
    s.shell(f"cat {big} | head")
    text = json.dumps(s.measure())
    assert "private-report" not in text and str(tmp_path) not in text
    assert "head" not in text.replace("shell_head", "")


def test_an_empty_log_gives_no_reads_and_no_crash(tmp_path):
    report = _Session(tmp_path).measure()
    assert report["large_reads"] == 0 and report["gaps"] == [] and report["escape_share"] == 0.0
