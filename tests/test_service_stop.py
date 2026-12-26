"""Tests of `local-delegate service stop|start` (issue #820).

Everything is doubled: the runner, `/api/daemon`, the port, the clock, the signal and the spawn
come from `update.Options` (and `os.kill` from monkeypatch). No real process is touched.
"""

from __future__ import annotations

import subprocess

import pytest

from local_delegate import cli, service, update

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
        self.calls: list[list[str]] = []
        self.killed: list[int] = []
        self.spawned: list[list[str]] = []
        self.ticks = 0.0

    def runner(self, argv):
        self.calls.append(list(argv))
        code = 0
        if argv[:2] == ["launchctl", "print"]:
            code = 0 if self.loaded else 1
        elif argv[:2] == ["schtasks", "/Query"] or argv[2:3] == ["cat"]:
            code = 0 if self.registered else 1
        elif argv[: len(STOP_PREFIX[self.platform])] == STOP_PREFIX[self.platform]:
            self.loaded = False
            if self.stop_kills:
                self.pid = None
        elif argv[:2] == ["launchctl", "bootstrap"]:
            self.loaded = True
            self.pid = self.start_brings
        elif argv[: len(START_PREFIX[self.platform])] == START_PREFIX[self.platform]:
            self.pid = self.start_brings
        return subprocess.CompletedProcess(argv, code, "", "")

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


# --- CLI ---------------------------------------------------------------------


@pytest.mark.parametrize("name", ["stop", "start"])
def test_the_cli_runs_the_subcommand_and_returns_its_exit_code(monkeypatch, name):
    monkeypatch.setattr(service, name, lambda: 7)
    args = cli.build_parser().parse_args(["service", name])
    assert args.func(args) == 7
