"""A daemon that answers 401 to this console works: it is not «no daemon» (REQ-015)."""

from __future__ import annotations

import pytest
from test_port_identity import TOKEN, listener

from local_delegate import checks, config, keychain, service, token_source, update

_port_asks_token = update.port_asks_token
_panel_of_a_session = checks._panel_of_a_session
_listener_has_another = token_source._listener_has_another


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
    opts.port_taken = lambda _host, _port: False  # after the stop, it went quiet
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


# --- With the real questions, against somebody on a port ---------------------------------------------
@pytest.fixture
def on_the_port(monkeypatch, tmp_path):
    """The real functions, asking a listener of `test_port_identity.listener`."""
    monkeypatch.setattr(update, "port_asks_token", _port_asks_token)
    monkeypatch.setattr(checks, "_panel_of_a_session", _panel_of_a_session)
    monkeypatch.setattr(token_source, "_listener_has_another", _listener_has_another)
    monkeypatch.setattr(config, "WEB_TOKEN", TOKEN)
    monkeypatch.setattr(config, "LOG_DIR", tmp_path)
    monkeypatch.setattr(update, "_launch_daemon", lambda *_a, **_k: False)
    monkeypatch.setattr(update, "_terminate", lambda *_a, **_k: None)
    monkeypatch.setattr(update, "detect_mechanism", lambda *_a, **_k: update.FALLBACK)

    def point(port: int) -> update.Options:
        monkeypatch.setattr(config, "WEB_PORT", port)
        monkeypatch.setattr(checks, "daemon_host_port", lambda: ("127.0.0.1", port))
        now = [0.0]

        def sleep(seconds: float) -> None:
            now[0] += seconds * 10

        return update.Options(home=tmp_path, sleep=sleep, clock=lambda: now[0])

    return point


@pytest.mark.real_io
def test_the_panel_of_a_stdio_client_is_not_a_daemon(on_the_port, monkeypatch, capsys):
    """It demands the same token, so a 401 says nothing about who it is."""
    monkeypatch.setattr(service, "_installed", lambda *_a: True)
    with listener("session") as (port, _seen):
        opts = on_the_port(port)
        for order in (update.start_daemon, update.restart_daemon):
            said: list[str] = []
            assert order(opts, out=said.append) == 1
            assert any("stdio" in line for line in said)
        service.status(opts=opts)
        assert "stdio" in capsys.readouterr().out
        result = checks._probe_daemon(checks.Context(home=opts.home))
    assert result.status == checks.WARN and "stdio" in result.detail


@pytest.mark.real_io
def test_a_daemon_with_another_token_is_told_apart(on_the_port):
    with listener("other-token") as (port, _seen):
        opts = on_the_port(port)
        assert token_source._listener_has_another()
        assert update.start_daemon(opts, out=lambda _line: None) == 0
        # The old one is still there after the stop: nobody can say it was restarted.
        assert update.restart_daemon(opts, out=lambda _line: None) == 1
    with listener("daemon") as (port, _seen):
        on_the_port(port)
        assert not token_source._listener_has_another()


@pytest.mark.real_io
def test_an_old_variable_with_the_right_store_is_not_another_token(
    on_the_port, monkeypatch, credential_store_memory
):
    monkeypatch.setattr(config, "WEB_TOKEN", "an-old-one")
    credential_store_memory.values[keychain.WEB_TOKEN_SERVICE] = TOKEN
    with listener("daemon") as (port, _seen):
        on_the_port(port)
        assert not token_source._listener_has_another()
