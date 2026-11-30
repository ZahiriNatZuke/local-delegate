# Corte de P-4: comando y estado (T48, REQ-047, REQ-054)

Corrida del 2026-11-30 04:24 (hora de Uruguay), en solo lectura sobre el registro real. Solo cifras: nada del contenido del log.

## Comando del corte (2026-12-14)

```
uv run python scripts/measure_cooldown.py --since 2026-09-15 --until 2026-12-14 \
    --exclude <INICIO>,<FIN>
```

- `--before-version` (por defecto `0.57.0`): solo cuentan las filas de versión menor; una fila sin `version` es anterior y cuenta. `--all-versions` quita el filtro.
- `--exclude <INICIO>,<FIN>`: el tramo en que la rama corrió en el daemon como 0.56.0 antes de publicar la 0.57.0. Sus extremos solo se conocen al publicar (T82); queda por anotar aquí entonces.
- El informe avisa de las filas sin `version` posteriores a la primera fila con versión (el escritor debería ponerla) y dice «Medición PARCIAL» mientras los datos no llegan al 2026-12-14.

## Cifras de hoy (ventana 2026-09-15 a 2026-12-14)

| Dato | Valor |
|---|---|
| Medición | **parcial** (el corte es el 2026-12-14) |
| Resultado | no concluyente |
| Delegaciones | 1496 |
| Fallos que cuentan | 17 (mínimo exigido: 10) |
| Episodios de enfriamiento | 1 (mínimo exigido: 5) |
| Filas quitadas por ventanas de prueba | 2769 filas y 1 episodio |
| Filas quitadas por versión >= 0.57.0 | 0 filas y 0 eventos |
| Filas sin versión posteriores a una con versión | 0 |

## Qué falta comprobar

- El daemon instalado hoy es la 0.56.0, que aún no escribe `version` en `cooldown-events.jsonl`: ninguna fila lleva el campo todavía, así que el filtro no ha quitado nada. Tras instalar la 0.57.0 hay que comprobar que las filas nuevas de `cooldown-events.jsonl` llevan `version` (los tests lo comprueban con los escritores reales).
- Con 1 episodio frente a los 5 mínimos, el 2026-12-14 saldrá «no concluyente» salvo que lleguen más episodios.
