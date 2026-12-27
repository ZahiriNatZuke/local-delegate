# Issue 825: causa, corridas y arreglo

Investigado el 2026-12-26 (hora de Uruguay) por un agente de solo lectura, con el backend real
(`qwen38-27b`, rol `long`), de una corrida en una. Documento: `docs/wiki/Integration-install.md` de
`v0.58.2` (76 319 caracteres, 3 trozos), `max_words=600` y un `focus` que pide «sección por sección».

## Causa

Ni las citas, ni la carpeta de datos, ni la vía (stdio o daemon). La diferencia era
`LOCAL_DELEGATE_STRUCTURED_SUMMARY`: el daemon de la máquina resume por secciones y el proceso stdio
de la medición lo hacía en prosa, que es el valor por defecto. El camino en prosa pedía a cada trozo
todas las palabras de `max_words` y, al dividir un trozo cuya salida se cortó, otra vez todas a cada
parte: dividir no acortaba la salida.

## Corridas (una variable cada vez)

| Corrida | Vía | Código | Por secciones | Citas | Segundos | Divisiones |
| --- | --- | --- | --- | --- | --- | --- |
| E | daemon | 0.58.2 | sí | sí | 57 | 0 |
| C | stdio | rama | sí | no | 71 | 0 |
| C2 | stdio | rama | sí | sí | 79 | 0 |
| B | stdio | rama | **no** | no | 228 | 0 |
| F | stdio | 0.58.2 | **no** | no | 321 | 1 |
| D | stdio | 0.58.2 | **no** | sí | 442 | 2 |
| G3 | stdio | arreglo en memoria | no | no | 134 | 0 |
| G4 | stdio | arreglo en memoria | no | no | 153 | 0 |
| H1 | stdio | **arreglo de la rama** | no | no | 168 | 0 |

C frente a B cambia solo el interruptor (71 s frente a 228 s). C2 descarta las citas; E, la vía.

En H1 los tres trozos pidieron 398, 225 y 279 palabras (antes, 600 cada uno) con el mismo tope de
1864 tokens, y escribieron 939, 615 y 596 tokens con `finish_reason: stop`. El paso final (`reduce`)
llegó a su tope (1864 tokens, `length`), como en la corrida B de antes del arreglo: el modelo escribe
más de lo pedido y el resultado lo avisa. Eso no cambia con este arreglo.

## Arreglo

`local_summarize`, camino en prosa: cada trozo pide su parte de `max_words` según su tamaño, con un
margen de 1,5 y un mínimo de 80 palabras (`SUMMARY_MAP_WORDS_MARGIN`, `SUMMARY_MAP_MIN_WORDS`); una
parte pide menos que el trozo del que sale (salvo cuando el trozo ya está en el mínimo de 80: con
las 150 palabras por defecto y tres trozos o más, trozo y parte piden 80); el tope de salida no baja (bajarlo con las palabras volvió
a cortar en una de dos corridas de prueba). El margen es una elección, no un valor medido.

Tests: `tests/test_summarize_map_words_share.py`. Mutante (sin el reparto): fallan
`test_each_piece_is_asked_for_its_share_and_the_reduce_for_all` y
`test_a_part_of_a_cut_piece_is_asked_for_less_than_the_piece`.

De paso: `local_status` dice qué camino de resumen usa el proceso, y `scripts/adoption_experiment.py`
fija ese interruptor igual en los dos brazos.

## Límites

- No se midió la calidad del resumen con el arreglo; solo tiempo, cortes y tokens.
- Tres corridas con el arreglo (dos en memoria y una con el código de la rama).
- El camino en prosa sigue teniendo un paso final que el de secciones no tiene.
