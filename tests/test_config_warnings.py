"""REQ-062 and REQ-063 (T53): `doctor` and `local_status` say when the port does not listen (beyond
loopback without a token) and warn about numeric variables written badly; the development entry
point never listens beyond loopback."""

from __future__ import annotations

import runpy

import pytest

from local_delegate import autostart, checks, config, server, token_source


@pytest.fixture
def fresh(monkeypatch):
    """An empty ignored list, and no panel token from any source."""
    monkeypatch.setattr(config, "_IGNORED", [])
    monkeypatch.setattr(token_source, "web_token", lambda: "")
    monkeypatch.setattr(token_source, "daemon_token", lambda: "")
    return monkeypatch


#: A port token long enough not to be warned about.
TOKEN = "t" * 24


def _ctx(tmp_path, token="", stored=None, running=None, registered=None, service_text=None):
    """`token` is what a daemon started here reads; `stored` what the registry holds (the same,
    unless said); `running` what the daemon answers; `registered` the host in `daemon.json` of a
    live daemon; `service_text` the definition of the installed service, if there is one."""
    return checks.Context(
        home=tmp_path / "home",
        log_dir=tmp_path / "log",
        launcher_sources=lambda home: [("the.service", service_text)] if service_text else [],
        daemon_token=lambda: token,
        bridge_token=lambda: token if stored is None else stored,
        daemon_status=lambda host, port: running,
        daemon_registration=lambda: {"host": registered, "pid": 1} if registered else None,
    )


# --- REQ-063: numbers written badly --------------------------------------------------------------


def test_a_bad_int_uses_the_default_and_is_recorded(fresh):
    fresh.setenv("LOCAL_DELEGATE_TIMEOUT", "30s")
    assert config._env_int("LOCAL_DELEGATE_TIMEOUT", 30) == 30
    (item,) = config.ignored_variables()
    assert (item.name, item.expected, item.written, item.used) == (
        "LOCAL_DELEGATE_TIMEOUT",
        "int",
        "30s",
        "30",
    )


def test_a_bad_float_is_recorded(fresh):
    fresh.setenv("LOCAL_DELEGATE_SOME_RATIO", "half")
    assert config._env_float("LOCAL_DELEGATE_SOME_RATIO", 0.5) == 0.5
    assert [i.expected for i in config.ignored_variables()] == ["float"]


def test_a_secret_named_variable_never_keeps_its_value(fresh):
    fresh.setenv("LOCAL_DELEGATE_X_TOKEN", "hidden-marker-value")
    config._env_int("LOCAL_DELEGATE_X_TOKEN", 5)
    (item,) = config.ignored_variables()
    assert item.written is None
    assert "hidden-marker" not in repr(item)


def test_valid_and_empty_values_are_not_recorded(fresh):
    fresh.setenv("LOCAL_DELEGATE_A", "12")
    fresh.setenv("LOCAL_DELEGATE_B", "")
    fresh.setenv("LOCAL_DELEGATE_C", "   ")
    assert config._env_int("LOCAL_DELEGATE_A", 1) == 12
    assert config._env_int("LOCAL_DELEGATE_B", 7) == 7
    assert config._env_float("LOCAL_DELEGATE_C", 2.5) == 2.5
    assert config.ignored_variables() == ()


def test_doctor_and_status_show_the_bad_number(fresh, tmp_path):
    fresh.setenv("LOCAL_DELEGATE_TIMEOUT", "30s")
    config._env_int("LOCAL_DELEGATE_TIMEOUT", 30)
    result = checks._probe_config_warnings(_ctx(tmp_path))
    assert result.status == checks.WARN
    assert "LOCAL_DELEGATE_TIMEOUT=30s" in result.detail and "30" in result.detail
    assert any("LOCAL_DELEGATE_TIMEOUT=30s" in line for line in server._describe_config_warnings())


def test_doctor_hides_a_secret_value(fresh, tmp_path):
    fresh.setenv("LOCAL_DELEGATE_X_PASSWORD", "hidden-marker-value")
    config._env_int("LOCAL_DELEGATE_X_PASSWORD", 5)
    result = checks._probe_config_warnings(_ctx(tmp_path))
    assert result.status == checks.WARN
    assert "LOCAL_DELEGATE_X_PASSWORD" in result.detail
    assert "hidden-marker" not in result.detail
    assert not any("hidden-marker" in line for line in server._describe_config_warnings())


# --- REQ-062: host beyond loopback without a token -----------------------------------------------


@pytest.mark.parametrize("host", ["0.0.0.0", "192.168.1.5", ""])
def test_open_host_without_token_is_an_error(fresh, tmp_path, host):
    """The daemon does not start like this, so it is not a warning any more."""
    fresh.setattr(config, "WEB_HOST", host)
    result = checks._probe_config_warnings(_ctx(tmp_path))
    assert result.status == checks.MISSING
    assert "LOCAL_DELEGATE_WEB_TOKEN" in result.fix_hint
    assert server._describe_config_warnings()


def test_open_host_without_token_is_said_with_an_extension_too(fresh, tmp_path):
    """`local_status` used to keep quiet when an extension asked for the gate."""

    class Loaded:
        gate_required = True

    fresh.setattr(server.extensions, "load", lambda: Loaded())
    fresh.setattr(config, "WEB_HOST", "0.0.0.0")
    assert any("0.0.0.0" in line for line in server._describe_config_warnings())


def test_a_token_this_process_does_not_have_is_said_apart(fresh, tmp_path):
    """Stored, but the process is older than it: a daemon started from here still refuses, and a
    new terminal fixes it. A warning that names neither variable to set."""
    fresh.setattr(config, "WEB_HOST", "0.0.0.0")
    fresh.setattr(token_source, "web_token", lambda: "abc")
    result = checks._probe_config_warnings(_ctx(tmp_path, token="", stored="abc"))
    assert result.status == checks.WARN
    assert "LOCAL_DELEGATE_WEB_TOKEN" not in result.fix_hint
    (line,) = server._describe_config_warnings()
    assert line != server.i18n.t("mcp.status.warn.host", host="0.0.0.0")


_UNIT_BEFORE = "[Service]\nExecStart=python -m local_delegate serve\nRestart=on-failure\n"
_UNIT_NOW = _UNIT_BEFORE + "RestartPreventExitStatus=78\n"


@pytest.mark.parametrize(
    ("host", "unit", "said"),
    [
        ("0.0.0.0", _UNIT_BEFORE, True),
        ("::", _UNIT_BEFORE, True),
        ("0.0.0.0", _UNIT_NOW, False),
        ("0.0.0.0", None, False),  # no service installed
        ("127.0.0.1", _UNIT_BEFORE, False),  # control: nothing refuses, nothing to say
    ],
    ids=["open-old", "ipv6-old", "open-current", "open-none", "loopback-old"],
)
def test_doctor_says_when_the_service_would_start_a_refusal_again(
    fresh, tmp_path, monkeypatch, host, unit, said
):
    fresh.setattr(config, "WEB_HOST", host)
    monkeypatch.setattr(checks.sys, "platform", "linux")
    result = checks._probe_config_warnings(_ctx(tmp_path, service_text=unit))
    assert ("the.service" in result.detail) is said
    assert ("service install" in (result.fix_hint or "")) is said


@pytest.mark.parametrize("host", ["127.0.0.1", "localhost"])
def test_loopback_without_token_is_fine(fresh, tmp_path, host):
    fresh.setattr(config, "WEB_HOST", host)
    assert checks._probe_config_warnings(_ctx(tmp_path)).status == checks.OK
    assert server._describe_config_warnings() == []


def test_open_host_with_token_and_allowed_folders_is_fine(fresh, tmp_path):
    fresh.setattr(config, "WEB_HOST", "0.0.0.0")
    fresh.setattr(config, "ALLOWED_DIRS", [tmp_path])
    fresh.setattr(token_source, "web_token", lambda: TOKEN)
    fresh.setattr(token_source, "daemon_token", lambda: TOKEN)
    assert checks._probe_config_warnings(_ctx(tmp_path, token=TOKEN)).status == checks.OK
    assert server._describe_config_warnings() == []


def test_a_daemon_that_answers_is_not_told_it_refuses(fresh, tmp_path):
    """The host in this shell and the token only in the service: the daemon runs, and `doctor`
    looks at this environment. A warning that says so, not an error."""
    fresh.setattr(config, "WEB_HOST", "0.0.0.0")
    result = checks._probe_config_warnings(_ctx(tmp_path, running={"pid": 7}))
    assert result.status == checks.WARN
    assert "LOCAL_DELEGATE_WEB_TOKEN" in result.fix_hint
    # Control: nobody answers, so a daemon started from here does refuse.
    assert checks._probe_config_warnings(_ctx(tmp_path)).status == checks.MISSING


def test_a_registered_daemon_beyond_loopback_with_no_token_here_warns(fresh, tmp_path):
    """`serve --host 0.0.0.0` of a version before the refusal: it still listens, without a token,
    and with allowed folders set nothing said so."""
    fresh.setattr(config, "WEB_HOST", "127.0.0.1")
    fresh.setattr(config, "ALLOWED_DIRS", [tmp_path])
    result = checks._probe_config_warnings(_ctx(tmp_path, registered="0.0.0.0"))
    assert result.status == checks.WARN and "0.0.0.0" in result.detail
    assert "local-delegate update" in result.fix_hint
    assert checks._probe_config_warnings(_ctx(tmp_path, registered="127.0.0.1")).status == checks.OK


def test_a_short_token_beyond_loopback_warns_without_printing_it(fresh, tmp_path):
    fresh.setattr(config, "WEB_HOST", "0.0.0.0")
    fresh.setattr(config, "ALLOWED_DIRS", [tmp_path])
    result = checks._probe_config_warnings(_ctx(tmp_path, token="short-marker"))
    assert result.status == checks.WARN
    assert "short-marker" not in result.detail + result.fix_hint
    assert str(checks.MIN_PORT_TOKEN_CHARS) in result.detail
    # Control: on loopback the same token is nobody's business.
    fresh.setattr(config, "WEB_HOST", "127.0.0.1")
    assert checks._probe_config_warnings(_ctx(tmp_path, token="short-marker")).status == checks.OK


# --- Beyond loopback with a token and no allowed folders -----------------------------------------


def test_open_host_with_token_and_no_allowed_folders_warns(fresh, tmp_path):
    fresh.setattr(config, "WEB_HOST", "0.0.0.0")
    fresh.setattr(config, "ALLOWED_DIRS", [])
    result = checks._probe_config_warnings(_ctx(tmp_path, token=TOKEN))
    assert result.status == checks.WARN
    assert "LOCAL_DELEGATE_ALLOWED_DIRS" in result.detail
    assert "LOCAL_DELEGATE_ALLOWED_DIRS" in result.fix_hint


def test_loopback_with_no_allowed_folders_does_not_warn(fresh, tmp_path):
    fresh.setattr(config, "WEB_HOST", "127.0.0.1")
    fresh.setattr(config, "ALLOWED_DIRS", [])
    assert checks._probe_config_warnings(_ctx(tmp_path, token=TOKEN)).status == checks.OK


def test_the_host_the_registered_daemon_wrote_down_counts(fresh, tmp_path):
    """`serve --host 0.0.0.0` does not go through the variable: the registration of the live
    daemon says where it is. One left behind by a dead process is not a registration."""
    fresh.setattr(config, "WEB_HOST", "127.0.0.1")
    fresh.setattr(config, "ALLOWED_DIRS", [])
    result = checks._probe_config_warnings(_ctx(tmp_path, token=TOKEN, registered="0.0.0.0"))
    assert result.status == checks.WARN and "0.0.0.0" in result.detail
    assert checks._probe_config_warnings(_ctx(tmp_path, token=TOKEN)).status == checks.OK


# --- The development entry point -----------------------------------------------------------------


@pytest.mark.parametrize("token", ["", "abc"])
def test_dev_entry_point_never_listens_beyond_loopback(fresh, token):
    """It mounts no port gate: with a token set it used to serve the panel to the network without
    asking for it."""
    import uvicorn

    started = {}
    fresh.setattr(uvicorn, "run", lambda *a, **k: started.update(k))
    fresh.setattr(token_source, "daemon_token", lambda: token)
    fresh.setattr(config, "WEB_HOST", "0.0.0.0")
    with pytest.raises(SystemExit) as exc:
        runpy.run_module("local_delegate.web.metrics", run_name="__main__")
    assert "local-delegate serve" in str(exc.value)
    assert started == {}


def test_dev_entry_point_in_loopback_starts_as_before(fresh):
    import uvicorn

    started = {}
    fresh.setattr(uvicorn, "run", lambda *a, **k: started.update(k))
    fresh.setattr(config, "WEB_HOST", "127.0.0.1")
    runpy.run_module("local_delegate.web.metrics", run_name="__main__")
    assert started["host"] == "127.0.0.1"


# --- The web of the stdio mode -------------------------------------------------------------------


@pytest.mark.parametrize(
    ("host", "token", "starts", "said"),
    [
        ("0.0.0.0", "", False, "LOCAL_DELEGATE_WEB_TOKEN"),
        ("192.168.1.5", "", False, "LOCAL_DELEGATE_WEB_TOKEN"),
        ("::", "", False, "LOCAL_DELEGATE_WEB_TOKEN"),
        ("::", "abc", True, ""),
        ("::1", "abc", True, ""),
        ("0.0.0.0", "abc", True, ""),
        ("127.0.0.1", "abc", True, ""),  # control: the default install keeps its panel
    ],
)
def test_the_embedded_web_refuses_beyond_loopback_without_a_token(
    fresh, caplog, host, token, starts, said
):
    """No extension is installed here: the refusal does not need one. It is logged, not raised:
    the stdio MCP goes on."""
    from local_delegate.web import metrics

    ran = []

    class Server:
        def __init__(self, _config):
            pass

        def run(self):
            ran.append(True)

    fresh.setattr(config, "WEB_TOKEN", token)
    fresh.setattr(token_source, "daemon_token", lambda: token)
    fresh.setattr(metrics.uvicorn, "Server", Server)
    with caplog.at_level("WARNING"):
        thread = metrics.run_in_thread(host=host, port=1)
    assert (thread is not None) is starts
    if thread is not None:
        thread.join(timeout=5)
    assert bool(ran) is starts
    assert said in caplog.text
    assert bool(caplog.text) is not starts


# --- An IPv6 host ------------------------------------------------------------------------------


@pytest.mark.parametrize("host", ["::1", "::"])
def test_an_ipv6_host_with_a_token_is_not_a_warning(fresh, tmp_path, host):
    fresh.setattr(config, "WEB_HOST", host)
    fresh.setattr(config, "ALLOWED_DIRS", [tmp_path])
    fresh.setattr(token_source, "daemon_token", lambda: TOKEN)
    assert checks._probe_config_warnings(_ctx(tmp_path, token=TOKEN)).status == checks.OK
    assert not any("IPv6" in line for line in server._describe_config_warnings())


@pytest.mark.parametrize(
    ("host", "reached", "base"),
    [
        ("127.0.0.1", "127.0.0.1", "http://127.0.0.1:9393"),
        ("0.0.0.0", "127.0.0.1", "http://127.0.0.1:9393"),
        ("", "127.0.0.1", "http://127.0.0.1:9393"),
        ("::", "::1", "http://[::1]:9393"),
        ("[::]", "::1", "http://[::1]:9393"),
        ("::1", "::1", "http://[::1]:9393"),
        ("[::1]", "::1", "http://[::1]:9393"),
        ("fd00::5", "fd00::5", "http://[fd00::5]:9393"),
        ("localhost", "localhost", "http://localhost:9393"),
        ("192.168.1.5", "192.168.1.5", "http://192.168.1.5:9393"),
    ],
)
def test_where_a_daemon_is_reached_and_its_url(host, reached, base):
    assert config.reachable_host(host) == reached
    assert config.http_base(host, 9393) == base


# --- A llama-swap open to the network ------------------------------------------------------------


@pytest.mark.parametrize(
    ("listen", "keys", "said"),
    [
        ("127.0.0.1:9292", None, ""),
        ("localhost:9292", "", ""),
        ("[::1]:9292", "", ""),
        ("0.0.0.0:9292", "apiKeys: [secret-key-1]\n", ""),
        ("0.0.0.0:9292", "", "cualquiera de la red"),
        ("0.0.0.0:9292", "apiKeys: []\n", "cualquiera de la red"),
        (":9292", "", "cualquiera de la red"),
        ("[::]:9292", "", "cualquiera de la red"),
        ("192.168.1.5:9292", "", "cualquiera de la red"),
        ("0.0.0.0:9292", None, "no se pudo comprobar"),
        ("0.0.0.0:9292", "apiKeys: [secret-key-1\n", "no se pudo comprobar"),
    ],
)
def test_a_backend_open_without_a_key_is_said(fresh, tmp_path, capsys, listen, keys, said):
    path = tmp_path / "swap.yaml"
    if keys is not None:
        path.write_text(f"models: {{}}\n{keys}", encoding="utf-8")
    fresh.setenv("LLAMASWAP_LISTEN", listen)
    fresh.setenv("LLAMASWAP_CONFIG", str(path))
    fresh.setattr(token_source, "daemon_token", lambda: "")
    fresh.setattr(autostart, "_backend_up", lambda: False)
    fresh.setattr(autostart, "_find_exe", lambda: "llama-swap")
    fresh.setattr(autostart.subprocess, "Popen", lambda *a, **k: None)

    result = checks._probe_config_warnings(_ctx(tmp_path))
    status = " ".join(server._describe_config_warnings())
    autostart.ensure_backend()
    stderr = capsys.readouterr().err

    assert result.status == (checks.WARN if said else checks.OK)
    for text in (result.detail, status, stderr):
        assert ("LLAMASWAP_LISTEN" in text) is bool(said)
        assert said in text and "secret-key-1" not in text


# --- What counts as loopback to listen on, and what counts as a token ------------------------------


@pytest.mark.parametrize(
    ("host", "stays"),
    [
        ("127.0.0.1", True),
        ("127.5.5.5", True),
        ("localhost", True),
        ("LOCALHOST", True),
        ("localhost.localdomain", False),  # a name: whatever the resolver says it is
        ("localhost.", False),
        ("127.0.0.1.evil", False),
        ("127.1", False),
        ("0", False),
        ("0.0.0.0", False),
        ("192.168.1.5", False),
        ("my-pc", False),
        (" 127.0.0.1", False),
    ],
)
def test_only_localhost_and_a_literal_loopback_address_listen_without_a_token(host, stays):
    from local_delegate.web import auth

    assert config.listens_on_loopback(host) is stays
    assert auth.refuses_to_listen(host, "") is not stays
    assert auth.refuses_to_listen(host, TOKEN) is False


@pytest.mark.parametrize(
    ("host", "ipv6"),
    [
        ("::", True),
        ("::1", True),
        ("[::]", True),
        ("::ffff:127.0.0.1", True),
        ("127.0.0.1:9393", False),  # a port typed into the host is another mistake
        ("127.0.0.1", False),
        ("localhost", False),
        ("", False),
    ],
)
def test_an_ipv6_host_is_told_from_a_port_typed_into_the_host(host, ipv6):
    assert config.is_ipv6_host(host) is ipv6


@pytest.mark.parametrize(
    "reference",
    [
        "${LOCAL_DELEGATE_WEB_TOKEN}",
        "{env:LOCAL_DELEGATE_WEB_TOKEN}",
        "$LOCAL_DELEGATE_WEB_TOKEN",
        "%LOCAL_DELEGATE_WEB_TOKEN%",
        "  ",
        "",
    ],
)
def test_a_variable_nobody_expanded_is_not_a_token(reference):
    """Taken as the token it would be a text anybody can guess, and the port would open with it."""
    from local_delegate import keychain

    assert keychain.usable(reference) == ""
    assert keychain.usable("a-real-token-0123456789") == "a-real-token-0123456789"


def test_the_bridge_token_does_not_take_an_unexpanded_reference(monkeypatch):
    """`web_token()` returned `${LOCAL_DELEGATE_WEB_TOKEN}` raw as its last resort, so `doctor`
    said "the token is stored" when there was none anywhere."""
    from local_delegate import keychain

    monkeypatch.setattr(token_source.sys, "platform", "win32")
    monkeypatch.setattr(keychain, "read", lambda service: None)
    monkeypatch.setattr(token_source, "read_user_environment", lambda name: None)
    monkeypatch.setattr(config, "WEB_TOKEN", "${LOCAL_DELEGATE_WEB_TOKEN}")
    assert token_source.web_token() == ""
    monkeypatch.setattr(config, "WEB_TOKEN", "a-real-token-0123456789")
    assert token_source.web_token() == "a-real-token-0123456789"
