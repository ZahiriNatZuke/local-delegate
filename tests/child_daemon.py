"""A real `local-delegate serve` in a child process, away from everything of the machine: its own
home, data folder, port and credential store."""

from __future__ import annotations

import os
import socket
import subprocess
import sys
import time
from contextlib import contextmanager
from pathlib import Path

_ROOT = Path(__file__).parents[1]
#: Bound on how long a child may take to start listening or to end.
CAP_S = 40.0


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def has_ipv6() -> bool:
    try:
        with socket.socket(socket.AF_INET6) as sock:
            sock.bind(("::1", 0))
        return True
    except OSError:
        return False


def environment(tmp_path: Path, **extra: str) -> dict[str, str]:
    """From scratch: nothing of this shell but what a Python process needs to start."""
    kept = ("SystemRoot", "SYSTEMROOT", "PATH", "TEMP", "TMP", "TMPDIR")
    env = {name: os.environ[name] for name in kept if name in os.environ}
    home, data = tmp_path / "home", tmp_path / "data"
    home.mkdir(parents=True, exist_ok=True)
    data.mkdir(parents=True, exist_ok=True)
    for name in ("USERPROFILE", "HOME", "APPDATA", "LOCALAPPDATA", "XDG_DATA_HOME"):
        env[name] = str(home)
    return env | {
        "PYTHONPATH": os.pathsep.join(
            [str(_ROOT / "tests" / "child_isolation"), str(_ROOT / "src")]
        ),
        "PYTHONUTF8": "1",
        "LOCAL_DELEGATE_LANG": "en",
        "LOCAL_DELEGATE_LOG_DIR": str(data),
        "LOCAL_DELEGATE_LOG": str(data / "usage.jsonl"),
        "LOCAL_DELEGATE_BASE_URL": "http://127.0.0.1:9/v1",
        **extra,
    }


def run(args: list[str], env: dict[str, str], **kwargs) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "-m", "local_delegate", *args],
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=CAP_S,
        **kwargs,
    )


@contextmanager
def serving(env: dict[str, str], host: str, port: int):
    """`serve` on `host`:`port`, once it accepts connections; always stopped at the end."""
    target = {"::": "::1", "0.0.0.0": "127.0.0.1"}.get(host, host)
    log = Path(env["LOCAL_DELEGATE_LOG_DIR"]) / "child-output.txt"
    argv = [sys.executable, "-m", "local_delegate", "serve", "--host", host, "--port", str(port)]
    with log.open("wb") as sink:
        process = subprocess.Popen(argv, env=env, stdout=sink, stderr=subprocess.STDOUT)
        try:
            deadline = time.monotonic() + CAP_S
            while True:
                assert process.poll() is None, log.read_text("utf-8", "replace")
                assert time.monotonic() < deadline, "the daemon never listened"
                try:
                    socket.create_connection((target, port), timeout=0.5).close()
                    break
                except OSError:
                    time.sleep(0.1)
            yield process
        finally:
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(10)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait(10)
