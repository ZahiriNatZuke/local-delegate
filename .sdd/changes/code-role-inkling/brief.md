# Brief: Rol code con Inkling 2 Mini y razonamiento por modelo

## Problem

El rol `code` usa Qwen3.6-35B-A3B, que acierta 3 de 11 al seguir código paso a paso. Inkling 2
Mini acierta 10 de 11, pero razona siempre: con los `max_tokens` de hoy (700 en
`local_explain_code`) se gastaría el tope razonando y no respondería.

## Desired outcome

`code` usa `inkling2-mini` por defecto, con su razonamiento acotado y sumado al tope de salida en
cada llamada; una respuesta que se queda sin contenido tras razonar es un error claro, nunca un
éxito vacío.

## In scope

- Defecto de `MODEL_CODE`, valores de razonamiento por modelo, clasificación de respuestas vacías,
  `doctor`, `show`/`local_status`/panel, docs (CHANGELOG, README, wiki).
- Entrada `inkling2-mini` en el llama-swap de producción de esta PC (fuera del repo, con respaldo).

## Out of scope

- Cambiar `vision`, `mechanical` o `long` (Qwen3.6 sigue en `vision`).
- Unificar `code` y `vision` en Inkling (merece su propia prueba).
- Aplicar valores por modelo a `local_delegate` con modelo explícito (REQ-013 de
  `backend-extra-params` lo deja sin parámetros).
- Publicar release (hay issues abiertos #733–#736 antes).

## Constraints and risks

- PC compartida: 32 GB de RAM, 16 GB de VRAM; Inkling ~10 GB RSS y ~13 GB de VRAM pico.
- Latencia ~4× al explicar código.
- Por verificar en vivo: que el servidor respete el presupuesto por petición.

## Open questions

- Ninguna que cambie la spec: el usuario aprobó el cambio el 2026-11-29.

## Log

<!-- L1 is the original request, verbatim. Redact secrets and personal data (for example an e-mail
address becomes <email redacted>) before recording. Add one short entry per session: where the work
stopped and what remains. -->

- L1 2026-11-29 Original request, verbatim:

  > Que el rol code de local-delegate use Inkling 2 Mini en lugar de Qwen3.6-35B-A3B, manejando bien un modelo que razona siempre (aprobado por el usuario el 2026-11-29). Nivel standard porque cambia el modelo de un rol y el contrato de razonamiento.
- L2 2026-11-29 14:44 (hora de Uruguay): implementación en la rama, suite y lint en verde, prueba en vivo 9/9 por el daemon, PR #740 con 23 checks en verde, puerta quality aprobada. Queda: revisión deep (dos jueces y seguridad), puerta conformance y, tras mezclar (después de #733–#736), memory y closed.
