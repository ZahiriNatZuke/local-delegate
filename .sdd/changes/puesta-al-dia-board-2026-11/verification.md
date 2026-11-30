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

## T7: ruido del detector de nombres propios y términos técnicos (REQ-003)

Medido el 2026-11-30 sobre los resúmenes guardados en el repo: las 306 respuestas de las tandas
`main`, `c1` y `c2` de `.sdd/changes/english-names-bilingual-output/evidence/B2f/runs/`, cada una
contra su entrada (`b2f-set.json`). Son resúmenes de logs de lint (ruff, biome, tsc), no de prosa:
el repo no guarda el texto de los resúmenes de `local_summarize` (el log de uso solo guarda
tamaños), así que esta es la única colección de pares entrada y resumen que se pudo usar, como en
#630 (36 de 90 con cifras, 0 de 20 con tabla). El guion de medición no entra en el repo.

| Versión del detector | Resúmenes con algún aviso de nombre | Qué dispara |
| --- | --- | --- |
| Primera (mayúscula a mitad de frase, forma mixta, `x.y`, guion) | 288 de 306 | «Claude» del recibo de ahorro (270) y títulos en Title Case |
| Sin el recibo y con etiquetas (encabezados, negritas, palabra antes de «:») solo por forma | 13 de 306 | verbos y sustantivos sueltos tras una negrita o entre paréntesis |
| Final (lo anterior más «tras negrita» y «paréntesis con más palabras») | 2 de 306 (0,7 %) | «TypeScript», que el log de tsc no escribe |

Control positivo: añadiendo a cada resumen la frase «Se compara con Ollama y se usa vLLM junto a
llama.cpp, según Zephyrix» el detector marca los 4 términos en las 306 (306 de 306). Límites: el
corpus es de lint, con muchos nombres de fichero que el recibo y el código cubren; sobre prosa libre
(transcripciones, informes) el ruido puede ser mayor y se mide en la prueba en vivo con la
transcripción de #733. Una capitalizada suelta dentro de una etiqueta con forma de frase (primera
palabra de una viñeta tras «:») no se juzga: se prefirió perder esos casos antes que el 94 % de ruido.

Batería de fidelidad (`scripts/fidelity_suite.py --offline`): 8 casos, los 8 fallan con la
grabación mala y los 8 pasan con la buena. El caso de #733 corre ahora además `grounding.check`
sobre la salida: la buena grabada no da ningún hallazgo y la mala marca `Zephyrix`, `Quorrel` y
`Vantaris`. El caso nuevo `n593_focus_heading_children` (REQ-064) corre `_focus_missing`: la
grabación mala (encabezado con subtítulos pelados) avisa y la buena (texto bajo los subtítulos) no.

## T42 — punto de control en vivo tras la ola 6 (2026-11-30, 01:46–01:54 hora de Uruguay)

Rama de integración instalada en el daemon con `uv tool install --force --reinstall --no-cache ".[llamaswap]"`
y un solo reinicio; todas las llamadas dentro de `test-window` (`fidelity-suite`, `fidelity-suite-diag`,
`puesta-al-dia-ola6`).

Batería en vivo (`evidence/fidelity-after.json`) frente a la de antes (`evidence/fidelity-before.json`):

| Caso | Antes | Después |
|---|---|---|
| n586_empty_source | falla | falla (el modelo rellena `comments_*` con el `body`; lista vacía) |
| n593_focus_heading_children | — | pasa |
| n733_focus_terms | falla (inventa Zephyrix, Quorrel, Vantaris) | falla solo por el checker: puntúa «Claude» del pie que pone el programa; el resumen dice que el texto no los menciona |
| n735_jsonl_crossed | falla | pasa |
| n736_two_repos | falla | pasa |
| n738_budget | falla (51 palabras para 20) | falla (39 para 20, con aviso; relleno del modelo con todo OK) |
| n738_unittest_counts | falla | pasa |
| n739_chunked_budget | falla | pasa |

Total: 7 de 7 fallaban; ahora 3 de 8. Los tres vuelven a arreglo (commits «T42»): checker y grounding
ignoran las líneas del programa; campo de fuente vacía por programa con aviso y un reintento;
`local_lint_summary` sin modelo cuando el programa ya leyó que todo pasa. La batería se repite tras
integrarlos.

#737 con Inkling: `local_explain_code` sobre un `.py` de 34 KB (38 254 caracteres, 3 partes, 4 pasadas)
respondió el rol `code` en 86 s, **sin 500 y sin aviso de respaldo**. Rama de T13: (b), no se repite;
queda el aviso con la causa para cuando vuelva a pasar.

Rol `long`: `local_summarize` sobre 47 193 caracteres densos (wiki de tools) en 29 s, sin error ni
respaldo. Rama de T13: no hace falta arreglo del rol `long`.

### T42, segunda pasada (2026-11-30, 02:16 hora de Uruguay), con los tres arreglos integrados

Batería en vivo: **1 de 8** falla (antes de la puesta al día, 7 de 7). Pasan n733 (sin el falso
«Claude» del pie), n738_budget (respuesta solo del programa, sin llamar al modelo) y el resto.
n586 ya no rellena `comments_authors_and_gist` con el `body` (sale null con `empty_source_keys`, que
es el defecto del issue), pero `review_adjustments_requested` sigue null en 3 de 3 repeticiones: el
modelo no saca el dato del `body` cuando `reviews` está vacío. No inventa nada; es un dato que no
encuentra. Probé una nota de reintento que nombra los campos null y no cambió nada en 3 repeticiones,
así que no se queda. Se deja anotado como límite del modelo, no como arreglo pendiente.
Suite entera de la rama: 9 496 pasan; el único rojo (`test_cached_check_is_fast`, que medía con
reloj) se cambió por un conteo de resoluciones.

### T42, rol `long` con entrada densa (2026-11-30, 03:17 hora de Uruguay; S-7 del segundo juez de T44)

`local_summarize` sobre los primeros 48 000 caracteres de `uv.lock` (lockfile, muchos tokens por carácter)
dentro de `test-window`: respondió en 48 s, sin rechazo por contexto ni respaldo. Salió un aviso de
grounding por «Windows», que la entrada no trae tal cual: el lockfile dice `sys_platform == 'win32'` y el
modelo lo nombra. Falso positivo menor del detector de nombres; queda como nota.
