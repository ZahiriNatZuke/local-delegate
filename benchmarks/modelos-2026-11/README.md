# Laboratorio de modelos nuevos por rol (T77, REQ-101)

Pregunta: ¿hay un modelo nuevo que gane con datos al que está hoy en cada rol (`mechanical` gemma3-4b,
`long` gemma4-26b-a4b, `code` inkling2-mini, `vision` qwen36-35b-a3b-vision)? El criterio y el umbral
están escritos en [`criteria.md`](criteria.md) y [`rules.json`](rules.json) **antes de cualquier corrida**;
no se tocan después. Esta carpeta solo está **preparada**: las descargas, las corridas y el veredicto son
de la sesión principal (T78). Nada de aquí toca la config real de llama-swap, el daemon ni el backend.

## Contenido

- `criteria.md` y `rules.json`: filtros (recursos, fiabilidad, idioma, latencia), calidad y ventaja. El
  modelo actual se queda salvo que un candidato gane según eso.
- `candidates.json`: los 4 controles y 19 candidatos (alias, rol, fuente, cuantización, tamaño, VRAM y RAM
  estimadas, licencia, línea de `llama-server`) más la lista de modelos descartados y por qué.
- `llama-swap-lab.yaml`: config de llama-swap **de laboratorio**, generada de `candidates.json`
  (`run_candidate.py --emit-swap-config`; un test comprueba que no se desfasa). Va en su propio puerto.
- `cases.json`: qué casos corre cada rol y con qué llamada de producción. Los textos son del corpus
  congelado `benchmarks/catalogo-2026-09/` (de este repo público; se verifica su SHA-256 al correr).
- `run_candidate.py`: corre un candidato por el camino de producción (`server.local_*` en un proceso hijo,
  sin respaldo ni enfriamiento, log de uso desechable); JSONL reanudable con puntuación automática.
- `verdict.py`: estadísticas, hoja ciega (roles `long` y `code`) y veredicto según `rules.json`.
- Tests sin red: `tests/test_modelos_lab.py`.

## Candidatos (tamaños leídos de la API pública de Hugging Face el 2026-11-30)

VRAM y RAM son **estimaciones** (pesos + KV + margen), no medidas; el filtro de recursos se decide con la
medida real. Todo cabe en 16 GB de VRAM y en la RAM de una PC compartida de 32 GB solo en la previsión.
Descarga total sin repetir ficheros: 97,8 GiB en 16 ficheros (D: tiene sitio de sobra). Los controles ya
están en disco y no se descargan.

| Modelo (alias) | Rol | Fuente (Hugging Face) | Ficheros (GiB) | VRAM est. | RAM est. | Licencia |
|---|---|---|---|---|---|---|
| `gemma4-e4b-mech` | mechanical | `unsloth/gemma-4-E4B-it-GGUF` | gemma-4-E4B-it-Q4_K_M.gguf (4.64) | 6.2 | 1.0 | apache-2.0 |
| `gemma4-e2b-mech` | mechanical | `unsloth/gemma-4-E2B-it-GGUF` | gemma-4-E2B-it-Q4_K_M.gguf (2.89) | 4.1 | 1.0 | apache-2.0 |
| `ministral3-8b-mech` | mechanical | `mistralai/Ministral-3-8B-Instruct-2512-GGUF` | Ministral-3-8B-Instruct-2512-Q4_K_M.gguf (4.84) | 6.4 | 1.0 | apache-2.0 |
| `granite42-8b-mech` | mechanical | `ibm-granite/granite-4.2-8b-GGUF` | granite-4.2-8b-Q4_K_M.gguf (4.98) | 6.5 | 1.0 | apache-2.0 |
| `gemma4-12b-long` | long | `unsloth/gemma-4-12b-it-GGUF` | gemma-4-12b-it-Q4_K_M.gguf (6.63) | 10.0 | 1.0 | apache-2.0 |
| `ministral3-14b-long` | long | `unsloth/Ministral-3-14B-Instruct-2512-GGUF` | Ministral-3-14B-Instruct-2512-Q4_K_M.gguf (7.67) | 11.5 | 1.0 | apache-2.0 |
| `qwen38-27b-long` | long | `unsloth/Qwen3.8-27B-GGUF` | Qwen3.8-27B-UD-IQ3_XXS.gguf (10.18) | 13.5 | 1.5 | apache-2.0 |
| `nemotron35-lightning-long` | long | `ggml-org/NVIDIA-Nemotron-3.5-Lightning-30B-A3B-GGUF` | NVIDIA-Nemotron-3.5-Lightning-30B-A3B-Q4_0.gguf (17.6) | 11.5 | 9.0 | other (NVIDIA; revisar antes de adoptar) |
| `gptoss20b-long` | long | `unsloth/gpt-oss-20b-GGUF` | gpt-oss-20b-UD-Q4_K_XL.gguf (11.06) | 13.0 | 1.5 | apache-2.0 |
| `qwen38-27b-code` | code | `unsloth/Qwen3.8-27B-GGUF` | Qwen3.8-27B-UD-IQ3_XXS.gguf (10.18) | 12.5 | 1.5 | apache-2.0 |
| `devstral2-24b-code` | code | `unsloth/Devstral-Small-2-24B-Instruct-2512-GGUF` | Devstral-Small-2-24B-Instruct-2512-UD-IQ3_XXS.gguf (8.76) | 10.7 | 1.5 | other (revisar antes de adoptar) |
| `gptoss20b-code` | code | `unsloth/gpt-oss-20b-GGUF` | gpt-oss-20b-UD-Q4_K_XL.gguf (11.06) | 12.5 | 1.5 | apache-2.0 |
| `nemotron35-lightning-code` | code | `ggml-org/NVIDIA-Nemotron-3.5-Lightning-30B-A3B-GGUF` | NVIDIA-Nemotron-3.5-Lightning-30B-A3B-Q4_0.gguf (17.6) | 11.5 | 9.0 | other (NVIDIA; revisar antes de adoptar) |
| `inkling2-mini-q4-code` | code | `unsloth/Inkling-2-Mini-GGUF` | Inkling-2-Mini-UD-IQ4_XS.gguf (14.65) | 12.5 | 7.0 | apache-2.0 |
| `gemma4-e4b-vision` | vision | `unsloth/gemma-4-E4B-it-GGUF` | gemma-4-E4B-it-Q4_K_M.gguf (4.64), mmproj-F16.gguf (0.92) | 7.2 | 1.0 | apache-2.0 |
| `gemma4-12b-vision` | vision | `unsloth/gemma-4-12b-it-GGUF` | gemma-4-12b-it-Q4_K_M.gguf (6.63), mmproj-F16.gguf (0.16) | 8.5 | 1.0 | apache-2.0 |
| `ministral3-14b-vision` | vision | `unsloth/Ministral-3-14B-Instruct-2512-GGUF` | Ministral-3-14B-Instruct-2512-Q4_K_M.gguf (7.67), mmproj-F16.gguf (0.82) | 10.0 | 1.0 | apache-2.0 |
| `qwen38-27b-vision` | vision | `unsloth/Qwen3.8-27B-GGUF` | Qwen3.8-27B-UD-IQ3_XXS.gguf (10.18), mmproj-F16.gguf (0.86) | 12.0 | 1.5 | apache-2.0 |
| `gemma4-26b-a4b-vision` | vision | `unsloth/gemma-4-26B-A4B-it-GGUF` | mmproj-F16.gguf (1.11) | 12.5 | 8.0 | apache-2.0 |

Descartados (en `candidates.json`, `excluded`): Qwen3.8-Flash-Next (177B) y GLM-5.3-Flash (321B) y los
modelos de 74B a 120B no caben; Strata ya se descartó el 2026-11-29; los *abliterated* y *fine-tunes* de
terceros no tienen procedencia ni licencia verificadas. Las licencias `other` se revisan antes de adoptar.

## Cómo correrlo (sesión principal, T78, máquina tranquila, un modelo cada vez)

Desde la raíz del repo, con el navegador abierto como en el uso normal (la medida de VRAM tiene que
incluirlo). Se usa el `.venv` del checkout principal con `PYTHONPATH=src` si se corre desde un worktree.

```powershell
$PY = '.venv\Scripts\python.exe'
$D  = 'benchmarks\modelos-2026-11'
$M  = 'qwen38-27b-code'      # alias de candidates.json
$R  = 'code'                 # su rol
```

**0. Plan sin llamar a nada y sin descargar**

```powershell
& $PY $D\run_candidate.py --candidate $M --output "$D\results\$M.jsonl" --dry
```

**1. Descarga del candidato** (solo en T78; el CLI `hf` ya está instalado; los ficheros
van a `D:\Projects\llms\models\lab\`, carpeta aparte de la de producción)

```powershell
$c = (Get-Content $D\candidates.json -Raw | ConvertFrom-Json).candidates | Where-Object name -eq $M
foreach ($f in $c.files) { hf download $f.repo $f.file --local-dir (Split-Path $f.dest) }
```

Para `gemma4-26b-a4b-vision` solo se baja el `mmproj`; el GGUF es el de `long`, que ya está en disco.

**2. Alta temporal en llama-swap: instancia de laboratorio, NO la real**

```powershell
# Si hace falta regenerar el yaml (un test vigila que coincida con candidates.json):
& $PY $D\run_candidate.py --emit-swap-config $D\llama-swap-lab.yaml
# Dejar libre la GPU: el modelo residente del llama-swap real se descarga solo por su `ttl`
# (60 s, 120 s el rápido); no se edita ni se reinicia el real. Comprobar con nvidia-smi.
D:\Projects\llms\llama-swap-v255\llama-swap.exe --config $D\llama-swap-lab.yaml --listen 127.0.0.1:9595
```

El laboratorio no lleva `apiKeys`. Los MoE (`nemotron35-*`, `inkling2-mini-q4-code`, `gemma4-26b-a4b-vision`)
llevan un `-ncmoe` de partida: ajústalo con `llama-bench` y con `llama-server` real (llama-bench da >= 1 GB
de más) hasta que la VRAM pico con navegador quede por debajo de 14,3 GiB, y deja el valor final anotado en
el veredicto. No se fija `--gpu-luid`.

**3. Corrida por el camino de producción** (una tanda por modelo, de una en una; el control del rol, igual)

```powershell
$EP = 'http://127.0.0.1:9595/v1'
# Control y candidato, el mismo día, con el mismo script (cambia --candidate y el control por los de tu rol):
bash "$HOME/.claude/scripts/pesado.sh" $PY $D/run_candidate.py --candidate gemma4-26b-a4b --endpoint $EP --output $D/results/gemma4-26b-a4b.jsonl
bash "$HOME/.claude/scripts/pesado.sh" $PY $D/run_candidate.py --candidate $M --endpoint $EP --output "$D/results/$M.jsonl"
```

Las corridas son reanudables (una llamada ya `ok` no se repite; un error se reintenta al relanzar). Los
controles son: `gemma3-4b` (mechanical), `gemma4-26b-a4b` (long), `inkling2-mini` (code),
`qwen36-35b-a3b-vision` (vision). Coste aproximado por rol: 6 a 15 llamadas por modelo (3 por caso de
calidad y 1 por caso techo); en `code` el control tarda ~38 s por llamada.

**4. Recursos (filtro G1), con la sonda del propio benchmark**, una pasada por modelo con los casos del rol

```powershell
uv run local-delegate benchmark --endpoint $EP --model $M --label $M `
  --cases benchmarks\catalogo-2026-09\cases.json --role $R --runs 1 `
  --probe-process llama-server.exe --output "$D\results\resources-$M.jsonl"
```

(`--label` tiene que ser el alias: `verdict.py` empareja por él. Hacer lo mismo con el control.)

**5. Hoja ciega (solo `long` y `code`)**

```powershell
& $PY $D\verdict.py sheet --role $R --control inkling2-mini --candidate $M `
  --results $D\results\inkling2-mini.jsonl $D\results\$M.jsonl `
  --sheet-dir $D\sheet --key-dir $D\key --seed 1
```

Yohan contesta `A`, `B` o `=` después de cada `Preferencia:` en `$D\sheet\sheet-$M.md`. La clave
(`$D\key\key-$M.json`) no se abre hasta que termine.

**6. Veredicto**

```powershell
& $PY $D\verdict.py stats  --role $R --control inkling2-mini --candidate $M `
  --results $D\results\inkling2-mini.jsonl $D\results\$M.jsonl `
  --resources $D\results\resources-inkling2-mini.jsonl $D\results\resources-$M.jsonl
& $PY $D\verdict.py decide --role $R --control inkling2-mini --candidate $M `
  --results $D\results\inkling2-mini.jsonl $D\results\$M.jsonl `
  --resources $D\results\resources-inkling2-mini.jsonl $D\results\resources-$M.jsonl `
  --sheet-dir $D\sheet --key-dir $D\key --output $D\verdict-$R.json
```

`--candidate` se puede repetir para varios candidatos del mismo rol; el resultado dice «gana <modelo>» o
«se queda <control>», con las razones de cada filtro que falló. Los resultados (`results/`, `sheet/`, `key/`,
`verdict-<rol>.json`) los commitea la sesión principal junto con `verdict.md` (redactado a partir de ellos
con las cifras que pide `criteria.md`). Si un candidato gana, el cambio de catálogo es un cambio aparte con
sus tests.

## Límites conocidos

- Corpus pequeño por rol y de una sola imagen en `vision`: el veredicto de `vision` es provisional.
- En `code` la puntuación automática solo cubre `boilerplate-156` (por ejecución); lo demás depende de la hoja
  ciega, por eso se corren 3 repeticiones por caso (9 pares).
- Las llamadas de `mechanical` y `vision` van por la tool real, pero con entradas pequeñas: no miden el techo
  de contexto (por eso solo `long` y `code` tienen casos `techo`).
- El orden de carga de modelos en llama-swap añade una carga en frío a la primera llamada de cada tanda: se
  marca `cold` y no cuenta para la mediana de latencia, pero sí consta en el JSONL.
