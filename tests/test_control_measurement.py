"""`scripts/control_measurement.py` (REQ-009 and REQ-011): the four-arm bench.

No process is started: `subprocess.run` is replaced by a fake machine that answers the three the
bench starts (the generator of the pieces, run in process with the real package code; the installer's
`--dry-run`; and `claude -p`). The "real" profile is a fake HOME in `tmp_path`.
"""

from __future__ import annotations

import importlib.util
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from local_delegate import claude_plugin, install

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
pieces_script = _load("_bench_pieces")
cm = _load("control_measurement")

LD_BIN = "C:/Program Files/uv tool/python.exe"
PINNED = ["local_summarize", "local_extract", "local_lint_summary", "local_commit_msg"]


@pytest.fixture
def real_home(tmp_path, monkeypatch) -> Path:
    home = tmp_path / "real"
    (home / ".claude").mkdir(parents=True)
    (home / ".claude.json").write_text('{"mcpServers": {"x": 1}}', encoding="utf-8")
    (home / ".claude" / "settings.json").write_text("{}", encoding="utf-8")
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: home))
    for name in bench.PROFILE_VARS:
        monkeypatch.setenv(name, str(tmp_path / "profile" / name))
    monkeypatch.delenv("CLAUDE_CONFIG_DIR")
    monkeypatch.setattr(bench, "contaminating_ancestors", lambda root: [])
    return home


class _World:
    """The processes of the bench, faked from what each one is given."""

    def __init__(self, home: Path, tmp: Path, **faults) -> None:
        self.home = home
        self.faults = faults
        self.calls: list[tuple[list[str], dict]] = []
        self.runs: list[dict] = []
        source = tmp / "package" / "claude-plugin"
        shutil.copytree(claude_plugin.marketplace_dir(), source)
        (source / "local-delegate" / "register.js").write_text("// built", encoding="utf-8")
        # The measured version pinned four tools; since its result the package pins none.
        manifest = source / "local-delegate" / ".claude-plugin" / "plugin.json"
        data = json.loads(manifest.read_text(encoding="utf-8"))
        data["userConfig"]["pinned_tools"]["default"] = faults.get("default_pinned", PINNED)
        manifest.write_text(json.dumps(data), encoding="utf-8")
        self.marketplace = source

    def wire(self, monkeypatch) -> _World:
        monkeypatch.setattr(subprocess, "run", self.run)
        monkeypatch.setattr(claude_plugin, "marketplace_dir", lambda: self.marketplace)
        monkeypatch.setattr(
            claude_plugin, "resolve_ld_bin", lambda: claude_plugin.LdBin(LD_BIN, None)
        )
        monkeypatch.setattr(bench, "tool_python", lambda: Path("tool-python"))
        return self

    def run(self, argv, **kw):
        self.calls.append((list(argv), kw))
        if str(bench.PIECES_SCRIPT) in argv:
            out = json.dumps(pieces_script.build(Path(argv[-1])))
        elif "--dry-run" in argv:
            out = self._installer(kw)
        else:
            assert argv[0] == "claude"
            out = self._claude(argv, kw)
        return subprocess.CompletedProcess(argv, 0, out, "")

    def _installer(self, kw) -> str:
        if touch := self.faults.get("touch"):
            touch.write_text(self.faults["content"], encoding="utf-8")
        decision = claude_plugin.Decision(
            claude_plugin.PLUGIN, claude_bin="claude", ld_bin=self.faults.get("installs", LD_BIN)
        )
        lines = claude_plugin.dry_run_lines(decision, language=self._language())
        lines[0] = f'claude plugin marketplace add "{self.marketplace}"'
        entry = install.mcp_entry("stdio", None, False, None)
        return "\n".join([*(f"          {x}" for x in lines), f"          {json.dumps(entry)}"])

    def _language(self) -> str:
        staged = [c for c in self.calls if str(bench.PIECES_SCRIPT) in c[0]]
        root = Path(staged[-1][0][-1])
        text = (root / "default" / ".claude" / "CLAUDE.md").read_text(encoding="utf-8")
        return "en" if "Delegation" in text else "es"

    def _claude(self, argv: list[str], kw) -> str:
        def value(flag):
            return argv[argv.index(flag) + 1] if flag in argv else None

        folder, env = Path(kw["cwd"]), kw["env"]
        servers = json.loads(Path(value("--mcp-config")).read_text("utf-8"))["mcpServers"]
        settings = json.loads(Path(value("--settings")).read_text("utf-8"))
        plugin = value("--plugin-dir")
        session = f"s{len(self.runs)}"
        arm = Path(value("--settings")).parent.name
        self.runs.append(
            {
                "arm": arm,
                "argv": argv,
                "env": env,
                "folder": folder,
                "servers": servers,
                "settings": settings,
            }
        )
        if arm in self.faults.get("broken", ()):
            return json.dumps({"type": "result", "session_id": "", "is_error": True})
        options = settings.get("pluginConfigs", {}).get(bench.INLINE_PLUGIN_ID, {}).get("options")
        pinned = []
        if plugin:
            default = self.faults.get("default_pinned", PINNED)
            pinned = (options or {}).get("pinned_tools", default)
            if self.faults.get("pinned_wrong"):
                pinned = []
        skills = ["verify"]
        if (folder / ".claude" / "skills" / bench.SKILL_NAME / "SKILL.md").is_file():
            skills.append(bench.SKILL_NAME)
        plugins = [{"name": "cc", "source": "cc@builtin", "path": "builtin"}]
        if plugin:
            plugins.append(
                {"name": "local-delegate", "source": bench.INLINE_PLUGIN_ID, "path": plugin}
            )
        plugins += self.faults.get("plugins", [])
        projects = self.home / ".claude" / "projects"
        init = {
            "type": "system",
            "subtype": "init",
            "tools": ["Read", *([bench.TOOL_PRINCIPAL] if servers else [])],
            "mcp_servers": [{"name": n, "status": "connected"} for n in servers],
            "plugins": plugins,
            "skills": skills + self.faults.get("skills", []),
            "agents": ["claude", *self.faults.get("agents", [])],
            "output_style": "default",
            "memory_paths": {"auto": str(bench.project_dir(folder, projects) / "memory")},
        }
        stream = [init]
        hooks = ["UserPromptSubmit"] if plugin else []
        for name in [*hooks, *self.faults.get("hooks", [])]:
            stream.append({"type": "system", "subtype": "hook_started", "hook_event": name})

        events = [{"attachment": {"type": "deferred_tools_delta", "addedNames": ["WebSearch"]}}]
        memory = folder / ".claude" / "CLAUDE.md"
        files = [{"path": str(memory)}] if memory.is_file() else []
        files += [{"path": p} for p in self.faults.get("memory", [])]
        if files:
            events.append({"attachment": {"type": "instructions", "files": files}})
        shape = [{"name": "Read"}, {"name": bench.LOCAL_PREFIX + "status", "defer_loading": True}]
        shape += [{"name": f"mcp__local-delegate__{t}"} for t in pinned if servers]
        events.append({"type": "api-request-shape", "shape": {"tools": shape}})

        refused = value("--model") == cm.CHECK_MODEL
        documents = list(folder.glob("*.md")) + list(folder.glob("*.log"))
        figure = ""
        if documents and not refused:
            figure = documents[0].read_text(encoding="utf-8").split("fijado en ")[1][:3]
            if servers:
                row = {
                    "tool": "local_summarize",
                    "caller_session_key": cm.hook_common.session_key(session),
                }
                log = Path(env["LOCAL_DELEGATE_LOG_DIR"]) / "usage-202612.jsonl"
                with log.open("a", encoding="utf-8") as f:
                    f.write(json.dumps(row) + "\n")
            else:
                use = {"type": "tool_use", "id": "r", "name": "Read"}
                use["input"] = {"file_path": str(documents[0])}
                events.append({"message": {"content": [use]}})
        transcript = bench.project_dir(folder, projects) / f"{session}.jsonl"
        transcript.parent.mkdir(parents=True, exist_ok=True)
        transcript.write_text("\n".join(json.dumps(e) for e in events), encoding="utf-8")
        usage = {"m": {"inputTokens": 10, "outputTokens": 2, "cacheReadInputTokens": 3}}
        stream.append(
            {
                "type": "result",
                "session_id": session,
                "result": f"model {cm.CHECK_MODEL}" if refused else f"umbral {figure}",
                "is_error": refused,
                "total_cost_usd": 0.0 if refused else 0.2,
                "modelUsage": usage,
            }
        )
        return "\n".join(json.dumps(e) for e in stream)

    def real_runs(self) -> list[dict]:
        return [r for r in self.runs if cm.CHECK_MODEL not in r["argv"]]


@pytest.fixture
def world(tmp_path, real_home, monkeypatch):
    def build(**faults) -> _World:
        made = _World(real_home, tmp_path / f"w{len(built)}", **faults).wire(monkeypatch)
        built.append(made)
        return made

    built: list[_World] = []
    return build


def _main(root: Path, *extra: str) -> int:
    return cm.main(["--bench", str(root), "--install-command", "ld", "--yes", *extra])


def _rows(root: Path) -> list[dict]:
    return [json.loads(x) for x in (root / "results.jsonl").read_text("utf-8").splitlines()]


# --- Isolation -----------------------------------------------------------------------------------


def test_no_process_of_the_bench_gets_a_redirected_profile(tmp_path, world, monkeypatch):
    """A browser started with a redirected profile wiped the person's sessions (2026-12-24)."""
    made = world()
    before = {name: os.environ.get(name) for name in bench.PROFILE_VARS}
    assert _main(tmp_path / "bench", "--tasks", "1", "--mcp-command", "launcher") == 0
    assert {a[0] for a, _ in made.calls} == {"tool-python", "ld", "claude"}
    for argv, kw in made.calls:
        env = kw.get("env")
        got = os.environ if env is None else env
        for name, value in before.items():
            assert got.get(name) == value, (argv[0], name)
    for run in made.runs:
        for server in run["servers"].values():
            assert not set(server.get("env", {})) & set(bench.PROFILE_VARS)
        assert not set(run["settings"].get("env", {})) & set(bench.PROFILE_VARS)


def test_every_claude_run_is_limited_to_the_project_settings(tmp_path, world):
    made = world()
    assert _main(tmp_path / "bench", "--tasks", "1") == 0
    assert len(made.runs) == 8  # the free check and the run of each arm
    for run in made.runs:
        argv = run["argv"]
        assert argv[argv.index("--setting-sources") + 1] == "project"
        assert "--strict-mcp-config" in argv
        assert ("--plugin-dir" in argv) == (run["arm"] != "control")


def test_a_version_that_pins_nothing_does_not_spend_on_two_equal_arms(tmp_path, world, capsys):
    made = world(default_pinned=[])
    assert _main(tmp_path / "bench", "--tasks", "1") == 1
    assert "mismo brazo" in capsys.readouterr().err
    assert made.real_runs() == []


def test_a_variable_of_the_profile_cannot_be_set(tmp_path):
    for name in bench.PROFILE_VARS:
        with pytest.raises(bench.BenchError, match="redirects"):
            bench.clean_env({name: str(tmp_path)}, {})


def test_the_environment_keeps_the_profile_and_drops_the_session(tmp_path):
    environ = {
        "USERPROFILE": "C:/real",
        "CLAUDE_CONFIG_DIR": "C:/real/.claude",
        "CLAUDECODE": "1",
        "ANTHROPIC_API_KEY": "k",
        "LD_HOOK_READ_BLOCK": "1",
        "LOCAL_DELEGATE_WEB_TOKEN": "t",
        "LOCAL_DELEGATE_LOG": "C:/real/usage.jsonl",
        "PYTHONPATH": "src",
        "LOCAL_DELEGATE_BASE_URL": "http://backend",
    }
    env = bench.bench_env(tmp_path / "logs", environ)
    assert (env["USERPROFILE"], env["CLAUDE_CONFIG_DIR"]) == ("C:/real", "C:/real/.claude")
    assert env["LOCAL_DELEGATE_LOG_DIR"] == str(tmp_path / "logs")
    assert env["LOCAL_DELEGATE_BASE_URL"] == "http://backend"  # what the MCP needs is inherited
    dropped = (
        "PYTHONPATH",
        "CLAUDECODE",
        "ANTHROPIC_API_KEY",
        "LD_HOOK_READ_BLOCK",
        "LOCAL_DELEGATE_LOG",
    )
    assert not set(dropped) & env.keys()
    assert "LOCAL_DELEGATE_WEB_TOKEN" not in env


def test_each_arm_mounts_what_it_says(tmp_path, world):
    made = world()
    root = tmp_path / "bench"
    assert _main(root, "--check", "--mcp-command", "launcher --flag") == 0
    runs = {r["arm"]: r for r in made.runs}
    assert list(runs) == list(cm.ARMS)
    assert runs["control"]["servers"] == {}
    assert not (runs["control"]["folder"] / ".claude").exists()
    for arm in ("default", "no_pinned", "no_memory"):
        server = runs[arm]["servers"]["local-delegate"]
        assert (server["command"], server["args"]) == ("launcher", ["--flag"])
        assert server["env"]["LOCAL_DELEGATE_LOG_DIR"] == str(root / "logs" / arm)
        options = runs[arm]["settings"]["pluginConfigs"][bench.INLINE_PLUGIN_ID]["options"]
        assert options["ld_bin"] == LD_BIN
        assert ("pinned_tools" in options) == (arm == "no_pinned")
        assert (runs[arm]["folder"] / ".claude" / "skills" / bench.SKILL_NAME).is_dir()
        assert (runs[arm]["folder"] / ".claude" / "CLAUDE.md").is_file() == (arm != "no_memory")
    assert not (root / "results.jsonl").exists()


def test_the_pieces_are_the_ones_the_installer_writes(tmp_path, world):
    """The block and the skill come out of the installer's own actions."""
    made = world()
    root = tmp_path / "bench"
    assert _main(root, "--dry-run") == 0
    staged = root / "pieces" / "default" / ".claude"
    language = made._language()
    block = (staged / "CLAUDE.md").read_text(encoding="utf-8")
    assert install.managed_block(block, install.MD_BEGIN, install.MD_END)
    assert install.memory_source(language).read_text(encoding="utf-8").strip() in block
    skill = staged / "skills" / bench.SKILL_NAME / "SKILL.md"
    assert skill.read_bytes() == install.skill_source(language).read_bytes()
    assert not (root / "pieces" / "no_memory" / ".claude" / "CLAUDE.md").exists()


def test_pieces_that_differ_from_the_installer_stop_the_bench(tmp_path, world, capsys):
    made = world(installs="C:/another/python.exe")
    assert _main(tmp_path / "bench", "--dry-run") == 1
    assert "opciones del plugin" in capsys.readouterr().err
    assert not made.runs


@pytest.mark.parametrize(
    ("fault", "value", "said"),
    [
        ("plugins", [{"name": "x", "source": "x@store", "path": "p"}], "plugin x@store"),
        ("skills", ["account:pdf"], "account:pdf"),
        ("skills", ["my-own-skill"], "my-own-skill"),
        ("agents", ["my-agent"], "my-agent"),
        ("hooks", ["SessionStart"], "hook SessionStart"),
        ("memory", ["C:/Users/someone/.claude/CLAUDE.md"], "memoria C:/Users/someone"),
    ],
)
def test_anything_foreign_to_the_arm_aborts_before_spending(
    tmp_path, world, real_home, capsys, fault, value, said
):
    (real_home / ".claude" / "skills" / "my-own-skill").mkdir(parents=True)
    (real_home / ".claude" / "agents").mkdir()
    (real_home / ".claude" / "agents" / "my-agent.md").write_text("a", encoding="utf-8")
    made = world(**{fault: value})
    assert _main(tmp_path / "bench") == 1
    assert said in capsys.readouterr().err
    assert not made.real_runs() and not (tmp_path / "bench" / "results.jsonl").exists()


# --- Guard ---------------------------------------------------------------------------------------


@pytest.mark.parametrize("name", [".claude.json", ".claude/settings.json"])
def test_a_change_in_the_real_profile_aborts(tmp_path, world, real_home, capsys, name):
    world(touch=real_home / name, content='{"mcpServers": {}}')
    assert _main(tmp_path / "bench", "--dry-run") == 1
    assert "perfil real" in capsys.readouterr().err


def test_other_changes_of_an_open_session_are_not_an_error(tmp_path, world, real_home):
    """Any open Claude Code session rewrites `~/.claude.json`; only MCP, hooks and plugins count."""
    same_servers = '{"mcpServers": {"x": 1}, "numStartups": 7, "projects": {"p": {"history": [1]}}}'
    world(touch=real_home / ".claude.json", content=same_servers)
    assert _main(tmp_path / "bench", "--dry-run") == 0


def test_an_mcp_server_added_to_a_project_of_the_real_profile_aborts(
    tmp_path, world, real_home, capsys
):
    changed = '{"mcpServers": {"x": 1}, "projects": {"p": {"mcpServers": {"local-delegate": {}}}}}'
    world(touch=real_home / ".claude.json", content=changed)
    assert _main(tmp_path / "bench", "--dry-run") == 1
    assert "projects.mcpServers" in capsys.readouterr().err


def test_dry_run_estimates_without_launching_claude(tmp_path, world, capsys):
    made = world()
    assert _main(tmp_path / "bench", "--dry-run", "--cost-per-run", "0.45") == 0
    data = json.loads(capsys.readouterr().out)
    assert (data["runs"], data["total_usd"]) == (60, 27.0)
    assert not made.runs


def test_a_bench_inside_the_repo_is_refused(real_home):
    with pytest.raises(SystemExit):
        cm.main(["--bench", str(cm.ROOT / "x"), "--dry-run"])


def test_memory_files_above_the_runs_are_found(tmp_path):
    (tmp_path / ".claude").mkdir()
    (tmp_path / ".claude" / "CLAUDE.md").write_text("m", encoding="utf-8")
    assert tmp_path / ".claude/CLAUDE.md" in bench.contaminating_ancestors(tmp_path / "bench")


def test_the_tasks_are_big_and_carry_the_figure_once(tmp_path):
    assert len(cm.tasks()) == 15
    for task in cm.tasks()[:3]:
        _folder, file, value = cm.make_task(tmp_path, task, 1)
        text = file.read_text(encoding="utf-8")
        assert (
            len(text) >= cm.DOCUMENT_BYTES
            and text.count(f" {value}.") + text.count(f" {value}\n") == 1
        )
        other = cm.make_task(tmp_path, task, 1)[1].read_text(encoding="utf-8")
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


# --- The run loop --------------------------------------------------------------------------------


def test_a_full_run_saves_only_ids_and_metrics(tmp_path, world, capsys):
    root = tmp_path / "bench"
    made = world()
    assert _main(root) == 0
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
    folders = [r["folder"] for r in made.runs]
    assert len(set(folders)) == len(folders), "a folder is never used twice"
    out = capsys.readouterr().out
    assert '"claude_md_block"' in out and '"differences_from_a_real_install"' in out


def test_resume_repeats_only_what_has_no_valid_row(tmp_path, world, monkeypatch):
    root = tmp_path / "bench"
    world(broken={"no_memory"})
    monkeypatch.setattr(cm, "check_arms", lambda *a: None)
    assert _main(root) == 0
    assert sum(not r["valid"] for r in _rows(root)) == 15
    assert _rows(root)[0].keys() >= {"arm", "task", "valid"}
    again = world()
    assert _main(root) == 1, "without --resume an existing results.jsonl is not mixed"
    assert _main(root, "--resume") == 0
    assert {r["arm"] for r in again.runs} == {"no_memory"} and len(again.runs) == 15
    assert len(cm.read_rows(root / "results.jsonl")) == 60


def test_a_session_that_does_not_match_its_arm_is_caught_before_the_runs(tmp_path, world, capsys):
    root = tmp_path / "bench"
    made = world(pinned_wrong=True)
    assert _main(root) == 1
    assert "pinned_tools" in capsys.readouterr().err
    assert not made.real_runs() and not (root / "results.jsonl").exists()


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
    assert bench.analyze(bench.without_mod_summaries(events), file)["content_in_context"] is False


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
