"""The entries that talk to the daemon get a credential by themselves (REQ-006, REQ-007, REQ-008)."""

from __future__ import annotations

import json
import logging
import tomllib
from pathlib import Path

import pytest
from conftest import make_home

from local_delegate import (
    checks,
    client_auth,
    config,
    daemon,
    desktop_config,
    install,
    keychain,
    token_source,
    update,
)

URL = "http://127.0.0.1:9393/mcp"
VARIABLE = install.WEB_TOKEN_VAR
SERVICE = keychain.WEB_TOKEN_SERVICE
NAME = install.SERVER_NAME


@pytest.fixture
def home(tmp_path):
    return make_home(tmp_path, codex=True, opencode=True, complete=False)


@pytest.fixture
def executable(tmp_path):
    path = tmp_path / "bin" / "local-delegate.exe"
    path.parent.mkdir()
    path.write_text("")
    return path


@pytest.fixture
def target(executable, monkeypatch):
    monkeypatch.delenv(VARIABLE, raising=False)
    return client_auth.Target("127.0.0.1", 9393, executable)


def _write(home: Path, client: str, entry: dict, extra: str = "") -> Path:
    if client == "claude":
        path = home / ".claude.json"
        data = {"projects": {"x": 1}, "mcpServers": {"other": {"command": "x"}, NAME: entry}}
    elif client == "opencode":
        path = install.opencode_dir(home) / "opencode.json"
        data = {"theme": "dark", "mcp": {"other": {"type": "local", "command": ["x"]}, NAME: entry}}
    else:
        path = home / ".codex" / "config.toml"
        lines = "\n".join(f"{key} = {json.dumps(value)}" for key, value in entry.items())
        path.write_text(
            f'model = "m"\n\n[mcp_servers.{NAME}]\n{lines}\n{extra}\n[mcp_servers.other]\n'
            'command = "x"\n',
            encoding="utf-8",
        )
        return path
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")
    return path


def _bare(client: str, url: str = URL) -> dict:
    kinds = {"claude": {"type": "http"}, "opencode": {"type": "remote"}, "codex": {}}
    return {**kinds[client], "url": url}


def _with(client: str, reference: str) -> dict:
    if client == "codex":
        return {**_bare(client), "bearer_token_env_var": reference}
    wrapped = f"{{env:{reference}}}" if client == "opencode" else f"${{{reference}}}"
    return {**_bare(client), "headers": {"Authorization": f"Bearer {wrapped}"}}


def _read(client: str, path: Path) -> dict:
    if client == "codex":
        return tomllib.loads(path.read_text("utf-8"))["mcp_servers"][NAME]
    data = json.loads(path.read_text("utf-8"))
    return data["mcpServers" if client == "claude" else "mcp"][NAME]


def _gets_in(client: str, entry: dict, executable: Path) -> bool:
    if client == "claude":
        return entry.get("headersHelper") == f'"{executable}" token --header'
    return desktop_config.bridge_command(entry) == str(executable)


clients = pytest.mark.parametrize("client", client_auth.CLIENTS)


@clients
def test_an_entry_without_a_credential_gets_one_and_nothing_else_changes(
    home, target, executable, client
):
    extra = {"claude": {"timeout": 9}, "opencode": {"timeout": 9, "enabled": False}}.get(client, {})
    if client == "codex":
        extra = {"tool_timeout_sec": 900, "enabled": False, "omit_tools_from": ["deferred"]}
    path = _write(home, client, {**_bare(client), **extra})
    before = path.read_text("utf-8")
    assert client_auth.pending(home, target) == [(client, path)]

    assert client_auth.switch(client, path, target) == client_auth.Outcome(client, path)

    entry = _read(client, path)
    assert _gets_in(client, entry, executable)
    assert {key: entry[key] for key in extra} == extra
    if client == "codex":
        kept = [line for line in before.splitlines() if not line.startswith("url")]
        assert [line for line in path.read_text("utf-8").splitlines() if line in kept] == kept
    else:
        old, new = json.loads(before), json.loads(path.read_text("utf-8"))
        key = "mcpServers" if client == "claude" else "mcp"
        del old[key][NAME], new[key][NAME]
        assert new == old
    # Idempotent: the next start finds nothing to do and does not write.
    assert client_auth.pending(home, target) == []
    assert client_auth.switch(client, path, target) is None


@clients
@pytest.mark.parametrize(
    "url",
    [
        "http://127.0.0.1:9394/mcp",
        "http://192.0.2.7:9393/mcp",
        "https://127.0.0.1:9393/mcp",
        "http://[::1]:9393/mcp",
        "http://localhost.example:9393/mcp",
        "not a url",
    ],
)
def test_an_entry_of_another_server_is_left_alone(home, target, client, url):
    path = _write(home, client, _bare(client, url))
    before = path.read_bytes()
    assert client_auth.pending(home, target) == []
    assert client_auth.switch(client, path, target) is None
    assert path.read_bytes() == before


@clients
def test_a_credential_of_the_user_is_left_alone(home, target, client):
    entries = [_with(client, "OTHER_VARIABLE")]
    if client == "codex":
        entries.append({**_bare(client), "http_headers": {}} | {"http_headers": "x"})
    else:
        entries.append({**_bare(client), "headers": {"authorization": "Bearer literal"}})
    if client == "claude":
        entries.append({**_bare(client), "headersHelper": "their-program"})
    for entry in entries:
        _write(home, client, entry)
        assert client_auth.pending(home, target) == [], entry


@clients
def test_our_variable_stays_while_it_works_unless_asked(
    home, target, executable, client, monkeypatch
):
    _write(home, client, _with(client, VARIABLE))
    assert len(client_auth.pending(home, target)) == 1  # nobody defines it: a 401
    monkeypatch.setenv(VARIABLE, "x")
    assert client_auth.pending(home, target) == []
    leaving = client_auth.Target("127.0.0.1", 9393, executable, leave_variable=True)
    ((_, path),) = client_auth.pending(home, leaving)
    client_auth.switch(client, path, leaving)
    assert VARIABLE not in path.read_text("utf-8")
    assert install.clients_reading_variable(home, VARIABLE) == []


@clients
def test_an_entry_follows_the_executable(home, target, executable, client, tmp_path):
    gone, other = tmp_path / "gone" / "local-delegate", tmp_path / "other" / "local-delegate"
    other.parent.mkdir()
    other.write_text("")
    for old, by_itself in ((gone, 1), (other, 0)):
        if client == "claude":
            entry = {**_bare(client), "headersHelper": f'"{old}" token --header'}
        elif client == "opencode":
            entry = {"type": "local", "command": [str(old), "desktop-bridge", "--url", "http://h/"]}
        else:
            entry = {"command": str(old), "args": ["desktop-bridge", "--url", "http://h/"]}
        path = _write(home, client, entry)
        assert len(client_auth.pending(home, target)) == by_itself
        following = client_auth.Target("127.0.0.1", 9393, executable, follow=True)
        client_auth.switch(client, path, following)
        assert _gets_in(client, _read(client, path), executable)
        if client != "claude":
            assert desktop_config.bridge_url(_read(client, path)) == "http://h/"


@pytest.mark.parametrize("client", ["codex", "opencode"])
def test_another_port_goes_in_the_bridge(home, executable, client, monkeypatch):
    monkeypatch.delenv(VARIABLE, raising=False)
    url = "http://127.0.0.1:9555/mcp"
    path = _write(home, client, _bare(client, url))
    client_auth.switch(client, path, client_auth.Target("127.0.0.1", 9555, executable))
    assert desktop_config.bridge_url(_read(client, path)) == url


def test_a_file_that_cannot_be_rewritten_is_said_and_not_touched(home, target):
    path = install.opencode_dir(home) / "opencode.jsonc"
    text = "// mine\n" + json.dumps({"mcp": {NAME: _bare("opencode")}})
    path.write_text(text, encoding="utf-8")
    assert client_auth.pending(home, target) == [("opencode", path)]
    outcome = client_auth.switch("opencode", path, target)
    assert outcome.blocked and str(path) in client_auth.describe(outcome)
    assert path.read_text("utf-8") == text


def test_what_the_client_wrote_meanwhile_is_kept(home, target, executable, monkeypatch):
    path = _write(home, "claude", _bare("claude"))
    real = install._atomic_write
    turns = iter([True])

    def interfered(where, data, **kwargs):
        if next(turns, False):
            current = json.loads(path.read_text("utf-8"))
            current["projects"]["new"] = 2
            path.write_text(json.dumps(current), encoding="utf-8")
        real(where, data, **kwargs)

    monkeypatch.setattr(install, "_atomic_write", interfered)
    assert not client_auth.switch("claude", path, target).blocked
    assert json.loads(path.read_text("utf-8"))["projects"] == {"x": 1, "new": 2}
    assert _gets_in("claude", _read("claude", path), executable)


@pytest.mark.parametrize(
    ("url", "host", "same"),
    [
        ("http://localhost:9393/mcp", "127.0.0.1", True),
        ("http://127.0.0.1:9393/mcp", "0.0.0.0", True),
        ("http://[::1]:9393/mcp", "0.0.0.0", False),
        ("http://[::1]:9393/mcp", "::", True),
        ("http://127.0.0.1:9393/mcp", "::", False),  # nobody answers there by IPv4
        ("http://[::1]:9393/mcp", "::1", True),
        ("http://127.0.0.1:9393/mcp", "::1", False),
        ("http://192.0.2.7:9393/mcp", "192.0.2.7", True),
        ("http://127.0.0.1:9393/mcp", "192.0.2.7", False),
        ("http://[broken:9393/mcp", "127.0.0.1", False),
        (None, "127.0.0.1", False),
    ],
)
def test_which_urls_are_this_daemon(url, host, same):
    assert client_auth.is_this_daemon(url, host, 9393) is same


# --- The daemon does it when it starts ------------------------------------------------------------
@pytest.fixture
def started(home, executable, monkeypatch, tmp_path, real_client_auth):
    monkeypatch.setattr(Path, "home", classmethod(lambda _cls: home))
    monkeypatch.setattr(install, "desktop_executable", lambda _opts: executable)
    monkeypatch.setattr(install, "desktop_unstable_reason", lambda _opts: None)
    monkeypatch.setattr(config, "LOG_DIR", tmp_path / "data")
    monkeypatch.setattr(config, "WEB_TOKEN", "")
    monkeypatch.setattr(token_source, "read_user_environment", lambda _name: None)
    monkeypatch.delenv(VARIABLE, raising=False)
    return lambda: daemon._credential_for_the_clients("127.0.0.1", 9393, lambda: True)


def test_the_daemon_gives_every_client_a_way_in(started, home, executable, credential_store_memory):
    credential_store_memory.values[SERVICE] = "the-token"
    paths = {client: _write(home, client, _bare(client)) for client in client_auth.CLIENTS}
    started()
    for client, path in paths.items():
        assert _gets_in(client, _read(client, path), executable)
        assert "the-token" not in path.read_text("utf-8")


def test_a_token_only_in_the_environment_is_shared_first(
    started, home, credential_store_memory, monkeypatch
):
    monkeypatch.setattr(config, "WEB_TOKEN", "of-the-service")
    _write(home, "codex", _bare("codex"))
    started()
    assert credential_store_memory.values[SERVICE] == "of-the-service"
    assert client_auth._entry("codex", home / ".codex" / "config.toml")["command"]


@pytest.mark.parametrize("where", ["store", "registry"])
def test_with_another_token_in_the_store_nothing_is_touched(
    started, home, credential_store_memory, monkeypatch, caplog, where
):
    monkeypatch.setattr(config, "WEB_TOKEN", "of-the-service")
    if where == "store":
        credential_store_memory.values[SERVICE] = "another"
    else:
        monkeypatch.setattr(token_source, "read_user_environment", lambda _name: "another")
    path = _write(home, "claude", _bare("claude"))
    before = path.read_bytes()
    started()
    assert path.read_bytes() == before
    assert caplog.records and "of-the-service" not in caplog.text


def test_what_was_written_reaches_the_log_of_the_daemon(
    started, home, credential_store_memory, caplog
):
    """The file only keeps warnings and up."""
    credential_store_memory.values[SERVICE] = "the-token"
    path = _write(home, "claude", _bare("claude"))
    started()
    said = [r.getMessage() for r in caplog.records if r.levelno >= logging.WARNING]
    assert any(str(path) in line for line in said)


def test_a_file_that_makes_no_sense_is_named(started, home, caplog):
    path = home / ".codex" / "config.toml"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("[broken", encoding="utf-8")
    started()
    assert str(path) in caplog.text and path.read_text("utf-8") == "[broken"


def test_from_a_checkout_nothing_is_written(started, home, monkeypatch, caplog):
    monkeypatch.setattr(install, "desktop_unstable_reason", lambda _opts: "editable")
    path = _write(home, "claude", _bare("claude"))
    before = path.read_bytes()
    started()
    assert path.read_bytes() == before
    assert "Claude Code" in caplog.text and "uv tool install" in caplog.text


# --- `update` ---------------------------------------------------------------------------------------
@pytest.fixture
def updating(started, home, monkeypatch):
    """`update` on Windows with the token in the plain-text variable of the user."""
    registry = {VARIABLE: "the-token"}
    monkeypatch.setattr(token_source, "read_user_environment", registry.get)

    def delete(name):
        del registry[name]
        return True

    monkeypatch.setattr(token_source, "_delete_user_environment", delete)
    monkeypatch.setattr(update.sys, "platform", "win32")
    monkeypatch.setenv(VARIABLE, "the-token")
    monkeypatch.setattr(config, "WEB_TOKEN", "the-token")
    opts = update.Options(home=home)

    def run() -> list[str]:
        lines: list[str] = []
        run.failures = install.apply(
            update.plan_client_auth(opts), dry_run=False, out=lambda line: lines.append(str(line))
        )
        return lines

    run.registry = registry
    return run


@pytest.mark.parametrize("order", ["update", "install"])
def test_with_a_daemon_that_has_another_token_no_entry_is_written(
    started, home, executable, monkeypatch, order
):
    """Its token may live only in the environment of its service: a new one would close the door to
    the clients that do get in now."""
    monkeypatch.setattr(token_source, "_listener_has_another", lambda: True)
    monkeypatch.setattr(install, "_touches_credentials", lambda _home: True)
    paths = [_write(home, client, _bare(client)) for client in ("codex", "opencode")]
    before = [path.read_bytes() for path in paths]
    if order == "update":
        monkeypatch.setattr(update.Options, "simulated_home", False, raising=False)
        actions = update.plan_client_auth(update.Options(home=home))
    else:
        actions = install.plan_install(
            install.Options(
                home=home,
                components={"mcp"},
                targets={"codex", "opencode"},
                python_exe="python",
                mcp_mode="http",
                use_cli=False,
            )
        )
    said: list[str] = []
    failures = install.apply(actions, dry_run=False, out=lambda line: said.append(str(line)))
    assert failures == 2
    assert [path.read_bytes() for path in paths] == before


def test_update_takes_everybody_off_the_variable_and_removes_it(
    updating, home, executable, credential_store_memory
):
    paths = {
        client: _write(home, client, _with(client, VARIABLE)) for client in client_auth.CLIENTS
    }
    lines = updating()
    assert updating.failures == 0
    assert updating.registry == {}
    assert credential_store_memory.values[SERVICE] == "the-token"
    for client, path in paths.items():
        assert _gets_in(client, _read(client, path), executable)
    assert "the-token" not in "".join(lines)
    assert update.plan_client_auth(update.Options(home=home)) == []


def test_update_keeps_the_variable_while_somebody_reads_it(
    updating, home, credential_store_memory, monkeypatch, tmp_path
):
    desktop = tmp_path / "desktop.json"
    monkeypatch.setattr(install, "desktop_config_path", lambda _opts: desktop)
    args = ["mcp-remote", URL, "--header", f"Authorization:Bearer ${{{VARIABLE}}}"]
    entry = {"command": "npx", "args": args}
    desktop.write_text(json.dumps({"mcpServers": {NAME: entry}}), encoding="utf-8")
    lines = updating()
    assert updating.registry == {VARIABLE: "the-token"}
    assert "Claude Desktop" in "".join(lines)


def test_update_does_not_choose_between_two_tokens(updating, home, credential_store_memory):
    credential_store_memory.values[SERVICE] = "another"
    path = _write(home, "codex", _with("codex", VARIABLE))
    updating()
    assert updating.failures
    assert updating.registry == {VARIABLE: "the-token"}
    assert VARIABLE in path.read_text("utf-8")


# --- `install` and `doctor` ----------------------------------------------------------------------------
def _opts(home, executable, **extra):
    values = {
        "home": home,
        "targets": set(client_auth.CLIENTS),
        "components": {"mcp"},
        "python_exe": "python",
        "use_cli": False,
        "desktop_executable": executable,
        "mcp_mode": "http",
    }
    return install.Options(**values | extra)


def test_install_never_leaves_an_entry_without_a_credential(home, executable):
    install.apply(install.plan_install(_opts(home, executable)), dry_run=False, out=lambda _l: None)
    codex = home / ".codex" / "config.toml"
    assert _gets_in("codex", _read("codex", codex), executable)
    assert _gets_in("claude", _read("claude", home / ".claude.json"), executable)
    assert _gets_in("opencode", install.opencode_mcp_installed(home), executable)


def test_install_again_from_a_checkout_keeps_the_bridge(home, executable, monkeypatch):
    install.apply(install.plan_install(_opts(home, executable)), dry_run=False, out=lambda _l: None)
    before = (home / ".codex" / "config.toml").read_text("utf-8")
    monkeypatch.setattr(install, "desktop_unstable_reason", lambda _opts: "editable")
    again = _opts(home, None)
    install.apply(install.plan_install(again), dry_run=False, out=lambda _l: None)
    assert (home / ".codex" / "config.toml").read_text("utf-8") == before


@pytest.mark.parametrize(
    ("exists", "token", "accepts", "status"),
    [
        (True, "t", True, checks.OK),
        (True, "", True, checks.WARN),
        (True, "t", False, checks.WARN),
        (False, "t", True, checks.WARN),
    ],
)
def test_doctor_tries_the_bridge(home, executable, exists, token, accepts, status):
    from test_checks import make_ctx

    install.apply(install.plan_install(_opts(home, executable)), dry_run=False, out=lambda _l: None)
    if not exists:
        executable.unlink()
    ctx = make_ctx(
        home,
        daemon_needs_token=lambda *_a: True,
        stored_web_token=lambda: True,
        bridge_token=lambda: token,
        daemon_accepts_token=lambda *_a: accepts,
        plaintext_web_token=lambda: None,
    )
    results = {check.id: result for check, result in checks.run_all(ctx)}
    assert results["service.daemon_auth"].status == status, results["service.daemon_auth"].detail
    for client in ("codex", "opencode"):
        assert update._talks_to_the_daemon(results[f"scaffold.mcp_{client}"].detail)
