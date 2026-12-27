"""El almacén de credenciales del sistema y la migración del token en claro (T16, REQ-030).

Todo simulado: el Administrador de credenciales con un `advapi32` falso sobre las estructuras
reales de `ctypes`, y `secret-tool`/`security` con un `_run` falso que guarda lo que recibe. La
suite (conftest) ya pone un almacén en memoria y un registro vacío; ningún test llega al real.
Los secretos de aquí son valores falsos.
"""

from __future__ import annotations

import ctypes
import subprocess
import types

import pytest

from local_delegate import config, credential_store, keychain, token_source

FAKE_SECRET = "fake-secret-for-tests-ñ"


# --- Windows: `advapi32` simulado sobre las estructuras reales ---------------------------------
def _fake_advapi32(state: dict):
    """CredWriteW/CredReadW/CredDeleteW/CredFree en Python, con la misma forma de llamada."""
    credential, _pcred = credential_store._structures()
    state.setdefault("creds", {})
    state.setdefault("error", 0)
    state.setdefault("freed", 0)
    keep: list = []

    def cred_write(byref_credential, flags):
        cred = byref_credential._obj
        state["last_write"] = {
            "type": cred.Type,
            "persist": cred.Persist,
            "user": cred.UserName,
            "size": cred.CredentialBlobSize,
        }
        blob = ctypes.string_at(cred.CredentialBlob, cred.CredentialBlobSize)
        state["blob_pointer"] = (cred.CredentialBlob, cred.CredentialBlobSize)
        if state.get("fail_write"):
            state["error"] = 5
            return 0
        state["creds"][cred.TargetName] = blob
        return 1

    def cred_read(target, kind, flags, out):
        if target not in state["creds"]:
            state["error"] = 1168
            return 0
        data = state["creds"][target]
        buffer = (ctypes.c_ubyte * len(data)).from_buffer_copy(data)
        cred = credential()
        cred.Type = kind
        cred.TargetName = target
        cred.CredentialBlobSize = len(data)
        cred.CredentialBlob = ctypes.cast(buffer, ctypes.POINTER(ctypes.c_ubyte))
        keep.extend([buffer, cred])
        out._obj.contents = cred
        return 1

    def cred_delete(target, kind, flags):
        if state["creds"].pop(target, None) is None:
            state["error"] = 1168
            return 0
        return 1

    def cred_free(_pointer):
        state["freed"] += 1

    return types.SimpleNamespace(
        CredWriteW=cred_write, CredReadW=cred_read, CredDeleteW=cred_delete, CredFree=cred_free
    )


@pytest.fixture
def windows_api(monkeypatch):
    pytest.importorskip("ctypes.wintypes")
    state: dict = {}
    fake = _fake_advapi32(state)
    monkeypatch.setattr(credential_store, "_advapi32", lambda: fake)
    monkeypatch.setattr(credential_store, "_last_error", lambda: state["error"])
    return state


def test_windows_round_trip_in_utf16_with_user_persistence(windows_api):
    store = credential_store.WindowsCredentialManager()
    store.write("ld-test", FAKE_SECRET)

    assert windows_api["creds"]["ld-test"] == FAKE_SECRET.encode("utf-16-le")
    assert windows_api["last_write"]["type"] == 1  # CRED_TYPE_GENERIC
    assert windows_api["last_write"]["persist"] == 2  # CRED_PERSIST_LOCAL_MACHINE
    assert store.read("ld-test") == FAKE_SECRET
    assert windows_api["freed"] == 1  # cada CredReadW que encuentra algo se libera


def test_windows_write_wipes_its_copy_of_the_secret(windows_api):
    credential_store.WindowsCredentialManager().write("ld-test", FAKE_SECRET)

    pointer, size = windows_api["blob_pointer"]
    assert ctypes.string_at(pointer, size) == b"\x00" * size


def test_windows_missing_credential_is_none_and_delete_says_so(windows_api):
    store = credential_store.WindowsCredentialManager()

    assert store.read("absent") is None
    removed_absent = store.delete("absent")
    assert removed_absent is False
    store.write("ld-test", FAKE_SECRET)
    removed = store.delete("ld-test")
    assert removed is True
    assert store.read("ld-test") is None


def test_windows_write_failure_never_carries_the_secret(windows_api):
    windows_api["fail_write"] = True

    with pytest.raises(credential_store.CredentialStoreError) as caught:
        credential_store.WindowsCredentialManager().write("ld-test", FAKE_SECRET)
    assert FAKE_SECRET not in str(caught.value)
    assert caught.value.args == (credential_store.ERROR_WRITE, "ld-test", 5)


def test_windows_secret_too_long_is_refused(windows_api):
    with pytest.raises(credential_store.CredentialStoreError):
        credential_store.WindowsCredentialManager().write("ld-test", "x" * 2000)
    assert "ld-test" not in windows_api["creds"]


def test_windows_blob_written_by_hand_in_utf8_is_read():
    assert credential_store._decode_windows_blob(b"abc") == "abc"  # tamaño impar: UTF-8
    assert credential_store._decode_windows_blob("tok".encode("utf-16-le")) == "tok"
    assert credential_store._decode_windows_blob(b"") is None


# --- Linux y macOS: programas simulados -------------------------------------------------------
@pytest.fixture
def fake_run(monkeypatch):
    calls: list[dict] = []
    stored: dict[str, str] = {}

    def run(argv, stdin=None):
        calls.append({"argv": list(argv), "stdin": stdin})
        program = argv[0]
        if program == "secret-tool":
            verb, service = argv[1], argv[argv.index("service") + 1]
            if verb == "store":
                stored[service] = stdin
                return subprocess.CompletedProcess(argv, 0, "", "")
            if verb == "lookup":
                found = service in stored
                return subprocess.CompletedProcess(
                    argv, 0 if found else 1, stored.get(service, ""), ""
                )
            if verb == "clear":
                found = stored.pop(service, None) is not None
                return subprocess.CompletedProcess(argv, 0 if found else 1, "", "")
        if program == "/usr/bin/security":
            if argv[1] == "-i":
                service = stdin.split('-s "')[1].split('"')[0]
                stored[service] = stdin.split('-w "')[1].split('"')[0]
                return subprocess.CompletedProcess(argv, 0, "", "")
            service = argv[argv.index("-s") + 1]
            if argv[1] == "find-generic-password":
                found = service in stored
                return subprocess.CompletedProcess(
                    argv, 0 if found else 44, stored.get(service, ""), ""
                )
            if argv[1] == "delete-generic-password":
                found = stored.pop(service, None) is not None
                return subprocess.CompletedProcess(argv, 0 if found else 44, "", "")
        raise AssertionError(f"unexpected program {argv}")

    monkeypatch.setattr(credential_store, "_run", run)
    return calls, stored


@pytest.mark.parametrize(
    "store",
    [credential_store.SecretTool(), credential_store.MacKeychain()],
    ids=["secret-tool", "macos-keychain"],
)
def test_round_trip_never_puts_the_secret_on_the_command_line(fake_run, store):
    calls, _stored = fake_run
    store.write("ld-test", "fake-token_ABC-123")

    assert store.read("ld-test") == "fake-token_ABC-123"
    removed = store.delete("ld-test")
    assert removed is True
    assert store.read("ld-test") is None
    assert all("fake-token_ABC-123" not in " ".join(call["argv"]) for call in calls)


def test_secret_tool_that_does_not_answer_reads_as_nothing(monkeypatch):
    monkeypatch.setattr(credential_store, "_run", lambda argv, stdin=None: None)
    monkeypatch.setattr(credential_store, "_override", credential_store.SecretTool())

    assert credential_store.read("ld-test") is None  # sin colgarse ni lanzar


def test_keychain_refuses_a_value_it_cannot_quote(fake_run):
    with pytest.raises(credential_store.CredentialStoreError) as caught:
        credential_store.MacKeychain().write("ld-test", 'with "quotes"')
    assert "quotes" not in str(caught.value)


def test_backend_by_platform(monkeypatch):
    monkeypatch.setattr(credential_store, "_override", None)
    monkeypatch.setattr(credential_store.sys, "platform", "win32")
    assert credential_store.backend_name() == credential_store.BACKEND_WINDOWS
    monkeypatch.setattr(credential_store.sys, "platform", "darwin")
    assert credential_store.backend_name() == credential_store.BACKEND_KEYCHAIN
    monkeypatch.setattr(credential_store.sys, "platform", "linux")
    monkeypatch.setattr(credential_store.shutil, "which", lambda name: None)
    assert credential_store.backend() is None
    monkeypatch.setattr(credential_store.shutil, "which", lambda name: "/usr/bin/" + name)
    assert credential_store.backend_name() == credential_store.BACKEND_SECRET_TOOL


def test_empty_secret_is_refused(credential_store_memory):
    with pytest.raises(credential_store.CredentialStoreError):
        credential_store.write("ld-test", "")
    assert credential_store_memory.values == {}


# --- `keychain.read` fuera de macOS ------------------------------------------------------------
def test_keychain_read_uses_the_store_outside_macos(monkeypatch, credential_store_memory):
    monkeypatch.setattr(keychain.sys, "platform", "win32")
    credential_store_memory.values[keychain.API_KEY_SERVICE] = FAKE_SECRET

    assert keychain.credential("", keychain.API_KEY_SERVICE) == (
        FAKE_SECRET,
        keychain.SOURCE_KEYCHAIN,
    )
    assert (
        keychain.credential("${LOCAL_DELEGATE_API_KEY}", keychain.API_KEY_SERVICE)[0] == FAKE_SECRET
    )


def test_keychain_forget_drops_the_cached_answer(monkeypatch, credential_store_memory):
    monkeypatch.setattr(keychain.sys, "platform", "linux")
    assert keychain.read("ld-test") is None
    credential_store_memory.values["ld-test"] = FAKE_SECRET
    assert keychain.read("ld-test") is None  # una consulta por proceso
    keychain.forget("ld-test")
    assert keychain.read("ld-test") == FAKE_SECRET


# --- Migración desde `HKCU\Environment` -------------------------------------------------------
class _Key:
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


@pytest.fixture
def user_env(monkeypatch):
    """Windows simulado con un `HKCU\\Environment` que se puede leer y borrar."""
    state: dict = {"values": {}, "fail_delete": False, "deleted": []}

    def open_key(root, path, *_rest):
        if (root, path) != ("HKCU", "Environment"):
            raise OSError("no such key")
        return _Key()

    def query(_key, name):
        if name not in state["values"]:
            raise FileNotFoundError(name)
        return state["values"][name], 1

    def delete(_key, name):
        if state["fail_delete"]:
            raise PermissionError("denied")
        del state["values"][name]
        state["deleted"].append(name)

    fake = types.SimpleNamespace(
        HKEY_CURRENT_USER="HKCU",
        KEY_SET_VALUE=2,
        REG_SZ=1,
        REG_EXPAND_SZ=2,
        OpenKey=open_key,
        QueryValueEx=query,
        DeleteValue=delete,
        ExpandEnvironmentStrings=lambda value: value,
    )
    monkeypatch.setattr(token_source.sys, "platform", "win32")
    monkeypatch.setattr(keychain.sys, "platform", "win32")
    monkeypatch.setattr(token_source, "_winreg", lambda: fake)
    monkeypatch.setattr(token_source, "_broadcast_environment_change", lambda: None)
    monkeypatch.setattr(config, "WEB_TOKEN", "")
    return state


TOKEN = token_source.TOKEN_VARIABLE
SERVICE = keychain.WEB_TOKEN_SERVICE


def test_migration_copies_verifies_and_only_then_removes(user_env, credential_store_memory):
    user_env["values"][TOKEN] = FAKE_SECRET

    assert token_source.migrate_from_registry(TOKEN, remove=True) == token_source.STORE_MIGRATED
    assert credential_store_memory.values[SERVICE] == FAKE_SECRET
    assert user_env["deleted"] == [TOKEN]
    assert token_source.web_token() == FAKE_SECRET  # ahora sale del almacén


def test_migration_without_remove_keeps_the_variable(user_env, credential_store_memory):
    user_env["values"][TOKEN] = FAKE_SECRET

    assert token_source.migrate_from_registry(TOKEN, remove=False) == token_source.STORE_COPIED
    assert credential_store_memory.values[SERVICE] == FAKE_SECRET
    assert user_env["values"][TOKEN] == FAKE_SECRET


def test_migration_that_cannot_write_keeps_the_variable(user_env, monkeypatch):
    user_env["values"][TOKEN] = FAKE_SECRET

    def refuse(_service, _value):
        raise credential_store.CredentialStoreError("simulated")

    monkeypatch.setattr(credential_store._override, "write", refuse)
    assert token_source.migrate_from_registry(TOKEN, remove=True) == token_source.STORE_WRITE_FAILED
    assert user_env["values"][TOKEN] == FAKE_SECRET


def test_migration_that_reads_back_something_else_keeps_the_variable(
    user_env, credential_store_memory, monkeypatch
):
    user_env["values"][TOKEN] = FAKE_SECRET
    monkeypatch.setattr(
        credential_store_memory,
        "write",
        lambda s, v: credential_store_memory.values.__setitem__(s, "garbled"),
    )

    assert (
        token_source.migrate_from_registry(TOKEN, remove=True) == token_source.STORE_VERIFY_FAILED
    )
    assert user_env["values"][TOKEN] == FAKE_SECRET


def test_migration_never_overwrites_a_different_stored_value(user_env, credential_store_memory):
    user_env["values"][TOKEN] = FAKE_SECRET
    credential_store_memory.values[SERVICE] = "another-fake"

    assert token_source.migrate_from_registry(TOKEN, remove=True) == token_source.STORE_CONFLICT
    assert credential_store_memory.values[SERVICE] == "another-fake"
    assert user_env["values"][TOKEN] == FAKE_SECRET


def test_migration_reports_a_variable_it_could_not_remove(user_env, credential_store_memory):
    user_env["values"][TOKEN] = FAKE_SECRET
    user_env["fail_delete"] = True

    assert (
        token_source.migrate_from_registry(TOKEN, remove=True) == token_source.STORE_REMOVE_FAILED
    )
    assert credential_store_memory.values[SERVICE] == FAKE_SECRET
    assert user_env["values"][TOKEN] == FAKE_SECRET


def test_migration_without_a_store_touches_nothing(user_env, monkeypatch):
    user_env["values"][TOKEN] = FAKE_SECRET
    monkeypatch.setattr(credential_store, "backend", lambda: None)

    assert token_source.migrate_from_registry(TOKEN, remove=True) == token_source.STORE_UNAVAILABLE
    assert user_env["values"][TOKEN] == FAKE_SECRET


def test_nothing_in_the_registry_is_absent(user_env):
    assert token_source.migrate_from_registry(TOKEN, remove=True) == token_source.STORE_ABSENT


def test_store_wins_over_the_registry_for_the_bridge(user_env, credential_store_memory):
    user_env["values"][TOKEN] = "registry-fake"
    credential_store_memory.values[SERVICE] = FAKE_SECRET

    assert token_source.web_token() == FAKE_SECRET


# --- Generación (`install --web-token-env`) ---------------------------------------------------
def test_generates_and_stores_a_token_when_there_is_none(user_env, credential_store_memory):
    assert token_source.ensure_web_token(remove_plaintext=True) == token_source.STORE_GENERATED
    generated = credential_store_memory.values[SERVICE]
    assert len(generated) >= 43
    assert token_source.daemon_token() == generated  # el daemon lo encuentra sin variable


def test_a_token_already_stored_is_kept(user_env, credential_store_memory):
    credential_store_memory.values[SERVICE] = FAKE_SECRET

    assert token_source.ensure_web_token(remove_plaintext=True) == token_source.STORE_PRESENT
    assert credential_store_memory.values[SERVICE] == FAKE_SECRET


def test_a_token_only_in_the_environment_is_copied(user_env, credential_store_memory, monkeypatch):
    monkeypatch.setattr(config, "WEB_TOKEN", FAKE_SECRET)

    assert token_source.ensure_web_token(remove_plaintext=True) == token_source.STORE_COPIED
    assert credential_store_memory.values[SERVICE] == FAKE_SECRET


def test_a_token_in_the_registry_is_migrated(user_env, credential_store_memory):
    user_env["values"][TOKEN] = FAKE_SECRET

    assert token_source.ensure_web_token(remove_plaintext=False) == token_source.STORE_COPIED
    assert credential_store_memory.values[SERVICE] == FAKE_SECRET
    assert TOKEN in user_env["values"]


def test_no_store_means_no_generated_token(monkeypatch):
    monkeypatch.setattr(credential_store, "backend", lambda: None)
    monkeypatch.setattr(config, "WEB_TOKEN", "")
    # Linux keeps it in a file instead (`test_port_token.py`).
    monkeypatch.setattr(token_source, "_falls_back_to_file", lambda: False)

    assert token_source.ensure_web_token(remove_plaintext=True) == token_source.STORE_UNAVAILABLE


def test_credential_store_is_a_leaf_without_package_imports():
    """`keychain` la carga en diferido: si ella importara el paquete, volvería el ciclo."""
    import importlib.util
    import re

    source = importlib.util.find_spec("local_delegate.credential_store").origin
    with open(source, encoding="utf-8") as handle:
        text = handle.read()
    assert not re.search(
        r"^\s*from \.|^\s*import local_delegate|^\s*from local_delegate|import_module",
        text,
        re.MULTILINE,
    )


# --- `install --web-token-env` y `doctor` ------------------------------------------------------
def _claude_home(tmp_path, *, header: bool):
    import json

    from local_delegate import install

    home = tmp_path / "home"
    home.mkdir()
    entry: dict = {"type": "http", "url": "http://127.0.0.1:9393/mcp"}
    if header:
        entry["headers"] = {"Authorization": f"Bearer ${{{install.WEB_TOKEN_VAR}}}"}
    (home / ".claude.json").write_text(
        json.dumps({"mcpServers": {install.SERVER_NAME: entry}}), encoding="utf-8"
    )
    return home


def test_install_action_keeps_the_variable_a_client_header_reads(
    tmp_path, user_env, credential_store_memory
):
    from local_delegate import install

    user_env["values"][TOKEN] = FAKE_SECRET
    home = _claude_home(tmp_path, header=True)

    message = install._credential_action(types.SimpleNamespace(home=home)).run()

    assert credential_store_memory.values[SERVICE] == FAKE_SECRET
    assert user_env["values"][TOKEN] == FAKE_SECRET  # Claude Code la expande en su cabecera
    assert "Claude Code" in message
    assert FAKE_SECRET not in message


def test_install_action_migrates_when_no_client_reads_the_variable(
    tmp_path, user_env, credential_store_memory
):
    from local_delegate import install

    user_env["values"][TOKEN] = FAKE_SECRET
    home = _claude_home(tmp_path, header=False)

    message = install._credential_action(types.SimpleNamespace(home=home)).run()

    assert user_env["deleted"] == [TOKEN]
    assert credential_store_memory.values[SERVICE] == FAKE_SECRET
    assert FAKE_SECRET not in message


def test_install_action_fails_loudly_when_the_store_cannot_write(
    tmp_path, user_env, credential_store_memory, monkeypatch
):
    from local_delegate import install

    def refuse(_service, _value):
        raise credential_store.CredentialStoreError("simulated")

    monkeypatch.setattr(credential_store_memory, "write", refuse)
    action = install._credential_action(
        types.SimpleNamespace(home=_claude_home(tmp_path, header=False))
    )

    assert install.apply([action], dry_run=False, out=lambda _line: None) == 1


def test_install_cli_generates_the_token_only_for_the_real_home(
    tmp_path, monkeypatch, credential_store_memory
):
    from local_delegate import cli, install

    home = _claude_home(tmp_path, header=False)
    argv = ["install", "--home", str(home), "--clients", "claude", "--no-hooks", "--no-skill"]
    argv += ["--no-memory", "--mcp-mode", "http", "--web-token-env"]
    monkeypatch.setattr(config, "WEB_TOKEN", "")
    monkeypatch.setattr(install.shutil, "which", lambda _name: None)  # sin `claude` real

    assert cli.run(argv) == 0
    assert credential_store_memory.values == {}  # HOME simulado: el almacén ni se toca

    monkeypatch.setattr(install, "_touches_credentials", lambda _home: True)
    assert cli.run(argv) == 0
    assert len(credential_store_memory.values[SERVICE]) >= 43


def _doctor_ctx(tmp_path, plaintext):
    from local_delegate import checks

    return checks.Context(
        home=_claude_home(tmp_path, header=True),
        daemon_needs_token=lambda _host, _port: True,
        plaintext_web_token=lambda: plaintext,
    )


def test_doctor_warns_about_a_plain_text_token(tmp_path, monkeypatch):
    from local_delegate import checks

    monkeypatch.setenv(TOKEN, "fake")
    result = checks._probe_mcp_daemon_auth(_doctor_ctx(tmp_path, "not_stored"))

    assert result.status == checks.WARN
    assert "HKCU" in result.detail and "Claude Code" in result.detail
    assert "install --web-token-env" in result.fix_hint


def test_doctor_without_a_plain_text_token_says_what_it_said(tmp_path, monkeypatch):
    from local_delegate import checks

    monkeypatch.setenv(TOKEN, "fake")
    result = checks._probe_mcp_daemon_auth(_doctor_ctx(tmp_path, None))

    assert result.status == checks.OK
    assert "HKCU" not in result.detail


def test_doctor_default_reads_the_registry_and_the_store(user_env, credential_store_memory):
    from local_delegate import checks

    assert checks._default_plaintext_web_token() is None
    user_env["values"][TOKEN] = FAKE_SECRET
    assert checks._default_plaintext_web_token() == "not_stored"
    credential_store_memory.values[SERVICE] = FAKE_SECRET
    assert checks._default_plaintext_web_token() == "stored"
