"""REQ-062 and REQ-063 (T53): `doctor` and `local_status` say when the port does not listen (beyond
loopback without a token) and warn about numeric variables written badly; the development entry
point never listens beyond loopback."""

from __future__ import annotations

import json
import runpy

import pytest

from local_delegate import checks, config, server, token_source


@pytest.fixture
def fresh(monkeypatch):
    """An empty ignored list, and no panel token from any source."""
    monkeypatch.setattr(config, "_IGNORED", [])
    monkeypatch.setattr(token_source, "web_token", lambda: "")
    monkeypatch.setattr(token_source, "daemon_token", lambda: "")
    return monkeypatch


def _ctx(tmp_path, token="", stored=None):
    """`token` is what a daemon started here reads; `stored` what the registry holds (the same,
    unless said)."""
    return checks.Context(
        home=tmp_path / "home",
        log_dir=tmp_path / "log",
        daemon_token=lambda: token,
        bridge_token=lambda: token if stored is None else stored,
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


@pytest.mark.parametrize("host", ["0.0.0.0", "192.168.1.5", "::", ""])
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


@pytest.mark.parametrize("host", ["127.0.0.1", "localhost"])
def test_loopback_without_token_is_fine(fresh, tmp_path, host):
    fresh.setattr(config, "WEB_HOST", host)
    assert checks._probe_config_warnings(_ctx(tmp_path)).status == checks.OK
    assert server._describe_config_warnings() == []


def test_open_host_with_token_and_allowed_folders_is_fine(fresh, tmp_path):
    fresh.setattr(config, "WEB_HOST", "0.0.0.0")
    fresh.setattr(config, "ALLOWED_DIRS", [tmp_path])
    fresh.setattr(token_source, "web_token", lambda: "abc")
    fresh.setattr(token_source, "daemon_token", lambda: "abc")
    assert checks._probe_config_warnings(_ctx(tmp_path, token="abc")).status == checks.OK
    assert server._describe_config_warnings() == []


# --- Beyond loopback with a token and no allowed folders -----------------------------------------


def test_open_host_with_token_and_no_allowed_folders_warns(fresh, tmp_path):
    fresh.setattr(config, "WEB_HOST", "0.0.0.0")
    fresh.setattr(config, "ALLOWED_DIRS", [])
    result = checks._probe_config_warnings(_ctx(tmp_path, token="abc"))
    assert result.status == checks.WARN
    assert "LOCAL_DELEGATE_ALLOWED_DIRS" in result.detail
    assert "LOCAL_DELEGATE_ALLOWED_DIRS" in result.fix_hint


def test_loopback_with_no_allowed_folders_does_not_warn(fresh, tmp_path):
    fresh.setattr(config, "WEB_HOST", "127.0.0.1")
    fresh.setattr(config, "ALLOWED_DIRS", [])
    assert checks._probe_config_warnings(_ctx(tmp_path, token="abc")).status == checks.OK


def test_the_host_the_registered_daemon_wrote_down_counts(fresh, tmp_path):
    """`serve --host 0.0.0.0` does not go through the variable: `daemon.json` says where it is."""
    fresh.setattr(config, "WEB_HOST", "127.0.0.1")
    fresh.setattr(config, "ALLOWED_DIRS", [])
    (tmp_path / "log").mkdir()
    (tmp_path / "log" / "daemon.json").write_text(json.dumps({"host": "0.0.0.0"}), "utf-8")
    result = checks._probe_config_warnings(_ctx(tmp_path, token="abc"))
    assert result.status == checks.WARN and "0.0.0.0" in result.detail
    (tmp_path / "log" / "daemon.json").write_text("not json", "utf-8")
    assert checks._probe_config_warnings(_ctx(tmp_path, token="abc")).status == checks.OK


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
        ("::", "", False, "IPv6"),
        ("::1", "abc", False, "IPv6"),  # not a matter of tokens: the daemon has no IPv6 yet
        ("0.0.0.0", "abc", True, ""),
        ("127.0.0.1", "", True, ""),  # control: the default install keeps its panel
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


@pytest.mark.parametrize("host", ["::", "::1"])
def test_an_ipv6_host_is_an_error_in_doctor_and_said_in_status(fresh, tmp_path, host):
    fresh.setattr(config, "WEB_HOST", host)
    fresh.setattr(config, "ALLOWED_DIRS", [tmp_path])
    fresh.setattr(token_source, "daemon_token", lambda: "abc")
    result = checks._probe_config_warnings(_ctx(tmp_path, token="abc"))
    assert result.status == checks.MISSING and "IPv6" in result.detail
    assert "IPv4" in result.fix_hint
    assert any("IPv6" in line for line in server._describe_config_warnings())
