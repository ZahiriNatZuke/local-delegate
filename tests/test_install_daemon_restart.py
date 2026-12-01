"""`install` restarts a service daemon that still serves another version (#769).

Everything runs on doubles: the runner, the daemon status and the clock are doubles, so no real
daemon, service or scheduled task is touched. Each test says the mutation that turns it red.
"""

from __future__ import annotations

import subprocess

import pytest

from local_delegate import cli, install, update
from local_delegate.version import get_version


class Doubles:
    """Collects the commands the restart would have run and plays a daemon that comes back."""

    def __init__(self, *, running: str | None, service: bool) -> None:
        self.commands: list[list[str]] = []
        self.service = service
        self.pid = 100
        self.version = running

    def runner(self, argv: list[str]) -> subprocess.CompletedProcess:
        self.commands.append(argv)
        query = argv[:2] == ["systemctl", "--user"] and argv[2] == "cat"
        ok = self.service or not query
        if argv[:3] == ["systemctl", "--user", "restart"]:
            self.pid, self.version = 200, get_version()
        return subprocess.CompletedProcess(argv, 0 if ok else 1, "", "")

    def status(self, host: str, port: int) -> dict | None:
        if self.version is None:
            return None
        return {"version": self.version, "pid": self.pid}


@pytest.fixture(autouse=True)
def real_home_and_linux(monkeypatch):
    monkeypatch.setattr(install, "is_simulated_home", lambda home: False)
    monkeypatch.setattr(update.sys, "platform", "linux")


def plan(tmp_path, doubles: Doubles, **kwargs):
    opts = update.Options(
        home=tmp_path,
        runner=doubles.runner,
        daemon_status=doubles.status,
        sleep=lambda _s: None,
        **kwargs,
    )
    return update.plan_daemon_restart(opts)


def restart_ran(doubles: Doubles) -> bool:
    return any(c[:3] == ["systemctl", "--user", "restart"] for c in doubles.commands)


def test_old_daemon_as_a_service_gets_a_restart(tmp_path):
    """Mutation: `plan_daemon_restart` returning `[]` leaves the old daemon up, and the assert on
    the restart command fails."""
    doubles = Doubles(running="0.0.1", service=True)
    actions = plan(tmp_path, doubles)
    assert [a.kind for a in actions] == ["daemon"]
    assert "0.0.1" in actions[0].detail and get_version() in actions[0].detail
    lines: list[str] = []
    assert install.apply(actions, dry_run=False, out=lines.append) == 0
    assert restart_ran(doubles)
    assert doubles.version == get_version()


def test_same_version_is_left_alone(tmp_path):
    """Mutation: comparing nothing (always restarting) plans an action here."""
    doubles = Doubles(running=get_version(), service=True)
    assert plan(tmp_path, doubles) == []
    assert not restart_ran(doubles)


def test_no_daemon_running_is_not_started(tmp_path):
    """Mutation: planning on `status is None` would start a daemon nobody had."""
    doubles = Doubles(running=None, service=True)
    assert plan(tmp_path, doubles) == []
    assert not restart_ran(doubles)


def test_daemon_outside_a_service_is_not_killed(tmp_path):
    """Mutation: dropping the FALLBACK guard plans a restart for a daemon without a service."""
    doubles = Doubles(running="0.0.1", service=False)
    assert plan(tmp_path, doubles) == []
    assert not restart_ran(doubles)


def test_dry_run_describes_without_restarting(tmp_path):
    """Mutation: running the action under `dry_run` runs the restart command."""
    doubles = Doubles(running="0.0.1", service=True)
    actions = plan(tmp_path, doubles)
    lines: list[str] = []
    assert install.apply(actions, dry_run=True, out=lines.append) == 0
    assert any(line.startswith("[dry-run] [daemon]") for line in lines)
    assert not restart_ran(doubles)
    assert doubles.version == "0.0.1"


def test_simulated_home_touches_no_service(tmp_path, monkeypatch):
    monkeypatch.setattr(install, "is_simulated_home", lambda home: True)
    doubles = Doubles(running="0.0.1", service=True)
    assert plan(tmp_path, doubles) == []
    assert doubles.commands == []


def test_cli_helper_restarts_and_dry_run_does_not(tmp_path, monkeypatch, capsys):
    """The helper `install` calls (also when the MCP mode is not http) goes through the same plan."""
    doubles = Doubles(running="0.0.1", service=True)
    monkeypatch.setattr(update, "_default_runner", doubles.runner)
    monkeypatch.setattr(update.checks, "_default_daemon_status", doubles.status)
    monkeypatch.setattr(update.time, "sleep", lambda _s: None)

    assert cli._refresh_stale_daemon(tmp_path, dry_run=True) == 0
    assert "[dry-run] [daemon]" in capsys.readouterr().out
    assert not restart_ran(doubles)

    assert cli._refresh_stale_daemon(tmp_path, dry_run=False) == 0
    assert restart_ran(doubles)
