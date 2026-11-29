# Recipe: llama-swap en una RTX 5060 (Blackwell)

Setup de referencia del autor: **llama-swap** sirviendo 4 modelos GGUF en
`127.0.0.1:9292`, sobre una **RTX 5060 Ti 16 GB (Blackwell, sm_120)**. Es el backend
concreto detrás de los defaults del paquete; cámbialo por el tuyo con las env vars.

## Por qué llama-swap

`local-delegate` enruta a 3 *roles* de texto (mecánico, largo y código; el rápido se retiró en la
0.30.0) más el de visión. En 16 GB cada modelo entra de sobra por separado, pero todos cargados a la
vez no caben. **llama-swap**
actúa de proxy OpenAI-compatible y hace *hot-swap*: carga el modelo pedido en VRAM al vuelo y
descarga el anterior. Así un solo endpoint (`:9292/v1`) expone los 4 modelos con **uno a la vez**
en VRAM (default de llama-swap sin `matrix`).

VRAM real medida (ctx 8k, incluye ~1,5 GB de Windows): `gemma3-4b` ~4,8 GB · `llama31-8b` ~7,2 GB ·
`qwen25-coder-14b` (KV en Q4) ~10,3 GB · `qwen35-2b` ~4,9 GB. El coder-14B es el techo y deja
~6 GB de margen.

## Modelos (roles → ids)

| Rol (env) | id en llama-swap | GGUF sugerido |
|---|---|---|
| `LOCAL_DELEGATE_MODEL_MECHANICAL` | `gemma3-4b` | Gemma 3 4B Q4_K_M |
| `LOCAL_DELEGATE_MODEL_LONG` | `gemma4-26b-a4b` | Gemma 4 26B-A4B (MoE, con `-ncmoe`) |
| `LOCAL_DELEGATE_MODEL_CODE` | `inkling2-mini` | Inkling 2 Mini IQ3_S, razona siempre (llama.cpp ≥ b12828; anterior: `qwen36-35b-a3b`, Qwen3.6 35B-A3B, con `LOCAL_DELEGATE_MODEL_CODE=qwen36-35b-a3b`) |
| `LOCAL_DELEGATE_MODEL_VISION` | `qwen36-35b-a3b-vision` | Qwen3.6 35B-A3B + `--mmproj` (desde la 0.55.0; ligera: `gemma4-12b`, Gemma 4 12B, con `LOCAL_DELEGATE_MODEL_VISION=gemma4-12b`) |

Son los defaults del paquete desde la 0.28.0: con estos ids no necesitas configurar nada.
`local-delegate init-llamaswap` agrupa esas entradas de tu `config.yaml` (no las crea). **El `config.yaml` de abajo y las
medidas de VRAM de arriba son del catálogo anterior** (`llama31-8b`, `qwen25-coder-14b`): sirven
como esquema, no como configuración actual. Si tu `config.yaml` sigue con esos ids, renómbralos o
fija `LOCAL_DELEGATE_MODEL_LONG`/`_CODE`/`_VISION` a los que tengas.

## `config.yaml` de llama-swap (esquema)

```yaml
# llama-swap/config.yaml
models:
  gemma3-4b:
    cmd: >
      llama-server --model D:\models\gemma-3-4b-it-Q4_K_M.gguf
      --port ${PORT} --ctx-size 8192 --n-gpu-layers 999 --flash-attn
  llama31-8b:
    cmd: >
      llama-server --model D:\models\Meta-Llama-3.1-8B-Instruct-Q4_K_M.gguf
      --port ${PORT} --ctx-size 16384 --n-gpu-layers 999 --flash-attn
  qwen25-coder-14b:
    cmd: >
      llama-server --model D:\models\Qwen2.5-Coder-14B-Instruct-Q4_K_M.gguf
      --port ${PORT} --ctx-size 8192 --n-gpu-layers 999 --flash-attn
  qwen35-2b:
    cmd: >
      llama-server --model D:\models\Qwen2.5-2B-Instruct-Q4_K_M.gguf
      --port ${PORT} --ctx-size 8192 --n-gpu-layers 999 --flash-attn
```

llama-swap sustituye `${PORT}` por un puerto interno y hace de proxy en `--listen 127.0.0.1:9292`.

## Notas Blackwell (sm_120)

- Usa un build de **llama.cpp / llama-server con CUDA** que soporte Blackwell (sm_120). Si tu
  binario es previo a Blackwell, recompila con el toolkit CUDA correspondiente o usa un release
  reciente que ya lo incluya.
- `--flash-attn` acelera y reduce memoria; verifícalo con tu build.
- `--n-gpu-layers 999` (o `-ngl 99`) sube todas las capas a la GPU. Con 16 GB los Q4_K_M de 4–8B
  van holgados y el 14B (~10 GB, con KV en Q4) cabe con margen.
- La **primera** llamada a cada modelo paga la carga en VRAM (latencia alta puntual); las
  siguientes van calientes. El dashboard lo refleja en "Latencia media".

## Descarga de VRAM (`ttl`)

Cada modelo lleva `ttl: <segundos>` en su `cmd`: son los segundos de **inactividad** tras los que
llama-swap descarga el modelo y libera la VRAM. Es un compromiso:

- **`ttl` alto** (p. ej. 120): delegaciones seguidas no pagan la recarga en frío; la VRAM queda
  ocupada más tiempo tras el último uso.
- **`ttl` bajo** (p. ej. 30): libera la VRAM poco después de un *burst*, sigue caliente para
  llamadas inmediatas de la misma tarea. **Buen equilibrio para delegación desde Claude.**
- **Modelos grandes con `--load-mode mmap`** (MoE con expertos en CPU): además de la VRAM ocupan
  en RAM casi todo el GGUF mientras esperan el `ttl`; dales un `ttl` más corto que al resto. Ver
  [Troubleshooting · Queda muy poca RAM libre](../wiki/Troubleshooting.md#queda-muy-poca-ram-libre-con-un-modelo-grande-cargado).
  Para cambiar el `ttl` de un modelo sin editar a mano: `local-delegate llamaswap residency --ttl
  <modelo>=<segundos>`.

No existe un "descargar en cuanto responde el HTTP": la palanca es `ttl`. Cambiarlo requiere
**reiniciar llama-swap**. El paquete `local-delegate` **no** gestiona la VRAM (es un cliente
genérico); todo esto es responsabilidad de llama-swap.

```yaml
  gemma3-4b:
    cmd: >
      llama-server --model ... --port ${PORT} --ctx-size 8192 --n-gpu-layers 999 --flash-attn
    ttl: 30
```

## Arranque

**Manual:**
```bash
llama-swap --config D:\Projects\llms\llama-swap\config.yaml --listen 127.0.0.1:9292
```

**Auto-arranque desde el MCP (opt-in):** añade este `env` al bloque `local-delegate` de tu
config de Claude para que el MCP levante llama-swap si no está corriendo:

```json
"env": {
  "LOCAL_DELEGATE_AUTOSTART": "1",
  "LLAMASWAP_CONFIG": "D:\\Projects\\llms\\llama-swap\\config.yaml",
  "LLAMASWAP_EXE": "C:\\Users\\<tu-usuario>\\AppData\\Local\\Microsoft\\WinGet\\Links\\llama-swap.exe"
}
```

En Windows, `local-delegate` lanza llama-swap con `CREATE_NO_WINDOW` (consola oculta, sin
ventanas huérfanas de `nvidia-smi`) y el proceso **sobrevive** al MCP.
