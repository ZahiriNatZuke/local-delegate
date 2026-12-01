# Llamadas identicas solapadas en el log real (T74, REQ-097)

- Ficheros de log leidos: 5; desde: el principio.
- Llamadas contadas: 2151 (fuera: 2204 de pruebas, 49 fallidas, 0 sin tiempo).
- Grupos identicos con repeticiones (solapadas o no): 189.
- Rachas solapadas: 38.
- Llamadas que una union habria ahorrado: 46 (2.14 % de las contadas).
- Tiempo de ejecucion ahorrable: 2660.8 s.

| Tool | Rachas | Llamadas sobrantes | Segundos ahorrables |
|---|---|---|---|
| local_classify | 1 | 2 | 0.4 |
| local_delegate | 2 | 2 | 55.6 |
| local_explain_code | 5 | 5 | 436.3 |
| local_extract | 2 | 2 | 43.6 |
| local_lint_summary | 4 | 5 | 14.9 |
| local_summarize | 24 | 30 | 2110.1 |

Metodo: identica = misma tool y mismos `path`, `chars_in`, `focus`, `sections` e `input_unit` (el log no guarda el texto, solo estas huellas); solapada = el intervalo `ts - latency_ms` a `ts` cruza el de otra del grupo. Sin contenido.

Limites de la cifra: (1) las entradas de texto sin `path` se distinguen solo por tamano, asi que puede haber falsos positivos; (2) `ts` se toma como fin de la llamada; (3) el script esta en `scripts/measure_mergeable.py` (no `measure_coalescible.py`, como decia REQ-097) porque el detector de nombres en espanol no clasifica la palabra «coalescible». Lectura: 46 llamadas de 2151 (2,1 %); el grueso es `local_summarize` (30 llamadas, ~2110 s). Para T75 decide el responsable del producto si ese porcentaje justifica construir la union.
