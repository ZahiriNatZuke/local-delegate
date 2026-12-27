# Handoff: Cierre de la 0.59.0: puerto sin token, textos y pendientes

## Current state

- SDD status: `closed`. La 0.59.0 está publicada y el aviso de seguridad `GHSA-3xxp-r78q-cqvg` también.
- Last completed gate: `memory`.
- Current revision: `main` en `aac5cc51` (PR 824, squash), etiqueta `v0.59.0`. Los cambios de esta carpeta
  posteriores a la mezcla (`plan.md`, `verification.md`, `handoff.md`, `state.json`) están sin commit:
  `main` solo admite PR y van en el siguiente.

## What changed

- El daemon, la web del modo stdio y la entrada de desarrollo se niegan a escuchar fuera de loopback sin
  token del puerto; la negativa sale con 78 y el servicio de systemd o launchd no la relanza.
- `doctor`, `local_status`, `update` y `service start` dicen la causa; un host IPv6 se dice como no
  soportado.
- `local_summarize` en prosa reparte las palabras entre los trozos (issue 825).
- Eslogan y textos que valen para cualquier cliente y cualquier modelo; OpenCode fuera del coste.
- Compromisos del plan ante incidentes y regla de etiquetas `v*`.

## Decisions

- Negativa sin opción para saltársela; el token también en loopback queda para otra versión (tarjeta).
- La gravedad del aviso es la que puso quien avisó (alta, CVSS 7.5). El aviso se aceptó y publicó desde la
  web antes de pegar la respuesta, y GitHub quita los comentarios al publicar: por decisión del dueño la
  respuesta aprobada va como sección «Maintainer assessment and fix» en la descripción pública del aviso.
  El rango afectado (`<= 0.58.2`) y la versión corregida (`0.59.0`) se completaron por la API.
- El entorno `pypi` no se tocó antes de publicar: carencia documentada y tarjeta.
- Las 72 horas de aviso a clientes de pago cuentan desde que se tiene conocimiento, como la plantilla de
  contrato; el dueño puede cambiarlo.
- macOS no se probó con `launchctl`: lo prueba el dueño (tarjeta con los pasos).

## Next action

- Ninguna de este cambio. Quedan fuera, con tarjeta en el tablero: la prueba del servicio en la Mac (el
  dueño tiene el prompt), el entorno `pypi`, IPv6, el token en loopback, `LLAMASWAP_LISTEN`, el token en
  una variable de usuario y la afinidad sin base. El CVE está pedido y lo asigna GitHub.
- El commit de esta carpeta va en el siguiente PR.

## Memory

- Canonical note: vault `projects/local-delegate/jornada-2026-12-26-licencias-graficos-y-banco-de-medicion.md`
  (secciones «Cierre de la 0.59.0»).
- Indexes updated: `MEMORY.md` de la memoria del proyecto en Claude Code (puntero a esa nota, compactado el
  2026-12-27).
