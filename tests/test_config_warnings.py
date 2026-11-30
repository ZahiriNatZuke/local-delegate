"""REQ-062 and REQ-063 (T53): `doctor` and `local_status` warn about a panel open beyond loopback
without a token and about numeric variables written badly; the development entry point refuses."""

from __future__ import annotations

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


def _ctx(tmp_path, token=""):
    return checks.Context(
        home=tmp_path / "home", log_dir=tmp_path / "log", bridge_token=lambda: token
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
def test_open_host_without_token_warns(fresh, tmp_path, host):
    fresh.setattr(config, "WEB_HOST", host)
    result = checks._probe_config_warnings(_ctx(tmp_path))
    assert result.status == checks.WARN
    assert "LOCAL_DELEGATE_WEB_TOKEN" in result.fix_hint
    assert server._describe_config_warnings()


@pytest.mark.parametrize("host", ["127.0.0.1", "localhost", "::1"])
def test_loopback_without_token_is_fine(fresh, tmp_path, host):
    fresh.setattr(config, "WEB_HOST", host)
    assert checks._probe_config_warnings(_ctx(tmp_path)).status == checks.OK
    assert server._describe_config_warnings() == []


def test_open_host_with_token_is_fine(fresh, tmp_path):
    fresh.setattr(config, "WEB_HOST", "0.0.0.0")
    fresh.setattr(token_source, "web_token", lambda: "abc")
    assert checks._probe_config_warnings(_ctx(tmp_path, token="abc")).status == checks.OK
    assert server._describe_config_warnings() == []


def test_dev_entry_point_refuses_open_host_without_token(fresh):
    fresh.setattr(config, "WEB_HOST", "0.0.0.0")
    with pytest.raises(SystemExit) as exc:
        runpy.run_module("local_delegate.web.metrics", run_name="__main__")
    assert "LOCAL_DELEGATE_WEB_TOKEN" in str(exc.value)


def test_dev_entry_point_in_loopback_starts_as_before(fresh):
    import uvicorn

    started = {}
    fresh.setattr(uvicorn, "run", lambda *a, **k: started.update(k))
    fresh.setattr(config, "WEB_HOST", "127.0.0.1")
    runpy.run_module("local_delegate.web.metrics", run_name="__main__")
    assert started["host"] == "127.0.0.1"
