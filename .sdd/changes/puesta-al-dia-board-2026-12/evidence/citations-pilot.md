# Piloto de citas (REQ-012): parado sin resultado

Fecha: 2026-12-26, horas de Uruguay. Orden: `scripts/adoption_experiment.py --pilot --citations`, 18
corridas previstas.

- Empezó a las 11:28 y se paró a las 11:36 por decisión del dueño, **sin ninguna corrida terminada**.
- La primera delegación, un `local_summarize` de 76 319 caracteres en 3 trozos con las citas apagadas,
  llevaba 8 minutos: la respuesta de un trozo no cabía y se volvía a dividir.
- **No hay veredicto.** Las citas siguen como estaban, encendidas por defecto, y esto no dice nada a favor
  ni en contra de ellas.

## Repeticiones de esa misma delegación, sola

| Cómo | Citas | Resultado |
|---|---|---|
| Por el daemon | encendidas | terminó en 67 s, 1 299 tokens de salida, sin dividir ningún trozo |
| MCP en un proceso aparte, carpeta de datos nueva | apagadas | a los 7,5 min seguía en el trozo 3, con trozos divididos; cortada a los 8 |
| MCP en un proceso aparte, carpeta de datos normal | apagadas | a los 2 min 17 s iba por el trozo 2; cortada a los 150 s |

En el código, `LOCAL_DELEGATE_CITATIONS` solo cambia lo que el programa añade después de la respuesta del
modelo, así que la causa no está aclarada. Antes de repetir el piloto hay que encontrarla.
