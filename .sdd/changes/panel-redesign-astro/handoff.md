# Handoff: Rediseño del panel del daemon sobre Astro y Tailwind

## Current state

- SDD status: closed.
- Last completed gate: `memory` (antes, `conformance` con dos jueces independientes).
- Current revision: la 0.58.0 (`11d73216`, etiqueta `v0.58.0`) lleva el panel nuevo; los ajustes y correcciones posteriores van en la rama `release/0.58.1` (PR #821).

## What changed

- El panel del daemon es una app de Astro con Tailwind en `frontend/apps/panel`, que comparte tokens con la web; su salida construida va versionada en `src/local_delegate/resources/panel/` y la sirve el daemon con política de contenido estricta, sin peticiones a terceros.
- Orden de la página desde la 0.58.1: Ahora, Ahorro, Máquina, Desglose y Detalle.
- Chart.js sigue vendorizado (4.6.4), fuera de pnpm.

## Decisions

- Web y panel sobre Astro y Tailwind, con un contrato escrito de datos antes de repartir front y servidor (decisión del dueño del 2026-12-25).
- La salida construida se versiona: quien instala no necesita Node. `scripts/build_panel.py --check` impide que se desfase.
- El orden de las secciones lo cambió el dueño tras ver el panel publicado: «Máquina» sube bajo el bloque principal de ahorro. Se acepta que la barra de filtros quede pegada también sobre ella.
- La guardia de textos del panel vive en `tests/test_panel_frontend.py` y tiene dos límites declarados en `verification.md`.

## Next action

- Ninguna pendiente del cambio. En el tablero queda la lista de materiales (SBOM) de las dependencias de npm del panel empaquetado.

## Memory

- Canonical note: vault `projects/local-delegate/jornada-2026-12-25-arreglos-de-seguridad-de-equipos.md`.
- Indexes updated: memoria del proyecto (`MEMORY.md`), índices globales de Claude Code y de Codex.
