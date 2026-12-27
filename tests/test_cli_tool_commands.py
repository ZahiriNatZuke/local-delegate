"""`local-delegate summarize|commit-msg|lint-summary` (REQ-021).

Dos niveles: el despacho (argumentos, entrada, códigos de salida) contra un llamador falso, y el
cliente MCP contra un **daemon falso** servido por uvicorn en un hilo, sin tocar el backend real.
"""

from __future__ import annotations

import socket
import threading
import time
from contextlib import contextmanager

import pytest
import uvicorn
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

from local_delegate import cli, cli_tools, desktop_bridge, i18n, token_source


class _Stdin:
    """Una entrada estándar que no es una terminal."""

    def isatty(self) -> bool:
        return False


class _Captured:
    """La salida de un comando, leída de la captura binaria de pytest (UTF-8 como en producción)."""

    def __init__(self, capture) -> None:
        self._capture = capture
        self._out = ""
        self._err = ""

    def _pull(self) -> None:
        read = self._capture.readouterr()
        self._out += read.out.decode("utf-8")
        self._err += read.err.decode("utf-8")

    def text(self) -> str:
        self._pull()
        return self._out

    @property
    def err(self) -> str:
        self._pull()
        return self._err


@pytest.fixture
def out(capsysbinary):
    return _Captured(capsysbinary)


@pytest.fixture
def piped(monkeypatch):
    monkeypatch.setattr(cli_tools.sys, "stdin", _Stdin())


class FakeCaller:
    def __init__(self, reply: str = "resultado") -> None:
        self.reply = reply
        self.calls: list[tuple[str, dict]] = []

    async def __call__(self, tool: str, arguments: dict) -> str:
        self.calls.append((tool, arguments))
        return self.reply


def _run(argv, caller, stdin: str = "") -> int:
    args = cli.build_parser().parse_args(list(argv))
    return cli_tools.run(args, caller=caller, read_stdin=lambda: stdin)


def test_summarize_with_path_prints_only_the_result(out, piped, tmp_path):
    caller = FakeCaller("el resumen")
    target = tmp_path / "a.txt"
    target.write_text("hola")

    code = _run(
        ["summarize", "--path", str(target), "--max-words", "40", "--focus", "riesgos"], caller
    )

    assert code == 0
    assert out.text() == "el resumen\n"
    assert caller.calls == [
        ("local_summarize", {"path": str(target.resolve()), "max_words": 40, "focus": "riesgos"})
    ]


def test_relative_path_is_sent_absolute(out, piped, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    caller = FakeCaller()
    _run(["lint-summary", "--path", "log.txt"], caller)
    ((_, arguments),) = caller.calls
    assert arguments["path"] == str((tmp_path / "log.txt").resolve())
    assert arguments["max_words"] == 200


def test_commit_msg_reads_diff_from_stdin(out, piped):
    caller = FakeCaller("feat: algo")

    code = _run(["commit-msg", "--style", "plain"], caller, stdin="diff --git a b\n")

    assert code == 0
    assert caller.calls == [("local_commit_msg", {"diff": "diff --git a b\n", "style": "plain"})]


def test_lint_summary_stdin_goes_as_text(out, piped):
    caller = FakeCaller()
    _run(["lint-summary"], caller, stdin="E501 x\n")
    assert caller.calls == [("local_lint_summary", {"text": "E501 x\n", "max_words": 200})]


def test_no_input_exits_2_without_calling(out, piped):
    caller = FakeCaller()

    code = _run(["summarize"], caller, stdin="   \n")

    assert code == 2
    assert caller.calls == []
    assert out.text() == ""
    assert i18n.t("cli.tools.no_input") in out.err


def test_tool_error_goes_to_stderr_with_exit_1(out, piped, tmp_path):
    caller = FakeCaller(f"{cli_tools.ERROR_PREFIX} backend caído")

    code = _run(["summarize", "--path", str(tmp_path / "a.txt")], caller)

    assert code == 1
    assert "backend caído" in out.err


def test_daemon_down_message_goes_to_stderr_with_exit_1(out, piped, tmp_path):
    async def down(_tool, _arguments):
        raise cli_tools.DaemonUnavailableError(i18n.t("cli.tools.daemon_down", url="http://x/mcp"))

    code = _run(["summarize", "--path", str(tmp_path / "a.txt")], down)

    assert code == 1
    assert "http://x/mcp" in out.err
    assert out.text() == ""


@pytest.mark.parametrize("lang", ["es", "en"])
def test_help_exists_in_both_languages(lang, out):
    with i18n.override(lang):
        for name in ("summarize", "commit-msg", "lint-summary"):
            with pytest.raises(SystemExit) as exit_info:
                cli.build_parser().parse_args([name, "--help"])
            assert exit_info.value.code == 0
            assert "--path" in out.text()


# ---- cliente MCP contra un daemon falso ----------------------------------------------------------

TOKEN = "cli-tools-test-token-1234567890"


def _fake_app(seen: list):
    fake = MCPServer("fake-daemon")

    @fake.tool()
    def local_summarize(
        text: str | None = None,
        path: str | None = None,
        max_words: int = 150,
        focus: str | None = None,
    ) -> str:
        seen.append(("local_summarize", text, path, max_words, focus))
        if path and path.endswith("boom"):
            raise ToolError("boom")
        return "resumen falso"

    return fake.streamable_http_app()


@contextmanager
def fake_daemon(monkeypatch, seen: list):
    from starlette.middleware.base import BaseHTTPMiddleware
    from starlette.responses import JSONResponse, PlainTextResponse

    from local_delegate import port_identity

    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    app = _fake_app(seen)

    async def guard(request, call_next):
        if request.url.path == port_identity.PATH:
            proof = port_identity.proof(TOKEN, request.query_params["nonce"])
            return JSONResponse({"proof": proof})
        if request.headers.get("authorization") != f"Bearer {TOKEN}":
            return PlainTextResponse("no", status_code=401)
        return await call_next(request)

    app.add_middleware(BaseHTTPMiddleware, dispatch=guard)
    server = uvicorn.Server(
        uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning", lifespan="on")
    )
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    deadline = time.monotonic() + 20
    while not server.started:
        assert thread.is_alive(), "uvicorn murió al arrancar"
        assert time.monotonic() < deadline, "uvicorn no arrancó"
        time.sleep(0.05)
    monkeypatch.setattr(desktop_bridge, "daemon_url", lambda: f"http://127.0.0.1:{port}/mcp")
    try:
        yield port
    finally:
        server.should_exit = True
        thread.join(15)


@pytest.mark.real_io
def test_real_client_against_fake_daemon(monkeypatch, out, piped, tmp_path):
    seen: list = []
    monkeypatch.setattr(token_source, "web_token", lambda: TOKEN)
    target = tmp_path / "a.txt"
    target.write_text("x")
    with fake_daemon(monkeypatch, seen):
        code = cli.run(["summarize", "--path", str(target), "--max-words", "10"])
    assert code == 0
    assert out.text() == "resumen falso\n"
    assert seen == [("local_summarize", None, str(target.resolve()), 10, None)]


@pytest.mark.real_io
def test_real_client_tool_error_is_exit_1(monkeypatch, out, piped):
    monkeypatch.setattr(token_source, "web_token", lambda: TOKEN)
    with fake_daemon(monkeypatch, []):
        code = cli.run(["summarize", "--path", "boom"])
    assert code == 1
    assert out.text() == ""
    assert "boom" in out.err


@pytest.mark.real_io
def test_real_client_wrong_token_is_exit_1_and_never_prints_it(monkeypatch, out, piped):
    monkeypatch.setattr(token_source, "web_token", lambda: "another-token")
    with fake_daemon(monkeypatch, []):
        code = cli.run(["summarize", "--path", "x"])
    err = out.err
    assert code == 1
    assert token_source.TOKEN_VARIABLE in err
    assert "another-token" not in err


@pytest.mark.real_io
def test_real_client_daemon_down_is_exit_1(monkeypatch, out, piped):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    monkeypatch.setattr(desktop_bridge, "daemon_url", lambda: f"http://127.0.0.1:{port}/mcp")
    monkeypatch.setattr(token_source, "web_token", lambda: "")
    code = cli.run(["summarize", "--path", "x"])
    assert code == 1
    assert f"127.0.0.1:{port}" in out.err


class _Console(_Stdin):
    def isatty(self) -> bool:
        return True


def _must_not_read() -> str:
    raise AssertionError("the console must not be read")


@pytest.mark.parametrize("stdin", [_Console(), None])
def test_no_path_and_no_usable_stdin_exits_2_without_reading(out, monkeypatch, stdin):
    """T87, H9: sin `--path`, una consola o ninguna entrada no se lee: error claro y salida 2."""
    monkeypatch.setattr(cli_tools.sys, "stdin", stdin)
    caller = FakeCaller()
    args = cli.build_parser().parse_args(["summarize"])

    assert cli_tools.run(args, caller=caller, read_stdin=_must_not_read) == 2
    assert caller.calls == []
    assert i18n.t("cli.tools.no_input") in out.err


def test_the_module_docstring_says_exit_2_for_missing_input():
    assert "es 2" in (cli_tools.__doc__ or "")
