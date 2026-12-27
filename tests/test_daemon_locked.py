"""A daemon that answers 401 to this console works: it is not «no daemon» (REQ-015)."""

from __future__ import annotations

import pytest

from local_delegate import service, update


@pytest.fixture
def locked(monkeypatch, tmp_path):
    ran: list[list[str]] = []
    monkeypatch.setattr(update, "port_asks_token", lambda _host, _port: True)
    monkeypatch.setattr(update, "_spawn_detached", lambda *_a: ran.append(["detached"]))
    monkeypatch.setattr(update, "_launch_daemon", lambda *_a, **_k: True)

    def runner(argv, **_kwargs):
        ran.append(list(argv))
        return update.subprocess.CompletedProcess(argv, 0, "", "")

    opts = update.Options(
        home=tmp_path, daemon_status=lambda _h, _p: None, runner=runner, sleep=lambda _s: None
    )
    return opts, ran


@pytest.mark.parametrize("order", [update.start_daemon, update.restart_daemon])
def test_the_agent_that_works_is_not_taken_down(locked, order):
    opts, ran = locked
    said: list[str] = []
    assert order(opts, out=said.append) == 0
    assert ["detached"] not in ran and not any("bootout" in argv for argv in ran)
    assert any(str(update.checks.daemon_host_port()[1]) in line for line in said)


def test_status_tells_it_from_a_daemon_that_is_down(locked, monkeypatch, capsys):
    opts, _ran = locked
    monkeypatch.setattr(service, "_installed", lambda *_a: True)
    assert service.status(opts=opts) == 0
    with_token = capsys.readouterr().out
    monkeypatch.setattr(update, "port_asks_token", lambda _host, _port: False)
    assert service.status(opts=opts) == 0
    assert capsys.readouterr().out != with_token
