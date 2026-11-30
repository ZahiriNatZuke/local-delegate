"""REQ-023: el hook de shell sugiere volcar a fichero la salida de tests y lint conocidos."""

from __future__ import annotations

import importlib.util
import io
import json
import sys
from pathlib import Path

import pytest

HOOKS = Path(__file__).parents[1] / "src" / "local_delegate" / "resources" / "hooks"
sys.path.insert(0, str(HOOKS))


def _load(name: str):
    spec = importlib.util.spec_from_file_location(name, HOOKS / f"{name}.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


shell_hook = _load("suggest_delegate_shell")


def _run(
    monkeypatch, capsys, command, *, max_chars="30000", lang="es", tools_absent=False, down=False
):
    monkeypatch.setenv("LD_HOOK_READ_ENABLED", "1")
    monkeypatch.setenv("LD_HOOK_BASH_OUTPUT_MAX_CHARS", max_chars)
    monkeypatch.setenv("LOCAL_DELEGATE_LANG", lang)
    monkeypatch.setattr(shell_hook, "local_tools_absent", lambda payload: tools_absent)
    monkeypatch.setattr(shell_hook, "backend_down", lambda *a, **k: down)
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps({"tool_input": {"command": command}})))
    shell_hook.main()
    return capsys.readouterr().out


KNOWN = [
    "pytest",
    "pytest -q tests/test_x.py",
    "python -m pytest -n 2",
    "uv run pytest",
    "bash ~/.claude/scripts/pesado.sh uv run pytest -q",
    "PYTHONPATH=src pytest",
    "cd app && npx jest --runInBand",
    "pnpm exec eslint src",
    "ruff check .",
    "uv run ruff format --check",
    "npx tsc --noEmit",
    "cargo test --all",
    "go test ./...",
    "C:/venv/Scripts/pytest.exe -q",
]

NOT_KNOWN = [
    "ls -la",
    "git status",
    "grep pytest README.md",
    "echo pytest",
    "cargo build",
    "go build ./...",
    "npm install",
    "mypy src",
]


@pytest.mark.parametrize("command", KNOWN)
def test_known_test_and_lint_commands_get_the_one_line_hint(monkeypatch, capsys, command):
    output = _run(monkeypatch, capsys, command)
    context = json.loads(output)["hookSpecificOutput"]["additionalContext"]
    assert "local_lint_summary" in context and "`path`" in context
    assert "\n" not in context, "una sola linea"


@pytest.mark.parametrize("command", NOT_KNOWN)
def test_other_commands_get_nothing(monkeypatch, capsys, command):
    assert _run(monkeypatch, capsys, command) == ""


def test_english_text(monkeypatch, capsys):
    output = _run(monkeypatch, capsys, "pytest", lang="en")
    assert (
        "dump the output to a file" in json.loads(output)["hookSpecificOutput"]["additionalContext"]
    )


@pytest.mark.parametrize("max_chars", ["8000", "4000"])
def test_no_hint_when_claude_code_already_stores_the_output(monkeypatch, capsys, max_chars):
    assert _run(monkeypatch, capsys, "pytest", max_chars=max_chars) == ""


def test_hint_when_the_threshold_is_above_8000(monkeypatch, capsys):
    assert _run(monkeypatch, capsys, "pytest", max_chars="8001") != ""


@pytest.mark.parametrize(
    "command",
    ["pytest > out.txt", "pytest 2>&1 | tee out.log", "ruff check . >> lint.txt"],
)
def test_no_hint_when_the_output_already_goes_to_a_file(monkeypatch, capsys, command):
    assert _run(monkeypatch, capsys, command) == ""


def test_no_hint_without_local_tools_or_backend(monkeypatch, capsys):
    assert _run(monkeypatch, capsys, "pytest", tools_absent=True) == ""
    assert _run(monkeypatch, capsys, "pytest", down=True) == ""


def test_the_threshold_is_read_from_settings(tmp_path, monkeypatch):
    config = tmp_path / "cfg"
    config.mkdir()
    (config / "settings.json").write_text('{"bashOutputMaxChars": 8000}', encoding="utf-8")
    project = tmp_path / "proj" / ".claude"
    project.mkdir(parents=True)
    monkeypatch.delenv("LD_HOOK_BASH_OUTPUT_MAX_CHARS", raising=False)
    monkeypatch.delenv("BASH_MAX_OUTPUT_LENGTH", raising=False)
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(config))
    assert shell_hook.output_max_chars(str(tmp_path / "proj")) == 8000
    (project / "settings.local.json").write_text('{"bashOutputMaxChars": 20000}', encoding="utf-8")
    assert shell_hook.output_max_chars(str(tmp_path / "proj")) == 20000
    (project / "settings.local.json").write_text("{roto", encoding="utf-8")
    assert shell_hook.output_max_chars(str(tmp_path / "proj")) == 8000
    assert shell_hook.output_max_chars("") == 8000
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "vacio"))
    assert shell_hook.output_max_chars("") == shell_hook.DEFAULT_OUTPUT_MAX_CHARS


def test_the_threshold_follows_bash_max_output_length_without_bash_output_max_chars(
    tmp_path, monkeypatch
):
    """T92, H8: Claude Code reads `BASH_MAX_OUTPUT_LENGTH` when no settings file sets
    `bashOutputMaxChars`, and ignores it when one does; the hook follows the same rule."""
    monkeypatch.delenv("LD_HOOK_BASH_OUTPUT_MAX_CHARS", raising=False)
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "empty"))
    monkeypatch.delenv("BASH_MAX_OUTPUT_LENGTH", raising=False)
    assert shell_hook.output_max_chars("") == shell_hook.DEFAULT_OUTPUT_MAX_CHARS  # control
    monkeypatch.setenv("BASH_MAX_OUTPUT_LENGTH", "6000")
    assert shell_hook.output_max_chars("") == 6000
    assert shell_hook.dump_hint("pytest", "") is None  # Claude Code already stores it
    monkeypatch.setenv("BASH_MAX_OUTPUT_LENGTH", "nope")
    assert shell_hook.output_max_chars("") == shell_hook.DEFAULT_OUTPUT_MAX_CHARS
    config = tmp_path / "cfg"
    config.mkdir()
    (config / "settings.json").write_text('{"bashOutputMaxChars": 20000}', encoding="utf-8")
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(config))
    monkeypatch.setenv("BASH_MAX_OUTPUT_LENGTH", "6000")
    assert shell_hook.output_max_chars("") == 20000  # the setting wins


def test_a_whole_file_dump_is_still_decided_before_the_hint(monkeypatch, capsys, tmp_path):
    """`cat informe.md` sigue su camino (bloqueo o no); la sugerencia no lo toca."""
    doc = tmp_path / "small.md"
    doc.write_text("x", encoding="utf-8")
    assert _run(monkeypatch, capsys, f"cat {doc}") == ""
