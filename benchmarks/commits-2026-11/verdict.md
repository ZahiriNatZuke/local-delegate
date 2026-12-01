# Veredicto: mensajes de commit, Inkling frente al 26B (T78, REQ-093)

2026-11-30/12-01. 33 casos por modelo (30 reales y 3 trampas), sin errores tras repetir los 14 que fallaron al arrancar
el proceso. Hoja ciega juzgada por un agente sin acceso a la clave ni a los resultados (decisión de Yohan); juicio
destapado en `judgement.json`.

| | gemma4-26b-a4b | inkling2-mini |
|---|---|---|
| Pares preferidos (de 30, 1 empate) | 2 | 27 |
| Mensajes con invención (de 30) | 2 | 3 |

Control de la hoja: el juez no prefirió ninguna de las 3 trampas (umbral: al menos 2 de 3), así que la hoja vale.

Según `criteria.md`, el 26B gana solo si `pref_26 > pref_ink` (y las demás condiciones): 2 frente a 27, **no gana**.
**`local_commit_msg` sigue en el rol `code` (Inkling 2 Mini).**
