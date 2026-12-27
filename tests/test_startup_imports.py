"""The CLI answers without loading the server or the MCP SDK: that was most of its second of start."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

_ROOT = Path(__file__).parents[1]
_HEAVY = ("local_delegate.server", "local_delegate.daemon", "mcp", "uvicorn", "starlette")
_DRIVER = """
import json, sys
from local_delegate import main
sys.argv = ["local-delegate", *json.loads(sys.argv[1])]
code = 0
try:
    main()
except SystemExit as exc:
    code = exc.code or 0
loaded = [name for name in json.loads(sys.stdin.read()) if name in sys.modules]
print("\\n@@" + json.dumps({"code": code, "loaded": loaded}))
"""


def _run(args: list[str], tmp_path: Path) -> dict:
    env = {
        k: v for k, v in os.environ.items() if not k.startswith(("LOCAL_DELEGATE_", "LLAMASWAP"))
    }
    env |= {
        "LOCAL_DELEGATE_LOG_DIR": str(tmp_path / "data"),
        "LOCAL_DELEGATE_WEB_PORT": "9",  # nobody listens: `doctor` must not meet the real daemon
        "LOCAL_DELEGATE_BASE_URL": "http://127.0.0.1:9/v1",
        "LOCAL_DELEGATE_LANG": "en",
        "PYTHONUTF8": "1",
        "PYTHONPATH": os.pathsep.join(
            [str(_ROOT / "tests" / "child_isolation"), str(_ROOT / "src")]
        ),
    }
    done = subprocess.run(
        [sys.executable, "-c", _DRIVER, json.dumps(args)],
        input=json.dumps(_HEAVY),
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=90,
    )
    assert "@@" in done.stdout, done.stderr
    return json.loads(done.stdout.rpartition("@@")[2])


@pytest.mark.parametrize(
    "args",
    [
        ["--version"],
        ["install", "--dry-run", "--clients", "claude", "--home", "{home}"],
        ["setup", "--detect", "--json"],
        ["doctor", "--home", "{home}"],
    ],
    ids=lambda args: args[0],
)
def test_the_command_does_not_load_the_server(args, tmp_path):
    home = tmp_path / "home"
    (home / ".claude").mkdir(parents=True)
    result = _run([a.replace("{home}", str(home)) for a in args], tmp_path)
    assert result["code"] in (0, 1), result  # `doctor` on an empty home finds things missing
    assert result["loaded"] == []


def test_the_driver_would_notice(tmp_path):
    """Positive control: a command that does need the server is seen loading it."""
    probe = (
        "import local_delegate.daemon, sys; print([m for m in sys.argv[1:] if m in sys.modules])"
    )
    done = subprocess.run(
        [sys.executable, "-c", probe, *_HEAVY], capture_output=True, text=True, timeout=90
    )
    assert "local_delegate.server" in done.stdout and "'mcp'" in done.stdout
