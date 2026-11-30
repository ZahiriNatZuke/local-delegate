# Verification: Puesta al día: board, issues y versión nueva en un solo PR

## Environment

- Revision:
- Relevant runtime and tool versions:

## Evidence

<!-- One row per requirement. Result is pass, fail or skip; skip needs evidence explaining why. -->

| Requirement | Check performed | Result | Evidence |
| --- | --- | --- | --- |
| REQ-001 | TBD | TBD | TBD |

## Commands

<!-- One row per command declared in .sdd/project.json (test, lint, typecheck, build, format, ...).
Without a declaration, list what was run. Never invent a command. -->

| Command | Run | Result | Evidence |
| --- | --- | --- | --- |
| TBD | TBD | TBD | TBD |

## Quality checks

- [ ] Project-native tests pass.
- [ ] Lint, formatting, type checking, and build checks pass where applicable.
- [ ] Secret scanning passes.
- [ ] No unrelated changes are present.

## Deviations and residual risk

- Record skipped checks, known limitations, and why the evidence is still sufficient or not.

## T2: historial de los dos tests intermitentes (REQ-018)

Fuente: `gh run list --workflow ci.yml --limit 150` (de 2026-11-16 09:04 a 2026-11-29 23:32, hora de
Uruguay) y `gh run view <id> --log-failed` de las 17 corridas en `failure`. Las horas de abajo van en
hora de Uruguay (UTC−3). La ventana es corta: el historial de Actions que se pudo leer arranca el
2026-11-16.

Corte de referencia: el #730 (`9d113112`) se mezcló el 2026-11-23 a las 21:39. Hay 11 corridas de
`ci.yml` posteriores: 10 en verde y 1 en curso (la de esta rama). Ninguna en rojo.

| Test | Fallos vistos | Cuándo | Veredicto |
| --- | --- | --- | --- |
| `test_resets_in_the_backlog_do_not_take_the_listener_down_on_windows` | 1 (en `main`, job de Windows, con `WinError 10061`) | 2026-11-23 19:05, antes del #730 | Cerrar: el fallo fue bajo `-n auto`, que es lo que el #730 sacó al paso en serie; 10 corridas posteriores en verde |
| El test de macOS del panel (`tests/test_dashboard_ui.py`) | 0 | no aparece en ninguna de las 17 corridas rojas | Cerrar: no hay fallo registrado; los rojos de macOS de la ventana son de otros tests (tiempos de `locate`, 2026-11-23 12:30, ya arreglados por el #730, y la tabla de precios del 2026-11-16, que cubre este mismo cambio) |

Otros rojos de la ventana, todos del 2026-11-23 y de tests de tiempo en pared, atribuidos al #730:
`hostile_input[role-repeated]` y `[equal-counts-calls]` (08:01 y 08:04), `test_a_hostile_line_costs_linearly`
(17:25 a 17:43), `test_the_analysis_is_linear` y `test_the_clean_line_check_is_linear` (09:14 y 19:00),
`test_one_megabyte_under_a_second` (12:24 y 12:48). Después del #730 no se repite ninguno.

Límites de la conclusión: el reintento del paso en serie (`real_io`) puede tapar un fallo único del
listener sin que la corrida salga roja; no se revisó el log de cada corrida verde en busca de ese
reintento. Si el test vuelve a fallar con `WinError 10061` en el paso en serie, ya no es carga: es el
listener y hay que abrir un issue.

Caso aparte que sí era un defecto y está arreglado en T2: la corrida roja del 2026-11-16 14:07
(`vigilante/precios`) falló en `tests/test_pricing.py::test_the_table_covers_the_13_ids` porque el test
fijaba la lista de ids de `prices.json`. Los tests de precios leen ahora `tests/fixtures/frozen_prices.json`
y solo el test de carga sin red mira la tabla real.
