# Brief: Cierre de la 0.59.0: puerto sin token, textos y pendientes

## Problem

La 0.59.0 tiene el trabajo de panel, SBOM y confianza ya hecho en la rama, pero quedan abiertos: el daemon
admite escuchar fuera de loopback sin token del puerto; el sitio y el panel dicen que todo es local y de
Claude; el issue 825; decisiones del plan ante incidentes sin aplicar; y el cierre de versión.

## Desired outcome

La 0.59.0 publicada con esos puntos cerrados y sin issues, alertas, avisos privados ni PR abiertos en
`local-delegate`, `lookout` y `local-delegate-team`.

## In scope

- Negarse a escuchar fuera de loopback sin token del puerto (daemon y web del modo stdio), con sus avisos.
- Eslogan nuevo y textos del sitio y del panel que no digan «todo local» ni «solo Claude».
- Causa y arreglo del issue 825.
- Decisiones del plan ante incidentes y regla de etiquetas `v*`.
- Revisión final, versión, publicación y comprobación de lo publicado.

## Out of scope

- Token del puerto también en loopback (tarjeta aparte).
- Aprobación manual para publicar en PyPI y releases inmutables (el dueño no las eligió).
- Piloto de citas, arranque rápido, instalación interactiva, aplicación de escritorio.

## Constraints and risks

- Un solo PR (824) y una sola versión.
- Negarse a escuchar es un cambio incompatible para quien publica en la red local sin token.
- Regla del proyecto: el detalle de un aviso privado de seguridad no entra en el repositorio (commits, PR,
  CHANGELOG ni esta carpeta) antes de que exista su versión corregida, y toda respuesta a quien avisa
  lleva el visto bueno del dueño al texto.
- Las corridas con el backend real van de una en una.

## Open questions

- Ninguna que cambie la especificación. Decisiones del dueño del 2026-12-26 (hora de Uruguay): negarse sin
  token siempre; eslogan «Lo mecánico no tiene por qué gastar tu cuota»; limitar etiquetas `v*`; versión
  libre sin compromiso de aviso, clientes de pago 72 h por contrato, plazos aceptados como objetivos y
  «nadie me sustituye» como carencia.

## Log

<!-- L1 is the original request, verbatim. Redact secrets and personal data (for example an e-mail
address becomes <email redacted>) before recording. Add one short entry per session: where the work
stopped and what remains. -->

- L1 2026-12-27 Original request, verbatim:

  > Cerrar y publicar la 0.59.0, y nada más allá de ella. Puntos: (1) el daemon y la web del modo stdio se niegan a escuchar fuera de loopback sin token del puerto, siempre, y `doctor` avisa si se escucha fuera sin carpetas permitidas; (2) cambiar el eslogan «lo mecánico no tiene por qué ir a la nube» por «Lo mecánico no tiene por qué gastar tu cuota»; (3) el panel atribuye a Claude todo el ahorro y también se usa con Codex y OpenCode: 13 textos en `resources/i18n/{es,en}/panel.json`, con cuidado de las cifras que sí son de Claude; (4) issue 825: un resumen de 76 KB por stdio pasa de 7 minutos y por el daemon tarda 67 s; (5) plan ante incidentes: versión libre sin compromiso de aviso, clientes de pago 72 h por contrato, plazos aceptados como objetivos, «nadie me sustituye» escrito como carencia, y solo el dueño crea etiquetas `v*`; (6) comprobar que la alerta 379 de CodeQL desapareció; (7) revisión final con contexto limpio antes de sacar el PR de borrador; (8) subir a 0.59.0 con CHANGELOG, README y wiki, suite completa después; (9) mezclar, cero issues, alertas, avisos y PR abiertos en los tres repos, publicar y comprobar la versión publicada. Cada cosa que se identifique por el camino se corrige antes de la versión.
- L2 2026-12-26 (hora de Uruguay) Implementado y subido: negativa del puerto, sitio, panel, plan ante
  incidentes y regla de etiquetas. La especificación se ajustó tras su aprobación por hechos nuevos: un host
  IPv6 nunca arrancó (se dice como no soportado), OpenCode se valoraba como Claude, y el issue 825 era el
  reparto de palabras del resumen en prosa. Las revisiones de seguridad y de regresiones no bloquearon;
  sus mejoras entran en la misma versión. Falta: jueces del resultado, versión, mezcla y publicación.
- L3 2026-12-27 (hora de Uruguay) Por pedido del dueño entra un requisito más (REQ-020, T16): el
  servicio de systemd y de launchd no relanza un daemon que se niega por configuración. El código de
  salida de la negativa pasa de 1 a 78 (REQ-001). Probado en real en WSL con systemd de usuario; macOS
  lo prueba el dueño. Arreglo del issue 825 y mejoras de las revisiones, hechos. Falta: jueces del
  resultado, versión, mezcla, publicación y aviso.
