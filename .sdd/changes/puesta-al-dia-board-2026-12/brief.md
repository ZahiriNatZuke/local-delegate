# Brief: Puesta al día del tablero de diciembre: cierres, mediciones, paquete de confianza y edición para equipos

## Problem

El Project 3 tiene 31 tarjetas abiertas (11 «Por hacer», 3 «Bloqueado», 17 «Backlog»). Varias siguen abiertas
aunque la puesta al día de noviembre ya construyó su parte de código, otras esperan una medición o una fecha
que ya pasó, y el bloque de la edición para equipos no tiene ni los puntos de extensión en el núcleo.

## Desired outcome

Versión 0.58.0 publicada desde un solo PR y un repo privado `local-delegate-team` con la primera edición para
equipos; cada tarjeta resuelta en «Hecho», cada descartada con su motivo anotado. Detalle en `spec.md`.

## In scope

- Limpieza del CI, cierres pendientes, mediciones (escapes de lectura, control, citas) y sus decisiones.
- Paquete de confianza (SBOM, attestations, página de seguridad, borradores VSAQ y DPA).
- Puntos de extensión en el núcleo y edición para equipos en `D:\Projects\local-delegate-team`.
- Documentación, versión, tablero y memoria.

## Out of scope

- Lanzamiento público, marketplaces, Sponsors y Polar, GPU alquilada, arreglos de la Mac, piloto pagado.
- Edición Enterprise (SSO, flota de GPU, redacción de PII).
- Diagnóstico de la nota de Socket (falta un token con `alerts:list`).

## Constraints and risks

- Como mucho dos agentes de código a la vez; lo pesado por `turnstile.sh`.
- Commits firmados con rutas; sin coautoría; CRLF y LF mezclados fichero a fichero.
- Fallo cerrado en autenticación, política y auditoría (decisión del usuario).
- Las mediciones gastan cuota y necesitan un inicio de sesión del usuario en el perfil limpio.
- Sin verificar aquí: servidor Linux con GPU real y Mac.

## Open questions

- Ninguna abierta. Decididas el 2026-12-23 (diálogo): repo privado aparte; daemon local + servidor; cierra y
  avisa; sin licencia no se dan tokens nuevos; se corren las dos mediciones con la regla de la spec.

## Log

<!-- L1 is the original request, verbatim. Redact secrets and personal data (for example an e-mail
address becomes <email redacted>) before recording. Add one short entry per session: where the work
stopped and what remains. -->

- L1 2026-12-24 Original request, verbatim:

  > En el proyecto tenemos definido un proyecto en GitHub donde estamos definiendo las tareas pendientes por hacer. Entonces creo que hay unas cuantas en el backlog como que no estaban por hacer y otras cuantas que están por hacer. La idea es revisarlas todas y a no ser, mejor dicho, ¿cómo te explico? Todas las que estén bloqueadas por algo importante o que no se puede, mejor dicho, todas las que estén bloqueadas por algo que depende más allá de una decisión, las descartamos, claro, y me comentas cuáles serían. El resto las armas todas en un plan de implementación mega conjunto, mega gigante, pero mega conciso, mega claro, ¿sabes? Todo, cada punto queda bien claro cómo hacer, y en función de eso me haces como un resumen y a partir de ahí te pones a implementarlo todo. La idea es que en esta sesión de corrido implementemos todo. Claro, tú analizas la situación de lo que hay que implementar, ves el mejor camino posible para implementarlo todo de la mejor manera posible, de la forma más rápida en cuanto para realizar funciones y eso según como tú lo veas, y a partir de ahí comenzamos.
- L2 2026-12-23 Sesión 1 (noche, hora de Uruguay): investigación, spec y plan escritos; decisiones del usuario en «Open questions». Rama `chore/puesta-al-dia-2026-12`. Sigue: revisión del plan, puertas `spec` y `plan`, y ola 0.
- L3 2026-12-24 (madrugada, hora de Uruguay): hechas e integradas T2, T23, T8 y T9 (de T9 falta registrar el check `extensions.state` en `checks.py`, a la espera de T7). En marcha: agente de cierres (T3–T7, rama `wt/a-cierres`) y agente de T10 (rama `wt/c-decide`). T1 a medias: PR #801, #802 y #805 con mezcla automática; #804 y #806 esperan a la corrida del vigilante.
- L4 2026-12-24 (madrugada): integradas T3–T7 y cerrada T9 (check `extensions.state` registrado; 44 checks). Pendiente de T3: cerrar el SDD `delegacion-precisa-y-fiable` (P-17 se dio por superado el 2026-11-23; le faltan `review.md`, `handoff.md` y las puertas `quality`, `conformance` y `memory`): se hace en la ola de cierre. Para T29: `LOCAL_DELEGATE_PROBE_TIMEOUT_S` no está en `README.md` ni en `.env.example`; en macOS un token en fichero privado ahora da aviso y ofrece el puente (cambio de comportamiento para el CHANGELOG). Para T33: `doctor` contra la tarea programada real.
- L5 2026-12-24 (madrugada): integrada T10 (`decide`, marca `policy-required`, `_backend_is_own` en `server.py`). Arreglo añadido a T1: el vigilante de precios decide por el check requerido `ci-gate` (un trabajo de macOS cancelado lo teñía de rojo). En marcha: agente de scripts de medición (T16–T18, `wt/d-mediciones`) y agente de la puerta en clientes (T35, `wt/e-gate`). Notas para T19 (proveedor de política): devolver `None` cuando ninguna regla coincide; un `allow` en `enforce` gana a un `block` en `report` y no deja evento. Para T29: el PR #806 del vigilante añade `claude-opus-5-6` y `claude-sonnet-5-6` a la tabla de precios (ids y `effort` comprobados contra la documentación oficial).
- L6 2026-12-24 00:45 (hora de Uruguay, leída con `Get-Date`): integradas T16–T18 y corrida la medición de escapes (evidencia en `evidence/read-escapes.md`; sale la tarea T36 por dos huecos en Codex). Rama subida a `origin`. Banco de la medición de control montado en `D:\ld-control` (fuera del repo): `mcp-with-key.ps1` (lanza el MCP stdio con la clave del backend solo en su entorno; probado, el backend responde 200), `mcp-command.json` (la orden para `--mcp-command`) y `login-all.ps1` (inicio de sesión en los cuatro perfiles). `--dry-run` correcto: 60 corridas, 27 USD equivalentes. **Falta que el usuario inicie sesión** (`pwsh -NoProfile -File D:\ld-control\login-all.ps1`); después: `--check-auth`, corrida real con `--yes` (T26) y piloto de citas con `--bench D:\ld-citas` (T28). En marcha: agente de la puerta en clientes (T35, `wt/e-gate`) y agente del esqueleto del repo de equipos (T12, `D:\Projects\local-delegate-team`, sin remoto todavía).
- L7 2026-12-24 01:15 (hora de Uruguay, leída con `Get-Date`): **incidente**. El script `D:\ld-control\login-all.ps1` (fuera del repo) cambiaba `HOME` y `USERPROFILE` antes de `claude auth login`; el navegador del usuario arrancó con ese entorno sobre su perfil real y perdió sesiones, contraseñas locales y marcadores (copia de los marcadores en `D:\ld-control\chrome-rescate\Bookmarks.bak`). Script desactivado; `--login-help` del banco ya solo cambia `CLAUDE_CONFIG_DIR` (commit `98c85c62`). **Orden del usuario: las mediciones que piden su inicio de sesión (T26, T27 y T28) quedan para después; no volver a pedir ese login en esta sesión.** Antes de retomarlas: rediseñar el aislamiento del banco para que ningún proceso que pueda abrir un navegador o una aplicación del usuario corra con `HOME`, `USERPROFILE`, `APPDATA` o `LOCALAPPDATA` redirigidos (hoy `arm_env` los redirige para `claude -p` y para `--check-auth`), y explicarle el camino antes de ejecutarlo.
