# Revisión del bloque «tools de texto» (T43)

Juez de solo lectura (Opus/medium), 2026-11-30. **Veredicto: conforma con notas; sin bloqueantes.**
Leyó el código por rangos, sin ejecutar git ni pytest. T11 no le alcanzó y se revisa aparte.

## Matriz por requisito

| REQ | Estado | Base |
|---|---|---|
| REQ-001 | Cumple | `facts.py`; tests de bloque primero, corte por `length`, marca en línea y map fusionado |
| REQ-002 | Cumple con nota (H5) | `budget.plan_call` en summarize y explain_code; lint solo usa `words_over` |
| REQ-003 | Cumple (revisado a medias) | `grounding.py`, grounding de summarize en `server.py` |
| REQ-004 | Cumple con defecto (H2) | `cross_fill.py`, `_empty_source_keys` |
| REQ-005 | Cumple con defecto (H1) | `scripts/fidelity_suite.py`, `fidelity-after.json` |
| REQ-010 | Parcial, previsto | T42 es el punto de control; el resto en T29 y T37 (H6) |
| REQ-011, 012, 014 | Revisión aparte | T11 |
| REQ-064 | Cumple | `_without_bare_headings` |

## Hallazgos y destino

| Id | Severidad | Hallazgo | Destino |
|---|---|---|---|
| H1 | importante | `warn_ok` perdona cualquier campo equivocado si sale cualquier aviso; la batería no guarda la salida cruda | arreglo: aviso por campo (`ambiguous_keys`/`cross_filled_keys` con ese nombre) y salida en el JSON |
| H2 | importante | `_empty_source_keys` anula `labels_url` cuando `labels` está vacía aunque `labels_url` sea una clave llena | arreglo: no anular si el campo coincide con una clave no vacía o un prefijo no vacío más largo; test |
| H3 | menor | `facts.is_clean_run` da «todo bien» con `Segmentation fault`, `Killed`, `timed out`, `npm ERR!`, `AssertionError` | arreglo: palabras y test |
| H4 | menor | el reintento de campos null de la fuente vacía no cambió nada en vivo (3 de 3) y cuesta una llamada | arreglo: quitar el reintento |
| H5 | menor | `local_lint_summary` no usa `plan_call` | justificar en la verificación: lint reparte por tamaño de log y su presupuesto lo controla `words_over`; el programa ya contesta los totales |
| H6 | menor | quedan para T29: `--repeat 3` es/en, 12 logs > 150 000 caracteres, CHANGELOG 40/150/600, y un log en rojo en vivo | añadido a T29 |
| H7 | menor | T42 cambió dos tests existentes (línea `DeprecationWarning`) para que sigan llegando al modelo | justificado en el commit `fff2da9e`: el log todo OK ahora lo contesta el programa |
| H8 | menor | `candidates` incluye el valor elegido en la ruta JSONL y lo excluye en la de forma; el filtro de pie de `grounding` admite líneas del modelo entre paréntesis que empiecen por «read»/«leído» | arreglo: mismo contrato en las dos rutas (sin el elegido) y filtro anclado al formato exacto del pie |

Nota de diseño: hay dos detectores de «log limpio» (`lint_patterns.clean_verdict` y `facts.is_clean_run`);
se unen en el arreglo de H3.
