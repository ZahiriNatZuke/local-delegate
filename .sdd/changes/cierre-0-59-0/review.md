# Result review: Cierre de la 0.59.0: puerto sin token, textos y pendientes

## Review level

<!-- Level: quick (1 judge), standard (2 judges) or deep (2 judges + security reviewer + compatibility).
Minimum: standard for lite, deep for standard. The diff may raise the level, never lower it.
Judges: the judge names separated by commas or semicolons; their count must reach the level's minimum,
for example "Judges: result-reviewer-1, result-reviewer-2". -->

- Level: deep
- Judges: result-reviewer-port-and-service, result-reviewer-texts-and-trust
- Security reviewer: yes
- Compatibility: yes (revisor de regresiones, 2026-12-26; el de seguridad, el mismo día)
- Verdict: conforms-with-notes

Sin hallazgos bloqueantes; todas las mejoras señaladas se aplicaron en la misma versión.

Los cuatro revisores trabajaron con contexto limpio y solo lectura. Los dos jueces del resultado
(2026-12-27) se repartieron los requisitos: uno REQ-001 a REQ-007 y REQ-020, el otro REQ-008 a REQ-013.
Por eso cada hallazgo lo vio un solo juez (`suspected`); la sesión que coordina comprobó cada uno contra
el código antes de arreglarlo. REQ-014 a REQ-019 son de proceso (alertas, versión, mezcla, publicación,
avisos) y se verifican al ejecutarlos, en `verification.md`.

## Specification comparison

| Requirement | Implemented | Verified | Notes |
| --- | --- | --- | --- |
| REQ-001 | yes | yes | Conforme con reservas (F1, F4), resueltas |
| REQ-002 | yes | yes | Conforme |
| REQ-003 | yes | yes | Conforme |
| REQ-004 | yes | yes | Conforme; sin regresión en loopback sin token |
| REQ-005 | yes | yes | Conforme |
| REQ-006 | yes | yes | Conforme con reservas (F2), resuelta |
| REQ-007 | yes | yes | Conforme |
| REQ-008 | yes | yes | Conforme; restos fuera de la lista del requisito (F11), corregidos |
| REQ-009 | yes | yes | Conforme |
| REQ-010 | yes | yes | Conforme con reservas (F6), resuelta |
| REQ-011 | yes | yes | Conforme; bordes del reparto razonados; tests reforzados (F9, F10) |
| REQ-012 | yes | yes | Conforme con reservas (F7, F8), resueltas |
| REQ-013 | yes | yes | Conforme con reservas (F5), resuelta en el texto; carencia con tarjeta |
| REQ-020 | yes | yes | systemd probado en real; macOS sin ejecutar con `launchctl` (F3 resuelta en código y tests; prueba en la Mac por el dueño) |

## Findings

<!-- Status: confirmed (both judges), suspected (one judge), escalated (judges contradict; the user
decides and the decision goes in Resolution). -->

| ID | Finding | Judge A | Judge B | Status | Resolution |
| --- | --- | --- | --- | --- | --- |
| F1 | Con otro daemon vivo en otra dirección, `serve` fuera de loopback sin token salía con 1 y «otro daemon», sin nombrar la variable | mejora | no revisado | suspected | La negativa va antes de mirar a otro daemon; test `test_a_refusal_is_said_before_anything_about_another_daemon` |
| F2 | `update` y `service start` no daban la causa si el host solo estaba en el entorno del servicio | mejora | no revisado | suspected | Sin causa a la vista, enseñan la última línea del log de errores del daemon escrita tras el arranque; test con dos controles |
| F3 | macOS: `serve` salía con 0 por «ya está en marcha» y, con `SuccessfulExit` en falso, el servicio no retomaba el control al irse el daemon suelto | mejora | no revisado | suspected | Bajo launchd ese caso sale con 75 (reintentar); test; sin ejecución real en macOS |
| F4 | Evidencia desfasada (`port-refusal-live.md` decía código 1 y citaba un test renombrado; `verification.md` citaba otro) | mejora | mejora | confirmed | Corrida en vivo repetida y citas corregidas |
| F5 | Los documentos decían que ningún token con escritura puede empezar una publicación; el entorno `pypi` no está limitado a etiquetas `v*` y una credencial del administrador sí puede | no revisado | mejora | suspected | Texto corregido en `incident-response.md` y `Repo-hardening*.md`; decisión del dueño (2026-12-27): no tocar el entorno antes de publicar, tarjeta en el tablero |
| F6 | El test del panel dejaba volver «contexto de Claude» en las tres claves de densidades | no revisado | mejora | suspected | Test nuevo: toda mención de Claude en esas claves es la de sus densidades |
| F7 | Las 72 horas empezaban en momentos distintos según el documento | no revisado | mejora | suspected | Los tres cuentan desde que se tiene conocimiento, como la plantilla de contrato; avisado al dueño, que puede cambiarlo |
| F8 | `verification.md` afirmaba que los tres documentos decían las cuatro cosas | no revisado | mejora | suspected | Fila corregida; `vsaq.md` dice en «Continuity» que nadie sustituye al mantenedor |
| F9 | Los tests del issue 825 no detectaban pedir de menos | no revisado | mejora | suspected | `sum(asked) >= MAX_WORDS` y caso con trozos desiguales |
| F10 | Una parte no siempre pide menos que su trozo (en el mínimo de 80) y los textos lo daban por general | no revisado | mejora | suspected | Dicho en el comentario del código y en `evidence/issue-825.md` |
| F11 | Restos de «solo local»: descripción del servidor MCP y la skill | no revisado | mejora | suspected | `SERVER_DESCRIPTION` y `SKILL*.md` corregidos |
| F12 | `Savings-and-metrics.md` no nombraba a OpenCode entre los excluidos; `evidence/panel-texts.md` lo contaba arriba como valorado | no revisado | mejora | suspected | Corregidos |
| S1 | Revisión de seguridad: `localhost.localdomain` y otros nombres, daemon registrado abierto, IPv6 impreciso, referencias sin expandir como token, token corto, HTTP en claro | bajo | bajo | confirmed | Aplicados antes de la revisión del resultado; riesgo residual `LLAMASWAP_LISTEN` con tarjeta |
| R1 | Revisión de regresiones: `web_token` sin filtrar referencias, wiki de OpenCode, causa en `service start`/`update`, daemon en marcha no acusado, registro de un proceso muerto, relanzamiento sin fin del servicio | mejora | mejora | confirmed | Aplicados; el relanzamiento se resolvió con REQ-020 |

## Required follow-up

- Prueba en macOS del LaunchAgent nuevo con `launchctl` (tarjeta en el tablero, la hace el dueño).
- Entorno `pypi` limitado a etiquetas `v*` (tarjeta en el tablero).
- Backend abierto a la red con `LLAMASWAP_LISTEN` (tarjeta en el tablero).
- Ninguno bloquea el cierre.
