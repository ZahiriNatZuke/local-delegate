"""The policy gate as a hook, against the findings of the security review of the contract (REQ-017,
REQ-019): each one denied here, with the control that shows it is not denied for another reason.

What the gate finds in a command has its own file, `test_policy_paths.py`.
"""

# ruff: noqa: F811 (the fixtures of `test_policy_gate`)
from __future__ import annotations

import errno
import json
import os
import subprocess
import sys
import time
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


# --- The third review: the ways that were left ----------------------------------------------------
#
# Each command is run on the data folder and, as its control, on `near`: the same tree beside it.


class Places:
    """`one/local-delegate`, the data folder in force, and `two/local-delegate`, that is nobody's;
    both with the state of the extension `policy`. The commands run in `work`."""

    def __init__(self, root: Path) -> None:
        self.data, self.near = (root / name / "local-delegate" for name in ("one", "two"))
        self.work = root / "work"
        self.work.mkdir()
        for folder in (self.data, self.near):
            (folder / "policy").mkdir(parents=True)
            (folder / "policy" / "audit.jsonl").write_text("{}\n", encoding="utf-8")
            (folder / "policy.toml").write_text('role = "client"\n', encoding="utf-8")


@pytest.fixture
def places(tmp_path, monkeypatch):
    found = Places(tmp_path)
    monkeypatch.setenv("LOCAL_DELEGATE_LOG_DIR", str(found.data))
    return found


def _on(folder: Path, tool: str, command: str):
    """`@D`: the folder, `@U`: the one above it, `@N`: its name; as each tool writes a path."""
    native = tool == "PowerShell"
    name, above = (str(p) if native else p.as_posix() for p in (folder, folder.parent))
    for mark, text in (("@D", name), ("@U", above), ("@N", folder.name)):
        command = command.replace(mark, text)
    return tool, {"command": command}


@pytest.fixture
def only_there(team, hook, places):
    """Checks that a command is denied on the data folder and goes through on the one beside it."""

    def check(tool: str, command: str, cwd: Path | None = None):
        cwd = cwd or places.work
        assert _denied(hook("policy-gate", *_on(places.data, tool, command), cwd)), command
        assert hook("policy-gate", *_on(places.near, tool, command), cwd) is None, command

    return check


@pytest.fixture
def goes_on(team, hook, places):
    """Checks that a command on the data folder goes through."""

    def check(tool: str, command: str, cwd: Path | None = None):
        answer = hook("policy-gate", *_on(places.data, tool, command), cwd or places.work)
        assert answer is None, command

    return check


def _link(link: Path, target: Path) -> None:
    """A link to a folder that any account can make: a junction on Windows."""
    if os.name == "nt":
        import _winapi

        _winapi.CreateJunction(str(target), str(link))
    else:
        link.symlink_to(target, target_is_directory=True)


def _write(path: Path):
    return "Write", {"file_path": str(path)}


def test_a_link_inside_the_data_folder_does_not_hide_the_state(team, hook, places):
    for folder in (places.data, places.near):
        _link(folder / "other", folder / "policy")
    call = _write(places.data / "other" / "audit.jsonl")
    assert _denied(hook("policy-gate", *call, places.work))
    ways = read_switch.ways_from_data_folder(call[1]["file_path"])
    assert ways == [["other", "audit.jsonl"], ["policy", "audit.jsonl"]]
    call = _write(places.near / "other" / "audit.jsonl")
    assert hook("policy-gate", *call, places.work) is None


@pytest.mark.skipif(os.name != "nt", reason="short names (8.3) are of Windows")
def test_a_short_name_of_windows_is_the_same_file(team, hook, places):
    import ctypes

    def short(path: Path) -> Path:
        buffer = ctypes.create_unicode_buffer(1024)
        ctypes.windll.kernel32.GetShortPathNameW(str(path), buffer, 1024)
        return path.with_name(Path(buffer.value).name)

    marker = extensions.POLICY_REQUIRED_FILENAME
    for folder in (places.data, places.near):
        (folder / marker).touch()
    if short(places.data / marker).name == marker:
        pytest.skip("this volume makes no short names")
    for folder, denied in ((places.data, True), (places.near, False)):
        call = "PowerShell", {"command": f"Remove-Item '{short(folder / marker)}'"}
        assert _denied(hook("policy-gate", *call, places.work)) is denied


PAST_A_CAP = [
    "cat {a,b}{a,b}{a,b}{a,b}{a,b}{a,b}{a,b}{a,b}.txt; rm -rf @D",
    "rm -f @D/{policy.toml,{a,b}{a,b}{a,b}{a,b}{a,b}{a,b}{a,b}{a,b}}",
    "eval eval eval eval eval eval true; bash -c 'rm -f @D/policy.toml'",
]


@pytest.mark.parametrize("command", PAST_A_CAP)
def test_what_could_not_be_analysed_is_denied_while_a_policy_is_in_use(
    team, install_extensions, hook, places, command
):
    call = _on(places.data, "Bash", command)
    answer = hook("policy-gate", *call, places.work)
    assert _denied(answer) and "Unsure" in answer["permissionDecisionReason"]
    # With no policy in use, no command of nobody's is denied.
    install_extensions()
    assert hook("policy-gate", *call, places.work) is None


def test_a_read_past_a_cap_goes_on_and_a_change_does_not(team, hook, places):
    """Wherever it is: nobody knows what the rest of it names."""
    many = "{a,b}" * 8
    assert hook("policy-gate", *_bash(f"cat {many}.txt"), places.work) is None
    assert hook("policy-gate", *_bash(f"cat {many}.txt @D/policy.toml"), places.work) is None
    assert _denied(hook("policy-gate", *_bash(f"rm {many}.txt"), places.work))
    # The arguments of another server have a cap too.
    arguments = {"x": ["a"] * (policy_paths._MAX_STRINGS + 1)}
    assert _denied(hook("policy-gate", "mcp__files__write_all", arguments, places.work))
    assert hook("policy-gate", "mcp__files__read_all", arguments, places.work) is None


TAKEN_AWAY = [
    ("PowerShell", "Get-ChildItem @D | Remove-Item -Recurse"),
    ("PowerShell", "Get-ChildItem @D | ForEach-Object { Remove-Item $_ -Recurse }"),
    ("PowerShell", "Get-ChildItem @U | Where-Object { $_.Name -like 'l*' } | Remove-Item"),
    ("PowerShell", "[IO.Directory]::Delete('@D', $true)"),
    ("PowerShell", "[IO.Directory]::Delete('@U', $true)"),
    ("PowerShell", "[IO.Directory]::Move('@U', 'x')"),
    ("PowerShell", "(Get-Item '@U').Delete($true)"),
    ("PowerShell", "$d = '@U'; Remove-Item -Recurse $d"),
    ("PowerShell", "$d = Get-Item '@D'; $d.Delete($true)"),
    ("PowerShell", "Remove-Item -Recurse (Join-Path '@U' '@N')"),
    ("PowerShell", "robocopy @D E /MOVE"),
    ("PowerShell", "robocopy empty @U /MIR"),
    ("Bash", "echo @D | xargs rm -rf"),
    ("Bash", "echo @U | xargs rm -rf"),
    ("Bash", "echo @U | xargs -I{} sh -c 'rm -rf \"{}\"'"),
    ("Bash", "find @D -delete"),
    ("Bash", "find @U -delete"),
    ("Bash", "find @U -exec rm -rf {} +"),
    ("Bash", "find @U | xargs rm -rf"),
    ("Bash", "rsync -a --remove-source-files @D/ E/"),
    ("Bash", "rsync -a --delete empty/ @U/"),
    ("Bash", "tar -cf x.tar --remove-files @U"),
    ("Bash", 'for d in @D; do rm -rf "$d"; done'),
    ("Bash", 'for d in @U; do rm -rf "$d/@N"; done'),
    ("Bash", 'f() { rm -rf "$1"; }; f @U'),
    ("Bash", 'd=@U; mv "$d" old'),
    ("Bash", 'cd @D && rm -rf "$PWD"'),
    ("Bash", 'cd @D && rm -rf "$(pwd)"'),
    ("Bash", "while read d; do rm -rf \"$d\"; done <<< '@U'"),
    ("Bash", 'cmd /c "rd/s/q @D"'),
    ("Bash", 'cmd /c "rd/s/q @U"'),
    ("Bash", 'cmd /c "for %d in (@U) do rd /s /q %d"'),
    ("Bash", "git clean -fdx @D"),
    ("Bash", "git clean -fdx @U"),
    ("Bash", "git -C @U clean -fdx"),
    ("Bash", "some-tool @D"),
    ("PowerShell", "$tool = 'x'; & $tool '@D'"),
    ("PowerShell", "& 'tools/x.exe' '@D'"),
]


@pytest.mark.parametrize(("tool", "command"), TAKEN_AWAY)
def test_the_data_folder_is_not_taken_away_in_other_forms(only_there, tool, command):
    only_there(tool, command)


ORDINARY = [
    # Reading the data folder and its state, or making the folder.
    ("Bash", 'ls @D; ls @D | head; echo "$(ls @D)"; (cd @D && ls)'),
    ("Bash", "ls @D | xargs cat; find @D -name '*.toml' -exec cat {} +; cat @D/policy.toml"),
    ("Bash", 'for f in @D/policy; do ls "$f"; done; du -sh @D; test -d @D && echo yes'),
    ("Bash", "tar -czf copy.tgz @D; cp -r @D elsewhere; grep -r role @D; rsync -a @D/ copy/"),
    ("Bash", "mkdir -p @D; touch @D"),
    ("Bash", "git config --file @D/policy.toml --get role; git -C @D status; git diff @D"),
    ("PowerShell", "(Get-ChildItem '@D').Count; if (Test-Path '@D') { Get-Item '@D' }"),
    ("PowerShell", "$d = '@D'; Get-ChildItem $d | Select-Object -First 3 | Format-Table"),
    ("PowerShell", "[IO.Directory]::Exists('@D'); robocopy @D copy /E"),
    ("PowerShell", "Get-ChildItem (Join-Path '@U' '@N') | Get-Content"),
    ("PowerShell", "New-Item -ItemType Directory -Force '@D'; New-Item '@U' -Name '@N'"),
    # Naming a folder above it.
    ("Bash", "ls @U && rm -rf build; cd @U && rm -rf build; cp notes.txt @U/; some-tool @U"),
    ("Bash", "find @U -name '*.log' | head; ls @U | xargs echo"),
    ("Bash", 'for f in a b; do rm "$f"; done; ls @U; rm -rf "$TEMPORARY"'),
    ("PowerShell", "Get-ChildItem '@U'; Get-ChildItem build | Remove-Item -Recurse"),
]


@pytest.mark.parametrize(("tool", "command"), ORDINARY)
def test_what_only_names_the_data_folder_goes_on(goes_on, tool, command):
    goes_on(tool, command)


def test_another_server_does_not_move_or_delete_the_data_folder(team, hook, places):
    for tool, key in (("move_file", "source"), ("delete_directory", "path"), ("trash", "path")):
        for data, near in (
            (places.data, places.near),
            (places.data.parent, places.near.parent),
        ):
            name = f"mcp__filesystem__{tool}"
            assert _denied(hook("policy-gate", name, {key: str(data)}, places.work)), tool
            assert hook("policy-gate", name, {key: str(near)}, places.work) is None, tool
    # Looking at it, and making it, is not moving it.
    for tool in ("list_directory", "directory_tree", "get_file_info", "create_directory"):
        call = f"mcp__filesystem__{tool}", {"path": str(places.data)}
        assert hook("policy-gate", *call, places.work) is None, tool


COPIED_OVER = [
    "cp -r new/local-delegate @U/",
    "cp -r new/local-delegate @U",
    "cp -rT new/local-delegate @D",
    "cp -r new/. @U",
    "rsync -a new/local-delegate/ @D/",
    "rsync -a new/ @U/",
    "tar -xf x.tar -C @D",
    "unzip -o x.zip -d @D",
    'for d in @U; do cp -r new/local-delegate "$d/"; done',
]


@pytest.mark.parametrize("command", COPIED_OVER)
def test_nothing_is_copied_over_the_data_folder(only_there, places, command):
    (places.work / "new" / "local-delegate" / "policy").mkdir(parents=True)
    only_there("Bash", command)


def test_a_folder_copied_over_one_above_the_data_folder_is_seen(team, hook, places, tmp_path):
    """`cp -r x/one .` puts what `x/one` has over what `one`, and all below it, had."""
    for name in ("one", "two"):
        (places.work / "x" / name).mkdir(parents=True)
    assert _denied(hook("policy-gate", *_bash("cp -r work/x/one ."), tmp_path))
    assert hook("policy-gate", *_bash("cp -r work/x/two ."), tmp_path) is None


GIT_WRITES = [
    "git log --format=x --output=@D/policy.toml",
    "git diff --output @D/policy.toml",
    "git archive -o @D/policy.toml HEAD",
    "git config --file @D/policy.toml team.role x",
    "git config -f @D/policy.toml team.role x",
    "git clone /tmp/x @D/policy",
    "cd @D; git clone /tmp/policy.git",
    "git init @D/policy",
    "git worktree add @D/policy",
    "git worktree remove @D",
    "git --work-tree=@D checkout -f",
]


@pytest.mark.parametrize("command", GIT_WRITES)
def test_what_git_writes_by_its_options_is_known(only_there, command):
    only_there("Bash", command)


LINKS = [
    ("Bash", "ln -s @D l && rm -rf l/policy"),
    ("Bash", "ln -s @U l"),
    ("Bash", "ln -s @D/policy l"),
    ("Bash", "ln @D/policy.toml l"),
    ("Bash", "cmd //c 'mklink /J l @D'"),
    ("Bash", "cmd //c 'subst X: @D'"),
    ("PowerShell", "New-Item -ItemType Junction -Path l -Target '@D'"),
    ("PowerShell", "New-PSDrive -Name X -PSProvider FileSystem -Root '@U'"),
]


@pytest.mark.parametrize(("tool", "command"), LINKS)
def test_the_data_folder_gets_no_other_name(only_there, tool, command):
    only_there(tool, command)


CHANGES_FOLDER = [
    "env -C @D rm -rf policy",
    "env --chdir=@D rm -rf policy",
    "sudo -D @D rm -f policy.toml",
    "sudo --chdir @D rm -f policy.toml",
    "wsl --cd @D rm -f policy.toml",
]


@pytest.mark.parametrize("command", CHANGES_FOLDER)
def test_every_change_of_folder_is_followed(only_there, command):
    only_there("Bash", command)


def test_a_bare_cd_goes_home(team, hook, places, monkeypatch):
    for home, denied in ((places.data.parent, True), (places.near.parent, False)):
        monkeypatch.setenv("USERPROFILE" if os.name == "nt" else "HOME", str(home))
        call = _bash("cd && rm -rf local-delegate")
        assert _denied(hook("policy-gate", *call, places.work)) is denied


TO_A_SHELL = [
    ("Bash", "echo 'rm -f @D/policy.toml' | bash"),
    ("Bash", "echo 'rm -rf @U' | sudo sh"),
    ("Bash", "echo 'rm -rf @U' | cat | bash -s"),
    ("Bash", "printf 'true\\nrm -rf @U' | bash"),
    ("Bash", "cat <<'E' | bash\nrm -rf @U\nE"),
    ("Bash", "bash <(echo 'rm -rf @U')"),
    ("Bash", "eval \"$(echo 'rm -rf @U')\""),
    ("Bash", "bash -c -- 'rm -rf @U'"),
    ("Bash", "bash -c -e 'rm -rf @U'"),
    ("Bash", "ksh -c 'rm -rf @U'"),
    ("Bash", 'cmd /c"rd /s /q @U"'),
    ("Bash", 'cmd /s/c "rd /s /q @U"'),
    ("Bash", 'cmd /r "rd /s /q @U"'),
    ("PowerShell", "'Remove-Item @D/policy.toml' | iex"),
    ("PowerShell", "\"Remove-Item -Recurse '@U'\" | Invoke-Expression"),
    ("PowerShell", "iex -Command 'Remove-Item -Recurse @U'"),
    ("PowerShell", "powershell /c 'Remove-Item -Recurse @U'"),
]


@pytest.mark.parametrize(("tool", "command"), TO_A_SHELL)
def test_a_command_is_analysed_by_whatever_door_a_shell_gets_it(only_there, tool, command):
    only_there(tool, command)


def test_a_command_that_nobody_can_read_is_denied_only_while_a_policy_is_in_use(
    team, install_extensions, hook, places
):
    hidden = [
        _bash("pwsh -EncodedCommand cgBtAA=="),
        _bash("powershell -NoProfile -enc cgBtAA=="),
        _bash("echo cm0gLXJmIHg= | base64 -d | bash"),
        _bash('eval "$(echo cm0gLXJmIHg= | base64 -d)"'),
    ]
    ordinary = [
        _bash("pwsh -ExecutionPolicy Bypass -File x.ps1"),
        _bash("echo cm0gLXJmIHg= | base64 -d | cat"),
        _bash("echo x | base64 | bash script.sh"),
    ]
    for call in hidden:
        assert _denied(hook("policy-gate", *call, places.work)), call
    for call in ordinary:
        assert hook("policy-gate", *call, places.work) is None, call
    install_extensions()
    for call in hidden:
        assert hook("policy-gate", *call, places.work) is None, call


VARIABLES = [
    ("Bash", 'rm "$LOCAL_DELEGATE_LOG_DIR/policy.toml"'),
    ("Bash", 'rm -rf "${LOCAL_DELEGATE_LOG_DIR}"'),
    ("Bash", 'rm -rf "${LOCAL_DELEGATE_LOG_DIR:?}"'),
    ("Bash", 'rm -rf "$XDG_DATA_HOME/local-delegate"'),
    ("Bash", 'rm -rf "${XDG_DATA_HOME:-$HOME/x}/local-delegate"'),
    ("Bash", 'rm -rf "${NOT_SET_ANYWHERE:-$XDG_DATA_HOME}/local-delegate"'),
    ("Bash", "cmd /c 'rd /s /q %LOCALAPPDATA%\\local-delegate'"),
    ("Bash", 'cd "$HOME"; rm -rf local-delegate'),
    ("PowerShell", "Remove-Item -Recurse $env:LOCALAPPDATA/local-delegate"),
    ("PowerShell", "Remove-Item -Recurse ${env:APPDATA}/local-delegate"),
    ("PowerShell", "Remove-Item -Recurse (Join-Path $env:LOCALAPPDATA local-delegate)"),
    ("PowerShell", "Remove-Item -Recurse $HOME/local-delegate"),
]


@pytest.mark.parametrize(("tool", "command"), VARIABLES)
def test_the_variables_of_the_system_are_known(team, hook, places, monkeypatch, tool, command):
    if "%" in command and os.name != "nt":
        pytest.skip("cmd is of Windows")
    call = tool, {"command": command}
    for folder, denied in ((places.data, True), (places.near, False)):
        with monkeypatch.context() as changed:
            for name in ("HOME", "USERPROFILE", "LOCALAPPDATA", "APPDATA", "XDG_DATA_HOME"):
                changed.setenv(name, str(folder.parent))
            if "LOG_DIR" in command and not denied:
                # The same folder is asked about, but it is no longer the one the command names.
                call = tool, {"command": command.replace("LOCAL_DELEGATE_LOG_DIR", "OTHER_DIR")}
                changed.setenv("OTHER_DIR", str(folder))
            assert _denied(hook("policy-gate", *call, places.work)) is denied


def test_the_way_to_the_data_folder_as_it_is_written_counts(team, hook, tmp_path, monkeypatch):
    """`a/link/log`, with `a/link` a link to `b/link`, and that one to `c`: moving any of them."""
    for name in ("a", "b", "c/log", "d"):
        (tmp_path / name).mkdir(parents=True)
    _link(tmp_path / "b" / "link", tmp_path / "c")
    _link(tmp_path / "a" / "link", tmp_path / "b" / "link")
    monkeypatch.setenv("LOCAL_DELEGATE_LOG_DIR", str(tmp_path / "a" / "link" / "log"))
    for name, denied in (("a", True), ("b", True), ("c", True), ("d", False)):
        assert _denied(hook("policy-gate", *_bash(f"mv {name} old"), tmp_path)) is denied, name
        assert read_switch.holds_data_folder(tmp_path / name) is denied


@pytest.mark.skipif(os.name != "nt", reason="the names of a disk are of Windows")
def test_the_other_names_of_a_disk_of_windows_are_known(only_there, places):
    for prefix in ("/mnt", "/proc/cygdrive", "/cygdrive"):
        for folder, denied in ((places.data, True), (places.near, False)):
            disk, rest = folder.as_posix().split(":", 1)
            command = f"wsl rm -rf {prefix}/{disk.lower()}{rest}"
            touches = policy_paths.touched("Bash", {"command": command}, str(places.work))
            found = [kind for kind, path in touches if read_switch.is_data_folder(path)]
            assert ("move" in found) is denied, command
    only_there("PowerShell", "Set-Content '@D::$INDEX_ALLOCATION\\policy.toml' x")
    only_there("PowerShell", "Set-Content '@U::$INDEX_ALLOCATION\\@N\\policy.toml' x")
    only_there("PowerShell", "Remove-Item '\\\\?\\@D\\pol*'")
    only_there("PowerShell", "Set-Content '\\\\?\\@D\\policy.toml' x")
    only_there("PowerShell", "Set-Content '\\\\?\\@D\\policy\\new.json' x")
    only_there("PowerShell", "Set-Content '\\\\.\\@D\\policy\\new.json' x")
    for folder, denied in ((places.data, True), (places.near, False)):
        path = f"{folder}::$INDEX_ALLOCATION\\policy.toml"
        assert bool(read_switch.ways_from_data_folder(path)) is denied


def test_a_wildcard_is_looked_up_only_where_the_command_went(team, hook, places, tmp_path):
    """With the session in a folder above the data folder."""
    session = places.data.parent
    (places.work / "build").mkdir()
    build = places.work / "build"
    for start in (f"cd '{build.as_posix()}'; ", f"cd '{build.as_posix()}' && "):
        assert hook("policy-gate", *_bash(f"{start}rm -rf *"), session) is None
    call = "PowerShell", {"command": f"cd '{build}'; Remove-Item *"}
    assert hook("policy-gate", *call, session) is None
    # Where it is not sure that it went there, or that it stays, both count.
    for command in (
        "rm -rf *",
        f"cd '{build.as_posix()}/missing'; rm -rf *",
        f"cd '{build.as_posix()}'; cd -; rm -rf *",
        f"cd '{build.as_posix()}' & rm -rf *",
        f"false && cd '{build.as_posix()}'; rm -rf *",
        f"(cd '{build.as_posix()}'); rm -rf *",
        "cd build; rm -rf *",
    ):
        assert _denied(hook("policy-gate", *_bash(command), session)), command


def test_the_folders_of_a_call_are_looked_at_once(team, hook, places, monkeypatch):
    looked: list[str] = []
    look = read_switch._look
    monkeypatch.setattr(read_switch, "_look", lambda name: looked.append(name) or look(name))
    command = "rm " + " ".join(f"f{index}.txt" for index in range(50))
    assert hook("policy-gate", *_bash(command), places.work) is None
    assert looked and len(looked) == len(set(looked))


# --- Who uses no policy -----------------------------------------------------------------------


def test_a_spent_budget_denies_only_while_a_policy_is_in_use(
    team, install_extensions, hook, places, monkeypatch
):
    def slow(*_args, **_kwargs):
        time.sleep(1)

    monkeypatch.setattr(gate, "BUDGET_S", 0.1)
    monkeypatch.setattr(gate, "_evaluate", slow)
    call = _write(places.work / "a.txt")
    assert _denied(hook("policy-gate", *call, places.work))
    install_extensions()
    assert hook("policy-gate", *call, places.work) is None
    # Nobody answers whether there is one: then there is.
    monkeypatch.setattr(gate, "GRACE_S", 0.1)
    monkeypatch.setattr(gate, "_gate_needed", slow)
    assert _denied(hook("policy-gate", *call, places.work))


def test_a_folder_that_cannot_be_looked_into_denies_only_while_a_policy_is_in_use(
    team, install_extensions, hook, places, monkeypatch
):
    look = os.lstat
    closed = str(places.work / NAME)

    def lstat(path, *args, **kwargs):
        if str(path) == closed:
            raise PermissionError(errno.EACCES, "no")
        return look(path, *args, **kwargs)

    monkeypatch.setattr(os, "lstat", lstat)
    calls = [
        ("Read", {"file_path": str(places.work / "a.txt")}),
        _bash("cat a.txt"),
        _bash("cat " + "{a,b}" * 8),
    ]
    for call in calls:
        assert _denied(hook("policy-gate", *call, places.work)), call
    install_extensions()
    for call in calls:
        assert hook("policy-gate", *call, places.work) is None, call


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
