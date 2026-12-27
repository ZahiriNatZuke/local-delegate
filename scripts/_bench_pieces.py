"""Las piezas de `local-delegate install --clients claude`, generadas por el paquete INSTALADO.

Lo lanza `_claude_bench.prepare` con el intérprete del entorno de `uv tool` y `-I`, para que el código
que corre sea el mismo que instala en la máquina de una persona:

    <python de uv tool> -I _bench_pieces.py <carpeta de salida>

No redirige el perfil: pide al instalador su plan con la carpeta de salida como `home` y ejecuta solo
las acciones que escriben ficheros ahí (skill y bloque de `CLAUDE.md`). El plugin y la entrada MCP no
se ejecutan: se copian y se leen de lo que el instalador le pasaría a `claude`.
"""

from __future__ import annotations

import json
import os
import shutil
import sys
from importlib import metadata
from pathlib import Path


def build(dest: Path) -> dict:
    """Writes `dest/{default,no_memory}/.claude` and `dest/plugin`; returns what else is needed."""
    from local_delegate import claude_plugin, install
    from local_delegate.resources.hooks import hook_common

    ld_bin = claude_plugin.resolve_ld_bin()
    if not ld_bin.path:
        raise SystemExit(f"not a `uv tool` install of local-delegate ({ld_bin.reason})")
    shutil.rmtree(dest, ignore_errors=True)
    entry: dict = {}
    language = ""
    for variant, components in (
        ("default", {"skill", "memory", "mcp"}),
        ("no_memory", {"skill", "mcp"}),
    ):
        options = install.Options(
            home=dest / variant,
            components=components,
            targets={"claude"},
            python_exe=sys.executable,
            use_cli=False,
            write_language=False,
            migrate_retired_names=False,
            policy_gate=False,
            # The language preference of the person, read from their data folder and not written.
            data_dir=hook_common._data_dir_of(os.environ),
        )
        language = install.plan_language(options).lang
        for action in install.plan_install(options):
            if action.kind in ("copy", "markdown"):
                action.run()
            elif action.kind == "mcp":
                entry = json.loads(action.literal)

    argv = claude_plugin.install_argv("claude", ld_bin.path, language)
    config = dict(argv[i + 1].split("=", 1) for i, word in enumerate(argv) if word == "--config")
    marketplace = claude_plugin.marketplace_dir()
    plugin = dest / "plugin"
    shutil.copytree(marketplace / claude_plugin.PLUGIN_NAME, plugin)
    if not (plugin / "register.js").is_file():
        raise SystemExit(f"the installed package has no built mod in {marketplace}")
    manifest = json.loads((plugin / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))
    return {
        "version": metadata.version("local-delegate-mcp"),
        "language": language,
        "options": config,
        "default_pinned": manifest["userConfig"]["pinned_tools"]["default"],
        "mcp_entry": entry,
        "marketplace": str(marketplace),
        "delegation_off": hook_common.delegation_off(),
    }


if __name__ == "__main__":
    print(json.dumps(build(Path(sys.argv[1]))))
