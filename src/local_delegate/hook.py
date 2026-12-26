"""`python -I -m local_delegate.hook <nombre>`: la orden de cada hook del plugin (vía B de T0).

Este módulo es la red: **un hook sale siempre con 0**. Claude Code bloquea el prompt o la tool cuando
un hook sale con 2, así que ni un `sys.exit(2)` de dentro, ni una excepción, ni un import roto pueden
llegar a ese código. Con un paquete 0.39 este módulo no existe y Python sale con 1, que el motor
trata como error no bloqueante (medido en T0).

**The policy gate is the exception to «a failure lets the call through»** (REQ-019). It also exits
with 0, but if anything stops it (a broken import, `RecursionError`, `MemoryError`) it prints a fixed
denial, made with the standard library alone: see `denies_on_failure`. What this module cannot see is
its own absence (the interpreter is gone, the package does not load) or a client that cuts the hook.

The only other exit code is 1, when the dispatched target returns 1: a failed `classify` or
`record-read` of the read mod (they are not hooks of `hooks.json`), so the mod knows.

No importa nada del paquete al cargarse: el despacho (`hook_entry`) se importa dentro de la red.
"""

from __future__ import annotations

import os
import sys
from collections.abc import Callable

#: Type checkers take the name for true. At run time it is whatever `typing` says if something
#: already loaded it, and false otherwise: `typing` is never imported just to ask.
TYPE_CHECKING = getattr(sys.modules.get("typing"), "TYPE_CHECKING", False)
if TYPE_CHECKING:  # `typing` would be loaded in every call
    from typing import NoReturn

#: The gate alone (`hook_entry.POLICY_GATE`): it is registered only where a policy is in use.
POLICY_GATE = "policy-gate"
#: The hooks that ask the gate before their own work, registered with or without policies.
ASK_THE_GATE = frozenset({"codex-tool-guard", "mcp-read", "read", "shell"})
#: `policy_gate.POLICY_FILENAME`; a test keeps them the same.
POLICY_FILENAME = ".local-delegate-policy.toml"
#: The answer of `PreToolUse` that both Claude Code and Codex read. Ready made and in ASCII: it has to
#: come out with no memory, no catalogue of texts and any encoding.
DENIAL = (
    '{"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny", '
    '"permissionDecisionReason": "The local-delegate policy gate failed and the call is denied. '
    "Run `local-delegate doctor`. / La puerta de politica de local-delegate ha fallado y la llamada "
    'se deniega. Ejecuta `local-delegate doctor`."}}\n'
)


def policy_above(folder: str) -> bool:
    """Is there a policy file in `folder` or above it? One that cannot be looked at counts."""
    folder = os.path.abspath(folder)
    while True:
        try:
            os.lstat(os.path.join(folder, POLICY_FILENAME))
            return True
        except (FileNotFoundError, NotADirectoryError):
            pass  # not in this one
        except OSError:
            return True
        parent = os.path.dirname(folder)
        if parent == folder:
            return False
        folder = parent


def denies_on_failure(name: str) -> bool:
    """Must the hook `name` deny the call if it breaks before the gate answers? The gate alone,
    always; the hooks that ask it, which run without policies too, under a policy file."""
    if name == POLICY_GATE:
        return True
    try:
        return name in ASK_THE_GATE and policy_above(os.getcwd())
    except Exception:
        return True  # nobody can say that there is no policy file


def deny() -> None:
    """Prints `DENIAL`."""
    try:
        sys.stdout.write(DENIAL)
    except Exception:
        os.write(1, DENIAL.encode("ascii"))


def run(target: Callable[[], object], name: str = "") -> None:
    """Ejecuta `target` y termina el proceso (no vuelve nunca): con 1 si `target` devolvió 1, y con 0
    en cualquier otro caso, excepción o `SystemExit` incluidos. Nunca con 2.

    `name`: the hook, for `denies_on_failure`."""
    code, over = 0, False
    try:
        code = 1 if target() == 1 else 0
        over = True
    except KeyboardInterrupt:
        over = True  # the user stopped it: there is no answer to give
    finally:
        # Lo que sea que haya roto el hook no pasa de aquí, SystemExit(2) incluido: `_leave` acaba el
        # proceso, y un hook nunca bloquea por su código de salida.
        _leave(code, broken=not over and denies_on_failure(name))


def _leave(code: int, broken: bool) -> NoReturn:
    """Ends the process with `code`; a `broken` hook denies the call first."""
    if broken:
        deny()
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.flush()
        except (OSError, ValueError):
            # una tubería cerrada no cambia el código
            pass
    # `os._exit` y no `sys.exit`: al cerrar el intérprete, un flush fallido sobre una tubería rota
    # cambiaría el código de salida a 120.
    os._exit(code)


def run_hook(argv: list[str]) -> None:
    """Despacha `hook <nombre>` dentro de la red.

    The target goes by its name, as `python -m` takes this one: this module is the net that
    `hook_entry` and the Codex hooks stand on, and it depends on nothing of the package."""

    def dispatch() -> int:
        # `__import__` and not `importlib`, whose imports `-X importtime` does not list.
        return __import__("local_delegate.hook_entry", fromlist=["main"]).main(argv)

    run(dispatch, argv[0] if argv else "")


if __name__ == "__main__":
    run_hook(sys.argv[1:])
