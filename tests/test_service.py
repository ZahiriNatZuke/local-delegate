"""Tests de `local-delegate service` (REQ-034): runner simulado, nada toca el sistema real."""

from __future__ import annotations

import plistlib
import subprocess

import pytest

from local_delegate import config, service, update


class FakeRunner:
    """Registra cada comando; `fail` lista los prefijos que devuelven código 1."""

    def __init__(self, fail=()):
        self.calls: list[list[str]] = []
        self.fail = [list(f) for f in fail]

    def __call__(self, argv):
        self.calls.append(list(argv))
        bad = any(argv[: len(f)] == f for f in self.fail)
        return subprocess.CompletedProcess(
            argv, 1 if bad else 0, stdout="", stderr="boom" if bad else ""
        )


@pytest.fixture(autouse=True)
def _no_real_signals(monkeypatch):
    """A forgotten double must never signal the daemon of this machine."""
    monkeypatch.setattr(update.os, "kill", lambda pid, sig: pytest.fail(f"signal to {pid}"))


@pytest.fixture(autouse=True)
def _no_sleep(monkeypatch):
    monkeypatch.setattr(service, "_sleep", lambda _seconds: None)


def test_macos_install_retries_a_failed_bootstrap(tmp_path):
    """Issue #759: error 5 right after the unload must not leave the daemon unloaded."""

    class Failing(FakeRunner):
        def __init__(self):
            super().__init__()
            self.attempts = 0

        def __call__(self, argv):
            if argv[:2] == ["launchctl", "bootstrap"]:
                self.attempts += 1
                self.calls.append(list(argv))
                code = 5 if self.attempts < 3 else 0
                return subprocess.CompletedProcess(argv, code, "", "Bootstrap failed: 5")
            if argv[:2] == ["launchctl", "print"]:
                self.calls.append(list(argv))
                return subprocess.CompletedProcess(argv, 1, "", "")
            return super().__call__(argv)

    runner = Failing()
    code = service.install(
        runner=runner, platform="darwin", home=tmp_path, python="/p/python3", env={}
    )
    assert code == 0 and runner.attempts == 3


def test_macos_install_waits_for_the_label_to_unload(tmp_path):
    class Slow(FakeRunner):
        prints = 0

        def __call__(self, argv):
            if argv[:2] == ["launchctl", "print"]:
                self.calls.append(list(argv))
                Slow.prints += 1
                return subprocess.CompletedProcess(argv, 0 if Slow.prints < 3 else 1, "", "")
            return super().__call__(argv)

    runner = Slow()
    service.install(runner=runner, platform="darwin", home=tmp_path, python="/p", env={})
    names = [c[1] for c in runner.calls if c[0] == "launchctl"]
    assert names.index("bootstrap") > max(i for i, v in enumerate(names) if v == "print")
    assert names.count("print") == 3


def test_the_names_are_the_ones_update_looks_for():
    n = service.names({})
    assert (n.task, n.label, n.unit) == (update.TASK_NAME, update.LAUNCH_LABEL, update.SYSTEMD_UNIT)


def test_a_test_name_is_honoured_only_with_the_test_prefix():
    ok = service.names({service.TEST_NAME_ENV: "local-delegate-test-ab12"})
    assert ok.task == "local-delegate-test-ab12"
    for bad in ("LocalDelegateDaemon", "local-delegate-test-x&y", "other"):
        assert service.names({service.TEST_NAME_ENV: bad}).task == update.TASK_NAME


def test_windows_install_registers_a_logon_task_without_s4u(tmp_path):
    runner = FakeRunner()
    assert (
        service.install(
            runner=runner, platform="win32", home=tmp_path, python="C:/py/python.exe", env={}
        )
        == 0
    )
    cmd = runner.calls[0]
    assert (
        cmd[:4] == ["schtasks", "/Create", "/TN", update.TASK_NAME]
        and "/XML" in cmd
        and "/F" in cmd
    )
    xml = service.render_task_xml("C:/py/pythonw.exe", "C:/h", "PC/me", "x")
    assert "<LogonTrigger>" in xml and "InteractiveToken" in xml and "S4U" not in xml
    assert "<Command>C:/py/pythonw.exe</Command>" in xml and "serve --log-level warning" in xml


def test_serve_executable_prefers_pythonw_on_windows(tmp_path):
    (tmp_path / "pythonw.exe").write_text("")
    exe = service.serve_executable("win32", str(tmp_path / "python.exe"))
    assert exe.endswith("pythonw.exe")
    assert service.serve_executable("linux", "/usr/bin/python3") == "/usr/bin/python3"


def test_linux_install_writes_the_unit_and_enables_it(tmp_path):
    runner = FakeRunner()
    assert (
        service.install(
            runner=runner, platform="linux", home=tmp_path, python="/venv/bin/python", env={}
        )
        == 0
    )
    unit = tmp_path / ".config" / "systemd" / "user" / update.SYSTEMD_UNIT
    text = unit.read_text("utf-8")
    assert 'ExecStart="/venv/bin/python" "-m" "local_delegate" "serve"' in text
    assert "WantedBy=default.target" in text
    assert "Restart=on-failure" in text
    assert f"RestartPreventExitStatus={config.EXIT_CONFIG}" in text.splitlines()
    assert ["systemctl", "--user", "enable", "--now", update.SYSTEMD_UNIT] in runner.calls


def test_macos_install_writes_the_launch_agent_and_bootstraps_it(tmp_path):
    runner = FakeRunner()
    assert (
        service.install(
            runner=runner, platform="darwin", home=tmp_path, python="/venv/bin/python3", env={}
        )
        == 0
    )
    plist = tmp_path / "Library" / "LaunchAgents" / f"{update.LAUNCH_LABEL}.plist"
    text = plist.read_text("utf-8")
    assert f"<string>{update.LAUNCH_LABEL}</string>" in text and "<key>RunAtLoad</key>" in text
    agent = plistlib.loads(text.encode("utf-8"))
    assert agent["KeepAlive"] == {"SuccessfulExit": False}
    assert agent["EnvironmentVariables"] == {config.SUPERVISOR_VARIABLE: config.SUPERVISOR_LAUNCHD}
    assert runner.calls[-1][:2] == ["launchctl", "bootstrap"] and runner.calls[-1][-1] == str(plist)


def test_install_reports_a_failure_and_exits_1(tmp_path, capsys):
    runner = FakeRunner(fail=[["systemctl", "--user", "enable"]])
    code = service.install(runner=runner, platform="linux", home=tmp_path, python="/p", env={})
    assert code == 1 and "boom" in capsys.readouterr().out


def _no_daemon(home):
    """The doubles of a machine with no daemon: `uninstall` must not ask the real one."""
    return update.Options(
        home=home, daemon_status=lambda host, port: None, port_taken=lambda host, port: False
    )


def test_uninstall_removes_the_file_and_the_registration(tmp_path):
    service.install(runner=FakeRunner(), platform="linux", home=tmp_path, python="/p", env={})
    runner = FakeRunner()
    assert (
        service.uninstall(
            runner=runner, platform="linux", home=tmp_path, env={}, opts=_no_daemon(tmp_path)
        )
        == 0
    )
    assert not (tmp_path / ".config" / "systemd" / "user" / update.SYSTEMD_UNIT).exists()
    assert ["systemctl", "--user", "disable", "--now", update.SYSTEMD_UNIT] in runner.calls


def test_uninstall_of_an_absent_service_is_a_clean_noop(tmp_path):
    runner = FakeRunner(fail=[["schtasks", "/Query"]])
    assert (
        service.uninstall(
            runner=runner, platform="win32", home=tmp_path, env={}, opts=_no_daemon(tmp_path)
        )
        == 0
    )
    assert all(c[1] != "/Delete" for c in runner.calls)


def test_windows_uninstall_deletes_the_task(tmp_path):
    runner = FakeRunner()
    assert (
        service.uninstall(
            runner=runner, platform="win32", home=tmp_path, env={}, opts=_no_daemon(tmp_path)
        )
        == 0
    )
    assert ["schtasks", "/Delete", "/TN", update.TASK_NAME, "/F"] in runner.calls


def test_status_exit_code_follows_the_registration():
    assert service.status(runner=FakeRunner(), platform="linux", env={}) == 0
    assert service.status(runner=FakeRunner(fail=[["systemctl"]]), platform="linux", env={}) == 1


def test_update_detects_what_service_install_registers(tmp_path):
    """El nombre que registra `service` es el que consulta `update.detect_mechanism`."""
    seen = FakeRunner()
    service.install(runner=seen, platform="linux", home=tmp_path, python="/p", env={})
    registered = next(c for c in seen.calls if c[:3] == ["systemctl", "--user", "enable"])[-1]
    cat = service._installed  # la consulta de `status` y la de `update` usan el mismo nombre
    probe = FakeRunner()
    cat(probe, "linux", service.names({}))
    assert registered == update.SYSTEMD_UNIT
    assert probe.calls == [["systemctl", "--user", "cat", update.SYSTEMD_UNIT]]


# --- a daemon that refuses its configuration is not started again ---------------------------------

#: What `service install` wrote before the refusal had an exit status of its own.
_UNIT_BEFORE = """[Unit]
Description=local-delegate

[Service]
ExecStart="/venv/bin/python" "-m" "local_delegate" "serve" "--log-level" "warning"
Restart=on-failure

[Install]
WantedBy=default.target
"""


def _agent(**keys) -> str:
    return plistlib.dumps({"Label": "x", "ProgramArguments": ["python"], **keys}).decode("utf-8")


_TOLD = {config.SUPERVISOR_VARIABLE: config.SUPERVISOR_LAUNCHD}


def test_the_definitions_of_today_do_not_start_a_refusal_again():
    assert not service.restarts_a_refusal(service.render_unit("/venv/bin/python"), "linux")
    plist = service.render_plist("com.x", "/venv/bin/python3", "/logs")
    assert not service.restarts_a_refusal(plist, "darwin")


@pytest.mark.parametrize(
    ("unit", "restarts"),
    [
        (_UNIT_BEFORE, True),
        (_UNIT_BEFORE.replace("on-failure", "always"), True),
        (_UNIT_BEFORE.replace("Restart=on-failure\n", ""), False),
        (_UNIT_BEFORE.replace("on-failure", "no"), False),
        (_UNIT_BEFORE.replace("on-failure", "on-failure\nRestartPreventExitStatus=78"), False),
        (
            _UNIT_BEFORE.replace("on-failure", "on-failure\nRestartPreventExitStatus=1 78 SIGKILL"),
            False,
        ),
        (_UNIT_BEFORE.replace("on-failure", "on-failure\nRestartPreventExitStatus=7"), True),
    ],
)
def test_a_unit_older_than_the_refusal_starts_it_again(unit, restarts):
    assert service.restarts_a_refusal(unit, "linux") is restarts


@pytest.mark.parametrize(
    ("agent", "restarts"),
    [
        (_agent(KeepAlive=True), True),  # what `service install` wrote before
        (_agent(KeepAlive=True, EnvironmentVariables=_TOLD), True),
        (_agent(KeepAlive=False), False),
        (_agent(), False),
        (_agent(KeepAlive={"SuccessfulExit": False}, EnvironmentVariables=_TOLD), False),
        # Untold, the daemon ends with its own status, which launchd reads as a failure.
        (_agent(KeepAlive={"SuccessfulExit": False}), True),
        (_agent(KeepAlive={"SuccessfulExit": True}, EnvironmentVariables=_TOLD), True),
        ("not a plist", False),
    ],
)
def test_a_launch_agent_older_than_the_refusal_starts_it_again(agent, restarts):
    assert service.restarts_a_refusal(agent, "darwin") is restarts


def test_a_scheduled_task_starts_nothing_again():
    assert not service.restarts_a_refusal(service.render_task_xml("p", "h", "u", "x"), "win32")
