"""El token del puerto deja de hacer falta en claro: `token --header` y `headersHelper` (T84, REQ-030).

`local-delegate token --header` imprime solo el JSON de cabeceras que espera el `headersHelper` de
Claude Code, leído del almacén del sistema; `install --web-token-env` lo escribe en la entrada HTTP
de Claude Code y la variable de `HKCU\\Environment` solo se borra cuando ningún cliente registrado
la lee en su cabecera (Codex y opencode no tienen helper). Todo simulado: almacén en memoria
(conftest), registro falso y HOME en `tmp_path`. Los tokens son valores falsos.
"""

from __future__ import annotations

import json
import types

import pytest
from conftest import FakeClaude, make_home

from local_delegate import checks, claude_plugin, cli, install, keychain, token_source

FAKE_TOKEN = "fake-port-token-for-tests"
SERVICE = keychain.WEB_TOKEN_SERVICE
VARIABLE = token_source.TOKEN_VARIABLE
EXE = "C:/Users/someone/.local/bin/local-delegate.exe"


# --- `token --header` --------------------------------------------------------------------------
def test_header_prints_only_the_header_json_from_the_store(credential_store_memory, capsys):
    credential_store_memory.values[SERVICE] = FAKE_TOKEN

    assert cli.run(["token", "--header"]) == 0

    captured = capsys.readouterr()
    assert json.loads(captured.out) == {"Authorization": f"Bearer {FAKE_TOKEN}"}
    assert captured.err == ""


def test_header_without_token_exits_1_and_prints_nothing(credential_store_memory, capsys):
    assert cli.run(["token", "--header"]) == 1

    captured = capsys.readouterr()
    assert captured.out == "" and captured.err == ""


def test_header_ignores_the_plaintext_variable(credential_store_memory, capsys, monkeypatch):
    """Solo el almacén: leer la variable escondería un almacén vacío hasta el día que se borre."""
    from local_delegate import config

    monkeypatch.setattr(config, "WEB_TOKEN", FAKE_TOKEN)

    assert cli.run(["token", "--header"]) == 1
    assert capsys.readouterr().out == ""


def test_token_without_header_flag_does_not_print_the_token(credential_store_memory, capsys):
    credential_store_memory.values[SERVICE] = FAKE_TOKEN

    assert cli.run(["token"]) == 2

    captured = capsys.readouterr()
    assert FAKE_TOKEN not in captured.out + captured.err
    assert captured.out == ""


# --- El comando del helper ---------------------------------------------------------------------
def test_helper_command_quotes_the_path():
    command = install.header_helper_command("C:/Program Files/ld/local-delegate.exe", "win32")
    assert command == '"C:/Program Files/ld/local-delegate.exe" token --header'
    assert install.is_header_helper(command)


@pytest.mark.parametrize(
    ("path", "platform"),
    [('C:/a"b/ld.exe', "win32"), ("C:/%TEMP%/ld.exe", "win32"), ("/home/$USER/ld", "linux")],
)
def test_helper_command_refuses_paths_the_shell_would_rewrite(path, platform):
    assert install.header_helper_command(path, platform) is None


def test_foreign_helper_is_not_ours():
    assert not install.is_header_helper("pwsh -File mcp-secret-header.ps1 SOME_VAR")
    assert not install.is_header_helper(None)


# --- `install` con HOME simulado ---------------------------------------------------------------
def _opts(home, tmp_path, **kwargs):
    fake = FakeClaude(present=False)
    values = {
        "home": home,
        "targets": {"claude"},
        "components": {"mcp"},
        "python_exe": "python",
        "use_cli": False,
        "claude_runner": fake,
        "claude_which": fake.which,
        "claude_ld_bin": claude_plugin.LdBin("C:/uv/tools/ld/Scripts/python.exe", None),
        "desktop_executable": tmp_path / "bin" / "local-delegate.exe",
        "platform": "win32",
        "mcp_mode": "http",
    }
    values.update(kwargs)
    return install.Options(**values)


def _claude_entry(home) -> dict:
    data = json.loads((home / ".claude.json").read_text(encoding="utf-8"))
    return data["mcpServers"][install.SERVER_NAME]


def _run(actions, lines=None) -> int:
    sink = lines.append if lines is not None else (lambda _line: None)
    return install.apply(actions, dry_run=False, out=sink)


def _home(tmp_path):
    return make_home(tmp_path, codex=False, opencode=False, complete=False)


def test_install_writes_the_helper_and_no_token(tmp_path, credential_store_memory):
    credential_store_memory.values[SERVICE] = FAKE_TOKEN
    home = _home(tmp_path)

    assert _run(install.plan_install(_opts(home, tmp_path, web_token_env=True))) == 0

    entry = _claude_entry(home)
    exe = tmp_path / "bin" / "local-delegate.exe"
    assert entry["headersHelper"] == f'"{exe}" token --header'
    assert "headers" not in entry
    text = (home / ".claude.json").read_text(encoding="utf-8")
    assert FAKE_TOKEN not in text
    assert VARIABLE not in text
    # Claude Code ya no lee la variable: no cuenta como lector.
    assert install.clients_reading_variable(home, VARIABLE) == []
    # HOME simulado: el almacén real (aquí, el de memoria) no se toca.
    assert credential_store_memory.values == {SERVICE: FAKE_TOKEN}


def test_install_keeps_the_variable_header_when_the_environment_is_unstable(tmp_path, monkeypatch):
    home = _home(tmp_path)
    monkeypatch.setattr(install, "desktop_unstable_reason", lambda _opts: "editable")
    lines: list[str] = []

    actions = install.plan_install(_opts(home, tmp_path, web_token_env=True))
    assert _run(actions, lines) == 0

    entry = _claude_entry(home)
    assert "headersHelper" not in entry
    assert entry["headers"] == {"Authorization": f"Bearer ${{{VARIABLE}}}"}
    details = " ".join(action.detail for action in actions)
    assert "headersHelper" in details and "editable" in details


def test_reinstall_without_flag_keeps_the_helper(tmp_path):
    home = _home(tmp_path)
    assert _run(install.plan_install(_opts(home, tmp_path, web_token_env=True))) == 0
    helper = _claude_entry(home)["headersHelper"]

    assert _run(install.plan_install(_opts(home, tmp_path))) == 0

    assert _claude_entry(home)["headersHelper"] == helper


def test_no_web_token_env_drops_the_helper(tmp_path):
    home = _home(tmp_path)
    assert _run(install.plan_install(_opts(home, tmp_path, web_token_env=True))) == 0

    assert _run(install.plan_install(_opts(home, tmp_path, web_token_env=False))) == 0

    entry = _claude_entry(home)
    assert "headersHelper" not in entry and "headers" not in entry


def test_stdio_entry_gets_no_helper(tmp_path):
    home = _home(tmp_path)

    actions = install.plan_install(_opts(home, tmp_path, web_token_env=True, mcp_mode="stdio"))
    assert _run(actions) == 0

    assert "headersHelper" not in _claude_entry(home)


def _codex_with_the_variable(tmp_path):
    """Claude Code by the helper and Codex still with the variable, as 0.59 left them."""
    home = make_home(tmp_path, codex=True, opencode=False, complete=False)
    assert _run(install.plan_install(_opts(home, tmp_path, web_token_env=True))) == 0
    entry = f'[mcp_servers.{install.SERVER_NAME}]\nurl = "http://127.0.0.1:9393/mcp"\n'
    entry += f'bearer_token_env_var = "{VARIABLE}"'
    config_path = home / ".codex" / "config.toml"
    config_path.write_text(install.upsert_codex_mcp("", entry), encoding="utf-8")
    return home


def test_codex_and_opencode_stop_reading_the_variable(tmp_path):
    """They have no header command: they go through the bridge, which reads the store."""
    home = make_home(tmp_path, codex=True, opencode=True, complete=False)
    opts = _opts(home, tmp_path, web_token_env=True, targets={"claude", "codex", "opencode"})

    assert _run(install.plan_install(opts)) == 0

    assert install.clients_reading_variable(home, VARIABLE) == []
    argv = [str(tmp_path / "bin" / "local-delegate.exe"), "desktop-bridge"]
    codex = install.codex_mcp_installed(home)
    assert [codex["command"], *codex["args"]] == argv
    assert install.opencode_mcp_installed(home) == {"type": "local", "command": argv}


# --- La migración: la variable solo se borra si nadie la lee ------------------------------------
class _Key:
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


@pytest.fixture
def user_env(monkeypatch):
    """Windows simulado con un `HKCU\\Environment` que se puede leer y borrar."""
    state: dict = {"values": {}, "deleted": []}

    def query(_key, name):
        if name not in state["values"]:
            raise FileNotFoundError(name)
        return state["values"][name], 1

    def delete(_key, name):
        del state["values"][name]
        state["deleted"].append(name)

    fake = types.SimpleNamespace(
        HKEY_CURRENT_USER="HKCU",
        KEY_SET_VALUE=2,
        REG_SZ=1,
        REG_EXPAND_SZ=2,
        OpenKey=lambda *_args: _Key(),
        QueryValueEx=query,
        DeleteValue=delete,
        ExpandEnvironmentStrings=lambda value: value,
    )
    monkeypatch.setattr(token_source.sys, "platform", "win32")
    monkeypatch.setattr(keychain.sys, "platform", "win32")
    monkeypatch.setattr(token_source, "_winreg", lambda: fake)
    monkeypatch.setattr(token_source, "_broadcast_environment_change", lambda: None)
    return state


def test_migration_removes_the_variable_once_claude_uses_the_helper(
    tmp_path, user_env, credential_store_memory
):
    user_env["values"][VARIABLE] = FAKE_TOKEN
    home = _home(tmp_path)
    assert _run(install.plan_install(_opts(home, tmp_path, web_token_env=True))) == 0

    message = install._credential_action(types.SimpleNamespace(home=home)).run()

    assert user_env["deleted"] == [VARIABLE]
    assert credential_store_memory.values[SERVICE] == FAKE_TOKEN
    assert FAKE_TOKEN not in message


def test_migration_keeps_the_variable_while_codex_reads_it_and_says_why(
    tmp_path, user_env, credential_store_memory
):
    user_env["values"][VARIABLE] = FAKE_TOKEN
    home = _codex_with_the_variable(tmp_path)

    message = install._credential_action(types.SimpleNamespace(home=home)).run()

    assert user_env["deleted"] == []
    assert user_env["values"][VARIABLE] == FAKE_TOKEN
    assert credential_store_memory.values[SERVICE] == FAKE_TOKEN  # copiado igualmente
    assert "Codex" in message and "install --web-token-env" in message
    assert FAKE_TOKEN not in message


# --- `doctor` ----------------------------------------------------------------------------------
def _ctx(home, **kwargs):
    from test_checks import make_ctx

    return make_ctx(home, daemon_needs_token=lambda host, port: True, **kwargs)


def _daemon_auth(ctx):
    return {check.id: result for check, result in checks.run_all(ctx)}["service.daemon_auth"]


def test_doctor_accepts_the_helper_with_the_token_in_the_store(tmp_path, monkeypatch):
    monkeypatch.delenv(VARIABLE, raising=False)
    home = _home(tmp_path)
    assert _run(install.plan_install(_opts(home, tmp_path, web_token_env=True))) == 0

    result = _daemon_auth(_ctx(home, stored_web_token=lambda: True))

    assert result.status == checks.OK
    assert FAKE_TOKEN not in result.detail


def test_doctor_warns_when_the_helper_has_no_token_to_hand_out(tmp_path):
    home = _home(tmp_path)
    assert _run(install.plan_install(_opts(home, tmp_path, web_token_env=True))) == 0

    result = _daemon_auth(_ctx(home, stored_web_token=lambda: False))

    assert result.status == checks.WARN
    assert "token --header" in result.detail


def test_doctor_stops_warning_about_plaintext_once_it_is_gone(tmp_path):
    home = _home(tmp_path)
    assert _run(install.plan_install(_opts(home, tmp_path, web_token_env=True))) == 0

    result = _daemon_auth(
        _ctx(home, stored_web_token=lambda: True, plaintext_web_token=lambda: None)
    )

    assert "HKCU" not in result.detail


def test_doctor_names_why_the_variable_must_stay(tmp_path, monkeypatch):
    monkeypatch.setenv(VARIABLE, FAKE_TOKEN)
    home = _codex_with_the_variable(tmp_path)

    result = _daemon_auth(
        _ctx(home, stored_web_token=lambda: True, plaintext_web_token=lambda: "stored")
    )

    assert result.status == checks.WARN
    assert "HKCU" in result.detail
    assert "Codex" in result.detail and "local-delegate update" in result.detail
    assert FAKE_TOKEN not in result.detail + (result.fix_hint or "")
