# Handoff: Delegacion precisa y fiable: deteccion de fallos, enrutado por reglas, catalogo de modelos y respaldo

## Current state

- SDD status: cerrado tras este relevo.
- Last completed gate: `memory`.
- Current revision: rama `chore/puesta-al-dia-2026-12`; el trabajo esta publicado desde la 0.28.0.

## What changed

- Deteccion de fallos de delegacion, enrutado por reglas, catalogo de modelos y respaldo con enfriamiento,
  con sus mediciones (F1, F2 y F3) y el protocolo de `protocolo-f2.md`.
- Cierre del 2026-12-23: corte de 90 dias de P-4 (no concluyente) registrado en `verification.md` y en la
  wiki de configuracion; `scripts/measure_cooldown.py` sustituye al script en espanol y su `--json` sale
  en UTF-8.

## Decisions

- P-4 no concluyente no valida ni retira los valores por defecto del enfriamiento: se quedan configurables.
- P-17 se da por superado por el cambio de flujo del 2026-11-23, no por una medicion.
- Nunca fijar `--gpu-luid` en la configuracion de llama-swap.

## Next action

- Ninguna. El backlog vivo esta en el GitHub Project 3.

## Memory

- Canonical note: vault `projects/local-delegate/jornada-2026-12-23-tablero-y-edicion-para-equipos.md`
- Indexes updated: `MEMORY.md` del proyecto (puntero `sdd-delegacion-precisa-y-fiable`)
