# Result review: Puesta al día del tablero de diciembre: cierres, mediciones, paquete de confianza y edición para equipos

## Review level

- Level: deep
- Judges: result-reviewer-1, result-reviewer-2
- Security reviewer: yes
- Verdict: conforms-with-notes

Los dos jueces trabajaron con contexto limpio y solo lectura, uno tras otro: el primero sobre el resultado publicado y el segundo sobre el registro ya corregido, con una muestra distinta de requisitos. Los dos dieron «conforme con salvedades». La revisión de seguridad son las cuatro rondas sobre la puerta de política y la del contrato de extensiones (`evidence/security-review-gate-3.md`, `security-review-gate-4.md`, `security-review-contract.md`); la de compatibilidad, la revisión de regresiones sobre el recorte de importaciones de la puerta, que sacó dos fallos arreglados antes de publicar.

## Specification comparison

| Requirement | Implemented | Verified | Notes |
| --- | --- | --- | --- |
| REQ-001 | yes | yes |  |
| REQ-002 | yes | yes |  |
| REQ-003 | yes | yes |  |
| REQ-004 | yes | yes |  |
| REQ-005 | yes | yes |  |
| REQ-006 | yes | yes |  |
| REQ-007 | yes | yes |  |
| REQ-008 | yes | yes |  |
| REQ-009 | partial | partial | Cumple el texto; el banco no sirve para medir hasta rediseñar su aislamiento |
| REQ-010 | no | no | No cumplido: medición aplazada por orden del dueño |
| REQ-011 | no | no | No cumplido: la regla no se aplicó sin medición |
| REQ-012 | no | no | No cumplido: hecho el MCP propio del banco; sin piloto |
| REQ-013 | yes | yes | La 0.58.0 salió con dos acciones por etiqueta; corregido para la 0.58.1 |
| REQ-014 | yes | yes |  |
| REQ-015 | yes | yes | Cuestionario contrastado con el código al cierre y corregido |
| REQ-016 | yes | yes |  |
| REQ-017 | yes | yes |  |
| REQ-018 | yes | yes |  |
| REQ-019 | partial | partial | Versión final de la puerta sin repetición en vivo |
| REQ-020 | partial | partial | La licencia del repo de equipos es un borrador |
| REQ-021 | yes | yes |  |
| REQ-022 | yes | yes |  |
| REQ-023 | yes | yes |  |
| REQ-024 | yes | yes |  |
| REQ-025 | yes | yes | La negativa a escuchar se implementó al cierre, para la 0.58.1 |
| REQ-026 | partial | partial | Sin clave pública de producción: decisión del dueño |
| REQ-027 | yes | yes |  |
| REQ-028 | yes | yes |  |
| REQ-029 | yes | yes |  |
| REQ-030 | yes | yes |  |
| REQ-031 | partial | partial | Pasa a cumplido cuando los dos SDD queden cerrados |

## Findings

| ID | Finding | Judge A | Judge B | Status | Resolution |
| --- | --- | --- | --- | --- | --- |
| F1 | El registro de verificación tenía secciones caducadas (entorno, órdenes, casillas, desviaciones) de antes de publicar | yes | yes | confirmed | Reescritas con los hechos de la 0.58.0 publicada |
| F2 | REQ-025: el daemon no se negaba a escuchar fuera de la máquina sin token; respondía 401 a todo con el rol de servidor y el registro lo daba por bueno | yes | yes | confirmed | Implementado en el núcleo con test y control (`tests/test_daemon.py`), sale en la 0.58.1; fila y nota de T21 corregidas |
| F3 | REQ-013: `checkout` y `setup-uv` del flujo de publicación iban por etiqueta | yes | yes | confirmed | Fijadas por SHA con un test que lo exige; el registro dice que la 0.58.0 salió sin ello |
| F4 | REQ-015: el cuestionario de seguridad no se había contrastado con el código (2 respuestas falsas, 7 incompletas) | yes | yes | confirmed | Contrastado y corregido; las respuestas sin fichero dicen por qué |
| F5 | REQ-010, REQ-011 y REQ-012 no cumplidos y con tareas vivas que parecían cumplirlos | yes | yes | confirmed | Notas «no está cumplido» en T17, T18 y T31; desviación declarada; aplazamiento por orden del dueño (`brief.md` L7 y L8) |
| F6 | REQ-009: el banco redirige el perfil del usuario y no se puede usar para medir | yes | yes | confirmed | Declarado en la fila y en las desviaciones; el rediseño queda en su tarjeta, bloqueada con las mediciones |
| F7 | REQ-019: el coste de la puerta solo se vigila en Ubuntu; las cifras medidas no tenían evidencia guardada; la prueba en vivo es anterior a los últimos arreglos | yes | yes | confirmed | Cifras retiradas, presupuesto y test citados, y desviación declarada |
| F8 | REQ-020: no constaba que el repo fuera privado y la licencia es un borrador | yes |  | suspected | `gh repo view` da `PRIVATE`; el borrador queda declarado |
| F9 | `review.md` y `handoff.md` vacíos, con T32 hecha y REQ-031 en cumplido | yes | yes | confirmed | Escritos al cierre; REQ-031 queda en `skip` hasta que los dos SDD estén cerrados |
| F10 | Casilla de tipos: el chequeo de tipos es informativo y no puede fallar |  | yes | suspected | El registro lo dice |
| F11 | Casilla «sin cambios ajenos» marcada con cambios ajenos en su nota |  | yes | suspected | Desmarcada, con la lista de lo que entró a pedido del dueño |
| F12 | T33: no todos los escenarios de aceptación se vieron en vivo |  | yes | suspected | Nota en T33 y lista en «Sin comprobar en vivo» |
| F13 | Riesgos sin declarar: SBOM sin el panel empaquetado, `mcp-publisher` de `latest`, arreglos de la cuarta revisión sin revisor independiente | yes |  | suspected | Declarados en las desviaciones |
| F14 | Cuestionario: una clave antigua del llavero se ata al primer host con el que se usa |  | yes | suspected | Añadido a la respuesta |

## Required follow-up

- Ninguno abierto para cerrar: cada hallazgo está resuelto en el código, en la documentación o en el registro.
- En manos del dueño, con tarjeta en el tablero: correr las mediciones con perfiles limpios (REQ-010, REQ-011, REQ-012) tras rediseñar el aislamiento del banco; la clave pública de producción de las licencias y la revisión legal de la licencia del repo de equipos; un despliegue en un servidor real.
