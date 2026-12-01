"""Automatic test window: known test clients and the CLI's own diagnostics (T59, REQ-074, REQ-075).

The log is never the real one: the tests only exercise `attribution.test_reason` and the client
binding of `cli.run`, with no backend and no usage log.
"""

from __future__ import annotations

import argparse
import json

import pytest

from local_delegate import attribution, cli, clients, config, server


@pytest.mark.parametrize(
    "client", ["mcp", "probe", "t", "mcp-remote-fallback-test", clients.CLI_CLIENT]
)
def test_known_test_clients_count_as_tests(client):
    assert attribution.test_reason({"client": client}) == "tests"
    assert attribution.exclusion_reason({"client": client}) == "tests"


@pytest.mark.parametrize("client", ["claude-code", "codex-mcp-client", "mcp-remote", "", None])
def test_other_clients_are_not_tests(client):
    """Positive control: a rule that said «tests» for everyone would pass the test above."""
    assert attribution.test_reason({"client": client}) is None


def test_row_without_client_is_untouched():
    assert attribution.test_reason({"tool": "local_summarize"}) is None


def _signature_under(monkeypatch, argv):
    seen = []

    def fake(args):
        seen.append(clients.current_client())
        return 0

    monkeypatch.setattr(argparse.ArgumentParser, "parse_args", lambda self, a=None: _ns(argv, fake))
    assert cli.run(argv) == 0
    return seen


def _ns(argv, func):
    ns = argparse.Namespace(command=argv[0], func=func)
    if argv[0] == "setup":
        ns.detect = "--detect" in argv
    return ns


@pytest.mark.parametrize(
    ("argv", "signed"),
    [
        (["doctor"], True),
        (["benchmark"], True),
        (["check-llamaswap"], True),
        (["setup", "--detect"], True),
        (["setup"], False),
        (["summarize"], False),
        (["commit-msg"], False),
        (["lint-summary"], False),
    ],
)
def test_cli_marks_only_its_own_checks(monkeypatch, argv, signed):
    expected = [clients.CLI_CLIENT] if signed else [None]
    assert _signature_under(monkeypatch, argv) == expected


def test_signature_does_not_leak_after_the_command(monkeypatch):
    _signature_under(monkeypatch, ["doctor"])
    assert clients.current_client() is None


def _row_written_by(monkeypatch, tmp_path, command: str) -> dict:
    """Run `local-delegate <command>` through the real parser and `cli.run`, with the command's
    body replaced by a real usage-log write, and return the row that reaches a temporary log."""
    log = tmp_path / "usage.jsonl"
    monkeypatch.setattr(config, "LOG_ROTATION_ENABLED", False)
    monkeypatch.setattr(config, "USAGE_LOG", log)

    def delegate(_args):
        server._log_event(
            tool="local_summarize",
            model="m",
            source="inline",
            chars_in=10,
            chars_out=5,
            latency_ms=1,
            ok=True,
        )
        return 0

    monkeypatch.setattr(cli, "cmd_doctor", delegate)
    monkeypatch.setattr(cli, "cmd_setup", delegate)
    assert cli.run([command]) == 0
    [row] = [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines() if line]
    return row


def test_a_self_diagnostic_command_leaves_a_row_signed_as_the_cli(monkeypatch, tmp_path):
    """REQ-075 end to end: `doctor` -> `cli.run` -> `server._log_event` -> the row in the log."""
    assert _row_written_by(monkeypatch, tmp_path, "doctor")["client"] == clients.CLI_CLIENT


def test_a_real_use_command_leaves_a_row_without_the_cli_signature(monkeypatch, tmp_path):
    """Positive control: without the binding in `cli.run` the row would carry no signature, and a
    signature given to every command would fail here."""
    assert "client" not in _row_written_by(monkeypatch, tmp_path, "setup")


def test_the_signature_row_needs_the_binding_in_run(monkeypatch, tmp_path):
    monkeypatch.setattr(cli, "_is_self_diagnostic", lambda args: False)
    assert "client" not in _row_written_by(monkeypatch, tmp_path, "doctor")
