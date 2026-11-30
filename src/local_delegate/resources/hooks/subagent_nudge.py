#!/usr/bin/env python3
"""Hook PreToolUse sobre `Agent`: anade al `prompt` del subagente un paso para usar las `local_*` (T76).

El recordatorio de `SubagentStart` llega como contexto, y un subagente con una tarea concreta lo
ignora (26 `Grep` y 16 `Read` y 0 `local_*` en dos revisores). Un paso dentro del propio prompt de la
tarea pesa mas. Claude Code permite reescribir los argumentos de una tool antes de ejecutarla con
`hookSpecificOutput.updatedInput`, que REEMPLAZA la entrada entera (de ahi que se devuelva con todos
sus campos). Fuente: https://code.claude.com/docs/en/hooks.md, «PreToolUse decision control».

No devuelve `permissionDecision`: un `allow` saltaria el permiso del usuario. Por eso en modo `auto`
(donde un `updatedInput` sin decision puede denegarse) no se empuja. No empuja tampoco a un agente de
lista cerrada sin `local_*` ni a un prompt que ya nombra las tools (`hook_common.nudge_skip_reason`).

Se apaga con `LD_HOOK_SUBAGENT_NUDGE=0`, y con la delegacion apagada (`hook_common.enabled`). Cada
decision deja una linea de telemetria `subagent_nudge` con el modo (`prompt`, `start_only` u `off`);
`record_call` pone el mismo modo en la fila del log de uso de las llamadas del subagente.

Solo aconseja: sale con 0 siempre, tambien con la entrada rota. Stdlib unicamente.
"""

from __future__ import annotations

import json
import sys

from hook_common import (
    NUDGE_OFF,
    NUDGE_PROMPT,
    NUDGE_START_ONLY,
    backend_down,
    enabled,
    nudge_enabled,
    nudge_skip_reason,
    nudged_input,
    record,
    utf8_stdio,
    version_de,
)

#: Huella de este script, como la de los demas hooks que escriben telemetria.
VERSION = version_de(__file__)


def main() -> None:
    utf8_stdio()
    if not enabled() or backend_down():
        return
    try:
        payload = json.loads(sys.stdin.buffer.read().decode("utf-8", "replace"))
    except (OSError, ValueError, AttributeError):
        return
    if not isinstance(payload, dict):
        return
    if not nudge_enabled():
        record("subagent_nudge", nudge=NUDGE_OFF, version=VERSION)
        return
    reason = nudge_skip_reason(payload)
    if reason is not None:
        record("subagent_nudge", nudge=NUDGE_START_ONLY, reason=reason, version=VERSION)
        return
    record("subagent_nudge", nudge=NUDGE_PROMPT, version=VERSION)
    print(
        json.dumps(
            {
                "hookSpecificOutput": {
                    "hookEventName": "PreToolUse",
                    "updatedInput": nudged_input(payload["tool_input"]),
                }
            },
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    try:
        main()
    except Exception:
        # Silencio intencionado: un empujon perdido no rompe nada; un hook que falla, si.
        pass
