**English** · [Español](Configuration.md)

# Configuration

Everything is configured via environment variables (in the `env` block of your MCP config, or in the shell).
Nothing is hardcoded.

A **variable that is empty or contains only spaces is treated as unset** and takes the default value from its table: thus, an entry with `"${VAR}"` that expands to nothing does not, for example, leave the port host on "all interfaces" or the model blank. Switches (`LOCAL_DELEGATE_WEB`, `LOCAL_DELEGATE_FEEDBACK`…) continue to read an empty value as off.

## Endpoint

| Variable | Default | Description |
|---|---|---|
| `LOCAL_DELEGATE_BASE_URL` | `http://127.0.0.1:9292/v1` | OpenAI-compatible endpoint |
| `LOCAL_DELEGATE_API_KEY` | *(empty)* | Bearer token, if required by the endpoint. On macOS, if missing, it is read from the Keychain (`local-delegate-remote` service) |
| `LOCAL_DELEGATE_BACKEND_ORIGIN` | `auto` | `local`/`remote` force the computation origin; `auto` deduces it from the `BASE_URL` host (loopback = local). Declare it if you reach the backend via a **tunnel** (`ssh -L 9292:…`, Tailscale port-forward): the endpoint is seen on `127.0.0.1` and the dashboard would report local computation for inference that actually left the machine. With `remote`, a `local_only` policy is always denied; with `local` and the backend on loopback, it counts as your own |
| `LOCAL_DELEGATE_BACKEND_KIND` | `auto` | `llama-swap` or `other` (a paid API) force the kind of backend; `auto` deduces it from the `BASE_URL` host. A `local_only` policy requires declaring it: with this one and `LOCAL_DELEGATE_BACKEND_ORIGIN` on `auto` it is denied, even if the host is loopback or in the private network ([Security](Security.en.md)) |
| `LOCAL_DELEGATE_PROBE_TIMEOUT_S` | depends on the origin | Seconds the read hook waits for `GET /models` before treating the backend as down. Without it: 0.3 local, 1.5 remote and 3 for a paid API. Accepts 0.1 to 10; any other value is ignored, the default deadline is used and `doctor` says so |
| `LOCAL_DELEGATE_TIMEOUT` | `180` | HTTP Timeout (seconds) |
| `LOCAL_DELEGATE_MAX_CONCURRENT_REQUESTS` | `2` | Maximum simultaneous backend calls per process; in the daemon, this is shared among clients |
| `LOCAL_DELEGATE_MACHINE_NAME` | *(short machine name)* | Name of this machine in the usage log (`host`) and in the `X-Local-Delegate-Host` header sent to the backend. Only letters, digits, `.`, `_`, and `-` (max. 64). Useful if two machines have the same name. See [Savings & metrics](Savings-and-metrics.en.md#concurrency-origin-machine-and-phases-from-045) |

For a Mac using llama-swap on another machine, keep the MCP on the Mac, set `LOCAL_DELEGATE_AUTOSTART=0`, and save `LOCAL_DELEGATE_API_KEY` in the Keychain. See [Remote backend Mac → PC](Remote-backend.en.md).

## Model catalog (roles)

The defaults point to a reference setup with llama-swap; change them to your backend IDs.

Long, code, and vision are the models that won the September 2026 measurement (formerly
`llama31-8b`, `qwen25-coder-14b`, and `qwen3-vl-8b`). On a 16 GB GPU, measured with `gemma3-4b` loaded
alongside, the reference configuration is: Qwen3.8 27B (`UD-IQ3_XXS`, dense, no `-ncmoe`, since 0.57.0; formerly
Gemma 4 26B-A4B with `-ncmoe 12`, which stays as the fallback) with `--ctx-size 38400`, Qwen3.6-35B-A3B
with `-ncmoe 20 --ctx-size 16384`, both with `--reasoning off`, and Gemma 4 12B with its `--mmproj`,
`--batch-size 2048 --ubatch-size 2048` (without that, it aborts when processing an image). With fewer experts in
RAM, they run faster, but Windows evicts the small model from VRAM to make room for them.

| Variable | Default | Role |
|---|---|---|
| `LOCAL_DELEGATE_MODEL_MECHANICAL` | `gemma3-4b` | classify, extract, short summary |
| `LOCAL_DELEGATE_MODEL_LONG` | `qwen38-27b` (fallback: `gemma4-26b-a4b`) | long documents |
| `LOCAL_DELEGATE_MODEL_CODE` | `inkling2-mini` | code: Inkling 2 Mini IQ3_S, which always reasons (llama.cpp ≥ b12828, ~10 GB RAM and ~13 GB peak VRAM). Brings its [model values](#model-values). Without that entry in your catalog, the previous one: `LOCAL_DELEGATE_MODEL_CODE=qwen36-35b-a3b`; `doctor` proposes it if your backend serves it and not the other |
| `LOCAL_DELEGATE_MODEL_VISION` | `qwen36-35b-a3b-vision` | vision (image→text, `local_describe_image`): Qwen3.6 35B-A3B with `--mmproj`, ~14 GB RAM and ~11 GB VRAM. Lightweight alternative (~10 GB RAM, ~9 GB VRAM) for machines with less VRAM: `LOCAL_DELEGATE_MODEL_VISION=gemma4-12b`; `doctor` proposes it if your backend serves it and not the other |
| `LOCAL_DELEGATE_LONG_INPUT_CHARS` | `6000` | mechanical↔long threshold |
| `LOCAL_DELEGATE_EXTRACT_TABLE_LONG` | `1` | `local_extract` sends an entry below the threshold that contains a table (HTML, ARIA, Markdown/GFM, CSV or TSV) to the `long` role, also with a single field, and states it in `role_reason` (response, with the seen `format`, and log). It takes longer, it may load the long model and its fallback is `code`; `0` turns it off. Read by the server at startup; see [Tools](Tools.en.md#local_extract) |
| `LOCAL_DELEGATE_SUMMARIZE_TABLE_LONG` | `1` | Same rule for `local_summarize` (#650): a small entry with a table goes to the `long` role, the summary ends with a notice naming the format and the log row carries `role_reason`. `0` turns it off. Read by the server at startup; see [Tools](Tools.en.md#local_summarize) |
| `LOCAL_DELEGATE_CITATIONS` | `1` | The «Data with their line» block of `local_summarize` and `_local_delegate.citations` of `local_extract` (REQ-083, REQ-084), computed by the program. `0` turns it off |
| `LOCAL_DELEGATE_STRUCTURED_SUMMARY` | `0` | `local_summarize` follows a Markdown structure (long model only); experimental, see [Tools](Tools.en.md#summary-by-sections-experimental-disabled) |
| `LOCAL_DELEGATE_MAX_CHARS_MECHANICAL` / `_LONG` / `_CODE` | `20000` / `48000` / `20000` | input char limit **per role**: above this, reduction tools (`local_summarize`, `local_lint_summary`, `local_commit_msg`, `local_explain_code`, `local_extract`) perform map-reduce and transformation tools chunk it |
| `LOCAL_DELEGATE_MAX_IMAGE_MB` | `8` | image size limit for `local_describe_image` |
| `LOCAL_DELEGATE_DUMP_CHUNK_NOTES` | *(empty: off)* | **local** folder where each chunked operation (map-reduce) leaves a JSON with the output of each step (map, regrouped, reduce). Only for measuring: it does not go to the usage log or the panel and never leaves the machine. The usage log already saves the steps **without text** (`steps` field). Read by the daemon at startup |
| `LOCAL_DELEGATE_CHUNK_CHARS` | `3500` | chunk size when splitting long documents (`local_translate`, `local_delegate`) |
| `LOCAL_DELEGATE_CHUNK_MAX_TOKENS` | `2048` | `max_tokens` ceiling per chunk |
| `LOCAL_DELEGATE_CHUNK_MIN_CHARS` | `400` | minimum chunk: below this it is no longer split even if the model truncates |
| `LOCAL_DELEGATE_COMMIT_LANGUAGE` | *(empty = current product language)* | Language of the `local_commit_msg`, integer (first line and body): a code (`es`, `en`, `fr`, `pt`, `de`, `it`, also `es-CU`) or a name (`catalan`); unrecognized values are used as is. Empty (since 0.36.0): the current product language (`LOCAL_DELEGATE_LANG`, preference or system). `diff`: the previous rule, the predominant language of the diff texts. It is not affected by `LOCAL_DELEGATE_OUTPUT_LANGUAGE`. The instruction only goes in the call that drafts the message, not in the intermediate map-reduce notes |
| `LOCAL_DELEGATE_OUTPUT_LANGUAGE` | *(empty = current language)* | Language in which `local_summarize`, `local_lint_summary`, `local_explain_code`, and `local_describe_image` request the model to respond, for languages outside of `es`/`en` (`fr`, `pt`, `de`, `it` or free text, such as `português`). Text from 1 to 40 characters, without line breaks or control characters; an invalid one is ignored and `doctor` and `local_status` provide notice. The instruction goes in each chunking step. It does not change interface texts (receipts, errors, `local_status`, hooks, panel), which follow `LOCAL_DELEGATE_LANG`, nor `local_commit_msg`, `local_translate`, or other tools. `doctor` and `local_status` show the effective value and its origin |

> Chunking exists because translating/rewriting produces as much output as input: with a single
> call, a document of 20,000+ chars hits `max_tokens` and comes back cut off. `CHUNK_CHARS`
> is chosen so that the output of a chunk fits comfortably under `CHUNK_MAX_TOKENS` (3500 chars ≈
> 875-1200 tokens against a ceiling of 2048). Only increase it if your model tolerates longer responses.

> `local_delegate` (generic tool) validates its `model` parameter against the set of these 4 text
> ids. `MODEL_VISION` is left out on purpose: that role does not build text→text payloads.
> If two roles point to the same id, the catalog is deduplicated without issue, and **each role retains its
> input limit**: with `LONG` and `CODE` in the same model, a long summary still uses the 48,000
> chars of the long role. Previously, the limit was saved by model name and the last role would overwrite the other.

## Model Fallback

When a role's model fails due to the model itself, delegation can jump to another. Chains are declared **by role**, not by model name, so they remain valid if you change the default models. `local_status` shows how they are resolved and `local-delegate doctor` warns if a variable names something that does not exist.

| Variable | Default | What it does |
|---|---|---|
| `LOCAL_DELEGATE_FALLBACK` | `1` | `0` turns it off |
| `LOCAL_DELEGATE_FALLBACK_MAX_HOPS` | `2` | maximum hops per call |
| `LOCAL_DELEGATE_FALLBACK_CODE` | `loaded,long` | code role chain |
| `LOCAL_DELEGATE_FALLBACK_LONG` | `loaded,code` | long role chain |
| `LOCAL_DELEGATE_FALLBACK_MECHANICAL` | `loaded,long` | mechanical role chain |

> **How to write a chain:** roles (`mechanical`, `long`, `code`), the `loaded` step, or catalog IDs, separated by commas and in order. Duplicates and the role's own model are automatically removed; anything that is not a role, `loaded`, or a catalog model is ignored. **`none` disables** the fallback for that role: an empty variable does the same, but in Windows, setting it to empty deletes it and the role would revert to its default chain. Vision has no fallback. **No default chain leads to the mechanical model** from code or long.
>
> **`loaded`** refers to models that **are already loaded** and have an approved [affinity](Tools.en.md#affinity-using-the-loaded-model) cell for that tool, different from the one that failed. It is resolved at the moment of the jump and never loads anything; if none exist, the step is skipped without consuming a hop. With today's cells, it only has members for the mechanical role (in `local_translate`, `local_lint_summary`, and `local_delegate`); for code and long, the effective chains are `code → long` and `long → code`. `residente` and `resident` are still accepted as obsolete synonyms for `loaded`, and `doctor` requests they be renamed.

**When it jumps, and when it doesn't.** Only **model failures** (a 5xx, a broken response) pass to the next in the chain, and each jump requires that the previous one also failed due to the model. A model that **could not be loaded** (out of memory, loading error) jumps **only to `loaded`** and without a second jump: jumping to another large model would chain swaps and OOMs. **If there is nothing in `loaded`, it does not jump** and returns the usual error: previously it jumped to the mechanical model, which had to be loaded if there was no resident (an accepted consequence). The exception is affinity: if the alternative chosen by the daemon fails due to capacity, the role's model is tested and then its chain. It does not jump on a 4xx (including context overflow), a down backend, a read timeout with the model already loaded, or reasoning that exhausted `max_tokens`: it returns the usual error. The jump **releases its concurrency slot**, requests a turn for the new model, and requests a slot again (the `MAX_CONCURRENT_REQUESTS` limit is maintained), and `local_delegate` with an explicit `model` never jumps.

**A candidate that does not admit the input is skipped without calling it**: its limit (`LOCAL_DELEGATE_MAX_CHARS_*` of the role using it) must cover what is being sent. Therefore, with the default limits, **in a partial summary of a long document, the fallback never triggers**: the chunks measure 0.8 × 48,000 = 38,400 characters and no other role admits more than 20,000. A document that fits in a single call can jump, if it measures 20,000 characters or less.

The response says which model responded, instead of which one and why, behind the content; in `local_extract` it goes in `_local_delegate.fallback` and in `local_boilerplate` in the receipt, never in the file. In a chunked document, the model changes at most once: from the chunk that failed, the rest goes directly to the fallback. If the fallbacks also fail, the error of the requested model returns with a line listing what was tried.

## Model Cooldown

A model that fails several times in a row stops receiving requests for a while, and only returns once the cooldown expires. The state is shared between the daemon and the machine's stdio processes (`cooldown.json`, along with the usage log) and survives a restart. If that file cannot be read, it proceeds as if there were no cooldown: it never blocks or causes a delegation to fail. `local_status` lists the cooled-down models, with the seconds remaining and how many consecutive times they have re-entered without a success in between.

Until 0.34.0, the file was called `enfriamiento.json`. The daemon starts from it if `cooldown.json` does not yet exist (if both are present, the new one takes precedence). Since 0.35.0, it also wrote it, with its old keys, for hooks from a previous version; in 0.38.0, that double writing was removed. An existing `enfriamiento.json` is not touched: you can delete it. If you have hooks from an old version, `local-delegate update` changes them so they can see the cooldown again.

Every time a model **enters** cooldown, **re-enters**, or **recovers**, a line is added to `cooldown-events.jsonl` (formerly `enfriamiento-eventos.jsonl`, which is still read), along with the usage log: model, time, failure class, wait time, and re-entries, never prompts or paths. `cooldown.json` only stores the present; this log is what allows counting later how many episodes occurred and how they ended. To know if the numbers below are appropriate, `uv run python scripts/measure_cooldown.py --since YYYY-MM-DD` crosses it with the usage log and responds "change", "stay", or "inconclusive" (with fewer than 5 episodes and 10 failures, there is no data to decide).

| Variable | Default | What it does |
|---|---|---|
| `LOCAL_DELEGATE_COOLDOWN` | `1` | `0` turns it off |
| `LOCAL_DELEGATE_COOLDOWN_FAILURES` | `3` | consecutive failures that cool down the model |
| `LOCAL_DELEGATE_COOLDOWN_S` | `120` | wait time for the first time, in seconds |
| `LOCAL_DELEGATE_COOLDOWN_MAX_S` | `900` | wait limit: after expiring, each failure doubles it up to this point |

> **What counts:** only model failures (a 5xx that is not a load error, a broken response) and a timeout with the model **already loaded**. Connection errors, 4xx errors, a model that could not be loaded, or reasoning that exhausted `max_tokens` do not count; nor do they reset the counter to zero. A success does.
>
> **The default values (3 failures, 120 s, 900 s cap) are not measured.** The 90-day measurement (2026-09-15 to 2026-12-14) came out "inconclusive": there was 1 episode and the minimum to decide is 5. They stay as a starting point, and they are configurable on purpose.
>
> The daemon reads these variables at startup: to change them, it must be restarted.

## Unreachable backend breaker

The same mechanism as cooling, but for the **connection** with the backend. With the backend unreachable (a corporate VPN preventing the tailnet name from resolving, the network being down), each `local_*` fails in milliseconds, and the agent kept calling them because the instructions say to delegate. After several consecutive **connection failures** (`connection_failure`: `dns`, `refused`, `no_route`, `connect_timeout`…), the `local_*` respond instantly, without calling the backend, stating that it has been unavailable for X minutes, that it should not retry until a given time, and that it should perform the task itself. These responses are **not** recorded as delegation or as a failure in the usage log: they go as a `skip` line to `backend-breaker-events.jsonl`, along with `enter`, `reenter`, and `clear`.

It recovers on its own: once the wait expires, the next call actually goes through. If it connects, the breaker closes; if not, it breaks again with the wait time doubled until the limit. A good polling of `local_status` or the dashboard also closes it, so when the network returns, nothing needs to be restarted. While it lasts, the suggestion hooks (`Read`, shell, prompt) and the reading mod stop proposing that you delegate. The state lives in `backend-breaker.json`, in the data folder, and is shared by the daemon and all stdio processes on the machine.

| Variable | Default | What it does |
|---|---|---|
| `LOCAL_DELEGATE_BACKEND_BREAKER` | `1` | `0` turns it off |
| `LOCAL_DELEGATE_BACKEND_BREAKER_FAILURES` | `3` | consecutive connection failures that trigger the breaker |
| `LOCAL_DELEGATE_BACKEND_BREAKER_S` | `60` | first-time wait, in seconds |
| `LOCAL_DELEGATE_BACKEND_BREAKER_MAX_S` | `600` | wait limit: each failed attempt doubles it until this point |

> **What counts:** only connection failures. A 5xx, a `capacity_or_load`, a read timeout, or a model error indicate that the backend is responding: they do not trigger the breaker and reset the streak to zero.

## Remote turn cut

For the machine whose backend is that of **another** (the Mac vs. the PC, `LOCAL_DELEGATE_TURN_URL`).
If that machine's turn daemon **does not respond**, it does not mean the backend is
free: the other machine might be using it. Since #577, in that case:

- Operations continue without a turn, as before, but **one at a time** per process: instead of
  two going at once to a backend that might be busy. With the daemon stopped and the backend healthy, everything
  continues to work, just in series. They wait in order of arrival; a long chunked operation
  releases its spot between two chunks if there is another waiting and returns to the queue, and a wait in which
  the spot does not change hands during `LOCAL_DELEGATE_QUEUE_MAX_WAIT_S` fails with "queue saturated".
- **The series is per process, not per machine**: Claude Code (via stdio) and the daemon used by Claude
  Desktop are different processes and each maintains its own queue, so between the two, two operations can go at once without a turn. The cut, however, is per machine: it is shared by all.
- If one of them times out on the backend (a `read_timeout`, regardless of its class; an immediate 5xx, such as a 503 "loading", or a model that does not start, does not count), the
  **remote turn cut** is triggered: during the wait, operations that would go without a turn (including
  those already waiting for their spot) fail immediately, without calling the backend, with a notice that the
  remote turn is not responding, that the backend may be busy with another machine, and that
  retrying now is useless. These calls remain in the usage log with `ok: false`,
  `error: "remote_turn_unreachable"`, and `remote_turn: "unreachable"`.
- The error of a call that went without a turn and timed out carries a note stating so.
- A successful turnless call, or a remote turn being granted again, closes the cut. The
  state lives in `remote-turn-cut.json` (and its transitions in `remote-turn-cut-events.jsonl`), in
  the data folder, and is shared by all processes on the machine.

| Variable | Default | What it does |
|---|---|---|
| `LOCAL_DELEGATE_REMOTE_TURN_CUT` | `1` | `0` turns off the cut (the series remains) |
| `LOCAL_DELEGATE_REMOTE_TURN_CUT_FAILURES` | `1` | turnless timeouts that trigger the cut |
| `LOCAL_DELEGATE_REMOTE_TURN_CUT_S` | `120` | first-time wait, in seconds |
| `LOCAL_DELEGATE_REMOTE_TURN_CUT_MAX_S` | `600` | wait cap: each failed attempt doubles it up to this point |

## Turn, affinity and slowness

With a **local** llama-swap and its readable `config.yaml` (`LLAMASWAP_CONFIG` and the extra
`[llamaswap]`), the daemon distributes the backend by turn among the colliding models, leverages an
already loaded model when there is an approved cell for the tool, and marks slow calls. The detail is in [Architecture](Architecture.en.md#turn-affinity-and-slowness); here, what is adjusted.

| Variable | Default | What it does |
|---|---|---|
| `LOCAL_DELEGATE_TURN_MAX_S` | `600` | turn safety net: the first in queue is **forced** to be granted if it has been waiting for this many seconds **and** the daemon has gone the same amount of time without any backend call starting or ending (the clock resets with every call that starts or ends, and does not run while any are in flight). Its event carries `turn: "forced"` |
| `LOCAL_DELEGATE_TURN_YIELD_S` | `120` | chunk yielding: if the first in queue has been waiting for this many seconds for a model that clashes with one from an operation that has held the turn for at least the same amount of time, that operation releases it before its next chunk and requests it again at the end of the queue. It caps the wait of the first in queue to this time plus the current chunk, even if the other is a chunked delegation lasting many minutes. If it yielded with affinity set, it is decided again upon return. Cost: when two long operations clash, at most one pair of model loads every this amount of time. Its event carries `turn_yields`. `0` disables it (the wait then depends on the longest operation) |
| `LOCAL_DELEGATE_TURN_LEASE_S` | `30` | turn from another machine (`/api/turn/*` from the daemon, Mac vs PC): how many seconds a lease lasts without `acquire` or a heartbeat. Upon expiration, the remote operation leaves the queue or the turn and the panel, and what was waiting behind continues. The heartbeat requested by the daemon is one third of this, 5 s at most. Minimum 3. Full guide in [Remote backend](Remote-backend.en.md#common-pcmac-turn) |
| `LOCAL_DELEGATE_TURN_MAX_LEASES` | `16` | how many turn leases from other machines the daemon admits at once, at most 8 per machine. Above this, it responds `429` and the client waits and retries, without skipping the queue. Minimum 1 |
| `LOCAL_DELEGATE_TURN_SERVER` | `on` | daemon turn endpoint switch (`/api/turn/*`). With `off`, it responds 404, like a daemon from a previous version, and the other machines continue without a turn, as they do today. Only the daemon serves it, never the web of a stdio process. It requires a secret: the port token (`LOCAL_DELEGATE_WEB_TOKEN`) or the backend key (`LOCAL_DELEGATE_API_KEY`); without either, it responds `403` |
| `LOCAL_DELEGATE_TURN_URL` | `auto` | where a process whose backend is on **another** machine (the Mac against the PC) requests a turn, to enter the same queue as that machine's operations. `auto`: the backend machine's daemon, using the same scheme and host as `LOCAL_DELEGATE_BASE_URL` and the `LOCAL_DELEGATE_WEB_PORT` port, only if the backend is not loopback **and its host is private** (loopback IP, local network, `100.x` or `fd7a:…` tailnet; a `.ts.net`, `.local`, `.lan`, `.home.arpa`, or `.internal` name; or a short name without dots, without DNS resolution); with a local or public backend, **no** request is made and the key does not leave. `off`: never. A URL (`http://host:port/`, without path, query, or fragment): that daemon, towards any host and also with a loopback backend (an `ssh -L` tunnel), unless there is local topology, which takes precedence; with `http://` towards a non-private host, it warns once and reports it in `local_status`. It never requests itself (loopback with its own web port, or the same `daemon_id` as the local `daemon.json`). If that daemon does not respond, is from a previous version, or rejects the credential, the operation continues without a turn, as before, and the reason goes to the event (`remote_turn`) and, once, to the error log; it is retried after 60 s (10 min if it is from a previous version, or if it does not respond and never granted a turn in that process). The credential is `LOCAL_DELEGATE_REMOTE_WEB_TOKEN` if it exists, otherwise, the backend key |
| `LOCAL_DELEGATE_CALL_MAX_S` | `1800` | the daemon's own deadline for **a** tool call, including queue wait time. Upon expiration, the call is cancelled, the requester receives an error stating why, and it remains in the log with `ok: false`, `error: "cancelled"`, and `cancel_reason: "deadline"`. This exists because a client that gives up (Claude Code's deadline) does not always tell the daemon, which would otherwise keep working without a trace. `0` disables it |
| `LOCAL_DELEGATE_PROGRESS_INTERVAL_S` | `20` | every how many seconds a live call sends `notifications/progress` to the client, with its phase: "waiting for turn, position N", "waiting for a free slot", "processing chunk k/N". Claude Code cuts a tool that goes 300 s without response or progress; with this, a delegation in queue or in a long inference is no longer cut while the daemon works. It is only sent if the request includes a `progressToken`. `0` disables it |
| `LOCAL_DELEGATE_TURN_WAIT_NOTICE_S` | `60` | if a call waited for the common turn for at least these seconds (`turn_wait_ms` in the log, summing all its operations), its response carries a notice `[local-delegate warning: …]`, alongside other warnings and before the saving lines, stating how long it waited, that it was a queue of other delegations and not model slowness, and that grouping calls by tool reduces it. In `local_extract`, it goes inside `_local_delegate`: `turn_wait` (`seconds`, `notice`) and `warning` only if there was no other notice. It is not added to `local_classify` (its response is the exact label) nor to an error response (`[local-delegate error]`). Underneath, the response does not change. `0` disables it. See [Troubleshooting](Troubleshooting.en.md#a-delegation-is-waiting-its-turn-waiting-for-daemon-turn) |
| `LOCAL_DELEGATE_QUEUE_MAX_WAIT_S` | `900` | how long someone waiting for a turn or slot can hold **without the queue advancing**: no backend call finishes and neither the turn nor a slot change hands. It is not the duration of the wait, so a slow queue that is advancing does not cut anyone off. Once exceeded, the call fails immediately with "queue saturated..." (how many are ahead and what to do) and `error: "queue_saturated"` in the log, instead of wasting the client's timeout in the queue. It is above `LOCAL_DELEGATE_TURN_MAX_S`, so that the turn safety net acts sooner, and below `LOCAL_DELEGATE_CALL_MAX_S`. A single call, without a queue, never waits. `0` disables it |
| `LOCAL_DELEGATE_AFFINITY_MARGIN_S` | `5` | affinity: a loaded model only counts as "loaded with margin" if it has at least this many seconds of TTL remaining (or has TTL 0, or an in-flight request) |
| `LOCAL_DELEGATE_SLOW_THRESHOLD` | `0.5` | a call is `slow` if it generates at less than this fraction of its model's normal speed (`pace_rel` < threshold) |
| `LLAMASWAP_CONFIG` | *(empty)* | path to the llama-swap `config.yaml`. Without it, there is no turn or affinity, and the daemon behaves as before |
| `LLAMASWAP_WATCH_CONFIG` | `0` | with auto-start, `1` adds `-watch-config` to the llama-swap launched by the daemon, so that `llamaswap residency` sees the reload |

> **No turn** (without `LLAMASWAP_CONFIG`, without PyYAML, unreadable YAML, `matrix` router, both group syntaxes at once, a config that `load.go` would reject, or a non-local backend) the daemon runs as usual, and `local_status` and `doctor` state the reason ("Turn: no (…)").
>
> A model's "normal speed" is the median `tok_s` of its last 50 correct events with 8 or more output tokens; 10 are required to establish a reference. It is seeded with the usage logs from the current month and the previous month when first needed. These variables, like the others, are read at startup.

## Daemon and metrics web

`local-delegate serve` uses the web host/port to serve MCP at `/mcp` and the dashboard at `/`.
In `stdio` mode, the same variables only control the legacy embedded web.

| Variable | Default | Description |
|---|---|---|
| `LOCAL_DELEGATE_WEB` | `1` | `0` disables the embedded web in `stdio` mode |
| `LOCAL_DELEGATE_WEB_HOST` | `127.0.0.1` | Web/daemon host. Empty counts as unset (loopback), not as "all interfaces". Beyond loopback it requires `LOCAL_DELEGATE_WEB_TOKEN`: without it, the daemon and the panel refuse to listen. It accepts IPv6, with or without brackets: `::1`, `::` |
| `LOCAL_DELEGATE_WEB_PORT` | `9393` | Single web/daemon port |
| `LOCAL_DELEGATE_WEB_ALLOWED_HOSTS` | *(empty)* | Extra names that the port accepts in the `Host` header, comma-separated. By default, only `127.0.0.1`, `localhost`, `::1`, and `WEB_HOST` itself: a different `Host` receives **421** (defense against DNS rebinding). Add the name used by a front-end proxy here (`tailscale serve`); `*` disables the check. See [Daemon](Daemon.en.md#the-host-of-each-request) |
| `LOCAL_DELEGATE_WEB_TOKEN` | *(empty)* | Token required for **the entire** daemon port: MCP endpoint, dashboard, and `/api/*`. Empty = the one in the system store, which on loopback is generated when missing; beyond loopback it has to be there before. It is also required by the web launched by a `stdio` process when the daemon is not running. See [Daemon](Daemon.en.md#port-authentication) |
| `LOCAL_DELEGATE_CREDENTIAL_STORE` | *(empty)* | With `file`, the port token is kept in a file of the data folder, the system store is not used and the configuration of the clients is not touched. For containers and tests |
| `LOCAL_DELEGATE_REMOTE_WEB_TOKEN` | *(empty)* | Token for the daemon port of the **other** machine (the backend one), to request a turn (`LOCAL_DELEGATE_TURN_URL`). Optional: without it, the backend key (`LOCAL_DELEGATE_API_KEY`) is sent, which that daemon also accepts. On macOS, if missing, it is read from the Keychain (`local-delegate-remote-web-token` service). Never registered |
| `LOCAL_DELEGATE_WEB_SESSION_DAYS` | `365` | How long the browser session lasts after entering once with the token, renewing on each visit. Only affects the browser: MCP clients and the CLI send the token in every call. `0` disables the session and asks for credentials on every request. See [Daemon](Daemon.en.md#the-browser-session) |

> Chart.js is served from the package itself (`/vendor/chart.umd.min.js`), not from a CDN: the
> dashboard works on a machine without internet access and does not announce to anyone that you are looking at your
> metrics. The typeface also travels in the package: the panel asks third parties for nothing.
> `LOCAL_DELEGATE_WEB_FONTS`, which turned off the Google fonts of the previous panel, no longer has
> any effect and `doctor` warns if it is still set.

## Usage Log

By default, the log rotates monthly (`usage-YYYYMM.jsonl`, UTC month) within `LOG_DIR`. If you set `LOCAL_DELEGATE_LOG`, that file is used as is and rotation is disabled (compatibility with installations that already pointed to a fixed path).

| Variable | Default | Description |
|---|---|---|
| `LOCAL_DELEGATE_LOG_DIR` | *(user data dir)* | Directory where the rotated `usage-YYYYMM.jsonl` files are written. By default `platformdirs.user_data_dir("local-delegate")` (e.g., `%LOCALAPPDATA%\local-delegate` on Windows) |
| `LOCAL_DELEGATE_LOG` | *(empty = rotation active)* | If set, the path to an explicit, non-rotating `usage.jsonl`. The dashboard still reads it as an additional source even if you use `LOG_DIR` for the rest |
| `LOCAL_DELEGATE_FEEDBACK` | `1` | `0` turns off the line "read server-side: N chars ≈ M Claude tokens" that is appended to the result when `source=path`. In `local_extract`, it is not appended to the text but travels inside `_local_delegate` (see below): appending it would break the JSON. In `local_describe_image`, it only shows the bytes |

### Project per row: `project-salt`, `project-names.json` and `self-projects.json`

Each log row carries `caller_project` (hash salted with the Claude Code project directory) and
`caller_project_kind` (`self` or `other`), and each telemetry hook event carries `project` and
`project_kind`. The dashboard uses them for the "By project" card and its project filter;
`scripts/` measurements exclude the repo itself (`self`) by default. Detail:
[Savings & metrics](Savings-and-metrics.en.md#by-project). There is no environment variable; there are three
files in `LOG_DIR`:

| File | What it is |
|---|---|
| `project-salt` | The hash salt: 64 random hexadecimals, with user-only permissions. It is created automatically the first time, atomically and without overwriting a valid one; an empty or invalid one is repaired. **Anyone who has the log and this file can confirm a project name via brute force**: do not share it along with a log. If deleted, another is created and the new hashes will no longer match the old ones |
| `project-names.json` | The local map used by the dashboard to display names: by hash, the encoded folder (`name`), the readable name (`label`, the last folder of the real path) and the path (`path`, if known): `{"version": 2, "names": {"<hash>": {"name", "label", "path"}}}`. It is written only when calculating each hash (with a lock and atomic replacement) and old rows are named the first time the dashboard sees them. Limit of 1000 projects and 2 MiB; if absent or corrupt, the dashboard displays "Unnamed project". **It never leaves the machine**: do not share it along with a log. Deleting it is safe: it will be remade |
| `self-projects.json` | Optional, only for `scripts/` measurements. Other projects that count as own, in addition to `local-delegate`: `{"names": ["my-clone", "D:\\work\\my-fork"]}` |

Rules for `self-projects.json`:

- **Format**: a JSON object with `names`, a list of strings (names or paths). A file that is missing,
  unreadable, in another format, or larger than **64 KiB** is treated as an empty list, without error.
  Entries that are not text and those that, when normalized, have fewer than 3 alphanumeric
  characters are ignored.
- **Normalization**: the entry and the project directory name are normalized the same way: every
  character outside of `[A-Za-z0-9]` in ASCII (also `ñ` and accented vowels) becomes `-`, and everything
  is lowercase (`Diseño` → `dise-o`).
- **Segment matching**, not substring: the entry must appear in its entirety, between
  hyphens or at one end of the name. `app` does not match `webapp` or `happy`, but it does match `D--work-app`.
  **A full path is better** than a loose name: it matches that directory, its subdirectories, and
  its worktrees, and nothing else.
- **Restart the daemon after editing it**: each process reads it once and saves it, so the daemon
  does not see the change until it starts up again.
- **Only affects new data**: a row or a padding entry that has already been sealed does not change type.
  What is resolved when measuring (hook events prior to this change, `measure_plugin_adoption.py` sessions)
  uses the list from that moment.
- **All must use the same `LOG_DIR`**: the daemon, the stdio server, the hooks, `recompute-cost`, and the
  scripts read the salt and the list from their `LOG_DIR`. If `LOCAL_DELEGATE_LOG_DIR` is defined in the
  Claude Code launcher and not in the daemon, or vice versa, the salt and the list will differ between rows and
  events.

## Equivalent cost

The API price equivalent and the quota block (see
[Savings & metrics](Savings-and-metrics.en.md#api-price-equivalent-cost)) have a single
variable:

| Variable | Default | Description |
|---|---|---|
| `LOCAL_DELEGATE_COST_FALLBACK` | *(empty = `claude-opus-5-5` in subagent)* | With which model and thread a delegation that could not be attributed a model is valued: `model` or `model:main\|subagent` (with only `model`, the thread is `subagent`). It wins over the declared value. A value that is not understood, or a model that is not in the price table, does not break anything: the declared one is used and the dashboard reports it. The coverage bar label always names the fallback in use |

The **period** with which delegations are filled in retroactively is not a variable of
local-delegate: it is `cleanupPeriodDays` from `~/.claude/settings.json`, the period after which Claude Code
deletes transcripts (30 days if not set). `local-delegate recompute-cost` reads it and
saves it in `cost-aggregates.json`, and the dashboard and `doctor` use that saved value: the daemon never
opens `~/.claude`. There is also no variable for `N`: it comes from the filling, from the median of its group, or from the declared value of its thread, in that order.

## Backend parameters by role

Each request to the backend carries only what the tool builds: `model`, `messages`, `max_tokens`,
`temperature`, `stream` and, in `local_extract`, `response_format`. To adjust sampling or
enable reasoning without touching code, there are **parameters by role** (`mechanical`, `long`, `code`,
`vision`), drawn from a closed list and validated by type and range. MCP tools do not gain any
argument: the delegating model cannot set any of this.

### The file and the subcommand

They are saved in `backend-params.json`, inside `LOCAL_DELEGATE_LOG_DIR` (the same directory as the
`usage-YYYYMM.jsonl` files), with this schema:

```json
{"version": 1, "roles": {"code": {"top_k": 20, "temperature": 0.3}}}
```

It is edited with `local-delegate backend-params`, not manually:

```bash
local-delegate backend-params show            # file path and, by role, value, source, and warnings
local-delegate backend-params show --json     # the same in JSON
local-delegate backend-params set code top_k 20
local-delegate backend-params unset code top_k
local-delegate backend-params reset code      # empties the role; without a role, empties all
```

- `set <role> <key> <value>` validates the role, the key, the type, and the range **before** writing.
  If something is invalid, it exits with code **2**, states the reason (role and key, never the value) and does not touch the
  file. If everything is correct, it exits with **0** and confirms `<role>.<key> saved in <path>`.
  `enable_thinking` accepts `on`/`off`/`true`/`false`.
- `unset <role> <key>` removes a key; a key that does not exist is not an error.
- `reset [<role>]` empties an entire role, or all, **without asking**: it also clears
  `enable_thinking` and the reasoning budget.
- `show` prints `File: <path>` and then only the roles with values or warnings, one line per key
  with `key = value  (file|variable)`. If nothing is configured, it says "no parameters".
  `show --json` provides `{"file": …, "roles": [{"role", "params": [{"key", "value", "source"}],
  "warnings": [{"code", "key"}]}]}`, always including the four roles.
- Writing is atomic (temporary file in the same directory and `os.replace`) under the
  `backend-params.json.lock` lock: a write that fails halfway leaves the previous file as
  it was, and two simultaneous `set` commands do not overwrite each other.

When reading it, the product never fails because of the file:

- absent, empty, or with `{"version": 1, "roles": {}}`: no parameters;
- unreadable JSON, `version` different from 1, or larger than 64 KB: it is ignored **entirely**, with a warning. `set` does not
  overwrite it (this prevents blindly losing a manual edit): fix it or delete it beforehand;
- an unknown role is removed with a warning;
- a disallowed key, wrong type, or out of range is removed **automatically**, with a warning that
  names the role and the key but **never the value**; the rest of the role is applied.

`doctor` shows in its header, below the language lines, the file path, the
parameters for each role (those coming from the variable, marked with `(variable)`) and their warnings.
`local_status`, below the `vision` line, shows `Parameters by role: <path>` and one line per role with parameters (`  <role>: key=value (file|variable), …`, booleans as
`on`/`off`), with its warnings below. If nothing is configured, neither adds lines.

### One-off override: `LOCAL_DELEGATE_BACKEND_PARAMS`

| Variable | Default | Description |
|---|---|---|
| `LOCAL_DELEGATE_BACKEND_PARAMS` | *(empty)* | One-off file override, key by key, using the format `role.key=value;…` (e.g., `code.top_k=20;mechanical.temperature=0.5`). Up to 2048 characters; if longer, the entire string is ignored, with a warning |

The grammar:

- it is separated by `;` and empty segments are discarded (a trailing `;` or `;;` will not trigger a warning);
- spaces around each segment, the key, and the value are removed;
- it splits at the **first** `=` and, on the left side, at the **first** `.`;
- a segment without `=`, with a second `=`, or without a `.` is malformed: only that segment is removed, with a warning;
- if a key is repeated within the same role, the last one wins, with a warning;
- values follow `set` rules (a number that results in infinity, such as `1e400`, is rejected).

### Allowed keys

Only these 21 keys. The ranges are those of llama.cpp b10909, but **stricter**: anything the server would silently clip is rejected. No number can be `NaN` or `±Infinity`, and a JSON boolean does not count as a number.

| Group | Key | Type | Accepted Range | Destination in body |
| --- | --- | --- | --- | --- |
| sampling | `temperature` | float | ≥ 0 | root |
| sampling | `top_k` | int | ≥ 0 (0 = off) | root |
| sampling | `top_p` | float | 0–1 | root |
| sampling | `min_p` | float | 0–1 | root |
| sampling | `typical_p` | float | 0–1 | root |
| sampling | `repeat_penalty` | float | finite | root |
| sampling | `repeat_last_n` | int | 0–2³¹−1 | root |
| sampling | `presence_penalty` | float | finite | root |
| sampling | `frequency_penalty` | float | finite | root |
| sampling | `dry_multiplier` | float | finite | root |
| sampling | `dry_base` | float | ≥ 1 | root |
| sampling | `dry_allowed_length` | int | 0–2³¹−1 | root |
| sampling | `dry_penalty_last_n` | int | 0–2³¹−1 | root |
| sampling | `xtc_probability` | float | 0–1 | root |
| sampling | `xtc_threshold` | float | 0–1 | root |
| sampling | `mirostat` | int | 0, 1, or 2 | root |
| sampling | `mirostat_tau` | float | finite | root |
| sampling | `mirostat_eta` | float | finite | root |
| reasoning | `enable_thinking` | bool (`set` and the variable accept `on`/`off`/`true`/`false`) | — | `chat_template_kwargs.enable_thinking` |
| reasoning | `reasoning_budget_tokens` | int | **1–8192** | root (plus the sum to the limit) |
| reasoning | `reasoning_effort` | enum | `minimal`, `low`, `medium`, `high`, `xhigh`, `max` | root |

The 8192 ceiling for the budget is a conservative choice, not a technical limit: it matches the context of the smallest model in the catalog (`gemma3-4b`, `--ctx-size 8192`), and in live tests, between 100 and 700 tokens were sufficient. The minimum is 1 because a budget of 0 shuts down reasoning immediately.

### Reserved keys

None of these can be configured, whether by file, by variable, or with `set`. The body never carries a reserved key that has not been set by the product.

| Group | Keys |
| --- | --- |
| tool contract | `model`, `messages`, `stream`, `stream_options`, `max_tokens`, `max_completion_tokens`, `n_predict`, `response_format`, `json_schema`, `grammar`, `tools`, `tool_choice`, `functions`, `function_call`, `n`, `n_cmpl`, `stop`, `logprobs`, `n_probs`, `response_fields` |
| server | `cache_prompt`, `id_slot`, `n_keep`, `samplers`, `seed` |
| raw reasoning | `chat_template_kwargs`, `reasoning_format` |

Deferred keys are also not accepted for now: `dry_sequence_breakers`, `top_n_sigma`,
`dynatemp_range`, `dynatemp_exponent`, `min_keep`, `adaptive_target`, `adaptive_decay`,
`reasoning_budget_message` and `reasoning_control`. To adjust model by model, instead of role by role,
llama-swap's `filters.setParams` is available.

### Precedence and merging

For each role and each key, the effective value is derived from, in this order:
**`LOCAL_DELEGATE_BACKEND_PARAMS` > `backend-params.json` > tool's own value**. The variable
overwrites key by key: a key that is only in the file is maintained. Currently, the tool only has its own value for `temperature` (`local_classify` and `local_extract` 0, `local_boilerplate` 0.1 and the others
0.2): if configured in a role, the temperature overwrites that of **all** tools running with that role.

The body of each backend call is built in three layers, from bottom to top:

1. **Tool base**: its `temperature` and its `max_tokens`.
2. **Role parameters**: these go on top and can overwrite `temperature`. The reasoning budget
   **is added** to the tool's `max_tokens`, it never replaces it.
3. **Contract keys** (`model`, `messages`, `stream`, `response_format` and other reserved
   keys set by the product): these go on top of everything and are never overwritten.

Parameters are resolved **once per operation**, with the source role, and travel identically to
all its calls: each chunk, each map/reduce step, the reduction, retries, and the
**fallback**. If affinity or fallback sends the operation to another model, it still carries the
parameters of its source role, not those of that model's role.

Two separate cases:

- `local_delegate` with explicit `model=...` carries **no** role parameters; without an explicit
  model, it uses those of `mechanical`.
- If the backend rejects a call with parameters (HTTP 400), it is retried **once** without them
  (using the tool's `temperature` and `max_tokens`, without budget, and with `response_format` if
  it existed), before the retry without schema of `LOCAL_DELEGATE_JSON_SCHEMA=auto`. If it works this way,
  the rest of the operation proceeds without parameters and the log marks it with `backend_params_rejected`. If
  it also fails without them, the fault was not the parameters: nothing is marked and the usual
  flow continues, with the parameters. This test is performed only once per operation.

### Which role each tool uses

| Tool | Role |
| --- | --- |
| `local_classify` | `mechanical` |
| `local_summarize`, `local_extract`, `local_lint_summary`, `local_translate` | `mechanical` or `long`, **depending on the input size**: above `LOCAL_DELEGATE_LONG_INPUT_CHARS` (6000), `long`. In `local_extract` and `local_summarize`, also `long` for a smaller input that brings a table (`LOCAL_DELEGATE_EXTRACT_TABLE_LONG`, `LOCAL_DELEGATE_SUMMARIZE_TABLE_LONG`, `role_reason`) |
| `local_commit_msg`, `local_explain_code`, `local_boilerplate` | `code` |
| `local_describe_image` | `vision` |
| `local_delegate` | `mechanical` (without an explicit model; with one, none) |

Watch out for the four that change roles: a short `local_summarize` uses `mechanical` parameters and a long one uses `long` parameters. If you want the same setting for both, set it in both roles.

### Model values

A model that **always reasons** brings its own values, below the file and the variable (key by key). Today only `inkling2-mini`, the default model for `code`:

| Key | Value | Why |
|---|---|---|
| `enable_thinking` | `on` | reasons even if asked not to |
| `reasoning_budget_tokens` | `4096` | the maximum measured when explaining code (median 2,156): it is added to the tool's limit |
| `reasoning_effort` | `minimal` | achieves the same accuracy as `low` and takes the same time |
| `temperature` | `1.0` | the sampling used for measurement (10 out of 11 when explaining code), above the 0.1–0.2 of the tools |

- `backend-params show`, `doctor`, and `local_status` show them with **model** origin; the panel does too.
- They travel with the **destination model** of each call: if `code` falls back, the other model does not receive them; if a role without values (e.g., `long`) falls back to `inkling2-mini`, or `local_delegate` requests it by name, it does.
- They **overwrite**, they are not deleted: `local-delegate backend-params set code temperature 0.2` sends that value and the rest remains. With `LOCAL_DELEGATE_MODEL_CODE=qwen36-35b-a3b`, none are sent.
- A model that always reasons **is not sent without reasoning** when the call does not fit in the context (sending `enable_thinking: false` would not stop it and would only remove the budget from the limit), nor with the estimated context of 8,192 from a machine without the llama-swap config.
- If it still runs out of limit while reasoning, the tool returns the configuration error ("exhausted `max_tokens` while reasoning"), never an empty text as success, and does not fall back.
- Explaining code with Inkling takes about 40 s per call (about 4 times that of Qwen3.6). Its llama-swap input, with llama.cpp ≥ b12828: `--jinja --reasoning-format deepseek --reasoning-effort minimal --reasoning-budget 4096 --temp 1.0 --top-p 1.0 --top-k 0 --min-p 0.0`.

### Reasoning

Reasoning is enabled with `enable_thinking` **and** a `reasoning_budget_tokens` in the same
role. First the budget, then the switch (for `code` with Qwen3.6, no less than 4096: see
[Minimum budget for the `code` role](#minimum-budget-for-the-code-role)):

```bash
local-delegate backend-params set code reasoning_budget_tokens 4096
local-delegate backend-params set code enable_thinking on
```

- `set <role> enable_thinking on` without a budget is rejected (code 2). Also rejected is
  `unset <role> reasoning_budget_tokens` while `enable_thinking` remains on in the file
  (previously, `unset <role> enable_thinking`). `reset` does clear the entire role without requiring anything.
- If the combination without a budget arrives via a manually edited file or via the variable,
  `enable_thinking` is ignored in that role, with a warning.
- With reasoning enabled, each call carries `chat_template_kwargs: {"enable_thinking": true}`,
  `reasoning_budget_tokens` and `max_tokens = tool limit + budget`. This way reasoning does not
  consume the response: the budget **is added** to the limit.
- `enable_thinking off` sends `chat_template_kwargs: {"enable_thinking": false}` and does not touch
  `max_tokens`.

**`reasoning_effort` alone does not enable reasoning.** It goes in the root of the body and llama.cpp
passes it to the template as a variable, but with the reference models, served with
`--reasoning off`, it does not override that flag: what overrides it is `enable_thinking: true`. Use it only
together with `enable_thinking` and a budget.

*Measured on 2026-10-20:* with `gemma4-26b-a4b`, a budget of 256 tokens and two cases from the corpus,
`off` did not reason and `low` and `high` reasoned almost the same (937 and 937 characters in one case, 812 and
809 in the other): there was no measurable difference between levels. Do not count on `low` and `high` giving
different results; what enables and constrains reasoning is `enable_thinking` with its budget.

**Reasoning must fit within the model's context.** Before each call with
reasoning enabled, it is estimated if it fits:

```text
ceil((system characters + input characters) × 2 / 4) + tool max_tokens + budget ≤ n_ctx
```

It is counted as 2 characters per token, not 4, because in code and in Spanish the density reaches
double. If it does not fit, **that call** goes without reasoning (`enable_thinking: false` and the `max_tokens`
of the tool, without budget), with the rest of the role's parameters, and the log marks
`reasoning_skipped: "context"`. The input is not truncated. The `n_ctx` of each model is read from
`--ctx-size`/`-c` in the llama-swap config (also `--ctx-size=N`; since 0.52.0, #654, with the
same `cmd` reader as the GGUF path, which understands quotes, and the cache types); if it cannot be (without the extra `[llamaswap]`, without config
or without the model in it), an estimate of **8192** is used and `doctor` and `local_status` report it. The `vision` role
is excluded from the check: its input is an image. `set` warns, without rejecting, if the
role's input limit (`LOCAL_DELEGATE_MAX_CHARS_<ROLE>`) in tokens plus
`LOCAL_DELEGATE_CHUNK_MAX_TOKENS` plus the budget exceeds the role's model context; `show`,
`doctor`, and `local_status` repeat the warning.

**Qwen and unlabeled reasoning.** With Qwen, reasoning that exceeds the budget can slip into the response without `<think>` tags: the product cannot remove or count it, so the log's `reasoning_chars` does not include it. It only counts what arrives in `reasoning_content` or between `<think>` tags. With a small budget, the response also gets cut off: in the live test, Qwen3.6 in the `code` role with 256 tokens exhausted the budget, continued reasoning within the response, and reached `max_tokens` (`finish_reason: length`). If you give the `code` role a low budget, check the log to ensure its events do not appear with `truncated_out: true`; if they do, increase it.

#### Minimum budget for the `code` role

*Measured on 2026-10-21* with `qwen36-35b-a3b` (Qwen3.6, llama.cpp b10909, `--ctx-size 16384`),
llama-swap v255 and local-delegate 0.38.0, against the real daemon: the three tools of the role
(`local_explain_code`, `local_commit_msg`, `local_boilerplate`) over five entries from the repo itself, three repetitions per cell. A call counts as valid if the log says `finish_reason:
stop` without `truncated_out` **and** passes an objective check (commit with a conventional first line, the generated code is analyzed without error, the explanation names functions from the file, without reasoning leaked into the response). Criterion set before measuring: the minimum is the lowest budget with 15 valid calls.

| Budget | Valid | Truncated | Median latency | Maximum latency |
| --- | --- | --- | --- | --- |
| without reasoning | 15/15 | 0 | 8 s | 28 s |
| 256 | 8/15 | 6 | 15 s | 39 s |
| 512 | 8/15 | 6 | 19 s | 43 s |
| 1024 | 5/15 | 10 | 37 s | 54 s |
| 2048 | 14/15 | 1 | 48 s | 75 s |
| 4096 | 15/15 | 0 | 53 s | 91 s |

- **Recommended minimum: 4096.** Below this, Qwen exhausts the budget, continues reasoning within
  the visible response (sometimes with a stray `</think>` or phrases like "Let's count characters...") and
  hits the limit: the response comes out cut off or is useless. Increasing from 256 to 1024 **does not** improve; 2048
  almost makes it (one of three failed in `local_boilerplate`).
- **Without reasoning, all 15 were valid and about 6 times faster.** For these tools,
  reasoning contributed nothing measurable with this model: if you don't need it, leave `code` without
  `enable_thinking`. If you turn it on, set it to 4096 and expect about 50 s per call.
- 4096 fits within the 16384 context of that model with default limits (`set` does not warn),
  but with inputs near the role's limit (20000 characters), the per-call check may send that call without reasoning (`reasoning_skipped: "context"` in the log).
- The figures are from a single PC and a single run; the objective check does not judge if the explanation or the
  message are good, only if they are complete and in proper form.
- With another model or version of llama.cpp, the minimum may change: repeat the measurement with the
  evidence script (`.sdd/changes/backlog-minor-leftovers/evidence/L5/run_budget.py` in the repo).

### Where it applies and when it changes

- **The file does not require restarting anything**: it is re-read at the start of each operation (with a cache that
  is invalidated when the file changes), so a `set` is effective from the daemon's next call.
- **The variable does require restarting the daemon**: the daemon sees the environment it started with.
  `backend-params show` and `doctor` read the variable from **your** shell, which may not be the daemon's;
  `doctor` warns when it finds it defined.
- **The configuration belongs to each delegating machine**, not the backend: a Mac delegating to a PC's GPU
  uses its own `backend-params.json`. On a machine without the llama-swap config, like the
  Mac, each model's context is the estimated 8192, so roles whose models have more
  context will skip reasoning sooner than necessary.

### Before considering a change as valid

A change in temperature (or any sampling or reasoning parameter) is measured with the affinity benchmark (`local-delegate benchmark` on the corpus `benchmarks/afinidad-2026-10/cases.json`, see [Backend versions](Backend-versions.en.md)) **before** considering it valid: one cannot tell by eye if a summary improved or worsened. The benchmark does not apply `backend-params.json` nor the variable, but it indicates in the run metadata which keys were active in each role; to measure reasoning, use its `--reasoning-effort` and `--reasoning-budget` options.

## `local_extract` — JSON with schema

| Variable | Default | Description |
|---|---|---|
| `LOCAL_DELEGATE_JSON_SCHEMA` | `auto` | `auto` requests `response_format` with schema and falls back to free mode if the backend responds with 400; `on` requires it (propagates the error); `off` never requests it |

Since the migration to the `mcp` 2.x SDK, `local_extract` returns **a validated object**, not a string containing JSON: the caller no longer has to parse it. The keys are exactly as requested; anything that is not data travels under the reserved key `_local_delegate` so as not to clutter the rest:

```jsonc
// normal
{ "host": "127.0.0.1", "port": "9393" }

// output truncated in a chunk (`max_tokens`): some fields may be missing
{ "host": "127.0.0.1", "_local_delegate": { "truncated": true, "warning": "…" } }

// read from a `path`: the savings data goes here, NOT attached to the text (which would break the JSON)
{ "host": "127.0.0.1", "_local_delegate": { "read_server_side": { "chars": 2848, "approx_tokens": 712 } } }

// a fallback model responded
{ "host": "127.0.0.1", "_local_delegate": { "fallback": { "answered_by": "…", "instead_of": "…", "reason": "http_500", "class": "model" } } }

// the model did not return JSON, or the backend failed
{ "_local_delegate": { "error": "response is not parseable as JSON", "raw": "…" } }

// chunked document with fields having no value in all chunks (since 0.44.2, #473):
// that `null` means "not seen", not "does not exist"
{ "host": "127.0.0.1", "port": null, "_local_delegate": { "chunked": { "pieces": 3, "null_fields": ["port"], "notice": "…" }, "warning": "…" } }

// small input with a table (#586): it went to the `long` role because of the table, not the size;
// also in a response with `error`/`raw`, and never in `warning`; `format` (#650) is what
// the detector saw: html, aria, markdown, csv, or tsv
{ "seats": "5", "_local_delegate": { "role_reason": { "role": "long", "reason": "table", "format": "csv", "notice": "…" } } }
```

`role_reason` only appears if the table rule increased the role: not with an input that was already `long` due to size, nor without a table, nor with `LOCAL_DELEGATE_EXTRACT_TABLE_LONG=0`. It can appear alongside `fallback`: `role_reason.role` is the decided role and `fallback.answered_by` is who responded (with the rule, the `code` model if length fails). The rule is decided by each client's MCP process: a remote machine with this version also uploads its tables and triggers the model change in the shared backend, so the switch is set in each client's environment.

`chunked` only appears if there was chunking and some field remained `null`; `warning` carries its notice if there wasn't already a truncation one. Additionally, a field that the final combination step leaves as `null` takes the first non-null value from the chunks, in order, without calling the model. Other keys do not change.

**Contract since 0.36.0 (REQ-010, incompatible change).** Subkeys and markers switch to English and **do not depend on the language** (`LOCAL_DELEGATE_LANG`); the text inside (`warning`, `error`, and what follows a marker) does come out in the language of the server process. Only the new form is emitted:

| Up to 0.35 | From 0.36.0 |
|---|---|
| `truncado` | `truncated` |
| `aviso` | `warning` |
| `leido_server_side.{chars, tokens_aprox}` | `read_server_side.{chars, approx_tokens}` |
| `respaldo.{respondio, en_lugar_de, motivo, clase}` | `fallback.{answered_by, instead_of, reason, class}` |
| `crudo` | `raw` |
| `[local-delegate aviso: …]` | `[local-delegate warning: …]` |
| `[local-delegate respaldo: …]` | `[local-delegate fallback: …]` |
| `[local-delegate: entrada truncada — …]` | `[local-delegate: input truncated — …]` |
| `[local-delegate error]` | no change |

From 0.36.0, `truncated`/`warning` mean **"output truncated in a chunk"**: `local_extract`
reads the entire input and chunks it if it doesn't fit, and both keys indicate that some call ended up at
`max_tokens`, so some field might be missing. The `reason` for a skip due to cooling is the machine value `cooldown` (previously, "in cooldown").

> The third case is the one fixed by 0.13.1. Up to 0.13.0, the savings line was appended to the
> text also in this tool, and since the result is **parsed** here, it converted a perfect JSON into
> an unparseable one: `local_extract(path=…)` always returned `_local_delegate.error`, exactly in the mode
> that saves context. No test saw it because they all used `text=`.

## Security — allowed roots

| Variable | Default | Description |
|---|---|---|
| `LOCAL_DELEGATE_ALLOWED_DIRS` | *(empty = no additional restriction)* | List of root directories separated by `;`. Any `path` or `target` outside of all of them is rejected with an error listing the allowed roots. Empty does not restrict anything **more** than the list of protected paths below, which is always applied |
| `LOCAL_DELEGATE_DENY_PATHS` | *(empty)* | Extra paths, files, or folders separated by `;`, which the tools do not read or write. They are added to the base list; they do not replace it |

### Protected paths (always active)

Tools read `path` and write `target` from the server, outside of Claude Code's permission dialogs. Since it is common to allow them using wildcards, a hidden instruction in any file the model reads could request a `local_summarize` of a credential or a `local_boilerplate` that leaves a startup script. Therefore, whether or not `ALLOWED_DIRS` exists, these paths are rejected **before** reading anything or calling the model, with an error stating what type of protected path it is and which rule was triggered.

The comparison is performed on the path as is, and on the path with symbolic links and *junctions* resolved, and on Windows and macOS without distinguishing case. Reading hooks use the same list: a protected file is not blocked for `Read` nor is it sent to `local_summarize`, which would reject it.

**Credentials** (neither reading nor writing):

- Under HOME: `.ssh/`, `.aws/`, `.gnupg/`, `.azure/`, `.kube/`, `.docker/config.json`,
  `.config/gh/`, `.config/hub`, `.config/gcloud/`, `.config/git/credentials`,
  `.cargo/credentials(.toml)`, `.terraform.d/credentials.tfrc.json`, `.pgpass`, `.vault-token`,
  `.m2/settings.xml`, `.gem/credentials`, `.claude/.credentials.json`, `.codex/auth.json` and, on
  Windows, `%APPDATA%\GitHub CLI\` and `%APPDATA%\gcloud\`.
- By name, in any folder: `.env` and `.env.*`, `.envrc`, SSH keys by their exact name
  (`id_rsa`, `id_dsa`, `id_ecdsa`, `id_ed25519` and their `id_rsa.*`; `id_rsa_parser.py` is not a
  key), `*.pem`, `*.key`, `*.p12`, `*.pfx`, `.npmrc`, `.pypirc`, `.netrc`, `_netrc`,
  `.git-credentials`, `.claude.json` (and its `.backup*`) and `claude_desktop_config.json` (and its
  copies), which contains the daemon token written literally.
- Exceptions by name: `*.example`, `*.sample`, `*.template` templates and `.env.dist`, and
  public keys `id_*.pub` outside of `~/.ssh`.
- Watch out for `*.pem` and `*.key`: they also block test certificates and keys in a repo
  (*fixtures*). If you need one, read it yourself.

**Network and device paths in Windows** (neither reading nor writing): any UNC or device path (`\\server\resource`, `\\?\UNC\…`, `\\.\…`). `\\localhost\C$\…` reaches any local file with a name that no other rule recognizes, and opening a path from another computer provides the user's NTLM hash. They are only allowed within `LOCAL_DELEGATE_ALLOWED_DIRS`. The forms `\\?\C:\…` and `\\.\C:\…` of a local drive are treated as `C:\…`.

**Auto-startup and code-executing configuration** (write only; reading them is allowed):

- Windows startup folders (`%APPDATA%` and `%PROGRAMDATA%` `\Microsoft\Windows\Start Menu\Programs\Startup`), `~/Library/LaunchAgents`, `/Library/LaunchAgents`, `/Library/LaunchDaemons`, `~/.config/autostart`, `/etc/xdg/autostart` and `~/.config/systemd/user`.
- Shell startup files in HOME: `.bashrc`, `.bash_profile`, `.bash_login`, `.bash_logout`, `.profile`, `.zshrc`, `.zprofile`, `.zshenv`, `.zlogin`, `.zlogout` and `~/.config/fish/`; and PowerShell profiles (`*profile.ps1` inside a `PowerShell` or `WindowsPowerShell` folder, also with Documents in OneDrive).
- Git: `~/.gitconfig`, `~/.config/git/config` and, in any repo, any `hooks/` folder under `.git/` (also `.git/modules/<sub>/hooks/`) and any `config` or `config.worktree` under `.git/` (`.git/config`, `.git/modules/<sub>/config`, `.git/worktrees/<w>/config.worktree`): their `core.hooksPath`, `core.fsmonitor` or aliases with `!` cause git to execute commands. Reading `.git/config` is allowed: it is useful and almost never contains secrets (assumed limit).
- Claude Code and Codex: `~/.claude/hooks/`, `~/.claude/CLAUDE.md`, `~/.claude/agents/`, `~/.claude/commands/`, `~/.claude/plugins/`, any `.claude/settings*.json` (user or project), any `.mcp.json` and `~/.codex/config.toml`.
- Other tools that execute what they find: `.vscode/tasks.json`, `*.pth`, `sitecustomize.py` and `usercustomize.py` (Python executes them on startup) and `.yarnrc.yml`.
- The local-delegate configuration itself: the `*.json` files in the data directory (`daemon.json`, `backend-params.json`, `language.json`...) and the `LLAMASWAP_CONFIG` YAML.

`LOCAL_DELEGATE_DENY_PATHS` is read **at startup** of the server or the daemon: changing it requires a restart, and a relative path is resolved against the daemon's working directory, so it is advisable to use absolute paths. In the error, it appears as "user list".

Known limits:

- A hard link to a protected file has its own name and path and is not recognized.
- There is a window between the check and the read or write: if another process changes a symbolic link or a junction at that exact moment, the check will not see it.

If you need to read one of these paths, do it yourself using Claude Code's permissions.

## Reading hooks (opt-in, Claude Code only)

Hooks are a mechanism **exclusive to Claude Code**: they do not exist in Claude Desktop, so nothing in this section applies to it. They are installed with `install --enable-read-hook`, which registers both: the `Read` tool hook and the `Bash|PowerShell` hook. They go together on purpose — they are a single rule over two paths, and closing `Read` while leaving `cat informe.md` open does not change the behavior, it just moves it.

**Images and documents.** Since 0.44.1, a `Read` of an image above the threshold accepted by `local_describe_image` (`.png`, `.jpg`, `.jpeg`, `.gif`, `.webp`) receives that tool with `path`, never `local_extract` nor a line-range reading, which are useless for a binary. The rest passes silently: `.svg`, `.bmp`, `.ico`, an image below the threshold, and `.pdf`/`.ipynb` documents, which `Read` also does not display line by line. The plugin's reading mod follows the same rule.

| Variable | Default | Description |
|---|---|---|
| `LD_HOOK_READ_ENABLED` | `0` | Enables the reading hook. `install --enable-read-hook` passes it as an argument, so there is no need to set it manually |
| `LD_HOOK_READ_SUGGEST_KB` | `8` | From here on, a warning is issued. It was lowered from 32 to 8 after measuring: 24 out of 24 silent readings due to size were documentation |
| `LD_HOOK_READ_STRONG_KB` | `100` | From here on, the warning is a "strong recommendation" |
| `LD_HOOK_READ_BLOCK` | `0` | **Rejects** the reading instead of suggesting. See below |
| `LD_HOOK_ENABLED` | `1` | Experiment switch: `0` turns off hooks **and** telemetry, for the baseline branch of an A/B test. It can only turn off |
| `LD_HOOK_TELEMETRY_LOG` | *(empty = no telemetry)* | JSONL file where hooks log what they decide |
| `LD_HOOK_SUBAGENT_NUDGE` | `1` | `PreToolUse` hook on `Agent` (REQ-099): appends to the subagent's `prompt` a concrete step to load and use the `local_*` tools. `0` turns it off. It does nothing if the installed Claude Code version does not support `updatedInput` |

### The block

With `LD_HOOK_READ_BLOCK=1`, a **complete** reading of a `.md` or a `.txt` above the threshold is rejected with a message naming the tool that serves, the `path` to call it, and the emergency output: reading in chunks with `offset`/`limit`, which are never blocked. The same applies to shell dumps (`cat`, `more`, `Get-Content` and, in PowerShell, `type` and `gc`) on a single path; with a pipe, a redirection, chained commands, a flag, or `head` (ten lines), it is not blocked. What each command reads is decided by a single classifier (`read_classifier.py`), the same one used by the plugin's reading mod; each telemetry event carries its `via` and its `scope` and, if its input brings `transcript_path`, `project` and `project_kind` (see
[the project of each row](#project-per-row-project-salt-project-namesjson-and-self-projectsjson)).

It is born off. These are the ways to prevent it from blocking:

- **Turn it off instantly: create the file `~/.claude/local-delegate-block-off`** (empty is fine; the old name was removed in 0.38.0 and no longer turns anything off). It overrides the variable and the hook checks it on every reading, so there is no need to close or restart anything; delete it to turn it back on. In PowerShell:
  `New-Item "$HOME\.claude\local-delegate-block-off" -ItemType File`. With
  `LD_HOOK_READ_SWITCH_FILE`, it can be set to another path.
- `LD_HOOK_READ_BLOCK=0`. Note: an already open session continues with the value it started with, because it inherits the environment from the launcher. That is why the file exists.
- If the local backend does not respond. The hook polls it itself (300 ms, cached for one minute) instead of relying on previous delegations, which would be a closed loop: without delegations there is no fresh mark, without a fresh mark there is no block, and without a block there are no delegations.
- If the model that would perform the summary is **in cooldown**: the hook reads the same
  `cooldown.json` as the server (or `enfriamiento.json`, which a daemon prior to
  0.38.0 wrote, if `cooldown.json` is not present) and, if that model is stopped, it allows the reading. It looks at the default model for the role, or `LOCAL_DELEGATE_MODEL_LONG`/`_MECHANICAL` if the client has them.
- `LD_HOOK_ENABLED=0`.

Each telemetry event carries `block` (`on`, `off_file` or `off_variable`), so that a measurement knows in what state the rule was. Until the previous version, the key was called `bloqueo`
(`encendido`, `apagado_fichero`, `apagado_variable`), and the reason for each decision, `motivo` (now
`reason`); the dashboard and measurement scripts read both formats, also mixed in the same
file. Before 0.38.0, if a hook read an old name (a variable or the switch), its
event stated it in `deprecated_names`; since 0.38.0, hooks only read the new names, and
`doctor` continues to warn about those events as long as they remain in the last 7 days of the file.

**Readings via other MCPs are counted, not blocked.** `--enable-read-hook` registers the same
hook for the reading tools of other MCP servers (`mcp__*__read_*` and
`mcp__*__get_file_contents`). Through that path, it only leaves an event with `route: mcp`: without counting them, an increase in delegations would not distinguish "it was delegated" from "it was read elsewhere."

`.json`, `.csv`, `.log` and `.yaml` **are notified but not blocked**: there an exact value is sought
—a `package.json`, the error line— and a summary does not substitute for the reading. The code says
nothing, neither before nor now.

## Retired names in 0.38.0

Four variables were renamed when switching to English in 0.35.0. The old name worked with a warning since 0.35.0 and **was retired in 0.38.0**: it no longer has any effect.
The table remains as a reference for what to rename **manually**. Until 0.40.x, `doctor` (check "obsolete names") and `local_status` warned about the old name; **since 0.41.0 they no longer warn**, nor does `update` migrate it: if you have it set, it does nothing and no one tells you. Look for it yourself in the shell, in the `env` block of `~/.claude/settings.json`, and in the daemon launcher.

| New name | Old name |
|---|---|
| `LD_HOOK_READ_BLOCK` | `LD_HOOK_READ_BLOQUEAR` |
| `LD_HOOK_READ_SWITCH_FILE` | `LD_HOOK_READ_INTERRUPTOR` |
| `LOCAL_DELEGATE_STRUCTURED_SUMMARY` | `LOCAL_DELEGATE_RESUMEN_ESTRUCTURADO` |
| `LOCAL_DELEGATE_COST_FALLBACK` | `LOCAL_DELEGATE_COSTE_RESPALDO` |

The same happened with the `recompute-cost` subcommand (formerly `recalcular-coste`) and its `--reset-calibration` option (formerly `--reiniciar-calibracion`): until 0.40.x, the old names gave an error naming the new one; since 0.41.0, they are just another unknown subcommand or option, and the argument error (code 2) is the generic one, with the list of valid subcommands.

And with the file that turns off the block: `~/.claude/local-delegate-block-off` (formerly `local-delegate-bloqueo-apagado`). The old one no longer turns anything off and, since 0.41.0, `doctor` also does not warn if it exists: delete it and create the new one.

Between 0.38.0 and 0.40.x, `local-delegate update` (and also `install`) migrated what it could: it renamed the old keys in the `env` of `~/.claude/settings.json` and the old switch file, with a previous copy in `settings.json.retired-names.bak` (containing the full `env`, which may contain keys: delete it once you verify everything is working fine). Since 0.41.0, it no longer migrates anything: anyone jumping from 0.37 or earlier must rename manually.

### On-disk names that changed

The hooks and the daemon share files in the user's temporary directory. From this version onwards, they are written with the new name, and the daemon continues to read the old one, in case a hook from a previous version remains installed:

| New name | Old name | What it is |
|---|---|---|
| `local-delegate-blocks.jsonl` | `local-delegate-bloqueos.jsonl` | notes for each block, to cross-reference with delegation |
| `local-delegate-calls/` | `local-delegate-llamadas/` | attribution hook notes |
| `local-delegate-health-<fingerprint>.json` | `local-delegate-salud-<fingerprint>.json` | one-minute cache of "the backend responds" |
| hook `record_call.py` | hook `anotar_llamada.py` | `install`/`update` remove the old one (copy and registry) |

## llama-swap auto-start (opt-in)

Only used if `LOCAL_DELEGATE_AUTOSTART=1`. Specific to llama-swap.

| Variable | Default | Description |
|---|---|---|
| `LOCAL_DELEGATE_AUTOSTART` | `0` | `1` attempts to start llama-swap if the endpoint does not respond |
| `LLAMASWAP_EXE` | *(searches for `llama-swap` in the absolute folders of the PATH)* | **Absolute** path to the executable. Since 0.44.0, if it is not absolute or the file does not exist, it warns and does not start (does not fall back to `PATH`); and a `llama-swap` from the current folder is never executed |
| `LLAMASWAP_CONFIG` | *(empty)* | Path to the llama-swap `config.yaml`. Outside of auto-start, it is also used by turn and affinity (see [above](#turn-affinity-and-slowness)) and `llamaswap residency` |
| `LLAMASWAP_LISTEN` | `127.0.0.1:9292` | llama-swap host:port. Beyond loopback, anyone on the network uses the backend without going through the daemon's token: `doctor`, `local_status` and the startup warn when llama-swap asks for no key |
| `LLAMASWAP_WATCH_CONFIG` | `0` | `1` adds `-watch-config` when `LLAMASWAP_CONFIG` is present |
