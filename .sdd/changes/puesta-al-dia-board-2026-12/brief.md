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
- L8 2026-12-24 10:04 (hora de Uruguay, leída con `Get-Date`): **parada por orden del usuario** («cuando completes el punto en que estás paramos», con memoria y relevo). Hecho desde L7: puerta de política integrada (T35); revisión de seguridad del contrato con 11 hallazgos, todos arreglados e integrados (T11, T37; en Codex la puerta solo mira las tools de otros MCP cuyo nombre reconoce); el «hueco» de Codex era el medidor (T36: 4,76 % con el medidor corregido); paquete de confianza (T24, T25); documentación de la versión (T29); issue #807 del bucle al resumir arreglado en el camino común (T38); SDD `delegacion-precisa-y-fiable` cerrado; los seis PR de mantenimiento mezclados (T1); tablero del Project 3 puesto al día por estado. Suite completa del núcleo antes de T38 y T29: 11085 passed, 102 skipped. Repo de equipos: creado y privado, con tokens, auditoría, licencia, políticas, `team join`, despliegue, recogida, panel y documentación mezclados; su revisión de seguridad halló 11 fallos (1 alto) **sin arreglar**. Queda, en orden: 1) arreglos de seguridad del repo de equipos (su T12) y cerrar T22; 2) prueba en vivo del núcleo con la extensión en un daemon aislado y capturas del panel (T33), incluida la repro del issue #807 contra el backend real; 3) fusionar `main` en la rama (trae #804 y #806; conflicto probable en `CHANGELOG.md`), suite completa, revisión final con contexto limpio, `bump_version.py` a 0.58.0, suite completa otra vez, PR, CI, publicación, entorno local y nota de Socket (T30); 4) fijar el repo de equipos a la 0.58.0 (T34); 5) Project 3: «Hecho» con su PR o versión y motivo anotado en las descartadas (T31); 6) memoria, puertas y cierre de los dos SDD (T32). Aplazado por orden del usuario: T26, T27 y T28 (mediciones con su inicio de sesión), con la condición previa de L7. Pendiente de decisión suya: generar la clave real de licencias.
- L9 2026-12-25 19:50 (hora de Uruguay) — Sesión de arreglos de seguridad y prueba en vivo. Hecho: los 11 hallazgos del repo de equipos y su revisión con contexto limpio (PR #6 de `local-delegate-team`, mezclado), con dos PR de Dependabot mezclados y la imagen con Python 3.15 construida de verdad; en el núcleo, la protección del estado de las extensiones (`38d50d95`, `f1a4cda0`), `main` fusionado (`fe67c469`) y la prueba en vivo de núcleo más equipos (`evidence/live-test.md`, T33; el bucle del #807 no se reprodujo en vivo). Abierto al escribir esto: los 14 hallazgos de la tercera revisión de la puerta (`evidence/security-review-gate-3.md`), en arreglo; y los de la revisión final de regresiones (guarda del bucle que recortaba filas legítimas, `doctor` con el lanzador en Windows, segunda comprobación del destino de `local_boilerplate`), arreglados y sin commit. Pedidos nuevos de Yohan en esta sesión: al cerrar no quedan issues, revisiones ni PR abiertos en los dos repos; lo que salga por el camino se arregla; memoria al cerrar cada fase; rediseño total de la web con Astro y Tailwind (rama `feat/site-redesign`, árbol `D:\Projects\local-delegate-site`, sin publicar) y, después de la versión, rediseño del panel sobre la misma base como cambio SDD propio. Sigue: commit de los arreglos, suite completa, repetir los casos de la puerta en vivo, `bump_version.py` a 0.58.0, PR con `Closes #807`, publicación (T30), repo de equipos a la 0.58.0 (T34), tablero (T31) y cierre (T32).
