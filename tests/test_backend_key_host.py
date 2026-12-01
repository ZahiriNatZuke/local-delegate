"""La clave del backend queda atada a su host (T91, H1, REQ-029, REQ-031).

Antes una sola entrada del almacén (`local-delegate-remote`) servía para cualquier backend: tras
`setup --join` a un servidor propio, `install --provider openrouter` reutilizaba esa clave y
`auth_headers` la mandaba a OpenRouter. Aquí se comprueba que la clave de un host nunca sale hacia
otro: con el almacén en memoria (conftest), HOME simulado y dos servidores en loopback que solo se
distinguen por el puerto (otro origen).
"""

from __future__ import annotations

import http.server
import re
import threading
import urllib.request
from pathlib import Path

import pytest
from conftest import make_home

from local_delegate import cli, config, install, keychain, providers, setup, token_source

JOIN_KEY = "join-server-key-not-real"
PROVIDER_KEY = "provider-key-not-real"
JOIN_URL = "https://gpu.example.net/v1"
OPENROUTER_URL = "https://openrouter.ai/api/v1"
BASE = ["--no-client-cli", "--clients", "claude", "--no-hooks", "--no-skill", "--no-memory"]


@pytest.fixture(autouse=True)
def _clean(monkeypatch):
    monkeypatch.setattr(config, "API_KEY", "")
    monkeypatch.delenv("LOCAL_DELEGATE_API_KEY", raising=False)
    # The in-memory store of the conftest on every system: on macOS the Keychain path would ask
    # the real `security`, which the conftest makes unreachable.
    monkeypatch.setattr(keychain, "is_macos", lambda: False)
    monkeypatch.setattr(token_source, "is_macos", lambda: False)
    keychain._CACHE.clear()
    keychain._WARNED.clear()
    yield
    keychain._CACHE.clear()


def _use(monkeypatch, base_url: str) -> None:
    monkeypatch.setattr(config, "BASE_URL", base_url)
    keychain._CACHE.clear()


# --- el origen ------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        ("https://OpenRouter.ai/api/v1", "https://openrouter.ai:443"),
        ("https://openrouter.ai:443/x", "https://openrouter.ai:443"),
        ("http://127.0.0.1:9292/v1", "http://127.0.0.1:9292"),
        ("http://localhost/v1", "http://localhost:80"),
        ("http://[::1]:8080/v1", "http://[::1]:8080"),
        ("ftp://host/x", None),
        ("", None),
        ("https://host:notaport/", None),
    ],
)
def test_origin_is_scheme_host_and_port(url, expected):
    assert keychain.origin(url) == expected


def test_http_and_https_of_the_same_host_are_different_origins():
    assert keychain.api_key_service("http://gpu.example.net/v1") != keychain.api_key_service(
        "https://gpu.example.net/v1"
    )


# --- auth_headers -----------------------------------------------------------------------------------


def test_the_key_of_one_host_never_goes_to_another(monkeypatch, credential_store_memory):
    credential_store_memory.values[keychain.api_key_service(JOIN_URL)] = JOIN_KEY

    _use(monkeypatch, JOIN_URL)
    assert config.auth_headers() == {"Authorization": f"Bearer {JOIN_KEY}"}

    _use(monkeypatch, OPENROUTER_URL)
    assert config.auth_headers() == {}
    assert token_source.api_key() == ""


def test_old_key_without_host_is_adopted_for_the_configured_host_once(
    monkeypatch, credential_store_memory, capsys
):
    credential_store_memory.values[keychain.API_KEY_SERVICE] = JOIN_KEY

    _use(monkeypatch, JOIN_URL)
    assert config.auth_headers() == {"Authorization": f"Bearer {JOIN_KEY}"}
    # Atada: la entrada vieja se queda donde la wiki de la Mac la lee, con su origen al lado.
    assert credential_store_memory.values == {
        keychain.API_KEY_SERVICE: JOIN_KEY,
        keychain.API_KEY_HOST_SERVICE: "https://gpu.example.net:443",
    }
    assert re.search(r"(?<![\w.])gpu\.example\.net(?![\w.])", capsys.readouterr().err)

    # Otro host ya no la adopta: no hay nada para él.
    _use(monkeypatch, OPENROUTER_URL)
    assert config.auth_headers() == {}


def test_rotating_the_old_entry_by_hand_keeps_working_for_its_host(
    monkeypatch, credential_store_memory
):
    """The Mac wiki rotates the key with `security add-generic-password -U -s local-delegate-remote`."""
    credential_store_memory.values[keychain.API_KEY_SERVICE] = JOIN_KEY
    _use(monkeypatch, JOIN_URL)
    assert config.auth_headers() == {"Authorization": f"Bearer {JOIN_KEY}"}

    credential_store_memory.values[keychain.API_KEY_SERVICE] = "rotated-key-not-real"
    _use(monkeypatch, JOIN_URL)

    assert config.auth_headers() == {"Authorization": "Bearer rotated-key-not-real"}


def test_install_provider_keeps_an_old_entry_bound_to_another_host(
    home, monkeypatch, credential_store_memory
):
    credential_store_memory.values[keychain.API_KEY_SERVICE] = JOIN_KEY
    credential_store_memory.values[keychain.API_KEY_HOST_SERVICE] = keychain.origin(JOIN_URL)
    sent: list = []

    assert _provider_install(home, monkeypatch, PROVIDER_KEY, sent) == 0

    assert credential_store_memory.values[keychain.API_KEY_SERVICE] == JOIN_KEY
    assert keychain.UNBOUND_API_KEY_SERVICE not in credential_store_memory.values
    assert sent == [(OPENROUTER_URL, PROVIDER_KEY)]


def test_retired_key_is_not_sent_and_a_warning_says_why(
    monkeypatch, credential_store_memory, capsys
):
    credential_store_memory.values[keychain.UNBOUND_API_KEY_SERVICE] = JOIN_KEY

    _use(monkeypatch, OPENROUTER_URL)

    assert config.auth_headers() == {}
    err = capsys.readouterr().err
    assert "otro backend" in err and JOIN_KEY not in err


def test_environment_key_still_wins(monkeypatch, credential_store_memory):
    credential_store_memory.values[keychain.api_key_service(OPENROUTER_URL)] = PROVIDER_KEY
    monkeypatch.setattr(config, "API_KEY", "from-the-entry-env")
    _use(monkeypatch, OPENROUTER_URL)

    assert config.auth_headers() == {"Authorization": "Bearer from-the-entry-env"}


# --- dos servidores en loopback: el cambio de backend de punta a punta -------------------------------


class _Recorder(http.server.BaseHTTPRequestHandler):
    seen: list[str | None]

    def do_GET(self):
        self.seen.append(self.headers.get("Authorization"))
        self.send_response(200)
        self.send_header("Content-Length", "2")
        self.end_headers()
        self.wfile.write(b"{}")

    def log_message(self, *_args):
        pass


def _server():
    seen: list[str | None] = []
    handler = type("Handler", (_Recorder,), {"seen": seen})
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, seen, f"http://127.0.0.1:{server.server_address[1]}/v1"


def _get(base_url: str) -> None:
    request = urllib.request.Request(f"{base_url}/models", headers=config.auth_headers())
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(request, timeout=5) as response:
        response.read()


def test_switching_backend_never_sends_the_old_key_to_the_new_server(
    monkeypatch, credential_store_memory
):
    first, first_seen, first_url = _server()
    second, second_seen, second_url = _server()
    try:
        # El primero tenía la entrada vieja sin host: se adopta para él.
        credential_store_memory.values[keychain.API_KEY_SERVICE] = JOIN_KEY
        _use(monkeypatch, first_url)
        _get(first_url)
        _use(monkeypatch, second_url)
        _get(second_url)
        # El segundo con su propia clave.
        credential_store_memory.values[keychain.api_key_service(second_url)] = PROVIDER_KEY
        _use(monkeypatch, second_url)
        _get(second_url)
    finally:
        first.shutdown()
        second.shutdown()
        first.server_close()
        second.server_close()

    assert first_seen == [f"Bearer {JOIN_KEY}"]
    assert second_seen == [None, f"Bearer {PROVIDER_KEY}"]


# --- install --provider y setup --join ----------------------------------------------------------------


@pytest.fixture
def home(tmp_path, monkeypatch) -> Path:
    # La clave solo se guarda con el HOME real; aquí se finge real sobre un HOME de `tmp_path`, con
    # el almacén en memoria y sin `claude` (`--no-client-cli`).
    monkeypatch.setattr(install, "is_simulated_home", lambda _home: False)
    return make_home(tmp_path, codex=False, opencode=False, complete=False)


def _provider_install(home, monkeypatch, typed: str, sent: list) -> int:
    monkeypatch.setattr(cli, "_has_terminal", lambda: True)
    monkeypatch.setattr(cli.getpass, "getpass", lambda *_: typed)
    monkeypatch.setattr(
        providers, "catalog_ids", lambda url, key, **_k: sent.append((url, key)) or None
    )
    return cli.run(["install", "--home", str(home), *BASE, "--provider", "openrouter"])


def test_provider_after_join_asks_for_its_own_key(home, monkeypatch, credential_store_memory):
    join_service = keychain.api_key_service(JOIN_URL)
    credential_store_memory.values[join_service] = JOIN_KEY
    sent: list = []

    assert _provider_install(home, monkeypatch, PROVIDER_KEY, sent) == 0

    assert credential_store_memory.values[keychain.api_key_service(OPENROUTER_URL)] == PROVIDER_KEY
    assert credential_store_memory.values[join_service] == JOIN_KEY
    assert sent == [(OPENROUTER_URL, PROVIDER_KEY)]


def test_provider_with_the_old_key_without_host_asks_and_retires_it(
    home, monkeypatch, credential_store_memory, capsys
):
    credential_store_memory.values[keychain.API_KEY_SERVICE] = JOIN_KEY
    sent: list = []

    assert _provider_install(home, monkeypatch, PROVIDER_KEY, sent) == 0

    assert credential_store_memory.values == {
        keychain.api_key_service(OPENROUTER_URL): PROVIDER_KEY,
        keychain.UNBOUND_API_KEY_SERVICE: JOIN_KEY,
    }
    assert all(key != JOIN_KEY for _url, key in sent)
    out = capsys.readouterr().out
    assert "otro backend" in out and JOIN_KEY not in out


def test_provider_key_already_bound_to_its_host_is_reused(
    home, monkeypatch, credential_store_memory
):
    credential_store_memory.values[keychain.api_key_service(OPENROUTER_URL)] = PROVIDER_KEY
    monkeypatch.setattr(cli.getpass, "getpass", lambda *_: pytest.fail("ya estaba para su host"))
    sent: list = []
    monkeypatch.setattr(
        providers, "catalog_ids", lambda url, key, **_k: sent.append((url, key)) or None
    )

    assert cli.run(["install", "--home", str(home), *BASE, "--provider", "openrouter"]) == 0
    assert sent == [(OPENROUTER_URL, PROVIDER_KEY)]


class _Store:
    def __init__(self, data):
        self.data = data

    def read(self, service):
        return self.data.get(service)

    def write(self, service, value):
        self.data[service] = value

    def delete(self, service):
        return self.data.pop(service, None) is not None


def test_join_binds_the_key_to_its_host_and_retires_the_old_one():
    data = {keychain.API_KEY_SERVICE: "older-key-not-real"}
    said: list[str] = []
    opts = setup.JoinOptions(
        url="https://gpu.example.net",
        opener=lambda *_a, **_k: _Ok(),
        runner=lambda _argv: 0,
        ask=lambda _prompt: JOIN_KEY,
        store=_Store(data),
        say=said.append,
    )

    assert setup.run_join(opts) == 0

    assert data == {
        keychain.api_key_service(JOIN_URL): JOIN_KEY,
        keychain.UNBOUND_API_KEY_SERVICE: "older-key-not-real",
    }


class _Ok:
    status = 200

    def __enter__(self):
        return self

    def __exit__(self, *_exc):
        return False


# --- H8: a redirect never carries the key to another origin -------------------------------------


class _Redirector(http.server.BaseHTTPRequestHandler):
    seen: list[str | None]
    target: str = ""

    def do_GET(self):
        self.seen.append(self.headers.get("Authorization"))
        if self.path.endswith("/models") and self.target:
            self.send_response(302)
            self.send_header("Location", self.target)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        body = b'{"data": [{"id": "m"}]}'
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *_args):
        pass


def _redirector(target: str = ""):
    seen: list[str | None] = []
    handler = type("Handler", (_Redirector,), {"seen": seen, "target": target})
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, seen, f"http://127.0.0.1:{server.server_address[1]}"


def _close(*servers):
    for server in servers:
        server.shutdown()
        server.server_close()


def test_catalog_redirect_to_another_origin_does_not_carry_the_key():
    other, other_seen, other_url = _redirector()
    first, first_seen, first_url = _redirector(target=f"{other_url}/v1/catalog")
    try:
        assert providers.catalog_ids(f"{first_url}/v1", PROVIDER_KEY) is None
    finally:
        _close(first, other)
    assert first_seen == [f"Bearer {PROVIDER_KEY}"]
    assert other_seen == []  # refused: not even asked without the key


def test_pair_check_redirect_to_another_origin_is_refused_without_the_key():
    other, other_seen, other_url = _redirector()
    first, _seen, first_url = _redirector(target=f"{other_url}/v1/catalog")
    try:
        with pytest.raises(setup.SetupError):
            setup.pair_check(f"{first_url}/v1", JOIN_KEY)
    finally:
        _close(first, other)
    assert other_seen == []


def test_redirect_within_the_same_origin_keeps_the_key():
    server, seen, url = _redirector()
    server.RequestHandlerClass.target = f"{url}/v1/catalog"
    try:
        assert providers.catalog_ids(f"{url}/v1", PROVIDER_KEY) == {"m"}
    finally:
        _close(server)
    assert seen == [f"Bearer {PROVIDER_KEY}", f"Bearer {PROVIDER_KEY}"]


# --- H9: `--provider custom` with plain http only to this machine --------------------------------


@pytest.mark.parametrize("url", ["http://llm.example.org/v1", "http://10.0.0.5:8080/v1"])
def test_custom_refuses_plain_http_to_another_machine(url):
    with pytest.raises(providers.ProviderError) as info:
        providers.resolve("custom", url)
    assert info.value.key == "install.provider.insecure_url"


@pytest.mark.parametrize("url", ["http://127.0.0.1:9292/v1", "http://localhost:8080/v1"])
def test_custom_accepts_plain_http_to_this_machine(url):
    assert providers.resolve("custom", url).base_url == url
