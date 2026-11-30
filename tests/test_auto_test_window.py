"""Automatic test window: known test clients and the CLI's own diagnostics (T59, REQ-074, REQ-075).

The log is never the real one: the tests only exercise `attribution.test_reason` and the client
binding of `cli.run`, with no backend and no usage log.
"""

from __future__ import annotations

import argparse

import pytest

from local_delegate import attribution, cli, clients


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
