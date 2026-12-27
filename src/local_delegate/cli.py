"""cli.py — subcomandos de línea de comandos de local-delegate.

Ver docs/recipes/llama-swap-groups.md y docs/wiki/Daemon.md. El binario ``local-delegate`` SIN
argumentos sigue arrancando el servidor MCP stdio exactamente igual que siempre (ver
``entrypoint.main()``, que es quien despacha: está por encima de este módulo y de ``server``, y
por eso ``server`` ya no importa el CLI); este módulo se importa en cuanto hay **algún** argumento, y su parser es el
único sitio donde está escrito qué subcomandos existen: ``--help`` y los nombres inválidos los
responde él, no una lista aparte. Solo los comandos de configuración de llama-swap requieren el
extra ``[llamaswap]`` (``pip install "local-delegate-mcp[llamaswap]"``); ``serve`` usa
dependencias base.

El chequeo de RAM de sistema (``--ram-gb``) es OPCIONAL en ambos comandos: si no se pasa, el
comportamiento es idéntico al de antes de F7.9 (solo VRAM) — compatibilidad hacia atrás con
0.4.0. Motivo del chequeo de RAM: llama-server mapea el GGUF también en RAM (mmap) aunque el
cómputo sea 100% GPU, así que un catálogo que cabe holgado en VRAM puede igual agotar la RAM
del sistema (verificado en vivo: 8.37 GiB de archivo -> ~7.46 GB de RAM residente real).
"""

from __future__ import annotations

import argparse
import contextlib
import getpass
import os
import shutil
import sys
from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path
from typing import Any, cast

from . import benchmark, cli_tools, clients, completion, doctor, extensions, i18n, providers
from . import llamaswap_config as lc
from .i18n import t
from .version import get_version

# `agents` va al final y **no** entra por defecto: su flag es `--agents` (store_true),
# mientras que los otros cuatro se excluyen con `--no-*`. Ver el porqué en el parser.
_ALL_COMPONENTS = ("hooks", "skill", "memory", "mcp", "agents")
_ALL_TARGETS = ("claude", "codex", "opencode")
# Solo para el mensaje de «no se encontró ninguno». El de opencode se escribe con `~/.config`
# aunque `install.opencode_dir` pueda resolver otra cosa con `XDG_CONFIG_HOME`: es texto de ayuda
# y la ruta real la dice el reporte del andamiaje, que sí sale de la función.
_CLIENT_DIR = {
    "claude": "~/.claude",
    "codex": "~/.codex",
    "opencode": "~/.config/opencode",
}

# El reporte final de `install` mira SOLO estos dos grupos del registro. Los otros dos
# —`service` y `backend`— salen a la red y lanzan los binarios de llama-swap, y haber
# instalado unos hooks no es motivo para nada de eso.
_SCAFFOLD_GROUPS = ("environment", "scaffold")


def cmd_serve(args: argparse.Namespace) -> int:
    """Arranca el daemon singleton MCP HTTP + dashboard."""
    from . import daemon

    return daemon.serve(host=args.host, port=args.port, log_level=args.log_level)


def _resolve_clients(args: argparse.Namespace, home: Path) -> tuple[set[str], str]:
    """(clientes a configurar, por qué esos). Lanza ValueError si la petición es contradictoria.

    `--clients` es el flag actual y `--target` el histórico; combinarlos no tiene una lectura
    obvia (¿unión? ¿cuál gana?), así que se rechaza en vez de elegir una a espaldas del usuario.
    """
    from . import install as inst

    clients = getattr(args, "clients", None)
    target = getattr(args, "target", None)
    if clients and target:
        raise ValueError(t("cli.install.clients_and_target"))

    if target:  # semántica histórica intacta: `all` fuerza los dos, existan o no
        chosen: set[str] = set(_ALL_TARGETS) if "all" in target else set(target)
        return chosen, t("cli.install.clients_by_target", clients=", ".join(sorted(chosen)))

    explicit = {c for c in (clients or []) if c != "auto"}
    if explicit:
        # Pedir un cliente por su nombre es una orden, no una sugerencia: se configura aunque no
        # esté instalado (caso legítimo, p. ej. preparar el HOME antes de instalar el cliente).
        return explicit, t("cli.install.clients_by_clients", clients=", ".join(sorted(explicit)))

    present = inst.present_targets(home)
    if present:
        return present, t("cli.install.clients_auto", clients=", ".join(sorted(present)))
    return present, t("cli.install.clients_auto_none")


def _install_options(
    args: argparse.Namespace,
    targets: set[str],
    skip_codex_mcp: bool = False,
    agent_names: frozenset[str] = frozenset(),
):
    from . import install as inst

    home = Path(args.home).expanduser() if args.home else Path.home()
    components = {c for c in _ALL_COMPONENTS if getattr(args, c.replace("-", "_"))}
    return inst.Options(
        home=home,
        components=components,
        targets=targets,
        python_exe=args.python or inst.default_python(),
        enable_read_hook=getattr(args, "enable_read_hook", False),
        mcp_mode=getattr(args, "mcp_mode", "stdio"),
        base_url=getattr(args, "base_url", None),
        api_key_env=getattr(args, "api_key_env", False),
        web_token_env=getattr(args, "web_token_env", None),
        pin_version=getattr(args, "pin_version", None),
        # El HOME simulado apaga el camino por CLI, y no es una precaución teórica: `claude mcp
        # add-json --scope user` escribe SIEMPRE en el `~/.claude.json` del usuario real,
        # ignorando `--home`. Instalando duplicaba configuración; desinstalando la borraba.
        use_cli=not getattr(args, "no_client_cli", False) and not inst.is_simulated_home(home),
        skip_codex_mcp=skip_codex_mcp,
        codex_direct_tools=getattr(args, "codex_direct_tools", None),
        claude_delivery=getattr(args, "claude_delivery", None),
        disable_read_hook=getattr(args, "disable_read_hook", False),
        desktop=getattr(args, "desktop", False),
        agent_names=agent_names,
    )


#: `install --backend-kind`: what the entry declares in `LOCAL_DELEGATE_BACKEND_KIND`.
BACKEND_KINDS = ("auto", "llama-swap", "other")


def _provider_key(profile, dry_run: bool) -> tuple[str | None, int]:
    """La clave del proveedor: la del almacén (no se pide), la de la sesión o la de teclado.

    Devuelve `(clave_nueva_o_None, código)`: `None` con código 0 significa «no hay que guardar
    nada» (ya está en el almacén, `--dry-run` o un `custom` sin clave). La clave nunca se imprime.
    Solo se reutiliza la clave atada al host del perfil (T91, H1): la de otro host, o la vieja
    sin host, no sale hacia este proveedor y se pide la suya.
    """
    from . import keychain

    if keychain.bound_key(profile.base_url):
        print(t("install.provider.key_in_store"))
        return None, 0
    if keychain.read(keychain.API_KEY_SERVICE):
        print(t("install.provider.key_other_host", url=keychain.origin(profile.base_url)))
    session = keychain.usable(os.environ.get("LOCAL_DELEGATE_API_KEY"))
    if session:
        print(t("install.provider.key_from_env"))
        return session, 0
    if dry_run:
        print(t("install.provider.key_would_prompt", provider=profile.name))
        return None, 0
    if _has_terminal():
        typed = getpass.getpass(t("install.provider.key_prompt", provider=profile.name)).strip()
        if typed:
            return typed, 0
        if profile.needs_key:
            print(t("install.provider.key_empty"), file=sys.stderr)
            return None, 2
    elif profile.needs_key:
        print(t("install.provider.key_required", provider=profile.name), file=sys.stderr)
        return None, 2
    print(t("install.provider.key_none"))
    return None, 0


def _apply_provider(args: argparse.Namespace, opts, dry_run: bool) -> tuple[Any, int]:
    """`install --provider` (REQ-031): perfil, aviso de privacidad y clave, antes de escribir nada.

    Devuelve `(opciones, 0)` o `(None, código)`. La clave va solo al almacén del sistema.
    """
    from . import install as inst

    if opts.mcp_mode != "stdio":
        print(t("install.provider.http_mode"), file=sys.stderr)
        return None, 2
    chosen = {role: getattr(args, f"model_{role}", None) for role in providers.ROLES}
    try:
        profile = providers.resolve(args.provider, getattr(args, "base_url", None), chosen)
    except providers.ProviderError as exc:
        print(t(exc.key, **exc.values), file=sys.stderr)
        return None, 2
    print(t("install.provider.heading", provider=profile.name, url=profile.base_url))
    for role in providers.ROLES:
        if profile.models.get(role):
            print(t("install.provider.model_line", role=role, model=profile.models[role]))
    print(t(f"install.provider.privacy.{profile.privacy}", url=profile.base_url))
    key, code = _provider_key(profile, dry_run)
    if code:
        return None, code
    if dry_run:
        print(t("install.provider.catalog_dry_run"))
    else:
        from . import keychain

        known = key or keychain.bound_key(profile.base_url) or ""
        ids = providers.catalog_ids(cast(str, profile.base_url), known)
        if ids is None:
            print(t("install.provider.catalog_unreadable", provider=profile.name))
        else:
            lost = providers.missing_models(profile, ids)
            if lost:
                print(
                    t(
                        "install.provider.catalog_missing",
                        provider=profile.name,
                        models=", ".join(lost),
                    )
                )
            else:
                print(t("install.provider.catalog_ok", provider=profile.name))
    if key and inst.is_simulated_home(opts.home):
        print(t("install.provider.key_simulated"))
        key = None
    return (
        replace(
            opts,
            base_url=profile.base_url,
            extra_env=providers.client_env(profile),
            provider_key=key,
        ),
        0,
    )


def _has_terminal() -> bool:
    """True si se puede preguntar de verdad. Un stdin raro NO es una terminal."""
    try:
        return bool(sys.stdin) and sys.stdin.isatty()
    except (AttributeError, ValueError, OSError):
        # stdin cerrado, redirigido o un objeto sin `isatty` usable: no hay a quién preguntar.
        return False


def _talks_to_a_person() -> bool:
    """A terminal at both ends: somebody reads the questions and somebody answers them."""
    try:
        return _has_terminal() and sys.stdout.isatty()
    except (AttributeError, ValueError):
        return False


def _choose_agents(args: argparse.Namespace, home: Path) -> frozenset[str]:
    """Subagent files (``name.md``) the user picked (REQ-025); only those are written.

    The candidates are the agents with an explicit ``tools:`` that do not carry our tools and,
    since T92 (H3), the ones that already delegate and would change: they are listed too, marked,
    and are no longer rewritten unless picked. They are picked by ``--agent NAME`` (repeatable)
    or, on a terminal, from a numbered list; with no terminal and no ``--agent`` the candidates
    are listed and none is touched. A versioned file is warned about before anything is written,
    also with ``--agent`` (H10). Nothing is written here: the choice only feeds the plan.
    """
    from . import agents as agents_mod
    from . import i18n
    from . import install as inst

    language = i18n.lang()
    found = agents_mod.candidates(
        home / ".claude" / "agents", inst.skill_source(language), language
    )
    if not found:
        return frozenset()
    by_name = {path.stem: path for path in found}
    asked = list(getattr(args, "agent", None) or [])
    if asked:
        unknown = [name for name in asked if name not in by_name]
        if unknown:
            print(t("cli.install.agents.unknown", names=", ".join(unknown)))
        chosen = [by_name[name] for name in asked if name in by_name]
        versioned = [path.name for path in chosen if agents_mod.is_versioned(path)]
        if versioned:
            print(t("cli.install.agents.warn_versioned", names=", ".join(versioned)))
        return frozenset(path.name for path in chosen)
    print(t("cli.install.agents.candidates"))
    for number, path in enumerate(found, start=1):
        try:
            delegates = agents_mod.is_delegator(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError):
            delegates = False
        mark = f" {t('cli.install.agents.delegator_mark')}" if delegates else ""
        print(f"  {number}. {path.stem}{mark}")
    versioned = [path.name for path in found if agents_mod.is_versioned(path)]
    if versioned:
        print(t("cli.install.agents.warn_versioned", names=", ".join(versioned)))
    if args.dry_run or not _has_terminal():
        print(t("cli.install.agents.pick_hint"))
        return frozenset()
    try:
        answer = input(t("cli.install.agents.question")).strip().lower()
    except (EOFError, KeyboardInterrupt):
        print()
        answer = ""
    if answer in ("todos", "all", "a"):
        return frozenset(path.name for path in found)
    picked = set()
    for part in answer.replace(" ", "").split(","):
        if part.isdigit() and 1 <= int(part) <= len(found):
            picked.add(found[int(part) - 1].name)
    if not picked:
        print(t("cli.install.agents.none_picked"))
    return frozenset(picked)


def _codex_mcp_set_by_hand(results) -> str:
    """Ruta del `config.toml` con una entrada nuestra escrita a mano, o "" si no la hay.

    El `warn` de `scaffold.mcp_codex` significa exactamente eso: la sección existe **sin** los
    marcadores gestionados, o sea la escribió el usuario. Reemplazarla sin avisar es el fallo
    contra el que existe la regla de `unknown` en todo el registro.
    """
    from . import checks

    for check, result in results:
        if check.id == "scaffold.mcp_codex" and result.status == checks.WARN:
            return result.detail
    return ""


def _decide_on_foreign_codex(detail: str, args: argparse.Namespace) -> bool:
    """True si hay que SALTAR la escritura de la entrada MCP de Codex."""
    if getattr(args, "force_mcp_codex", False):
        print(t("cli.install.foreign_codex.notice", detail=detail))
        print(t("cli.install.foreign_codex.forced"))
        return False
    if args.dry_run:
        print(t("cli.install.foreign_codex.notice", detail=detail))
        print(t("cli.install.foreign_codex.dry_run"))
        return False
    if not _has_terminal():
        print(t("cli.install.foreign_codex.notice", detail=detail))
        print(t("cli.install.foreign_codex.no_terminal"))
        print(t("cli.install.foreign_codex.how_to_force"))
        return True
    print(t("cli.install.foreign_codex.notice", detail=detail))
    try:
        response = input(t("cli.install.foreign_codex.question")).strip().lower()
    except (EOFError, KeyboardInterrupt):
        print()
        response = ""
    if response in ("s", "si", "sí", "y", "yes"):
        return False
    print(t("cli.install.foreign_codex.kept"))
    return True


def _scaffold_report(home: Path, dry_run: bool) -> None:
    """Estado real tras escribir, con el mismo formato y los mismos checks que el doctor.

    Se recorre el registro **otra vez** a propósito: la primera pasada describe el sistema como
    estaba ANTES de escribir, y un reporte que use esos resultados diría lo contrario de lo que
    afirma. Es barato — estos dos grupos solo miran ficheros y el PATH.
    """
    from . import checks, doctor

    # `SKIP_PYPI` por el mismo motivo que el filtro por grupos: haber instalado unos hooks no es
    # motivo para salir a la red. La comprobación aparece igual en el reporte, como `[ -- ]`.
    results = checks.run_all(
        checks.Context(home=home, latest_release=checks.SKIP_PYPI), groups=_SCAFFOLD_GROUPS
    )
    print()
    if dry_run:
        print(t("cli.install.report.current_state"))
    else:
        print(t("cli.install.report.state_after"))
    print(doctor.status_legend())
    for group in _SCAFFOLD_GROUPS:
        print()
        print(doctor.group_heading(group))
        doctor._print_group(group, results)


def _explicit_clients(args: argparse.Namespace) -> bool:
    """Were clients named? `--target`, or `--clients` with something other than `auto`."""
    clients = getattr(args, "clients", None) or []
    return bool(getattr(args, "target", None)) or any(c != "auto" for c in clients)


def _shell_completion_request(args: argparse.Namespace, uninstall: bool) -> list[str]:
    """The `--shell-completion` values to act on; `[]` if none apply (REQ-023, REQ-032).

    In `uninstall`, besides, an **unrestricted** one removes completion from every shell. It is
    defined by the data, not by the shape of the options: the four components on, with no
    explicit clients. `--no-client-cli`, `--agents`, `--dry-run`, `--python` and `--home` are not
    restrictions.
    """
    requested = list(getattr(args, "shell_completion", None) or [])
    if requested or not uninstall:
        return requested
    components = all(getattr(args, name, True) for name in ("hooks", "skill", "memory", "mcp"))
    return ["auto"] if components and not _explicit_clients(args) else []


def _completion_exit(failures: int) -> int:
    if failures:
        print(t("cli.install.failures", n=failures), file=sys.stderr)
        return 1
    return 0


def _run_install(args: argparse.Namespace, uninstall: bool) -> int:
    from . import checks
    from . import install as inst

    home = Path(args.home).expanduser() if args.home else Path.home()
    # REQ-012/REQ-038: the Desktop bridge exists on Windows and macOS (Desktop has no Linux
    # build). Refused before anything is written.
    if getattr(args, "desktop", False) and sys.platform not in inst.DESKTOP_PLATFORMS:
        print(t("cli.install.desktop_not_windows", platform=sys.platform), file=sys.stderr)
        return 2
    # REQ-030, fixed order: 1) clients (an error exits with 2 without writing anything);
    # 2) language; 3) completion; 4) «no client» branch or the clients flow.
    try:
        targets, reason = _resolve_clients(args, home)
    except ValueError as exc:
        print(t("cli.error", detail=exc), file=sys.stderr)
        return 2

    print(t("cli.install.uninstalling" if uninstall else "cli.install.installing", home=home))
    shells = _shell_completion_request(args, uninstall)
    # `uninstall --shell-completion` without explicit clients only removes completion.
    completion_only = uninstall and bool(args.shell_completion) and not _explicit_clients(args)
    if not completion_only:
        print(t("cli.install.clients", reason=reason))

    completion_failures, completion_touched = 0, False
    if shells:
        lang = inst.plan_language(
            inst.Options(
                home=home,
                components=set(),
                targets=targets,
                python_exe=args.python or inst.default_python(),
            )
        ).lang
        if uninstall:
            plan = inst.plan_completion_uninstall(home, shells)
        else:
            plan = inst.plan_completion_install(home, shells, lang=lang)
        print()
        print(t("cli.install.completion.heading"))
        for note in plan.notes:
            print(f"  {note}")
        for warning in plan.warnings:
            print(f"  {warning}")
        if not plan.actions and uninstall:
            print(f"  {t('install.completion.nothing_to_uninstall')}")
        completion_failures = inst.apply(plan.actions, dry_run=args.dry_run)
        completion_touched = bool(plan.actions)
    elif not uninstall:
        # #765: completion already installed is kept at the package version, like the plugin (#758);
        # it is never installed in a shell that had none (that stays `--shell-completion`).
        from . import update as upd

        refresh = upd.plan_completion_refresh(upd.Options(home=home, dry_run=args.dry_run))
        if refresh:
            print()
            print(t("cli.install.completion.heading"))
            completion_failures = inst.apply(refresh, dry_run=args.dry_run)

    if completion_only:
        print()
        if args.dry_run:
            print(t("cli.install.dry_run"))
            return 0
        return _completion_exit(completion_failures)

    if not targets:
        # Con `auto` y ningún cliente, no hay nada que hacer y casi siempre significa un --home
        # equivocado. No es un error: no se escribe nada, se dice qué se buscó y se sigue.
        print()
        joiner = f" {t('cli.and')} "
        print(t("cli.install.no_client.searched", dirs=joiner.join(_CLIENT_DIR.values())))
        if completion_touched and not args.dry_run:
            key = "completion_removed" if uninstall else "completion_written"
            print(t(f"cli.install.no_client.{key}", home=home))
        else:
            print(t("cli.install.no_client.nothing_written", home=home))
        print(t("cli.install.no_client.hint"))
        _scaffold_report(home, dry_run=True)
        return _completion_exit(completion_failures)

    # Primera pasada del registro: para saber si hay configuración del usuario que no se puede
    # pisar sin preguntar. Solo hace falta cuando de verdad vamos a escribir la entrada de Codex.
    skip_codex_mcp = False
    if not uninstall and "codex" in targets and getattr(args, "mcp", True):
        detail = _codex_mcp_set_by_hand(
            checks.run_all(checks.Context(home=home), groups=("scaffold",))
        )
        if detail:
            skip_codex_mcp = _decide_on_foreign_codex(detail, args)

    agent_names: frozenset[str] = frozenset()
    if not uninstall and getattr(args, "agents", False) and "claude" in targets:
        agent_names = _choose_agents(
            args, Path(args.home).expanduser() if args.home else Path.home()
        )
    opts = _install_options(args, targets, skip_codex_mcp=skip_codex_mcp, agent_names=agent_names)
    if getattr(args, "provider", None) and not uninstall:
        opts, code = _apply_provider(args, opts, args.dry_run)
        if code:
            return code
    kind = getattr(args, "backend_kind", None)
    if kind and kind != "auto" and not uninstall:
        # T91, H3/H12: the declared kind wins over the profile's and over detection by host.
        opts = replace(opts, extra_env={**opts.extra_env, "LOCAL_DELEGATE_BACKEND_KIND": kind})
    if opts.codex_direct_tools is not None and (
        "codex" not in targets or skip_codex_mcp or "mcp" not in opts.components
    ):
        # #671: el flag solo cambia la entrada MCP de Codex; si no se escribe, que se sepa.
        print(t("cli.install.codex_direct_tools_ignored"))
    if not opts.components:
        if shells:
            # Completion already counts as something to do: it is not «no components» (REQ-030).
            print()
            if args.dry_run:
                # Same closing line as the other dry runs (SDD backlog-minor-leftovers, REQ-008).
                print(t("cli.install.dry_run"))
                return 0
            return _completion_exit(completion_failures)
        print(t("cli.install.no_component"), file=sys.stderr)
        return 2
    actions = inst.plan_uninstall(opts) if uninstall else inst.plan_install(opts)
    print(t("cli.install.components", components=", ".join(sorted(opts.components))))
    print()
    failures = inst.apply(actions, dry_run=args.dry_run) + completion_failures
    print()
    if args.dry_run:
        if not uninstall:
            _refresh_stale_daemon(opts.home, dry_run=True)
        print(t("cli.install.dry_run"))
        _scaffold_report(opts.home, dry_run=True)
        return 0
    if not uninstall and not failures:
        _refresh_install_stamp(opts.home, opts.data_dir)
        print(t("cli.install.done"))
        _warn_if_cli_not_on_path()
        _leave_daemon_up(opts)
    # El reporte va ANTES del código de salida, y también cuando algo falló: si una acción no
    # pudo escribir, saber qué quedó a medias es justo lo que hace falta para arreglarlo.
    # Es informativo y NO cambia el exit code — tras un install correcto quedan avisos legítimos
    # (el CLI fuera del PATH con `uvx`, un cliente ausente) y devolver 1 por eso rompería
    # cualquier script de instalación.
    _scaffold_report(opts.home, dry_run=False)
    if failures:
        print(t("cli.install.failures", n=failures), file=sys.stderr)
        return 1
    return 0


def _leave_daemon_up(opts) -> None:
    """Tras instalar en modo HTTP, el daemon tiene que existir: la entrada MCP apunta a él.

    Con `stdio` no se toca nada, porque ahí quien arranca el MCP es el propio cliente vía
    `uvx`. Y con un HOME simulado tampoco: se acaba de escribir en un árbol de pruebas, y
    reiniciar el servicio real de la máquina por eso sería un efecto sorpresa.
    """
    from . import update as upd

    if opts.mcp_mode != "http":
        # #769: with another mode the daemon is not started, but a service daemon that still serves
        # the previous version after the package moved is restarted, like `update` does.
        _refresh_stale_daemon(opts.home, dry_run=False)
        return
    update_opts = upd.Options(home=opts.home)
    if update_opts.simulated_home:
        print(t("cli.install.simulated_home"))
        return
    print()
    upd.restart_daemon(update_opts)


def _refresh_stale_daemon(home: Path, *, dry_run: bool) -> int:
    """#769: restarts the service daemon that serves another version than the package.

    Reuses `update.restart_daemon` through `update.plan_daemon_restart`; returns the failures.
    """
    from . import install as inst
    from . import update as upd

    actions = upd.plan_daemon_restart(upd.Options(home=home, dry_run=dry_run))
    if not actions:
        return 0
    print()
    return inst.apply(actions, dry_run=dry_run)


def _warn_if_cli_not_on_path() -> None:
    """Avisa si el comando que toda la documentación manda usar no existe en esta máquina.

    Pasa siempre que se instala con `uvx`, que es lo que recomienda el README: `uvx` monta un
    entorno efímero, corre el comando y lo borra. El andamiaje queda perfecto y `local-delegate
    doctor` —lo primero que dice la doc después de instalar— responde «command not found».
    Decirlo aquí es barato; que lo descubra el usuario, no.
    """
    from . import checks

    if shutil.which("local-delegate"):
        return
    print()
    print(t("cli.install.not_on_path.title"))
    print(t("cli.install.not_on_path.why"))
    print(t("cli.install.not_on_path.hint", hint=checks.cli_hint()))


def _update_options(args: argparse.Namespace):
    from . import update as upd

    return upd.Options(
        home=Path(args.home).expanduser() if args.home else Path.home(),
        dry_run=args.dry_run,
        version=args.version,
        restart_backend=args.restart_backend,
        no_restart=args.no_restart,
    )


def cmd_update(args: argparse.Namespace) -> int:
    from . import update as upd

    opts = _update_options(args)
    code = upd.run_update(opts)
    if code == 0 and not opts.dry_run:
        _refresh_install_stamp(opts.home, opts.data_dir)
    return code


def _refresh_install_stamp(home: Path, data_dir: Path | None) -> None:
    """REQ-071: a finished `install` or `update` stamps `install-state.json` with this version.

    Even when nothing in the configuration changed: otherwise `doctor` would keep showing the
    version that last wrote a piece. Never fails the command: the stamp is a note, not the work.
    """
    from . import install_state

    try:
        install_state.refresh_stamp(home, get_version(), data_dir)
    except OSError:
        # The stamp is only a note (see the docstring): a read-only home must not fail the command.
        return


def cmd_doctor(args: argparse.Namespace) -> int:
    """`doctor`, or with `--archive-legacy` only the archive of the old-named leftovers (REQ-072)."""
    if getattr(args, "archive_legacy", False):
        return _archive_legacy()
    return doctor.run_doctor(args)


def _archive_legacy() -> int:
    """Moves the old-named files whose new file exists to a dated folder; deletes nothing."""
    from datetime import datetime

    from . import config, legacy_names

    log_dir = Path(config.LOG_DIR)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    folder, moved, failed = legacy_names.archive_leftovers(log_dir, stamp=stamp)
    if not moved and not failed:
        print(t("doctor.archive_legacy.none", path=log_dir))
        return 0
    if moved:
        print(t("doctor.archive_legacy.moved", n=i18n.format_number(len(moved)), folder=folder))
        for path in moved:
            print(f"  {path.name}")
    if failed:
        print(
            t(
                "doctor.archive_legacy.failed",
                n=i18n.format_number(len(failed)),
                detail="; ".join(failed),
            ),
            file=sys.stderr,
        )
        return 1
    return 0


def cmd_service(args: argparse.Namespace) -> int:
    from . import service

    return getattr(service, args.service_command)()


def cmd_setup(args: argparse.Namespace) -> int:
    """`setup --detect` (read-only) and `setup --local` (REQ-035)."""
    import json

    from . import config
    from . import setup as setup_mod

    if args.engine:
        from . import setup_engine

        return setup_engine.run(args.engine, sys.stdin, sys.stdout, sys.stderr)
    others = (args.detect, args.json, args.local, args.dir, args.tier, args.dry_run, args.serve)
    if not any((*others, args.join, args.domain, args.key_env)) and _talks_to_a_person():
        from . import setup_wizard

        return setup_wizard.Wizard().run()
    if args.serve and args.join:
        print(t("cli.setup.exclusive"), file=sys.stderr)
        return 2
    if args.serve:
        return setup_mod.run_serve(
            setup_mod.ServeOptions(
                directory=Path(args.dir) if args.dir else Path(config.LOG_DIR) / "setup" / "serve",
                tier=args.tier or 24,
                tls=args.tls,
                domain=args.domain,
                dry_run=args.dry_run,
            )
        )
    if args.join:
        return setup_mod.run_join(
            setup_mod.JoinOptions(url=args.join, key_env=args.key_env, dry_run=args.dry_run)
        )
    if args.local:
        opts = setup_mod.LocalOptions(
            directory=Path(args.dir) if args.dir else Path(config.LOG_DIR) / "setup",
            tier=args.tier,
            dry_run=args.dry_run,
            call=setup_mod.backend_call,
        )
        return setup_mod.run_local(opts)
    detection = setup_mod.detect()
    if args.json:
        print(json.dumps(setup_mod.detection_json(detection), indent=2))
    else:
        print(setup_mod.detection_text(detection))
    return 0


def cmd_install(args: argparse.Namespace) -> int:
    return _run_install(args, uninstall=False)


def cmd_recompute_cost(args: argparse.Namespace) -> int:
    """`recompute-cost` (coste-api-y-cuota, REQ-070): escribe solo en el directorio de logs."""
    from . import config, json_state, recompute

    reset = args.reset_calibration
    claude_dir = Path(args.claude_dir) if args.claude_dir else Path.home() / ".claude"
    try:
        summary = recompute.run(claude_dir, config.LOG_DIR, reset=reset)
    except recompute.BusyError:
        print(t("cli.recompute_cost.busy", seconds=i18n.format_number(recompute.LOCK_TIMEOUT_S)))
        return 1
    except json_state.UnreadableStateError as e:
        # Nada se reescribió: no es «no se pudo escribir», y el mensaje lo dice.
        print(t("cli.recompute_cost.cannot_read", name=e.filename, reason=e.strerror))
        return 1
    except OSError as e:
        print(t("cli.recompute_cost.cannot_write", reason=e.strerror))
        return 1
    print(recompute.summary_text(summary))
    return 0


def _count_rows_by_window(log_dir: Path, windows) -> dict[str, int]:
    """Cuántas filas del log de uso estampa cada ventana (la primera por inicio, como `cost.merge`)."""
    import json

    from . import config

    counts: dict[str, int] = {}
    # Los mismos ficheros que lee el panel: los rotados por mes y el log de nombre fijo, si existe.
    paths = sorted(log_dir.glob("usage-*.jsonl"))
    fixed = config.usage_log()
    if fixed.is_file() and fixed.resolve() not in {r.resolve() for r in paths}:
        paths.append(fixed)
    for path in paths:
        try:
            lines = path.read_text(encoding="utf-8").splitlines()
        except OSError:
            continue
        for line in lines:
            try:
                row = json.loads(line)
            except ValueError:
                continue
            window = windows.find(row.get("ts")) if isinstance(row, dict) else None
            if window:
                counts[window] = counts.get(window, 0) + 1
    return counts


def cmd_test_window(args: argparse.Namespace) -> int:
    """`test-window` (test-windows-out-of-metrics, REQ-006 a REQ-010): marca las pruebas en vivo."""
    import json

    from . import config
    from . import test_windows as tw

    log_dir = config.LOG_DIR
    action = args.test_window_command
    try:
        if action == "start":
            w = tw.start(log_dir, args.label or "")
            print(w.id)
            return 0
        if action == "stop":
            w = tw.stop(log_dir, args.id, at=args.at)
            print(
                t(
                    "cli.test_window.stopped",
                    id=w.id,
                    start=tw.format_instant(w.start),
                    end=tw.format_instant(cast(Any, w.end)),
                )
            )
            return 0
        if action == "remove":
            w = tw.remove(log_dir, args.id)
            print(t("cli.test_window.removed", id=w.id))
            return 0
        if action == "add":
            w, created = tw.add(log_dir, args.start, args.end, args.label or "")
            if created:
                print(t("cli.test_window.added", id=w.id))
            else:
                print(t("cli.test_window.already_there", id=w.id))
            return 0
    except tw.TestWindowError as e:
        print(f"test-window: {e}", file=sys.stderr)
        return 2

    windows = tw.load(log_dir)
    rows = _count_rows_by_window(log_dir, windows)
    if args.json:
        data = {
            "file": str(tw.path_for(log_dir)),
            "error": windows.error,
            "ignored": windows.ignored,
            "windows": [{**w.to_json(), "rows": rows.get(w.id, 0)} for w in windows.windows],
        }
        print(json.dumps(data, ensure_ascii=False, indent=2))
        return 0
    if windows.error:
        print(t("cli.test_window.unreadable", path=tw.path_for(log_dir), error=windows.error))
        return 0
    if not windows.windows:
        print(t("cli.test_window.none"))
    for w in windows.windows:
        end = tw.format_instant(w.end) if w.end is not None else t("cli.test_window.open")
        label = f"  {w.label}" if w.label else ""
        print(
            t(
                "cli.test_window.row",
                id=w.id,
                start=tw.format_instant(w.start),
                end=end,
                rows=i18n.format_number(rows.get(w.id, 0)),
                label=label,
            )
        )
    if windows.ignored:
        print(t("cli.test_window.ignored", n=windows.ignored))
    return 0


def _add_test_window_parser(sub) -> None:
    tw_parser = sub.add_parser(
        "test-window",
        help=t("cli.help.test_window"),
    )
    twsub = tw_parser.add_subparsers(dest="test_window_command", required=True)
    start = twsub.add_parser("start", help=t("cli.help.test_window.start"))
    start.add_argument("--label", default="", help=t("cli.help.test_window.label"))
    stop = twsub.add_parser("stop", help=t("cli.help.test_window.stop"))
    stop.add_argument("id", nargs="?", default=None, help=t("cli.help.test_window.stop.id"))
    stop.add_argument(
        "--at", default=None, metavar="INSTANT", help=t("cli.help.test_window.stop.at")
    )
    remove = twsub.add_parser("remove", help=t("cli.help.test_window.remove"))
    remove.add_argument("id", help=t("cli.help.test_window.remove.id"))
    add = twsub.add_parser("add", help=t("cli.help.test_window.add"))
    add.add_argument("start", help=t("cli.help.test_window.add.start"))
    add.add_argument("end", help=t("cli.help.test_window.add.end"))
    add.add_argument("--label", default="", help=t("cli.help.test_window.label"))
    lst = twsub.add_parser("list", help=t("cli.help.test_window.list"))
    lst.add_argument("--json", action="store_true", help=t("cli.help.json"))
    tw_parser.set_defaults(func=cmd_test_window)


#: Rejection codes of `set`/`unset`/`reset` with a CLI text of their own: the text of
#: `common.json` describes what a tool does with a bad entry ("it is removed"), not a refused
#: command. The `file_*` codes keep the common text, which already reads as a refusal.
_BACKEND_PARAMS_REFUSALS = frozenset(
    {"unknown_role", "unknown_key", "reserved_key", "deferred_key", "bad_type", "out_of_range"}
)


def _backend_params_refused(action: str, warnings) -> int:
    """Print why `set`/`unset`/`reset` left the file untouched: role, key and code, never a value."""
    from . import backend_params as bp

    for warning in warnings:
        if warning.code == "thinking_without_budget":
            key = "cli.backend_params.refused.thinking_" + ("set" if action == "set" else "unset")
            reason = t(key, role=warning.role)
        elif warning.code in _BACKEND_PARAMS_REFUSALS:
            reason = t(
                "cli.backend_params.refused." + warning.code, role=warning.role, key=warning.key
            )
        else:
            reason = bp.warning_text(warning)
        print(t("cli.backend_params.refused", reason=reason), file=sys.stderr)
    return 2


def _backend_params_show(as_json: bool) -> int:
    import json

    from . import backend_params as bp

    rows = bp.report()
    file = bp.path()
    if as_json:
        data = {
            "file": str(file),
            "roles": [
                {
                    "role": row.role,
                    "params": [
                        {"key": key, "value": value, "source": row.source.get(key, bp.SOURCE_FILE)}
                        for key, value in row.values.items()
                    ],
                    "warnings": [{"code": w.code, "key": w.key} for w in row.warnings],
                }
                for row in rows
            ],
        }
        print(json.dumps(data, ensure_ascii=False, indent=2))
        return 0
    print(t("cli.backend_params.file", path=file))
    shown = [row for row in rows if row.values or row.warnings]
    if not shown:
        print(t("cli.backend_params.none"))
        return 0
    for row in shown:
        print(row.role or t("cli.backend_params.general"))
        for key, value in row.values.items():
            source = t("cli.backend_params.source." + row.source.get(key, bp.SOURCE_FILE))
            print(
                t(
                    "cli.backend_params.row",
                    key=key,
                    value=bp.format_param_value(value),
                    source=source,
                )
            )
        for warning in row.warnings:
            print(t("cli.backend_params.warning", detail=bp.warning_text(warning)))
    return 0


def cmd_backend_params(args: argparse.Namespace) -> int:
    """`backend-params` (SDD backend-extra-params, T8): per-role parameters sent to the backend.

    `show` paints the file path and, per role, the effective values with their source and
    warnings. `set`, `unset` and `reset` validate before writing: a rejection exits 2, names role,
    key and reason (never the value) and leaves the file untouched. A context warning of `set`
    (REQ-023) does not refuse: the file is written and the exit code is 0.
    """
    from . import backend_params as bp

    action = args.backend_params_command
    if action == "show":
        return _backend_params_show(args.json)
    if action == "set":
        ok, _code, warnings = bp.set_value(args.role, args.key, args.value)
    elif action == "unset":
        ok, _code, warnings = bp.unset(args.role, args.key)
    else:
        ok, _code, warnings = bp.reset(args.role)
    if not ok:
        return _backend_params_refused(action, warnings)
    file = bp.path()
    if action == "set":
        print(t("cli.backend_params.saved", role=args.role, key=args.key, path=file))
    elif action == "unset":
        print(t("cli.backend_params.removed", role=args.role, key=args.key, path=file))
    elif args.role is not None:
        print(t("cli.backend_params.reset_role", role=args.role, path=file))
    else:
        print(t("cli.backend_params.reset_all", path=file))
    for warning in warnings:
        print(t("cli.backend_params.warning", detail=bp.warning_text(warning)), file=sys.stderr)
    return 0


def _add_backend_params_parser(sub) -> None:
    from . import backend_params as bp

    # `completion_values` only feeds the completion scripts (REQ-005); without `choices=`, an
    # unknown role or key keeps its catalog message instead of an argparse error.
    roles = tuple(bp.ROLES)
    keys = tuple(bp.ALLOWED_KEYS)
    bp_parser = sub.add_parser("backend-params", help=t("cli.help.backend_params"))
    commands = bp_parser.add_subparsers(dest="backend_params_command", required=True)
    show = commands.add_parser("show", help=t("cli.help.backend_params.show"))
    show.add_argument("--json", action="store_true", help=t("cli.help.json"))
    set_ = commands.add_parser("set", help=t("cli.help.backend_params.set"))
    set_.add_argument("role", help=t("cli.help.backend_params.role")).completion_values = roles
    set_.add_argument("key", help=t("cli.help.backend_params.key")).completion_values = keys
    set_.add_argument("value", help=t("cli.help.backend_params.value"))
    unset = commands.add_parser("unset", help=t("cli.help.backend_params.unset"))
    unset.add_argument("role", help=t("cli.help.backend_params.role")).completion_values = roles
    unset.add_argument("key", help=t("cli.help.backend_params.key")).completion_values = keys
    reset = commands.add_parser("reset", help=t("cli.help.backend_params.reset"))
    reset.add_argument(
        "role", nargs="?", default=None, help=t("cli.help.backend_params.reset.role")
    ).completion_values = roles
    bp_parser.set_defaults(func=cmd_backend_params)


def cmd_completion(args: argparse.Namespace) -> int:
    """Prints the completion script of a shell (SDD cli-completion, REQ-001).

    Raw UTF-8 bytes with LF on `stdout.buffer` on every platform: a text stream would turn the
    line ends into CRLF on Windows, and a carriage return breaks bash and zsh.
    """
    sys.stdout.buffer.write(completion.render(args.shell).encode("utf-8"))
    sys.stdout.buffer.flush()
    return 0


def _add_completion_parser(sub) -> None:
    parser = sub.add_parser(
        "completion",
        help=t("cli.help.completion"),
        description=t("cli.help.completion._description"),
    )
    parser.add_argument("shell", choices=completion.SHELLS, help=t("cli.help.completion.shell"))
    parser.set_defaults(func=cmd_completion)


def cmd_uninstall(args: argparse.Namespace) -> int:
    return _run_install(args, uninstall=True)


def _print_breakdown(
    title: str,
    total_gb: float,
    breakdown: list[lc.GroupContribution],
    estimates: dict[str, lc.ResourceEstimate],
    budget_gb: float,
    margin_gb: float,
) -> None:
    budget = budget_gb - margin_gb
    print(f"--- {title} ---")
    print(
        t(
            "cli.budget.available",
            budget=i18n.format_number(budget_gb, 2),
            margin=i18n.format_number(margin_gb, 2),
            available=i18n.format_number(budget, 2),
        )
    )
    print()
    for gc in breakdown:
        mode = t("cli.budget.mode.swap" if gc.swap else "cli.budget.mode.together")
        print(
            t(
                "cli.budget.group",
                group=gc.group,
                mode=mode,
                gb=i18n.format_number(gc.contribution_gb, 2),
            )
        )
        for m in gc.members:
            est = estimates.get(m)
            if est is None or est.error:
                error = est.error if est else t("cli.budget.no_estimate")
                print(t("cli.budget.member_error", model=m, error=error))
            else:
                print(
                    t(
                        "cli.budget.member",
                        model=m,
                        gb=i18n.format_number(est.gb, 2),
                        method=est.method,
                        detail=est.detail,
                    )
                )
    print()
    print(t("cli.budget.worst_case", title=title, gb=i18n.format_number(total_gb, 2)))


def _estimate_all(
    groups: dict, models: dict, overrides: dict[str, float], estimator
) -> dict[str, lc.ResourceEstimate]:
    member_ids: set[str] = set()
    for g in groups.values():
        if isinstance(g, dict):
            member_ids.update(g.get("members", []))
    estimates: dict[str, lc.ResourceEstimate] = {}
    for mid in member_ids:
        entry = models.get(mid)
        if entry is None:
            estimates[mid] = lc.ResourceEstimate(
                mid, 0.0, "error", "", error=t("cli.budget.model_not_in_models", model=mid)
            )
            continue
        estimates[mid] = estimator(mid, entry, override_gb=overrides.get(mid))
    return estimates


def _ungrouped_models(groups: dict, models: dict) -> list[str]:
    """Modelos invocables que el presupuesto de groups dejaría fuera."""
    grouped: set[str] = set()
    for group in groups.values():
        if isinstance(group, dict):
            grouped.update(m for m in group.get("members", []) if isinstance(m, str))
    return sorted(set(models) - grouped)


def _reject_ungrouped(groups: dict, models: dict, allow: bool) -> bool:
    ungrouped = _ungrouped_models(groups, models)
    if not ungrouped:
        return False
    detail = t("cli.budget.ungrouped", models=", ".join(ungrouped))
    print(t("cli.warning" if allow else "cli.error", detail=detail), file=sys.stderr)
    if not allow:
        print(t("cli.budget.ungrouped_hint"), file=sys.stderr)
    return not allow


def _check_budget(
    label: str,
    groups: dict,
    models: dict,
    overrides: dict[str, float],
    estimator,
    budget_gb: float,
    margin_gb: float,
) -> tuple[bool, list[str]]:
    """Corre un chequeo de presupuesto (VRAM o RAM), imprime el desglose, y avisa el resultado.

    Devuelve (cabe, errores). 'cabe' es False también si hubo errores de estimación (no se
    puede afirmar que cabe sin poder estimar todos los miembros).
    """
    estimates = _estimate_all(groups, models, overrides, estimator)
    total_gb, breakdown = lc.worst_case_gb(groups, estimates)
    _print_breakdown(label, total_gb, breakdown, estimates, budget_gb, margin_gb)
    errored = sorted(m for m, e in estimates.items() if e.error)
    if errored:
        print()
        print(
            t("cli.budget.cannot_estimate", label=label, models=", ".join(errored)),
            file=sys.stderr,
        )
        return False, errored
    budget = budget_gb - margin_gb
    print()
    if total_gb > budget:
        print(
            t(
                "cli.budget.does_not_fit",
                label=label,
                total=i18n.format_number(total_gb, 2),
                available=i18n.format_number(budget, 2),
            )
        )
        return False, []
    print(t("cli.budget.fits", label=label, extra=i18n.format_number(budget - total_gb, 2)))
    return True, []


def cmd_check_llamaswap(args: argparse.Namespace) -> int:
    config_path = Path(args.config)
    try:
        data = lc.load_config(config_path)
    except RuntimeError as e:
        print(t("cli.error", detail=e), file=sys.stderr)
        return 2

    groups = data.get("groups")
    if not groups:
        print(t("cli.check_llamaswap.no_groups", path=config_path), file=sys.stderr)
        return 2

    models = data.get("models", {})
    if _reject_ungrouped(groups, models, args.allow_ungrouped):
        return 2
    vram_ok, vram_errors = _check_budget(
        "VRAM", groups, models, {}, lc.estimate_model_vram, args.vram_gb, args.margin_gb
    )
    if vram_errors:
        return 2

    ram_ok = True
    if args.ram_gb is not None:
        print()
        ram_ok, ram_errors = _check_budget(
            "RAM", groups, models, {}, lc.estimate_model_ram, args.ram_gb, args.ram_margin_gb
        )
        if ram_errors:
            return 2

    return 0 if (vram_ok and ram_ok) else 1


def _parse_add_model(spec: str) -> tuple[str, str, float | None]:
    if "=" not in spec:
        raise argparse.ArgumentTypeError(t("cli.init_llamaswap.bad_add_model", spec=repr(spec)))
    model_id, rest = spec.split("=", 1)
    if ":" in rest:
        path_part, vram_part = rest.rsplit(":", 1)
        try:
            return model_id, path_part, float(vram_part)
        except ValueError:
            pass  # el ':' era parte de la ruta (p. ej. 'C:\...'), no un sufijo de VRAM
    return model_id, rest, None


def cmd_init_llamaswap(args: argparse.Namespace) -> int:
    resident = [m.strip() for m in args.resident.split(",") if m.strip()]
    swap = [m.strip() for m in args.swap.split(",") if m.strip()]
    if not resident and not swap:
        print(t("cli.init_llamaswap.needs_resident_or_swap"), file=sys.stderr)
        return 2
    overlap = set(resident) & set(swap)
    if overlap:
        print(
            t("cli.init_llamaswap.overlap", models=", ".join(sorted(overlap))),
            file=sys.stderr,
        )
        return 2

    config_path = Path(args.config)
    out_path = Path(args.out) if args.out else config_path
    try:
        data = lc.load_config(config_path)
    except RuntimeError as e:
        print(t("cli.error", detail=e), file=sys.stderr)
        return 2
    models = data.setdefault("models", {})

    overrides: dict[str, float] = {}
    for spec in args.add_model or []:
        model_id, gguf_path, vram = _parse_add_model(spec)
        if model_id in models:
            print(
                t("cli.init_llamaswap.model_exists", model=model_id, path=config_path),
                file=sys.stderr,
            )
            return 2
        models[model_id] = {
            "cmd": f"{args.server_exe} --port ${{PORT}} --host 127.0.0.1 --model {gguf_path} -ngl 99"
        }
        if vram is not None:
            overrides[model_id] = vram

    missing = sorted(m for m in resident + swap if m not in models)
    if missing:
        print(t("cli.init_llamaswap.missing_models", models=", ".join(missing)), file=sys.stderr)
        return 2

    for m in resident:
        models[m]["ttl"] = args.ttl_resident
    for m in swap:
        models[m]["ttl"] = args.ttl_swap

    groups: dict[str, dict] = {}
    if resident:
        groups["resident"] = {
            "persistent": True,
            "swap": False,
            "exclusive": False,
            "members": resident,
        }
    if swap:
        groups["swap"] = {"swap": True, "exclusive": False, "members": swap}
    if _reject_ungrouped(groups, models, args.allow_ungrouped):
        print(t("cli.init_llamaswap.nothing_written"), file=sys.stderr)
        return 2
    data["groups"] = groups

    # #898: persistir las métricas de actividad de llama-swap en SQLite (si no, son in-memory y
    # se pierden al reiniciar). Habilita el panel "Rendimiento del backend" del dashboard.
    if args.store_path:
        data["store"] = {"path": args.store_path}

    vram_ok, vram_errors = _check_budget(
        "VRAM", groups, models, overrides, lc.estimate_model_vram, args.vram_gb, args.margin_gb
    )
    if vram_errors:
        print(t("cli.init_llamaswap.nothing_written"), file=sys.stderr)
        return 2

    ram_ok = True
    if args.ram_gb is not None:
        print()
        ram_ok, ram_errors = _check_budget(
            "RAM", groups, models, overrides, lc.estimate_model_ram, args.ram_gb, args.ram_margin_gb
        )
        if ram_errors:
            print(t("cli.init_llamaswap.nothing_written"), file=sys.stderr)
            return 2

    if not (vram_ok and ram_ok):
        print()
        print(t("cli.init_llamaswap.does_not_fit"))
        return 1

    if args.dry_run:
        print()
        print(t("cli.init_llamaswap.dry_run"))
        print()
        print(lc.dump_config_str(data))
        return 0

    if out_path.exists() and not args.force:
        print()
        print(
            t("cli.init_llamaswap.out_exists", path=out_path),
            file=sys.stderr,
        )
        return 2
    if out_path.exists() and args.force:
        # REQ-035: la copia lleva fecha y no pisa ninguna anterior, como la de `residency`.
        from . import residency

        backup = residency.dated_copy(out_path)
        print()
        print(f"backup: {backup}")

    lc.dump_config(data, out_path)
    print(t("cli.written", path=out_path))
    return 0


# --- llamaswap residency (T11: REQ-029 a REQ-033, REQ-038; T13: REQ-034, REQ-039) -------------
#
# Antes de escribir, la comprobación previa de REQ-034 (delegaciones propias, peticiones en vuelo
# de cualquier cliente, modelos en `/running`): por el daemon, que tiene la key; si no responde,
# directo con la key del shell; si tampoco, «no se sabe». Con `--now` se escribe igual. La vigía de
# la recarga se abre ANTES de escribir y dice cuál de las cuatro salidas hubo.


def _daemon_target() -> tuple[str, int, dict[str, str]]:
    """Host, puerto y cabecera con que el CLI pregunta al daemon: los mismos que usa `doctor`.

    Función aparte para que la suite la apunte a un puerto muerto (`conftest.real_daemon_down`).
    """
    from . import checks, daemon_client

    host, port = checks.daemon_host_port()
    return host, port, daemon_client.proven_headers(host, port)


def _daemon_url(target: tuple[str, int, dict[str, str]] | None = None) -> str:
    from . import config

    host, port, _header = target or _daemon_target()
    return config.http_base(host, port)


def _daemon_path(answer=None) -> Path | None:
    """La config que usa el daemon, por su endpoint de REQ-039. `None` si no contesta.

    Con `answer` (lo que ya devolvió `_daemon_status`) no se vuelve a preguntar: una escritura sin
    `--config` hace UNA sola consulta del estado, que sirve para la ruta y para las negativas.
    """
    status, _why = answer if answer is not None else _daemon_status()
    if status is None or not status.config_path:
        return None
    return Path(status.config_path)


def _config_path(args: argparse.Namespace):
    """`(ruta, respuesta del daemon)`: `--config`, si no `LLAMASWAP_CONFIG`, si no la del daemon.

    La respuesta del daemon solo viene si hubo que preguntarle; la reutiliza la escritura.
    """
    from . import config

    if args.config:
        return Path(args.config), None
    from_env = config.llamaswap_config_path()
    if from_env:
        return Path(from_env).expanduser(), None
    answer = _daemon_status()
    return _daemon_path(answer), answer


def _pairs(values: list[str], option: str, kind) -> dict[str, float]:
    pair_items = {}
    for value in values:
        model, same, figure = value.partition("=")
        try:
            if not same or not model:
                raise ValueError
            pair_items[model.strip()] = kind(figure.strip().replace(",", "."))
        except ValueError:
            raise ValueError(
                t("cli.residency.bad_pair", option=option, value=repr(value))
            ) from None
    return pair_items


def _daemon_status():
    """`(estado, por qué no)` preguntando al daemon (REQ-039, punto 1), con plazo propio.

    El plazo importa: con el limitador de hilos del daemon agotado, la conexión se acepta y la
    respuesta no llega nunca, y el CLI no puede quedarse colgado esperando (T13). Y no son 2 s:
    con llama-swap caído el daemon tarda ~2,1 s en saberlo (un puerto cerrado en Windows).
    """
    import httpx2

    from . import llamaswap_api

    target = _daemon_target()
    try:
        response = httpx2.get(
            f"{_daemon_url(target)}/api/llamaswap/status",
            headers=target[2],
            timeout=llamaswap_api.CLI_TO_DAEMON,
            trust_env=False,
        )
    except httpx2.TimeoutException:
        return None, t("cli.daemon.timeout")
    except httpx2.HTTPError:
        return None, t("cli.daemon.no_answer")
    if response.status_code != 200:
        return None, t("cli.daemon.status_code", code=response.status_code)
    try:
        return llamaswap_api.Status.from_json(response.json()), ""
    except (ValueError, llamaswap_api.QueryError):
        return None, t("cli.daemon.bad_status")


def _llamaswap_status(daemon_answer=None):
    """REQ-039: `(origen, estado, por qué no se sabe)`. Por el daemon; si no responde, directo
    contra llama-swap con la key del shell; si tampoco, «no se sabe». Nunca pide la key."""
    from . import llamaswap_api, server, token_source

    status, why = daemon_answer if daemon_answer is not None else _daemon_status()
    if status is not None:
        return "daemon", status, ""
    if not token_source.api_key():
        return "", None, t("cli.residency.no_credential", why=why)
    status = llamaswap_api.query_status(
        llamaswap_api.local_backend(), own_delegations=len(server.inflight_snapshot())
    )
    if status.llamaswap == llamaswap_api.STATE_UNKNOWN:
        return "", None, t("cli.residency.llamaswap_does_not_say", why=why, detail=status.detail)
    return "direct", status, ""


def _daemon_watch(watch_id: str):
    """Espera la salida de una vigía abierta en el daemon, preguntando cada medio segundo."""
    import time

    import httpx2

    from . import llamaswap_api

    target = _daemon_target()
    deadline = time.monotonic() + llamaswap_api.WATCH_TOTAL_S + 5
    while time.monotonic() < deadline:
        try:
            response = httpx2.get(
                f"{_daemon_url(target)}/api/llamaswap/watch/{watch_id}",
                headers=target[2],
                timeout=llamaswap_api.CLI_TO_DAEMON,
                trust_env=False,
            )
            data = response.json() if response.status_code == 200 else {}
        except (httpx2.HTTPError, ValueError):
            data = {}
        outcome = data.get("outcome") if isinstance(data, dict) else None
        if outcome in llamaswap_api.OUTCOMES:
            return outcome, str(data.get("line") or "")
        time.sleep(llamaswap_api.WATCH_POLL_S)
    return llamaswap_api.UNRESOLVED, t("cli.watch.late")


def _open_watch(origin: str, why: str):
    """Abre la vigía ANTES de escribir (REQ-034). `(esperar, abandonar, por qué no)`.

    `esperar()` devuelve `(salida, línea de llama-swap)`; `abandonar()` la suelta sin esperar (no
    se llegó a escribir). Sin vigía, los dos son `None` y el tercero dice por qué.
    """
    import httpx2

    from . import llamaswap_api

    if origin == "daemon":
        target = _daemon_target()
        try:
            response = httpx2.post(
                f"{_daemon_url(target)}/api/llamaswap/watch",
                headers=target[2],
                timeout=llamaswap_api.CLI_TO_DAEMON_WATCH,
                trust_env=False,
            )
            data = response.json()
        except (httpx2.HTTPError, ValueError) as e:
            return None, None, t("cli.watch.daemon_did_not_open", reason=type(e).__name__)
        watch_id = data.get("id") if isinstance(data, dict) else None
        if response.status_code != 200 or not isinstance(watch_id, str):
            error = data.get("error") if isinstance(data, dict) else None
            return (
                None,
                None,
                t("cli.watch.daemon_did_not_open", reason=error or response.status_code),
            )
        # En el daemon, una vigía abandonada acaba sola («no vigila» a los 10 s, o lo que vea).
        return (lambda: _daemon_watch(watch_id)), (lambda: None), ""
    if origin == "direct":
        watcher = llamaswap_api.Watcher(llamaswap_api.local_backend())
        try:
            watcher.open()
        except (llamaswap_api.QueryError, httpx2.HTTPError) as e:
            return None, None, t("cli.watch.could_not_open", reason=e or type(e).__name__)
        return (lambda: (watcher.wait(), watcher.line)), watcher.close, ""
    return None, None, why


def _restore_after_rejection(path: Path, previous: bytes) -> Path:
    """REQ-034, «rechazó»: vuelve a la config que sigue corriendo, por el camino de REQ-038 (valida
    la copia, copia el fichero actual y reemplaza de forma atómica). Devuelve la copia del
    rechazado, para que no se pierda."""
    from . import residency

    residency.validate_copy(previous)
    rejected_copy = residency.dated_copy(path)
    residency.atomic_replace(path, previous)
    return rejected_copy


def _report_outcome(outcome: str, line: str, path: Path, previous: bytes, status, origin) -> int:
    """El mensaje de cada una de las cuatro salidas de REQ-034 (y de «sin resolver»)."""
    from . import llamaswap_api, residency

    text = llamaswap_api.outcome_text(outcome)
    if outcome == llamaswap_api.RELOADED:
        print(t("cli.outcome.reloaded", outcome=text, line=line))
        return 0
    if outcome == llamaswap_api.REJECTED:
        print(t("cli.outcome.rejected", outcome=text, line=line), file=sys.stderr)
        print(t("cli.outcome.restoring"), file=sys.stderr)
        # La segunda recarga también se vigila: se abre antes de restaurar, como la primera.
        wait_again, abandon_again, why_not = _open_watch(origin, "")
        try:
            rejected_copy = _restore_after_rejection(path, previous)
        except (residency.ResidencyError, OSError) as e:
            if abandon_again is not None:
                abandon_again()
            print(t("cli.outcome.restore_failed", error=e), file=sys.stderr)
            return 1
        print(t("cli.outcome.restored", path=path, copy=rejected_copy), file=sys.stderr)
        if wait_again is None:
            print(t("cli.outcome.restored_unconfirmed", reason=why_not))
            return 1
        outcome_again, line_again = wait_again()
        print(
            t(
                "cli.outcome.restored_reload",
                outcome=llamaswap_api.outcome_text(outcome_again),
                line=line_again,
            ),
            file=sys.stderr,
        )
        return 1
    if outcome == llamaswap_api.NOT_WATCHING:
        message = t("cli.outcome.not_watching", outcome=text, line=line)
        if status is not None and status.autostart and not status.watch_config:
            message += t("cli.outcome.not_watching_hint")
        print(message)
        return 0
    if outcome == llamaswap_api.DOWN:
        print(t("cli.outcome.down", outcome=text, line=line))
        return 0
    print(t("cli.outcome.other", outcome=text, line=line))
    return 0


def _write_residency(
    args: argparse.Namespace, path: Path, new: bytes, original: bytes, daemon_answer=None
) -> int:
    """Escribe `new` si el fichero sigue siendo `original` (los bytes sobre los que se decidió).

    Antes, las negativas de REQ-034 (salvo `--now`) y la vigía, que se abre ANTES de comparar el
    fichero: abrirla tarda (hasta 8 s por el daemon) y comparar antes dejaría una ventana en la que
    un cambio ajeno se pisaría. Sin vigía tampoco se escribe, salvo `--now`: no se escribe a ciegas.
    T2 (d) midió que una recarga de v255 corta las peticiones en curso aunque su modelo no cambie
    (502 a los ~1,8 s): el aviso no se suaviza y la negativa se queda.
    """
    from . import llamaswap_api, residency

    origin, status, why = _llamaswap_status(daemon_answer)
    if status is None:
        reasons = [t("cli.residency.unknown_delegations", why=why)]
    else:
        reasons = llamaswap_api.refusals(status)
    if reasons and not args.now:
        print(t("cli.residency.refused", reasons="; ".join(reasons)), file=sys.stderr)
        return 2
    wait, abandon, why_no_watch = _open_watch(origin, why)
    if wait is None and not args.now:
        print(t("cli.residency.cannot_watch", reason=why_no_watch), file=sys.stderr)
        return 2
    # Actualización perdida: si alguien cambió el fichero desde que se leyó, escribir pisaría su
    # cambio con una edición calculada sobre los bytes viejos. Se compara tras abrir la vigía.
    current = path.read_bytes()
    if current != original:
        if abandon is not None:
            abandon()
        print(t("cli.error", detail=t("cli.residency.changed_during_edit")), file=sys.stderr)
        return 2
    print(t("cli.residency.about_to_reload"))
    copy = residency.dated_copy(path, current)
    residency.atomic_replace(path, new)
    print(t("cli.copy", path=copy))
    print(t("cli.written", path=path))
    if reasons:
        print(t("cli.residency.written_with_now", reasons="; ".join(reasons)))
    if wait is None:
        print(t("cli.residency.reload_unconfirmed", reason=why_no_watch))
        return 0
    print(
        t("cli.residency.waiting", seconds=i18n.format_number(llamaswap_api.WATCH_TOTAL_S)),
        flush=True,
    )
    outcome, line = wait()
    return _report_outcome(outcome, line, path, current, status, origin)


def cmd_llamaswap_residency(args: argparse.Namespace) -> int:
    from . import residency, topology

    path, daemon_answer = _config_path(args)
    if path is None:
        print(t("cli.residency.unknown_config"), file=sys.stderr)
        return 2
    try:
        ttls = {m: int(s) for m, s in _pairs(args.ttl, "--ttl", int).items()}
        model_vram = _pairs(args.vram_model, "--vram-model", float)
    except ValueError as e:
        print(t("cli.error", detail=e), file=sys.stderr)
        return 2
    if (args.pin or args.restore) and ttls:
        print(t("cli.residency.ttl_with_pin_or_restore"), file=sys.stderr)
        return 2
    try:
        if args.restore:
            copy = Path(args.restore).read_bytes()
            residency.validate_copy(copy)
            original = path.read_bytes()
            if args.dry_run:
                print(t("cli.residency.dry_run_restore", path=args.restore))
                print("\n".join(residency.hidden_diff(original, copy)))
                return 0
            return _write_residency(args, path, copy, original, daemon_answer)
        loaded_one = residency.load(path)
        snapshot = loaded_one.snapshot
        if isinstance(snapshot, topology.NoTopology):
            detail = f": {snapshot.detail}" if snapshot.detail else ""
            print(
                t(
                    "cli.residency.unreadable",
                    reason=topology.reason_text(snapshot.reason),
                    detail=detail,
                ),
                file=sys.stderr,
            )
            return 2
        warning = ""
        if args.none:
            changes = residency.plan_none(loaded_one.data, snapshot, ttls, args.group)
        elif args.pin:
            if args.vram_gb is None:
                print(t("cli.residency.pin_needs_vram"), file=sys.stderr)
                return 2
            changes, warning = residency.plan_pin(
                loaded_one.data, snapshot, args.pin, args.vram_gb, args.reserve_gb, model_vram
            )
        elif ttls:
            changes = residency.plan_ttl(ttls, loaded_one.data, snapshot)
        else:
            print(residency.view(snapshot, loaded_one.data).text())
            return 0
        if not changes:
            print(t("cli.residency.nothing_to_change"))
            return 0
        new, diff = residency.edit_with_diff(loaded_one.original, changes)
    except residency.ResidencyError as e:
        print(t("cli.error", detail=e), file=sys.stderr)
        return 2
    except OSError as e:
        print(t("cli.error", detail=e), file=sys.stderr)
        return 2
    if warning:
        print(t("cli.warning", detail=warning))
    if args.dry_run:
        print(t("cli.residency.dry_run"))
        print("\n".join(diff))
        return 0
    try:
        return _write_residency(args, path, new, loaded_one.original, daemon_answer)
    except (residency.ResidencyError, OSError) as e:
        print(t("cli.error", detail=e), file=sys.stderr)
        return 2


def _add_llamaswap_parser(sub) -> None:
    llamaswap = sub.add_parser(
        "llamaswap",
        help=t("cli.help.llamaswap"),
    )
    lsub = llamaswap.add_subparsers(dest="llamaswap_command", required=True)
    res = lsub.add_parser(
        "residency",
        help=t("cli.help.llamaswap.residency"),
        description=t("cli.help.llamaswap.residency._description"),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    res.add_argument("--config", default=None, help=t("cli.help.llamaswap.residency.config"))
    action = res.add_mutually_exclusive_group()
    action.add_argument(
        "--none",
        action="store_true",
        help=t("cli.help.llamaswap.residency.none"),
    )
    action.add_argument(
        "--pin",
        metavar="MODEL",
        default=None,
        help=t("cli.help.llamaswap.residency.pin"),
    )
    action.add_argument(
        "--restore", metavar="BAK", default=None, help=t("cli.help.llamaswap.residency.restore")
    )
    res.add_argument(
        "--ttl",
        action="append",
        default=[],
        metavar="MODEL=SECONDS",
        help=t("cli.help.llamaswap.residency.ttl"),
    )
    res.add_argument("--group", default=None, help=t("cli.help.llamaswap.residency.group"))
    res.add_argument(
        "--vram-gb", type=float, default=None, help=t("cli.help.llamaswap.residency.vram_gb")
    )
    res.add_argument(
        "--reserve-gb",
        type=float,
        default=2.0,
        help=t("cli.help.llamaswap.residency.reserve_gb"),
    )
    res.add_argument(
        "--vram-model",
        action="append",
        default=[],
        metavar="ID=GiB",
        help=t("cli.help.llamaswap.residency.vram_model"),
    )
    res.add_argument(
        "--dry-run", action="store_true", help=t("cli.help.llamaswap.residency.dry_run")
    )
    res.add_argument(
        "--now",
        action="store_true",
        help=t("cli.help.llamaswap.residency.now"),
    )
    res.set_defaults(func=cmd_llamaswap_residency)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="local-delegate",
        description=t("cli.help._description"),
    )
    # `local-delegate --version` salía con código 2 y un `usage`: el parser raíz exigía subcomando
    # y no exponía la bandera, así que la única forma de saber qué versión estaba instalada era
    # preguntarle a `pip`/`uv`. En un proyecto donde dos checks del diagnóstico comparan la versión
    # instalada con la publicada, que el propio binario no supiera decir la suya era el hueco raro.
    #
    # Sale de `version.get_version()`, la misma fuente que el handshake `initialize` del MCP y que
    # `__version__`: tres canales públicos que no pueden discrepar porque solo hay un dato. Ese
    # módulo es hoja a propósito — `cli` importando `server` cerraría un ciclo, porque
    # `server.main()` importa `cli` en cuanto hay argumentos.
    parser.add_argument(
        "--version",
        action="version",
        version=f"local-delegate {get_version()}",
        help=t("cli.help.version"),
    )

    sub = parser.add_subparsers(dest="command", required=True)

    benchmark.add_parser(sub)

    check = sub.add_parser(
        "check-llamaswap",
        help=t("cli.help.check_llamaswap"),
    )
    check.add_argument("--config", required=True, help=t("cli.help.check_llamaswap.config"))
    check.add_argument(
        "--vram-gb", required=True, type=float, help=t("cli.help.llamaswap_budget.vram_gb")
    )
    check.add_argument(
        "--margin-gb",
        type=float,
        default=1.5,
        help=t("cli.help.llamaswap_budget.margin_gb"),
    )
    check.add_argument(
        "--ram-gb",
        type=float,
        default=None,
        help=t("cli.help.llamaswap_budget.ram_gb"),
    )
    check.add_argument(
        "--ram-margin-gb",
        type=float,
        default=2.0,
        help=t("cli.help.llamaswap_budget.ram_margin_gb"),
    )
    check.add_argument(
        "--allow-ungrouped",
        action="store_true",
        help=t("cli.help.check_llamaswap.allow_ungrouped"),
    )
    check.set_defaults(func=cmd_check_llamaswap)

    init = sub.add_parser(
        "init-llamaswap",
        help=t("cli.help.init_llamaswap"),
    )
    init.add_argument(
        "--config",
        required=True,
        help=t("cli.help.init_llamaswap.config"),
    )
    init.add_argument("--out", help=t("cli.help.init_llamaswap.out"))
    init.add_argument(
        "--resident",
        default="",
        help=t("cli.help.init_llamaswap.resident"),
    )
    init.add_argument("--swap", default="", help=t("cli.help.init_llamaswap.swap"))
    init.add_argument(
        "--add-model",
        action="append",
        metavar=t("cli.help.init_llamaswap.add_model_metavar"),
        help=t("cli.help.init_llamaswap.add_model"),
    )
    init.add_argument(
        "--server-exe",
        default="llama-server",
        help=t("cli.help.init_llamaswap.server_exe"),
    )
    init.add_argument(
        "--ttl-resident",
        type=int,
        default=0,
        help=t("cli.help.init_llamaswap.ttl_resident"),
    )
    init.add_argument(
        "--ttl-swap", type=int, default=300, help=t("cli.help.init_llamaswap.ttl_swap")
    )
    init.add_argument(
        "--vram-gb", required=True, type=float, help=t("cli.help.llamaswap_budget.vram_gb")
    )
    init.add_argument(
        "--margin-gb",
        type=float,
        default=1.5,
        help=t("cli.help.llamaswap_budget.margin_gb"),
    )
    init.add_argument(
        "--ram-gb",
        type=float,
        default=None,
        help=t("cli.help.llamaswap_budget.ram_gb"),
    )
    init.add_argument(
        "--ram-margin-gb",
        type=float,
        default=2.0,
        help=t("cli.help.llamaswap_budget.ram_margin_gb"),
    )
    init.add_argument(
        "--store-path",
        default=None,
        help=t("cli.help.init_llamaswap.store_path"),
    )
    init.add_argument(
        "--force",
        action="store_true",
        help=t("cli.help.init_llamaswap.force"),
    )
    init.add_argument("--dry-run", action="store_true", help=t("cli.help.init_llamaswap.dry_run"))
    init.add_argument(
        "--allow-ungrouped",
        action="store_true",
        help=t("cli.help.init_llamaswap.allow_ungrouped"),
    )
    init.set_defaults(func=cmd_init_llamaswap)

    _add_llamaswap_parser(sub)

    doc = sub.add_parser(
        "doctor",
        help=t("cli.help.doctor"),
    )
    doc.add_argument(
        "--config",
        default=None,
        help=t("cli.help.doctor.config"),
    )
    doc.add_argument(
        "--online",
        action="store_true",
        help=t("cli.help.doctor.online"),
    )
    doc.add_argument(
        "--home",
        default=None,
        help=t("cli.help.doctor.home"),
    )
    doc.add_argument(
        "--archive-legacy",
        action="store_true",
        help=t("doctor.help.archive_legacy"),
    )
    doc.set_defaults(func=cmd_doctor)

    serve = sub.add_parser(
        "serve",
        help=t("cli.help.serve"),
    )
    serve.add_argument("--host", default=None, help=t("cli.help.serve.host"))
    serve.add_argument("--port", type=int, default=None, help=t("cli.help.serve.port"))
    serve.add_argument(
        "--log-level",
        choices=("critical", "error", "warning", "info", "debug"),
        default="warning",
        help=t("cli.help.serve.log_level"),
    )
    serve.set_defaults(func=cmd_serve)

    recalc = sub.add_parser(
        "recompute-cost",
        help=t("cli.help.recompute_cost"),
    )
    _add_recompute_cost_args(recalc)
    recalc.set_defaults(func=cmd_recompute_cost)

    _add_test_window_parser(sub)
    _add_backend_params_parser(sub)
    cli_tools.add_parsers(sub)

    _add_install_parsers(sub)
    _add_completion_parser(sub)
    _add_extension_parsers(sub)
    return parser


def _add_extension_parsers(sub) -> None:
    """The subcommands of the extensions (REQ-016), after the core's: a name of the core is the
    core's. One that cannot be built still exists and says so, and the rest of the CLI works."""
    loaded = extensions.load()
    for command in loaded.registry.commands:
        if command.name in sub.choices:
            loaded.record_failure(command.extension, "command", ValueError(command.name))
            detail = t(
                "extensions.cli.name_taken", extension=command.extension, command=command.name
            )
            print(t("cli.error", detail=detail), file=sys.stderr)
            continue
        parser = sub.add_parser(
            command.name, help=t("extensions.cli.help", extension=command.extension)
        )
        try:
            command.configure(parser)
            parser.set_defaults(func=command.run)
        except (Exception, SystemExit) as exc:
            loaded.record_failure(command.extension, "command", exc)
            parser.set_defaults(func=_broken_command(command, exc))


def _broken_command(command: extensions.Command, error: BaseException):
    detail = t(
        "extensions.cli.broken",
        extension=command.extension,
        command=command.name,
        cause=type(error).__name__,
    )

    def run_broken(_args: argparse.Namespace) -> int:
        print(t("cli.error", detail=detail), file=sys.stderr)
        return 1

    return run_broken


def _add_recompute_cost_args(p: argparse.ArgumentParser) -> None:
    p.add_argument(
        "--reset-calibration",
        choices=("five_hour", "seven_day"),
        default=None,
        help=t("cli.help.recompute_cost.reset_calibration"),
    )
    p.add_argument(
        "--claude-dir",
        default=None,
        help=t("cli.help.recompute_cost.claude_dir"),
    )


def _add_common_install_args(p: argparse.ArgumentParser) -> None:
    p.add_argument(
        "--clients",
        action="append",
        choices=("auto", "claude", "codex", "opencode"),
        default=None,
        help=t("cli.help.install_common.clients"),
    )
    p.add_argument(
        "--target",
        action="append",
        choices=("claude", "codex", "opencode", "all"),
        default=None,
        help=t("cli.help.install_common.target"),
    )
    p.add_argument("--home", default=None, help=t("cli.help.install_common.home"))
    p.add_argument("--dry-run", action="store_true", help=t("cli.help.install_common.dry_run"))
    p.add_argument(
        "--python",
        default=None,
        help=t("cli.help.install_common.python"),
    )
    p.add_argument(
        "--no-hooks", dest="hooks", action="store_false", help=t("cli.help.install_common.no_hooks")
    )
    p.add_argument(
        "--no-skill",
        dest="skill",
        action="store_false",
        help=t("cli.help.install_common.no_skill"),
    )
    p.add_argument(
        "--no-memory",
        dest="memory",
        action="store_false",
        help=t("cli.help.install_common.no_memory"),
    )
    p.add_argument(
        "--no-mcp",
        dest="mcp",
        action="store_false",
        help=t("cli.help.install_common.no_mcp"),
    )
    # El único componente que se pide, en vez de excluirse: los subagentes son ficheros del
    # usuario, no andamiaje nuestro, así que tocarlos sin que lo pida sería el mismo error que
    # el viejo `--target all` creando `~/.codex/` en máquinas sin Codex.
    p.add_argument(
        "--agents",
        dest="agents",
        action="store_true",
        help=t("cli.help.install_common.agents"),
    )
    p.add_argument(
        "--agent",
        action="append",
        metavar="NAME",
        help=t("cli.help.install_common.agent"),
    )
    p.add_argument(
        "--no-client-cli",
        action="store_true",
        help=t("cli.help.install_common.no_client_cli"),
    )
    p.set_defaults(hooks=True, skill=True, memory=True, mcp=True)


def _add_install_parsers(sub) -> None:
    install = sub.add_parser(
        "install",
        help=t("cli.help.install"),
        description=t("cli.help.install._description"),
    )
    _add_common_install_args(install)
    read_switch = install.add_mutually_exclusive_group()
    read_switch.add_argument(
        "--enable-read-hook",
        action="store_true",
        help=t("cli.help.install.enable_read_hook"),
    )
    read_switch.add_argument(
        "--disable-read-hook",
        action="store_true",
        help=t("cli.help.install.disable_read_hook"),
    )
    install.add_argument(
        "--claude-delivery",
        choices=("plugin", "settings"),
        default=None,
        help=t("cli.help.install.claude_delivery"),
    )
    install.add_argument(
        "--desktop",
        action="store_true",
        help=t("cli.help.install.desktop"),
    )
    install.add_argument(
        "--mcp-mode",
        choices=("stdio", "http"),
        default="stdio",
        help=t("cli.help.install.mcp_mode"),
    )
    install.add_argument(
        "--base-url",
        default=None,
        help=t("cli.help.install.base_url"),
    )
    install.add_argument(
        "--backend-kind",
        choices=BACKEND_KINDS,
        default=None,
        help=t("cli.help.install.backend_kind"),
    )
    install.add_argument(
        "--provider",
        choices=providers.PROVIDER_NAMES,
        default=None,
        help=t("cli.help.install.provider"),
    )
    for _role in providers.ROLES:
        install.add_argument(
            f"--model-{_role}",
            dest=f"model_{_role}",
            default=None,
            metavar="ID",
            help=t("cli.help.install.model", role=_role),
        )
    install.add_argument(
        "--api-key-env",
        action="store_true",
        help=t("cli.help.install.api_key_env"),
    )
    # Tres estados, y el de no pasar ninguno conserva la cabecera que ya tuviera cada cliente:
    # reinstalar sin el flag la borraba y dejaba al cliente en 401 contra un daemon con token.
    token = install.add_mutually_exclusive_group()
    token.add_argument(
        "--web-token-env",
        dest="web_token_env",
        action="store_const",
        const=True,
        default=None,
        help=t("cli.help.install.web_token_env"),
    )
    token.add_argument(
        "--no-web-token-env",
        dest="web_token_env",
        action="store_const",
        const=False,
        help=t("cli.help.install.no_web_token_env"),
    )
    install.add_argument(
        "--pin-version",
        default=None,
        help=t("cli.help.install.pin_version"),
    )
    install.add_argument(
        "--force-mcp-codex",
        action="store_true",
        help=t("cli.help.install.force_mcp_codex"),
    )
    # #671: tres estados; sin ninguno se conserva lo que tuviera la tabla de Codex.
    direct = install.add_mutually_exclusive_group()
    direct.add_argument(
        "--codex-direct-tools",
        dest="codex_direct_tools",
        action="store_const",
        const=True,
        default=None,
        help=t("cli.help.install.codex_direct_tools"),
    )
    direct.add_argument(
        "--no-codex-direct-tools",
        dest="codex_direct_tools",
        action="store_const",
        const=False,
        help=t("cli.help.install.no_codex_direct_tools"),
    )
    _add_shell_completion_arg(install, t("cli.help.install.shell_completion"))
    install.set_defaults(func=cmd_install)

    upd = sub.add_parser(
        "update",
        help=t("cli.help.update"),
        description=t("cli.help.update._description"),
    )
    upd.add_argument("--dry-run", action="store_true", help=t("cli.help.install_common.dry_run"))
    upd.add_argument("--home", default=None, help=t("cli.help.install_common.home"))
    upd.add_argument(
        "--version",
        default=None,
        help=t("cli.help.update.version"),
    )
    upd.add_argument(
        "--restart-backend",
        action="store_true",
        help=t("cli.help.update.restart_backend"),
    )
    upd.add_argument("--no-restart", action="store_true", help=t("cli.help.update.no_restart"))
    upd.set_defaults(func=cmd_update)

    service_parser = sub.add_parser("service", help=t("cli.help.service"))
    service_sub = service_parser.add_subparsers(dest="service_command", required=True)
    service_sub.add_parser("install", help=t("cli.help.service.install"))
    service_sub.add_parser("uninstall", help=t("cli.help.service.uninstall"))
    service_sub.add_parser("status", help=t("cli.help.service.status"))
    service_sub.add_parser("start", help=t("cli.help.service.start"))
    service_sub.add_parser("stop", help=t("cli.help.service.stop"))
    service_parser.set_defaults(func=cmd_service)

    setup_parser = sub.add_parser("setup", help=t("cli.help.setup"))
    setup_parser.add_argument("--detect", action="store_true", help=t("cli.help.setup.detect"))
    setup_parser.add_argument(
        "--engine",
        choices=("detect", "plan", "apply", "verify"),
        default=None,
        help=t("cli.help.setup.engine"),
    )
    setup_parser.add_argument("--json", action="store_true", help=t("cli.help.setup.json"))
    setup_parser.add_argument("--local", action="store_true", help=t("cli.help.setup.local"))
    setup_parser.add_argument("--dir", default=None, help=t("cli.help.setup.dir"))
    setup_parser.add_argument(
        "--tier", type=int, choices=(8, 12, 16, 24, 48), default=None, help=t("cli.help.setup.tier")
    )
    setup_parser.add_argument("--dry-run", action="store_true", help=t("cli.help.setup.dry_run"))
    setup_parser.add_argument("--serve", action="store_true", help=t("cli.help.setup.serve"))
    setup_parser.add_argument("--join", default=None, metavar="URL", help=t("cli.help.setup.join"))
    setup_parser.add_argument(
        "--tls", choices=("tailscale", "caddy"), default="tailscale", help=t("cli.help.setup.tls")
    )
    setup_parser.add_argument("--domain", default=None, help=t("cli.help.setup.domain"))
    setup_parser.add_argument("--key-env", default=None, help=t("cli.help.setup.key_env"))
    setup_parser.set_defaults(func=cmd_setup)

    uninstall = sub.add_parser(
        "uninstall",
        help=t("cli.help.uninstall"),
    )
    _add_common_install_args(uninstall)
    _add_shell_completion_arg(uninstall, t("cli.help.uninstall.shell_completion"))
    uninstall.set_defaults(func=cmd_uninstall)

    # REQ-012: what the Claude Desktop entry written by `install --desktop` runs.
    bridge = sub.add_parser("desktop-bridge", help=t("cli.help.desktop_bridge"))
    bridge.add_argument("--url", default=None, help=t("cli.help.desktop_bridge.url"))
    bridge.set_defaults(func=cmd_desktop_bridge)

    # REQ-030 (T84): what the `headersHelper` of Claude Code's HTTP entry runs.
    token = sub.add_parser("token", help=t("cli.help.token"))
    token.add_argument("--header", action="store_true", help=t("cli.help.token.header"))
    token.set_defaults(func=cmd_token)

    panel = sub.add_parser("panel", help=t("cli.help.panel"))
    panel.set_defaults(func=cmd_panel)

    # REQ-027 (T25): the general switch, the same file for every installed client.
    switch_on = sub.add_parser("on", help=t("cli.help.switch.on"))
    switch_on.set_defaults(func=cmd_switch_on)
    switch_off = sub.add_parser("off", help=t("cli.help.switch.off"))
    switch_off.set_defaults(func=cmd_switch_off)


def cmd_switch_on(args: argparse.Namespace) -> int:
    """`on`: deletes the switch file; hooks, mod and server delegate again in every client."""
    from . import switch

    target, changed = switch.turn_on()
    print(t("cli.switch.on.done" if changed else "cli.switch.on.already", path=target))
    if switch.plugin_disabled():
        print(t("cli.switch.on.plugin_disabled"))
    return 0


def cmd_switch_off(args: argparse.Namespace) -> int:
    """`off`: writes the switch file; nothing delegates until `on`, in any client."""
    from . import switch

    target, changed = switch.turn_off()
    print(t("cli.switch.off.done" if changed else "cli.switch.off.already", path=target))
    return 0


def cmd_panel(args: argparse.Namespace) -> int:
    """`panel`: opens the panel in the browser with the session started (REQ-010)."""
    import webbrowser

    from . import config, daemon_client, panel_link, port_identity

    host, port = config.reachable_host(config.WEB_HOST), config.WEB_PORT
    base = config.http_base(host, port)
    # The daemon, or the web of a session that works by stdio: whoever has the port and the token.
    token = daemon_client.proven_token(base)
    if not token:
        state, _none = port_identity.identify(base, [])
        message = "no_token" if state == port_identity.OTHER else "not_running"
        print(t(f"cli.panel.{message}", url=base), file=sys.stderr)
        return 1
    if not config.WEB_SESSION_SECONDS:
        print(t("cli.panel.sessions_off", url=base), file=sys.stderr)
        return 1
    try:
        path = panel_link.write_page(base, token)
    except OSError as exc:
        print(t("cli.panel.write_failed", reason=exc.strerror or exc), file=sys.stderr)
        return 1
    print(t("cli.panel.opened", url=base, path=path))
    webbrowser.open(path.as_uri())
    return 0


def cmd_token(args: argparse.Namespace) -> int:
    """`token --header`: the header JSON from the system store on stdout, and nothing else.

    Without a token it exits 1 and prints nothing at all: whatever it printed would go to the
    client's header parser, and the token is never echoed anywhere else.
    """
    if not args.header:
        print(t("cli.token.header_required"), file=sys.stderr)
        return 2
    from . import token_source

    output = token_source.header_helper_output()
    if output is None:
        return 1
    sys.stdout.write(output)
    sys.stdout.flush()
    return 0


def cmd_desktop_bridge(args: argparse.Namespace) -> int:
    # Imported here: the bridge pulls the HTTP client, which no other command needs.
    from . import desktop_bridge

    return desktop_bridge.main(["--url", args.url] if args.url else [])


def _add_shell_completion_arg(p: argparse.ArgumentParser, help_text: str) -> None:
    """`--shell-completion [shell]` (REQ-023): repeatable like `--clients`, never in `update`."""
    p.add_argument(
        "--shell-completion",
        nargs="?",
        const="auto",
        action="append",
        choices=("auto", *completion.SHELLS),
        default=None,
        help=help_text,
    )


@contextlib.contextmanager
def _argparse_in_language() -> Iterator[None]:
    """El armazón de argparse («usage:», «options:», sus errores) en el idioma vigente (D8).

    argparse busca `_` y `ngettext` en su propio módulo cada vez que los usa, así que basta con
    cambiarlos ahí. Se devuelven a su sitio al salir, pase lo que pase: la suite corre en un
    solo proceso y, sin restaurarlos, el argparse de los scripts y de otros tests quedaría en el
    idioma del último `run()`, según el orden en que `xdist` reparta los tests.
    """
    # `argparse` keeps its translation hooks as module attributes the stubs do not declare.
    argparse_module: Any = argparse
    saved = (argparse_module._, argparse_module.ngettext)
    argparse_module._, argparse_module.ngettext = i18n.argparse_gettext, i18n.argparse_ngettext
    try:
        yield
    finally:
        argparse_module._, argparse_module.ngettext = saved


def _reject_retired_names(argv: list[str]) -> int | None:
    """2 si `argv` usa un nombre del CLI retirado con sucesor; `None` si no (REQ-008).

    Va antes de construir el parser para dar un error que nombra el sucesor en lugar del
    «invalid choice» de argparse. Solo mira **retirados**: un alias vigente funciona con aviso y
    nunca se rechaza. El subcomando se busca en el primer token que no empieza por `-` (así
    `--label <nombre viejo>` no dispara) y la opción en los tokens anteriores a `--`, sola o con
    `=valor`.
    """
    from . import deprecation_notices, deprecations

    retired = [e for e in deprecations.cli_entries() if e.is_retired]
    if not retired:
        return None
    command = next((token for token in argv if not token.startswith("-")), None)
    options = argv[: argv.index("--")] if "--" in argv else argv
    for entry in retired:
        if deprecations.effective_kind(entry) == "cli_command":
            hit = command == entry.old
        else:
            hit = any(tok == entry.old or tok.startswith(f"{entry.old}=") for tok in options)
        if hit:
            detail = deprecation_notices.warning_text(entry)
            print(t("cli.error", detail=detail), file=sys.stderr)
            return 2
    return None


def _fix_stream_errors() -> None:
    """Una tubería o fichero cp1252 no debe tumbar la CLI con `UnicodeEncodeError` (#743).

    Solo toca un flujo cuya codificación no es UTF-8, y solo cambia `errors`: la codificación y la
    consola interactiva quedan como estaban.
    """
    for stream in (sys.stdout, sys.stderr):
        encoding = (getattr(stream, "encoding", None) or "").lower().replace("_", "-")
        if encoding in ("utf-8", "utf8") or not hasattr(stream, "reconfigure"):
            continue
        with contextlib.suppress(ValueError, OSError):
            cast(Any, stream).reconfigure(errors="replace")


#: Subcommands that delegate on their own account, to check the product (REQ-075). Not
#: `summarize`, `commit-msg` or `lint-summary`: those are the user's real use.
_SELF_DIAGNOSTIC_COMMANDS = frozenset({"doctor", "benchmark", "check-llamaswap", "setup"})


def _is_self_diagnostic(args: argparse.Namespace) -> bool:
    command = getattr(args, "command", None)
    if command == "setup":
        return bool(getattr(args, "detect", False))
    return command in _SELF_DIAGNOSTIC_COMMANDS


def run(argv: list[str]) -> int:
    _fix_stream_errors()
    with _argparse_in_language():
        rejected = _reject_retired_names(argv)
        if rejected is not None:
            return rejected
        args = build_parser().parse_args(argv)
        if _is_self_diagnostic(args):
            with clients.as_client(clients.CLI_CLIENT):
                return args.func(args)
        return args.func(args)
