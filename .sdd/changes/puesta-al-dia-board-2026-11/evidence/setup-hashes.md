# Hashes y URLs de `resources/setup/profiles.json` (T89, REQ-035)

Sacados el 2026-11-30 sin descargar ningún binario ni modelo. Todas las URLs responden `302` y, siguiendo la redirección, `200` a un `HEAD` (`curl -sI -L --max-time 20 -A claude-code-agent <url>`). Los seis modelos además coinciden con la cabecera `x-linked-etag` de Hugging Face, y los tamaños de `gemma4-26b-a4b`, `qwen36` y `mmproj-F16` coinciden con los ficheros que corren en esta PC.

Consultas:
- GH-llama: `gh api repos/ggml-org/llama.cpp/releases/tags/b12845 --jq '.assets[] | [.name, .digest] | @tsv'`
- GH-swap: `gh api repos/mostlygeek/llama-swap/releases/tags/v255 --jq '.assets[] | [.name, .digest] | @tsv'`
- HF: `curl -s "https://huggingface.co/api/models/<repo>/tree/main?recursive=1"` y campo `lfs.oid` del fichero.

| Entrada | Fichero | Fuente del hash | Estado |
|---|---|---|---|
| llama_cpp.windows | llama-b12845-bin-win-cuda-13.5-x64.zip | GH-llama | verificado, sha256 1eec4679...9fd14 |
| llama_cpp.linux | llama-b12845-bin-ubuntu-vulkan-x64.tar.gz | GH-llama | verificado, sha256 ac8bd88c...12018c |
| llama_cpp.macos | llama-b12845-bin-macos-arm64.tar.gz | GH-llama | verificado, sha256 41f9f565...ffe08 |
| llama_swap.windows | llama-swap_255_windows_amd64.zip | GH-swap | verificado, sha256 14b40b2e...f88aae |
| llama_swap.linux | llama-swap_255_linux_amd64.tar.gz | GH-swap | verificado, sha256 84aa0df0...b1d4 |
| llama_swap.macos | llama-swap_255_darwin_arm64.tar.gz | GH-swap | verificado, sha256 d11b4c73...f531 |
| models.gemma3-4b | unsloth/gemma-3-4b-it-GGUF `gemma-3-4b-it-Q4_K_M.gguf` | HF lfs.oid | verificado, 04a43a22...a7d19 |
| models.gemma4-12b | unsloth/gemma-4-12b-it-GGUF `gemma-4-12b-it-Q4_K_M.gguf` | HF lfs.oid | verificado, 0a270ec9...4e42 |
| models.gemma4-26b-a4b | unsloth/gemma-4-26B-A4B-it-GGUF `gemma-4-26B-A4B-it-UD-IQ4_XS.gguf` | HF lfs.oid | verificado, babd1e38...aecf |
| models.inkling2-mini | ISTA-DASLab/Inkling-2-Mini-GSQ-RCO-GGUF `Inkling-2-Mini-GSQ-RCO-IQ3_S.gguf` | HF lfs.oid | verificado, 8a351537...2aa4cb |
| models.qwen36-35b-a3b-vision | unsloth/Qwen3.6-35B-A3B-GGUF `Qwen3.6-35B-A3B-UD-IQ4_XS.gguf` | HF lfs.oid | verificado, 649d7508...bbb3 |
| models.qwen36-35b-a3b-vision-mmproj | unsloth/Qwen3.6-35B-A3B-GGUF `mmproj-F16.gguf` | HF lfs.oid | verificado, 8971ee4f...887f |

Los hashes completos están en `profiles.json`.

## Lo que cambió respecto a la versión provisional

- llama.cpp Windows: el asset `win-cuda-13.1-x64` no existe en b12845; hoy es `win-cuda-13.5-x64` (el que corre en esta PC, CUDA 13.5).
- llama.cpp Linux y macOS: los assets son `.tar.gz`, no `.zip`; `extract_archive` ya lo soporta. Linux pasa de `ubuntu-x64` (solo CPU) a `ubuntu-vulkan-x64` (sirve a NVIDIA y AMD sin paquete de runtime aparte).
- Modelos: los repos `ggml-org/gemma-4-*`, `ggml-org/inkling-2-mini-GGUF` y los ficheros Q4_K_M de gemma4-26b, Qwen3.6 e Inkling no eran los que se usan. Ahora son los de esta PC: `unsloth` (gemma3-4b Q4_K_M, gemma4-26b y Qwen3.6 en UD-IQ4_XS, mmproj-F16), Inkling 2 Mini en `ISTA-DASLab` GSQ-RCO IQ3_S, y gemma4-12b Q4_K_M de `unsloth` (existe; ya no corre aquí desde el 2026-11-23).
- llama-swap queda en v255 (la que corre aquí); la última es v278, sin cambiar a propósito.

## Perfiles revisados contra la config real de esta PC (`D:\Projects\llms\llama-swap\config.yaml`, 16 GB)

| Nivel / rol | Antes | Ahora | Motivo |
|---|---|---|---|
| 16 `long` (gemma4-26b-a4b) | ctx 16384, `-ncmoe 12` | ctx 38400, `-ncmoe 10` | idéntico al real |
| 16 `code` (Inkling) | ctx 8192, `-ncmoe 12` | ctx 16384, sin `-ncmoe` | el real corre `-ngl 99` completo, sin MoE parcial |
| 16 `vision` (Qwen3.6) | `-ncmoe 20` | `-ncmoe 18` | idéntico al real |
| 24 y 48 `code` | ctx 8192, `-ncmoe` 4 / 0 | ctx 16384, sin `-ncmoe` | igual que el de 16 |
| 8 y 12 | sin cambio | sin cambio | sin referencia real aquí; estimados |

Los niveles 24 y 48 (`long`/`vision`) y los 8/12 siguen siendo estimaciones sin medir en hardware real.

## Cabos sueltos (fuera de los ficheros de T89)

- **cudart de Windows**: el zip de llama.cpp de CUDA no trae las DLL de CUDA (`cublas64_13.dll`, `cudart64_13.dll`...). Se publican aparte: `cudart-llama-bin-win-cuda-13.5-x64.zip`, sha256 `c2bf4cc202bfbaaa7a0b75f5082457c3811326947bb216059b72839d844e9cba` (GH-llama). `plan_artifacts` solo sabe de un asset por sistema: sin ese segundo zip, en un Windows sin CUDA instalado `llama-server` no arranca. Queda como tarea de `setup.py`.
- **Comando generado por `write_swap_config`**: no añade `--jinja`, `--batch-size 2048 --ubatch-size 2048`, `--fit off` ni `--reasoning off`, que la config real sí lleva; el de Inkling necesita además sus flags de razonamiento. Tampoco usa el quant real en el nombre de carpeta. Queda para `setup.py`.
- Si en el futuro Linux debe usar CUDA: `llama-b12845-bin-ubuntu-cuda-13.5-x64.tar.gz` sha256 `d0aa31496e670a93484d78f0eff0d01e38eb25b60bb3dec69d3f00fa88bcd48c` (más su `cudart-llama-b12845-bin-ubuntu-cuda-13.5-x64.tar.gz`, `2a2dc151...f903f906`).
