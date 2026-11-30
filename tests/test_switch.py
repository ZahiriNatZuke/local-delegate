"""The general delegation switch and `local-delegate on|off` (REQ-027, T25).

One file, `delegation-off.json` in the default data folder (never `LOCAL_DELEGATE_LOG_DIR`, T92,
H1): `off` writes it, `on` deletes it, and every reader honours
it — the hooks (`hook_common.enabled`), the read hook's cheap layer and the classifier the mod asks
(`read_switch.enabled`), the mod itself (`common.js`, run with `node`), the server (every backend
gate and `local_status`) and `doctor`. Besides the file, the hooks and the mod follow `/mcp` →
disable of the Claude Code project, and the server follows `/plugin` for calls from Claude Code.

Every test works in a simulated HOME and data folder (`tmp_path`); none touches the real config.
"""

from __future__ import annotations

import importlib.util
import io
import json
import os
import shutil
import subprocess
import sys
from contextlib import redirect_stdout
from pathlib import Path

import backend_mock
import hook_telemetry_view
import httpx2
import pytest

from local_delegate import (
    checks,
    claude_plugin,
    cli,
    clients,
    config,
    hook_classify,
    i18n,
    install,
    read_switch,
    server,
    switch,
)

ROOT = Path(__file__).resolve().parents[1]
HOOKS = ROOT / "src" / "local_delegate" / "resources" / "hooks"
MOD_DIR = ROOT / "src" / "local_delegate" / "resources" / "claude-plugin" / "local-delegate" / "mod"
CHAT = "http://test-backend/v1/chat/completions"


def _load_hook_common():
    spec = importlib.util.spec_from_file_location("_t25_hook_common", HOOKS / "hook_common.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


common = _load_hook_common()


@pytest.fixture
def data_dir(tmp_path, monkeypatch) -> Path:
    """The default data folder, which is also `LOG_DIR` here, and a simulated HOME, with no Claude
    Code session around. The switch lives in the default folder (T92, H1)."""
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("USERPROFILE" if os.name == "nt" else "HOME", str(home))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "lad"))
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "xdg"))
    monkeypatch.delenv("LOCAL_DELEGATE_LOG_DIR", raising=False)
    target = read_switch.data_dir()
    monkeypatch.setenv("LOCAL_DELEGATE_LOG_DIR", str(target))
    monkeypatch.setattr(config, "LOG_DIR", target)
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(home / ".claude"))
    for name in ("CLAUDE_PROJECT_DIR", "LD_HOOK_ENABLED", "LD_HOOK_READ_ENABLED"):
        monkeypatch.delenv(name, raising=False)
    return target


def _run_cli(*argv: str) -> str:
    out = io.StringIO()
    with redirect_stdout(out):
        assert cli.run(list(argv)) == 0
    return out.getvalue()


# --- The single source: `off` writes the file, `on` deletes it -------------------------------------


def test_off_writes_the_file_and_on_deletes_it(data_dir):
    target = data_dir / "delegation-off.json"
    assert switch.path() == target
    assert not switch.is_off()

    text = _run_cli("off")
    assert target.is_file() and switch.is_off()
    data = json.loads(target.read_text(encoding="utf-8"))
    assert data["off"] is True and switch.since() == data["since"]
    assert "apagada" in text and str(target) in text

    again = _run_cli("off")
    assert "ya estaba apagada" in again
    assert json.loads(target.read_text(encoding="utf-8"))["since"] == data["since"], "since stays"

    text = _run_cli("on")
    assert not target.exists() and not switch.is_off()
    assert "encendida" in text
    assert "ya estaba encendida" in _run_cli("on")


def test_on_warns_when_the_plugin_is_still_disabled(data_dir, tmp_path):
    settings = tmp_path / "home" / ".claude" / "settings.json"
    settings.parent.mkdir(parents=True)
    settings.write_text(json.dumps({"enabledPlugins": {switch.PLUGIN_ID: False}}), encoding="utf-8")
    assert "/plugin" in _run_cli("on")


def test_the_cli_texts_exist_in_both_languages(data_dir):
    with i18n.override("en"):
        assert "Delegation off" in _run_cli("off")
        assert "Delegation on" in _run_cli("on")


def test_a_touched_empty_file_also_switches_off(data_dir):
    data_dir.mkdir(parents=True)
    (data_dir / "delegation-off.json").write_text("", encoding="utf-8")
    assert switch.is_off() and switch.since() is None


# --- The mirrors say the same --------------------------------------------------------------------


def test_names_are_tied_to_their_sources():
    assert common.DELEGATION_OFF_FILE == read_switch.DELEGATION_OFF_FILE == switch.FILE_NAME
    assert switch.PLUGIN_ID == claude_plugin.PLUGIN_ID
    assert common.MCP_SERVER_NAME == install.SERVER_NAME
    assert common.CLAUDE_DISABLED_KEYS == checks._CLAUDE_DISABLED_KEYS
    source = (MOD_DIR / "common.js").read_text(encoding="utf-8")
    assert f"DELEGATION_OFF_FILE = '{switch.FILE_NAME}'" in source
    assert f"MCP_SERVER_NAME = '{install.SERVER_NAME}'" in source


@pytest.mark.parametrize(
    "extra",
    [
        {},
        {"LOCAL_DELEGATE_LOG_DIR": "elsewhere"},
        {"LOCALAPPDATA": "lad", "XDG_DATA_HOME": "xdg"},
    ],
)
def test_hook_common_path_is_read_switch_path(tmp_path, extra):
    environ = {("USERPROFILE" if os.name == "nt" else "HOME"): str(tmp_path / "h")}
    environ.update({k: str(tmp_path / v) for k, v in extra.items()})
    assert common.delegation_off_path(environ) == read_switch.delegation_off_path(environ)


# --- Hooks ---------------------------------------------------------------------------------------


def test_hooks_go_quiet_with_the_switch_off(data_dir, capsys, monkeypatch):
    telemetry = data_dir.parent / "telemetry.jsonl"
    monkeypatch.setenv("LD_HOOK_TELEMETRY_LOG", str(telemetry))
    assert common.enabled()
    common.emit("UserPromptSubmit", "use local_summarize")
    assert "use local_summarize" in capsys.readouterr().out

    _run_cli("off")
    capsys.readouterr()
    assert not common.enabled()
    common.emit("UserPromptSubmit", "use local_summarize")
    common.deny("PreToolUse", "blocked")
    assert capsys.readouterr().out == ""
    lines_before = hook_telemetry_view.read_text(telemetry).count("\n")
    common.record("UserPromptSubmit", suggested=False)
    assert hook_telemetry_view.read_text(telemetry).count("\n") == lines_before

    _run_cli("on")
    assert common.enabled()


def test_a_hook_process_stays_silent_with_the_switch_off(data_dir):
    """The real script, as Claude Code runs it: a mechanical prompt gets no hint while off."""
    env = {**os.environ, "PYTHONIOENCODING": "utf-8"}
    prompt = json.dumps({"prompt": "resume este fichero de log largo", "session_id": "s1"})

    def run() -> str:
        done = subprocess.run(
            [sys.executable, str(HOOKS / "suggest_delegate_prompt.py")],
            input=prompt,
            capture_output=True,
            text=True,
            encoding="utf-8",
            env=env,
            timeout=60,
            check=False,
        )
        assert done.returncode == 0, done.stderr
        return done.stdout

    on_output = run()
    _run_cli("off")
    assert run() == ""
    assert on_output, "control: with the switch on, the same prompt gets its hint"


def test_the_daemon_side_follows_the_environ_it_is_given(tmp_path):
    """`run_with_environ` (the daemon writing for the mod): the client's default folder decides."""
    key = "USERPROFILE" if os.name == "nt" else "HOME"
    client = {
        key: str(tmp_path / "client-home"),
        "LOCALAPPDATA": str(tmp_path / "client-data"),
        "XDG_DATA_HOME": str(tmp_path / "client-data"),
    }
    assert common.run_with_environ(client, common.enabled)
    target = read_switch.delegation_off_path(client)
    target.parent.mkdir(parents=True)
    target.write_text("{}", encoding="utf-8")
    assert not common.run_with_environ(client, common.enabled)


# --- T92, H1: one path for every process, whatever its `LOCAL_DELEGATE_LOG_DIR` ------------------


@pytest.mark.parametrize("reader_log_dir", [None, "daemon-logs", "other-logs"])
def test_off_from_one_environment_is_seen_from_another(data_dir, tmp_path, reader_log_dir):
    """The terminal runs `off` with its `LOG_DIR`; the daemon, the hooks and `doctor` may have
    another one, and still see it. With the path in `LOG_DIR` (before T92) the readers with a
    different `LOCAL_DELEGATE_LOG_DIR` stayed on: that is the control."""
    reader = dict(os.environ)
    if reader_log_dir is None:
        reader.pop("LOCAL_DELEGATE_LOG_DIR", None)
    else:
        reader["LOCAL_DELEGATE_LOG_DIR"] = str(tmp_path / reader_log_dir)
    _run_cli("off")
    assert switch.is_off(reader)
    assert read_switch.delegation_off(reader)
    assert common.delegation_off(reader)
    assert switch.path(reader) == switch.path()
    _run_cli("on")
    assert not switch.is_off(reader) and not common.delegation_off(reader)


def test_on_deletes_an_old_copy_in_log_dir_and_doctor_warns_about_it(
    data_dir, tmp_path, monkeypatch
):
    """A copy left in a `LOG_DIR` that is not the default folder no longer counts: `doctor` says
    so, and `on` deletes it."""
    logs = tmp_path / "logs"
    monkeypatch.setenv("LOCAL_DELEGATE_LOG_DIR", str(logs))
    monkeypatch.setattr(config, "LOG_DIR", logs)
    old = switch.legacy_path()
    assert old == logs / "delegation-off.json"
    logs.mkdir()
    old.write_text("{}", encoding="utf-8")
    assert not switch.is_off(), "the old copy does not switch anything off"
    ctx = checks.Context(home=tmp_path / "home", log_dir=logs)
    result = checks._probe_delegation_switch(ctx)
    assert result.status == checks.WARN and str(old) in result.detail
    assert "local-delegate on" in result.fix_hint
    _run_cli("on")
    assert not old.exists()
    assert checks._probe_delegation_switch(ctx).status == checks.OK


def _claude_json(home: Path, projects: dict) -> None:
    (home / ".claude.json").write_text(json.dumps({"projects": projects}), encoding="utf-8")


def test_hooks_follow_mcp_disable_of_the_claude_project(tmp_path):
    home = tmp_path / "home"
    home.mkdir()
    project = tmp_path / "proj"
    (project / "sub").mkdir(parents=True)
    key = "USERPROFILE" if os.name == "nt" else "HOME"
    environ = {key: str(home), "LOCAL_DELEGATE_LOG_DIR": str(tmp_path / "d")}
    _claude_json(
        home, {str(project).replace("\\", "/"): {"disabledMcpServers": ["local-delegate"]}}
    )

    assert not common.claude_mcp_disabled(environ), "outside a Claude Code hook it never applies"
    inside = {**environ, "CLAUDE_PROJECT_DIR": str(project)}
    assert common.claude_mcp_disabled(inside)
    assert not common.run_with_environ(inside, common.enabled)
    nested = {**environ, "CLAUDE_PROJECT_DIR": str(project / "sub")}
    assert common.claude_mcp_disabled(nested), "the nearest ancestor with an entry decides"

    # Each hook is its own process, so each one reads the file afresh: so does this test.
    common._CLAUDE_JSON_CACHE.clear()
    _claude_json(home, {str(project): {"disabledMcpServers": ["other"]}})
    assert not common.claude_mcp_disabled(inside)
    common._CLAUDE_JSON_CACHE.clear()
    _claude_json(home, {str(project): {"disabledMcpjsonServers": ["local-delegate"]}})
    assert common.claude_mcp_disabled(inside)


# --- Read hook layer and the classifier the mod asks ---------------------------------------------


def test_a_claude_json_above_the_size_cap_is_not_read(tmp_path, monkeypatch):
    """T92, H9: a hook does not parse a `~/.claude.json` above the cap, and then `/mcp` of the
    project is not applied. The control: the same file under the cap disables the server."""
    home = tmp_path / "home"
    project = tmp_path / "proj"
    key = "USERPROFILE" if os.name == "nt" else "HOME"
    environ = {key: str(home), "CLAUDE_PROJECT_DIR": str(project)}
    home.mkdir()
    _claude_json(home, {str(project): {"disabledMcpServers": ["local-delegate"]}})
    assert common.claude_mcp_disabled(environ), "control: under the cap it is read"
    # The mod carries the same cap.
    assert common.CLAUDE_JSON_MAX_BYTES == 8 * 1024 * 1024
    source = (MOD_DIR / "common.js").read_text(encoding="utf-8")
    assert "CLAUDE_JSON_MAX_BYTES = 8 * 1024 * 1024" in source
    size = (home / ".claude.json").stat().st_size
    monkeypatch.setattr(common, "CLAUDE_JSON_MAX_BYTES", size - 1)
    assert not common.claude_mcp_disabled(environ)


def test_the_read_layer_and_the_classifier_follow_the_switch(data_dir, monkeypatch):
    environ = {**os.environ, "LD_HOOK_READ_ENABLED": "1"}
    assert read_switch.enabled(environ=environ)
    assert read_switch.enabled([read_switch.ENABLED_FLAG], environ=environ)
    payload = {"tool_name": "Read", "tool_input": {"file_path": str(data_dir / "x.log")}}
    before = json.loads(hook_classify.classify_text(payload, environ))["read_switch"]
    assert before != "inactive"

    _run_cli("off")
    assert not read_switch.enabled(environ=environ)
    assert not read_switch.enabled([read_switch.ENABLED_FLAG], environ=environ)
    assert json.loads(hook_classify.classify_text(payload, environ))["read_switch"] == "inactive"


# --- Server --------------------------------------------------------------------------------------


@pytest.fixture
def backend(monkeypatch, data_dir):
    monkeypatch.setattr(config, "USAGE_LOG", data_dir / "usage.jsonl")
    monkeypatch.setattr(config, "BASE_URL", "http://test-backend/v1")
    monkeypatch.setattr(config, "FALLBACK", False)
    monkeypatch.setattr(config, "COOLDOWN", False)
    return data_dir


def _ok() -> httpx2.Response:
    return httpx2.Response(
        200, json={"choices": [{"message": {"content": "resumen"}, "finish_reason": "stop"}]}
    )


@backend_mock.mock
def test_server_answers_without_delegating_when_off(backend):
    route = backend_mock.post(CHAT).mock(return_value=_ok())
    assert server.local_summarize(text="un texto corto", max_words=20) == "resumen"
    assert route.call_count == 1

    _run_cli("off")
    text = server.local_summarize(text="un texto corto", max_words=20)
    assert text.startswith(server.ERROR_PREFIX) and "local-delegate on" in text
    assert route.call_count == 1, "no backend call while off"
    status = server.local_status()
    assert "APAGADA" in status

    _run_cli("on")
    assert server.local_summarize(text="un texto corto", max_words=20) == "resumen"
    assert "Delegación: encendida" in server.local_status()


@backend_mock.mock
@pytest.mark.parametrize(
    ("client", "blocked"), [("claude-code", True), ("codex-mcp-client", False)]
)
def test_server_follows_the_disabled_plugin_only_for_claude_code(
    backend, tmp_path, client, blocked
):
    route = backend_mock.post(CHAT).mock(return_value=_ok())
    settings = tmp_path / "home" / ".claude" / "settings.json"
    settings.parent.mkdir(parents=True)
    settings.write_text(json.dumps({"enabledPlugins": {switch.PLUGIN_ID: False}}), encoding="utf-8")
    token = clients._CURRENT_CLIENT.set(client)
    try:
        text = server.local_summarize(text="un texto corto", max_words=20)
        status = server.local_status()
    finally:
        clients._CURRENT_CLIENT.reset(token)
    if blocked:
        assert "/plugin" in text and route.call_count == 0
        assert "plugin está desactivado" in status
    else:
        assert text == "resumen" and route.call_count == 1

    settings.write_text(json.dumps({"enabledPlugins": {switch.PLUGIN_ID: True}}), encoding="utf-8")
    assert switch.off_reason("claude-code") is None


@pytest.mark.parametrize(
    ("user", "project", "local", "disabled"),
    [
        (None, False, None, True),
        (None, None, False, True),
        (False, True, None, False),
        (False, None, True, False),
        (None, True, False, True),
        (False, None, None, True),
        (None, None, None, False),
    ],
)
def test_plugin_disabled_follows_the_project_settings_too(
    data_dir, tmp_path, monkeypatch, user, project, local, disabled
):
    """T92, H7: `/plugin` may disable the plugin in the project's `.claude/settings*.json`; the most
    specific file that says something decides (local, then project, then user). Before T92 only
    the user's file counted: the first two rows were «enabled» and the next two «disabled»."""
    folder = tmp_path / "proj"
    monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(folder))
    for value, target in (
        (user, tmp_path / "home" / ".claude" / "settings.json"),
        (project, folder / ".claude" / "settings.json"),
        (local, folder / ".claude" / "settings.local.json"),
    ):
        if value is None:
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps({"enabledPlugins": {switch.PLUGIN_ID: value}}), "utf-8")
    assert switch.plugin_disabled() is disabled
    assert (switch.off_reason("claude-code") == switch.REASON_PLUGIN) is disabled


def test_server_texts_exist_in_english(backend):
    _run_cli("off")
    with i18n.override("en"):
        assert "switched off on purpose" in server._delegation_off_text()
        assert "Delegation: OFF" in server._describe_switch()


# --- doctor --------------------------------------------------------------------------------------


def test_doctor_shows_the_switch(data_dir, tmp_path):
    ctx = checks.Context(home=tmp_path / "home", log_dir=data_dir)
    assert checks._probe_delegation_switch(ctx).status == checks.OK
    _run_cli("off")
    result = checks._probe_delegation_switch(ctx)
    assert result.status == checks.WARN
    assert switch.since() in result.detail and "local-delegate on" in result.fix_hint
    _run_cli("on")
    assert checks._probe_delegation_switch(ctx).status == checks.OK


# --- Mod (common.js with node): the same answers as the Python ------------------------------------

NODE = shutil.which("node")

HARNESS = r"""
import { delegationMcpDisabled, delegationOff, delegationOffPath } from '__COMMON__'

const input = JSON.parse(process.argv[2])
const files = new Map(Object.entries(input.files || {}))
const norm = p => p.replace(/\\/g, '/').toLowerCase()
const $ = {
  env: { get: async name => input.env[name] },
  fs: {
    exists: async p => [...files.keys()].some(k => norm(k) === norm(p)),
    stat: async p => {
      const hit = [...files.keys()].find(k => norm(k) === norm(p))
      if (!hit) throw new Error('ENOENT')
      return { kind: 'file', size: files.get(hit).length, mtimeMs: 1, isLink: false }
    },
    read: async p => files.get([...files.keys()].find(k => norm(k) === norm(p))),
  },
}
const vars = {
  localAppData: input.env.LOCALAPPDATA || null,
  profile: input.env.USERPROFILE || null,
  home: input.env.HOME || null,
  xdg: input.env.XDG_DATA_HOME || null,
}
console.log(JSON.stringify({
  path: delegationOffPath(vars),
  off: await delegationOff($, input.cwd),
  mcp: input.cases.map(c => delegationMcpDisabled(input.claude, c, input.windows)),
}))
"""


def _node(payload: dict, tmp_path: Path) -> dict:
    script = tmp_path / "harness.mjs"
    script.write_text(
        HARNESS.replace("__COMMON__", (MOD_DIR / "common.js").as_uri()), encoding="utf-8"
    )
    done = subprocess.run(
        [NODE, str(script), json.dumps(payload)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=60,
        check=False,
    )
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


def _norm(path: str) -> str:
    return os.path.normcase(os.path.normpath(path))


@pytest.mark.skipif(NODE is None, reason="node is not installed")
@pytest.mark.parametrize("variant", ["default", "explicit"])
def test_mod_and_python_agree(tmp_path, variant):
    home = tmp_path / "home"
    project = tmp_path / "proj"
    key = "USERPROFILE" if os.name == "nt" else "HOME"
    env = {key: str(home)}
    if variant == "explicit":
        # T92, H1: a `LOCAL_DELEGATE_LOG_DIR` never moves the switch, in the mod either.
        env["LOCAL_DELEGATE_LOG_DIR"] = str(tmp_path / "data")
    if os.name == "nt" and variant == "default":
        env["LOCALAPPDATA"] = str(tmp_path / "lad")
    python_path = read_switch.delegation_off_path(env)
    assert python_path.parent != tmp_path / "data"
    claude = {
        "projects": {
            str(project).replace("\\", "/"): {"disabledMcpServers": ["local-delegate"]},
            str(tmp_path / "other"): {"disabledMcpServers": []},
        }
    }
    cases = [str(project), str(project / "a" / "b"), str(tmp_path / "other" / "x"), str(tmp_path)]
    windows = os.name == "nt"
    switch_file = str(python_path)
    if sys.platform == "darwin" and not str(home).startswith("/Users/"):
        # The mod has no platform noun: it tells macOS by a HOME of `/Users/<account>`, and the
        # suite's HOME lives under `/private/var/folders`. The path agreement is checked with a
        # macOS HOME (pure, nothing on disk); the rest of the test uses the mod's own path.
        probe = {"HOME": "/Users/probe"}
        if variant == "explicit":
            probe["LOCAL_DELEGATE_LOG_DIR"] = env["LOCAL_DELEGATE_LOG_DIR"]
        mac = _node(
            {"env": probe, "files": {}, "cwd": str(project), "cases": [], "claude": {}},
            tmp_path,
        )
        assert mac["path"] == str(read_switch.delegation_off_path(probe))
        switch_file = _node(
            {"env": env, "files": {}, "cwd": str(project), "cases": [], "claude": {}},
            tmp_path,
        )["path"]

    # Off: the switch file is there.
    out = _node(
        {
            "env": env,
            "files": {switch_file: "{}"},
            "cwd": str(project),
            "cases": cases,
            "claude": claude,
            "windows": windows,
        },
        tmp_path,
    )
    assert _norm(out["path"]) == _norm(switch_file)
    assert out["off"] == "switch"

    # On, with `/mcp` disabling our server in the project: the mod says so, as the hooks do.
    claude_json = str(home / ".claude.json")
    out = _node(
        {
            "env": env,
            "files": {claude_json: json.dumps(claude)},
            "cwd": str(project),
            "cases": cases,
            "claude": claude,
            "windows": windows,
        },
        tmp_path,
    )
    assert out["off"] == "mcp_disabled"
    home.mkdir(exist_ok=True)
    (home / ".claude.json").write_text(json.dumps(claude), encoding="utf-8")
    python = [
        common.claude_mcp_disabled({key: str(home), "CLAUDE_PROJECT_DIR": case}) for case in cases
    ]
    assert out["mcp"] == python == [True, True, False, False]

    # On, nothing disabled.
    out = _node(
        {
            "env": env,
            "files": {},
            "cwd": str(project),
            "cases": [],
            "claude": {},
            "windows": windows,
        },
        tmp_path,
    )
    assert out["off"] is None
