# Lecturas grandes que escapan al bloqueo (T16, REQ-008)

Medido con `scripts/measure_read_escapes.py --days 30 --json` y `--days 90 --json` sobre los transcripts de
esta PC el 2026-12-24 a las 00:33 (hora de Uruguay). Solo cifras agregadas por vía: sin rutas, órdenes ni
contenido. Lectura grande = fichero de 8 KB o más (tamaño de hoy en disco). Ventanas `test-window` excluidas.
Novedad frente a la medición del 2026-11-30: entran las sesiones de Codex y se cuentan aparte las lecturas
que frenó el mod.

## Resultado

| Ventana | Cliente | Transcripts | Lecturas grandes | Bloqueadas por el hook | Frenadas por el mod | Dirigidas | Escapes que llegaron al contexto | Parte | Huecos (>5 %) |
|---|---|---|---|---|---|---|---|---|---|
| 30 días | Todos | 654 | 20 912 | 2 | 56 | 18 891 | 394 | 1,88 % | ninguno |
| 30 días | Claude Code | 634 | 20 714 | 2 | 56 | 18 758 | 339 | 1,64 % | ninguno |
| 30 días | Codex | 20 | 198 | 0 | 0 | 133 | 55 | 27,8 % | `cat` con tubería (22) y `cat` parcial (33) |
| 90 días | Todos | 1 969 | 38 727 | 245 | 216 | 35 394 | 515 | 1,33 % | ninguno |
| 90 días | Claude Code | 1 857 | 38 456 | 245 | 216 | 35 222 | 431 | 1,12 % | ninguno |
| 90 días | Codex | 112 | 271 | 0 | 0 | 172 | 84 | 31,0 % | `cat` con tubería (42) y `cat` parcial (42) |

Escapes de todos los clientes a 30 días, por vía: `cat` con tubería 356 (1,68 % de las lecturas grandes),
`cat` parcial 39 (0,19 %), otras órdenes de shell 3.

## Lo que esta medición no puede ver

Vías sin tamaño medible (no traen una ruta que se pueda resolver), que no entran en las lecturas grandes: a
30 días, `python -c` 3 085 lecturas, `git show` 94 y tools de lectura de otros MCP 209; a 90 días, 8 876, 334
y 550. En Codex, 136 órdenes no tenían texto legible frente a 1 697 llamadas leídas. Es una cota inferior.

## Lectura con la regla fijada

- **Claude Code:** ningún escape pasa del 5 % (el mayor, `cat` con tubería, queda en torno al 1,6 %). No se
  toca el clasificador para Claude Code.
- **Codex:** `cat` con tubería y `cat` parcial pasan del 5 % de las lecturas grandes de Codex en las dos
  ventanas (11 % y 17 % a 30 días; 15 % y 15 % a 90). La muestra es pequeña (198 y 271 lecturas grandes) y en
  ella no aparece ninguna lectura bloqueada ni frenada, así que antes de cerrar nada hay que comprobar dos
  cosas: que el lector reconoce un bloqueo en una sesión de Codex, y qué hace hoy el hook de Codex con esas
  dos formas. Es la tarea T36 del plan; si el hueco es real, se cierra en el camino de Codex con sus tests.
