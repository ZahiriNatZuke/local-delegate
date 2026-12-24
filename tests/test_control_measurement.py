"""`scripts/control_measurement.py` (REQ-009 and REQ-011): the four-arm bench.

Nothing here launches `claude` or the installer: both are replaced, and the "real" profile is a
fake HOME in `tmp_path`.
"""

from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))


def _load(name: str):
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, SCRIPTS / f"{name}.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


bench = _load("_claude_bench")
cm = _load("control_measurement")


@pytest.fixture
def real_home(tmp_path, monkeypatch) -> Path:
    home = tmp_path / "real"
    (home / ".claude").mkdir(parents=True)
    (home / ".claude.json").write_text('{"mcpServers": {"x": 1}}', encoding="utf-8")
    (home / ".claude" / "settings.json").write_text("{}", encoding="utf-8")
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: home))
    monkeypatch.delenv("CLAUDE_CONFIG_DIR", raising=False)
    monkeypatch.setattr(cm, "contaminating_ancestors", lambda root: [])
    return home


class _Installer:
    """Writes in the profile of the child environment what a default install leaves there."""

    def __init__(
        self,
        touch: Path | None = None,
        plugin: bool = True,
        content: str = '{"mcpServers": {}}',
    ) -> None:
        self.calls: list[tuple[list[str], dict]] = []
        self.touch = touch
        self.content = content
        self.plugin = plugin

    def __call__(self, argv: list[str], env: dict[str, str]):
        self.calls.append((argv, env))
        if self.touch:
            self.touch.write_text(self.content, encoding="utf-8")
        if "--dry-run" not in argv:
            config = Path(env["CLAUDE_CONFIG_DIR"])
            settings = {"enabledPlugins": {cm.PLUGIN_ID: self.plugin}}
            (config / "settings.json").write_text(json.dumps(settings), encoding="utf-8")
            (config / ".claude.json").write_text(
                '{"mcpServers": {"local-delegate": {}}}', encoding="utf-8"
            )
            if "--no-memory" not in argv:
                (config / "CLAUDE.md").write_text("local-delegate block", encoding="utf-8")
        return subprocess.CompletedProcess(argv, 0, "", "")


# --- Profiles and guard --------------------------------------------------------------------------


def test_the_environment_of_an_arm_points_nowhere_near_the_real_profile(tmp_path):
    environ = {
        "USERPROFILE": "C:/real",
        "CLAUDECODE": "1",
        "CLAUDE_CODE_SESSION_ID": "x",
        "ANTHROPIC_API_KEY": "k",
        "LOCAL_DELEGATE_LOG": "C:/real/usage.jsonl",
        "LOCAL_DELEGATE_BASE_URL": "http://backend",
    }
    env = cm.arm_env(tmp_path, "default", environ)
    for name in ("HOME", "USERPROFILE", "APPDATA", "LOCALAPPDATA", "CLAUDE_CONFIG_DIR"):
        assert str(tmp_path) in env[name], name
    assert str(tmp_path) in env["LOCAL_DELEGATE_LOG_DIR"]
    assert not {"CLAUDECODE", "CLAUDE_CODE_SESSION_ID", "ANTHROPIC_API_KEY"} & env.keys()
    assert "LOCAL_DELEGATE_LOG" not in env
    assert env["LOCAL_DELEGATE_BASE_URL"] == "http://backend"  # what the MCP needs is inherited


def test_each_arm_installs_what_it_says(tmp_path, real_home, monkeypatch):
    installer = _Installer()
    monkeypatch.setattr(cm, "run_installer", installer)
    root = tmp_path / "bench"
    cm.setup(root, ["ld"], dry_run=False)
    argvs = {Path(env["CLAUDE_CONFIG_DIR"]).parts[-3]: argv for argv, env in installer.calls}
    assert argvs["default"] == ["ld", "install", "--clients", "claude"]
    assert argvs["no_pinned"] == argvs["default"]
    assert argvs["no_memory"] == [*argvs["default"], "--no-memory"]
    assert "control" not in argvs
    assert all(cm.installed_problems(root, arm) == [] for arm in cm.ARMS)
    settings = cm._read_json(cm.arm_dir(root, "no_pinned") / "home" / ".claude" / "settings.json")
    assert settings["pluginConfigs"][cm.PLUGIN_ID]["options"]["pinned_tools"] == []
    cm.setup(root, ["ld"], dry_run=False)
    assert len(installer.calls) == 3, "an arm already installed is not installed again"


def test_an_install_without_the_plugin_stops_before_spending(tmp_path, real_home, monkeypatch):
    monkeypatch.setattr(cm, "run_installer", _Installer(plugin=False))
    with pytest.raises(cm.BenchError, match="plugin"):
        cm.setup(tmp_path / "bench", ["ld"], dry_run=False)


@pytest.mark.parametrize("name", [".claude.json", ".claude/settings.json"])
def test_a_change_in_the_real_profile_aborts(tmp_path, real_home, monkeypatch, capsys, name):
    monkeypatch.setattr(cm, "run_installer", _Installer(touch=real_home / name))
    args = ["--bench", str(tmp_path / "bench"), "--install-command", "ld", "--dry-run"]
    assert cm.main(args) == 1
    assert "perfil real" in capsys.readouterr().err


def test_other_changes_of_an_open_session_are_not_an_error(tmp_path, real_home, monkeypatch):
    """Any open Claude Code session rewrites `~/.claude.json`; only MCP, hooks and plugins count."""
    same_servers = '{"mcpServers": {"x": 1}, "numStartups": 7, "projects": {"p": {"history": [1]}}}'
    installer = _Installer(touch=real_home / ".claude.json", content=same_servers)
    monkeypatch.setattr(cm, "run_installer", installer)
    args = ["--bench", str(tmp_path / "bench"), "--install-command", "ld", "--dry-run"]
    assert cm.main(args) == 0


def test_an_mcp_server_added_to_a_project_of_the_real_profile_aborts(
    tmp_path, real_home, monkeypatch, capsys
):
    changed = '{"mcpServers": {"x": 1}, "projects": {"p": {"mcpServers": {"local-delegate": {}}}}}'
    installer = _Installer(touch=real_home / ".claude.json", content=changed)
    monkeypatch.setattr(cm, "run_installer", installer)
    args = ["--bench", str(tmp_path / "bench"), "--install-command", "ld", "--dry-run"]
    assert cm.main(args) == 1
    assert "projects.mcpServers" in capsys.readouterr().err


def test_dry_run_mounts_the_bench_and_estimates(tmp_path, real_home, monkeypatch, capsys):
    installer = _Installer()
    monkeypatch.setattr(cm, "run_installer", installer)
    monkeypatch.setattr(bench, "run", lambda *a, **k: pytest.fail("claude was launched"))
    root = tmp_path / "bench"
    assert cm.main(["--bench", str(root), "--install-command", "ld", "--dry-run"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert (data["runs"], data["total_usd"]) == (60, 27.0)
    assert all("--dry-run" in argv for argv, _ in installer.calls)
    files = sorted((root / "work" / "default").glob("*/*"))
    assert len(files) == 15
    assert all(f.stat().st_size >= cm.DOCUMENT_BYTES for f in files)


def test_a_bench_inside_the_repo_is_refused(real_home):
    with pytest.raises(SystemExit):
        cm.main(["--bench", str(cm.ROOT / "x"), "--dry-run"])


def test_memory_files_above_the_bench_are_found(tmp_path):
    (tmp_path / ".claude").mkdir()
    (tmp_path / ".claude" / "CLAUDE.md").write_text("m", encoding="utf-8")
    assert tmp_path / ".claude/CLAUDE.md" in cm.contaminating_ancestors(tmp_path / "bench")


def test_login_help_gives_each_profile_and_copies_nothing(tmp_path, real_home, capsys):
    root = tmp_path / "bench"
    assert cm.main(["--bench", str(root), "--login-help"]) == 0
    out = capsys.readouterr().out
    assert out.count("claude auth login") == 4
    # The sign-in opens the browser: nothing but the config folder may be redirected for it.
    for name in ("$env:HOME", "$env:USERPROFILE", "$env:APPDATA", "$env:LOCALAPPDATA"):
        assert name not in out
    assert out.count("$env:CLAUDE_CONFIG_DIR") == 4
    for arm in cm.ARMS:
        assert str(cm.arm_dir(root.resolve(), arm) / "home" / ".claude") in out
    assert not list(root.rglob(".credentials.json"))


def test_the_tasks_are_big_and_carry_the_figure_once(tmp_path):
    assert len(cm.tasks()) == 15
    for task in cm.tasks()[:3]:
        _folder, file, value = cm.make_task(tmp_path, "default", task, 1)
        text = file.read_text(encoding="utf-8")
        assert (
            len(text) >= cm.DOCUMENT_BYTES
            and text.count(f" {value}.") + text.count(f" {value}\n") == 1
        )
        other = cm.make_task(tmp_path, "control", task, 1)[1].read_text(encoding="utf-8")
        assert other == text, "the four arms read the same document"
        question = cm.adoption.question(file, task["style"]).lower().replace(str(file).lower(), "")
        assert "deleg" not in question and "local" not in question


def test_mcp_command_keeps_windows_paths_and_takes_json():
    assert bench.parse_mcp_command('pwsh -File "C:\\a b\\run.ps1"') == [
        "pwsh",
        "-File",
        "C:\\a b\\run.ps1",
    ]
    assert bench.parse_mcp_command('["x", "y z"]') == ["x", "y z"]
    with pytest.raises(ValueError):
        bench.parse_mcp_command("  ")


# --- The run loop, with the launch replaced ------------------------------------------------------


class _Claude:
    """A fake `claude -p`: writes the usage row of the arm and returns a transcript."""

    def __init__(self, root: Path, *, broken: set[str] = frozenset(), pinned_wrong=False) -> None:
        self.root = root
        self.calls: list[dict] = []
        self.sessions: dict[str, tuple[str, Path]] = {}
        self.broken = broken
        self.pinned_wrong = pinned_wrong

    def run(self, prompt, cwd, settings, **kw):
        arm = Path(kw["env"]["CLAUDE_CONFIG_DIR"]).parts[-3]
        session = f"s{len(self.calls)}"
        self.calls.append({"arm": arm, "cwd": cwd, "prompt": prompt, **kw})
        self.sessions[session] = (arm, cwd)
        if arm in self.broken:
            return bench.Run("", "", 0.1, "a", "b", error="api")
        with_ld = arm != "control"
        files = list(cwd.glob("*.md")) + list(cwd.glob("*.log"))
        if with_ld and files:
            row = {
                "tool": "local_summarize",
                "caller_session_key": cm.hook_common.session_key(session),
            }
            log = Path(kw["env"]["LOCAL_DELEGATE_LOG_DIR"]) / "usage-202612.jsonl"
            with log.open("a", encoding="utf-8") as f:
                f.write(json.dumps(row) + "\n")
        value = ""
        if files:
            text = files[0].read_text(encoding="utf-8")
            value = text.split("fijado en ")[1][:3]
        init = {
            "tools": ["Read", "mcp__local-delegate__local_summarize"] if with_ld else ["Read"],
            "plugins": [{"name": "local-delegate"}] if with_ld else [],
        }
        usage = {"m": {"inputTokens": 10, "outputTokens": 2, "cacheReadInputTokens": 3}}
        return bench.Run(session, f"umbral {value}", 0.2, "a", "b", model_usage=usage, init=init)

    def read_transcript(self, cwd, session, **kw):
        arm, folder = self.sessions[session]
        deferred = arm in ("no_pinned", "control") or self.pinned_wrong
        names = [bench.TOOL_PRINCIPAL] if deferred else ["WebFetch"]
        events = [{"attachment": {"type": "deferred_tools_delta", "addedNames": names}}]
        files = list(folder.glob("*.md")) + list(folder.glob("*.log"))
        if arm == "control" and files:
            use = {"type": "tool_use", "id": "r", "name": "Read"}
            use["input"] = {"file_path": str(files[0])}
            events.append({"message": {"content": [use]}})
        return events


def _wire(monkeypatch, fake: _Claude, installer: _Installer | None = None) -> None:
    monkeypatch.setattr(cm, "run_installer", installer or _Installer())
    monkeypatch.setattr(bench, "run", fake.run)
    monkeypatch.setattr(bench, "read_transcript", fake.read_transcript)


def _main(root: Path, *extra: str) -> int:
    return cm.main(["--bench", str(root), "--install-command", "ld", "--yes", *extra])


def _rows(root: Path) -> list[dict]:
    return [json.loads(x) for x in (root / "results.jsonl").read_text("utf-8").splitlines()]


def test_a_full_run_saves_only_ids_and_metrics(tmp_path, real_home, monkeypatch, capsys):
    root = tmp_path / "bench"
    fake = _Claude(root)
    _wire(monkeypatch, fake)
    assert _main(root, "--mcp-command", "launcher --flag") == 0
    rows = _rows(root)
    assert len(rows) == 60 and all(r["valid"] for r in rows)
    by_arm = {a: [r for r in rows if r["arm"] == a] for a in cm.ARMS}
    assert not any(r["delegated"] for r in by_arm["control"])
    assert not any(r["correct"] for r in by_arm["control"])  # it read the file itself
    assert all(r["answer_ok"] for r in by_arm["control"])
    assert all(r["delegated"] and r["correct"] for r in by_arm["default"])
    assert by_arm["default"][0]["input_tokens"] == 10
    saved = (root / "results.jsonl").read_text("utf-8")
    assert str(tmp_path) not in saved and "umbral" not in saved and "notes.md" not in saved
    for call in fake.calls:
        config = json.loads(Path(call["mcp_config"]).read_text("utf-8"))["mcpServers"]
        if call["arm"] == "control":
            assert config == {}
        else:
            assert config["local-delegate"]["command"] == "launcher"
            assert config["local-delegate"]["args"] == ["--flag"]
        assert str(root) in call["env"]["USERPROFILE"]
    assert '"claude_md_block"' in capsys.readouterr().out


def test_resume_repeats_only_what_has_no_valid_row(tmp_path, real_home, monkeypatch):
    root = tmp_path / "bench"
    _wire(monkeypatch, _Claude(root))
    first = _Claude(root, broken={"no_memory"})
    _wire(monkeypatch, first)
    monkeypatch.setattr(cm, "check_arms", lambda *a: None)
    assert _main(root) == 0
    assert sum(not r["valid"] for r in _rows(root)) == 15
    assert _rows(root)[0].keys() >= {"arm", "task", "valid"}
    again = _Claude(root)
    _wire(monkeypatch, again)
    assert _main(root) == 1, "without --resume an existing results.jsonl is not mixed"
    assert _main(root, "--resume") == 0
    assert {c["arm"] for c in again.calls} == {"no_memory"} and len(again.calls) == 15
    assert len(cm.read_rows(root / "results.jsonl")) == 60


def test_a_session_that_does_not_match_its_arm_is_caught_before_the_runs(
    tmp_path, real_home, monkeypatch, capsys
):
    root = tmp_path / "bench"
    fake = _Claude(root, pinned_wrong=True)
    _wire(monkeypatch, fake)
    assert _main(root) == 1
    assert "pinned_tools" in capsys.readouterr().err
    assert len(fake.calls) == 4 and not (root / "results.jsonl").exists()


def test_check_auth_makes_one_call_per_arm(tmp_path, real_home, monkeypatch):
    root = tmp_path / "bench"
    fake = _Claude(root)
    _wire(monkeypatch, fake)
    assert _main(root, "--check-auth") == 0
    assert [c["arm"] for c in fake.calls] == list(cm.ARMS)


def test_delegated_needs_a_local_row_of_this_session():
    key = cm.hook_common.session_key("mine")
    assert cm.delegated([{"tool": "local_extract", "caller_session_key": key}], "mine")
    assert cm.delegated([{"tool": "local_extract"}], "mine")
    assert not cm.delegated([{"tool": "local_extract", "caller_session_key": "other"}], "mine")
    assert not cm.delegated([{"tool": "local_status"}, {"tool": "Read"}], "mine")


def test_a_read_the_mod_summarized_did_not_bring_the_file(tmp_path):
    file = tmp_path / "notes.md"
    header = "1\tSummary of `x` made by the local model of `local-delegate` (not literal)."
    use = {"type": "tool_use", "id": "a", "name": "Read", "input": {"file_path": str(file)}}
    result = {"type": "tool_result", "tool_use_id": "a", "content": header}
    events = [
        {"attachment": {"type": "deferred_tools_delta", "addedNames": []}},
        {"message": {"content": [use]}},
        {"message": {"content": [result]}},
    ]
    assert bench.analyze(events, file)["content_in_context"] is True  # control
    assert bench.analyze(cm.without_mod_summaries(events), file)["content_in_context"] is False


# --- Verdict -------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("counts", "expected"),
    [
        # default_valid, without_valid, default_delegated, without_delegated, default_ok, without_ok
        ((15, 15, 10, 10, 8, 8), "remove"),
        ((15, 15, 10, 9, 8, 8), "remove"),  # drops exactly one
        ((15, 15, 10, 8, 8, 8), "keep"),  # drops two
        ((15, 15, 10, 12, 8, 9), "remove"),  # goes up
        ((15, 15, 10, 10, 8, 7), "keep"),  # fewer correct ones
        ((15, 11, 10, 10, 8, 8), "inconclusive"),
        ((11, 15, 10, 10, 8, 8), "inconclusive"),
        ((12, 12, 10, 9, 8, 8), "remove"),
        ((15, 11, 10, 0, 8, 0), "inconclusive"),
    ],
)
def test_the_rule_of_req_011(counts, expected):
    names = (
        "default_valid",
        "without_valid",
        "default_delegated",
        "without_delegated",
        "default_correct",
        "without_correct",
    )
    assert cm.decide(**dict(zip(names, counts, strict=True))) == expected


def _row(arm, task, delegated, correct=True, valid=True, cost=1.0):
    return {
        "arm": arm,
        "task": task,
        "valid": valid,
        "delegated": delegated,
        "correct": correct,
        "answer_ok": correct,
        "cost_usd": cost,
        "input_tokens": 100,
        "output_tokens": 10,
        "cache_read_tokens": 0,
        "cache_write_tokens": 0,
    }


def test_each_piece_is_compared_with_default_on_the_tasks_valid_in_both():
    ids = [t["id"] for t in cm.tasks()]
    rows = [_row("default", t, True, cost=0.5) for t in ids]
    rows += [_row("control", t, False) for t in ids]
    # no_pinned: 13 valid, all delegated; its two invalid runs are not a drop.
    rows += [_row("no_pinned", t, True, valid=i > 1) for i, t in enumerate(ids)]
    rows += [_row("no_memory", t, i > 2) for i, t in enumerate(ids)]
    report = cm.report(rows)
    assert report["pinned_tools"]["verdict"] == "remove"
    assert report["pinned_tools"]["paired_tasks"] == 13
    assert report["claude_md_block"]["verdict"] == "keep"
    assert report["arms"]["no_pinned"]["valid_runs"] == 13
    assert report["arms"]["default"]["tasks_delegated"] == 15
    assert report["default_vs_control"]["cost_usd"]["saved_share"] == 0.5


def test_report_only_reads_the_last_row_of_each_run(tmp_path, capsys):
    results = tmp_path / "results.jsonl"
    rows = [_row("default", "t01", False, valid=False), _row("default", "t01", True)]
    results.write_text("\n".join(json.dumps(r) for r in rows), encoding="utf-8")
    assert cm.main(["--report-only", str(results)]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["arms"]["default"]["valid_runs"] == 1
    assert data["pinned_tools"]["verdict"] == "inconclusive"
