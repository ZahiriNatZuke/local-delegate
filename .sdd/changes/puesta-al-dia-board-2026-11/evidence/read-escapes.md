# Lecturas grandes que escapan al bloqueo (REQ-024)

Medido con `scripts/measure_read_escapes.py` sobre los transcripts de Claude Code de esta PC, el
2026-11-30 a la 01:09 (hora de Uruguay). Solo cifras agregadas por vía: sin rutas, comandos ni
contenido. Lectura grande = fichero de 8 KB o más (el tamaño es el de hoy en disco). Ventanas de
`test-window` excluidas.

## Qué cuenta como escape

- **Bloqueada**: las dos vías que el hook frena (`Read` entero y `cat X` simple).
- **Dirigida**: franjas, `sed -n`, `head`/`tail`, `grep`, `awk`. Son lo que el mensaje de bloqueo manda
  hacer; no son un escape.
- **Escape**: lo demás que trae un fichero entero sin bloqueo (`cat X | …`, `cat` con opciones,
  `python -c "open(…)"`, `git show`, tools de lectura de otros MCP).
- **Hueco**: un escape cuyas lecturas grandes que llegaron al contexto superan el 5 % de todas las
  lecturas grandes.

## Resultado

| Ventana | Lecturas grandes | Escapes que llegaron al contexto | Parte | Huecos (>5 %) |
|---|---|---|---|---|
| 30 días (512 transcripts) | 5 759 | 62 | 1,08 % | ninguno |
| 90 días (1 524 transcripts) | 25 128 | 164 | 0,65 % | ninguno |

Escapes de los 30 días, por vía: `cat` con tubería (a `head`/`tail` u otra) 50 (0,87 %), `cat` con
opciones 5 (0,09 %), otros comandos de shell 7 (0,12 %). En 90 días: 147 (0,59 %), 9 y 8.

Para comparar, el `Read` entero y el `cat` simple (lo que sí se bloquea) pesan 4,4 % y 1,3 % de las
lecturas grandes a 30 días: el bloqueo cubre más que cualquier escape medido.

## Lo que esta medición no puede ver

Estas vías no tienen tamaño medible (casi todas no traen una ruta que se pueda resolver), así que no
entran en las lecturas grandes: `python -c "open(…)"` (1 633 lecturas en 30 días; 7 178 en 90),
`git show` (115; 269), las tools de lectura de otros MCP como `obsidian`, `markitdown`, `pycharm`
(118; 413). Además, entre `cat` con tubería, 429 de 887 lecturas tienen el fichero hoy en disco; el
resto ya no existe (worktrees y temporales borrados). Es una cota inferior. Codex tampoco se mide
(guarda las órdenes como código y usa el mismo clasificador).

## Decisión (la fijada por el usuario)

Ningún hueco pasa del 5 %: **no se cierra nada en el clasificador** y el hook sigue como está (falso
negativo antes que falso positivo). `cat` con tubería a `head`/`tail`, el primero de la lista, queda en
0,87 % de las lecturas grandes. Queda anotado que `python -c "open(…)"` es el único candidato que la
medición no puede descartar; si se quiere saber, hace falta registrar el tamaño en el momento de la
lectura (no a posteriori), cosa que hoy no hace ningún hook.

Reproducir: `uv run python scripts/measure_read_escapes.py --days 30` (y `--days 90`).
