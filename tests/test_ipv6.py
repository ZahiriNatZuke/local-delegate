"""The daemon on IPv6, for real: `::1` and `::`, and everybody who has to find it there."""

from __future__ import annotations

import json
from pathlib import Path

import child_daemon
import httpx2
import pytest

pytestmark = pytest.mark.skipif(not child_daemon.has_ipv6(), reason="no IPv6 on this machine")

TOKEN = "ipv6-test-token-0123456789"
_INIT = {
    "jsonrpc": "2.0",
    "id": 1,
    "method": "initialize",
    "params": {
        "protocolVersion": "2025-06-18",
        "capabilities": {},
        "clientInfo": {"name": "t", "version": "0"},
    },
}


@pytest.mark.parametrize("host", ["::1", "::", "[::1]"])
def test_the_daemon_listens_and_is_found(tmp_path, host):
    port = child_daemon.free_port()
    bare = host.strip("[]")
    env = child_daemon.environment(
        tmp_path,
        LOCAL_DELEGATE_WEB_TOKEN=TOKEN,
        LOCAL_DELEGATE_WEB_HOST=host,
        LOCAL_DELEGATE_WEB_PORT=str(port),
    )
    base = f"http://[::1]:{port}"
    with child_daemon.serving(env, bare, port):
        headers = {"Authorization": f"Bearer {TOKEN}"}
        answer = httpx2.get(f"{base}/api/daemon", headers=headers, trust_env=False)
        assert answer.status_code == 200, answer.text
        assert answer.json()["mcp_url"] == f"{base}/mcp"
        assert httpx2.get(f"{base}/api/daemon", trust_env=False).status_code == 401

        # The bridge finds it by `daemon.json` and speaks MCP through it.
        bridged = child_daemon.run(["desktop-bridge"], env, input=json.dumps(_INIT) + "\n")
        reply = json.loads(bridged.stdout.splitlines()[0])
        assert reply["result"]["serverInfo"]["name"], bridged.stderr

        # `doctor` and `service status` ask the same place.
        status = child_daemon.run(["service", "status"], env)
        assert f"pid {answer.json()['pid']}" in status.stdout, status.stdout + status.stderr
        report = child_daemon.run(["doctor", "--home", str(Path(env["HOME"]))], env)
        assert f"{base}/mcp" in report.stdout, report.stdout

        # A second `serve` recognizes it instead of saying that the port is busy.
        again = child_daemon.run(["serve", "--host", bare, "--port", str(port)], env)
        assert again.returncode == 0 and f"{base}/mcp" in again.stdout, again.stdout
