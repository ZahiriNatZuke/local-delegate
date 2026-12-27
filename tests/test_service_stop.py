"""Tests of `local-delegate service stop|start` (issue #820).

Everything is doubled: the runner, `/api/daemon`, the port, the clock, the signal and the spawn
come from `update.Options` (and `os.kill` from monkeypatch). No real process is touched.
"""

from __future__ import annotations

import os
import subprocess

import pytest

from local_delegate import checks, cli, install, service, update

PID = 41176
MECHANISMS = ["win32", "darwin", "linux"]
STOP_PREFIX = {
    "win32": ["schtasks", "/End"],
    "darwin": ["launchctl", "bootout"],
    "linux": ["systemctl", "--user", "stop"],
}
START_PREFIX = {
    "win32": ["schtasks", "/Run"],
    "darwin": ["launchctl", "kickstart"],
    "linux": ["systemctl", "--user", "restart"],
}


class Machine:
    """A daemon, a service manager and a port, all in memory."""

    def __init__(
        self,
        platform: str,
        *,
        pid: int | None = PID,
        registered: bool = True,
        stop_kills: bool = False,
        signal_kills: bool = True,
        start_brings: int | None = 500,
        respawns: int | None = None,
        foreign_listener: bool = False,
        owner: int | None = None,
        agent_brings: int | str | None = "same",
        unload_delay: int = 0,
    ):
        self.platform = platform
        self.pid = pid
        self.registered = registered
        self.loaded = registered
        self.stop_kills = stop_kills
        self.signal_kills = signal_kills
        self.start_brings = start_brings
        self.respawns = respawns
        self.foreign_listener = foreign_listener
        # Who listens on the port; None means the daemon that answers.
        self.owner = owner
        self.agent_brings = start_brings if agent_brings == "same" else agent_brings
        self.unload_delay = unload_delay
        self.unloading = 0
        self.calls: list[list[str]] = []
        self.killed: list[int] = []
        self.spawned: list[list[str]] = []
        self.ticks = 0.0

    def runner(self, argv):
        self.calls.append(list(argv))
        code = 0
        listener = self.pid if self.owner is None else self.owner
        output = ""
        if argv[0] == "netstat":
            port = checks.daemon_host_port()[1]
            if listener is not None and argv[-1] == "TCP":
                output = f"  TCP    127.0.0.1:{port}    0.0.0.0:0    LISTENING    {listener}\n"
        elif argv[0] == "lsof":
            output = "" if listener is None else f"{listener}\n"
        elif argv[:2] == ["launchctl", "print"]:
            code = 0 if self.loaded or self.unloading else 1
            self.unloading = max(0, self.unloading - 1)
        elif argv[:2] == ["launchctl", "bootout"] and not self.loaded:
            code = 3
        elif argv[:2] == ["schtasks", "/Query"] or argv[2:3] == ["cat"]:
            code = 0 if self.registered else 1
        elif argv[: len(STOP_PREFIX[self.platform])] == STOP_PREFIX[self.platform]:
            if argv[0] == "launchctl":
                self.unloading = self.unload_delay
            self.loaded = False
            if self.stop_kills:
                self.pid = None
        elif argv[:2] == ["launchctl", "bootstrap"]:
            self.loaded = True
            # The lock is taken while a daemon runs: the agent's own `serve` exits.
            self.pid = self.agent_brings if self.pid is None else self.pid
        elif argv[: len(START_PREFIX[self.platform])] == START_PREFIX[self.platform]:
            self.pid = self.start_brings
        return subprocess.CompletedProcess(argv, code, output, "")

    def kill(self, pid, sig):
        self.killed.append(pid)
        if self.signal_kills and pid == self.pid:
            self.pid = self.respawns

    def clock(self):
        self.ticks += 1.0
        return self.ticks

    def spawn(self, argv):
        self.spawned.append(argv)
        self.pid = self.start_brings

    def status(self, host, port):
        return None if self.pid is None else {"pid": self.pid, "version": "9.9.9"}

    def port_taken(self, host, port):
        return self.pid is not None or self.foreign_listener

    def ran(self, prefix):
        return any(call[: len(prefix)] == prefix for call in self.calls)


@pytest.fixture
def make(monkeypatch, tmp_path):
    def build(platform, **kwargs):
        monkeypatch.setattr(update.sys, "platform", platform)
        machine = Machine(platform, **kwargs)
        monkeypatch.setattr(update.os, "kill", machine.kill)
        monkeypatch.setattr(service, "_sleep", lambda seconds: None)
        opts = update.Options(
            home=tmp_path,
            runner=machine.runner,
            daemon_status=machine.status,
            port_taken=machine.port_taken,
            sleep=lambda seconds: None,
            clock=machine.clock,
            spawn=machine.spawn,
        )
        return machine, opts

    return build


@pytest.fixture(autouse=True)
def _english(monkeypatch):
    monkeypatch.setenv("LOCAL_DELEGATE_LANG", "en")


# --- stop --------------------------------------------------------------------


@pytest.mark.parametrize("platform", MECHANISMS)
def test_the_process_that_survives_the_service_stop_is_terminated(make, capsys, platform):
    machine, opts = make(platform)
    assert service.stop(opts=opts, env={}) == 0
    assert machine.ran(STOP_PREFIX[platform])
    assert machine.killed == [PID]
    assert not machine.ran(START_PREFIX[platform])
    assert machine.spawned == []
    out = capsys.readouterr().out
    assert "daemon stopped" in out and "inference backend was not touched" in out


@pytest.mark.parametrize("platform", MECHANISMS)
def test_nothing_is_terminated_when_the_service_stop_was_enough(make, platform):
    machine, opts = make(platform, stop_kills=True)
    assert service.stop(opts=opts, env={}) == 0
    assert machine.killed == []


@pytest.mark.parametrize("platform", MECHANISMS)
def test_without_a_service_the_confirmed_pid_is_terminated(make, platform):
    machine, opts = make(platform, registered=False)
    assert service.stop(opts=opts, env={}) == 0
    assert machine.killed == [PID]
    assert not machine.ran(STOP_PREFIX[platform])


@pytest.mark.parametrize("registered", [True, False])
@pytest.mark.parametrize("platform", MECHANISMS)
def test_a_daemon_that_was_already_stopped_exits_zero_and_says_so(
    make, capsys, platform, registered
):
    machine, opts = make(platform, pid=None, registered=registered)
    assert service.stop(opts=opts, env={}) == 0
    assert machine.killed == []
    assert "already stopped" in capsys.readouterr().out


@pytest.mark.parametrize("platform", MECHANISMS)
def test_a_daemon_that_stays_up_exits_nonzero(make, capsys, platform):
    _, opts = make(platform, signal_kills=False)
    assert service.stop(opts=opts, env={}) == 1
    out = capsys.readouterr().out
    assert f"still answers (pid {PID}" in out and "daemon stopped" not in out


def test_a_respawned_daemon_is_reported_and_its_new_pid_is_not_terminated(make, capsys):
    machine, opts = make("linux", respawns=77)
    assert service.stop(opts=opts, env={}) == 1
    assert machine.killed == [PID]
    assert "pid 77" in capsys.readouterr().out


@pytest.mark.parametrize("registered", [True, False])
@pytest.mark.parametrize("platform", MECHANISMS)
def test_a_port_that_no_daemon_confirms_gets_no_signal(make, capsys, platform, registered):
    machine, opts = make(platform, pid=None, registered=registered, foreign_listener=True)
    assert service.stop(opts=opts, env={}) == 1
    assert machine.killed == []
    assert "no daemon confirms it" in capsys.readouterr().out


def test_the_test_service_name_never_stops_the_real_task(make):
    machine, opts = make("win32", stop_kills=True)
    env = {service.TEST_NAME_ENV: "local-delegate-test-x"}
    assert service.stop(opts=opts, env=env) == 0
    assert ["schtasks", "/End", "/TN", "local-delegate-test-x"] in machine.calls
    assert not any(update.TASK_NAME in call for call in machine.calls)


# --- start -------------------------------------------------------------------


@pytest.mark.parametrize("platform", MECHANISMS)
def test_start_leaves_a_running_daemon_alone(make, capsys, platform):
    machine, opts = make(platform)
    assert service.start(opts=opts, env={}) == 0
    assert machine.calls == [] and machine.spawned == [] and machine.killed == []
    assert "already running" in capsys.readouterr().out


@pytest.mark.parametrize("platform", MECHANISMS)
def test_start_uses_the_registered_mechanism(make, capsys, platform):
    machine, opts = make(platform, pid=None)
    assert service.start(opts=opts, env={}) == 0
    assert machine.ran(START_PREFIX[platform])
    assert machine.spawned == [] and machine.killed == []
    assert "pid 500" in capsys.readouterr().out


@pytest.mark.parametrize("platform", MECHANISMS)
def test_start_without_a_service_spawns_it_detached(make, platform):
    machine, opts = make(platform, pid=None, registered=False)
    assert service.start(opts=opts, env={}) == 0
    assert machine.spawned == [update._serve_argv()]
    assert not machine.ran(START_PREFIX[platform])


@pytest.mark.parametrize("platform", MECHANISMS)
def test_start_exits_nonzero_when_the_daemon_never_answers(make, capsys, platform):
    _, opts = make(platform, pid=None, start_brings=None)
    assert service.start(opts=opts, env={}) == 1
    assert "did not answer" in capsys.readouterr().out


# --- macOS: `stop` unloads the LaunchAgent, and it is still the mechanism ----


def _write_plist(home):
    plist = update.launch_agent_plist(home, update.LAUNCH_LABEL)
    plist.parent.mkdir(parents=True)
    plist.write_text("<plist/>", "utf-8")
    return plist


@pytest.mark.parametrize("entry", ["start", "restart"])
def test_an_unloaded_launch_agent_is_loaded_again(make, tmp_path, entry):
    """After `service stop`, both `service start` and `update` go back through launchd."""
    plist = _write_plist(tmp_path)
    machine, opts = make("darwin", stop_kills=True)
    assert service.stop(opts=opts, env={}) == 0
    if entry == "start":
        assert service.start(opts=opts, env={}) == 0
    else:
        assert update.restart_daemon(opts, out=lambda *a: None) == 0
    loads = [c for c in machine.calls if c[:2] == ["launchctl", "bootstrap"]]
    assert len(loads) == 1 and loads[0][-1] == str(plist)
    assert machine.spawned == []


def test_stop_does_not_unload_a_launch_agent_that_is_not_loaded(make, tmp_path):
    _write_plist(tmp_path)
    machine, opts = make("darwin", pid=None)
    machine.loaded = False
    assert service.stop(opts=opts, env={}) == 0
    assert not machine.ran(["launchctl", "bootout"])


# --- uninstall ---------------------------------------------------------------

REMOVE_PREFIX = {
    "win32": ["schtasks", "/Delete"],
    "darwin": ["launchctl", "bootout"],
    "linux": ["systemctl", "--user", "disable"],
}


def _uninstall(opts, platform, env=None):
    return service.uninstall(platform=platform, env=env or {}, opts=opts)


def _register(platform, home):
    """The file that `service install` leaves behind, where there is one."""
    if platform == "darwin":
        return _write_plist(home)
    if platform == "linux":
        unit = home / ".config" / "systemd" / "user" / update.SYSTEMD_UNIT
        unit.parent.mkdir(parents=True)
        unit.write_text("[Unit]", "utf-8")
        return unit
    return None


@pytest.mark.parametrize("platform", MECHANISMS)
def test_uninstall_terminates_the_live_daemon_and_then_removes(
    make, monkeypatch, tmp_path, platform
):
    file = _register(platform, tmp_path)
    machine, opts = make(platform)
    registered_at_kill: list[bool] = []
    real_kill = machine.kill

    def kill(pid, sig):
        # The registration (file, or the Windows task) must still be there.
        removed = machine.ran(["schtasks", "/Delete"]) or (file is not None and not file.exists())
        registered_at_kill.append(not removed)
        real_kill(pid, sig)

    monkeypatch.setattr(update.os, "kill", kill)
    assert _uninstall(opts, platform) == 0
    assert machine.killed == [PID] and registered_at_kill == [True]
    assert file is None or not file.exists()
    if platform == "win32":
        assert machine.ran(REMOVE_PREFIX[platform])


@pytest.mark.parametrize("platform", MECHANISMS)
def test_uninstall_without_a_live_daemon_sends_no_signal(make, tmp_path, platform):
    file = _register(platform, tmp_path)
    machine, opts = make(platform, pid=None)
    assert _uninstall(opts, platform) == 0
    assert machine.killed == []
    assert file is None or not file.exists()


@pytest.mark.parametrize("platform", MECHANISMS)
def test_uninstall_without_a_service_still_stops_the_confirmed_daemon(make, capsys, platform):
    machine, opts = make(platform, registered=False)
    assert _uninstall(opts, platform) == 0
    assert machine.killed == [PID]
    assert not machine.ran(REMOVE_PREFIX[platform])
    assert "was not registered" in capsys.readouterr().out


@pytest.mark.parametrize("platform", MECHANISMS)
def test_uninstall_keeps_the_registration_while_the_daemon_answers(
    make, capsys, tmp_path, platform
):
    file = _register(platform, tmp_path)
    machine, opts = make(platform, signal_kills=False)
    assert _uninstall(opts, platform) == 1
    removals = [
        c for c in machine.calls if c[: len(REMOVE_PREFIX[platform])] == REMOVE_PREFIX[platform]
    ]
    # On macOS `bootout` is also how it is stopped: once, and the plist stays.
    assert len(removals) == (1 if platform == "darwin" else 0)
    assert file is None or file.exists()
    assert "was not removed" in capsys.readouterr().out


def test_uninstall_removes_but_exits_nonzero_when_the_port_stays_taken(make, capsys):
    machine, opts = make("win32", pid=None, foreign_listener=True)
    assert _uninstall(opts, "win32") == 1
    assert machine.ran(REMOVE_PREFIX["win32"]) and machine.killed == []
    assert "no daemon confirms it" in capsys.readouterr().out


@pytest.mark.parametrize("platform", MECHANISMS)
def test_uninstall_under_a_test_name_never_touches_the_real_service(make, platform):
    machine, opts = make(platform)
    env = {service.TEST_NAME_ENV: "local-delegate-test-x"}
    assert _uninstall(opts, platform, env) == 0
    assert machine.killed == [] and machine.pid in (PID, None)
    text = " ".join(" ".join(c) for c in machine.calls)
    assert "local-delegate-test-x" in text
    for real in (update.TASK_NAME, update.LAUNCH_LABEL, update.SYSTEMD_UNIT):
        assert real not in text


@pytest.mark.parametrize("platform", MECHANISMS)
def test_stop_under_a_test_name_never_signals_the_process_on_the_port(make, platform):
    machine, opts = make(platform)
    env = {service.TEST_NAME_ENV: "local-delegate-test-x"}
    assert service.stop(opts=opts, env=env) == 1
    assert machine.killed == []


def test_status_counts_an_unloaded_launch_agent_as_registered(make, tmp_path):
    _write_plist(tmp_path)
    machine, _ = make("darwin")
    machine.loaded = False
    code = service.status(runner=machine.runner, platform="darwin", env={}, home=tmp_path)
    assert code == 0


# --- only a verified pid is signalled ----------------------------------------


def _run(command, opts, platform):
    if command == "stop":
        return service.stop(opts=opts, env={})
    if command == "uninstall":
        return service.uninstall(platform=platform, env={}, opts=opts)
    return update.restart_daemon(opts)


@pytest.mark.parametrize("command", ["stop", "uninstall", "restart"])
@pytest.mark.parametrize("platform", ["win32", "linux"])
@pytest.mark.parametrize(
    "pid", [-1, 0, 1, True, "123", os.getpid()], ids=["-1", "0", "1", "bool", "text", "own"]
)
def test_a_bogus_pid_gets_no_signal(make, monkeypatch, command, platform, pid):
    machine, opts = make(platform, pid=pid, registered=False)
    # Even if the port seemed to be owned by it.
    monkeypatch.setattr(update, "_port_owners", lambda opts, port: [pid])
    _run(command, opts, platform)
    assert machine.killed == []


@pytest.mark.parametrize("command", ["stop", "uninstall", "restart"])
@pytest.mark.parametrize("platform", ["win32", "linux"])
@pytest.mark.parametrize("pid", [PID, 10**30], ids=["other", "huge"])
def test_a_pid_that_does_not_own_the_port_gets_no_signal(make, capsys, command, platform, pid):
    machine, opts = make(platform, pid=pid, owner=999, registered=False)
    _run(command, opts, platform)
    assert machine.killed == []
    assert "is not terminated" in capsys.readouterr().out


@pytest.mark.parametrize("command", ["stop", "uninstall"])
def test_without_lsof_nothing_is_signalled_and_it_says_why(make, capsys, command):
    machine, opts = make("linux", registered=False)
    real = machine.runner

    def runner(argv):
        if argv[0] == "lsof":
            return subprocess.CompletedProcess(argv, 127, "", "not found")
        return real(argv)

    opts.runner = runner
    assert _run(command, opts, "linux") == 1
    assert machine.killed == []
    assert "lsof" in capsys.readouterr().out


@pytest.mark.parametrize("answer", ["ss", "nothing"])
def test_on_linux_ss_names_the_owner_when_lsof_is_missing(make, answer):
    """A minimal distribution has no `lsof`: without the fallback `update` could not restart."""
    machine, opts = make("linux", registered=False)
    real = machine.runner
    line = f'LISTEN 0 2048 127.0.0.1:9393 0.0.0.0:* users:(("python",pid={PID},fd=6))\n'

    def runner(argv):
        if argv[0] == "lsof":
            return subprocess.CompletedProcess(argv, 127, "", "not found")
        if argv[0] == "ss":
            return subprocess.CompletedProcess(argv, 0, line if answer == "ss" else "", "")
        return real(argv)

    opts.runner = runner
    assert service.stop(opts=opts, env={}) == (0 if answer == "ss" else 1)
    assert machine.killed == ([PID] if answer == "ss" else [])  # control: no owner, no signal


def test_an_overflowing_signal_is_reported_and_not_raised(make, monkeypatch, capsys):
    _, opts = make("linux", registered=False)

    def overflow(pid, sig):
        raise OverflowError("too big")

    monkeypatch.setattr(update.os, "kill", overflow)
    assert service.stop(opts=opts, env={}) == 1
    assert "too big" in capsys.readouterr().out


def test_a_listener_is_found_whatever_language_netstat_speaks(make):
    _, opts = make("win32")
    port = checks.daemon_host_port()[1]
    output = (
        f"  TCP    127.0.0.1:51000    127.0.0.1:{port}    HERGESTELLT    5\n"
        f"  TCP    127.0.0.1:{port}    0.0.0.0:0    ABHÖREN    {PID}\n"
    )
    opts.runner = lambda argv: subprocess.CompletedProcess(argv, 0, output, "")
    assert update._port_owners(opts, port) == [PID]


OTHER = 6636


@pytest.mark.parametrize("command", ["stop", "uninstall", "restart"])
@pytest.mark.parametrize("platform", MECHANISMS)
def test_the_daemon_is_stopped_beside_another_listener_on_the_same_port(make, command, platform):
    """#822: a tunnel listens on the same port number on another interface, and is listed first."""
    machine, opts = make(platform, registered=False)
    real = machine.runner
    port = checks.daemon_host_port()[1]

    def runner(argv):
        done = real(argv)
        if argv[0] == "netstat" and argv[-1] == "TCP":
            first = f"  TCP    100.64.0.7:{port}    0.0.0.0:0    LISTENING    {OTHER}\n"
            return subprocess.CompletedProcess(argv, 0, first + done.stdout, "")
        if argv[0] == "lsof" and done.stdout:
            return subprocess.CompletedProcess(argv, 0, f"{OTHER}\n{done.stdout}", "")
        return done

    opts.runner = runner
    if command == "restart":
        assert update.restart_daemon(opts, out=lambda *a: None) == 0
    else:
        assert _run(command, opts, platform) == 0
    assert machine.killed == [PID]  # the daemon, and never the other listener


def test_only_listeners_of_the_port_can_be_signalled(make):
    """Control of #822: being listed beside the daemon does not make any pid a target."""
    _, opts = make("win32", registered=False)
    port = checks.daemon_host_port()[1]
    assert update._owns_daemon_port(opts, PID, port)
    assert not update._owns_daemon_port(opts, PID + 1, port)


@pytest.mark.parametrize("answers", [True, False], ids=["same-pid", "gone"])
def test_the_second_signal_needs_the_pid_to_answer_again(make, monkeypatch, answers):
    machine, opts = make("linux", signal_kills=False)
    # Even if it still held the port: a pid that stops answering is not confirmed any more.
    monkeypatch.setattr(update, "_port_owners", lambda opts, port: [PID])
    real = machine.runner

    def runner(argv):
        if argv[:3] == ["systemctl", "--user", "restart"]:
            if not answers:
                machine.pid = None
            return subprocess.CompletedProcess(argv, 1, "", "boom")
        return real(argv)

    opts.runner = runner
    update.restart_daemon(opts, out=lambda *a: None)
    assert machine.killed == ([PID] if answers else [])


# --- macOS: an unloaded or broken LaunchAgent --------------------------------


@pytest.mark.parametrize("command", ["stop", "uninstall", "restart"])
def test_a_daemon_beside_an_unloaded_agent_is_terminated(make, tmp_path, command):
    plist = _write_plist(tmp_path)
    machine, opts = make("darwin")
    machine.loaded = False
    assert _run(command, opts, "darwin") == 0
    assert machine.killed == [PID]
    if command == "restart":
        assert machine.ran(["launchctl", "bootstrap"]) and machine.pid == 500
    else:
        assert not machine.ran(["launchctl", "bootout"])
    assert plist.exists() is (command != "uninstall")


def test_install_refreshes_a_daemon_beside_an_unloaded_agent(make, tmp_path, monkeypatch):
    monkeypatch.setattr(install, "is_simulated_home", lambda home: False)
    _write_plist(tmp_path)
    machine, opts = make("darwin")
    machine.loaded = False
    actions = update.plan_daemon_restart(opts)
    assert install.apply(actions, dry_run=False, out=lambda *a: None) == 0
    assert machine.killed == [PID] and machine.pid == 500


@pytest.mark.parametrize("entry", ["start", "restart"])
def test_an_agent_that_loads_but_never_serves_gives_way(make, tmp_path, capsys, entry):
    _write_plist(tmp_path)
    machine, opts = make("darwin", pid=None, agent_brings=None)
    machine.loaded = False
    if entry == "start":
        assert service.start(opts=opts, env={}) == 0
    else:
        assert update.restart_daemon(opts) == 0
    assert machine.ran(["launchctl", "bootout"])
    assert machine.spawned == [update._serve_argv()] and machine.pid == 500
    assert "local-delegate service install" in capsys.readouterr().out


@pytest.mark.parametrize("entry", ["start", "restart"])
@pytest.mark.parametrize("code", [0, 78])
def test_an_agent_that_refuses_its_configuration_is_left_alone(
    make, tmp_path, capsys, monkeypatch, entry, code
):
    """#826: the cause first, no advice to reinstall and no daemon with this shell's environment."""
    _write_plist(tmp_path)
    machine, opts = make("darwin", pid=None, agent_brings=None)
    machine.loaded = False
    real = opts.runner

    def runner(argv):
        done = real(argv)
        if argv[:2] == ["launchctl", "print"] and machine.loaded:
            done.stdout = f"\tstate = not running\n\truns = 1\n\tlast exit code = {code}\n"
        return done

    opts.runner = runner
    monkeypatch.setattr(update, "_refusal_cause", lambda since: "THE CAUSE")
    run = service.start(opts=opts, env={}) if entry == "start" else update.restart_daemon(opts)
    assert run == 1
    out = capsys.readouterr().out
    assert "service install" not in out
    assert out.index("THE CAUSE") < out.index("ERROR")
    assert machine.spawned == [] and not machine.ran(["launchctl", "bootout"])
    assert machine.ticks < 10  # it does not wait out the whole margin


@pytest.mark.parametrize("said", ["last exit code = 1", "last exit code = (never exited)", ""])
def test_any_other_exit_is_not_a_refusal(make, said):
    _machine, opts = make("darwin")
    opts.runner = lambda argv: subprocess.CompletedProcess(argv, 0, f"\tstate = x\n\t{said}\n", "")
    assert update._agent_refused(opts, update._service_names(None)) is False


@pytest.mark.parametrize("pid", [PID, None])
def test_status_says_whether_the_daemon_answers(make, tmp_path, capsys, pid):
    machine, opts = make("linux", pid=pid)
    assert service.status(runner=machine.runner, platform="linux", env={}, opts=opts) == 0
    out = capsys.readouterr().out
    assert (f"pid {PID}" in out) is (pid is not None)
    assert ("No daemon answers" in out) is (pid is None)


def test_uninstall_waits_for_a_job_that_takes_time_to_go(make, tmp_path, capsys):
    plist = _write_plist(tmp_path)
    machine, opts = make("darwin", stop_kills=True, unload_delay=4)
    assert service.uninstall(platform="darwin", env={}, opts=opts) == 0
    bootouts = [c for c in machine.calls if c[:2] == ["launchctl", "bootout"]]
    assert len(bootouts) == 1 and not plist.exists()
    assert "Could not remove" not in capsys.readouterr().out


# --- CLI ---------------------------------------------------------------------


@pytest.mark.parametrize("name", ["stop", "start"])
def test_the_cli_runs_the_subcommand_and_returns_its_exit_code(monkeypatch, name):
    monkeypatch.setattr(service, name, lambda: 7)
    args = cli.build_parser().parse_args(["service", name])
    assert args.func(args) == 7
