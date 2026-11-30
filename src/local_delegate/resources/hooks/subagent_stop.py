#!/usr/bin/env python3
"""Hook SubagentStop: dice cuántas llamadas `local_*` hizo el subagente que acaba de terminar (T22).

Un subagente que no delega gasta cuota sin que nadie lo vea: el hilo principal solo recibe su
resultado. Este hook cuenta en el transcript del subagente los usos de tools del MCP
`local-delegate` y avisa con una linea, tambien cuando son cero.

El canal es `systemMessage` (el campo comun de salida de un hook): SubagentStop no tiene un
`additionalContext` documentado, asi que el aviso lo ve quien mira la sesion y no esta garantizado
que llegue al modelo del hilo principal. Si la prueba en Claude Code (T29) muestra que no llega, el
mod lo hara sobre el resultado de `Agent` (REQ-022).

Solo avisa: no bloquea, no escribe telemetria y sale con 0 siempre, tambien con la entrada rota.
Sin dependencias (stdlib unicamente).
"""

from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

from hook_common import _session_transcript, enabled, hook_text, utf8_stdio

#: Prefijo de las tools del MCP: `mcp__local-delegate__local_summarize` -> `local_summarize`.
TOOL_PREFIX = "mcp__local-delegate__"
#: Tope de lectura del transcript: un subagente largo no puede retrasar el cierre de la sesion.
MAX_BYTES = 16 * 1024 * 1024
_TOP = 3


def transcript_of(payload: dict) -> Path | None:
    """El transcript del SUBAGENTE, o `None`: `agent_transcript_path` si viene; si no, el suyo
    derivado de la sesion (`<sesion>/subagents/agent-<agent_id>.jsonl`) solo si existe.

    T92, H2: nunca el del hilo principal. `_session_transcript` vuelve al principal cuando no
    encuentra el del subagente, y contar ahi diria las `local_*` de otro hilo como si fueran del
    subagente; sin el suyo, el hook calla."""
    raw = payload.get("agent_transcript_path")
    if isinstance(raw, str) and raw.strip():
        return Path(raw.strip())
    derived = _session_transcript(payload)
    main = payload.get("transcript_path")
    if derived is None or not isinstance(main, str) or derived == Path(main.strip()):
        return None
    return derived


def count_local_calls(path: Path) -> Counter:
    """Cuenta por nombre los `tool_use` de tools `local_*` del MCP en un transcript JSONL."""
    found: Counter = Counter()
    try:
        size = path.stat().st_size
        with path.open("rb") as handle:
            if size > MAX_BYTES:
                handle.seek(size - MAX_BYTES)
                handle.readline()  # la primera linea queda cortada
            for raw in handle:
                if TOOL_PREFIX.encode() not in raw:
                    continue
                try:
                    entry = json.loads(raw)
                except ValueError:
                    continue
                message = entry.get("message") if isinstance(entry, dict) else None
                content = message.get("content") if isinstance(message, dict) else None
                if not isinstance(content, list):
                    continue
                for block in content:
                    name = block.get("name") if isinstance(block, dict) else None
                    if (
                        isinstance(block, dict)
                        and block.get("type") == "tool_use"
                        and isinstance(name, str)
                        and name.startswith(TOOL_PREFIX + "local_")
                    ):
                        found[name[len(TOOL_PREFIX) :]] += 1
    except OSError:
        return Counter()
    return found


def notice(found: Counter) -> str:
    total = sum(found.values())
    if not total:
        return hook_text("subagent.stop.none")
    detail = ", ".join(f"{name} x{count}" for name, count in found.most_common(_TOP))
    return hook_text(
        "subagent.stop.one" if total == 1 else "subagent.stop.some", n=total, detail=detail
    )


def main() -> None:
    utf8_stdio()
    if not enabled():
        return
    try:
        payload = json.loads(sys.stdin.buffer.read().decode("utf-8", "replace"))
    except (OSError, ValueError, AttributeError):
        return
    if not isinstance(payload, dict):
        return
    path = transcript_of(payload)
    if path is None or not path.is_file():
        # Sin transcript no se sabe si fueron cero o no se pudo contar: callar es mas honesto.
        return
    text = notice(count_local_calls(path))
    print(json.dumps({"systemMessage": text}, ensure_ascii=False))


if __name__ == "__main__":
    try:
        main()
    except Exception:
        # Silencio intencionado: un aviso perdido no rompe nada; un hook que falla, si.
        pass
