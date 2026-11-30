**English** · [Español](Backend-versions.md)

# Backend and reference workspace versions

`local-delegate` is a **generic client** for any OpenAI-compatible endpoint: it **does not install or pin versions** of `llama-server`/`llama-swap`, and it works with Ollama, LM Studio, or vLLM without any of this. This page is merely a **proven reference**: the versions and folder layout with which the author verifies each release. Neither a requirement nor an obligation — just a suggestion.

## Tested versions

| Component | Tested version | Verified | Notes |
|---|---|---|---|
| `local-delegate` | 0.14.0 | 2026-07-30 | this release |
| `llama-server` (llama.cpp) | **b12845** | 2026-11-29 | RTX 5060 (Blackwell/sm_120), **CUDA 13.3** runtime; the default `code` model (`inkling2-mini`) requires **b12828 or later** (from 0.56.0). Since b10909 `--version` is semver (`0.4.0-dev (build 10909, ...)`) and includes `--fit on` by default: set `--fit off -ngl 99` if you want a clear OOM instead of silently truncated layers |
| `llama-swap` | **v255** | 2026-09-15 | accepts the same config as v238 (`groups`, `apiKeys` with `${env...}`); without the key variable **it will not start**, instead of remaining open |

> Source of truth: `RECOMMENDED_VERSIONS` in
> [`src/local_delegate/probes.py`](../../src/local_delegate/probes.py). The command
> `local-delegate doctor` compares your installation against these values (see below).

Both projects publish via *rolling release* (llama.cpp tags almost every merge; llama-swap uses correlative numbering). There is no "stable" vs "nightly" channel: to update, take a build that has been running for a few days instead of the absolute cutting edge, and verify a real inference before trusting it.

### What is used from llama-swap v255 and llama-server

Turn, affinity, waiting due to slowness, and `llamaswap residency` depend on details from
these versions. Everything is optional: with another backend, or if any of this is missing, the daemon continues without
those pieces.

| From where | What is read | For what |
|---|---|---|
| `config.yaml` (`load.go` rules) | `groups` with `swap`, `exclusive` (default `true`), and `persistent`; `ttl` per model (`-1` or absent = `globalTTL`, which defaults to 0); `hooks.on_startup.preload`; `--mmproj` and `-ncmoe`/`--n-cpu-moe` from the `cmd` | Which models clash (turn), the effective TTL (residency, affinity margin), and the footprint of the cells. The `matrix` router, using both group syntaxes at once, or a config that `load.go` would reject, leaves the daemon without a turn |
| `GET /running` | `model`, `state`, and `ttl`; **never** the `cmd` | If a model is `ready` (affinity) and if there are loaded models (before writing the config) |
| `GET /api/events` (SSE) | The `inflight` message from the initial load (requests in flight per model, from any client) and the reload log lines: "reloading configuration", "configuration reloaded", "failed to reload config", "failed to build new server during reload" | The snapshot of external requests (affinity, negatives of `residency`) and the reload watchdog. From the snapshot headers, only `X-Local-Delegate-Host` is read (the source machine, since 0.45); never the credential |
| `GET /api/metrics/activity` | The last completed request for each model | How much TTL is left for a loaded model. It requires metrics persistence (`store`, see [below](#backend-persistent-metrics-898)); without it, affinity only takes advantage of a model with TTL 0, with a request in flight or in use by the daemon itself |
| `-watch-config` | Polling of the file approximately every 2 s | `residency` warns that a reload **unloads all models and cuts off ongoing requests**, even if its model does not change (measured in v255: `502` at ~1.8 s) |
| llama-server `timings` in each response | `prompt_n`, `prompt_ms`, `predicted_n`, `predicted_ms` | `inference_ms`, `wait_ms`, `tok_s`, `prefill_tok_s`, and "slow" |

llama-swap resolves an alias to the real id; the turn, the affinity, and the snapshot always use the real id.

## Reference Workspace

Everything lives self-contained under a single root (here `D:\Projects\llms\`):

```
D:\Projects\llms\              ← single root, self-contained
  ├─ llama-swap\
  │   └─ config.yaml           (models + groups; see recipes)
  ├─ llama-swap-v255\
  │   └─ llama-swap.exe        (v255)
  ├─ llamacpp-b12845\
  │   ├─ llama-server.exe      (b12845)
  │   └─ *.dll                 (ggml-*, cudart64_13, cublas64_13, cublasLt64_13)
  └─ models\                   (one subfolder per model)
      ├─ gemma3-4b\*.gguf
      ├─ gemma4-26b-a4b\*.gguf
      ├─ qwen36-35b-a3b\*.gguf
      ├─ gemma4-12b\*.gguf     (+ mmproj-*.gguf for vision)
      └─ Qwen3.5-2B\*.gguf
```

Environment variables that link the pieces (in the host MCP config — Claude Desktop/Code):

| Variable | Reference Value |
|---|---|
| `LOCAL_DELEGATE_BASE_URL` | `http://127.0.0.1:9292/v1` |
| `LLAMASWAP_EXE` | `D:\Projects\llms\llama-swap-v255\llama-swap.exe` |
| `LLAMASWAP_CONFIG` | `D:\Projects\llms\llama-swap\config.yaml` |

GPU details (CUDA build for Blackwell, `-ngl`, flash-attn) can be found in the
[llama-swap Blackwell recipe](../recipes/llama-swap-blackwell.md); `groups`
(a `swap` pool and, only if you want it, opt-in residency) are in the
[groups recipe](../recipes/llama-swap-groups.md).

## Checking your installation: `local-delegate doctor`

It detects installed versions and warns if it is advisable to update relative to the tested ones (in addition
to the scaffolding and the daemon, which are documented in
[Integration Installation](./Integration-install.en.md#comprobar-la-instalación-local-delegate-doctor)):

```bash
local-delegate doctor --config D:\Projects\llms\llama-swap\config.yaml
local-delegate doctor --online   # also compares with the latest release on GitHub
```

With `--online`, a newer release passes through an explicit gate and up to three
recent open issues are listed whose titles contain signals such as crash, deadlock, regression, CUDA,
Windows, TTL, or OOM:

- less than **7 days** since publication: `HOLD`; not yet tested or promoted;
- 7 days or more: may enter an isolated canary, but does not replace the tested version;
- only after the canary, package tests, and a review of regression issues are
  `RECOMMENDED_VERSIONS` and this page updated.

`latest` only means "the most recently published." The operational source of truth remains the
tested version from the table above.

## Measuring a canary: `local-delegate benchmark`

What `doctor` cannot tell you is whether a new backend version **performs** equally. For that, there is `benchmark`, which runs a corpus of **real tasks** against a candidate backend and writes the results in JSONL, with the conditions annotated (quantization, context, `--label-n-cpu-moe` (label only, does not change what is measured), llama-server/llama-swap versions), so that two runs are comparable:

```bash
local-delegate benchmark --model <canary-id> --label gemma4-e4b-c16k \
  --cases benchmarks/catalogo-2026-09/cases.json --role mechanical --runs 5 --save-responses
```

It is the tool for the "isolated canary" step mentioned above: it measures before promoting, instead of deciding based on impression.

The corpus (`schema_version: 2`) comes from real delegations from the usage log: each case sends **its tool's production prompt** against a frozen source, and the runner **fails** if the source hash does not match. The synthetic corpus from July (`benchmarks/moe/`) is no longer loaded. `--role` and `--case` choose what runs; `--input-control` replaces the vision cases' image with the control image. `--reasoning-effort off` turns off reasoning (`enable_thinking: false`); another level (`minimal`, `low`, `medium`, `high`, `xhigh`, `max`) turns it on as production (`enable_thinking: true`, `reasoning_effort` at the root) and requires `--reasoning-budget N` (1–8192), which is added to the case's `max_tokens`: without it, the run exits with an error before calling the backend. A value specific to the case overrides the option value. The benchmark does not apply `backend-params.json` or `LOCAL_DELEGATE_BACKEND_PARAMS` (see [Configuration](Configuration.en.md#backend-parameters-per-role)), but it notes in the metadata which keys were active for each role. `--context-size` and `--load-mode` are kept in the record and must always be passed: the analysis only compares two models measured with the same ones.

Each record brings an `outcome`, and not everything that is not `ok` is bad quality:

| `outcome` | What it means | Does it score? |
| --- | --- | --- |
| `ok` | complete response | yes |
| `truncated` | cut off due to `max_tokens`; it is repeated **once** with double the limit, and if it is cut off again, it scores **0** (`zero_by: truncated_repeated`) | not the first time; the repeated one, 0 |
| `context_rejection` | the prompt does not fit in the model's context (`exceed_context_size_error`) | no |
| `configuracion` | spent the budget thinking and did not answer | no |
| `error` | any other failure; the exit code becomes `1` | no |

The score normalizes before comparing (an accent mark does not reduce coverage), sets quality to 0 if a forbidden term appears, and saves in `zero_by` **which component** caused it to fail. Separately, there is `discarded`: the probe invalidated the run, and the runner **repeats it** with the same `max_tokens` up to two times. Each attempt carries a `retry_reason` (`invalidated` or `truncated`) and the analysis judges the run by the last one. `thermal_state` is `cold` only on the first request after changing the `llama-server` process, and `null` without a probe.

Cases with `execution_checks` (currently `boilerplate-156`) **execute the generated code**: they undergo the same fence removal as `local_boilerplate` before writing to disk, run in a separate process with `python -I`, in a temporary folder, with an empty environment, no stdin, and a 10s timeout, and the quality is the minimum between coverage and the proportion of passing checks (`execution_ratio`, and which ones in `execution_passed`). It is not a system sandbox: it is model code running on your machine, and running the case means accepting it.

Each request uses **the production temperature** of its tool and the seed `--seed + run - 1` (the same across retries), and by default there are **5 runs**: with temperature 0, the runs were identical and there was no noise to measure. In addition to the score, each record stores whether the response respects the **format** requested by the tool (`format_ok`: word limit and prose), as data: it does not count towards quality. In `lint-9k`, counts are checked against ruff output (`counts_ratio`).

**Not all cases are judged by the formula.** Open-text cases—summaries, explanations, the commit message, and the lint summary—carry `automatic_scoring: false`: a blind pairwise comparison showed that term coverage matched human judgment in 6 out of 13 pairs. These cases are decided with `scripts/pair_sheet.py` (pairs run *i* of two models, draws lots for the side, and saves the key separately) and `scripts/analyze_benchmark.py decide --pairs`, which applies a sign test. Objective metrics—execution, JSON and fields, figures from an image—continue to decide where they exist.

On Windows, `--probe-process llama-server.exe` adds the **process** memory to each run, not the system memory: private RAM and working set (via `GetProcessMemoryInfo`), and dedicated and shared VRAM of the adapter indicated with `--gpu-luid` (via `typeperf`; without the flag it matches with `nvidia-smi` and, if not unambiguous, requests the flag). The process is searched **by name** during each reading, because llama-swap relaunches it when changing models. Each record carries a `resources` block with peaks and an `annul` field: a run without samples, with two live `llama-server` processes, or with a process change halfway through **is repeated** (up to two times), it is not published empty. Without the flag, the block is the same but empty. **The published RAM is `host_private_bytes_peak`**: private minus dedicated VRAM, subtracted sample by sample, because in Windows (WDDM) private includes reserved VRAM and only the difference follows the experts of an MoE that live in RAM. It is only comparable between runs with the same `--load-mode`: with weights mapped (`mmap`), the private counter does not see them, which is why catalog measurements use `--load-mode none`. If `typeperf` starts before `llama-server` creates its GPU context, its header will not contain the process: the probe relaunches it with the same PID, at most every 3s. For `llama-bench`, which does not go through the runner, the same sampling is in `scripts/resource_probe.py`.

- Locates `llama-swap` via `LLAMASWAP_EXE` (or the PATH) and `llama-server` from the `cmd` in `config.yaml`. Works without the extra `[llamaswap]`.
- Exit code `0` if everything is up to date regarding what has been tested, `1` if there are suggested updates.

## Backend persistent metrics (#898)

llama-swap ≥ v236 can persist its activity metrics (tokens/s, percentiles) in SQLite and
expose them at `GET /api/metrics/stats`. The `local-delegate` dashboard displays them in the
**"Backend Performance"** panel (via `/api/backend/stats`). To make them **survive restarts**,
add `store.path` to the llama-swap `config.yaml` — `init-llamaswap` can write it:

```bash
local-delegate init-llamaswap --config config.yaml --vram-gb 16 \
  --resident gemma3-4b --swap gemma4-26b-a4b,qwen36-35b-a3b \
  --store-path D:\Projects\llms\llama-swap\metrics.db
```

Without `store.path`, llama-swap saves metrics only in memory (lost upon restart) and the
panel displays them as long as the process remains alive.
