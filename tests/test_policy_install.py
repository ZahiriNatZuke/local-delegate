"""The registration of the policy gate (REQ-019): `install`, `update`, `register_policy_gate`, what
`doctor` says of it, and the packages an upgrade must not lose."""

from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path

import pytest

from local_delegate import (
    checks,
    checks_extensions,
    claude_plugin,
    codex_hooks,
    codex_reads,
    extensions,
    hook_entry,
    i18n,
    install,
    install_origin,
    policy_install,
    read_switch,
    update,
)

PYTHON = claude_plugin.LdBin(sys.executable, None)
NO_PYTHON = claude_plugin.LdBin(None, "uvx_cache")
NAME = extensions.POLICY_FILENAME


class Inline:
    dist = None

    def __init__(self, name, register):
        self.name, self.value, self._register = name, name, register

    def load(self):
        return self._register


def _provider(registry):
    registry.add_policy_provider(lambda path, file: None)


def _broken(registry):
    raise RuntimeError("boom")


def _unrelated(registry):
    registry.add_call_guard(lambda intent: None)


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCAL_DELEGATE_LOG_DIR", str(tmp_path / "log"))
    monkeypatch.setattr(read_switch, "data_dir", lambda environ=None: tmp_path / "data")
    monkeypatch.setattr(claude_plugin, "resolve_ld_bin", lambda prefix=None: PYTHON)
    work = tmp_path / "work"
    work.mkdir()
    monkeypatch.chdir(work)
    for name in (".claude", ".codex"):
        (tmp_path / "home" / name).mkdir(parents=True)
    return tmp_path / "home"


@pytest.fixture
def with_extensions(monkeypatch):
    def these(*registers):
        found = [Inline(f"x{i}", r) for i, r in enumerate(registers)]
        monkeypatch.setattr(extensions, "_entry_points", lambda: found)
        extensions.reset()

    these()
    yield these
    extensions.reset()


def _options(home, ld_bin=PYTHON, **values):
    base = {
        "home": home,
        "components": {"hooks"},
        "targets": {"claude", "codex"},
        "python_exe": "python",
        "use_cli": False,
        "claude_delivery": claude_plugin.SETTINGS,
        "claude_ld_bin": ld_bin,
        "data_dir": home.parent / "data",
    }
    return install.Options(**{**base, **values})


def _install(home, **values) -> int:
    return install.apply(
        install.plan_install(_options(home, **values)), dry_run=False, out=lambda _line: None
    )


def _settings(home) -> dict:
    path = home / ".claude" / "settings.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def _gates(home) -> list[tuple[str, dict]]:
    return [
        (group.get("matcher"), hook)
        for group in _settings(home).get("hooks", {}).get("PreToolUse", [])
        for hook in group["hooks"]
        if hook.get("args") == policy_install.ARGS
    ]


def _state(home):
    return checks_extensions.policy_gate_state(home)


def _approve(home):
    seen = codex_hooks.inspect(home / ".codex", home)
    [guard] = [f for f in seen.found if f.name == codex_reads.NAME]
    key = codex_hooks.hook_key(seen.path, guard.event, guard.group_index)
    (home / ".codex" / "config.toml").write_text(
        f"[hooks.state.'{key}']\ntrusted_hash = 'x'\n", encoding="utf-8"
    )


# --- install --------------------------------------------------------------------------------------


@pytest.mark.parametrize("values", [{}, {"enable_read_hook": True}, {"components": {"mcp"}}])
def test_a_default_install_with_a_provider_registers_the_gate(home, with_extensions, values):
    with_extensions(_provider)
    assert _install(home, **values) == 0
    handler = {
        "type": "command",
        "command": sys.executable,
        "args": ["-I", "-m", "local_delegate.hook", "policy-gate"],
        "timeout": 30,
    }
    assert _gates(home) == [(m, handler) for m in policy_install.MATCHERS]
    assert hook_entry.POLICY_GATE == handler["args"][-1]
    guards = codex_hooks.inspect(home / ".codex", home).found
    assert [codex_hooks.python_of(f.group) for f in guards if f.name == codex_reads.NAME]
    # Idempotent: the second run has nothing to add and writes the same.
    before = _gates(home)
    assert policy_install.plan(home, {"claude", "codex"}, ld_bin=PYTHON) == []
    assert _install(home, **values) == 0 and _gates(home) == before


@pytest.mark.parametrize("registers", [(), (_unrelated,)])
def test_without_a_provider_or_the_marker_nothing_is_added(home, with_extensions, registers):
    with_extensions(*registers)
    without_the_step = _options(home, policy_gate=False)
    plan = [a.describe() for a in install.plan_install(without_the_step)]
    assert [a.describe() for a in install.plan_install(_options(home))] == plan
    assert _install(home) == 0 and _gates(home) == []


@pytest.mark.parametrize("why", ["marker", "broken"])
def test_the_marker_or_a_broken_extension_also_ask_for_the_gate(
    home, with_extensions, tmp_path, why
):
    assert not policy_install.needed()
    if why == "broken":
        with_extensions(_broken)
    else:
        (tmp_path / "log").mkdir(exist_ok=True)
        (tmp_path / "log" / extensions.POLICY_REQUIRED_FILENAME).touch()
    assert _install(home) == 0 and len(_gates(home)) == 4


def test_an_install_with_no_stable_interpreter_fails_and_says_why(home, with_extensions):
    assert _install(home, ld_bin=NO_PYTHON) == 0
    with_extensions(_provider)
    assert _install(home, ld_bin=NO_PYTHON) > 0 and _gates(home) == []


def test_the_hooks_of_others_stay_and_uninstall_takes_only_ours(home, with_extensions):
    with_extensions(_provider)
    mine = {"matcher": "Read", "hooks": [{"type": "command", "command": "mine", "args": ["x"]}]}
    path = home / ".claude" / "settings.json"
    path.write_text(json.dumps({"hooks": {"PreToolUse": [mine]}, "model": "m"}), encoding="utf-8")
    assert _install(home) == 0
    assert _settings(home)["hooks"]["PreToolUse"][0] == mine and len(_gates(home)) == 4
    install.apply(install.plan_uninstall(_options(home)), dry_run=False, out=lambda _line: None)
    assert _settings(home) == {"hooks": {"PreToolUse": [mine]}, "model": "m"}


def test_moving_to_the_plugin_keeps_the_gate(home, with_extensions):
    """The migration takes our settings hooks out; the gate is not part of that delivery."""
    with_extensions(_provider)
    _install(home)
    hooks_dir = home / ".claude" / "hooks" / install.HOOKS_SUBDIR
    settings, removed = install.strip_hook_settings(_settings(home), hooks_dir)
    assert removed == len(install._HOOK_EVENTS)
    assert len(settings["hooks"]["PreToolUse"]) == 4


# --- The public function --------------------------------------------------------------------------


def test_register_policy_gate_says_what_it_did_in_each_client(home, with_extensions):
    first = policy_install.register_policy_gate(home)
    assert [(r.client, r.ok, r.changed) for r in first] == [
        ("claude", True, True),
        ("codex", True, True),
    ]
    # Only the hook that carries the gate goes to Codex, and it still waits for the person.
    assert {f.name for f in codex_hooks.inspect(home / ".codex", home).found} == {codex_reads.NAME}
    assert "codex-tool-guard" in first[1].detail
    assert [r.changed for r in policy_install.register_policy_gate(home)] == [False, False]
    (home / ".codex").rename(home / "gone")
    assert [r.client for r in policy_install.register_policy_gate(home)] == ["claude"]


def test_register_policy_gate_reports_what_it_could_not_do(home, with_extensions, monkeypatch):
    (home / ".claude" / "settings.json").write_text("{broken", encoding="utf-8")
    (home / ".codex" / "hooks.json").write_bytes(b"\xef\xbb\xbf{}")
    results = policy_install.register_policy_gate(home)
    assert [r.ok for r in results] == [False, False] and all(r.detail for r in results)
    assert (home / ".claude" / "settings.json").read_text(encoding="utf-8") == "{broken"
    results = policy_install.register_policy_gate(home, ld_bin=NO_PYTHON)
    assert [r.ok for r in results] == [False, False] and "uvx_cache" in results[0].detail


def test_hooks_turned_off_in_claude_is_not_a_registered_gate(home, with_extensions):
    (home / ".claude" / "settings.json").write_text('{"disableAllHooks": true}', encoding="utf-8")
    [result] = policy_install.register_policy_gate(home, clients=["claude"])
    assert not result.ok and "disableAllHooks" in result.detail


# --- doctor ---------------------------------------------------------------------------------------


def test_doctor_is_quiet_with_no_extensions(home, with_extensions):
    assert _state(home)[0] == checks.OK
    assert _state(home)[2] == ""


def test_doctor_gives_an_error_while_a_client_lacks_the_gate(home, with_extensions, tmp_path):
    with_extensions(_provider)
    status, detail, hint = _state(home)
    assert status == checks.MISSING and "claude" in detail and "codex" in detail and hint
    _install(home)
    status, detail, _hint = _state(home)  # Codex has not approved it yet
    assert status == checks.MISSING and "claude" not in detail.split(":")[0]
    _approve(home)
    assert _state(home)[0] == checks.OK


def _drop_one(home):
    path = home / ".claude" / "settings.json"
    data = _settings(home)
    data["hooks"]["PreToolUse"] = [
        g for g in data["hooks"]["PreToolUse"] if g.get("matcher") != "Edit|Write"
    ]
    path.write_text(json.dumps(data), encoding="utf-8")


def _other_python(home, tmp_path, exists):
    other = tmp_path / "other.exe"
    if exists:
        other.touch()
    path = home / ".claude" / "settings.json"
    text = path.read_text(encoding="utf-8")
    path.write_text(text.replace(json.dumps(sys.executable), json.dumps(str(other))), "utf-8")


@pytest.mark.parametrize(
    "damage",
    ["one_matcher", "python_gone", "python_of_another", "hooks_off", "codex_gone", "no_stable"],
)
def test_doctor_sees_each_way_of_losing_the_gate(
    home, with_extensions, tmp_path, monkeypatch, damage
):
    with_extensions(_provider)
    _install(home)
    _approve(home)
    assert _state(home)[0] == checks.OK
    if damage == "one_matcher":
        _drop_one(home)
    elif damage == "hooks_off":
        path = home / ".claude" / "settings.json"
        path.write_text(json.dumps({**_settings(home), "disableAllHooks": True}), encoding="utf-8")
    elif damage == "codex_gone":
        (home / ".codex" / "hooks.json").unlink()
    elif damage == "no_stable":
        monkeypatch.setattr(claude_plugin, "resolve_ld_bin", lambda prefix=None: NO_PYTHON)
    else:
        _other_python(home, tmp_path, exists=damage == "python_of_another")
    status, detail, hint = _state(home)
    assert status == checks.MISSING and detail and hint
    gone = i18n.t("extensions.gate.python_gone", python=str(tmp_path / "other.exe"))
    assert (gone in detail) is (damage == "python_gone")


def test_doctor_shows_a_policy_file_that_is_broken_or_that_nobody_evaluates(home, with_extensions):
    file = Path.cwd() / NAME
    file.write_text('mode = "enforce"\n', encoding="utf-8")
    status, detail, _hint = _state(home)
    assert status == checks.WARN and str(file) in detail
    file.write_text('mode = "enforce"\n[rules\n', encoding="utf-8")
    status, detail, _hint = _state(home)
    assert status == checks.MISSING and "line 2" in detail


# --- update ---------------------------------------------------------------------------------------


def _update_plan(home):
    results = checks.run_all(
        checks.Context(home=home, latest_release=checks.SKIP_PYPI), groups=("service",)
    )
    options = update.Options(
        home=home, claude_ld_bin=PYTHON, claude_which=lambda _n: None, data_dir=home.parent / "data"
    )
    return update.plan_repairs(results, options)


def test_update_puts_the_gate_back_and_only_if_it_is_needed(home, with_extensions):
    def gates():
        actions, notes = _update_plan(home)
        assert not any("local-delegate install" in n and "gate" in n for n in notes)
        return [a for a in actions if a.kind == "policy-gate"]

    assert gates() == []
    with_extensions(_provider)
    planned = gates()
    assert [Path(a.target).name for a in planned] == [".claude", ".codex"]
    assert install.apply(planned, dry_run=False, out=lambda _line: None) == 0
    assert len(_gates(home)) == 4 and gates() == []


RECEIPT = """[tool]
requirements = [
    {{ name = "local-delegate-mcp", specifier = "==0.45.0" }},
    {entry}
]
{options}
"""


def _receipt(monkeypatch, tmp_path, entry, options=""):
    (tmp_path / "uv-receipt.toml").write_text(
        RECEIPT.format(entry=entry, options=options), encoding="utf-8"
    )
    monkeypatch.setattr(install_origin.sys, "prefix", str(tmp_path))
    monkeypatch.setattr(update, "editable_origin", lambda: None)
    return update.upgrade_command()


@pytest.mark.parametrize(
    ("entry", "argument"),
    [
        ('{ name = "team-x" }', '--with "team-x"'),
        ('{ name = "team-x", specifier = ">=1,<2" }', '--with "team-x>=1,<2"'),
        ('{ name = "team-x", extras = ["a"] }', '--with "team-x[a]"'),
        ('{ name = "team-x", path = "C:/My Wheels/x.whl" }', '--with "C:/My Wheels/x.whl"'),
        ('{ name = "team-x", editable = "/src/x" }', '--with-editable "/src/x"'),
        ('{ name = "team-x", url = "https://h/x.whl" }', '--with "team-x @ https://h/x.whl"'),
        (
            '{ name = "team-x", git = "https://h/x?rev=v1" }',
            '--with "team-x @ git+https://h/x@v1"',
        ),
    ],
)
def test_the_reinstall_keeps_the_added_packages(monkeypatch, tmp_path, entry, argument):
    command = _receipt(monkeypatch, tmp_path, entry)
    assert command == f"uv tool install local-delegate-mcp@latest {argument}"


@pytest.mark.parametrize(
    ("entry", "options"),
    [
        ('{ name = "team-x", url = "https://user:token@h/x.whl" }', ""),
        ('{ name = "team-x", specifier = "==1; rm -rf /" }', ""),
        ('{ name = "team-x", path = "/x$(id)" }', ""),
        ('{ name = "team-x", marker = "python_version > \'3\'" }', ""),
        ('{ name = "team-x" }', '[tool.options]\nindex = [{ url = "https://private/simple" }]'),
    ],
)
def test_a_reinstall_that_would_lose_one_is_not_proposed(monkeypatch, tmp_path, entry, options):
    """The usual command moves nothing on a pinned install, but it drops no extension either."""
    assert _receipt(monkeypatch, tmp_path, entry, options) == update.UV_TOOL_UPGRADE
    monkeypatch.setattr(checks, "_installed_version", lambda: "0.45.0")
    text = "\n".join(update.uv_tool_lines("0.46.0"))
    assert "team-x" in text and "uv tool install" not in text and "token" not in text


def test_the_gate_answers_before_the_client_cuts_the_hook():
    gate = hook_entry._load_hook_module("policy_gate")
    assert os.path.basename(gate.__file__) == "policy_gate.py"
    assert policy_install.TIMEOUT_S > gate.BUDGET_S


# --- The tools of other MCP servers, and what turns the hooks off ----------------------------------


def test_the_gate_is_asked_for_the_tools_of_other_servers():
    """The matcher of Claude Code is a regular expression over the whole name."""
    assert policy_install.MATCHERS[:3] == ("Read", "Bash|PowerShell", "Edit|Write")
    matches = re.compile(policy_install.MCP_MATCHER).fullmatch
    for name in ("mcp__files__move_file", "mcp__local-delegate-team__x", "mcp__a__read"):
        assert matches(name), name
    for name in ("mcp__local-delegate__local_summarize", "Read", "Grep"):
        assert not matches(name), name


@pytest.mark.parametrize("name", ["settings.json", "settings.local.json"])
def test_doctor_sees_the_project_that_turns_every_hook_off(
    home, with_extensions, tmp_path, monkeypatch, name
):
    with_extensions(_provider)
    _install(home)
    _approve(home)
    project = tmp_path / "project"
    (project / ".claude").mkdir(parents=True)
    (project / "sub").mkdir()
    monkeypatch.chdir(project / "sub")
    monkeypatch.setattr(policy_install, "stable_python", lambda _bin=None: (sys.executable, None))
    assert _state(home)[0] == "ok"
    file = project / ".claude" / name
    file.write_text('{"disableAllHooks": true}', encoding="utf-8")
    status, detail, _hint = _state(home)
    assert status == "missing" and str(file) in detail
    # It is not a reason to register the gate again.
    assert policy_install.plan(home, {"claude"}, ld_bin=PYTHON) == []
