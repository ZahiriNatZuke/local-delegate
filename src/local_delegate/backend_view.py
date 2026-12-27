"""What `server` and `doctor` both read from the configuration of the backend. A leaf module, without
the MCP SDK.
"""

from __future__ import annotations

from typing import Any

from . import config, i18n, topology

#: Motivo de REQ-002 cuando el backend no es de loopback (la Mac contra la PC): sin turno. El valor
#: vive en `topology` para que `topology.reason_text` lo diga en el idioma vigente (B2a).
NO_TURN_REMOTE_BACKEND = topology.REMOTE_BACKEND


def _backend_on_loopback() -> bool:
    """¿El host REAL de BASE_URL es de loopback? Lo que pide la regla 7 del clasificador.

    El host va SIN puerto: `config.backend_host()` lo lleva, y `_is_loopback_host("127.0.0.1:9292")`
    da `False`, así que la regla no se aplicaría nunca. Y es el host real, no el override de
    origen: un túnel en loopback hacia una máquina remota rechaza como loopback.
    """
    return config._is_loopback_host(config._split_host_port(config.BASE_URL)[0])


def _model_config(snapshot: topology.Snapshot, model: str) -> dict[str, Any] | None:
    """La entrada de `model` en la config de llama-swap, reducida a lo que mira la huella."""
    if snapshot.resolve(model) is None:
        return None
    return {"cmd": snapshot.cmd(model) or ""}


def _clashes_by_groups(snapshot: topology.Snapshot) -> str:
    """La relación de choques por grupos de la config (REQ-008): cada grupo con sus banderas.

    Con las banderas se lee la regla de REQ-001: dentro de un grupo `swap` chocan entre sí; un grupo
    `exclusivo` choca con los demás que no son `persistente`. Los grupos vacíos no salen.
    """
    parts = []
    for name, group in snapshot.groups.items():
        if not group.members:
            continue
        flags = [
            i18n.t("mcp.status.group.swap" if group.swap else "mcp.status.group.no_swap"),
            i18n.t(
                "mcp.status.group.exclusive"
                if group.exclusive
                else "mcp.status.group.not_exclusive"
            ),
        ]
        if group.persistent:
            flags.append(i18n.t("mcp.status.group.persistent"))
        parts.append(f"{name} [{', '.join(flags)}]: {', '.join(group.members)}")
    return " | ".join(parts) if parts else i18n.t("mcp.status.group.none")
