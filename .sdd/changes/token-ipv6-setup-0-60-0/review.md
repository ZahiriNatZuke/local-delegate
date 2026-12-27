# Result review: 0.60.0: token también en loopback, IPv6, arranque rápido, instalación interactiva y los dos fallos de la Mac

## Review level

<!-- Level: quick (1 judge), standard (2 judges) or deep (2 judges + security reviewer + compatibility).
Minimum: standard for lite, deep for standard. The diff may raise the level, never lower it.
Judges: the judge names separated by commas or semicolons; their count must reach the level's minimum,
for example "Judges: result-reviewer-1, result-reviewer-2". -->

- Level: deep
- Judges: result-reviewer-1, result-reviewer-2
- Security reviewer: personal-security-reviewer
- Verdict: conforms after the fixes (los dos jueces y la revisión de seguridad pidieron cambios; se hicieron y se probaron en la sesión principal, sin una tercera vuelta)

## Specification comparison

| Requirement | Implemented | Verified | Notes |
| --- | --- | --- | --- |
| REQ-001 | sí | sí | ver `verification.md` |
| REQ-002 | sí | sí | ver `verification.md` |
| REQ-003 | sí | sí | ver `verification.md` |
| REQ-004 | sí | sí | ver `verification.md` |
| REQ-005 | sí | sí | ver `verification.md` |
| REQ-006 | sí | sí | ver `verification.md` |
| REQ-007 | sí | sí | ver `verification.md` |
| REQ-008 | sí | sí | ver `verification.md` |
| REQ-009 | sí | sí | ver `verification.md` |
| REQ-010 | sí | sí | ver `verification.md` |
| REQ-011 | sí | sí | ver `verification.md` |
| REQ-012 | sí | sí | ver `verification.md` |
| REQ-013 | sí | sí | ver `verification.md` |
| REQ-014 | sí | sí | ver `verification.md` |
| REQ-015 | sí | sí | ver `verification.md` |
| REQ-016 | sí | sí | ver `verification.md` |
| REQ-017 | sí | sí | ver `verification.md` |

## Findings

<!-- Status: confirmed (both judges), suspected (one judge), escalated (judges contradict; the user
decides and the decision goes in Resolution). -->

| ID | Finding | Judge A | Judge B | Status | Resolution |
| --- | --- | --- | --- | --- | --- |
| H1 | En Linux, un almacén que no responde podía acabar con el token sustituido | sí | — | confirmed | corregido; también lo vio la revisión de seguridad |
| H2 | Con `uvx` o `pip` los clientes quedaban en 401 y el log no lo decía | sí | — | suspected | corregido: aviso en el log y documentación |
| H3 | `panel` no abría la web de una sesión stdio | sí | — | suspected | corregido |
| H4-H14 | Log de lo cambiado, quinta pregunta, token distinto, 401 como caída, backend del servicio, frases, arranque lento, copias, `::`, snap | sí | — | suspected | corregidos; lo de snap queda documentado, sin probar |
| S1 | El token se mandaba a quien ocupara el puerto | — | — | confirmed | corregido con la prueba de identidad (`port_identity.py`) |
| S2 | `setup` copiaba y enseñaba secretos escritos en una entrada | — | — | confirmed | corregido: se niega |
| S4 | El daemon podía abrir sin token si el almacén callaba | — | — | suspected | corregido |
| J2-1 | `install` y `update` escribían aunque el daemon tuviera otro token | — | sí | confirmed | corregido, con test de los dos |
| J2-2 | El panel de una sesión stdio se tomaba por un daemon | — | sí | confirmed | corregido, con test de las funciones reales |
| J2-3 a J2-5 | Reinicio no comprobado, despedida del puente sin token, daemon lento | — | sí | suspected | corregidos |
| J2-6 | La prueba no va ligada a la dirección y vale 30 s | — | sí | suspected | sin redirecciones; el resto se acepta como límite |
| J2-7 | Los avisos de éxito van al log de errores | — | sí | suspected | se acepta: solo confundiría si el daemon muere justo después sin decir nada |

## Required follow-up

- Identify work that must be completed before closure.
