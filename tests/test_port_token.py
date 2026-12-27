"""The port always demands a token, on loopback too: made when missing, kept where every client of the
user finds it, and never replaced because a store did not answer (REQ-004, REQ-005)."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
from pathlib import Path

import child_daemon
import httpx2
import pytest

from local_delegate import (
    config,
    credential_store,
    daemon,
    daemon_client,
    desktop_bridge,
    keychain,
    port_token_file,
    token_source,
)

SERVICE = keychain.WEB_TOKEN_SERVICE
posix_only = pytest.mark.skipif(sys.platform == "win32", reason="POSIX files")


@pytest.fixture(autouse=True)
def _clean(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "WEB_TOKEN", "")
    monkeypatch.setattr(config, "LOG_DIR", tmp_path / "data")
    monkeypatch.setattr(token_source, "_sleep", lambda _s: None)


@pytest.fixture
def system(monkeypatch):
    """Pretends to be another system, for the branches that depend on it."""

    def be(platform: str) -> None:
        monkeypatch.setattr(token_source, "is_macos", lambda: platform == "darwin")
        monkeypatch.setattr(keychain, "is_macos", lambda: False)
        monkeypatch.setattr(token_source.sys, "platform", platform)

    return be


class Store:
    """A store that fails where it is told to."""

    name = "test"

    def __init__(self, value=None, read_fails=0, write_fails=False):
        self.value, self.read_fails, self.write_fails = value, read_fails, write_fails
        self.written: list[str] = []

    def read(self, service):
        if self.read_fails:
            self.read_fails -= 1
            raise credential_store.CredentialStoreError(credential_store.ERROR_READ, service)
        return self.value

    def write(self, service, value):
        if self.write_fails:
            raise credential_store.CredentialStoreError(credential_store.ERROR_WRITE, service)
        self.written.append(value)
        self.value = value


# --- Making it ---------------------------------------------------------------------------------


@pytest.mark.parametrize("platform", ["win32", "darwin", "linux"])
def test_a_missing_token_is_made_once_and_kept_in_the_store(monkeypatch, system, platform):
    system(platform)
    store = Store()
    monkeypatch.setattr(credential_store, "_override", store)
    assert token_source.ensure_port_token() == token_source.STORE_GENERATED
    made = store.value
    assert len(made) >= 40 and token_source.daemon_token() == made
    assert token_source.ensure_port_token() == token_source.STORE_PRESENT
    assert store.written == [made]
    assert not port_token_file.path().exists()


def test_the_variable_is_enough_and_nothing_is_written(monkeypatch):
    store = Store()
    monkeypatch.setattr(credential_store, "_override", store)
    monkeypatch.setattr(config, "WEB_TOKEN", "from-the-environment")
    assert token_source.ensure_port_token() == token_source.STORE_PRESENT
    assert store.written == []


def test_the_token_of_the_registry_is_used_before_making_another(monkeypatch):
    store = Store()
    monkeypatch.setattr(credential_store, "_override", store)
    monkeypatch.setattr(token_source, "read_user_environment", lambda _name: "from-the-registry")
    assert token_source.ensure_port_token() == token_source.STORE_PRESENT
    assert token_source.daemon_token() == "from-the-registry"
    assert config.web_auth_headers() == {"Authorization": "Bearer from-the-registry"}
    assert store.written == []


def test_two_at_once_end_with_the_same_token(monkeypatch):
    store = Store()
    monkeypatch.setattr(credential_store, "_override", store)
    outcomes = []
    threads = [
        threading.Thread(target=lambda: outcomes.append(token_source.ensure_port_token()))
        for _ in range(6)
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(20)
    assert len(store.written) == 1
    assert sorted(outcomes) == ["generated"] + ["present"] * 5


# --- A store that does not answer ----------------------------------------------------------------


@pytest.mark.parametrize("platform", ["win32", "darwin"])
def test_a_store_that_does_not_answer_never_loses_its_token(monkeypatch, system, platform):
    system(platform)
    store = Store(value="the-good-one", read_fails=1000)
    monkeypatch.setattr(credential_store, "_override", store)
    assert token_source.ensure_port_token() == token_source.STORE_UNREADABLE
    assert store.written == [] and store.value == "the-good-one"
    assert not port_token_file.path().exists()


def test_a_store_that_opens_a_moment_later_is_used(monkeypatch, system):
    system("darwin")
    store = Store(value="the-good-one", read_fails=5)
    monkeypatch.setattr(credential_store, "_override", store)
    assert token_source.ensure_port_token() == token_source.STORE_PRESENT
    assert store.written == []


@posix_only
@pytest.mark.parametrize(
    "store",
    [Store(read_fails=1000), Store(write_fails=True), None],
    ids=["does-not-read", "does-not-write", "no-store"],
)
def test_linux_falls_back_to_the_file_and_the_file_wins_from_then_on(monkeypatch, system, store):
    system("linux")
    monkeypatch.setattr(port_token_file, "supported", lambda: True)
    monkeypatch.setattr(credential_store, "_override", store)
    monkeypatch.setattr(credential_store, "backend", lambda: store)
    assert token_source.ensure_port_token() == token_source.STORE_GENERATED
    made = port_token_file.path().read_text()
    if store is not None:
        assert store.written == []  # it may hold a token: only the file was written
    assert token_source.daemon_token() == made
    # The keyring opens later with another value: daemon and clients still agree.
    monkeypatch.setattr(credential_store, "backend", lambda: Store(value="another"))
    assert token_source.daemon_token() == made
    assert token_source.web_token() == made
    assert json.loads(token_source.header_helper_output()) == {"Authorization": f"Bearer {made}"}


def test_windows_without_a_way_to_keep_it_says_so(monkeypatch, system):
    system("win32")
    monkeypatch.setattr(credential_store, "_override", Store(write_fails=True))
    assert token_source.ensure_port_token() == token_source.STORE_WRITE_FAILED
    assert token_source.daemon_token() == ""


@pytest.mark.parametrize("outcome", ["unreadable", "write_failed", "verify_failed", "unavailable"])
def test_without_a_token_nothing_listens_and_it_is_said(monkeypatch, capsys, outcome):
    monkeypatch.setattr(token_source, "ensure_port_token", lambda: outcome)
    monkeypatch.setattr(daemon, "build_app", lambda *_: pytest.fail("it was going to listen"))
    port = child_daemon.free_port()
    assert daemon.serve("127.0.0.1", port) == config.EXIT_TRY_LATER
    said = capsys.readouterr().out
    assert "LOCAL_DELEGATE_WEB_TOKEN" in said and "cli.daemon" not in said
    assert not (config.LOG_DIR / "daemon.json").exists()


# --- `lookup`: missing is not the same as silent -------------------------------------------------


def _answers(monkeypatch, code: int, out: str = "", err: str = "") -> None:
    done = subprocess.CompletedProcess([], code, out, err)
    monkeypatch.setattr(credential_store, "_run", lambda *_a, **_k: done)


@pytest.mark.parametrize(
    ("backend", "code", "out", "err", "expected"),
    [
        (credential_store.MacKeychain, 0, "abc\n", "", ("abc", "found")),
        (credential_store.MacKeychain, 44, "", "could not be found", (None, "absent")),
        (credential_store.MacKeychain, 36, "", "interaction not allowed", (None, "unreadable")),
        (credential_store.SecretTool, 0, "abc", "", ("abc", "found")),
        (credential_store.SecretTool, 1, "", "", (None, "absent")),
        (credential_store.SecretTool, 1, "", "Cannot autolaunch D-Bus", (None, "unreadable")),
    ],
)
def test_lookup_tells_missing_from_silent(monkeypatch, backend, code, out, err, expected):
    monkeypatch.setattr(credential_store, "_override", backend())
    _answers(monkeypatch, code, out, err)
    assert credential_store.lookup(SERVICE) == expected
    assert credential_store.read(SERVICE) == expected[0]


# --- The file ------------------------------------------------------------------------------------


@posix_only
def test_the_file_is_private_and_one_that_is_not_is_ignored(tmp_path):
    port_token_file.write("abc")
    path = port_token_file.path()
    assert path.stat().st_mode & 0o777 == 0o600
    assert path.parent.stat().st_mode & 0o777 == 0o700
    assert port_token_file.read() == "abc"
    path.chmod(0o640)
    assert port_token_file.read() is None
    path.unlink()
    other = tmp_path / "other"
    other.write_text("planted")
    other.chmod(0o600)
    path.symlink_to(other)
    assert port_token_file.read() is None


def test_a_failed_write_leaves_nothing_behind(monkeypatch):
    def fails(*_args):
        raise OSError("disk full")

    monkeypatch.setattr(port_token_file.os, "replace", fails)
    with pytest.raises(OSError):
        port_token_file.write("abc")
    assert list(port_token_file.path().parent.iterdir()) == []


# --- Whoever was there before the token --------------------------------------------------------------


def test_that_there_is_no_token_is_not_remembered(credential_store_memory):
    assert config.web_auth_headers() == {}
    credential_store_memory.values[SERVICE] = "made-later"
    assert config.web_auth_headers() == {"Authorization": "Bearer made-later"}


def _gate(expected: str):
    """What the port answers: 200 with the right token, our 401 with any other."""

    def handler(request: httpx2.Request) -> httpx2.Response:
        if request.headers.get("authorization") == f"Bearer {expected}":
            return httpx2.Response(
                200, json={"service": "local-delegate", "mode": "daemon", "pid": 7}
            )
        return httpx2.Response(401, headers={"www-authenticate": 'Basic realm="local-delegate"'})

    return httpx2.MockTransport(handler)


def test_an_old_variable_does_not_hide_a_rotated_token(
    monkeypatch, credential_store_memory, port_holder
):
    port_holder("the-new-one")
    credential_store_memory.values[SERVICE] = "the-new-one"
    monkeypatch.setattr(config, "WEB_TOKEN", "the-old-one")
    real = httpx2.Client
    monkeypatch.setattr(
        daemon_client.httpx2,
        "Client",
        lambda **_k: real(transport=_gate("the-new-one"), trust_env=False),
    )
    assert daemon_client.query_daemon("127.0.0.1", 9)["pid"] == 7


def test_the_bridge_finds_a_token_made_after_it_started(credential_store_memory):
    bridge = desktop_bridge.Bridge("http://127.0.0.1:9/mcp")
    assert bridge._token() == ""
    credential_store_memory.values[SERVICE] = "made-later"
    assert bridge._token(refresh=True) == "made-later"


def test_the_bridge_leaves_its_old_variable_after_a_401(monkeypatch, credential_store_memory):
    monkeypatch.setattr(token_source, "web_token", lambda: "the-old-one")
    credential_store_memory.values[SERVICE] = "the-new-one"
    bridge = desktop_bridge.Bridge("http://127.0.0.1:9/mcp")
    assert bridge._token() == "the-old-one"
    assert bridge._token(refresh=True) == "the-new-one"


# --- For real -------------------------------------------------------------------------------------


def test_a_real_daemon_without_a_token_makes_it_and_demands_it(tmp_path):
    port = child_daemon.free_port()
    env = child_daemon.environment(tmp_path / "child", LOCAL_DELEGATE_WEB_PORT=str(port))
    base = f"http://127.0.0.1:{port}"
    with child_daemon.serving(env, "127.0.0.1", port):
        for path in ("/api/daemon", "/api/stats", "/mcp", "/"):
            assert httpx2.get(base + path, trust_env=False).status_code == 401, path
        token = Path(env["LOCAL_DELEGATE_LOG_DIR"], "port-token").read_text()
        headers = {"Authorization": f"Bearer {token}"}
        assert httpx2.get(f"{base}/api/stats", headers=headers, trust_env=False).is_success
        # The commands of the same user get in without being told anything.
        assert "The daemon answers" in child_daemon.run(["service", "status"], env).stdout
    log = Path(env["LOCAL_DELEGATE_LOG_DIR"], "child-output.txt").read_text("utf-8")
    assert "a port token was generated" in log and token not in log
    # The next run keeps it.
    with child_daemon.serving(env, "127.0.0.1", port):
        assert httpx2.get(f"{base}/api/daemon", headers=headers, trust_env=False).is_success


def test_a_child_of_the_suite_leaves_the_home_alone(tmp_path):
    env = child_daemon.environment(tmp_path)
    with child_daemon.serving(env, "127.0.0.1", child_daemon.free_port()):
        assert os.listdir(env["HOME"]) == []


# --- A daemon this console cannot get into ----------------------------------------------------------
_really_another = token_source._listener_has_another


@pytest.mark.parametrize(("holder", "refused"), [("only-the-service", True), ("", False)])
def test_no_new_token_next_to_a_daemon_that_has_another(
    monkeypatch, system, port_holder, holder, refused
):
    system("darwin")
    store = Store()
    monkeypatch.setattr(credential_store, "backend", lambda: store)
    monkeypatch.setattr(token_source, "_listener_has_another", _really_another)
    port_holder(holder)
    for share in (
        token_source.share_port_token,
        lambda: token_source.ensure_web_token(remove_plaintext=False),
    ):
        store.value, store.written = None, []
        keychain.forget(SERVICE)
        outcome = share()
        assert (outcome == token_source.STORE_OTHER_DAEMON) is refused
        assert (store.written == []) is refused


def test_a_registry_copy_does_not_write_over_a_store_that_does_not_answer(monkeypatch, system):
    system("win32")
    store = Store(value="inside", read_fails=1000)
    monkeypatch.setattr(credential_store, "backend", lambda: store)
    monkeypatch.setattr(token_source, "read_user_environment", lambda _name: "of-the-registry")
    name = token_source.TOKEN_VARIABLE
    assert token_source.migrate_from_registry(name, remove=True) == token_source.STORE_UNREADABLE
    assert store.value == "inside" and store.written == []
