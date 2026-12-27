**English** · [Español](Architecture.md)

# Architecture

## Overview

```text
Codex / Claude Code / others
        │  Streamable HTTP /mcp
        ▼
  local-delegate daemon ──HTTP POST──▶ OpenAI-compatible endpoint
  (MCP + dashboard)       /chat/completions  (llama-swap · Ollama · LM Studio · vLLM)
        │
        ├─ writes usage-YYYYMM.jsonl
        └─ serves web dashboard at /
```

`local-delegate` is an MCP server (Python + `MCPServer`, from the `mcp` 2.x SDK; up to 0.12.x it was
`FastMCP`, which was removed in that major version). The recommended mode for multiple sessions
is the Streamable HTTP singleton daemon; the `stdio` transport remains available without arguments for
compatibility. It exposes 11 text/image→text tools
(10 text→text + `local_describe_image` image→text). Each tool constructs a prompt with *guardrails*,
performs a `POST /chat/completions` to the configured endpoint, and returns **text only**.

## Design decisions

- **Generic client.** The package only assumes "one OpenAI-compatible endpoint at a URL"
  (`LOCAL_DELEGATE_BASE_URL`). It does not know or care which engine serves it, on what hardware, or with
  which models. Everything specific (llama-swap, GPU, GGUF) is configuration + recipes.
- **Text→text, no tool-calling in the local model.** Local models DO NOT use function
  calling: the server constructs the full prompt and expects plain text. This makes them robust and
  compatible with any backend, even small models.
- **The guardrail.** Each call injects a system prompt: *"Responde directo desde el input. NO
  uses herramientas, NO busques en internet. Output EXACTO: <formato>. Nada fuera del formato."*
  It keeps the output constrained to the requested format.
- **Server-side `path` = the real saving.** `summarize`/`extract`/`lint_summary`/… accept `path`:
  the MCP reads the file **on your machine** and only returns the short result. The large content
  **never enters Claude's context** → that is where the quota is preserved.
- **Model roles.** Tools route to 3 text roles (mechanical, long, code; the fast one was
  removed in 0.30.0) plus
  one vision role (`local_describe_image`), each with a configurable model ID. Those that
  depend on input size choose mechanical vs. long via a threshold
  (`LOCAL_DELEGATE_LONG_INPUT_CHARS`). `local_extract` and `local_summarize` decide the role
  **after reading** the input: a small one that brings a table (`table_detect.table_format`:
  HTML, ARIA, Markdown/GFM, CSV, or TSV; linear and without regular expressions) also goes to long,
  because the mechanical model answered with the value of another row (#586) or filled an empty cell
  with its neighbor (#650). The reason travels in `_local_delegate.role_reason` (extract, with the
  `format`), in a notice at the end of the summary (summarize), and in the `role_reason` field of the log,
  also in the rows of a truncated call; `LOCAL_DELEGATE_EXTRACT_TABLE_LONG=0` and
  `LOCAL_DELEGATE_SUMMARIZE_TABLE_LONG=0` turn it off. Other tools follow only by size.
- **Backend opt-in.** Auto-starting a backend (llama-swap) is **disabled by default**
  (`LOCAL_DELEGATE_AUTOSTART=0`); the package assumes your endpoint is already running.
- **A JSONL file is all the telemetry, and OpenTelemetry is discarded.** Decided in
  v0.14.0 after evaluating it with the already migrated `mcp` 2.x SDK, and noted here so as not to re-evaluate it from
  scratch. Three reasons, all three verified by running:
  1. The `OpenTelemetryMiddleware` that the SDK mounts by default instruments the **MCP edge** —*"a
     client called `local_summarize`"*—, **not the backend calls**, which is exactly what needed to be counted.
     Custom spans would have to be written anyway.
  2. What comes in as a dependency is `opentelemetry-api`, **the emitting half**. Without
     `opentelemetry-sdk` —which is not installed— the spans are `NonRecordingSpan`: they are generated and
     discarded. "Zero cost" applies to instrumenting, not to collecting.
  3. Real collection would require an SDK, an exporter, and a collector running. The dashboard must
     work **freshly installed and without configuring services**; the `usage-YYYYMM.jsonl` is what allows this.

## What is used from the `mcp` 2.x SDK, and what is not

Closed evaluation on **2026-07-31** regarding the installed 2.0.0 SDK, checking by execution and not by reading the documentation. Noted here, using the same criteria as OpenTelemetry, to avoid re-evaluating from scratch. Trace in `.sdd/changes/sdk-fase-3-evaluacion/`.

### Used

- **`ServerMiddleware`** — two uses, both at the MCP edge because that is where what they need resides: observing which client is on the other side and which protocol was negotiated (`clients.py`), and making the request context available to the lower layers (`questions.py`).
- **`elicitation`** — asking the user instead of failing hard (`questions.py`). **Adopted after measuring its necessity**: it was blocked until we knew if any client supported it, and it turned out both Claude Code and Codex declare it. Three things worth not rediscovering: the SDK **does not impose a timeout** and a silent client hangs the tool forever; the timeout must be **inside the coroutine**, because `move_on_after` from a tool thread throws `NoEventLoopError`; and declaring the capability does **not** guarantee a return channel, so both things must be checked.

### Discarded: `extension` / `intercept_tool_call` (SEP-2133)

The misnamed "tool middleware." The premise that justified it was *"centralize telemetry, which currently each tool logs manually"*, and **it is false**: `_log_event` is invoked in **three** places in `server.py` —`_chat`, `_chat_chunked`, and `_chat_map_reduce`—, not eleven. Telemetry is already centralized, and it is **where the real cost is seen**: the backend call paths.

An interceptor would see the tool call but **not** the backend tokens, nor the number of calls, nor the chunks — which is what the dashboard measures. It is the same objection that discarded OpenTelemetry: replacing three points that see the real cost with one that only sees the edge would be a regression.

*What would actually be useful, and is a different problem:* a transversal edge contract —rejecting calls when the backend is down without each tool checking it, or a usage limit—. No one has asked for it yet.

### Discarded: `caching` (SEP-2549)

These are *hints* for the client to cache responses for methods like `tools/list`. **Our cost is not there**: it is in the backend inference, which is not cached through this method. It would save a few kilobytes of listing and not a single model token.

### Discarded: `subscriptions` (SEP-2575)

`subscriptions/listen` notifies events about **resources and prompts**: `ResourceUpdated`, `ResourcesListChanged`, `PromptsListChanged`. This server exposes **not one** — `@mcp.resource` and `@mcp.prompt` yield zero matches in `src/`; there are only 11 tools. It is not that it contributes little: **there would be nothing to emit**.

For it to be useful, MCP resources would first have to be exposed (the backend state, the loaded models), which is a product change with its own justification. `subscriptions` would be the consequence, never the reason.

### `auth` is split in two, and the distinction matters

- **The OAuth2 authorization server** (`provider`, `handlers`, `routes`) — **discarded.** It issues
  authorization codes and access tokens: it is for a multi-user MCP exposed to the internet. Here there is a
  user and a machine.
- **`middleware/bearer_auth`** — **conditional, not discarded.** It is the lightweight piece: validating a
  token per request. The daemon **can indeed exit loopback** (`WEB_HOST` is `127.0.0.1` by
  default but is set by `LOCAL_DELEGATE_WEB_HOST`, `config.py:203`; there was already a real case with
  `0.0.0.0`), and the port only asks for a credential when its token is set (`LOCAL_DELEGATE_WEB_TOKEN`); beyond loopback it does not listen without that token. If the daemon is ever
  decided to be exposed, it will be evaluated in its own change.

**Note for that day, which today is not written anywhere else:** exposing the daemon forces one to
cover **two different applications**, not one — the MCP endpoint and the metrics dashboard
(`metrics.app`). An SDK middleware does not cover both on its own.

*Why it is left written this way:* the first draft of this evaluation put both pieces in the
same bag and discarded `auth` entirely in one fell swoop, swallowing the part that can actually be useful. A
module can bring two things of very different sizes.

### Note on the protocol revision

`LATEST_PROTOCOL_VERSION` is `2026-07-28` and the SDK's `DEFAULT_NEGOTIATED_VERSION` is still
`2025-03-26`, but **neither of the two predicts what is actually negotiated**: measured live,
Claude Code negotiates `2025-11-25` and Codex `2025-06-18`. Implementing against the newest revision today
would be writing code that no client negotiates.

## Turn, affinity and slowness

Three pieces of the daemon that only turn on with a **local** llama-swap whose config can be read (`LLAMASWAP_CONFIG` and the extra `[llamaswap]`). Without that, the daemon behaves as it did before having them. A process with a **remote** backend (the Mac against the PC) does not have its own turn: it requests that of the daemon on the backend machine (see "Remote turn" below).

```text
operation ──▶ turn (does it clash with what is in use?) ──▶ slot (MAX_CONCURRENT_REQUESTS) ──▶ backend
                  │ wait: local_wait="turn"              │ wait: local_wait="slot"
                  └─ affinity: is there an approved alternative already loaded? (only on the 1st call)
```

- **Turn.** It is requested **before** the slot, and never with a slot in hand: this way, turn and slot do not block each other. The acceptable set of an operation is the model of the role plus the alternatives with approved cells (or `{model}` with an explicit model, or the destination of a jump). The first in the queue is granted if any of its models is compatible with what is in use; one that arrives later only moves ahead if it clashes neither with what is in use nor with what those ahead are requesting (E-1), so no one waits forever. If the queue does not advance in `LOCAL_DELEGATE_TURN_MAX_S` without in-flight calls, the head is forcibly granted. An operation that has held the turn for `LOCAL_DELEGATE_TURN_YIELD_S` (120 s) and is blocking a head that has been waiting for that same amount of time **yields** between two pieces: it releases it before its next send, forgets affinity, and requests it again at the end of the queue (`turn.must_yield`, in `ensure`). With this, the head's wait is bounded by that time plus the current piece; those arriving later with the model in use do not move ahead of it (E-1). Releasing or abandoning the turn re-evaluates the queue immediately, and the turn has a non-blocking API (`enqueue`, `poll`, `expire`, `remote_flight`, `wait_change`) for operations that do not have a thread in the daemon. A fallback jump releases the slot and requests the turn again. The state can be seen in `local_status`, in `/api/inflight` (`local_wait`, `turn_in_use`, `turn_position`), and in the dashboard.
- **Affinity.** With the slot in hand, during the operation's first call and only if the tool has approved cells and neither the role nor the alternative is already in use by the daemon, up to three 1s queries are made to llama-swap (`/running`, the snapshot of in-flight requests from `/api/events`, and `/api/metrics/activity`). The choice is pure (`matrix.choose`): first the role if it is already loaded; then an approved alternative loaded with margin; if not, the role. Any failure in those queries leaves the operation without affinity. The detail for the user, with the cells table, is in [Tools](Tools.en.md#affinity-using-the-loaded-model).
- **Waiting due to slowness.** `_post_chat` preserves llama-server `timings`. Each event separates inference (`inference_ms`) from everything else (`wait_ms`: turn, slot, llama-swap queue, and loading) and compares the `tok_s` of the responding model with its reference median (`pace_rel`, `slow`). Observing never breaks a tool: if the calculation fails, the event is written without those fields. See [Savings & metrics](Savings-and-metrics.en.md#what-is-measured).
- **Deadlines and aborts (issue #476).** A wait for the turn or for a slot that lasts `LOCAL_DELEGATE_QUEUE_MAX_WAIT_S` (900 s) without queue progress (`_queue_progress_at`: updated every time a backend call finishes or the turn or a slot changes hands) exits the queue with `QueueSaturated`: a clear error for the caller and `error: "queue_saturated"` in the log. Additionally, the cancellation middleware (`cancellation.middleware`) cancels the call after `LOCAL_DELEGATE_CALL_MAX_S` (1800 s) passes with `cancel_reason: "deadline"`, because a client that gives up does not always notify. And if an operation already in progress dies with an exception before writing its event, it notes it (`_note_failure`) and the middleware writes it at the end (`error: "exception"`). Every call which started leaves **a** line: its own, the one for canceled or aborted calls, with the waits and real calls measured by the call token.
- **Progress and visibility (issue #479).** While a `tools/call` lives, the same middleware sends `notifications/progress` every `LOCAL_DELEGATE_PROGRESS_INTERVAL_S` (20 s) from the event loop (the tool runs in a thread). The message comes from `Token.status`, which is written by the `_inflight_*` from the thread: placed in the turn queue, waiting for a slot, k/N chunk, reduction. And `inflight_snapshot` never prunes an entry of a live call from its process (`_inflight_live`): the 1800 s TTL is only for orphans. Previously, it also pruned live ones, leaving occupied slots in the turn queue for calls that could not be seen anywhere. `_inflight_live` only knows the calls from its own process: one from another process (a `stdio` server, like Codex's) that exceeds 1800 s continues to be pruned by age in the daemon panel. That process has its own turn, so it does not leave invisible slots in the daemon queue.
- **Waiting within llama-swap: `waiting_backend` (PC+Mac concurrency, batch 1).** Each send to the backend carries its own watcher (`concurrency.send_watch`, in `server._send`), apart from the single log sample: if the POST remains pending after `BACKEND_SAMPLE_DELAY_S` (3 s), it queries `/running` and, if the requested model is not `ready` (due to the name sent or the real one provided by the topology), it marks the send in `backend_wait` of its `inflight.json` entry, in its own subkey (`{"<send no.>": {other model: status}}`), and checks again every `BACKEND_WAIT_RESAMPLE_S` (10 s) until the model is ready or the send finishes. Each send only deletes its own, so two parallel chunks do not overwrite each other. The watcher only writes under a lock and with its stop unmarked, and the cleanup marks the stop before deleting: a query that takes longer than the send writes nothing afterwards. Upon releasing the slot, `_slot` for the watchers of its sends (red for an abandoned send). Without topology (the Mac) and without the requested model in `/running`, nothing is marked: it could be an alias of the one currently loaded. A send that replies before 3 s does not query anything (affinity rule). The status appears in `/api/inflight` (`state: "waiting_backend"`, `backend_wait`), in the MCP progress ("waiting for the backend to change models (loaded: X)"), in "In progress", and in the mod band.
- **`read_timeout` with cause (batch 1, REQ-005).** When the read timeout expires, the message uses the `/running` snapshot already taken by the load probe (`_LoadProbe`, the same one that decides `error_class`), then `concurrency.loaded_models()`, and then the operation sample. If the requested model was not there and there was another `ready`/`starting`, it names it (and the machine using it, if the llama-swap `inflight` snapshot carried it); if it was `ready`, it says "backend busy"; without a snapshot, the usual text. `error` and `error_class` do not change; the event carries `read_timeout_cause`. Since #572, it also says, only when it knows, where the timeout went (which is per send: it starts with the POST, so it does not count the daemon's turn or slot, but it does count the load in llama-swap): if the `waiting_backend` surveillance of the send (`SendWatch`) saw the model loading and then ready, after how many seconds and how much time was left (using `busy` instead of "was loading");
if the operation waited for a turn or slot for 1 s or more; and in a chunked operation, the chunk that failed.
- **Remote turn (PC+Mac concurrency, batches 3 and 4).** Three pieces, one queue:
  - **Endpoint** (`web/turn_api.py`, only in the daemon: `daemon.build_app` enables it and `LOCAL_DELEGATE_TURN_SERVER=off` leaves it at 404). Three synchronous `POST` requests, which run in the Starlette threadpool and never in the loop serving `/mcp`: `/api/turn/acquire`, `/api/turn/heartbeat`, and `/api/turn/release`. `PortToken` allows through without its token **only** those three exact routes (equality of method and route, `auth.TURN_ROUTES`), and its own dependency requires `Authorization: Bearer` with the port token or the backend key, without `Origin` and with `Content-Type: application/json`; without any configured secret, `403 turn_needs_secret`. Body of 4 KB at most, strict models (`extra="forbid"`) and sanitized names like `config.clean_machine_name`. Errors carry only a code, never an echo of the request.
  - **Leases** (`turn_leases.py`, without FastAPI). `acquire` puts the operation at the end of the **same** `turn.Turn` as the local ones, as `PendingRequest(id="<host>/<op>")` with the model resolved by the daemon topology (without topology, non-loopback backend or unknown model: `no_turn`). Uses the non-blocking turn API (`enqueue`, `poll`, `expire`, `remote_flight`, `must_yield`) and responds as soon as the state changes or at the `heartbeat_s` (bounded long wait, one per lease and 16 in total). A lease expires after `LOCAL_DELEGATE_TURN_LEASE_S` without `acquire` or heartbeat; expiration is checked on every request, on every tick of a local wait (`server.TURN_TICK_HOOKS`, non-blocking) and with a cleanup thread that lives as long as there are leases. A granted turn that must yield responds `yield` and, if it does not yield in time, expires. Each lease has its `remote:<host>/<op>` entry in `inflight.json` (with the daemon's `pid` and `host_via: "lease"`), and every grant, release, expiration, or change of `in_backend` moves `_note_queue_progress`, so that a local wait behind the Mac is not considered saturated while the queue advances. A remote with `in_backend: true` counts as an in-flight call for `LOCAL_DELEGATE_TURN_MAX_S`. The daemon does not write one event per remote operation. Limits: `LOCAL_DELEGATE_TURN_MAX_LEASES` (16) and 8 per machine (`429`). `daemon_id` (new on each startup) goes in `daemon.json`, `/api/daemon` and every response.
  - **Client** (`remote_turn.py`). `_OperationTurn.ensure` requests a remote turn when there is no local topology and the backend is on another machine (or with an explicit `LOCAL_DELEGATE_TURN_URL`); the URL comes from `turn_url` (`auto` only with a private host). Contract: `acquire` once and then `heartbeat` for the same lease, in queue (one after another) and granted (a `daemon=True` thread every `heartbeat_s`); `acquire` is only repeated after `expired` or a lost response. Before each send, it checks `yield` and `lost`; `release_slot` releases it in the same `finally` block as the local turn. Own `httpx2` client: 3 s connection, `heartbeat_s + 5` read, without redirects or environment proxy (`trust_env=False`), responses of 64 KiB at most and with a total timeout. Any daemon failure degrades to "no turn" with the reason in the event
(`remote_turn`) and in a cache by URL and reason; it never causes delegation to fail. It saves "itself" by address and port and by `daemon_id`. `local_status` adds the line "Remote Turn" and `doctor` tests it in the `backend.topology` check (`remote_turn.probe`, a `release` of a lease that no one holds).
The user detail (configuration, security, degradation, and rollback) is in
[Remote backend](Remote-backend.en.md#common-pcmac-turn).

## Modules

| Module | Role |
|---|---|
| `server.py` | The 11 tools, `_chat`/`_post_chat`, guardrail, logging |
| `clients.py` | Observes which MCP client is on the other side: capabilities and negotiated protocol, to `clients.jsonl` and to `/api/status` |
| `questions.py` | Asks the user via `elicitation` when the server already knows the arrangement; returns `None` on every bad path, so it never makes anything worse |
| `config.py` | All config via env + `platformdirs` (user log) |
| `autostart.py` | Opt-in startup of llama-swap (specific to that backend) |
| `daemon.py` | ASGI singleton: MCP `/mcp`, dashboard `/`, lock and state per user |
| `web/metrics.py` | Savings dashboard (FastAPI, mounted by the daemon or embedded in `stdio`) |
| `failures.py` | Pure classification of backend failures (no network or state); what doesn't fit goes to `unclassified` |
| `chains.py` | Backup chains per role, resolved with the current configuration, with the `loaded` step (the approved alternatives that are already loaded) and the text "non-resident" / "resident: X" |
| `topology.py` | Reads `LLAMASWAP_CONFIG` groups hot and identifies which models clash, using the llama-swap rule; if it cannot, the "no topology" reason |
| `turn.py` | The daemon's turn: pure core (queue, concession, E-1, forced concession) and its asynchronous wrapper |
| `turn_leases.py` | Turn leases for operations from another machine: `acquire`/`heartbeat`/`release`, expiration, its entry in `inflight.json` and `daemon_id` |
| `web/turn_api.py` | The daemon's three `POST /api/turn/*` routes, with their authentication and limits |
| `remote_turn.py` | The remote turn client: discovery (`turn_url`), credential, operation lease (`RemoteLease`), degradation, the `local_status` line, and the `doctor` test |
| `matrix.py` | Approved affinity cells (`CELLS`) and pure choice `choose(grantable, role, observed, own)` |
| `footprint.py` | A model's footprint in the config (GGUF, flags, prompt) against which cells are compared |
| `pace.py` | Reference pace per model (median of `tok_s`) and the `pace_rel`/`slow` rule |
| `llamaswap_api.py` | What is read from llama-swap (`/running`, `/api/events`, `/api/metrics/activity`), the `/api/llamaswap/status` state, and the reload watchdog |
| `llamaswap_config.py` | VRAM/RAM estimator for groups (`check-llamaswap`, `init-llamaswap`, `--pin`) |
| `residency.py` | `llamaswap residency`: reading residency and surgical editing, with atomic copy and replace, of `config.yaml` |
| `cooldown.py` | Cooldown per model shared between processes (`cooldown.json`, formerly `enfriamiento.json`) and episode logging (`cooldown-events.jsonl`, formerly `enfriamiento-eventos.jsonl`) |
| `resources/vendor/` | Chart.js served **from the package**, with `vendor.json` (version, origin, and SHA-256) as the source of truth. Monitored by `scripts/check_vendor.py` in CI |

**A single HTTP library: `httpx2`.** It is the one used by the `mcp` 2.x SDK, and the backend's own client migrated to it instead of leaving both installed forever. That is why `respx` left the suite —it does not support it— and its place is taken by `tests/backend_mock.py`, built on `httpx2.MockTransport`.
