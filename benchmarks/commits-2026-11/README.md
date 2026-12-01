# Evaluación a ciegas de mensajes de commit: Inkling frente al 26B (T71, REQ-093)

Pregunta: ¿gana a ciegas `gemma4-26b-a4b` a `inkling2-mini` (el rol `code` desde la 0.56.0)
redactando mensajes de commit con `local_commit_msg`? El criterio y el umbral están escritos en
[`criteria.md`](criteria.md) **antes de cualquier corrida**; no se tocan después. Esta carpeta solo está
**preparada**: las corridas y el veredicto son de la sesión principal (T78).

## Contenido

- `criteria.md`: criterio, umbral (como mucho 2 invenciones de 30; preferencia a ciegas de dos tercios) y
  control de trampas. El 26B solo cambia el modelo por defecto si gana ahí.
- `cases.json` y `fuentes/`: 33 diffs de commits reales de este repo público (30 `real`, 3 `trap`), con
  su hash en el campo `commit` y el SHA-256 de cada fichero. Ninguno está en `benchmarks/afinidad-2026-10/`.
  Tamaños de 619 B a 58 KB. Se descartaron los diffs con algo con forma de secreto.
- `traps.json`: las 3 trampas (asunto de otro commit de la misma zona, cambio secundario, genérico).
- `rules.json`: `max_made_up_26b = 2`, parada anticipada activa.
- `run_commits.py`: corre un modelo por el camino de producción (`server.local_commit_msg(path=...)`).

## Cómo correrlo (sesión principal, máquina tranquila, un modelo cada vez)

Desde la raíz del repo, con las claves ya en el entorno (el script no las lee ni las imprime):

```bash
PY=.venv/Scripts/python.exe
D=benchmarks/commits-2026-11

# 0. Plan sin llamar a nada
$PY $D/run_commits.py --model inkling2-mini --label inkling2-mini --output $D/results/inkling2-mini.jsonl --dry

# 1. Una tanda por modelo, de una en una (llama-swap solo carga uno): 33 llamadas cada una
bash ~/.claude/scripts/pesado.sh $PY $D/run_commits.py --model inkling2-mini --label inkling2-mini --output $D/results/inkling2-mini.jsonl
bash ~/.claude/scripts/pesado.sh $PY $D/run_commits.py --model gemma4-26b-a4b --label gemma4-26b-a4b --output $D/results/gemma4-26b-a4b.jsonl

# 2. Hoja ciega (30 pares + 3 trampas); la clave va en otra carpeta
$PY scripts/pair_sheet.py generate-commit --cases $D/cases.json --traps $D/traps.json --rules $D/rules.json \
    --label-26b gemma4-26b-a4b --label-qwen inkling2-mini \
    --sheet-dir $D/sheet --key-dir $D/key $D/results/gemma4-26b-a4b.jsonl $D/results/inkling2-mini.jsonl

# 3. Yohan contesta $D/sheet/sheet-1.html (exporta JSON) o $D/sheet/sheet-1.md; ¿puedo parar ya?
$PY scripts/pair_sheet.py read-commit --key $D/key/key-1.json --rules $D/rules.json --md $D/sheet/sheet-1.md --partial

# 4. Hoja entera: el juicio destapado
$PY scripts/pair_sheet.py read-commit --key $D/key/key-1.json --rules $D/rules.json --md $D/sheet/sheet-1.md --output $D/judgement.json
```

Notas: `--label-qwen` es el nombre histórico de la opción; aquí lleva a Inkling. Con
`--seed N` en el paso 2 la hoja se repite igual. Las corridas son reanudables (un caso ya hecho no se
repite). Un caso en `error` se reintenta al relanzar; `generate-commit` toma el último intento. Hacen falta
al menos 28 pares reales válidos (`criteria.md`); lo que falte sale en `omitted` de la clave.
Los resultados (`results/`, `sheet/`, `key/`, `judgement.json`) los commitea la sesión principal junto con
`verdict.md`. La clave no se abre antes de que Yohan termine de contestar.

## Límites conocidos

- Los diffs vienen del propio repo: algunos nombran los modelos (`inkling2-mini`); la persona podría
  reconocerlos, pero los mensajes y los campos del par no llevan ningún nombre.
- Una persona, una hoja: la preferencia mide su criterio sobre este repo, no un promedio.
- El 26B y Inkling pasan por el mismo código de producción; un cambio en `local_commit_msg` entre la
  corrida de un modelo y la del otro invalidaría la comparación (correr los dos el mismo día, sin
  tocar `server.py` entre medias).
