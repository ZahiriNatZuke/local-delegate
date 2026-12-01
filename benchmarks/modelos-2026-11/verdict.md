# Veredicto del laboratorio de modelos (T78, 2026-11-30)

Corridas del 2026-11-30 (19:20–19:46, hora de Uruguay) en esta PC (16 GB de VRAM, 32 GB de RAM, navegador abierto),
llama.cpp b12845, instancia de laboratorio de llama-swap en el 9595, con el criterio de [`criteria.md`](criteria.md)
fijado antes. Candidatos aprobados por Yohan el mismo día; `code` no se repitió (Inkling 2 Mini, medido el 2026-11-29).
Cifras de `verdict.py stats` y `decide`; el detalle está en `verdict-<rol>.json` y `results/`.

## `mechanical`: se queda gemma3-4b

| Modelo | Llamadas | Errores | qa | Latencia mediana | Frente al control | VRAM pico | RAM host pico |
|---|---|---|---|---|---|---|---|
| gemma3-4b (control) | 15 | 0 | 1,0 | 289 ms | — | 3,21 GB | 1,64 GB |
| gemma4-e4b-mech | 15 | 0 | 0,967 | 324 ms | ×1,12 | 3,74 GB | 1,46 GB |
| ministral3-8b-mech | 15 | 0 | 1,0 | 385 ms | ×1,33 | 6,24 GB | 1,21 GB |

`forbidden` 0 e inglés 0 en todos. Sin hoja ciega (rol automático). Ningún candidato tiene ventaja: ni +0,05 de
qa, ni más ligero.

## `long`: gana qwen38-27b-long

| Modelo | Llamadas | Errores | Techo | qa | Latencia mediana | Frente al control | VRAM pico | RAM host pico | A ciegas (gana/pierde/empata) |
|---|---|---|---|---|---|---|---|---|---|
| gemma4-26b-a4b (control) | 13 | 0 | 1/1 | 1,0 | 6858 ms | — | 11,62 GB | 2,37 GB | — |
| qwen38-27b-long | 13 | 0 | 1/1 | 1,0 | 7733 ms | ×1,13 | 13,14 GB | 2,97 GB | 7 / 1 / 1 |
| nemotron35-lightning-long | 13 | 0 | 1/1 | 1,0 | 6799 ms | ×0,99 | 9,91 GB | 2,35 GB | 3 / 6 / 0 |

`forbidden` 0 e inglés 0 en todos. Hoja ciega contestada por Yohan (9 pares por candidato, clave abierta después).
Qwen3.8 27B pasa G1–G4 y gana por la ventaja (b), a ciegas. Nemotron queda bloqueado: pierde más pares de los que
gana. En la pasada de recursos, `lint-9k` de Qwen3.8 salió truncado en el primer intento y bien en el segundo.

## `vision`: se queda qwen36-35b-a3b-vision (provisional)

| Modelo | Llamadas | Errores | qa | Latencia mediana | Frente al control | VRAM pico | RAM host pico |
|---|---|---|---|---|---|---|---|
| qwen36-35b-a3b-vision (control) | 6 | 0 | 0,764 | 5779 ms | — | 12,28 GB | 2,86 GB |
| gemma4-12b-vision | 6 | 0 | 0,583 | 1974 ms | ×0,34 | 8,78 GB | 2,79 GB |

Gemma 4 12B no llega al suelo de calidad (Q1: 0,583 < 0,75) ni a la del control (Q2). Con 2 casos, el veredicto es
provisional.

## Qué sigue

El cambio del catálogo por defecto de `long` a Qwen3.8 27B (`config.py`, `MODEL_DEFAULTS` y la config de llama-swap)
es un cambio aparte con sus tests, como dice `criteria.md`.

## Incidencias

- La sonda de recursos no veía el proceso con `--probe-process llama-server` sin `.exe` y anulaba todas las filas sin
  aviso: issue #747, arreglado en la rama (el README ya lo pasa con `.exe`).
