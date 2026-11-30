# Criterio y umbral (T71, REQ-093), escritos ANTES de cualquier corrida

Fecha de escritura: 2026-11-30. Este fichero no se cambia después de la primera corrida; si hay que
cambiarlo, se anota por qué en una sección nueva al final y la evaluación se repite desde cero.
(El texto de REQ-093 lo llama `criterio.md`; el nombre vigente es `criteria.md`, en inglés.)

## Pregunta

`local_commit_msg` usa el rol `code`, que desde la 0.56.0 es `inkling2-mini`. La tarjeta original partía
de que Qwen redactaba los commits; esa premisa ya no se cumple. ¿Gana a ciegas `gemma4-26b-a4b` (26B)
a `inkling2-mini` redactando mensajes de commit? **Solo si el 26B gana según lo de abajo, cambia el
modelo por defecto de `local_commit_msg`.** Si no gana, Inkling se queda (carga asimétrica de la
prueba: el cambio exige pruebas, quedarse no).

## Qué se corre

- 30 diffs reales de commits de ESTE repo público (`cases.json`, rol `real`) y 3 de trampa (rol `trap`).
  Ninguno está en el corpus congelado de `benchmarks/afinidad-2026-10/`.
- Cada diff pasa por el camino de producción de `server.local_commit_msg(path=...)` (su prompt, su regla
  de idioma y su map-reduce para diffs grandes), con `LOCAL_DELEGATE_MODEL_CODE` fijado a cada modelo,
  sin respaldo ni enfriamiento y con un log desechable: **una corrida por caso y modelo**, sin
  reintentos a mano (`run_commits.py`). Los dos modelos reciben el mismo diff y las mismas reglas.
- Pares válidos: un caso solo cuenta si ambos modelos terminaron bien (`outcome` ok, no descartado).
  Se exigen **al menos 28 de 30 pares reales**; con menos, la tanda no vale y se repite.

## Qué se juzga (a ciegas, por una persona)

La hoja se arma con `scripts/pair_sheet.py generate-commit`: diff, mensaje A y mensaje B, sin nombres,
con el lado repartido en permutación equilibrada y 3 trampas mezcladas. Por cada mensaje:

1. **Inventa** (`s`/`n`): ¿afirma algo que el diff no respalda o que es falso?

Y por cada par, **preferencia** (`A`, `B` o `=`). Un `=` no cuenta para ninguno.

## Control de la hoja (las trampas) y parada anticipada

Las 3 trampas son mensajes bien escritos pero que no describen el cambio principal (genérico,
cambio secundario, asunto de otro commit de la misma zona). **La hoja es válida solo si la persona
prefiere al modelo sobre la trampa en al menos 2 de las 3.** Si prefiere la trampa en 2 o más, la hoja
se descarta y no cuenta como evidencia.

## Umbral

Sea `n` el número de pares reales válidos (28 a 30), `inv_26` y `inv_ink` los mensajes marcados
«inventa» de cada modelo, y `pref_26` / `pref_ink` los pares preferidos (sin contar empates).

**El 26B gana si y solo si se cumplen las tres:**

1. `inv_26 <= 2` (como mucho 2 invenciones de 30; con `n < 30`, el mismo 2: no se escala hacia arriba).
2. `pref_26 > pref_ink` (el 26B gana más pares de los que pierde).
3. Y además, una de estas:
   - `pref_26 >= ceil(2n/3)` (20 de 30; 19 de 28), o
   - `inv_ink > 2` (Inkling pasa del umbral de invenciones y el 26B no).

**En cualquier otro caso Inkling se queda**, incluido: `inv_26 > 2` (el 26B inventa demasiado);
ambos dentro del umbral y preferencia del 26B por debajo de dos tercios; `pref_26 <= pref_ink`; empate técnico.

Motivo de los números: 2 de 30 es el tope de invenciones que ya fijó `reglas.json` de la evaluación de
afinidad (`max_made_up_26b`); 20 de 30 es la mayoría de dos tercios (p unilateral ≈ 0,05 si no hubiera
preferencia real), para que un cambio de modelo no salga de una diferencia de azar.

## Qué NO decide

Latencia, memoria y coste: se registran en las filas del JSONL pero no entran en el veredicto. Una
ventaja de velocidad del 26B no compensa perder en invenciones o en preferencia.

## Veredicto (se escribe en `verdict.md` de esta carpeta tras T78)

Cifras `n`, `inv_26`, `inv_ink`, `pref_26`, `pref_ink`, empates, resultado de las trampas, y la frase
«gana el 26B» o «Inkling se queda». Si gana el 26B, se cambia el modelo por defecto de
`local_commit_msg` con test en `tests/test_commit_role.py`.

## Parada anticipada

`read-commit --partial` puede decir «puedes parar» (`rules.json`, `early_stop: true`) solo si las 3
trampas están contestadas y la hoja vale, y además el 26B ya pasa de 2 invenciones o va perdiendo por
más pares de los que quedan sin contestar. En los dos casos el 26B ya no puede ganar, así que parar no
cambia el veredicto.
