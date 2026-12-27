"""The core's extension points (REQ-016, REQ-017, REQ-018), with one test per path of REQ-017.

Nothing is installed: the entry points are simulated over the modules of `tests/fixtures/extensions`
(`install_extensions`), and one test writes a real `dist-info` in a temporary folder.
"""

from __future__ import annotations

import ast
import base64
import importlib
import importlib.metadata
import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path
from types import SimpleNamespace

import anyio
import pytest
from fastapi import APIRouter
from fastapi.testclient import TestClient
from filelock import FileLock
from panel_fake import APP_JS, install_fake_panel

from local_delegate import (
    cancellation,
    checks,
    checks_extensions,
    cli,
    clients,
    config,
    daemon,
    extensions,
    server,
)
from local_delegate.web import auth, metrics, turn_api

FIXTURES = Path(__file__).parent / "fixtures" / "extensions"
SRC = Path(extensions.__file__).resolve().parents[1]


def _entry(name: str, module: str) -> importlib.metadata.EntryPoint:
    return importlib.metadata.EntryPoint(name, f"{module}:register", extensions.GROUP)


HEALTHY = _entry("healthy", "healthy_extension")
MISSING = _entry("missing", "missing_import_extension")
RAISING = _entry("raising", "raising_extension")


@pytest.fixture
def install_extensions(monkeypatch):
    """`install(entry, ...)` or `install(name=register)`: those extensions and no others."""
    monkeypatch.syspath_prepend(str(FIXTURES))

    class Inline:
        dist = None

        def __init__(self, name, register):
            self.name, self.value, self._register = name, name, register

        def load(self):
            return self._register

    def install(*entries, **registers):
        found = [*entries, *(Inline(n, r) for n, r in registers.items())]
        monkeypatch.setattr(
            extensions, "_entry_points", lambda: sorted(found, key=lambda e: e.name)
        )
        extensions.reset()
        return extensions.load()

    yield install
    extensions.reset()


@pytest.fixture
def healthy(install_extensions):
    install_extensions(HEALTHY)
    module = importlib.import_module("healthy_extension")
    module.clear()
    return module


# --- T8: discovery, registry and state ----------------------------------------------------------


def test_no_extension_installed_is_empty_and_open(install_extensions):
    loaded = install_extensions()
    assert loaded.extensions == []
    assert not loaded.gate_required and not loaded.watches_calls


def test_healthy_extension_registers_every_hook(install_extensions):
    loaded = install_extensions(HEALTHY)
    assert loaded.extensions == [{"name": "healthy", "version": None, "ok": True, "error": None}]
    registry = loaded.registry
    hooks = [
        *registry.authenticators,
        *registry.call_guards,
        *registry.event_sinks,
        *registry.policy_providers,
        *registry.web_routers,
        *registry.commands,
    ]
    assert len(hooks) == 7 and {h.extension for h in hooks} == {"healthy"}
    assert registry.web_routers[0].kinds == {"admin", "user"}
    assert registry.web_routers[1].kinds == {"admin"}
    assert loaded.gate_required and loaded.watches_calls


@pytest.mark.parametrize(
    ("entry", "error"), [(MISSING, "ModuleNotFoundError"), (RAISING, "RuntimeError")]
)
def test_extension_that_does_not_load_is_kept_as_broken(install_extensions, entry, error):
    loaded = install_extensions(entry, HEALTHY)
    assert loaded.broken == [entry.name]
    state = next(e for e in loaded.extensions if e["name"] == entry.name)
    # Only the type: the message is the extension's own text and this reaches `local_status`.
    assert state["ok"] is False and state["error"] == error
    # The healthy one still counts, and nothing the broken one registered is left.
    assert {h.extension for h in loaded.registry.authenticators} == {"healthy"}


def test_broken_extension_alone_requires_the_gate(install_extensions):
    assert install_extensions(RAISING).gate_required
    assert install_extensions(MISSING).gate_required


def test_extension_that_exits_on_import_is_broken_and_does_not_stop_the_process(
    install_extensions,
):
    def register(_registry):
        raise SystemExit(3)

    assert install_extensions(leaving=register).broken == ["leaving"]


def test_unreadable_entry_points_are_not_no_extensions(install_extensions, monkeypatch):
    def fail():
        raise OSError("broken metadata")

    monkeypatch.setattr(extensions, "_entry_points", fail)
    extensions.reset()
    loaded = extensions.load()
    assert loaded.gate_required and loaded.extensions[0]["error"] == "OSError"


def _lambda(*_args):
    return None


@pytest.mark.parametrize(
    "register",
    [
        lambda r: r.add_authenticator("not callable"),
        lambda r: r.add_web_router(object()),
        lambda r: r.add_web_router(type("R", (), {"routes": []})(), kinds="user"),
        lambda r: r.add_web_router(type("R", (), {"routes": []})(), kinds=("root",)),
        lambda r: r.add_web_router(type("R", (), {"routes": []})(), kinds=()),
        lambda r: r.add_cli("hook", _lambda, _lambda),
        lambda r: r.add_cli("--bad", _lambda, _lambda),
        lambda r: (r.add_cli("twin", _lambda, _lambda), r.add_cli("twin", _lambda, _lambda)),
    ],
)
def test_invalid_registration_breaks_the_extension(install_extensions, register):
    assert install_extensions(wrong=register).broken == ["wrong"]


def test_registry_is_closed_after_register(install_extensions):
    kept = []
    install_extensions(late=kept.append)
    with pytest.raises(RuntimeError):
        kept[0].add_authenticator(_lambda)
    with pytest.raises(RuntimeError):
        extensions.load().registry.add_call_guard(_lambda)


def test_identity_and_decision_refuse_unknown_values():
    with pytest.raises(ValueError):
        extensions.Identity("ana", "root")
    with pytest.raises(ValueError):
        extensions.PolicyDecision("maybe", "enforce")
    with pytest.raises(ValueError):
        extensions.PolicyDecision("block", "loose")


def test_installed_distribution_is_found_with_its_version(tmp_path, monkeypatch):
    """Through the real metadata, not the simulated entry points."""
    info = tmp_path / "ld_sample-1.2.3.dist-info"
    info.mkdir()
    (info / "METADATA").write_text(
        "Metadata-Version: 2.1\nName: ld-sample\nVersion: 1.2.3\n", encoding="utf-8"
    )
    (info / "entry_points.txt").write_text(
        f"[{extensions.GROUP}]\nsample = ld_sample:register\n", encoding="utf-8"
    )
    (tmp_path / "ld_sample.py").write_text("def register(registry): pass\n", encoding="utf-8")
    monkeypatch.syspath_prepend(str(tmp_path))
    extensions.reset()
    try:
        state = next(e for e in extensions.load().extensions if e["name"] == "sample")
        assert state == {"name": "sample", "version": "1.2.3", "ok": True, "error": None}
    finally:
        extensions.reset()


def test_importing_and_loading_does_not_pull_the_server():
    code = (
        "import sys; from local_delegate import extensions; extensions.load();"
        "extensions.policy_files('x.txt');"
        "print([m for m in ('fastapi', 'starlette', 'mcp', 'uvicorn', 'httpx2',"
        " 'local_delegate.server', 'local_delegate.config') if m in sys.modules])"
    )
    out = subprocess.run(
        [sys.executable, "-c", code],
        capture_output=True,
        text=True,
        timeout=60,
        check=True,
        env={**os.environ, "PYTHONPATH": str(SRC)},
    )
    assert out.stdout.strip() == "[]"


# --- T8: policy files ---------------------------------------------------------------------------


def _policy(folder: Path) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    file = folder / extensions.POLICY_FILENAME
    file.write_text("", encoding="utf-8")
    return file


def _inside(files: list[Path], root: Path) -> list[Path]:
    return [f for f in files if f.is_relative_to(root)]


def test_policy_files_of_every_ancestor_nearest_first(tmp_path):
    top, low = _policy(tmp_path / "repo"), _policy(tmp_path / "repo" / "a" / "b")
    _policy(tmp_path / "other")
    target = tmp_path / "repo" / "a" / "b" / "c" / "missing.txt"
    assert _inside(extensions.policy_files(target), tmp_path) == [low, top]
    dotted = tmp_path / "other" / ".." / "repo" / "x.txt"
    assert _inside(extensions.policy_files(dotted), tmp_path) == [top]


def test_policy_files_by_the_written_path_and_the_real_one(tmp_path):
    written, real = _policy(tmp_path / "repo"), _policy(tmp_path / "vault")
    try:
        (tmp_path / "repo" / "link").symlink_to(tmp_path / "vault", target_is_directory=True)
    except OSError:
        pytest.skip("symlinks need a privilege here")
    found = _inside(extensions.policy_files(tmp_path / "repo" / "link" / "x.txt"), tmp_path)
    # Through the link the vault's file shows up twice (as written and as real): both are kept.
    assert written in found and real in found


def test_policy_file_that_cannot_be_looked_at_counts_as_present(tmp_path, monkeypatch):
    folder = tmp_path / "repo"
    folder.mkdir()
    hidden = folder / extensions.POLICY_FILENAME
    original = os.lstat

    def lstat(path, *args, **kwargs):
        if os.fspath(path) == str(hidden):
            raise PermissionError(13, "denied")
        return original(path, *args, **kwargs)

    monkeypatch.setattr(extensions.os, "lstat", lstat)
    assert hidden in extensions.policy_files(folder / "x.txt")


def test_policy_files_refuses_a_null_character():
    with pytest.raises(ValueError):
        extensions.policy_files("a\0b")


def test_policy_file_beyond_the_windows_path_limit_is_seen(tmp_path):
    folder = tmp_path
    while len(str(folder)) < 270:
        folder = folder / ("d" * 40)
    system = extensions._system_path(str(folder))
    os.makedirs(system)
    file = folder / extensions.POLICY_FILENAME
    with open(extensions._system_path(str(file)), "w", encoding="utf-8"):
        pass
    assert file in extensions.policy_files(folder / "x.txt")


# --- T9: the port -------------------------------------------------------------------------------

LOCAL = "http://127.0.0.1:19393"
PORT_TOKEN = "the-port-token-0123456789"


def _bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _stdio_app(monkeypatch):
    """The app `metrics.run_in_thread` hands to uvicorn: the second mount."""
    served: dict[str, object] = {}

    class Config:
        def __init__(self, app, **_kwargs):
            served["app"] = app

    class Server:
        def __init__(self, _config):
            pass

        def run(self):
            return None

    with monkeypatch.context() as patch:
        patch.setattr(metrics.uvicorn, "Config", Config)
        patch.setattr(metrics.uvicorn, "Server", Server)
        thread = metrics.run_in_thread(host="127.0.0.1", port=1)
        assert thread is not None
        thread.join(timeout=5)
    return served["app"]


@pytest.fixture(params=["daemon", "stdio"])
def serve(request, monkeypatch):
    """`serve(token="")`: a client of each of the two mounts, built with the extensions in force."""
    monkeypatch.setattr(config, "WEB_ALLOWED_HOSTS", [])
    clients_open = []

    def build(token: str = "") -> TestClient:
        monkeypatch.setattr(config, "WEB_TOKEN", token)
        if request.param == "daemon":
            app = daemon.build_app("127.0.0.1", 19393)
        else:
            app = _stdio_app(monkeypatch)
        client = TestClient(app, base_url=LOCAL)
        client.__enter__()
        clients_open.append(client)
        return client

    yield build
    for client in clients_open:
        client.__exit__(None, None, None)
    turn_api.disable()


CORE_PATHS = ("/", "/api/status", "/api/stats", "/api/events")


def test_without_extensions_only_the_port_token_is_asked(install_extensions, serve):
    install_extensions()
    client = serve()
    client.headers.update(config.web_auth_headers())
    assert client.get("/api/status").status_code == 200


@pytest.mark.parametrize("entry", [MISSING, RAISING], ids=lambda e: e.name)
def test_a_broken_extension_and_no_port_token_is_401(install_extensions, serve, entry):
    """REQ-017 (a): in both mounts, and the answer names the extension, not its error."""
    install_extensions(entry)
    client = serve()
    for path in CORE_PATHS:
        for headers in ({}, _bearer("anything"), {"Authorization": "Basic Og=="}):
            response = client.get(path, headers=headers)
            assert response.status_code == 401, (path, headers)
            assert entry.name in response.text and "went wrong" not in response.text


def test_a_broken_extension_still_lets_the_port_token_in(install_extensions, serve):
    install_extensions(RAISING)
    client = serve(PORT_TOKEN)
    assert client.get("/api/status").status_code == 401
    assert client.get("/api/status", headers=_bearer(PORT_TOKEN)).status_code == 200


@pytest.mark.usefixtures("healthy")
def test_an_authenticator_and_no_port_token_asks_for_a_credential(serve):
    """REQ-017 (a), the other half. A cookie signed with the empty key opens nothing."""
    client = serve()
    for path in CORE_PATHS:
        assert client.get(path).status_code == 401
        assert client.get(path, headers=_bearer("unknown")).status_code == 401
        empty = {"Authorization": "Basic " + base64.b64encode(b"x:").decode()}
        assert client.get(path, headers=empty).status_code == 401
        forged = {"Cookie": f"{auth.COOKIE}={auth.create_session('', 3600)}"}
        assert client.get(path, headers=forged).status_code == 401
    assert client.get("/api/status", headers=_bearer("boss-token")).status_code == 200


def test_an_authenticator_that_raises_is_401_and_names_the_extension(install_extensions, serve):
    """REQ-017 (b): also when another authenticator would have accepted the token."""

    def explode(token):
        raise RuntimeError(f"secret {token}")

    def accept(_token):
        return extensions.Identity("ana", "admin")

    loaded = install_extensions(
        aa_faulty=lambda r: r.add_authenticator(explode),
        zz_kind=lambda r: r.add_authenticator(accept),
    )
    client = serve(PORT_TOKEN)
    response = client.get("/api/status", headers=_bearer("ana-token"))
    assert response.status_code == 401
    assert "aa_faulty" in response.text and "secret" not in response.text
    assert loaded.failure_rows()[0]["extension"] == "aa_faulty"
    # The port token is looked at first: a faulty extension does not lock the administrator out.
    assert client.get("/api/status", headers=_bearer(PORT_TOKEN)).status_code == 200


@pytest.mark.parametrize("answer", ["ana", True, extensions.Identity("", "admin")])
def test_an_authenticator_that_answers_nonsense_is_401(install_extensions, serve, answer):
    install_extensions(odd=lambda r: r.add_authenticator(lambda _token: answer))
    assert serve().get("/api/status", headers=_bearer("x")).status_code == 401


@pytest.mark.usefixtures("healthy")
def test_the_cookie_is_only_for_the_port_token(serve):
    """REQ-017 (d): an extension's token gets none, not even an administrator's, nor over Basic."""
    client = serve(PORT_TOKEN)
    for token in ("ana-token", "robot-token", "boss-token"):
        basic = {"Authorization": "Basic " + base64.b64encode(f"x:{token}".encode()).decode()}
        refused = client.get("/api/status", headers=basic)
        assert refused.status_code == 401 and "set-cookie" not in refused.headers
        assert "set-cookie" not in client.get("/api/status", headers=_bearer(token)).headers
    basic = {"Authorization": "Basic " + base64.b64encode(f"x:{PORT_TOKEN}".encode()).decode()}
    assert auth.COOKIE in client.get("/api/status", headers=basic).headers["set-cookie"]


@pytest.mark.usefixtures("healthy")
def test_each_kind_only_reaches_the_routes_that_admit_it(serve):
    """REQ-017 (e). `/api/status` is registered by the extension too: the core keeps it."""
    client = serve(PORT_TOKEN)
    ana, robot, boss = (_bearer(f"{n}-token") for n in ("ana", "robot", "boss"))
    closed = [*CORE_PATHS, "/mcp", "/daemon/status", "/team/admin", "/nowhere", "/team/../mcp"]
    for headers in (ana, robot):
        for path in closed:
            assert client.get(path, headers=headers).status_code == 403, path
        assert client.post("/mcp", headers=headers, json={}).status_code == 403
        assert client.post("/api/hook/classify", headers=headers, json={}).status_code == 403
    assert client.get("/team/whoami", headers=ana).json() == {"user": "ana"}
    assert client.get("/team/whoami", headers=robot).status_code == 403
    assert client.get("/team/whoami", headers=boss).json() == {"user": "boss"}
    assert client.get("/team/admin", headers=boss).json() == {"admin": True}
    assert client.get("/team/admin", headers=_bearer(PORT_TOKEN)).json() == {"admin": True}
    assert "shadowed" not in client.get("/api/status", headers=boss).json()
    assert client.get("/team/whoami").status_code == 401


def test_the_kinds_are_refused_with_no_routes_registered(install_extensions, serve):
    install_extensions(
        only=lambda r: r.add_authenticator(lambda _t: extensions.Identity("ana", "user"))
    )
    client = serve()
    assert client.get("/api/status", headers=_bearer("x")).status_code == 403
    assert client.post("/mcp", headers=_bearer("x"), json={}).status_code == 403


@pytest.mark.usefixtures("healthy")
def test_an_extension_administrator_passes_the_routes_with_their_own_check(serve):
    """`_require_web_token` looks at the port token by itself: the gate's word is enough."""
    client = serve(PORT_TOKEN)
    path = "/api/llamaswap/status"
    assert client.get(path, headers=_bearer("boss-token")).status_code == 200
    assert client.get(path, headers=_bearer("ana-token")).status_code == 403


def test_the_panel_app_without_its_gate_is_closed_too(install_extensions, monkeypatch):
    monkeypatch.setattr(config, "WEB_TOKEN", "")
    install_extensions(RAISING)
    with TestClient(metrics.app, base_url=LOCAL) as client:
        assert client.get("/api/llamaswap/status").status_code == 401


def test_a_router_that_cannot_be_mounted_breaks_its_extension(install_extensions, serve):
    class Router:
        routes = ()

    loaded = install_extensions(odd=lambda r: r.add_web_router(Router()))
    assert not loaded.gate_required
    assert serve().get("/api/status").status_code == 401
    assert loaded.broken == ["odd"]


class _UnmountableRouter:
    routes = ()


@pytest.mark.parametrize(("host", "starts"), [("0.0.0.0", False), ("127.0.0.1", True)])
def test_serve_refuses_after_an_extension_breaks_while_mounting(
    install_extensions, monkeypatch, tmp_path, host, starts
):
    """The extension loads well; only building the app finds it broken."""
    ran = []

    class Server:
        started = True

        def __init__(self, _config):
            pass

        def run(self):
            ran.append(True)

    monkeypatch.setattr(config, "LOG_DIR", tmp_path)
    monkeypatch.setattr(config, "AUTOSTART", False)
    monkeypatch.setattr(config, "WEB_TOKEN", "")
    # On loopback there is always one; beyond it, nobody makes it.
    monkeypatch.setattr(daemon.token_source, "daemon_token", lambda: "made" if starts else "")
    monkeypatch.setattr(daemon, "_port_available", lambda _host, _port: True)
    monkeypatch.setattr(daemon.uvicorn, "Server", Server)
    install_extensions(odd=lambda r: r.add_web_router(_UnmountableRouter()))
    try:
        assert daemon.serve(host, 19393) == (0 if starts else config.EXIT_CONFIG)
    finally:
        turn_api.disable()
    assert bool(ran) is starts
    assert not (tmp_path / "daemon.json").exists()
    with FileLock(str(tmp_path / "daemon.lock")).acquire(timeout=0):
        pass


@pytest.mark.parametrize(("token", "starts"), [("", False), (PORT_TOKEN, True)])
def test_the_embedded_web_refuses_an_open_port_too(install_extensions, monkeypatch, token, starts):
    ran = []

    class Server:
        def __init__(self, _config):
            pass

        def run(self):
            ran.append(True)

    monkeypatch.setattr(config, "WEB_TOKEN", token)
    monkeypatch.setattr(metrics.token_source, "daemon_token", lambda: token)
    monkeypatch.setattr(metrics.uvicorn, "Server", Server)
    install_extensions(odd=lambda r: r.add_web_router(_UnmountableRouter()))
    thread = metrics.run_in_thread(host="0.0.0.0", port=1)
    assert (thread is not None) is starts
    if thread is not None:
        thread.join(timeout=5)
    assert bool(ran) is starts


def test_routes_without_a_gate_are_served_as_the_open_port_is(install_extensions, serve):
    def register(registry):
        router = APIRouter()
        router.add_api_route("/extra", lambda: {"extra": True})
        registry.add_web_router(router)

    install_extensions(routes=register)
    client = serve()
    client.headers.update(config.web_auth_headers())
    assert client.get("/extra").json() == {"extra": True}
    assert client.get("/api/status").status_code == 200


def test_a_websocket_does_not_go_through_the_gate():
    reached, sent = [], []

    async def app(scope, _receive, _send):
        reached.append(scope["type"])

    async def send(message):
        sent.append(message["type"])

    loaded = extensions.Loaded(extensions.Registry(), [{"name": "x", "ok": False}])
    gate = auth.PortToken(app, "", loaded=loaded)
    anyio.run(gate, {"type": "websocket"}, None, send)
    anyio.run(gate, {"type": "lifespan"}, None, send)
    assert reached == ["lifespan"] and sent == ["websocket.close"]


def _acquire(client, headers):
    body = {"op": "1:1", "host": "laptop", "tool": "local_summarize", "model": "m"}
    return client.post(auth.TURN_ACQUIRE_PATH, headers=headers, json=body)


@pytest.fixture
def turn_client(monkeypatch):
    monkeypatch.setattr(config, "WEB_ALLOWED_HOSTS", [])
    monkeypatch.setattr(config, "WEB_TOKEN", "")
    monkeypatch.setattr(config, "API_KEY", "")
    monkeypatch.setattr(config, "TURN_SERVER", True)
    monkeypatch.setattr(turn_api.token_source, "api_key", lambda: "")
    # Only who gets in is judged here; the turn itself has its own tests.
    monkeypatch.setattr(
        turn_api.turn_leases, "table", lambda: SimpleNamespace(acquire=lambda _r: {"ok": True})
    )

    def build():
        return TestClient(daemon.build_app("127.0.0.1", 19393), base_url=LOCAL)

    yield build
    turn_api.disable()


@pytest.mark.usefixtures("healthy")
def test_the_turn_admits_every_kind(turn_client):
    """REQ-017 (e): the turn of the backend is the one core route of `user` and `machine`."""
    with turn_client() as client:
        for name in ("ana", "robot", "boss"):
            assert _acquire(client, _bearer(f"{name}-token")).status_code == 200, name
        assert _acquire(client, _bearer("unknown")).status_code == 401
        assert _acquire(client, {}).status_code == 401


def test_the_turn_fails_closed_too(install_extensions, turn_client):
    install_extensions(RAISING)
    with turn_client() as client:
        assert _acquire(client, _bearer("x")).status_code == 401

    def explode(_token):
        raise OSError("no database")

    install_extensions(faulty=lambda r: r.add_authenticator(explode))
    with turn_client() as client:
        response = _acquire(client, _bearer("x"))
        assert response.status_code == 401 and response.json()["extension"] == "faulty"


# --- T9: the tools ------------------------------------------------------------------------------


def _tools() -> dict[str, object]:
    return {t.name: t for t in server.mcp._tool_manager.list_tools()}


def _chain(fn):
    while fn is not None:
        yield fn
        fn = getattr(fn, "__wrapped__", None)


def _rows(tmp_path: Path) -> list[dict]:
    logs = sorted(tmp_path.glob("usage*.jsonl"))
    return [json.loads(n) for log in logs for n in log.read_text(encoding="utf-8").splitlines()]


def _log_row(**fields) -> None:
    server._log_event(
        **{
            "tool": "local_summarize",
            "model": "m",
            "source": "inline",
            "chars_in": 1,
            "chars_out": 1,
            "latency_ms": 1,
            "ok": True,
            **fields,
        }
    )


@pytest.fixture
def fake_tool(monkeypatch):
    """`fake_tool(body)`: `local_summarize` with the wrappers of the import around `body`."""

    def install(body, name="local_summarize"):
        tool = _tools()[name]
        fn = server._with_event_sinks(name, body)
        fn = server._with_call_guards(name, server._with_coalescing(name, fn))
        monkeypatch.setattr(tool, "fn", fn)
        return tool.fn

    return install


def test_every_registered_tool_is_behind_guards_and_sinks():
    """Counted from the source, not from a list: each `@mcp.tool` of the server is wrapped once by
    the guards and once by the sinks, with the coalescing between them."""
    tree = ast.parse(Path(server.__file__).read_text(encoding="utf-8"))
    declared = {
        node.name
        for node in ast.walk(tree)
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef)
        and any(ast.unparse(d).startswith("mcp.tool") for d in node.decorator_list)
    }
    tools = _tools()
    assert declared == set(tools) and len(declared) >= 12
    for name, tool in tools.items():
        marks = [
            mark
            for fn in _chain(tool.fn)
            for mark in ("__call_guards__", "__coalesced__", "__event_sinks__")
            if mark in vars(fn)
        ]
        shared = name not in server.coalesce.EXCLUDED_TOOLS
        assert marks == ["__call_guards__", *["__coalesced__"] * shared, "__event_sinks__"], name


@pytest.mark.parametrize("error", [extensions.Denied("not today"), RuntimeError("secret detail")])
def test_a_guard_that_raises_stops_every_tool(install_extensions, monkeypatch, tmp_path, error):
    """REQ-017 (c): with no arguments at all, so a tool that ran would fail in another way."""
    asked = []

    def guard(intent):
        asked.append(intent)
        raise error

    install_extensions(strict=lambda r: r.add_call_guard(guard))
    for name, tool in _tools().items():
        with pytest.raises(server.CallRefused) as refused:
            tool.fn()
        text = str(refused.value)
        assert "strict" in text and "secret detail" not in text, name
        assert ("not today" in text) is isinstance(error, extensions.Denied)
    assert {i["tool"] for i in asked} == set(_tools())
    assert set(asked[0]) == {"tool", "path", "user", "backend", "policy"}
    assert _rows(tmp_path) == []


def test_a_job_runs_its_tool_behind_the_guards(install_extensions, tmp_path):
    source = tmp_path / "a.txt"
    source.write_text("hello", encoding="utf-8")

    def guard(intent):
        if intent["tool"] != "local_job":
            raise extensions.Denied(f"no {intent['path']}")

    install_extensions(strict=lambda r: r.add_call_guard(guard))
    job = _tools()["local_job"].fn
    arguments = {"path": str(source)}
    started = json.loads(job(action="start", tool="local_summarize", arguments=arguments))
    ended = json.loads(job(action="status", job_id=started["job_id"], wait_s=10))
    assert ended["state"] == "failed" and str(source) in ended["error"]


def test_a_sink_that_denies_withholds_the_answer(install_extensions, fake_tool, tmp_path):
    """REQ-017 (c), second half: the work is done and logged, and its answer does not go out."""

    def sink(event):
        raise extensions.Denied(f"cannot record {event['event']}")

    install_extensions(audit=lambda r: r.add_event_sink(sink))
    run = fake_tool(lambda **_: _log_row() or "the answer")
    with pytest.raises(server.CallRefused, match="cannot record usage") as refused:
        run(text="x")
    assert "audit" in str(refused.value) and "the answer" not in str(refused.value)
    assert len(_rows(tmp_path)) == 1


def test_an_answer_with_no_row_reaches_the_sinks_too(install_extensions, healthy):
    text = _tools()["local_job"].fn(action="nonsense")
    assert text.startswith(server.ERROR_PREFIX)
    assert [(e["event"], e["tool"], e["ok"]) for e in healthy.events] == [
        ("call", "local_job", False)
    ]

    def sink(_event):
        raise extensions.Denied("full")

    install_extensions(audit=lambda r: r.add_event_sink(sink))
    with pytest.raises(server.CallRefused, match="full"):
        _tools()["local_job"].fn(action="nonsense")


def test_a_row_that_cannot_be_written_still_reaches_the_sinks(healthy, fake_tool, monkeypatch):
    def fail(*_args):
        raise OSError("disk full")

    monkeypatch.setattr(server, "_append_log_line", fail)
    assert fake_tool(lambda **_: _log_row() or "ok")(text="x") == "ok"
    assert [e["event"] for e in healthy.events] == ["usage"]


def test_a_sink_that_fails_is_counted_and_breaks_nothing(install_extensions, fake_tool):
    received = []

    def faulty(_event):
        raise ValueError("private text")

    install_extensions(
        aa_faulty=lambda r: r.add_event_sink(faulty),
        fine=lambda r: r.add_event_sink(received.append),
    )
    assert fake_tool(lambda **_: _log_row() or "ok")(text="x") == "ok"
    assert len(received) == 1
    lines = "\n".join(server._describe_extensions())
    assert "aa_faulty" in lines and "ValueError" in lines and "private text" not in lines


def test_a_hook_cannot_change_what_the_next_one_receives(install_extensions, fake_tool):
    seen = []
    install_extensions(
        aa=lambda r: r.add_call_guard(lambda i: i.clear()),
        bb=lambda r: r.add_call_guard(seen.append),
    )
    assert fake_tool(lambda **_: "ok")(text="x", path=None) == "ok"
    assert seen[0]["tool"] == "local_summarize"


def test_local_status_lists_every_extension(install_extensions):
    install_extensions()
    assert server._describe_extensions() == []
    install_extensions(HEALTHY, RAISING)
    text = "\n".join(server._describe_extensions())
    assert "healthy" in text and "raising" in text and "RuntimeError" in text


# --- T9: the user of each row (REQ-018) ---------------------------------------------------------


def _mcp_call(client: TestClient, headers: dict, tool: str, arguments: dict) -> dict:
    """One `tools/call` through the real `/mcp`, with the handshake before it."""
    headers = {**headers, "Accept": "application/json, text/event-stream"}

    def post(message: dict, extra: dict):
        response = client.post(
            "/mcp", headers={**headers, **extra}, json={"jsonrpc": "2.0", **message}
        )
        assert response.status_code < 300, response.text
        return response

    info = {"name": "test", "version": "1"}
    params = {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": info}
    first = post({"id": 1, "method": "initialize", "params": params}, {})
    session = {
        "mcp-session-id": first.headers["mcp-session-id"],
        "mcp-protocol-version": "2025-06-18",
    }
    post({"method": "notifications/initialized"}, session)
    call = {"name": tool, "arguments": arguments}
    answer = post({"id": 2, "method": "tools/call", "params": call}, session).text
    data = [line[5:] for line in answer.splitlines() if line.startswith("data:")]
    return next(m for m in map(json.loads, filter(str.strip, data)) if m.get("id") == 2)


def test_the_row_carries_the_user_of_the_request(healthy, fake_tool, monkeypatch, tmp_path):
    monkeypatch.setattr(config, "WEB_ALLOWED_HOSTS", [])
    monkeypatch.setattr(config, "WEB_TOKEN", PORT_TOKEN)
    fake_tool(lambda **_: _log_row() or "ok")
    with TestClient(daemon.build_app("127.0.0.1", 19393), base_url=LOCAL) as client:
        for token in ("boss-token", PORT_TOKEN):
            answer = _mcp_call(client, _bearer(token), "local_summarize", {"text": "x"})
            assert answer["result"]["content"][0]["text"] == "ok"
    turn_api.disable()
    first, second = _rows(tmp_path)
    assert first["user"] == "boss"
    # The port token is not a person: the row is as it was before.
    assert "user" not in second
    assert [i["user"] for i in healthy.intents] == ["boss", None]


class _Caller(threading.Thread):
    """A tool call of its own user, with a cancellation token as `tools/call` gives it."""

    def __init__(self, fn, user: str) -> None:
        super().__init__(daemon=True)
        self.fn, self.user = fn, user
        self.token = cancellation.Token("local_summarize")
        self.outcome: object = None

    def run(self) -> None:
        cancellation._CURRENT.set(self.token)
        clients._CURRENT_IDENTITY.set(extensions.Identity(self.user, "admin"))
        try:
            self.outcome = self.fn(text="same")
        except Exception as exc:
            self.outcome = exc


def _run_shared(fake_tool, users: tuple[str, ...], leaver: str | None = None) -> dict[str, object]:
    """Identical calls of `users` over one piece of work; `leaver` is cancelled before it ends."""
    release, runs = threading.Event(), []

    def body(**_kwargs):
        runs.append(1)
        assert release.wait(10)
        _log_row()
        return "shared"

    fn = fake_tool(body)
    callers = [_Caller(fn, user) for user in users]

    def waiting() -> int:
        flights = list(server.coalesce.REGISTRY._flights.values())
        return len(flights[0].waiting()) if flights else 0

    def wait_for(count: int) -> None:
        for _ in range(500):
            if waiting() == count:
                return
            time.sleep(0.01)
        raise AssertionError(f"never {count} callers waiting")

    for count, caller in enumerate(callers, 1):
        caller.start()
        wait_for(count)
    if leaver is not None:
        next(c for c in callers if c.user == leaver).token.cancel("aborted")
        wait_for(len(users) - 1)
    release.set()
    for caller in callers:
        caller.join(10)
        assert not caller.is_alive()
    assert runs == [1]
    return {c.user: c.outcome for c in callers}


def test_calls_that_share_work_have_their_own_user_each(healthy, fake_tool, tmp_path):
    """REQ-018: one row per caller, each with its user, and the same for the sinks."""
    outcomes = _run_shared(fake_tool, ("ana", "ben", "eva"))
    assert set(outcomes.values()) == {"shared"}
    rows = _rows(tmp_path)
    assert sorted(r["user"] for r in rows) == ["ana", "ben", "eva"]
    assert [r["user"] for r in rows if not r.get("coalesced")] == ["ana"]
    assert sorted(e["user"] for e in healthy.events) == ["ana", "ben", "eva"]
    assert sorted(i["user"] for i in healthy.intents) == ["ana", "ben", "eva"]


@pytest.mark.usefixtures("healthy")
def test_the_row_of_the_work_is_of_who_still_waits(fake_tool, tmp_path):
    """The one that started it left: its name must not sign what another one received."""
    outcomes = _run_shared(fake_tool, ("ana", "ben"), leaver="ana")
    assert outcomes["ben"] == "shared"
    assert [r["user"] for r in _rows(tmp_path)] == ["ben"]


@pytest.mark.parametrize("refused_user", ["ana", "ben"])
def test_a_sink_withholds_the_shared_answer_from_whom_it_refuses(
    install_extensions, fake_tool, refused_user
):
    """The owner's row is the work's: refused, nobody gets the answer. A joiner's is only its own."""

    def sink(event):
        if event.get("user") == refused_user:
            raise extensions.Denied("no")

    install_extensions(audit=lambda r: r.add_event_sink(sink))
    outcomes = _run_shared(fake_tool, ("ana", "ben"))
    assert isinstance(outcomes[refused_user], server.CallRefused)
    if refused_user == "ben":
        assert outcomes["ana"] == "shared"
    else:
        assert isinstance(outcomes["ben"], server.CallRefused)


def test_a_guard_asks_about_each_caller_of_a_shared_work(install_extensions, fake_tool):
    def guard(intent):
        if intent["user"] == "ben":
            raise extensions.Denied("not ben")

    install_extensions(strict=lambda r: r.add_call_guard(guard))
    assert _run_shared(fake_tool, ("ana",)) == {"ana": "shared"}
    late = _Caller(_tools()["local_summarize"].fn, "ben")
    late.start()
    late.join(10)
    assert isinstance(late.outcome, server.CallRefused)


# --- T9: the CLI and the doctor check -----------------------------------------------------------


@pytest.mark.usefixtures("healthy")
def test_an_extension_adds_a_subcommand():
    assert cli.run(["team-check", "--code", "7"]) == 7


def test_a_subcommand_that_cannot_be_built_does_not_break_the_cli(install_extensions, capsys):
    def explode(_parser):
        raise RuntimeError("bad parser")

    def register(registry):
        registry.add_cli("odd", explode, lambda _args: 0)
        registry.add_cli("doctor", lambda _parser: None, lambda _args: 99)

    loaded = install_extensions(extra=register)
    assert cli.run(["odd"]) == 1
    assert "extra" in capsys.readouterr().err
    # `doctor` is the core's: the extension's is left out, and it is said.
    assert cli.build_parser().parse_args(["doctor"]).func is cli.cmd_doctor
    assert loaded.failure_rows()[0]["hook"] == "command"


def test_the_doctor_check_says_the_state(install_extensions):
    assert (checks_extensions._OK, checks_extensions._MISSING, checks_extensions._WARN) == (
        checks.OK,
        checks.MISSING,
        checks.WARN,
    )
    install_extensions()
    status, detail, hint = checks_extensions.extensions_state("")
    assert (status, hint) == (checks.OK, "") and "no hay extensiones" in detail
    install_extensions(HEALTHY)
    assert checks_extensions.extensions_state(PORT_TOKEN)[0] == checks.OK
    status, _detail, hint = checks_extensions.extensions_state("")
    assert status == checks.WARN and "LOCAL_DELEGATE_WEB_TOKEN" in hint


def test_the_doctor_check_says_the_daemon_does_not_start_like_this(install_extensions, monkeypatch):
    """Beyond loopback, without a port token, an extension that asks for the gate stops the daemon."""
    install_extensions(HEALTHY)
    monkeypatch.setattr(config, "WEB_HOST", "0.0.0.0")
    status, _detail, hint = checks_extensions.extensions_state("")
    assert status == checks.MISSING and "0.0.0.0" in hint and "LOCAL_DELEGATE_WEB_TOKEN" in hint
    assert checks_extensions.extensions_state(PORT_TOKEN)[0] == checks.OK  # control: with a token
    monkeypatch.setattr(config, "WEB_HOST", "127.0.0.1")
    assert checks_extensions.extensions_state("")[0] == checks.WARN  # control: on loopback


def test_the_doctor_check_names_a_broken_extension(install_extensions):
    install_extensions(HEALTHY, RAISING)
    status, detail, hint = checks_extensions.extensions_state(PORT_TOKEN)
    assert status == checks.MISSING and "raising" in hint
    assert "healthy" in detail and "RuntimeError" in detail


@pytest.mark.usefixtures("healthy")
def test_the_built_panel_does_not_cover_the_routes_of_an_extension(serve, monkeypatch, tmp_path):
    """panel-redesign-astro (REQ-015): `/panel/{path}` is a route of the core, not a mount at `/`."""
    install_fake_panel(monkeypatch, tmp_path)
    client = serve(PORT_TOKEN)
    boss, ana = _bearer("boss-token"), _bearer("ana-token")
    assert client.get("/team/whoami", headers=ana).json() == {"user": "ana"}
    assert client.get("/team/admin", headers=boss).json() == {"admin": True}
    assert client.get("/panel/x", headers=_bearer(PORT_TOKEN)).status_code == 404
    assert client.get(f"/panel/{APP_JS}", headers=_bearer(PORT_TOKEN)).status_code == 200
    assert client.get(f"/panel/{APP_JS}", headers=ana).status_code == 403
