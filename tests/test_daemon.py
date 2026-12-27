"""Tests del daemon singleton MCP HTTP + dashboard."""

from __future__ import annotations

import json
import os
import time

import pytest
from fastapi.testclient import TestClient
from filelock import FileLock
from starlette.applications import Starlette

from local_delegate import cli, config, daemon, daemon_client, server

# The port's Host guard (`web/host_guard.py`) refuses TestClient's default `testserver`: the
# daemon's legitimate clients reach it by loopback.
_LOCAL = "http://127.0.0.1:19393"


class _FakeResponse:
    status_code = 200

    def __init__(self, payload):
        self._payload = payload
        self.status_code = 200

    def raise_for_status(self):
        return None

    def json(self):
        return self._payload


def _stub_get(monkeypatch, payload, record=None, token=None):
    """Dobla el GET de httpx2 para que `query_backend` reciba `payload`.

    `record` recoge las cabeceras de cada llamada. Se pasa como lista y no se lee del doble
    porque lo que interesa comprobar es **lo que sale hacia el daemon**, no cómo se construyó.
    """

    class _FakeClient:
        def __init__(self, *_a, **_kw):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *_exc):
            return False

        def get(self, _url, headers=None):
            if record is not None:
                record.append(headers or {})
            if token and headers != {"Authorization": f"Bearer {token}"}:
                return _HTTPResponse(401, {"www-authenticate": 'Basic realm="local-delegate"'})
            return _FakeResponse(payload)

    monkeypatch.setattr(daemon_client.httpx2, "Client", _FakeClient)


def test_query_backend_returns_what_the_daemon_sees(monkeypatch):
    _stub_get(monkeypatch, {"available": True, "models": []})
    assert daemon_client.query_backend("127.0.0.1", 9393) == {"available": True, "models": []}


def test_query_backend_without_the_available_field_is_none(monkeypatch):
    """Sin el campo que responde la pregunta, «no se pudo preguntar» es más honesto que inventar.

    Si se devolviera el dict igualmente, `available` saldría ausente y quien llama lo leería como
    un backend caído — un diagnóstico falso a partir de una respuesta que no dice nada.
    """
    _stub_get(monkeypatch, {"models": []})
    assert daemon_client.query_backend("127.0.0.1", 9393) is None


def test_query_backend_with_a_non_object_response_is_none(monkeypatch):
    _stub_get(monkeypatch, [1, 2, 3])
    assert daemon_client.query_backend("127.0.0.1", 9393) is None


# --- El token del puerto: el CLI tiene que poder hablar con su propio daemon ---


def test_the_cli_authenticates_against_its_own_daemon(monkeypatch, port_holder):
    """Con token puesto, quien pregunta por el daemon manda la cabecera.

    Es el fallo que no se ve hasta desplegar: poner el token protege el puerto y, de paso, deja
    al propio CLI fuera. `doctor` reportaría el daemon caído y el singleton levantaría un segundo
    daemon sobre un puerto ocupado, los dos por un 401 que nadie relaciona con el token.
    """
    monkeypatch.setattr(config, "WEB_TOKEN", "the-port-token")
    port_holder("the-port-token")
    sent: list[dict] = []
    _stub_get(monkeypatch, {"available": True, "models": []}, record=sent, token="the-port-token")

    daemon_client.query_backend("127.0.0.1", 9393)

    assert sent == [{}, {"Authorization": "Bearer the-port-token"}]


def test_the_daemon_status_is_also_authenticated(monkeypatch, port_holder):
    """`query_daemon` y `query_backend` son dos caminos al mismo puerto: los dos necesitan token.

    Doblados por separado a propósito. Con un solo test, una de las dos funciones podría quedarse
    sin cabecera y aprobar por la del otro camino — el error que ya costó un día en este repo.
    """
    monkeypatch.setattr(config, "WEB_TOKEN", "the-port-token")
    port_holder("the-port-token")
    sent: list[dict] = []
    _stub_get(
        monkeypatch,
        {"service": "local-delegate", "mode": "daemon", "pid": 1},
        record=sent,
        token="the-port-token",
    )

    daemon.query_daemon("127.0.0.1", 9393)

    assert sent == [{}, {"Authorization": "Bearer the-port-token"}]


def test_without_token_no_header_is_sent(monkeypatch):
    """Quien no configura token no empieza a mandar cabeceras vacías por ahí."""
    monkeypatch.setattr(config, "WEB_TOKEN", "")
    sent: list[dict] = []
    _stub_get(monkeypatch, {"available": True, "models": []}, record=sent)

    daemon_client.query_backend("127.0.0.1", 9393)

    assert sent == [{}]


class _HTTPResponse:
    def __init__(self, status_code, headers=None):
        self.status_code = status_code
        self.headers = headers or {}


def _stub_get_raw(monkeypatch, response, record=None):
    class _FakeClient:
        def __init__(self, *_a, **_kw):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *_exc):
            return False

        def get(self, _url, headers=None):
            if record is not None:
                record.append(headers)
            if isinstance(response, Exception):
                raise response
            return response

    monkeypatch.setattr(daemon_client.httpx2, "Client", _FakeClient)


def test_the_token_question_goes_WITHOUT_credential(monkeypatch):
    """Lo mira por el camino del que NO lleva llave, aunque este entorno sí la tenga.

    Es la lección más cara de este repo, aplicada aquí: un diagnóstico solo vale para el camino
    por el que mira. Si esta pregunta se hiciera con la cabecera puesta, en la máquina que tiene
    el token respondería 200 y el check concluiría «no exige token» — tapando exactamente el caso
    que existe para detectar, y solo en las máquinas donde todo parece ir bien.

    El test se escribe con `WEB_TOKEN` **puesto** a propósito: con la variable vacía pasaría igual
    aunque el código estuviera mal, que es como este agujero sobrevivió a la primera tanda de
    mutantes.
    """
    monkeypatch.setattr(config, "WEB_TOKEN", "the-port-token")
    sent: list = []
    _stub_get_raw(monkeypatch, _HTTPResponse(200, {}), record=sent)

    daemon_client.daemon_requires_token("127.0.0.1", 9393)

    assert sent, "no se llegó a preguntar"
    assert not sent[0], f"la pregunta llevaba credencial: {sent[0]}"


def test_our_own_401_is_recognized_by_the_realm(monkeypatch):
    _stub_get_raw(
        monkeypatch,
        _HTTPResponse(401, {"www-authenticate": 'Basic realm="local-delegate", charset="UTF-8"'}),
    )
    assert daemon_client.daemon_requires_token("127.0.0.1", 9393) is True


def test_a_foreign_401_is_not_attributed_to_our_daemon(monkeypatch):
    """Otro servicio en ese puerto también puede pedir credencial, y no es nuestro.

    Sin mirar el `realm`, cualquier cosa que respondiera 401 haría que el diagnóstico dijera «es
    tu daemon, te falta el token» sobre un proceso ajeno — cambiar un diagnóstico falso por otro
    distinto no arregla nada.
    """
    _stub_get_raw(monkeypatch, _HTTPResponse(401, {"www-authenticate": 'Basic realm="nginx"'}))
    assert daemon_client.daemon_requires_token("127.0.0.1", 9393) is False


def test_a_401_without_challenge_header_is_not_attributed_either(monkeypatch):
    _stub_get_raw(monkeypatch, _HTTPResponse(401, {}))
    assert daemon_client.daemon_requires_token("127.0.0.1", 9393) is False


def test_if_it_could_not_ask_there_is_no_verdict(monkeypatch):
    """`None` y `False` son distintos: «no lo sé» no es «no lo exige»."""
    _stub_get_raw(monkeypatch, daemon_client.httpx2.ConnectError("nadie escucha"))
    assert daemon_client.daemon_requires_token("127.0.0.1", 9393) is None


def test_a_port_that_answers_without_asking_anything_does_not_require_a_token(monkeypatch):
    _stub_get_raw(monkeypatch, _HTTPResponse(200, {}))
    assert daemon_client.daemon_requires_token("127.0.0.1", 9393) is False


# --- ¿Entra ESTE token? (para Claude Desktop, que lo lleva literal) -----------


def test_testing_a_token_sends_that_token_and_not_the_environment_one(monkeypatch, port_holder):
    """El token que se prueba es el del cliente. Mandar el de `config` diría «entra» siempre aquí."""
    monkeypatch.setattr(config, "WEB_TOKEN", "the-env-token")
    port_holder("the-clients-one")
    sent: list = []
    _stub_get_raw(monkeypatch, _HTTPResponse(200, {}), record=sent)

    assert daemon_client.daemon_accepts_token("127.0.0.1", 9393, "the-clients-one") is True
    assert sent == [{"Authorization": "Bearer the-clients-one"}]


def test_a_401_with_the_token_means_it_does_not_get_in(monkeypatch, port_holder):
    port_holder("another")
    sent: list = []
    _stub_get_raw(monkeypatch, _HTTPResponse(401, {}), record=sent)
    assert daemon_client.daemon_accepts_token("127.0.0.1", 9393, "viejo") is False
    assert sent == []  # it is known without sending it


def test_testing_a_token_without_being_able_to_ask_gives_no_verdict(monkeypatch, port_holder):
    port_holder(None)
    assert daemon_client.daemon_accepts_token("127.0.0.1", 9393, "x") is None


def test_an_odd_response_is_not_read_as_getting_in(monkeypatch, port_holder):
    port_holder("x")
    _stub_get_raw(monkeypatch, _HTTPResponse(500, {}))
    assert daemon_client.daemon_accepts_token("127.0.0.1", 9393, "x") is None


def test_with_token_the_whole_port_asks_for_credential(monkeypatch):
    """Las tres superficies del puerto tras una sola puerta, montada sobre la app real.

    `test_web_auth.py` prueba el middleware sobre una app de juguete; esto prueba que está
    **enchufado** a la que se sirve de verdad, con el dashboard montado debajo. Son dos preguntas
    distintas y la segunda es la que se olvida.
    """
    monkeypatch.setattr(config, "WEB_TOKEN", "the-port-token")
    app = daemon.build_app("127.0.0.1", 19393)

    with TestClient(app, base_url=_LOCAL) as client:
        for path in (daemon.DAEMON_STATUS_PATH, "/", "/api/status"):
            assert client.get(path).status_code == 401, f"{path} quedó sin proteger"

        header = {"Authorization": "Bearer the-port-token"}
        assert client.get(daemon.DAEMON_STATUS_PATH, headers=header).status_code == 200


def test_without_token_the_port_stays_open_as_always(monkeypatch):
    """El default no cambia para nadie: sin variable, el daemon se comporta como hasta hoy."""
    monkeypatch.setattr(config, "WEB_TOKEN", "")
    app = daemon.build_app("127.0.0.1", 19393)

    with TestClient(app, base_url=_LOCAL) as client:
        assert client.get(daemon.DAEMON_STATUS_PATH).status_code == 200


def test_combined_app_serves_daemon_status_dashboard_and_mcp_route():
    app = daemon.build_app("127.0.0.1", 19393)

    with TestClient(app, base_url=_LOCAL) as client:
        status = client.get(daemon.DAEMON_STATUS_PATH)
        assert status.status_code == 200
        assert status.json()["service"] == "local-delegate"
        assert status.json()["mcp_url"] == "http://127.0.0.1:19393/mcp"

        dashboard = client.get("/")
        assert dashboard.status_code == 200
        assert "<!doctype html>" in dashboard.text.lower()

        # Sin un payload MCP válido debe fallar como protocolo, no como ruta ausente.
        mcp = client.post("/mcp")
        assert mcp.status_code != 404


def _handshake(client: TestClient, host: str):
    """Manda un `initialize` al MCP con un header Host concreto."""
    return client.post(
        "/mcp",
        json={
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {
                "protocolVersion": "2024-11-05",
                "capabilities": {},
                "clientInfo": {"name": "test", "version": "1"},
            },
        },
        headers={
            "Host": host,
            "Accept": "application/json, text/event-stream",
            "Content-Type": "application/json",
        },
    )


def test_mcp_on_loopback_accepts_localhost_and_rejects_foreign_hosts():
    """Con host de loopback el SDK activa solo la protección contra DNS rebinding."""
    app = daemon.build_app("127.0.0.1", 19393)

    with TestClient(app) as client:
        for host in ("127.0.0.1:19393", "localhost:19393"):
            assert _handshake(client, host).status_code == 200, host

        # Un Host que no es loopback es justo el vector del ataque: 421, no 200.
        assert _handshake(client, "atacante.example:19393").status_code == 421


def test_mcp_published_on_the_lan_does_not_reject_by_host():
    """`LOCAL_DELEGATE_WEB_HOST=0.0.0.0` publica en la red local (con token del puerto).

    La protección del SDK solo se auto-activa con loopback; si se activara aquí, el daemon
    respondería 421 a todo cliente que llegara por la IP de la LAN.
    """
    app = daemon.build_app("0.0.0.0", 19393)

    with TestClient(app) as client:
        assert _handshake(client, "192.168.1.50:19393").status_code == 200


def test_handshake_declares_the_package_version():
    """`serverInfo.version` reportaba la del SDK, que no dice qué local-delegate corre."""
    app = daemon.build_app("127.0.0.1", 19393)

    with TestClient(app) as client:
        response = _handshake(client, "127.0.0.1:19393")

    load = next(
        json.loads(line[6:]) for line in response.text.splitlines() if line.startswith("data: ")
    )
    info = load["result"]["serverInfo"]
    assert info["name"] == "local-delegate"
    assert info["version"] == server._get_version()


def test_serve_writes_state_holds_singleton_and_cleans_up(tmp_path, monkeypatch):
    observed = {}
    old_pid = os.getpid() + 10_000
    inflight = tmp_path / "inflight.json"
    inflight.write_text(
        json.dumps(
            {
                f"{old_pid}:1": {"pid": old_pid, "started_at": time.time(), "tool": "old"},
                f"{old_pid}:2": {"pid": old_pid, "started_at": "invalid", "tool": "broken"},
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(server, "_pid_alive", lambda pid: pid != old_pid)

    class FakeUvicornServer:
        def __init__(self, uvicorn_config):
            self.config = uvicorn_config
            self.started = False

        def run(self):
            observed["state"] = json.loads((tmp_path / "daemon.json").read_text(encoding="utf-8"))
            observed["lock_exists"] = (tmp_path / "daemon.lock").exists()
            # The former process is gone before any HTTP request has reached the daemon.
            observed["inflight"] = json.loads(inflight.read_text(encoding="utf-8"))
            self.started = True

    monkeypatch.setattr(config, "LOG_DIR", tmp_path)
    monkeypatch.setattr(config, "AUTOSTART", False)
    monkeypatch.setattr(daemon, "_port_available", lambda _host, _port: True)
    monkeypatch.setattr(daemon.uvicorn, "Server", FakeUvicornServer)

    assert daemon.serve("127.0.0.1", 19393) == 0
    assert observed["state"]["pid"] > 0
    assert observed["state"]["mcp_url"] == "http://127.0.0.1:19393/mcp"
    assert observed["lock_exists"] is True
    assert observed["inflight"] == {}
    assert not (tmp_path / "daemon.json").exists()


def test_serve_is_idempotent_when_daemon_lock_is_held(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(config, "LOG_DIR", tmp_path)
    current = {
        "service": "local-delegate",
        "mode": "daemon",
        "pid": 4321,
        "mcp_url": "http://127.0.0.1:19393/mcp",
    }
    monkeypatch.setattr(daemon, "query_daemon", lambda _host, _port: current)

    lock = FileLock(str(tmp_path / "daemon.lock"))
    with lock.acquire(timeout=0):
        assert daemon.serve("127.0.0.1", 19393) == 0

    output = capsys.readouterr().out
    assert "ya está activo" in output
    assert "pid=4321" in output


def test_busy_lock_says_which_port_the_live_daemon_is_on(tmp_path, monkeypatch, capsys):
    """El lock es uno **por usuario**, así que el daemon vivo puede estar en otro puerto.

    Antes el mensaje decía «no responde un daemon en 127.0.0.1:<el que pediste>»: cierto y
    engañoso a la vez, porque el daemon existía y estaba en otro sitio. `daemon.json` tenía el
    dato y esa rama no lo leía.
    """
    monkeypatch.setattr(config, "LOG_DIR", tmp_path)
    (tmp_path / "daemon.json").write_text(
        json.dumps({"host": "127.0.0.1", "port": 9393, "pid": 4321}), encoding="utf-8"
    )

    alive = {
        "service": "local-delegate",
        "mode": "daemon",
        "pid": 4321,
        "host": "127.0.0.1",
        "port": 9393,
        "mcp_url": "http://127.0.0.1:9393/mcp",
    }

    def _only_answers_on_9393(_host, port, timeout=1.0):
        return alive if port == 9393 else None

    monkeypatch.setattr(daemon, "query_daemon", _only_answers_on_9393)

    lock = FileLock(str(tmp_path / "daemon.lock"))
    with lock.acquire(timeout=0):
        # Se pide OTRO puerto: lo que el usuario pidió no ocurre, así que no es un 0.
        assert daemon.serve("127.0.0.1", 9899) == 1

    output = capsys.readouterr().out
    assert "9393" in output, f"el mensaje debe nombrar el puerto del daemon vivo: {output!r}"
    assert "pid=4321" in output
    assert "9899" in output, f"y también el que se pidió, para que se entienda: {output!r}"


def test_busy_lock_without_live_daemon_does_not_make_one_up(tmp_path, monkeypatch, capsys):
    """Un `daemon.json` huérfano no debe convertirse en «tu daemon está en …».

    Es el control negativo del test de arriba: si el fichero está pero nadie contesta donde dice,
    anunciar ese daemon sería cambiar un diagnóstico incompleto por uno falso.
    """
    monkeypatch.setattr(config, "LOG_DIR", tmp_path)
    (tmp_path / "daemon.json").write_text(
        json.dumps({"host": "127.0.0.1", "port": 9393, "pid": 999999}), encoding="utf-8"
    )
    monkeypatch.setattr(daemon, "query_daemon", lambda _host, _port, timeout=1.0: None)

    lock = FileLock(str(tmp_path / "daemon.lock"))
    with lock.acquire(timeout=0):
        assert daemon.serve("127.0.0.1", 9899) == 1

    output = capsys.readouterr().out
    assert "ya hay un daemon" not in output
    assert "no responde ningún daemon nuestro" in output


def test_serve_treats_ctrl_c_as_clean_shutdown(tmp_path, monkeypatch):
    class InterruptingServer:
        started = True

        def __init__(self, _uvicorn_config):
            pass

        def run(self):
            raise KeyboardInterrupt

    monkeypatch.setattr(config, "LOG_DIR", tmp_path)
    monkeypatch.setattr(config, "AUTOSTART", False)
    monkeypatch.setattr(daemon, "_port_available", lambda _host, _port: True)
    monkeypatch.setattr(daemon.uvicorn, "Server", InterruptingServer)

    assert daemon.serve("127.0.0.1", 19393) == 0
    assert not (tmp_path / "daemon.json").exists()


def test_serve_without_stdout_supports_pythonw(tmp_path, monkeypatch):
    class FakeUvicornServer:
        started = True

        def __init__(self, _uvicorn_config):
            pass

        def run(self):
            pass

    monkeypatch.setattr(config, "LOG_DIR", tmp_path)
    monkeypatch.setattr(config, "AUTOSTART", False)
    monkeypatch.setattr(daemon, "_port_available", lambda _host, _port: True)
    monkeypatch.setattr(daemon.uvicorn, "Server", FakeUvicornServer)
    monkeypatch.setattr(daemon.sys, "stdout", None)

    assert daemon.serve("127.0.0.1", 19393) == 0
    assert not (tmp_path / "daemon.json").exists()


@pytest.mark.parametrize(
    ("host", "token", "gate", "starts"),
    [
        ("0.0.0.0", "", True, False),
        ("0.0.0.0", "", False, False),  # no extension has to ask: beyond this machine, a token
        ("192.168.1.5", "", False, False),
        ("0.0.0.0", "secret", True, True),
        ("0.0.0.0", "secret", False, True),
        ("127.0.0.1", "made", True, True),
        ("127.0.0.1", "made", False, True),
        ("localhost", "made", False, True),
    ],
)
def test_serve_refuses_to_listen_beyond_loopback_without_a_token(
    tmp_path, monkeypatch, capsys, host, token, gate, starts
):
    class FakeUvicornServer:
        started = True

        def __init__(self, _uvicorn_config):
            pass

        def run(self):
            pass

    class Loaded:
        gate_required = gate

    built = []
    monkeypatch.setattr(config, "LOG_DIR", tmp_path)
    monkeypatch.setattr(config, "AUTOSTART", False)
    monkeypatch.setattr(daemon, "_port_available", lambda _host, _port: True)
    monkeypatch.setattr(daemon.uvicorn, "Server", FakeUvicornServer)
    monkeypatch.setattr(daemon.token_source, "daemon_token", lambda: token)
    monkeypatch.setattr(daemon.auth.extensions, "load", lambda: Loaded())
    monkeypatch.setattr(daemon, "build_app", lambda *args: built.append(args) or Starlette())

    assert daemon.serve(host, 19393) == (0 if starts else config.EXIT_CONFIG)
    assert bool(built) is starts
    assert ("LOCAL_DELEGATE_WEB_TOKEN" in capsys.readouterr().out) is not starts


def test_a_store_that_goes_silent_never_opens_the_port_without_a_token(
    tmp_path, monkeypatch, capsys
):
    """«It is there» and, a moment later, nothing: the port would be left without its gate."""
    monkeypatch.setattr(config, "LOG_DIR", tmp_path)
    monkeypatch.setattr(config, "AUTOSTART", False)
    monkeypatch.setattr(daemon, "_port_available", lambda _host, _port: True)
    monkeypatch.setattr(
        daemon.token_source, "ensure_port_token", lambda: daemon.token_source.STORE_PRESENT
    )
    monkeypatch.setattr(daemon.token_source, "daemon_token", lambda: "")
    monkeypatch.setattr(daemon, "build_app", lambda *_a: pytest.fail("it was going to listen"))
    assert daemon.serve("127.0.0.1", 19393) == config.EXIT_TRY_LATER
    assert capsys.readouterr().out.strip()


def test_the_refusal_to_listen_reaches_the_error_log(tmp_path, monkeypatch, capsys, caplog):
    """Under `pythonw` there is no console: the file is the only place left."""

    class Loaded:
        gate_required = False

    monkeypatch.setattr(config, "LOG_DIR", tmp_path)
    monkeypatch.setattr(daemon, "_port_available", lambda _host, _port: True)
    monkeypatch.setattr(daemon.token_source, "daemon_token", lambda: "")
    monkeypatch.setattr(daemon.auth.extensions, "load", lambda: Loaded())

    assert daemon.serve("0.0.0.0", 19393) == config.EXIT_CONFIG
    logged = (tmp_path / daemon.ERROR_LOG_NAME).read_text(encoding="utf-8")
    assert "LOCAL_DELEGATE_WEB_TOKEN" in logged
    assert not (tmp_path / "daemon.json").exists()
    # Once on the console: the record goes to the file and to no other handler, or a daemon run in
    # the foreground would say it twice.
    assert capsys.readouterr().out.count("LOCAL_DELEGATE_WEB_TOKEN") == 1
    assert "LOCAL_DELEGATE_WEB_TOKEN" not in caplog.text


def test_a_refusal_has_an_exit_status_of_its_own():
    """Not the 1 of any other failure, nor the status of a listener that died, which a service
    manager does start again from: `RestartPreventExitStatus` of the unit names this one."""
    assert config.EXIT_CONFIG == 78
    assert config.EXIT_CONFIG not in (0, 1, daemon.EXIT_LISTENER_DIED)
    assert config.config_refusal_exit_status() == config.EXIT_CONFIG


@pytest.mark.parametrize("host", ["0.0.0.0", "::"])
def test_under_launchd_a_refusal_ends_as_a_clean_exit(tmp_path, monkeypatch, capsys, host):
    """launchd starts a job again after any failure and cannot spare one status: told who runs it
    (the LaunchAgent writes the variable), the daemon says why and ends with 0."""
    monkeypatch.setattr(config, "LOG_DIR", tmp_path)
    monkeypatch.setattr(daemon.token_source, "daemon_token", lambda: "")
    monkeypatch.setattr(config, "SUPERVISOR", config.SUPERVISOR_LAUNCHD)

    assert daemon.serve(host, 19393) == 0
    assert "LOCAL_DELEGATE_WEB_" in capsys.readouterr().out
    assert "LOCAL_DELEGATE_WEB_" in (tmp_path / daemon.ERROR_LOG_NAME).read_text(encoding="utf-8")
    assert not (tmp_path / "daemon.json").exists()


def test_another_supervisor_keeps_the_status_of_the_refusal(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "LOG_DIR", tmp_path)
    monkeypatch.setattr(daemon.token_source, "daemon_token", lambda: "")
    monkeypatch.setattr(config, "SUPERVISOR", "systemd")

    assert daemon.serve("0.0.0.0", 19393) == config.EXIT_CONFIG


def test_a_refusal_is_said_before_anything_about_another_daemon(tmp_path, monkeypatch, capsys):
    """Another daemon holds the lock on another address: `serve` beyond loopback with no token
    still refuses with its own status and names the variable, not "another daemon" and 1."""
    monkeypatch.setattr(config, "LOG_DIR", tmp_path)
    monkeypatch.setattr(daemon.token_source, "daemon_token", lambda: "")
    monkeypatch.setattr(daemon, "query_daemon", lambda _host, _port, timeout=1.0: None)
    other = {"host": "127.0.0.1", "port": 9393, "pid": 4321, "mcp_url": "http://127.0.0.1:9393/mcp"}
    monkeypatch.setattr(daemon, "registered_daemon", lambda: other)

    lock = FileLock(str(tmp_path / "daemon.lock"))
    with lock.acquire(timeout=0):
        assert daemon.serve("0.0.0.0", 19393) == config.EXIT_CONFIG
        out = capsys.readouterr().out
        assert "LOCAL_DELEGATE_WEB_TOKEN" in out and "4321" not in out
        # Control: on loopback the other daemon is what is said, with the 1 of before.
        assert daemon.serve("127.0.0.1", 19393) == 1
        assert "4321" in capsys.readouterr().out


@pytest.mark.parametrize(("supervisor", "status"), [("launchd", config.EXIT_TRY_LATER), ("", 0)])
def test_under_launchd_a_daemon_already_running_asks_to_be_tried_again(
    tmp_path, monkeypatch, supervisor, status
):
    """A clean exit is not started again by the LaunchAgent (`SuccessfulExit` false): with a daemon
    started by hand or by `update` already answering, the service would stay down for good once
    that one is gone. Under launchd it is not a clean exit; everywhere else it still is."""
    monkeypatch.setattr(config, "LOG_DIR", tmp_path)
    monkeypatch.setattr(config, "SUPERVISOR", supervisor)
    current = {"pid": 4321, "mcp_url": "http://127.0.0.1:19393/mcp"}
    monkeypatch.setattr(daemon, "query_daemon", lambda _host, _port: current)

    lock = FileLock(str(tmp_path / "daemon.lock"))
    with lock.acquire(timeout=0):
        assert daemon.serve("127.0.0.1", 19393) == status
    # The lock is free and the port is not: the same answer by the other way in.
    monkeypatch.setattr(daemon, "_port_available", lambda _host, _port: False)
    assert daemon.serve("127.0.0.1", 19393) == status
    assert config.EXIT_TRY_LATER not in (0, config.EXIT_CONFIG)


def test_a_daemon_that_will_not_listen_relieves_nobody(tmp_path, monkeypatch, capsys):
    """With the lock held by a daemon whose listener is dead, the refusal comes before the relief:
    stopping another daemon to then not listen would leave the machine with none."""
    monkeypatch.setattr(config, "LOG_DIR", tmp_path)
    monkeypatch.setattr(daemon.token_source, "daemon_token", lambda: "")
    monkeypatch.setattr(daemon, "query_daemon", lambda _host, _port, timeout=1.0: None)
    relieved = []
    monkeypatch.setattr(daemon, "stale_registration", lambda: relieved.append("asked") or None)
    monkeypatch.setattr(daemon, "_relieve", lambda *args: relieved.append("relieved") or True)

    lock = FileLock(str(tmp_path / "daemon.lock"))
    with lock.acquire(timeout=0):
        assert daemon.serve("0.0.0.0", 19393) == config.EXIT_CONFIG

    assert relieved == []
    assert "LOCAL_DELEGATE_WEB_TOKEN" in capsys.readouterr().out


def test_cli_serve_dispatches_daemon(monkeypatch):
    calls = []
    monkeypatch.setattr(
        daemon,
        "serve",
        lambda **kwargs: calls.append(kwargs) or 7,
    )

    result = cli.run(["serve", "--host", "127.0.0.1", "--port", "19393", "--log-level", "info"])

    assert result == 7
    assert calls == [{"host": "127.0.0.1", "port": 19393, "log_level": "info"}]
