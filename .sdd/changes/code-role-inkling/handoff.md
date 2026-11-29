# Handoff: Rol code con Inkling 2 Mini y razonamiento por modelo

## Current state

- SDD status: closed (2026-11-29, release 0.56.0)
- Last completed gate: memory (2026-11-29)
- Current revision: rama `feat/code-role-inkling`, PR #740

## What changed

- El rol `code` usa por defecto `inkling2-mini`; `qwen36-35b-a3b` sigue permitido y es la vuelta atrás (`LOCAL_DELEGATE_MODEL_CODE`).
- Valores de modelo (`MODEL_DEFAULTS`, origen `model`) por debajo del fichero y la variable: presupuesto de razonamiento sumado al tope de la tool, solo para el modelo destino.
- `doctor`, `backend-params show`, `local_status` y el panel muestran el origen.

## Decisions

- Se aceptan ~4 veces más de tiempo al explicar código a cambio de 10/11 frente a 3/11 de aciertos (decisión del usuario, 2026-11-29).
- Un modelo que razona siempre no se manda sin razonamiento por el control de contexto.

## Next action

- Ninguna: #740 mezclado, 0.56.0 publicada, puerta `memory` aprobada; F-1 a F-5 en la tarjeta «Seguimientos del rol code con Inkling 2 Mini (F-1 a F-5)» del Project 3.

## Memory

- Canonical note: vault `projects/local-delegate/jornada-2026-11-29-strata-inkling-y-b12845.md`
- Indexes updated: 2026-11-29 (nota creada al cerrar; release 0.56.0)
