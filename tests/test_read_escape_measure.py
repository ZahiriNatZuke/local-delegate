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

import pytest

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

    def prose(self, name: str, lines: int) -> Path:
        path = self.docs / name
        path.write_text("some prose on one line\n" * lines, encoding="utf-8")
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


_HEADER = (
    "Summary of `{path}` made by the local model of `local-delegate` (not the literal content)."
)
_HEADER_ES = "Resumen de `{path}` hecho por el modelo local de `local-delegate` (no es el contenido literal)."


def _summary_call(s: _Session, tool: str, tool_input: dict, content: str, extra=None) -> None:
    s.call(tool, tool_input)
    row = json.loads(s.lines[-1])
    row["message"]["content"][0]["content"] = content
    if extra is not None:
        row["toolUseResult"] = extra
    s.lines[-1] = json.dumps(row)


def test_a_read_the_mod_answered_with_a_summary_is_counted_apart(tmp_path):
    s = _Session(tmp_path)
    big = s.file("big.md", 40)
    summary = _HEADER.format(path=big) + "\n\nshort"
    # As Claude Code records it: numbered lines, and a result file that is the summary itself.
    file = {"filePath": str(big), "content": summary, "numLines": 3, "startLine": 1}
    _summary_call(
        s,
        "Read",
        {"file_path": str(big)},
        "1\t" + summary,
        {"type": "text", "file": {**file, "totalLines": 3}},
    )
    _summary_call(s, "Bash", {"command": f"cat {big}"}, _HEADER_ES.format(path=big) + "\n\nx")
    s.shell(f"cat {big}")
    report = s.measure()
    assert (report["large_reads"], report["stopped_by_mod"]) == (3, 2)
    assert _row(report, "shell_cat")["reached_context"] == 1
    assert _row(report, "read_whole")["reached_context"] == 0
    assert report["clients"]["claude_code"]["stopped_by_mod"] == 2


def test_a_file_that_only_quotes_the_header_is_not_a_mod_summary(tmp_path):
    s = _Session(tmp_path)
    big = s.file("big.md", 40)
    quoted = '1\t  "read.summary.header": "' + _HEADER + '"'
    _summary_call(s, "Bash", {"command": f"cat {big} | head"}, quoted)
    report = s.measure()
    assert report["stopped_by_mod"] == 0
    assert report["escapes"] == {"shell_cat_pipe": 1}


class _Codex:
    def __init__(self, tmp_path: Path, cwd: Path) -> None:
        self.home = tmp_path / "codex"
        (self.home / "sessions" / "2026").mkdir(parents=True)
        self.rows = [self._row("session_meta", {"cwd": str(cwd)})]
        self.count = 0

    def _row(self, kind: str, payload: dict) -> str:
        ts = (NOW - timedelta(minutes=5)).isoformat()
        return json.dumps({"timestamp": ts, "type": kind, "payload": payload})

    def call(self, payload: dict, output: object) -> None:
        self.count += 1
        cid = f"c{self.count}"
        self.rows.append(self._row("response_item", {**payload, "call_id": cid}))
        kind = payload["type"] + "_output"
        self.rows.append(
            self._row("response_item", {"type": kind, "call_id": cid, "output": output})
        )

    def script(self, code: str, *texts: str) -> None:
        blocks = [{"type": "input_text", "text": t} for t in (texts or ("Script completed",))]
        self.call({"type": "custom_tool_call", "name": "exec", "input": code}, blocks)

    def write(self, name: str = "rollout-a.jsonl") -> None:
        (self.home / "sessions" / "2026" / name).write_text(
            "\n".join(self.rows) + "\n", encoding="utf-8"
        )


def _codex_report(s: _Session, c: _Codex) -> dict:
    return escapes.measure(
        s.projects,
        s.logs,
        NOW - timedelta(days=30),
        NOW + timedelta(days=1),
        codex_home=c.home,
    )


def test_codex_sessions_are_measured_per_client(tmp_path):
    s = _Session(tmp_path)
    big = s.file("big.md", 40)
    s.shell(f"cat {big}")
    s.measure()  # writes the Claude Code transcript
    c = _Codex(tmp_path, s.docs)
    command = json.dumps("cat big.md | head -n 50000")
    c.script(
        f'const r = await tools.exec_command({{cmd:{command},workdir:"{s.docs.as_posix()}"}});'
    )
    c.script("text(await tools.exec_command({cmd:String.raw`sed -n 1,20p big.md`}));")
    c.script(
        'text(await tools.exec_command({"cmd": "cat big.md", "max_output_tokens": 100}));',
        "Script failed\nOutput:",
        "Script error:\nCommand blocked by PreToolUse hook: no. Command: cat big.md",
    )
    c.call(
        {
            "type": "function_call",
            "name": "shell_command",
            "arguments": json.dumps({"command": 'pwsh -c "Get-Content big.md"'}),
        },
        "Exit code: 0",
    )
    c.script("const cmd = build(); await tools.exec_command({cmd});")
    c.write()
    c.write("rollout-b-fork.jsonl")  # a fork repeats its parent's calls: counted once
    report = _codex_report(s, c)
    codex = report["clients"]["codex"]
    assert codex["large_reads"] == 4
    assert codex["blocked_by_hook"] == 1
    assert codex["targeted"] == 1
    assert codex["escapes"] == {"shell_cat_pipe": 1}
    assert codex["gaps"] == ["shell_cat_pipe"]
    assert codex["unparsed_commands"] == 1
    assert codex["stopped_by_mod"] == 0
    assert report["clients"]["claude_code"]["large_reads"] == 1
    assert report["large_reads"] == 5


def test_in_a_script_with_two_commands_only_the_named_one_is_blocked(tmp_path):
    s = _Session(tmp_path)
    s.file("big.md", 40)
    s.file("other.md", 40)
    c = _Codex(tmp_path, s.docs)
    c.script(
        'await Promise.allSettled([tools.exec_command({cmd:"cat big.md"}), '
        'tools.exec_command({cmd:"cat other.md"})]);',
        "Script completed",
        "Command blocked by PreToolUse hook: no. Command: cat other.md",
    )
    c.write()
    row = _row(_codex_report(s, c)["clients"]["codex"], "shell_cat")
    assert (row["large_reads"], row["blocked"], row["reached_context"]) == (2, 1, 1)


def test_text_and_json_reports_name_both_clients_without_paths(tmp_path, capsys):
    s = _Session(tmp_path)
    big = s.file("private-report.md", 40)
    s.shell(f"cat {big} | head")
    s.measure()
    c = _Codex(tmp_path, s.docs)
    c.script('await tools.exec_command({cmd:"cat private-report.md"});')
    c.write()
    args = [
        "--projects", str(s.projects), "--log-dir", str(s.logs), "--codex-home", str(c.home),
        "--since", (NOW - timedelta(days=30)).isoformat(),
        "--until", (NOW + timedelta(days=1)).isoformat(),
    ]  # fmt: skip
    assert escapes.main(args) == 0
    text = capsys.readouterr().out
    assert "[claude_code]" in text and "[codex]" in text and "frenadas por el mod: 0" in text
    assert escapes.main([*args, "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["clients"]["codex"]["large_reads"] == 1
    for out in (text, json.dumps(data)):
        assert "private-report" not in out


@pytest.mark.parametrize(
    "command",
    [
        "cat {f} | head -n 20",
        "cat {f} | grep needle",
        "cat {f} | tail -n 20",
        "cat {f} | sort | grep needle",
        "Get-Content {f} | Select-String needle",
        "Get-Content {f} | Select-Object -Last 20",
        "Get-Content {f} -TotalCount 20",
        "Get-Content {f} -Tail 20",
        "tail -n 20 {f}",
        "tail -n +700 {f}",
        "head -n 20 {f}",
        "head {f}",
        "tail -n 700 {f} | grep needle",
    ],
)
def test_a_slice_or_a_search_of_a_large_file_is_targeted_not_an_escape(tmp_path, command):
    s = _Session(tmp_path)
    big = s.prose("big.md", 800)
    tool = "PowerShell" if command.startswith("Get-Content") else "Bash"
    s.call(tool, {"command": command.format(f=big.as_posix())})
    report = s.measure()
    assert (report["large_reads"], report["targeted"]) == (1, 1)
    assert report["escapes"] == {} and report["gaps"] == []


@pytest.mark.parametrize(
    ("command", "via"),
    [
        ("cat {f} | cat", "shell_cat_pipe"),
        ("cat {f} | head -n 700", "shell_cat_pipe"),
        ("cat {f} | grep needle; cat {f} | cat", "shell_cat_pipe"),
        ("Get-Content {f} -TotalCount 700", "shell_cat_partial"),
        ("Get-Content {f} -Tail 700", "shell_cat_partial"),
        ("tail -n 700 {f}", "shell_head_tail_whole"),
        ("tail -n700 {f}", "shell_head_tail_whole"),
        ("tail -700 {f}", "shell_head_tail_whole"),
        ("tail --lines=700 {f}", "shell_head_tail_whole"),
        ("tail -n +2 {f}", "shell_head_tail_whole"),
        ("head -n 700 {f}", "shell_head_tail_whole"),
        ("head -n700 {f}", "shell_head_tail_whole"),
    ],
)
def test_a_pipe_or_a_slice_that_returns_the_whole_file_is_still_an_escape(tmp_path, command, via):
    s = _Session(tmp_path)
    big = s.prose("big.md", 800)
    tool = "PowerShell" if command.startswith("Get-Content") else "Bash"
    s.call(tool, {"command": command.format(f=big.as_posix())})
    assert set(s.measure()["escapes"]) == {via}


def test_a_slice_in_a_codex_session_is_targeted(tmp_path):
    s = _Session(tmp_path)
    s.prose("big.md", 800)
    c = _Codex(tmp_path, s.docs)
    c.script('await tools.exec_command({cmd:"cat big.md | head -n 20"});')
    c.script('await tools.exec_command({cmd:"cat big.md | grep needle"});')
    c.write()
    codex = _codex_report(s, c)["clients"]["codex"]
    assert (codex["large_reads"], codex["targeted"]) == (2, 2)
    assert codex["escapes"] == {} and codex["gaps"] == []
