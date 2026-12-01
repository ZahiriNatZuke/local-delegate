# T47 — repetición en vivo de los casos que fallaron y de los arreglos de la revisión final (2026-12-01, hora de Uruguay)

Rama `chore/puesta-al-dia-0-57-0` instalada en el daemon (`local-delegate --version` da 0.56.0), backend
real llama-swap, ventana de prueba `w-20261201T043137Z` (más la `fidelity-suite` que abre el script).
Salidas en `evidence/t47/`. Casos de entrada: textos de 700 caracteres (es/en) y un JSON y un fichero
de configuración armados en una carpeta temporal; el token del caso de secretos es falso.

| Caso | Resultado | Lectura |
|---|---|---|
| Batería `fidelity_suite.py --live` | **1 de 8 falla** (igual que ayer) | Falla solo `n586_empty_source` (`review_adjustments_requested` sale null en vez de `quick_mode`); el modelo no lo extrae y no inventa. Los otros 7 pasan. Antes (0.55.0, grabado): 7 de 7 fallaban. |
| #739 CHANGELOG `max_words=150` | **pasa** (con el límite de presupuesto conocido) | 17 trozos, 18 pasadas, unos 3 min. Ya no se cuela «Sin información…» (0 apariciones) y `0.48.0` sale una vez. Salen los avisos nuevos: «3 secciones sin resumir», agrupado en 17 bloques, «secciones que el resumen da más de una vez o que se solapan» y «secciones cuyo resumen no conserva ningún dato de su fuente». Sigue pasándose del presupuesto (235 palabras para 150) y avisa. Quedan bloques repetidos (0.51.0/0.50.0 salen en tres bloques), pero el aviso los señala. |
| #752 «no des cifras» | **pasa** (el aviso) | 3 de 3 en es y 3 de 3 en en: el modelo da cifras igual y el programa avisa «el enfoque pedía no dar cifras y el resumen trae (...)». Ayer 0 avisos. |
| #733 foco de tema ausente (seguridad y cifrado) | **pasa** | es: 2 de 3 resúmenes afirman cifrado como hecho y ambos llevan el aviso de términos del foco; el tercero dice bien «no menciona medidas de seguridad ni cifrado» y no lleva aviso. en: 3 de 3 correctos, 0 avisos. Sin falsos positivos. |
| #748 `local_extract` JSON de 75 558 caracteres, campos `a` y `b` | **pasa** | `a = {"x":1,"y":10}`, `b = [["f1",285],["f2",73]]`; `prefilter.applied=true`, `by: program`, 96 de 75 558 caracteres, claves `exact`. Ayer fallaba (`no_match`). |
| #748 campos `number_of_comments` (lista de 20) y `has_tags` (lista de 2) | **pasa** | devuelve `20` y `true`; `prefilter` aplicado (489 de 75 808 caracteres). |
| Citas con secreto | **pasa** (con un hallazgo) | La cita sale `L5: «API_TOKEN» → API_TOKEN = ***` con línea correcta y `TIMEOUT = 30` sin tapar. Pero el texto del resumen que escribe el modelo repite el valor del token entero: issue #753. |
| #750 `gpu_contention.probe` con el backend libre | **pasa** | `probe(url='http://127.0.0.1:9292/v1')` = `None` desde el venv de la herramienta. |

Avisos de presupuesto: en el `--repeat 3` el modelo se pasa de las 60 palabras (de 93 a 111) y el
programa lo avisa en cada caso donde pasa de 1,5 veces; es el límite conocido del modelo, no un fallo
de aviso.

## Issues

- Abierto #753 (el resumen repite el valor de un secreto aunque la cita lo tape).
- Sin cambios en #739, #748, #752, #733: se reprueban sin fallo; no se cierran desde aquí.

## Llamadas y procesos

- Daemon por HTTP: 8 de la batería, 1 `local_job` (`local_summarize` del CHANGELOG, más unas 10 consultas
  de estado), 12 `local_summarize` del `--repeat 3`, 2 `local_extract` y 1 `local_summarize` de secretos.
- Procesos al terminar: ninguno abierto. La ventana de prueba sigue abierta (la cierra la sesión principal).
