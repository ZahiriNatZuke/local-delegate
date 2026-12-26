"""Smoke tests: el paquete importa, registra sus 12 tools y su config está desacoplada."""

from __future__ import annotations

import asyncio

from local_delegate import config, entrypoint, server

EXPECTED_TOOLS = {
    "local_summarize",
    "local_classify",
    "local_extract",
    "local_boilerplate",
    "local_delegate",
    "local_lint_summary",
    "local_commit_msg",
    "local_translate",
    "local_explain_code",
    "local_status",
    "local_describe_image",
    "local_job",
}


def test_eleven_tools_registered():
    tools = asyncio.run(server.mcp.list_tools())
    names = {t.name for t in tools}
    assert names == EXPECTED_TOOLS
    assert len(tools) == 12


def test_the_skill_table_cannot_lie_about_the_tools():
    """La skill es la fuente del catálogo que `install --agents` propaga a los subagentes.

    Sin este test, esa fuente puede desincronizarse **igual que se desincronizó la receta que
    sustituye** (decía «10 tools» habiendo once). Y la comparación es de conjuntos iguales, no
    de inclusión: una fila sobrante sería una tool retirada del servidor que se sigue anunciando
    al usuario, y que `--agents` propagaría a todos sus agentes.
    """
    from local_delegate import agents, install

    skill_md = install.resources_dir() / "skills" / install.SKILL_NAME / "SKILL.md"
    assert {name for name, _what in agents.tool_catalog(skill_md)} == EXPECTED_TOOLS


def test_config_defaults():
    assert config.BASE_URL == "http://127.0.0.1:9292/v1"


def test_backend_auth_headers(monkeypatch):
    monkeypatch.setattr(config, "API_KEY", "")
    assert config.auth_headers() == {}
    monkeypatch.setattr(config, "API_KEY", "secret-value")
    assert config.auth_headers() == {"Authorization": "Bearer secret-value"}


def test_config_defaults_without_user_environment(monkeypatch):
    monkeypatch.delenv("LOCAL_DELEGATE_AUTOSTART", raising=False)
    monkeypatch.delenv("LOCAL_DELEGATE_WEB", raising=False)
    monkeypatch.delenv("LOCAL_DELEGATE_MAX_CONCURRENT_REQUESTS", raising=False)
    assert config._env_flag("LOCAL_DELEGATE_AUTOSTART", False) is False
    assert config._env_flag("LOCAL_DELEGATE_WEB", True) is True
    assert config._env_int("LOCAL_DELEGATE_MAX_CONCURRENT_REQUESTS", 2) == 2
    # el log vive en el dir de datos de usuario, no en una ruta de máquina concreta
    assert config.USAGE_LOG.name == "usage.jsonl"


def test_allowed_models_derived_from_roles():
    assert config.MODEL_MECHANICAL in config.ALLOWED_MODELS
    assert config.MODEL_CODE in config.ALLOWED_MODELS


def test_dashboard_html_present():
    """The package ships the built panel."""
    from local_delegate.web import metrics

    page = metrics.render_index()
    assert page is not None
    assert page.lstrip().lower().startswith("<!doctype html>")
    assert "<script" in page


def test_main_dispatches_known_cli_subcommand(monkeypatch):
    import sys

    from local_delegate import cli

    calls = []
    monkeypatch.setattr(cli, "run", lambda argv: calls.append(argv) or 42)
    monkeypatch.setattr(sys, "argv", ["local-delegate", "check-llamaswap", "--config", "x"])
    try:
        entrypoint.main()
    except SystemExit as e:
        assert e.code == 42
    else:  # pragma: no cover - main() debe salir con sys.exit
        raise AssertionError("se esperaba SystemExit")
    assert calls == [["check-llamaswap", "--config", "x"]]


# --- El binario responde a --help en vez de arrancar el servidor MCP -------------------
# Todo esto existe porque `local-delegate --help` no imprimía nada y se colgaba: `--help` no
# estaba en la lista literal de subcomandos que decidía el despacho, así que caía al servidor
# MCP stdio a esperar por stdin. Los cuatro primeros tests clavan la frontera nueva; el quinto,
# que sin argumentos NO se toca (es como lanzan el binario los hosts MCP).
def _run_main(monkeypatch, argv: list[str]) -> int:
    """Ejecuta main() con ese argv y devuelve el código de salida."""
    import sys

    monkeypatch.setattr(sys, "argv", ["local-delegate", *argv])
    try:
        entrypoint.main()
    except SystemExit as exc:
        return int(exc.code or 0)
    return 0


def test_help_prints_the_help_and_does_not_start_the_server(monkeypatch, capsys):
    from local_delegate import server as srv

    def _do_not_start():  # pragma: no cover - si se llama, el test ya falló
        raise AssertionError("--help no debe arrancar el servidor MCP")

    monkeypatch.setattr(srv.mcp, "run", _do_not_start)
    assert _run_main(monkeypatch, ["--help"]) == 0
    # La suite corre en español (REQ-043): el armazón de argparse sale traducido (D8, ola B1a).
    assert "uso: local-delegate" in capsys.readouterr().out


def test_version_prints_the_version_and_does_not_start_the_server(monkeypatch, capsys):
    """`local-delegate --version` salía con código 2 y un `usage`.

    El parser raíz exigía subcomando y no exponía la bandera, así que el binario no sabía decir
    su propia versión — en un proyecto donde dos checks del diagnóstico comparan la instalada con
    la publicada.

    Se asevera contra `__version__` y no contra una cadena escrita a mano: clavar el número aquí
    convertiría cada release en un test rojo, y peor, un test que se «arregla» actualizando el
    literal no comprueba que las dos fuentes sigan siendo la misma.
    """
    from local_delegate import __version__
    from local_delegate import server as srv

    def _do_not_start():  # pragma: no cover - si se llama, el test ya falló
        raise AssertionError("--version no debe arrancar el servidor MCP")

    monkeypatch.setattr(srv.mcp, "run", _do_not_start)
    assert _run_main(monkeypatch, ["--version"]) == 0
    assert __version__ in capsys.readouterr().out


def test_unknown_subcommand_fails_instead_of_hanging(monkeypatch, capsys):
    from local_delegate import server as srv

    def _do_not_start():  # pragma: no cover
        raise AssertionError("un nombre inválido no debe arrancar el servidor MCP")

    monkeypatch.setattr(srv.mcp, "run", _do_not_start)
    assert _run_main(monkeypatch, ["doctro"]) == 2
    assert "opción no válida" in capsys.readouterr().err


def test_without_arguments_it_still_starts_the_mcp_server(monkeypatch):
    """El contrato con los hosts MCP: romperlo deja a Claude Code y Codex sin servidor."""
    import sys

    from local_delegate import cli
    from local_delegate import server as srv

    started = []
    monkeypatch.setattr(srv.mcp, "run", lambda: started.append(True))
    monkeypatch.setattr(srv.config, "AUTOSTART", False)
    monkeypatch.setattr(srv.config, "WEB_ENABLED", False)
    monkeypatch.setattr(cli, "run", lambda argv: 0)  # no debe llamarse
    monkeypatch.setattr(sys, "argv", ["local-delegate"])
    entrypoint.main()
    assert started == [True]


def test_the_terminal_warning_only_shows_with_tty_and_on_stderr(monkeypatch, capsys):
    import sys

    class _Stdin:
        def __init__(self, tty: bool) -> None:
            self._tty = tty

        def isatty(self) -> bool:
            return self._tty

    monkeypatch.setattr(sys, "stdin", _Stdin(False))
    entrypoint._interactive_terminal_warning()
    assert capsys.readouterr().err == ""

    monkeypatch.setattr(sys, "stdin", _Stdin(True))
    entrypoint._interactive_terminal_warning()
    output = capsys.readouterr()
    assert "local-delegate --help" in output.err
    assert output.out == ""  # stdout es el canal del protocolo MCP: jamás se escribe ahí


def test_the_warning_does_not_blow_up_with_an_odd_stdin(monkeypatch, capsys):
    """Bajo un host MCP stdin puede estar cerrado o no ser un fichero de verdad."""
    import sys

    class _Closed:
        def isatty(self) -> bool:
            raise ValueError("I/O operation on closed file")

    monkeypatch.setattr(sys, "stdin", None)
    entrypoint._interactive_terminal_warning()
    monkeypatch.setattr(sys, "stdin", _Closed())
    entrypoint._interactive_terminal_warning()
    assert capsys.readouterr().err == ""


def test_the_subcommands_are_defined_only_once(monkeypatch):
    """REQ-006/007: el parser es la única fuente; añadir uno no exige tocar nada más.

    Si vuelve a aparecer una lista literal de nombres, este test la detecta: cualquier
    subcomando registrado en el parser tiene que ser despachable sin que nadie lo dé de alta
    en otro sitio.
    """
    from local_delegate import cli
    from local_delegate import server as srv

    assert not hasattr(srv, "_CLI_COMMANDS")
    assert not hasattr(cli, "KNOWN_COMMANDS")

    sub = cli.build_parser()._subparsers._group_actions[0]  # type: ignore[union-attr]
    registered = set(sub.choices)
    assert {"doctor", "install", "serve"} <= registered

    received: list[list[str]] = []
    monkeypatch.setattr(cli, "run", lambda argv: received.append(argv) or 0)
    for name in sorted(registered):
        assert _run_main(monkeypatch, [name]) == 0
    assert received == [[name] for name in sorted(registered)]


def test_the_version_module_imports_nothing_from_the_package():
    """La propiedad que quita el ciclo, fijada para que no se pierda al añadir un import.

    `version.py` existe porque cuatro sitios que no se conocen entre sí necesitan el mismo número:
    el handshake `initialize`, `/api/daemon`, `__version__` y el `--version` del CLI. Vivía dentro
    de `server.py`, y como `entrypoint.main()` importa `cli` en cuanto hay argumentos, un `cli` que
    importara `server` cerraba un **ciclo**. Diferir el import lo escondía sin quitarlo.

    Se comprueba sobre el AST y no importando el módulo: importarlo pasaría igual con un import
    perezoso dentro de una función, que es exactamente la forma de esconder el ciclo otra vez.
    """
    import ast
    from pathlib import Path

    source = Path(server.__file__).parent / "version.py"
    tree = ast.parse(source.read_text(encoding="utf-8"))
    relative_ones = [
        n for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) and (n.level or 0) > 0
    ]
    assert relative_ones == [], (
        "version.py tiene que ser un módulo hoja: importar algo del paquete reabre el ciclo "
        f"cli ↔ server (líneas {[n.lineno for n in relative_ones]})"
    )


def test_the_three_version_channels_agree():
    """Un solo dato, tres puertas. Si alguien vuelve a derivarlo por su cuenta, esto lo caza."""
    from local_delegate import __version__, version

    assert __version__ == version.get_version()
    assert server.mcp.version == version.get_version()


def test_the_server_does_not_know_the_CLI():
    """La dirección de la dependencia, fijada. Es lo que quita el ciclo de verdad.

    `server` importaba `cli` para despachar los subcomandos, y `cli` volvía a `server` y a
    `daemon` —que importa `server`—. Funcionaba porque los imports eran diferidos, pero el grafo
    tenía el ciclo (seis alertas del analizador) y contradecía lo que el docstring de `cli.py`
    afirma. Ahora `main()` vive en `entrypoint`, que está **por encima** de los dos.

    Se comprueba sobre el AST, incluidos los imports dentro de funciones: es justo ahí donde
    estaba escondido antes, así que mirar solo los de nivel de módulo no probaría nada.
    """
    import ast
    from pathlib import Path

    source = Path(server.__file__)
    tree = ast.parse(source.read_text(encoding="utf-8"))
    culprits = [
        n.lineno
        for n in ast.walk(tree)
        if isinstance(n, ast.ImportFrom)
        and (n.level or 0) > 0
        and any(a.name == "cli" for a in n.names)
    ]
    assert culprits == [], (
        f"server.py volvió a importar cli (líneas {culprits}): eso reabre el ciclo "
        "cli -> daemon -> server -> cli. El despacho vive en entrypoint.py"
    )
