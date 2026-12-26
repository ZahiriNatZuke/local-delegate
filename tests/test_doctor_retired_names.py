"""REQ-019: `doctor` busca los nombres retirados también en `settings.local.json` y `~/.claude.json`.

El registro real de nombres obsoletos está vacío; estos tests usan uno sintético (el mismo recurso
que `tests/test_checks.py`) para que la maquinaria quede probada.
"""

from __future__ import annotations

import json
import plistlib
import subprocess
import sys
from pathlib import Path

import pytest

from local_delegate import checks, config, deprecations

OLD = "LD_OLD_GONE_TEST_VAR"
NEW = "LD_GONE_FOR_TEST"


def _registry(monkeypatch, tmp_path):
    entries = (
        deprecations.DeprecatedName(
            "retired", OLD, NEW, "0.38.0", "0.40.0", retired_from="env_var"
        ),
    )
    monkeypatch.setattr(deprecations, "DEPRECATED_NAMES", entries)
    monkeypatch.setattr(config, "DEPRECATED_ENV_VALUES", {OLD: None})
    monkeypatch.setattr(config, "HOOK_TELEMETRY_LOG", None)
    (tmp_path / ".claude").mkdir(exist_ok=True)


def _probe(tmp_path):
    return checks._probe_deprecated_names(checks.Context(home=tmp_path))


def test_clean_files_give_ok(monkeypatch, tmp_path):
    _registry(monkeypatch, tmp_path)
    (tmp_path / ".claude" / "settings.local.json").write_text('{"env": {"X": "1"}}')
    (tmp_path / ".claude.json").write_text('{"mcpServers": {"local-delegate": {"env": {}}}}')
    assert _probe(tmp_path).status == checks.OK


def test_old_name_in_settings_local_env_warns_with_rename(monkeypatch, tmp_path):
    _registry(monkeypatch, tmp_path)
    (tmp_path / ".claude" / "settings.local.json").write_text(json.dumps({"env": {OLD: "1"}}))
    result = _probe(tmp_path)
    assert result.status == checks.WARN
    assert "settings.local.json" in result.detail and OLD in result.detail
    assert f"renombra {OLD} a {NEW}" in result.fix_hint


def test_old_name_in_the_mcp_env_of_claude_json_warns(monkeypatch, tmp_path):
    _registry(monkeypatch, tmp_path)
    data = {"mcpServers": {"local-delegate": {"env": {OLD: "1"}}}}
    (tmp_path / ".claude.json").write_text(json.dumps(data))
    result = _probe(tmp_path)
    assert result.status == checks.WARN
    assert "~/.claude.json" in result.detail and OLD in result.detail


def test_old_name_in_a_project_scoped_mcp_entry_warns(monkeypatch, tmp_path):
    _registry(monkeypatch, tmp_path)
    data = {"projects": {"/x": {"mcpServers": {"local-delegate": {"env": {OLD: "1"}}}}}}
    (tmp_path / ".claude.json").write_text(json.dumps(data))
    assert _probe(tmp_path).status == checks.WARN


def test_a_foreign_server_env_is_not_ours_to_judge(monkeypatch, tmp_path):
    _registry(monkeypatch, tmp_path)
    data = {"mcpServers": {"other-server": {"env": {OLD: "1"}}}}
    (tmp_path / ".claude.json").write_text(json.dumps(data))
    assert _probe(tmp_path).status == checks.OK


def test_unreadable_files_do_not_crash_the_probe(monkeypatch, tmp_path):
    _registry(monkeypatch, tmp_path)
    (tmp_path / ".claude" / "settings.local.json").write_text("{no json")
    (tmp_path / ".claude.json").write_text("[1, 2]")
    assert _probe(tmp_path).status == checks.OK


def test_old_name_in_a_project_settings_local_warns_with_path_and_new_name(monkeypatch, tmp_path):
    _registry(monkeypatch, tmp_path)
    project = tmp_path / "repo"
    (project / ".claude").mkdir(parents=True)
    settings = project / ".claude" / "settings.local.json"
    settings.write_text(json.dumps({"env": {OLD: "1"}}))
    (tmp_path / ".claude.json").write_text(json.dumps({"projects": {str(project): {}}}))
    result = _probe(tmp_path)
    assert result.status == checks.WARN
    assert str(settings) in result.detail and OLD in result.detail
    assert f"renombra {OLD} a {NEW}" in result.fix_hint


def test_the_home_as_a_project_is_not_reported_twice(monkeypatch, tmp_path):
    _registry(monkeypatch, tmp_path)
    (tmp_path / ".claude" / "settings.local.json").write_text(json.dumps({"env": {OLD: "1"}}))
    (tmp_path / ".claude.json").write_text(json.dumps({"projects": {str(tmp_path): {}}}))
    assert _probe(tmp_path).detail.count(OLD) == _probe_without_projects(tmp_path).detail.count(OLD)


def test_the_retired_web_fonts_variable_is_announced(monkeypatch, tmp_path):
    """panel-redesign-astro: the real registry entry, a retired name without a successor."""
    name = "LOCAL_DELEGATE_WEB_FONTS"
    assert name in {entry.old for entry in deprecations.env_vars()}
    monkeypatch.setattr(config, "DEPRECATED_ENV_VALUES", {name: "0"})
    monkeypatch.setattr(config, "HOOK_TELEMETRY_LOG", None)
    (tmp_path / ".claude").mkdir()
    result = _probe(tmp_path)
    assert result.status == checks.WARN
    assert name in result.detail and "UNRELEASED" not in result.detail
    assert f"quita {name}" in result.fix_hint


def _probe_without_projects(tmp_path):
    (tmp_path / ".claude.json").write_text("{}")
    return _probe(tmp_path)


def _launcher_probe(tmp_path, platform, runner=None):
    context = checks.Context(
        home=tmp_path,
        launcher_sources=lambda home: checks._launcher_sources(
            home, platform=platform, runner=runner
        ),
    )
    return checks._probe_deprecated_names(context)


def _write_unit(tmp_path, body):
    unit = tmp_path / ".config" / "systemd" / "user" / "local-delegate.service"
    unit.parent.mkdir(parents=True)
    unit.write_text(body, encoding="utf-8")
    return unit


def test_old_name_in_the_script_a_systemd_unit_starts_warns(monkeypatch, tmp_path):
    _registry(monkeypatch, tmp_path)
    script = tmp_path / "run.sh"
    script.write_text(f"#!/bin/sh\nexport {OLD}=1\n", encoding="utf-8")
    _write_unit(tmp_path, "[Service]\nExecStart=/bin/sh %h/run.sh\n")
    result = _launcher_probe(tmp_path, "linux")
    assert result.status == checks.WARN
    assert str(script) in result.detail and OLD in result.detail
    assert f"renombra {OLD} a {NEW}" in result.fix_hint


def test_old_name_in_an_environment_file_of_the_unit_warns(monkeypatch, tmp_path):
    _registry(monkeypatch, tmp_path)
    (tmp_path / "daemon.env").write_text(f"{OLD}=1\n", encoding="utf-8")
    _write_unit(tmp_path, "[Service]\nEnvironmentFile=-%h/daemon.env\n")
    assert _launcher_probe(tmp_path, "linux").status == checks.WARN


def test_a_comment_or_longer_name_in_a_launcher_is_not_a_use(monkeypatch, tmp_path):
    _registry(monkeypatch, tmp_path)
    _write_unit(tmp_path, f"# Environment={OLD}=1\n[Service]\nEnvironment={OLD}_MORE=1\n")
    assert _launcher_probe(tmp_path, "linux").status == checks.OK


def test_old_name_in_a_launch_agent_warns(monkeypatch, tmp_path):
    _registry(monkeypatch, tmp_path)
    plist = tmp_path / "Library" / "LaunchAgents" / "com.local-delegate.daemon.plist"
    plist.parent.mkdir(parents=True)
    plist.write_bytes(plistlib.dumps({"EnvironmentVariables": {OLD: "1"}}))
    result = _launcher_probe(tmp_path, "darwin")
    assert result.status == checks.WARN
    assert str(plist) in result.detail


def test_old_name_in_the_script_of_the_windows_task_warns(monkeypatch, tmp_path):
    _registry(monkeypatch, tmp_path)
    script = tmp_path / "my launcher.ps1"
    script.write_text(f"$env:{OLD} = '1'\n", encoding="utf-16")
    xml = (
        '<?xml version="1.0" encoding="UTF-16"?>\n'
        '<Task xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task"><Actions><Exec>'
        "<Command>conhost.exe</Command>"
        f'<Arguments>powershell -File "{script}"</Arguments>'
        "</Exec></Actions></Task>"
    )
    calls = []

    def runner(argv):
        calls.append(argv)
        return subprocess.CompletedProcess(argv, 0, xml, "")

    result = _launcher_probe(tmp_path, "win32", runner)
    assert result.status == checks.WARN
    assert str(script) in result.detail
    assert calls == [["schtasks", "/Query", "/TN", "LocalDelegateDaemon", "/XML"]]


@pytest.mark.parametrize(
    ("line", "active"),
    [
        (f"set {OLD}=1", True),
        (f"rem set {OLD}=1", False),
        (f"@rem set {OLD}=1", False),
        (f"@REM\tset {OLD}=1", False),
        (f"  :: set {OLD}=1", False),
        (f"# export {OLD}=1", False),
        (f"remote_{OLD.lower()}=1 & set {OLD}=1", True),
    ],
)
def test_a_commented_line_of_a_launcher_does_not_count(line, active):
    assert checks._mentions(f"@echo off\n{line}\n", OLD) is active


@pytest.mark.parametrize(
    ("raw", "text"),
    [
        ("C:\\Users\\José\\run.ps1".encode("utf-16"), "C:\\Users\\José\\run.ps1"),
        ("C:\\Users\\José\\run.ps1".encode(), "C:\\Users\\José\\run.ps1"),
        (b"plain", "plain"),
    ],
    ids=["utf-16", "utf-8", "ascii"],
)
def test_what_a_console_program_prints_is_read_whatever_its_encoding(raw, text):
    assert checks._decoded(raw) == text


def test_a_byte_of_another_code_page_never_takes_the_check_down(monkeypatch):
    """`schtasks` through a pipe answers in the console code page: with `text=True` a path such
    as `C:\\Users\\José` was misread, or raised and took every other warning with it."""
    raw = "C:\\Users\\José\\Ünder".encode("cp850")
    with pytest.raises(UnicodeDecodeError):
        raw.decode("utf-8")  # positive control: these bytes are not UTF-8
    monkeypatch.setattr(
        subprocess, "run", lambda *a, **k: subprocess.CompletedProcess(a, 0, raw, b"")
    )
    done = checks._console_runner(["schtasks", "/Query"])
    assert done.returncode == 0 and done.stdout.startswith("C:\\Users\\Jos")
    if sys.platform == "win32" and "cp850" in (_oem(), ""):
        assert done.stdout == "C:\\Users\\José\\Ünder"


def _oem() -> str:
    import ctypes

    return f"cp{ctypes.windll.kernel32.GetOEMCP()}" if sys.platform == "win32" else ""


def test_the_users_own_task_is_asked_with_the_runner_that_never_raises(monkeypatch):
    seen = []
    monkeypatch.setattr(
        checks, "_launcher_sources", lambda home, *, platform, runner: seen.append(runner) or []
    )
    checks._default_launcher_sources(Path.home())
    assert seen == [checks._console_runner]


def test_a_foreign_home_does_not_ask_for_the_users_task(monkeypatch, tmp_path):
    seen = []
    monkeypatch.setattr(
        checks, "_launcher_sources", lambda home, *, platform, runner: seen.append(runner) or []
    )
    checks._default_launcher_sources(tmp_path)
    assert seen == [None]
