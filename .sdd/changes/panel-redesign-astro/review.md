# Result review: Rediseño del panel del daemon sobre Astro y Tailwind

## Review level

- Level: deep
- Judges: result-reviewer-1, result-reviewer-2
- Security reviewer: yes
- Verdict: conforms-with-notes

Los dos jueces trabajaron con contexto limpio y solo lectura: el primero sobre la 0.58.0 publicada y el segundo sobre la rama de la 0.58.1, con el registro ya reescrito. Los dos dieron «conforme con salvedades». Seguridad: el primer juez revisó el panel servido (política de contenido, rutas, puerta del puerto) y un revisor de seguridad independiente miró el diff de la 0.58.1 en `web/metrics.py` (documentación automática, caché y recorrido de rutas: «aguanta»). Compatibilidad: una revisión de regresiones sobre el mismo diff no vio nada apuntando a la estructura vieja del panel ni rutas usadas que se hubieran quitado.

## Specification comparison

| Requirement | Implemented | Verified | Notes |
| --- | --- | --- | --- |
| REQ-001 | yes | yes |  |
| REQ-002 | yes | partial | Orden cambiado a pedido del dueño; enmienda en la especificación; sin revisor de diseño independiente del orden nuevo |
| REQ-003 | yes | yes |  |
| REQ-004 | yes | yes |  |
| REQ-005 | yes | yes |  |
| REQ-006 | yes | yes |  |
| REQ-007 | yes | yes |  |
| REQ-008 | yes | partial | Sin test automático de los colores de la web |
| REQ-009 | yes | yes |  |
| REQ-010 | yes | yes |  |
| REQ-011 | yes | yes |  |
| REQ-012 | yes | yes |  |
| REQ-013 | yes | yes |  |
| REQ-014 | yes | yes |  |
| REQ-015 | yes | yes |  |
| REQ-016 | yes | yes |  |
| REQ-017 | yes | partial | No se comparó clave por clave con la API anterior |
| REQ-018 | yes | yes |  |
| REQ-019 | yes | partial | Rueda demostrada; sdist por contenido y clon por la salida versionada |
| REQ-020 | yes | yes |  |
| REQ-021 | yes | partial | Dos límites de la guardia declarados |
| REQ-022 | yes | yes |  |
| REQ-023 | yes | yes |  |
| REQ-024 | yes | yes |  |
| REQ-025 | yes | partial | La revisión de diseño independiente es de la 0.58.0 |
| REQ-026 | yes | yes |  |

## Findings

| ID | Finding | Judge A | Judge B | Status | Resolution |
| --- | --- | --- | --- | --- | --- |
| F1 | Cinco tests del panel viejo borrados contra lo que decía la tabla de equivalencias, y 29 sin fila | yes |  | suspected | Restaurados los cinco; de los 29, 11 restaurados, 13 con equivalente nombrado y 5 retirados con motivo; tabla y recuentos al día |
| F2 | La guardia de textos solo miraba el contenido de los `.astro` | yes | yes | confirmed | Ampliada a los `.ts`, los atributos, los literales entre llaves y con caso positivo del texto entre etiquetas; dos límites declarados |
| F3 | Caché de un año para cualquier fichero de `/panel/`, sin exigir huella | yes |  | suspected | Caché larga solo con huella en el nombre, con tests |
| F4 | `/docs`, `/redoc` y `/openapi.json` activos, con ficheros de un tercero | yes |  | suspected | Desactivados, con test de 404 |
| F5 | El CI no abría el panel desde la rueda instalada | yes | yes | confirmed | `scripts/check_installed_panel.py` en `install-smoke`; pide también Chart.js y rechaza ficheros vacíos |
| F6 | El neto por cliente no tenía aserción de valor | yes |  | suspected | Test con dos netos distintos, y notas viejas retiradas de la tabla |
| F7 | README y wiki describían en parte el panel anterior | yes |  | suspected | Puestos al día en los dos idiomas, con el orden nuevo |
| F8 | REQ-002: el registro citaba un test que ya no existe y una revisión del orden anterior |  | yes | suspected | Fila corregida con los tests actuales; enmienda fechada en la especificación con la petición literal del dueño |
| F9 | Notas de diseño y registro sin el cambio de orden ni su coste (filtros pegados sobre «Máquina») |  | yes | suspected | Nota fechada en `design-notes.md` y desviación declarada |
| F10 | Textos obsoletos del registro: job mal nombrado, aviso de Chart.js 4.6.4, capturas de la 0.58.0, «sin Node» |  | yes | suspected | Corregidos |
| F11 | Requisitos no funcionales (página lista en menos de 1 s, peso no mayor que el doble) sin medir |  | yes | suspected | Medidos: 113 ms de mediana y 146.895 bytes frente a 164.644 del HTML anterior |
| F12 | La navegación a 390 px solo se probaba en español |  | yes | suspected | Test en español e inglés |
| F13 | La política de contenido no impedía incrustar el panel en un marco |  | yes | suspected | `frame-ancestors 'none'`, con test |
| F14 | Ningún revisor de diseño independiente vio el orden nuevo ni las flechas |  | yes | suspected | Declarado en REQ-025 y en las desviaciones; lo pidió y lo acepta el dueño |

## Required follow-up

- Ninguno abierto para cerrar: cada hallazgo está resuelto en el código, en los tests, en la documentación o en el registro.
- En el tablero: lista de materiales (SBOM) de las dependencias de npm del panel empaquetado.
