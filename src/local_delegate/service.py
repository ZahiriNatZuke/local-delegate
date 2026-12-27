"""`local-delegate service install|uninstall|status|start|stop`: el daemon como servicio (REQ-034).

Registra el daemon en el gestor de servicios **del usuario** de cada sistema, con los nombres
canónicos que busca `update` (`update.TASK_NAME`, `LAUNCH_LABEL`, `SYSTEMD_UNIT`), así que el
reinicio de `update` lo encuentra sin más:

- **Windows**: tarea programada al iniciar sesión (`LogonTrigger`, `InteractiveToken`), con el
  `pythonw.exe` del entorno directo, sin consola ni ventana. No es S4U ni «ejecutar aunque el
  usuario no haya iniciado sesión»: el token del puerto y la clave del backend viven en el
  Administrador de credenciales (REQ-030) y solo se leen con la sesión del usuario abierta.
- **macOS**: LaunchAgent en `~/Library/LaunchAgents`.
- **Linux**: unidad `systemd --user` en `~/.config/systemd/user`.

El daemon corre en primer plano dentro del gestor. Los comandos externos pasan por un `runner`
inyectable (el mismo contrato que `update`), así macOS y Linux se prueban desde cualquier sistema.

Para probar en una máquina real sin tocar el servicio verdadero, `LOCAL_DELEGATE_SERVICE_TEST_NAME`
sustituye el nombre del servicio (tarea, label o unidad) y solo cuenta si empieza por
`local-delegate-test-`.
"""

from __future__ import annotations

import getpass
import os
import plistlib
import subprocess
import sys
import tempfile
import time
from collections.abc import Callable, Mapping
from dataclasses import replace
from pathlib import Path
from xml.parsers.expat import ExpatError
from xml.sax.saxutils import escape

from . import config, update
from .i18n import t

Runner = Callable[[list[str]], subprocess.CompletedProcess]

TEST_NAME_ENV = "LOCAL_DELEGATE_SERVICE_TEST_NAME"
TEST_NAME_PREFIX = "local-delegate-test-"
SERVE_ARGS = ["-m", "local_delegate", "serve", "--log-level", "warning"]


Names = update.ServiceNames


def names(env: Mapping[str, str] | None = None) -> Names:
    """Nombres canónicos, o los de prueba si la variable lo pide y es un nombre de prueba."""
    env = os.environ if env is None else env
    test = env.get(TEST_NAME_ENV, "")
    if test.startswith(TEST_NAME_PREFIX) and test.replace("-", "").isalnum():
        return Names(task=test, label=f"com.{test}", unit=f"{test}.service")
    return Names(update.TASK_NAME, update.LAUNCH_LABEL, update.SYSTEMD_UNIT)


def serve_executable(platform: str | None = None, python: str | None = None) -> str:
    """El intérprete del entorno; en Windows su `pythonw.exe` hermano, que no crea consola."""
    platform = platform or sys.platform
    python = python or sys.executable
    if platform == "win32":
        sibling = Path(python).with_name("pythonw.exe")
        if sibling.exists():
            return str(sibling)
    return python


def _plist_path(home: Path, n: Names) -> Path:
    return update.launch_agent_plist(home, n.label)


def launch_agent_log_dir(home: Path) -> Path:
    """Where the LaunchAgent writes the daemon's stdout and stderr (REQ-073)."""
    return home / "Library/Logs/local-delegate"


def _unit_path(home: Path, n: Names) -> Path:
    return home / ".config" / "systemd" / "user" / n.unit


def render_task_xml(exe: str, workdir: str, user: str, name: str) -> str:
    """Definición de la tarea: al iniciar sesión, sin límite de tiempo, una sola instancia."""
    return f"""<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.3" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
  <RegistrationInfo>
    <Description>local-delegate MCP HTTP daemon ({escape(name)})</Description>
  </RegistrationInfo>
  <Triggers>
    <LogonTrigger>
      <Enabled>true</Enabled>
      <UserId>{escape(user)}</UserId>
    </LogonTrigger>
  </Triggers>
  <Principals>
    <Principal id="Author">
      <UserId>{escape(user)}</UserId>
      <LogonType>InteractiveToken</LogonType>
      <RunLevel>LeastPrivilege</RunLevel>
    </Principal>
  </Principals>
  <Settings>
    <MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>
    <DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>
    <StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>
    <StartWhenAvailable>true</StartWhenAvailable>
    <ExecutionTimeLimit>PT0S</ExecutionTimeLimit>
    <Hidden>true</Hidden>
    <Enabled>true</Enabled>
  </Settings>
  <Actions Context="Author">
    <Exec>
      <Command>{escape(exe)}</Command>
      <Arguments>{escape(" ".join(SERVE_ARGS))}</Arguments>
      <WorkingDirectory>{escape(workdir)}</WorkingDirectory>
    </Exec>
  </Actions>
</Task>
"""


def render_plist(label: str, exe: str, log_dir: str) -> str:
    """The LaunchAgent. launchd starts it again after any failure and cannot spare one exit status,
    so the daemon is told who runs it: a refusal of its configuration then ends as a clean exit,
    which `SuccessfulExit` false does not start again. A crash still is."""
    args = "\n".join(f"    <string>{escape(a)}</string>" for a in [exe, *SERVE_ARGS])
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN"
  "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key>
  <string>{escape(label)}</string>
  <key>ProgramArguments</key>
  <array>
{args}
  </array>
  <key>RunAtLoad</key>
  <true/>
  <key>EnvironmentVariables</key>
  <dict>
    <key>{config.SUPERVISOR_VARIABLE}</key>
    <string>{config.SUPERVISOR_LAUNCHD}</string>
  </dict>
  <key>KeepAlive</key>
  <dict>
    <key>SuccessfulExit</key>
    <false/>
  </dict>
  <key>StandardOutPath</key>
  <string>{escape(log_dir)}/local-delegate.log</string>
  <key>StandardErrorPath</key>
  <string>{escape(log_dir)}/local-delegate.err</string>
</dict>
</plist>
"""


def render_unit(exe: str) -> str:
    """The unit. A daemon that refuses its configuration would refuse it again: that exit status
    is not a failure to start again from."""
    quoted = " ".join(f'"{a}"' for a in [exe, *SERVE_ARGS])
    return f"""[Unit]
Description=local-delegate

[Service]
ExecStart={quoted}
Restart=on-failure
RestartPreventExitStatus={config.EXIT_CONFIG}

[Install]
WantedBy=default.target
"""


#: The `Restart=` values of systemd that start a unit again after a non-zero exit status.
_SYSTEMD_RESTARTS_A_FAILURE = ("on-failure", "always")


def _plist_restarts_a_refusal(definition: str) -> bool:
    try:
        data = plistlib.loads(definition.encode("utf-8"))
        keep = data.get("KeepAlive")
        variables = data.get("EnvironmentVariables")
    except (ValueError, AttributeError, TypeError, ExpatError):
        return False
    told = (
        isinstance(variables, dict)
        and variables.get(config.SUPERVISOR_VARIABLE) == config.SUPERVISOR_LAUNCHD
    )
    if isinstance(keep, dict):
        # Told who runs it, the daemon exits cleanly; untold, with its own status, a failure.
        after_success = keep.get("SuccessfulExit")
        return isinstance(after_success, bool) and after_success is told
    return keep is True


def _unit_restarts_a_refusal(definition: str) -> bool:
    restart = ""
    spared: set[str] = set()
    for line in definition.splitlines():
        key, _, value = line.strip().partition("=")
        if key.strip() == "Restart":
            restart = value.strip()
        elif key.strip() == "RestartPreventExitStatus":
            spared.update(value.split())
    return restart in _SYSTEMD_RESTARTS_A_FAILURE and str(config.EXIT_CONFIG) not in spared


def restarts_a_refusal(definition: str, platform: str) -> bool:
    """True if this LaunchAgent or unit would start again, with no end, a daemon that refuses its
    configuration: one written before that refusal had an exit status of its own. A scheduled task
    of Windows starts nothing again."""
    if platform == "win32":
        return False
    if platform == "darwin":
        return _plist_restarts_a_refusal(definition)
    return _unit_restarts_a_refusal(definition)


def _uid() -> int:
    return getattr(os, "getuid", lambda: 0)()


def _launch_target(label: str) -> str:
    return f"gui/{_uid()}/{label}"


def _fail(done: subprocess.CompletedProcess) -> str:
    return ((done.stderr or "") + (done.stdout or "")).strip()[:300]


def _what(platform: str, n: Names) -> str:
    return n.task if platform == "win32" else n.label if platform == "darwin" else n.unit


#: `launchctl bootout` returns before the job is gone; `bootstrap` right after it can fail with
#: error 5 (issue #759). Wait for the label to disappear, then retry the bootstrap a few times.
_UNLOAD_CHECKS = 20
_BOOT_ATTEMPTS = 4
_BOOT_PAUSE = 0.5


def _sleep(seconds: float) -> None:
    time.sleep(seconds)


def _wait_unloaded(runner: Runner, n: Names) -> bool:
    """True once launchd no longer knows the job: `bootout` returns before that."""
    for _ in range(_UNLOAD_CHECKS):
        if runner(["launchctl", "print", _launch_target(n.label)]).returncode != 0:
            return True
        _sleep(_BOOT_PAUSE)
    return False


def _bootstrap_macos(runner: Runner, n: Names, plist: Path) -> subprocess.CompletedProcess:
    runner(["launchctl", "bootout", _launch_target(n.label)])  # idempotente: puede no estar
    _wait_unloaded(runner, n)
    done = runner(["launchctl", "bootstrap", f"gui/{_uid()}", str(plist)])
    for _ in range(_BOOT_ATTEMPTS - 1):
        if done.returncode == 0:
            break
        _sleep(_BOOT_PAUSE * 2)
        done = runner(["launchctl", "bootstrap", f"gui/{_uid()}", str(plist)])
    return done


def _installed(runner: Runner, platform: str, n: Names, home: Path | None = None) -> bool:
    if platform == "win32":
        return runner(["schtasks", "/Query", "/TN", n.task]).returncode == 0
    if platform == "darwin":
        # `service stop` unloads the agent: with its plist on disk it is still registered.
        loaded = runner(["launchctl", "print", _launch_target(n.label)]).returncode == 0
        return loaded or (home is not None and _plist_path(home, n).is_file())
    return runner(["systemctl", "--user", "cat", n.unit]).returncode == 0


def install(
    *,
    runner: Runner | None = None,
    platform: str | None = None,
    home: Path | None = None,
    python: str | None = None,
    env: dict[str, str] | None = None,
) -> int:
    runner = runner or update._default_runner
    platform = platform or sys.platform
    home = home or Path.home()
    n = names(env)
    exe = serve_executable(platform, python)
    if platform == "win32":
        user = f"{os.environ.get('USERDOMAIN', '')}\\{getpass.getuser()}".lstrip("\\")
        xml = render_task_xml(exe, str(home), user, n.task)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "task.xml"
            path.write_bytes(b"\xff\xfe" + xml.encode("utf-16-le"))
            done = runner(["schtasks", "/Create", "/TN", n.task, "/XML", str(path), "/F"])
    elif platform == "darwin":
        plist = _plist_path(home, n)
        plist.parent.mkdir(parents=True, exist_ok=True)
        # REQ-073: stdout and stderr in their own folder of `~/Library/Logs`, never in `/tmp`.
        # launchd does not create the folder, and without it the job cannot start.
        logs = launch_agent_log_dir(home)
        logs.mkdir(parents=True, exist_ok=True)
        plist.write_text(render_plist(n.label, exe, str(logs)), "utf-8")
        done = _bootstrap_macos(runner, n, plist)
    else:
        unit = _unit_path(home, n)
        unit.parent.mkdir(parents=True, exist_ok=True)
        unit.write_text(render_unit(exe), "utf-8")
        runner(["systemctl", "--user", "daemon-reload"])
        done = runner(["systemctl", "--user", "enable", "--now", n.unit])
    what = _what(platform, n)
    if done.returncode != 0:
        print(t("cli.service.install.failed", name=what, reason=_fail(done)))
        return 1
    print(t("cli.service.install.ok", name=what, exe=exe))
    return 0


def _stop_before_removal(
    opts: update.Options, platform: str, n: Names, installed: bool
) -> tuple[bool, bool]:
    """Stops the daemon for `uninstall`. Returns (keep the registration, may still be running)."""
    if update.is_test_service(n):
        if installed:
            update.stop_service(opts, n, platform=platform)
        return False, False
    if not installed and not update.daemon_answers(opts):
        return False, False
    if update.stop_daemon(opts, n, platform=platform) == 0:
        return False, False
    # Still answering: keep the registration, the handle to stop it and to retry. A port that
    # nobody confirms is not a reason to keep it, but neither is it a clean result.
    return update.daemon_answers(opts), True


def uninstall(
    *,
    runner: Runner | None = None,
    platform: str | None = None,
    home: Path | None = None,
    env: dict[str, str] | None = None,
    opts: update.Options | None = None,
) -> int:
    """Stops the daemon, service and process, and then removes the registration (#820)."""
    platform = platform or sys.platform
    home = home or (opts.home if opts else Path.home())
    if opts is None:
        opts = update.Options(home=home, runner=runner)
    else:
        opts = replace(opts, home=home, runner=runner or opts.runner)
    runner = opts.runner
    n = names(env)
    what = _what(platform, n)
    installed = _installed(runner, platform, n, home)
    keep, unsure = _stop_before_removal(opts, platform, n, installed)
    if keep:
        if installed:
            print(t("cli.service.uninstall.kept", name=what))
        return 1
    if not installed:
        print(t("cli.service.uninstall.absent", name=what))
        return 1 if unsure else 0
    done = None
    if platform == "win32":
        done = runner(["schtasks", "/Delete", "/TN", n.task, "/F"])
    elif platform == "darwin":
        # `stop` already unloaded it, maybe not finished yet: a second `bootout` would fail.
        if not _wait_unloaded(runner, n):
            done = runner(["launchctl", "bootout", _launch_target(n.label)])
        _plist_path(home, n).unlink(missing_ok=True)
    else:
        done = runner(["systemctl", "--user", "disable", "--now", n.unit])
        _unit_path(home, n).unlink(missing_ok=True)
        runner(["systemctl", "--user", "daemon-reload"])
    if done is not None and done.returncode != 0:
        print(t("cli.service.uninstall.failed", name=what, reason=_fail(done)))
        return 1
    print(t("cli.service.uninstall.ok", name=what))
    return 1 if unsure else 0


def status(
    *,
    runner: Runner | None = None,
    platform: str | None = None,
    env: dict[str, str] | None = None,
    home: Path | None = None,
    opts: update.Options | None = None,
) -> int:
    """Whether the service is registered (the exit code) and whether a daemon answers."""
    runner = runner or update._default_runner
    platform = platform or sys.platform
    n = names(env)
    what = _what(platform, n)
    host, port = update.checks.daemon_host_port()
    opts = opts or update.Options(home=home or Path.home())
    answer = opts.daemon_status(host, port)
    if answer:
        version, pid = answer.get("version"), answer.get("pid")
        running = t("cli.service.status.up", version=version, pid=pid)
    elif update.checks._panel_of_a_session(host, port):
        running = t("cli.service.status.session", port=port)
    elif update.port_asks_token(host, port):
        running = t("cli.service.status.locked", port=port)
    else:
        running = t("cli.service.status.down", port=port)
    if _installed(runner, platform, n, home or Path.home()):
        print(t("cli.service.status.installed", name=what))
        print(running)
        return 0
    print(t("cli.service.status.absent", name=what))
    print(running)
    return 1


def stop(*, opts: update.Options | None = None, env: Mapping[str, str] | None = None) -> int:
    """Stops the daemon, service and process, and confirms it (#820)."""
    return update.stop_daemon(opts or update.Options(home=Path.home()), names(env))


def start(*, opts: update.Options | None = None, env: Mapping[str, str] | None = None) -> int:
    """Starts the daemon through its mechanism and waits until it answers."""
    return update.start_daemon(opts or update.Options(home=Path.home()), names(env))
