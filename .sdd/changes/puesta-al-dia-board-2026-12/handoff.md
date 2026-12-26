# Handoff: Puesta al día del tablero de diciembre: cierres, mediciones, paquete de confianza y edición para equipos

## Current state

- SDD status: closed.
- Last completed gate: `memory` (antes, `conformance` con dos jueces independientes).
- Current revision: `11d73216` en `main` (etiqueta `v0.58.0`); las correcciones del cierre van en el PR #821 (0.58.1).

## What changed

- El núcleo admite extensiones (autenticación, guardas, receptores de eventos, políticas de ficheros, rutas web y subcomandos) y trae la puerta de política para Claude Code y Codex, con sus límites documentados.
- Paquete de confianza: página de seguridad en la wiki y en el sitio, SBOM y procedencia en cada versión, cuestionario de seguridad y plantilla de acuerdo de datos contrastados con el código.
- Guarda del bucle de salida, comprobaciones nuevas de `doctor`, medición de escapes de lectura y de latencia del hook.
- Edición para equipos en su repo privado (`local-delegate-team`).
- Del cierre: con una extensión que exige autenticación y sin token del puerto, el daemon no arranca fuera de loopback.

## Decisions

- Todo lo terminado sale en un solo PR y una sola versión (pedido del dueño del 2026-12-25).
- Las mediciones con perfiles limpios quedan aplazadas por orden del dueño; no se le pide iniciar sesión en un perfil redirigido. Antes de retomarlas hay que rediseñar el aislamiento del banco (`brief.md` L7).
- La puerta de política se dio por cerrada con una regla de parada para las variantes (`evidence/security-review-gate-4.md`).
- Las revisiones con contexto limpio (jueces, seguridad, regresiones) van sobre la rama integrada antes del PR de la versión: aquí se pasaron después de publicar y obligaron a una versión de correcciones.

## Next action

- Cuando el dueño lo decida: generar la clave pública de producción de las licencias y revisar la licencia del repo de equipos; rediseñar el aislamiento del banco y correr las mediciones aplazadas (tarjetas del tablero).

## Memory

- Canonical note: vault `projects/local-delegate/jornada-2026-12-25-arreglos-de-seguridad-de-equipos.md`.
- Indexes updated: memoria del proyecto (`MEMORY.md`), índices globales de Claude Code y de Codex.
