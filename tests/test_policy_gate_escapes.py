"""The policy gate as a hook, against the findings of the security review of the contract (REQ-017,
REQ-019): each one denied here, with the control that shows it is not denied for another reason.

What the gate finds in a command has its own file, `test_policy_paths.py`.
"""

# ruff: noqa: F811 (the fixtures of `test_policy_gate`)
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
from test_policy_gate import (  # noqa: F401 (fixtures)
    NAME,
    ROOT,
    _codex,
    _denied,
    _policy,
    environment,
    gate,
    hook,
    install_extensions,
    repo,
    team,
)

from local_delegate import (
    codex_reads,
    extensions,
    hook_entry,
    i18n,
    policy_install,
    read_switch,
    server,
)
from local_delegate import hook as launcher
from local_delegate.resources.hooks import policy_paths

SECRET = "secrets/a.txt"


def _bash(command: str):
    return "Bash", {"command": command}


# --- The commands of the review, through the hook -------------------------------------------------


@pytest.mark.parametrize(
    "call",
    [
        _bash(f"cp ../x/{NAME} ."),
        _bash(f"ls foo 2> {NAME}"),
        _bash(f"echo x >| {NAME}"),
        _bash(f"env -i rm {NAME}"),
        _bash(f"eval 'rm {NAME}'"),
        _bash(f"find . -name {NAME} -delete"),
        _bash(f"ln {NAME} b.toml"),
        _bash(f"cat {SECRET} | cat; env -i cat {SECRET}"),
        ("PowerShell", {"command": "Remove-Item *.toml"}),
        ("mcp__files__delete_file", {"path": NAME}),
        ("mcp__files__copy", {"options": {"from": SECRET}}),
    ],
)
def test_the_direct_commands_of_the_review_are_denied(team, repo, hook, call):
    assert _denied(hook("policy-gate", *call, repo))
    _policy(repo, mode="report")
    assert hook("policy-gate", *call, repo) is None


def test_our_own_tools_are_left_to_the_server(team, repo, hook):
    own = "mcp__local-delegate__local_summarize"
    assert hook("policy-gate", own, {"path": SECRET}, repo) is None
    assert _denied(hook("policy-gate", own.replace("local-delegate", "x"), {"path": SECRET}, repo))


# --- Links ----------------------------------------------------------------------------------------


def test_a_link_to_a_governed_file_is_denied_even_if_it_may_be_read(team, repo, hook, tmp_path):
    for command in ("ln open.txt b", "ln -s . b; cat b/x", "cp -l open.txt b"):
        answer = hook("policy-gate", *_bash(command), repo)
        assert _denied(answer) and str(repo / NAME) in answer["permissionDecisionReason"]
    assert hook("policy-gate", *_bash("cp open.txt b"), repo) is None
    assert hook("policy-gate", *_bash("ln a b"), tmp_path) is None


@pytest.mark.parametrize("module", [gate, extensions])
def test_a_hard_link_is_the_policy_file_with_another_name(module, repo):
    (repo / "sub").mkdir()
    link, other = repo / "sub" / "notes.txt", repo / "sub" / "other.txt"
    os.link(repo / NAME, link)
    os.link(repo / "open.txt", other)
    assert module.is_policy_file(str(link))
    assert not module.is_policy_file(str(other))


def test_writing_through_a_hard_link_is_denied(team, repo, hook):
    call = ("Write", {"file_path": "notes.txt"})
    assert hook("policy-gate", *call, repo) is None
    os.link(repo / NAME, repo / "notes.txt")
    assert _denied(hook("policy-gate", *call, repo))


# --- The caps -------------------------------------------------------------------------------------


def test_a_cap_denies_only_under_a_policy(team, repo, hook, tmp_path):
    for folder in (repo / "many", tmp_path / "plain" / "many"):
        folder.mkdir(parents=True)
        for index in range(policy_paths._MAX_GLOB_MATCHES + 1):
            (folder / f"{index}.txt").touch()
    call = _bash("cat many/*.txt")
    answer = hook("policy-gate", *call, repo)
    assert _denied(answer) and "Unsure" in answer["permissionDecisionReason"]
    assert hook("policy-gate", *call, tmp_path / "plain") is None
    # From outside the governed folder too: the paths of the analysis say where to look.
    assert _denied(hook("policy-gate", *_bash("cat repo/many/*.txt"), tmp_path))


# --- What turns the gate off ----------------------------------------------------------------------


@pytest.fixture
def configs(tmp_path):
    """The files of the clients of a home and of a project with no policy file."""
    found = []
    for folder in (tmp_path / "home", tmp_path / "project"):
        for name, files in extensions.CLIENT_CONFIGS.items():
            found += [folder / name / file for file in sorted(files)]
    return [*found, tmp_path / "log" / extensions.POLICY_REQUIRED_FILENAME]


def _changes(path: Path):
    posix = path.as_posix()
    return [
        ("Edit", {"file_path": str(path)}),
        ("Write", {"file_path": str(path)}),
        _bash(f"rm '{posix}'"),
        _bash(f"echo '{{}}' > '{posix}'"),
        _bash(f"cp '/elsewhere/{path.name}' '{path.parent.as_posix()}/'"),
        ("mcp__files__write_file", {"path": str(path), "content": "x"}),
    ]


def test_what_decides_whether_the_gate_is_asked_is_not_changed(team, hook, configs, tmp_path):
    for path in configs:
        for call in _changes(path):
            answer = hook("policy-gate", *call, tmp_path)
            assert _denied(answer), (path, call)
            assert path.name in answer["permissionDecisionReason"]
        assert team.events[-1]["rule"] == extensions.RULE_GATE_CONFIG
        assert hook("policy-gate", *_bash(f"cat '{path.as_posix()}'"), tmp_path) is None
    # Another file with one of those names is not one of them.
    for other in ("project/settings.json", "project/config.toml", "project/policy-required"):
        assert hook("policy-gate", "Write", {"file_path": str(tmp_path / other)}, tmp_path) is None


def test_with_no_policy_in_use_they_are_written_as_always(
    install_extensions, hook, configs, tmp_path
):
    install_extensions()
    for path in configs[:-1]:
        assert hook("policy-gate", "Edit", {"file_path": str(path)}, tmp_path) is None
    # Control: the marker alone is enough to protect them.
    (tmp_path / "log").mkdir(exist_ok=True)
    configs[-1].touch()
    assert _denied(hook("policy-gate", "Edit", {"file_path": str(configs[0])}, tmp_path))


def test_codex_does_not_change_them_either(team, hook, tmp_path):
    (tmp_path / "project").mkdir()
    patch = "*** Begin Patch\n*** Delete File: .codex/hooks.json\n*** End Patch"
    assert _denied(_codex(hook, tmp_path / "project", "apply_patch", patch))
    assert _codex(hook, tmp_path / "project", "apply_patch", patch.replace(".codex/", "")) is None


# --- What an extension keeps in the data folder ---------------------------------------------------


def test_the_state_of_an_extension_is_not_changed_from_the_client(team, hook, tmp_path):
    """`<data folder>/<name>/` and `<data folder>/<name>.toml`, by the name of the entry point: the
    role of the extension, its audit log, what it knows of its server."""
    for data in (tmp_path / "log", tmp_path / "data"):
        (data / "policy").mkdir(parents=True)
        (data / "policy" / "audit.jsonl").write_text("{}\n", encoding="utf-8")
        (data / "policy.toml").write_text('role = "client"\n', encoding="utf-8")
        state = [
            data / "policy" / "audit.jsonl",
            data / "policy" / "deep" / "new.json",
            data / "policy.toml",
        ]
        for path in state:
            for call in _changes(path):
                assert _denied(hook("policy-gate", *call, tmp_path)), (path, call)
            assert team.events[-1]["rule"] == extensions.RULE_EXTENSION_STATE
            # Reading it is nobody's business here.
            assert hook("policy-gate", *_bash(f"cat '{path.as_posix()}'"), tmp_path) is None
        # The folder itself, by its whole name and by its bare one from inside the data folder.
        assert _denied(hook("policy-gate", *_bash(f"rm -rf '{state[0].parent.as_posix()}'"), data))
        assert _denied(hook("policy-gate", *_bash("rm -rf policy"), data))
        assert _denied(hook("policy-gate", *_bash("mv policy.toml old.toml"), data))
        # Controls: the rest of the data folder is not the state of any extension.
        for other in ("usage.jsonl", "other/audit.jsonl", "other/policy.toml", "policy-old/x.json"):
            call = ("Write", {"file_path": str(data / other)})
            assert hook("policy-gate", *call, tmp_path) is None, other
    # Nor is a folder with that name anywhere else.
    elsewhere = tmp_path / "project" / "policy" / "audit.jsonl"
    assert hook("policy-gate", "Write", {"file_path": str(elsewhere)}, tmp_path) is None
    assert (
        hook("policy-gate", "Write", {"file_path": str(elsewhere.parent) + ".toml"}, tmp_path)
        is None
    )


def test_the_state_is_reached_through_a_link_too(team, hook, tmp_path):
    folder = tmp_path / "log" / "policy"
    folder.mkdir(parents=True)
    link = tmp_path / "shortcut"
    try:
        link.symlink_to(folder, target_is_directory=True)
    except OSError:
        pytest.skip("this account cannot make symbolic links")
    assert _denied(hook("policy-gate", "Write", {"file_path": str(link / "audit.jsonl")}, tmp_path))
    assert extensions.is_extension_state(link / "audit.jsonl")
    assert not extensions.is_extension_state(tmp_path / "other" / "audit.jsonl")


def test_with_no_policy_in_use_the_state_is_written_as_always(install_extensions, hook, tmp_path):
    install_extensions(plain=lambda registry: None)
    call = ("Write", {"file_path": str(tmp_path / "log" / "plain" / "state.json")})
    assert hook("policy-gate", *call, tmp_path) is None
    # Control: the marker alone makes the gate needed, and then it is protected.
    (tmp_path / "log").mkdir(exist_ok=True)
    (tmp_path / "log" / extensions.POLICY_REQUIRED_FILENAME).touch()
    assert _denied(hook("policy-gate", *call, tmp_path))


def test_the_state_of_an_extension_that_did_not_load_is_protected_too(
    install_extensions, hook, tmp_path
):
    def broken(registry):
        raise RuntimeError("no role")

    install_extensions(team=broken)
    for name in ("team.toml", "team/audit.jsonl"):
        call = ("Edit", {"file_path": str(tmp_path / "log" / name)})
        assert _denied(hook("policy-gate", *call, tmp_path)), name
    assert (
        hook("policy-gate", "Edit", {"file_path": str(tmp_path / "log" / "x.toml")}, tmp_path)
        is None
    )


# --- The ways around that protection that its security review found -------------------------------


def test_our_own_tool_does_not_write_what_the_gate_protects(team, install_extensions, tmp_path):
    """The gate leaves our own tools to the server, so `local_boilerplate` has to ask too."""
    log = tmp_path / "log"
    (log / "policy").mkdir(parents=True)
    kept = [
        log / "policy.toml",
        log / "policy" / "audit.jsonl",
        log / extensions.POLICY_REQUIRED_FILENAME,
    ]
    for target in kept:
        with pytest.raises(server.InputError) as error:
            server._validate_target(str(target), True)
        assert str(error.value) == i18n.t("extensions.state.target", target=str(target))
        assert team.events[-1]["tool"] == "local_boilerplate"
    # Controls: another file of that folder, and the same ones with no policy in use.
    assert server._validate_target(str(log / "notes.txt"), True)
    install_extensions()
    assert server._validate_target(str(kept[0]), True)


def _takes_away(folder: Path):
    posix = folder.as_posix()
    return [
        _bash(f"mv '{posix}' '{posix}-old'"),
        _bash(f"rm -rf '{posix}'"),
        _bash(f"rmdir '{posix}'"),
        ("PowerShell", {"command": f"Rename-Item '{folder}' old"}),
        ("PowerShell", {"command": f"Remove-Item -Recurse -Force '{folder}'"}),
        ("PowerShell", {"command": f"Move-Item -Path '{folder}' -Destination elsewhere"}),
    ]


def test_the_data_folder_is_not_moved_or_deleted_nor_a_folder_above_it(
    team, install_extensions, hook, tmp_path
):
    """Moved away, what is in it is nobody's: the marker and the state of the extensions."""
    for data in (tmp_path / "log", tmp_path / "data"):
        data.mkdir()
    (tmp_path / "other").mkdir()
    for folder in (tmp_path / "log", tmp_path / "data", tmp_path, tmp_path.parent):
        for call in _takes_away(folder):
            answer = hook("policy-gate", *call, tmp_path / "other")
            assert _denied(answer), (folder, call)
        assert team.events[-1]["rule"] == extensions.RULE_GATE_CONFIG
    # Controls: a folder beside them, and what only reads or writes into a folder above.
    for call in _takes_away(tmp_path / "other"):
        assert hook("policy-gate", *call, tmp_path) is None, call
    above = tmp_path.as_posix()
    for command in (f"cp notes.txt '{above}/'", f"ls '{above}'", f"some-tool '{above}'"):
        assert hook("policy-gate", *_bash(command), tmp_path / "other") is None, command
    # And with no policy in use, the folder is moved as always.
    install_extensions()
    for call in _takes_away(tmp_path / "log"):
        assert hook("policy-gate", *call, tmp_path / "other") is None, call


def test_a_data_folder_is_known_by_what_it_is_and_not_by_how_it_is_written(
    team, hook, tmp_path, monkeypatch
):
    log = tmp_path / "log"
    (log / "policy").mkdir(parents=True)
    spellings = []
    if Path(str(log).upper()).exists():  # a file system that ignores the case (Windows, macOS)
        spellings.append(str(log).upper())
    if os.name == "nt":
        spellings += ["\\\\?\\" + str(log), str(log) + ".", str(log) + "\\."]
        shared = "\\\\localhost\\" + str(log).replace(":", "$", 1)
        if os.path.isdir(shared):  # the administrative share, where there is one
            spellings.append(shared)
    if not spellings:
        pytest.skip("this file system gives a folder one name only")
    # As on macOS, where the names are not folded before they are compared.
    monkeypatch.setattr(os.path, "normcase", lambda name: os.fspath(name))
    for written in spellings:
        target = os.path.join(written, "policy.toml")
        assert read_switch.below_data_folder(target) == ["policy.toml"], written
        assert extensions.is_extension_state(target), written
        assert read_switch.holds_data_folder(written), written
        answer = hook("policy-gate", "Write", {"file_path": target}, tmp_path)
        assert _denied(answer), written
    assert read_switch.below_data_folder(tmp_path / "other" / "policy.toml") is None
    assert not read_switch.holds_data_folder(log / "policy")


def test_where_a_path_is_from_a_data_folder(tmp_path):
    log, data = tmp_path / "log", tmp_path / "data"
    assert read_switch.below_data_folder(log / "team" / "audit.jsonl") == ["team", "audit.jsonl"]
    assert read_switch.below_data_folder(log) == []  # not there yet: by its text
    log.mkdir()
    assert read_switch.below_data_folder(log) == []
    assert read_switch.below_data_folder(log / "new" / "deep.json") == ["new", "deep.json"]
    assert read_switch.below_data_folder(data / "team.toml") == ["team.toml"]
    assert read_switch.below_data_folder(tmp_path) is None
    assert read_switch.below_data_folder(tmp_path / "logs" / "x") is None
    assert read_switch.holds_data_folder(log) and read_switch.holds_data_folder(tmp_path)
    assert read_switch.holds_data_folder(data)  # the default one, missing: by its text
    assert not read_switch.holds_data_folder(log / "team")
    assert not read_switch.holds_data_folder(tmp_path / "other")


def test_a_command_past_a_cap_does_not_write_what_the_gate_protects(
    team, install_extensions, hook, tmp_path
):
    """A call nobody could read is only denied near a policy file; near these files too."""
    log = tmp_path / "log"
    (log / "policy").mkdir(parents=True)
    many = "{a,b}" * 8
    assert 2**8 > policy_paths._MAX_BRACES

    def call(target: Path):
        return _bash(f"cat {many}.txt; echo x > '{target.as_posix()}'")

    kept = (log / "policy.toml", log / extensions.POLICY_REQUIRED_FILENAME)
    for target in kept:
        answer = hook("policy-gate", *call(target), tmp_path)
        assert _denied(answer) and "Unsure" in answer["permissionDecisionReason"], target
    # Controls: the same command on a file that is nobody's, and with no policy in use.
    assert hook("policy-gate", *call(tmp_path / "notes.txt"), tmp_path) is None
    install_extensions()
    assert hook("policy-gate", *call(kept[0]), tmp_path) is None


def test_the_gate_and_the_core_know_the_same_configs():
    assert gate.CLIENT_CONFIGS == extensions.CLIENT_CONFIGS
    assert gate.POLICY_REQUIRED_FILENAME == extensions.POLICY_REQUIRED_FILENAME
    names = {name for files in gate.CLIENT_CONFIGS.values() for name in files}
    assert names | {gate.POLICY_REQUIRED_FILENAME} == policy_paths.CONFIG_NAMES
    assert policy_paths.POLICY_FILENAME == launcher.POLICY_FILENAME == NAME


def test_install_still_writes_the_settings(team, tmp_path, monkeypatch):
    """The gate judges the calls of the assistant, not what `install` and `update` do."""
    home = tmp_path / "home"
    (home / ".claude").mkdir(parents=True)
    monkeypatch.setattr(policy_install, "stable_python", lambda _bin=None: (sys.executable, None))
    [result] = policy_install.register_policy_gate(home, clients=["claude"])
    assert result.ok and result.changed and policy_install.needed()


# --- The gate itself breaks -----------------------------------------------------------------------


class Odd(BaseException):
    """Neither an `Exception` nor one of those that end a process."""


FAILURES = [ImportError, RecursionError, MemoryError, OSError, SystemExit, Odd]


@pytest.mark.parametrize("error", FAILURES)
def test_a_gate_that_breaks_prints_the_fixed_denial(hook, tmp_path, monkeypatch, error):
    """With no policy file in sight either: `policy-gate` is registered only where one is in use."""

    def fail(*_args, **_kwargs):
        raise error("a detail")

    call = ("Read", {"file_path": str(tmp_path / "a.txt")})
    assert hook("policy-gate", *call, tmp_path) is None
    monkeypatch.setattr(gate, "check", fail)
    answer = hook("policy-gate", *call, tmp_path)
    assert _denied(answer) and "a detail" not in answer["permissionDecisionReason"]


@pytest.mark.parametrize("name", ["read", "shell", codex_reads.NAME])
def test_the_hooks_that_ask_the_gate_deny_only_under_a_policy(
    repo,
    hook,
    tmp_path,
    monkeypatch,
    name,
):
    """They run with no policy in use too, and there a broken hook must stop nobody."""

    def fail(*_args, **_kwargs):
        raise Odd

    monkeypatch.setattr(gate, "check", fail)
    monkeypatch.setenv("LD_HOOK_ENABLED", "0")
    call = _bash("cat open.txt")
    monkeypatch.chdir(repo)
    assert _denied(hook(name, *call, repo))
    monkeypatch.chdir(tmp_path)
    if name == codex_reads.NAME:
        with pytest.raises(Odd):
            hook(name, *call, tmp_path)
    else:
        with pytest.raises(Odd):
            hook(name, *call, tmp_path)


LAUNCH = """
import sys
sys.path.insert(0, sys.argv[1])
from local_delegate import hook
{before}
hook.run_hook([sys.argv[2]])
"""


def _launch(name: str, before: str, cwd: Path) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "-I", "-c", LAUNCH.format(before=before), str(ROOT / "src"), name],
        input=json.dumps({"tool_name": "Read", "tool_input": {"file_path": "x"}}).encode(),
        capture_output=True,
        cwd=cwd,
        timeout=60,
        check=False,
    )


BROKEN_IMPORT = "sys.modules['local_delegate.hook_entry'] = None"


@pytest.mark.parametrize(
    "before",
    [
        BROKEN_IMPORT,
        "import local_delegate.hook_entry as e; e.main = lambda a: (_ for _ in ()).throw(MemoryError)",
        "import local_delegate.hook_entry as e; e.main = lambda a: (_ for _ in ()).throw(GeneratorExit)",
        "import local_delegate.hook_entry as e; e._load_hook_module = lambda n: 1 / 0",
    ],
)
def test_the_process_denies_whatever_breaks(tmp_path, before):
    done = _launch("policy-gate", before, tmp_path)
    assert done.returncode == 0 and _denied(json.loads(done.stdout)["hookSpecificOutput"])


def test_a_broken_import_in_the_other_hooks(repo, tmp_path):
    for name in sorted(launcher.ASK_THE_GATE):
        assert _denied(json.loads(_launch(name, BROKEN_IMPORT, repo).stdout)["hookSpecificOutput"])
        assert _launch(name, BROKEN_IMPORT, tmp_path).stdout == b""
    # A hook that never asks the gate has nothing to deny.
    assert _launch("prompt", BROKEN_IMPORT, repo).stdout == b""


def test_the_fixed_denial_is_the_one_of_the_hooks():
    assert launcher.DENIAL.isascii()
    fixed = json.loads(launcher.DENIAL)["hookSpecificOutput"]
    codex = codex_reads._deny("x")["hookSpecificOutput"]
    assert fixed.keys() == codex.keys()
    assert {k: v for k, v in fixed.items() if "Reason" not in k} == {
        k: v for k, v in codex.items() if "Reason" not in k
    }
    assert launcher.POLICY_GATE == hook_entry.POLICY_GATE
    asking = {n for n, (_script, gated) in hook_entry.HOOKS.items() if gated}
    assert asking | {codex_reads.NAME} == launcher.ASK_THE_GATE


# --- The name that the provider gets --------------------------------------------------------------


def test_the_provider_gets_the_name_without_a_stream():
    strip = extensions._without_stream
    if os.name == "nt":
        assert strip("C:\\a\\b.txt:x") == "C:\\a\\b.txt"
        assert strip("C:\\a::$INDEX_ALLOCATION\\b.txt::$DATA") == "C:\\a\\b.txt"
        assert strip("\\\\?\\C:\\a\\b.txt") == "\\\\?\\C:\\a\\b.txt"
        assert strip("C:/a/b.txt") == "C:/a/b.txt"


@pytest.mark.skipif(os.name != "nt", reason="streams are of NTFS")
def test_a_stream_of_a_blocked_file_is_blocked(team, tmp_path):
    root = tmp_path / "repo"
    (root / "secrets").mkdir(parents=True)
    (root / "secrets" / "a.txt").write_text("x", encoding="utf-8")
    file = root / NAME
    file.write_text('mode = "enforce"\n[rules]\n"*/a.txt" = "block"\n', encoding="utf-8")
    for name in ("secrets/a.txt", "secrets/a.txt::$DATA", "secrets/a.txt:other"):
        decision = extensions.decide(str(root / name), tool="t", origin="t")
        assert decision.action == "block", name
    assert extensions.decide(str(root / "b.txt:a.txt"), tool="t", origin="t").action == "allow"


def test_the_provider_gets_the_name_the_disk_has(team, repo, monkeypatch):
    """As on macOS, where `realpath` keeps the letters as they were typed."""
    (repo / "Private").mkdir()
    (repo / "Private" / "Key.txt").write_text("x", encoding="utf-8")
    monkeypatch.setattr(os.path, "realpath", os.path.abspath)
    asked = str(repo / "PRIVATE" / "key.TXT")
    for ignores, expected in ((True, True), (False, False)):
        monkeypatch.setattr(extensions, "_IGNORES_CASE", ignores)
        team.clear()
        extensions.decide(asked, tool="t", origin="t")
        names = [str(path) for path, _file in team.asked]
        assert asked in names
        assert (str(repo / "Private" / "Key.txt") in names) is expected
    missing = extensions._as_on_disk(str(repo / "private" / "New.txt"), str(repo))
    assert missing == str(repo / "Private" / "New.txt")


def test_the_marker_is_looked_for_in_both_data_folders(tmp_path):
    for folder in (read_switch.log_dir(), read_switch.data_dir()):
        assert extensions.is_protected_config(Path(folder) / extensions.POLICY_REQUIRED_FILENAME)
    assert not extensions.is_protected_config(tmp_path / extensions.POLICY_REQUIRED_FILENAME)
