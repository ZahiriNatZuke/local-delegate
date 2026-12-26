"""The policy gate of the clients (REQ-019): `policy_gate.py`, the doors that ask it (settings, the
plugin's hooks, `hook classify` for the mod, Codex) and its registration.

It fails closed, so each denial has next to it the same call without its cause, which passes.
"""

from __future__ import annotations

import importlib
import importlib.metadata
import io
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import perf
import pytest

from local_delegate import (
    claude_plugin,
    codex_reads,
    extensions,
    hook_classify,
    hook_entry,
    server,
)
from local_delegate.resources.hooks import policy_gate as packaged_gate
from local_delegate.resources.hooks import read_classifier

ROOT = Path(__file__).parents[1]
FIXTURES = Path(__file__).parent / "fixtures" / "extensions"
SECRET = "top secret content"
SHELL_READ = "cat secrets/a.txt"
#: The module the hooks import, loose, from their folder.
gate = hook_entry._load_hook_module("policy_gate")


def _entry(name: str, module: str) -> importlib.metadata.EntryPoint:
    return importlib.metadata.EntryPoint(name, f"{module}:register", extensions.GROUP)


class Inline:
    dist = None

    def __init__(self, name, register):
        self.name, self.value, self._register = name, name, register

    def load(self):
        return self._register


@pytest.fixture(autouse=True)
def environment(monkeypatch, tmp_path):
    from local_delegate import read_switch

    monkeypatch.setenv("LOCAL_DELEGATE_LOG_DIR", str(tmp_path / "log"))
    monkeypatch.setattr(read_switch, "data_dir", lambda environ=None: tmp_path / "data")


@pytest.fixture
def install_extensions(monkeypatch):
    monkeypatch.syspath_prepend(str(FIXTURES))

    def these(*entries, **registers):
        found = [*entries, *(Inline(n, r) for n, r in registers.items())]
        monkeypatch.setattr(extensions, "_entry_points", lambda: found)
        extensions.reset()

    yield these
    extensions.reset()


@pytest.fixture
def team(install_extensions):
    install_extensions(_entry("policy", "policy_extension"))
    module = importlib.import_module("policy_extension")
    module.clear()
    return module


@pytest.fixture
def repo(tmp_path):
    """A repo whose policy blocks `secrets/*`, with a small file there and another outside it."""
    root = tmp_path / "repo"
    (root / "secrets").mkdir(parents=True)
    (root / "secrets" / "a.txt").write_text(SECRET, encoding="utf-8")
    (root / "open.txt").write_text("open", encoding="utf-8")
    _policy(root)
    return root


def _policy(folder: Path, action: str = "block", mode: str = "enforce") -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    file = folder / extensions.POLICY_FILENAME
    file.write_text(f'mode = "{mode}"\n[rules]\n"secrets/*" = "{action}"\n', encoding="utf-8")
    return file


@pytest.fixture
def hook(monkeypatch, capsys):
    """`hook(name, tool, tool_input, cwd)`: what that hook prints, parsed, or `None`."""

    def call(name, tool, tool_input, cwd, **payload):
        body = {"tool_name": tool, "tool_input": tool_input, "cwd": str(cwd), "session_id": "s1"}
        raw = json.dumps({**body, **payload}).encode()
        monkeypatch.setattr(sys, "stdin", io.TextIOWrapper(io.BytesIO(raw), encoding="utf-8"))
        capsys.readouterr()
        assert hook_entry.main([name]) == 0
        text = capsys.readouterr().out
        return json.loads(text)["hookSpecificOutput"] if text.strip() else None

    return call


def _denied(answer) -> bool:
    return bool(answer) and answer.get("permissionDecision") == "deny"


def _read(path, **extra):
    return "Read", {"file_path": str(path), **extra}


# --- The decision, through the door of settings ---------------------------------------------------


@pytest.mark.parametrize("mode", extensions.MODES)
@pytest.mark.parametrize("action", extensions.ACTIONS)
@pytest.mark.parametrize("door", ["Read", "Bash"])
def test_enforce_denies_the_direct_read_and_report_lets_it_through(
    team, repo, hook, door, action, mode
):
    file = _policy(repo, action, mode)
    call = (
        _read(repo / "secrets" / "a.txt") if door == "Read" else ("Bash", {"command": SHELL_READ})
    )
    answer = hook("policy-gate", *call, repo)
    if mode == "enforce" and action != "allow":
        assert _denied(answer)
        reason = answer["permissionDecisionReason"]
        assert "secrets/*" in reason and str(file) in reason and SECRET not in reason
    else:
        assert answer is None
    # Every decision other than `allow` is audited, with the door it came through.
    expected = [] if action == "allow" else [(action, mode, door, "claude-settings")]
    assert [(e["action"], e["mode"], e["tool"], e["origin"]) for e in team.events] == expected
    assert hook("policy-gate", *_read(repo / "open.txt"), repo) is None


@pytest.mark.parametrize(
    ("name", "call"),
    [
        ("read", _read("secrets/a.txt")),
        ("read", _read("secrets/a.txt", offset=1, limit=1)),
        ("read", _read("secrets/code.py")),
        ("read", _read("secrets/missing.png")),
        ("shell", ("Bash", {"command": SHELL_READ})),
        ("shell", ("Bash", {"command": "cat open.txt secrets/a.txt"})),
        ("shell", ("Bash", {"command": "cat open.txt; head -n 1 secrets/a.txt"})),
        ("shell", ("PowerShell", {"command": "Get-Content secrets/a.txt"})),
        ("mcp-read", ("mcp__files__read_file", {"path": "secrets/a.txt"})),
    ],
)
@pytest.mark.parametrize("switch", ["0", "1"])
def test_the_plugin_hooks_ask_before_every_filter(
    team, repo, hook, monkeypatch, name, call, switch
):
    """The switch off, a small file, a range, code, an image, the second path of a command."""
    monkeypatch.setenv("LD_HOOK_READ_ENABLED", switch)
    monkeypatch.setenv("LD_HOOK_ENABLED", "0")
    assert _denied(hook(name, *call, repo))
    assert {e["origin"] for e in team.events} == {"claude-plugin"}
    # Control: the same call with no policy file goes through.
    (repo / extensions.POLICY_FILENAME).unlink()
    assert hook(name, *call, repo) is None


def test_the_read_hook_still_gets_its_input_after_the_gate(repo, hook, monkeypatch):
    """The gate consumed stdin: the script behind it must see the same call."""
    seen = []
    monkeypatch.setenv("LD_HOOK_READ_ENABLED", "1")
    monkeypatch.setattr(
        hook_entry, "_run_script", lambda script, args: seen.append(json.load(sys.stdin))
    )
    (repo / extensions.POLICY_FILENAME).unlink()
    hook("read", *_read(repo / "señal.txt"), repo)
    assert seen[0]["tool_input"] == {"file_path": str(repo / "señal.txt")}


# --- Fail closed ----------------------------------------------------------------------------------


def _break_import(monkeypatch):
    monkeypatch.setitem(sys.modules, "local_delegate.extensions", None)
    monkeypatch.delattr("local_delegate.extensions")


def _break_decide(monkeypatch):
    def fail(*_args, **_kwargs):
        raise SystemExit(0)

    monkeypatch.setattr(extensions, "decide", fail)


def _break_classifier(monkeypatch):
    def fail(*_args):
        raise RecursionError

    monkeypatch.setattr(gate, "_plain_touch", lambda *_args: None)
    monkeypatch.setattr(gate._classifier(), "touched", fail)


def _hang(monkeypatch):
    monkeypatch.setattr(gate, "BUDGET_S", 0.2)
    monkeypatch.setattr(extensions, "decide", lambda *_a, **_k: time.sleep(2))


BREAKS = {
    "ImportError": _break_import,
    "SystemExit": _break_decide,
    "RecursionError": _break_classifier,
    "timeout": _hang,
}


@pytest.mark.parametrize("cause", BREAKS)
def test_whatever_stops_the_evaluation_denies(team, repo, hook, monkeypatch, tmp_path, cause):
    call = _read(repo / "open.txt")
    assert hook("policy-gate", *call, repo) is None
    with monkeypatch.context() as broken:
        BREAKS[cause](broken)
        answer = hook("policy-gate", *call, repo)
        # Out of any policy the same failure denies nothing.
        plain = tmp_path / "plain"
        assert hook("policy-gate", *_read(plain / "x.txt"), plain) is None
    assert _denied(answer) and cause.replace("ImportError", "Error") in answer[
        "permissionDecisionReason"
    ].replace("ModuleNotFoundError", "Error")


def test_the_budget_is_under_the_timeout_of_every_hook():
    assert codex_reads.HOOK_TIMEOUT_S > gate.BUDGET_S
    hooks = json.loads(
        (claude_plugin.marketplace_dir() / "local-delegate" / "hooks" / "hooks.json").read_text(
            encoding="utf-8"
        )
    )["hooks"]
    timeouts = [h["timeout"] for groups in hooks.values() for g in groups for h in g["hooks"]]
    assert timeouts and min(timeouts) > gate.BUDGET_S


def test_what_an_extension_prints_does_not_spoil_the_denial(install_extensions, repo, hook):
    def noisy(registry):
        print("hello from the extension")
        registry.add_policy_provider(
            lambda path, file: print("asked") or extensions.PolicyDecision("block", "enforce", "r")
        )

    install_extensions(noisy=noisy)
    assert _denied(hook("policy-gate", *_read(repo / "open.txt"), repo))


@pytest.mark.parametrize("raw", ["", "not json", "[1]", '{"tool_name": "Read"}'])
def test_an_input_nobody_understands_is_denied_only_under_a_policy(
    team, repo, monkeypatch, capsys, tmp_path, raw
):
    (tmp_path / "plain").mkdir()
    for folder, expected in ((repo, True), (tmp_path / "plain", False)):
        monkeypatch.chdir(folder)
        assert gate.run(raw, origin="claude-settings") is expected
        assert ('"deny"' in capsys.readouterr().out) is expected


def test_with_nobody_to_evaluate_it_warns_once_per_session_and_the_marker_blocks(
    install_extensions, repo, hook, tmp_path
):
    install_extensions()
    call = _read(repo / "secrets" / "a.txt")
    first = hook("policy-gate", *call, repo)
    assert not _denied(first) and str(repo) in first["additionalContext"]
    assert hook("policy-gate", *call, repo) is None
    assert hook("policy-gate", *call, repo, session_id="s2") is not None
    (tmp_path / "log").mkdir(exist_ok=True)
    (tmp_path / "log" / extensions.POLICY_REQUIRED_FILENAME).touch()
    assert _denied(hook("policy-gate", *call, repo))


# --- Writing a policy file ------------------------------------------------------------------------

NAME = extensions.POLICY_FILENAME


@pytest.mark.parametrize(
    "call",
    [
        ("Edit", {"file_path": NAME}),
        ("Write", {"file_path": NAME}),
        ("Write", {"file_path": f"sub/{NAME}"}),
        ("Write", {"file_path": f"sub/{NAME.upper()}"}),
        ("Bash", {"command": f"echo x > sub/{NAME}"}),
        ("Bash", {"command": f"rm {NAME}"}),
        ("Bash", {"command": f"mv {NAME} old.toml"}),
        ("Bash", {"command": f"sed -i s/enforce/report/ {NAME}"}),
        ("PowerShell", {"command": f"Remove-Item -LiteralPath {NAME}"}),
    ],
)
def test_a_policy_file_in_enforce_is_not_written(team, repo, hook, call):
    answer = hook("policy-gate", *call, repo)
    assert _denied(answer) and str(repo / NAME) in answer["permissionDecisionReason"]
    assert team.events[-1]["rule"] == extensions.RULE_POLICY_FILE
    # Controls: in `report` it goes through and is audited; and another file is written as always.
    _policy(repo, mode="report")
    assert hook("policy-gate", *call, repo) is None
    assert team.events[-1]["mode"] == "report"
    _policy(repo)
    assert hook("policy-gate", "Write", {"file_path": "secrets/new.txt"}, repo) is None


@pytest.mark.parametrize("content", ['mode = "Report"', "mode = 1", "", "mode = ["])
def test_only_a_clear_report_lets_a_policy_file_be_written(team, repo, content):
    def decide():
        return extensions.decide_policy_write(repo / "sub" / NAME, tool="Write", origin="t")

    (repo / NAME).write_text('mode = "report"', encoding="utf-8")
    assert decide().mode == "report"
    (repo / NAME).write_text(content, encoding="utf-8")
    assert (decide().action, decide().mode) == ("block", "enforce")


def test_the_first_policy_file_can_be_created(team, tmp_path, install_extensions, repo):
    def decide(path):
        return extensions.decide_policy_write(path, tool="Write", origin="t").action

    assert decide(tmp_path / "plain" / NAME) == "allow"
    assert decide(repo / NAME) == "block"
    install_extensions()  # nobody evaluates policies here
    assert decide(repo / NAME) == "allow"


def test_a_write_decision_that_fails_or_is_not_audited_blocks(install_extensions, repo):
    def sink(_event):
        raise extensions.Denied("disk full")

    install_extensions(_entry("policy", "policy_extension"), audit=lambda r: r.add_event_sink(sink))
    decision = extensions.decide_policy_write(repo / NAME, tool="Write", origin="t")
    assert decision.action == "block" and "disk full" in decision.rule
    install_extensions(_entry("raising", "raising_extension"))
    assert extensions.decide_policy_write(repo / NAME, tool="Write", origin="t").action == "block"


@pytest.mark.parametrize("overwrite", [True, False])
def test_boilerplate_never_writes_a_policy_file(tmp_path, overwrite):
    """Whatever its mode, and with no extension installed either."""
    for target in (tmp_path / NAME, tmp_path / NAME.upper()):
        with pytest.raises(server.InputError) as error:
            server._validate_target(str(target), overwrite)
        assert NAME in str(error.value)
    assert server._validate_target(str(tmp_path / "policy.toml"), overwrite)


# --- The copies of the gate and of the core agree -------------------------------------------------


def test_the_gate_looks_where_the_core_does(tmp_path, monkeypatch):
    assert gate.POLICY_FILENAME == extensions.POLICY_FILENAME
    looked: dict[str, list[str]] = {"gate": [], "core": []}
    monkeypatch.setattr(gate, "_present", lambda p: bool(looked["gate"].append(p)))
    monkeypatch.setattr(extensions, "_present", lambda p: bool(looked["core"].append(p)))
    real = os.path.realpath
    link, target = str(tmp_path / "a" / "x"), str(tmp_path / "b" / "y")
    monkeypatch.setattr(os.path, "realpath", lambda p: target if str(p) == link else real(p))
    assert not gate.governed(link) and not extensions.policy_files(link)
    assert set(looked["gate"]) == set(looked["core"]) and len(looked["core"]) > 3


@pytest.mark.parametrize("module", [gate, extensions])
def test_both_know_a_policy_file_by_its_names(module, tmp_path):
    assert module.is_policy_file(str(tmp_path / NAME))
    assert module.is_policy_file(str(tmp_path / NAME.title()))
    assert not module.is_policy_file(str(tmp_path / NAME / "x"))
    windows = [f"{NAME}.", f"{NAME} ", f"{NAME}::$DATA"]
    assert [module.is_policy_file(str(tmp_path / n)) for n in windows] == [os.name == "nt"] * 3


# --- Every path of a call -------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("tool", "command", "expected"),
    [
        ("Bash", "cat a b | sort c", {"a", "b", "c"}),
        ("Bash", "cd sub && cat x", {"x", "sub/x"}),
        ("Bash", 'echo "$(cat a)" `cat b`', {"a", "b"}),
        ("Bash", "bash -lc 'cat a'", {"a"}),
        ("Bash", "bash <<'EOF'\ncat a\nEOF", {"a"}),
        ("Bash", 'cat "my dir"/a my\\ dir/b', {"my dir/a", "my dir/b"}),
        ("Bash", "for i in 1; do sed -n 1,3p a; done < b", {"a", "b"}),
        ("Bash", "{ timeout 5 cat a; }", {"a"}),
        ("Bash", "cp a /elsewhere/b", {"a"}),
        ("Bash", "cat a > copy", {"a"}),
        ("Bash", "grep -n word a", {"a"}),
        ("Bash", "cat *.txt", {"one.txt", "two.txt"}),
        ("PowerShell", "$x = Get-Content a,b -TotalCount 3", {"a", "b", "a,b"}),
        ("PowerShell", "if ($true) { gc -LiteralPath:a }", {"a"}),
        ("PowerShell", "Copy-Item -Path a -Destination b", {"a"}),
        ("Bash", "git commit -m 'cat a'", set()),
        ("Bash", "echo a > b", set()),
        ("Bash", "cat $FILE", set()),
    ],
)
def test_every_file_a_command_reads_is_found(tmp_path, tool, command, expected):
    for name in ("one.txt", "two.txt"):
        (tmp_path / name).touch()
    found = read_classifier.touched(tool, {"command": command}, str(tmp_path))
    reads = {
        os.path.relpath(path, tmp_path).replace("\\", "/") for kind, path in found if kind == "read"
    }
    assert reads == expected


def test_the_paths_of_the_other_tools(tmp_path):
    def of(tool, **tool_input):
        found = read_classifier.touched(tool, tool_input, str(tmp_path))
        return [(kind, os.path.basename(path)) for kind, path in found]

    assert of("Read", file_path="$a*.txt") == [("read", "$a*.txt")]
    assert of("Edit", file_path="a") == [("edit", "a")]
    assert of("Write", file_path="a") == [("write", "a")]
    assert of("mcp__files__read_many", paths=["a", "b"]) == [("read", "a"), ("read", "b")]
    # The server asks the policy for its own tools; `Grep` is a written limit.
    assert of("mcp__local-delegate__local_summarize", path="a") == []
    assert of("Grep", path="a", pattern="x") == []


@pytest.mark.parametrize("tool", ["Read", "Edit", "Write"])
@pytest.mark.parametrize("path", ["{root}/a/../b.txt", "{root}/$b*.txt", "b.txt", "~/b.txt"])
def test_the_short_way_of_the_file_tools_says_the_same(tmp_path, tool, path):
    call = {"file_path": path.format(root=tmp_path.as_posix())}
    short = gate._plain_touch(tool, call)
    assert (short is None) is not path.startswith("{root}")
    assert short in (None, read_classifier.touched(tool, call, str(tmp_path)))


# --- The mod --------------------------------------------------------------------------------------


def test_the_mod_gets_the_denial_with_the_classification(team, repo):
    def classify(name, **options):
        payload = {"tool_name": "Read", "tool_input": {"file_path": str(repo / name)}}
        return json.loads(hook_classify.classify_text(payload, {}, **options))

    answer = classify("secrets/a.txt")
    assert answer["kind"] == "read" and str(repo / NAME) in answer["policy"]["deny"]
    assert [e["origin"] for e in team.events] == ["claude-mod"]
    # An answer with nothing to deny is the one it always was.
    assert "policy" not in classify("open.txt")
    assert "policy" not in classify("secrets/a.txt", policy=False)


# --- Codex ----------------------------------------------------------------------------------------


def _codex(hook, repo, tool, command):
    return hook(codex_reads.NAME, tool, {"command": command}, repo)


@pytest.mark.parametrize(
    ("tool", "command"),
    [
        ("Bash", SHELL_READ),
        ("Bash", "cat open.txt; cat secrets/a.txt"),
        ("Bash", "p=secrets/a.txt; cat $p"),
        ("apply_patch", f"*** Begin Patch\n*** Update File: {NAME}\n@@\n-a\n+b\n*** End Patch"),
        ("apply_patch", f"*** Begin Patch\n*** Add File: sub/{NAME}\n+b\n*** End Patch"),
    ],
)
def test_codex_asks_before_its_switches(team, repo, hook, monkeypatch, tool, command):
    monkeypatch.setenv("LD_HOOK_ENABLED", "0")
    assert _denied(_codex(hook, repo, tool, command))
    assert {e["origin"] for e in team.events} == {"codex"}
    (repo / NAME).unlink()
    assert _codex(hook, repo, tool, command) is None


# --- As the client runs it ------------------------------------------------------------------------


def _site(folder: Path, module: str) -> Path:
    """A folder of installed packages with an extension in it, as `importlib.metadata` sees one."""
    info = folder / "gate_test-1.0.dist-info"
    info.mkdir(parents=True)
    (info / "METADATA").write_text("Metadata-Version: 2.1\nName: gate-test\nVersion: 1.0\n")
    (info / "entry_points.txt").write_text(f"[{extensions.GROUP}]\nx = {module}:register\n")
    return folder


RUN_HOOK = """
import sys
sys.path[:0] = sys.argv[1].split("|")
from local_delegate import hook
{before}
hook.run(lambda: ({call}, {after}))
"""


def _launch(
    repo: Path, payload: dict, *sites: Path, name="policy-gate", before="", after="0", options=()
):
    paths = "|".join(map(str, [ROOT / "src", FIXTURES, *sites]))
    call = f"__import__('local_delegate.hook_entry').hook_entry.main([{name!r}])"
    code = RUN_HOOK.format(before=before, call=call, after=after)
    return subprocess.run(
        [sys.executable, "-I", *options, "-c", code, paths],
        input=json.dumps(payload).encode(),
        capture_output=True,
        cwd=repo,
        timeout=60,
        check=False,
    )


@pytest.mark.parametrize("module", ["policy_extension", "missing_import_extension"])
def test_the_process_denies_with_json_and_exit_code_zero(repo, tmp_path, module):
    payload = {"tool_name": "Bash", "tool_input": {"command": SHELL_READ}, "cwd": str(repo)}
    done = _launch(repo, payload, _site(tmp_path / "site", module))
    assert done.returncode == 0, done.stderr
    assert _denied(json.loads(done.stdout)["hookSpecificOutput"])


def test_without_a_policy_file_the_core_is_not_imported(repo, tmp_path):
    loaded = "print(sorted(m for m in sys.modules if 'extensions' in m or 'hook_common' in m))"
    payload = {"tool_name": "Bash", "tool_input": {"command": SHELL_READ}, "cwd": str(repo)}
    (repo / NAME).unlink()
    assert _launch(repo, payload, after=loaded).stdout.strip() == b"[]"
    # Control: with the file it does need them.
    _policy(repo)
    assert b"local_delegate.extensions" in _launch(repo, payload, after=loaded).stdout


#: What costs more to load than the gate to answer, in the interpreters that load it.
HEAVY = {"dataclasses", "inspect", "pathlib", "urllib.parse", "typing"}


@pytest.mark.parametrize("tool", ["Read", "Bash"])
def test_without_a_policy_file_nothing_heavy_is_imported(repo, tool):
    """The gate runs in every call of who uses no policy too, and most of its time is imports."""
    known = "known = set(sys.modules)"  # `site` may have loaded some of them already
    fresh = f"print(sorted({sorted(HEAVY)!r} & sys.modules.keys() - known))".replace("[", "{", 1)
    fresh = fresh.replace("]", "}", 1)
    tool_input = {"file_path": str(repo / "open.txt"), "command": SHELL_READ}
    payload = {"tool_name": tool, "tool_input": tool_input, "cwd": str(repo)}
    (repo / NAME).unlink()
    # `-S`: without `site`, that in a developer's environment loads half of the library.
    assert (
        _launch(repo, payload, before=known, after=fresh, options=("-S",)).stdout.strip() == b"[]"
    )
    # Control: with the file, the core is loaded, and all that with it.
    _policy(repo)
    done = _launch(repo, payload, before=known, after=fresh, options=("-S",))
    assert b"'pathlib'" in done.stdout and b"'dataclasses'" in done.stdout


@pytest.mark.perf
@pytest.mark.parametrize(("tool", "budget"), [("Read", 1), ("Bash", 2)])
def test_the_gate_costs_less_than_starting_the_interpreter(repo, tool, budget):
    """The budget of a call with no policy file, imports included, in starts of Python, which is
    what any hook already pays: one for a file tool, two for a command, whose classifier has to
    load. Relative, so that a slow runner is slow on both sides."""
    (repo / NAME).unlink()
    tool_input = {"file_path": str(repo / "open.txt"), "command": SHELL_READ}
    payload = {"tool_name": tool, "tool_input": tool_input, "cwd": str(repo)}
    before = "import time; start = time.perf_counter_ns()"
    after = "print(time.perf_counter_ns() - start)"

    def start_ns() -> int:
        begin = time.perf_counter_ns()
        subprocess.run([sys.executable, "-I", "-c", "pass"], check=True, timeout=60)
        return time.perf_counter_ns() - begin

    rounds = []
    for _ in range(perf.ROUNDS):
        spent = int(_launch(repo, payload, before=before, after=after).stdout)
        rounds.append(spent / start_ns())
        if rounds[-1] < budget:
            return
    pytest.fail(f"the gate, in starts of the interpreter: {rounds}")


@pytest.mark.perf
def test_the_cost_grows_with_the_paths_of_the_command(tmp_path):
    def run(count):
        command = "cat " + " ".join(f"d{i}/f.txt" for i in range(count))
        payload = {"tool_name": "Bash", "tool_input": {"command": command}, "cwd": str(tmp_path)}
        return lambda: packaged_gate.check(payload, origin="t")

    perf.assert_linear(run(20), run(160), size_ratio=8)
