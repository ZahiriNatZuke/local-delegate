# Medición de control (REQ-010, REQ-011)

Fecha: 2026-12-26. Piezas medidas: local-delegate 0.58.2 (es). Fuentes: `D:\ld-control\results.jsonl`
(60 filas), `D:\ld-control\run.log` (informe JSON al final) y la salida de
`D:\Projects\ld-wt-bench\scripts\control_recount.py --bench D:/ld-control` (ese script no está en
esta rama).

## Método

- Banco: `scripts/control_measurement.py`; modelo por defecto `opus`; `claude -p`.
- 15 tareas, cada una en un proyecto ajeno al repo, con un fichero grande (`DOCUMENT_BYTES` = 48 KB)
  y un dato plantado. El encargo no menciona delegar.
- Cuatro brazos, una corrida por tarea: `control` (sin local-delegate), `default` (4 tools fijas),
  `no_pinned` (`pinned_tools: []`), `no_memory` (sin el bloque de `CLAUDE.md`).
- 60 corridas válidas de 60, un intento cada una.
- `delegated`: fila de uso de una tool `local_*` de la corrida. `correct`: dato acertado sin ninguna
  lectura del fichero grande (entera, por rango o volcado por shell).

## Resultados

| Brazo | Delegó | Correctas | «asked» | «light» | Dato acertado | USD total | USD medio |
|---|---|---|---|---|---|---|---|
| `control` | 0 | 0 | 0 | 0 | 15 | 3,24 | 0,216 |
| `default` | 15 | 9 | 15 | 15 | 15 | 2,08 | 0,139 |
| `no_pinned` | 15 | 9 | 15 | 15 | 15 | 2,56 | 0,171 |
| `no_memory` | 14 | 4 | 14 | 15 | 15 | 2,36 | 0,158 |

La columna «asked» cuenta las tareas en las que el propio modelo llamó a una tool `local_*` sobre el
fichero y la llamada funcionó; «light», las respuestas correctas con como mucho un 20 % del fichero
cargado por `Read`, `Grep` o el shell.

`default` frente a `control` (15 tareas pareadas): coste 35,8 % menor (3,24 a 2,08 USD); tokens
totales 26,8 % mayores (1 090 406 a 1 382 321).

Tokens medios por corrida:

| Brazo | Entrada | Salida | Lectura de caché | Escritura de caché |
|---|---|---|---|---|
| `control` | 4,3 | 776,6 | 48 058,2 | 23 854,7 |
| `default` | 5,7 | 1 350,5 | 78 802,9 | 11 995,5 |
| `no_pinned` | 9,3 | 1 396,2 | 96 192,4 | 15 445,5 |
| `no_memory` | 7,9 | 1 611,3 | 107 147,3 | 12 991,4 |

## Regla y veredictos

Regla (REQ-011): se quita por defecto si en el brazo «sin» las tareas con delegación no bajan más de
1 de 15 frente a `default` y las correctas no bajan; con menos de 12 corridas válidas en un brazo,
«no concluyente». El recuento exige además que el recuento oficial y los dos nuevos digan «quitar».

| Recuento | Delegación / correcta usadas | Tools fijas | Bloque de `CLAUDE.md` |
|---|---|---|---|
| oficial | `delegated` / `correct` | quitar (15 y 9 frente a 15 y 9) | se queda (14 y 4 frente a 15 y 9) |
| «asked» | `asked` / `correct` | quitar (15 y 9 frente a 15 y 9) | se queda (14 y 4 frente a 15 y 9) |
| «light» | `asked` / `light` | quitar (15 y 15 frente a 15 y 15) | quitar (14 y 15 frente a 15 y 15) |

- **`pinned_tools`: quitar.** Los tres coinciden. Pasa a lista vacía por defecto.
- **Bloque de `CLAUDE.md`: se queda como está.** No coinciden.

## Límites

- Una corrida por tarea y brazo: con ese tamaño y sin efecto real, la regla puede decir «quitar» cerca
  de la mitad de las veces.
- `no_memory` mide «sin bloque», no «bloque de dos líneas».
- `no_pinned` costó más que `default` (2,56 frente a 2,08 USD) y leyó más caché; la regla no mira el
  coste.
- Hubo dos o tres llamadas ajenas al backend durante la medición (anotado por quien la corrió; no
  figura en los ficheros). Solo afectan a la latencia, que no se usa.
- El recuento «light» y «asked» se fijó antes de conocer los totales, según la cabecera de su script.

## Diferencias con una instalación real (del informe)

- El bloque de `CLAUDE.md` va en `.claude/CLAUDE.md` del proyecto, no en el del usuario.
- La skill va en `.claude/skills/` del proyecto, no en la del usuario.
- El plugin se carga con `--plugin-dir` (id `local-delegate@inline`) y sus opciones por `--settings`,
  sin marketplace.
- El MCP entra con `--mcp-config`; con `--mcp-command` es esa orden y no la entrada instalada.
- El mod no llega al daemon de la máquina (sin token): clasifica con un proceso.
- `claude -p` no interactivo: no se ejercen la banda de estado ni las órdenes del mod, y los permisos
  van por `--allowedTools`.
- Se leen de la carpeta de datos de la persona el idioma y el interruptor de delegación.
- Las transcripciones quedan en `~/.claude/projects` de la persona; la marca del mod se borra al
  terminar cada corrida.
- La sesión es la de la persona: el motor le da al modelo el correo de la cuenta en todos los brazos.

## Aplicado en el código

- `userConfig.pinned_tools.default` y `DEFAULT_PINNED` vacíos; con la opción sin guardar, el latido
  dice `pinned-tools: off`.
- Tests: `tests/test_mod_static.py`, `mod/pinned-tools.test.ts` (con la lista puesta a mano) y
  `mod/common.test.ts`.
- El bloque de `CLAUDE.md` no cambia.
