# Handoff: 0.60.0: token también en loopback, IPv6, arranque rápido, instalación interactiva y los dos fallos de la Mac

## Current state

- SDD status: closing
- Last completed gate: conformance
- Current revision: PR #828

## What changed

- El puerto exige token siempre; Codex y opencode van por el puente; `setup` pregunta; `panel` abre el panel; IPv6; los dos fallos de la Mac.

## Decisions

- El token solo se manda a quien demuestra tenerlo (`port_identity.py`). El `headersHelper` de Claude Code no se puede cubrir: la petición la hace el cliente.
- Un almacén que no responde no se escribe nunca, aunque haya que usar el fichero.
- `setup` se niega con un secreto escrito en la entrada de un cliente: ni lo copia ni lo borra.
- La prueba de identidad vale 30 s en el puente y no va ligada a la dirección: límite aceptado.
- `doctor` no avisa de la afinidad de un modelo que ninguna tarea usa.

## Next action

- Probar la 0.60.0 en la Mac real. Volver a medir la afinidad y el piloto de citas tienen su tarjeta.

## Memory

- Canonical note: `projects/local-delegate/` del vault, jornada del 2026-12-27
- Indexes updated: `MEMORY.md` del proyecto
