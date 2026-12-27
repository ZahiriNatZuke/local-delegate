"""Subcomandos `summarize`, `commit-msg` y `lint-summary` (REQ-021).

Sirven para `!local-delegate summarize --path …` en Codex, que ejecuta el comando sin turno del
modelo. Llaman al **daemon** por MCP (igual que cualquier cliente), no al backend: así pasan por el
turno, el log de uso y la contabilidad como cualquier delegación. Imprimen solo el resultado en la
salida estándar; si la tool devuelve un error o el daemon no está, el mensaje va a la salida de
errores y el código de salida es 1. Sin `--path` y sin datos en la entrada estándar (una consola, o
ninguna entrada) no se espera nada: el error es claro y el código de salida es 2.
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from collections.abc import Callable, Coroutine
from pathlib import Path
from typing import Any, cast

from . import desktop_bridge, port_identity, token_source
from .i18n import t
from .version import get_version

ERROR_PREFIX = "[local-delegate error]"
CLIENT_NAME = "local-delegate-cli-tools"

#: subcomando -> (tool del daemon, parámetro de texto cuando no hay `--path`)
TOOLS = {
    "summarize": ("local_summarize", "text"),
    "commit-msg": ("local_commit_msg", "diff"),
    "lint-summary": ("local_lint_summary", "text"),
}

Caller = Callable[[str, dict[str, Any]], Coroutine[Any, Any, str]]


class DaemonUnavailableError(Exception):
    """No se pudo hablar con el daemon (caído, token rechazado o error de transporte)."""

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


async def call_daemon(tool: str, arguments: dict[str, Any]) -> str:
    """Llama a `tool` en el `/mcp` del daemon y devuelve su texto. El token solo va en la cabecera."""
    import anyio.to_thread
    import httpx2
    from mcp import ClientSession, types
    from mcp.client.streamable_http import streamable_http_client
    from mcp.shared._httpx_utils import MCP_DEFAULT_SSE_READ_TIMEOUT, MCP_DEFAULT_TIMEOUT

    url = desktop_bridge.daemon_url()
    headers = {}
    token = token_source.web_token()
    state, _proven = await anyio.to_thread.run_sync(port_identity.identify, url, [token], 5.0)
    if state == port_identity.PROVEN:
        headers["Authorization"] = f"Bearer {token}"
    statuses: list[int] = []

    async def note_status(response) -> None:
        statuses.append(response.status_code)

    try:
        # `create_mcp_http_client` del SDK no apaga `trust_env` y mandaría el token del daemon por
        # `HTTP_PROXY`; el cliente es propio, con los plazos del SDK (T87, H3).
        async with httpx2.AsyncClient(
            headers=headers,
            timeout=httpx2.Timeout(MCP_DEFAULT_TIMEOUT, read=MCP_DEFAULT_SSE_READ_TIMEOUT),
            trust_env=False,
        ) as http:
            http.event_hooks["response"].append(note_status)
            async with (
                streamable_http_client(url, http_client=http) as streams,
                ClientSession(
                    streams[0],
                    streams[1],
                    client_info=types.Implementation(name=CLIENT_NAME, version=get_version()),
                ) as session,
            ):
                await session.initialize()
                result = await session.call_tool(tool, arguments)
    except* Exception as group:
        raise DaemonUnavailableError(_describe(statuses, url, group)) from group
    text = "".join(
        cast(Any, block).text for block in result.content if getattr(block, "type", "") == "text"
    )
    if result.is_error and not text.startswith(ERROR_PREFIX):
        text = f"{ERROR_PREFIX} {text}"
    return text


def _leaf(group: BaseException) -> BaseException:
    while isinstance(group, BaseExceptionGroup) and group.exceptions:
        group = group.exceptions[0]
    return group


def _describe(statuses: list[int], url: str, group: BaseException) -> str:
    """El mensaje de un fallo de transporte: el daemon no contestó, o contestó que no."""
    if 401 in statuses or 403 in statuses:
        return t("cli.tools.token_rejected", variable=token_source.TOKEN_VARIABLE)
    if statuses and statuses[-1] >= 400:
        return t("cli.tools.http_error", url=url, status=statuses[-1])
    if statuses:
        return t("cli.tools.failed", url=url, detail=str(_leaf(group)))
    return t("cli.tools.daemon_down", url=url)


def _read_stdin() -> str:
    return sys.stdin.buffer.read().decode("utf-8", errors="replace")


def _stdin_is_console_or_missing() -> bool:
    """Una consola (nadie va a escribir ni a cerrar la entrada) o ninguna entrada: no se lee."""
    stdin = sys.stdin
    try:
        return stdin is None or stdin.isatty()
    except (AttributeError, ValueError):
        return True


def build_arguments(args: argparse.Namespace, read_stdin: Callable[[], str] = _read_stdin):
    """Los argumentos de la tool, o `None` si no hay entrada (ni `--path` ni stdin con datos)."""
    tool, text_param = TOOLS[args.tool_command]
    arguments: dict[str, Any] = {}
    if args.path:
        # El daemon resuelve rutas relativas contra su propio directorio, no contra el nuestro.
        arguments["path"] = str(Path(args.path).expanduser().resolve())
    elif not _stdin_is_console_or_missing():
        text = read_stdin()
        if text.strip():
            arguments[text_param] = text
    if not arguments:
        return tool, None
    if args.tool_command in ("summarize", "lint-summary"):
        arguments["max_words"] = args.max_words
    if args.tool_command == "summarize" and args.focus:
        arguments["focus"] = args.focus
    if args.tool_command == "commit-msg":
        arguments["style"] = args.style
    return tool, arguments


def run(args: argparse.Namespace, caller: Caller = call_daemon, read_stdin=_read_stdin) -> int:
    tool, arguments = build_arguments(args, read_stdin)
    if arguments is None:
        print(t("cli.error", detail=t("cli.tools.no_input")), file=sys.stderr)
        return 2
    try:
        text = asyncio.run(caller(tool, arguments))
    except DaemonUnavailableError as exc:
        print(t("cli.error", detail=exc.message), file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 130
    if text.startswith(ERROR_PREFIX):
        print(text, file=sys.stderr)
        return 1
    sys.stdout.buffer.write((text.rstrip("\n") + "\n").encode("utf-8"))
    sys.stdout.buffer.flush()
    return 0


def _add_path(parser: argparse.ArgumentParser, kind: str) -> None:
    parser.add_argument("--path", default=None, help=t(f"cli.help.tools.path.{kind}"))


def add_parsers(sub) -> None:
    """Registra los tres subcomandos en el subparsers de la CLI."""
    summarize = sub.add_parser(
        "summarize",
        help=t("cli.help.tools.summarize"),
        description=t("cli.help.tools.summarize._description"),
    )
    _add_path(summarize, "text")
    summarize.add_argument(
        "--max-words", type=int, default=150, help=t("cli.help.tools.max_words", default=150)
    )
    summarize.add_argument("--focus", default=None, help=t("cli.help.tools.focus"))
    commit = sub.add_parser(
        "commit-msg",
        help=t("cli.help.tools.commit_msg"),
        description=t("cli.help.tools.commit_msg._description"),
    )
    _add_path(commit, "diff")
    commit.add_argument(
        "--style",
        choices=("conventional", "plain"),
        default="conventional",
        help=t("cli.help.tools.style"),
    )
    lint = sub.add_parser(
        "lint-summary",
        help=t("cli.help.tools.lint_summary"),
        description=t("cli.help.tools.lint_summary._description"),
    )
    _add_path(lint, "log")
    lint.add_argument(
        "--max-words", type=int, default=200, help=t("cli.help.tools.max_words", default=200)
    )
    for parser, name in ((summarize, "summarize"), (commit, "commit-msg"), (lint, "lint-summary")):
        parser.set_defaults(func=run, tool_command=name)


__all__ = ["DaemonUnavailableError", "add_parsers", "call_daemon", "run"]
