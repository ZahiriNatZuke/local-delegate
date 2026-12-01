# Result review: Puesta al día: board, issues y versión nueva en un solo PR

## Review level

- Level: deep
- Judges: t37-juez-herramientas, t37-juez-integracion
- Security reviewer: yes
- Verdict: conforms-with-notes

Revisión final (T37) sobre el diff completo del PR #742, con dos jueces de resultado de solo lectura y un
revisor de seguridad; los bloques se revisaron antes en T43-T46 (`evidence/review-bloque-*.md`). Informes:
`evidence/review-final-herramientas.md`, `evidence/review-final-integracion.md` y
`evidence/review-final-seguridad.md`. Tras los arreglos, la prueba en vivo se repitió (T47,
`evidence/t47-en-vivo.md`).

## Specification comparison

El detalle por requisito está en `verification.md` (resultado y evidencia de cada REQ). Resumen:

| Requirement | Implemented | Verified | Notes |
| --- | --- | --- | --- |
| REQ-001 a REQ-103 salvo los de abajo | sí | sí | `verification.md`, pruebas en vivo T29 y T47 |
| REQ-081 (panel en Claude Desktop) | sí | parcial | tests del mod; la prueba en la ventana de Desktop queda en `evidence/para-yohan.md` |
| REQ-041, REQ-042, REQ-044 (envíos fuera del repo) | parcial | sí | `evidence/t82-envios.md`: PR enviados donde se acepta por PR; formularios web y cuentas en `para-yohan.md` |

## Findings

| ID | Finding | Judge A | Judge B | Status | Resolution |
| --- | --- | --- | --- | --- | --- |
| F1 | El prefiltro ponía la lista entera en campos de recuento o sí/no | sí | — | confirmed | 22aa0329 |
| F2 | La cadena de `long` se cortaba si el backend no servía el 26B | sí | — | confirmed | f2d36117 |
| F3 | Las citas de `local_extract` citaban cifras de un dígito | sí | — | confirmed | 53fda7cd |
| F4 | Llamadas fusionadas entre clientes con distinto interruptor del plugin | sí (dudoso) | — | confirmed | 90391a64, 31847a93 |
| F5 | `setup` con perfiles de 8 y 12 GB no servía `long`, `code` ni `vision` | — | sí | confirmed | e6fa0992; limitación de nombres documentada en CHANGELOG y wiki |
| F6 | Wiki en inglés con 39 checks | — | sí | confirmed | 877332e8 |
| F7 | CI con la comprobación bilingüe en modo de aviso | — | sí | confirmed | cc2a3bc8 |
| F8 | Perfil de 24 GB con menos contexto para `long` que el de 16 GB | — | sí (dudoso) | confirmed | 026ae7f6 |
| S1 | Las citas copiaban el valor de un secreto | seguridad | — | confirmed | 710ee755 |
| S2 | El cuerpo del resumen repetía el secreto (hallado en T47, #753) | — | — | confirmed | 6658462d |

## Required follow-up

- Prueba del panel en la ventana de Claude Desktop (REQ-081), formularios web de listas, Cline, Show HN y Reddit,
  Mac, Sponsors y Polar: `evidence/para-yohan.md`, sección «Tras publicar la 0.57.0».
- Cuatro tarjetas del Project 3 quedan en Backlog por evidencia dudosa (lista en la entrega de T40).
