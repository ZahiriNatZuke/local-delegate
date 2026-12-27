**English** · [Español](Troubleshooting.md)

# Troubleshooting

## `MCP error -32000: Connection closed` — the client sees nothing else

That message is a **symptom of a dead process**, not the cause, and the client shows nothing more. The cause is usually that the package **fails to import**: a dependency published an incompatible major version and `uvx` resolved to it.

**The real traceback is in the `Server stderr` of your client log**, not in the chat window.
On macOS: `~/Library/Caches/claude-cli-nodejs/<project>/mcp-logs-local-delegate/`.

This actually happened with 0.12.1: the `mcp` SDK published 2.0.0, which removed `mcp.server.fastmcp`, and the published version declared `mcp>=1.2` without an upper bound. Every new installation died. That is why today, boot-path dependencies have a major version ceiling (see
[Repo Hardening](Repo-hardening.en.md)) and there is an `install-smoke` job that installs the wheel with free resolution and requires a handshake.

**If this happens to you:** check the stderr, and as an immediate patch, constrain the offending dependency
(`uvx --with "mcp<3" …`). Pinning an **old** version of the package does not help — on the contrary: it freezes even older dependency ranges.

## The daemon responds `421 Misdirected Request`

Only with the `mcp` SDK 2.x, and only if you published the daemon outside of loopback. `streamable_http_app`
automatically enables *DNS rebinding* protection when the host is loopback, and then
**it only accepts** `127.0.0.1:*`, `localhost:*`, and `[::1]:*`: any client arriving via the LAN IP receives a 421.

This was fixed by passing the configured host, so with `LOCAL_DELEGATE_WEB_HOST=0.0.0.0` (which
since 0.59.0 requires `LOCAL_DELEGATE_WEB_TOKEN`: without a token the daemon does not start), the
protection is not activated and the LAN works. If you still see it, check that the client sends the
`Host` header you expect and that the daemon is running version **0.13.0 or later**.

From `panel-host-check`, the check covers **the entire port** (including the panel and `/api/*`), and the
body says `Invalid Host header`. If you are connecting via a proxy (`tailscale serve`) or via a non-loopback name, add it to `LOCAL_DELEGATE_WEB_ALLOWED_HOSTS`. See [Daemon](Daemon.en.md#the-host-of-each-request).

## The daemon does not start after updating to 0.59.0 or later

Since 0.59.0 the daemon **refuses to listen beyond loopback without a port token**. If you had
`LOCAL_DELEGATE_WEB_HOST=0.0.0.0` (or another interface) without `LOCAL_DELEGATE_WEB_TOKEN`, after
updating the daemon exits with status 78 and says so on the console and in `daemon-errors.log` (in
the data folder); `local-delegate update`, `local-delegate service start` and `local-delegate doctor` give
the cause.

Two ways out: set the token (`local-delegate install --web-token-env` generates it and stores it in
the system store) or go back to `LOCAL_DELEGATE_WEB_HOST=127.0.0.1`; then run `local-delegate update`.

With the service installed, the service manager **does not start it again** while it refuses: the
systemd unit spares that status (`RestartPreventExitStatus=78`) and, run by launchd, the daemon ends
well after leaving the reason in its log. A service installed **before 0.59.0** still starts it
again and again (launchd without end, systemd up to its start limit): `local-delegate doctor` says
so and `local-delegate service install` renews the definition. If you wrote yours by hand, copy the
new lines from [Daemon](Daemon.en.md#macos-launchagent).

## A client gets 401 after updating to 0.60.0

Since 0.60.0 the port requires a token on loopback too. The daemon gives the credential to the entries
of Claude Code, Codex and opencode that had none, but an **open** client keeps its old configuration
until you restart it. If it is still the same afterwards, `local-delegate doctor` says which entry cannot get in and
`local-delegate update` corrects it. A program of yours that called the port with nothing has to send
`Authorization: Bearer <token>`: `local-delegate token --header` prints that header as JSON.

## The panel page answers 503: "not built"

The root answers so when the built output of the panel lacks its `index.html` or is incomplete (a
clone that was never fully built or a broken package). `/api/*` keeps answering. From a clone,
`python scripts/build_panel.py`; if you installed the package from PyPI, reinstall it.

## `[local-delegate error] could not connect to the backend: …`

The OpenAI-compatible backend does not respond at `LOCAL_DELEGATE_BASE_URL`. Following the colon is the **cause**, which is the same one shown by the panel badge, `local_status`, and `doctor`, and which the usage log saves in the `connection_failure` key (`fallo_conexion` up to version 0.34.0, with values in Spanish: `rechazada`, `sin_ruta`, `timeout_conexion`…). Versions prior to the cause simply said "could not connect to the endpoint."

| Cause (`connection_failure`) | Badge | What it says | What to do |
|---|---|---|---|
| `dns` | down · no resolution | name `<host>` cannot be resolved (VPN or DNS?) | Check the name in `LOCAL_DELEGATE_BASE_URL`; with a remote backend, use `tailscale status` or the 100.x IP of the tailnet |
| `refused` | down · no one listening | `<host>` refuses the connection: nothing is listening on that port | Start llama-swap (locally) or check the port; on another machine, start it there |
| `no_route` | down · no route | no network route to `<host>` | Check the network to that host: VPN, firewall, Tailscale |
| `connect_timeout` | down · no answer | `<host>` does not answer the connection (route, firewall, or VPN) | Same as `no_route`; this is the typical case of a VPN consuming the traffic |
| `credential` | no access (amber) | `<host>` responds `<N>`: it is up but rejects the credential | `LOCAL_DELEGATE_API_KEY` is missing or invalid in the caller's environment (see below) |
| `http_error` | responds with error (amber) | `<host>` responds HTTP `<N>` | Check `LOCAL_DELEGATE_BASE_URL` (is `/v1` missing?) |
| `invalid_response` | invalid response (amber) | `<host>` responds to `<endpoint>`, but with an unrecognizable body | What is listening on that port is not an OpenAI-compatible backend |
| `no_response` | no timely response (amber) | `<host>` accepts the connection but does not respond in time | The backend is hung or saturated; check it on that host |
| `invalid_url` | down · invalid URL | the backend URL is invalid: check LOCAL_DELEGATE_BASE_URL | Correct the URL |
| `transport` | down · network failure | network failure with `<host>` | No specific clue: check the backend on that host |
| `unknown` | down · unexpected failure | unexpected failure when probing `<host>` | Same; the exception type is shown in parentheses in the details |

The red badge (with "down") is for when the backend cannot be reached; the amber one is for when **someone answers** but the response is not usable. In the panel, two consecutive failed probes are required to switch to "down"; see [Savings & metrics](Savings-and-metrics.en.md#backend-and-model-status).

- Verify that your backend is running: `curl http://127.0.0.1:9292/v1/models`.
- If you use llama-swap **on this machine** and want the MCP to start it automatically, enable the opt-in
  (`LOCAL_DELEGATE_AUTOSTART=1` + `LLAMASWAP_CONFIG`/`LLAMASWAP_EXE`). See
  [llama-swap recipe](../recipes/llama-swap-blackwell.md).
- Other backends (Ollama, LM Studio, vLLM) are started by you; auto-start is only for llama-swap.
- **With a backend on another machine**, the MCP does not ask "Should I start it?" nor does it attempt to start it,
  regardless of the value of `LOCAL_DELEGATE_AUTOSTART`: it cannot start anything outside of this machine.
- **A delegation gives up after 10 s if it cannot connect.** That timeout is only for
  **connection**; reading follows `LOCAL_DELEGATE_TIMEOUT` (180 s by default), so the
  wait while llama-swap loads a model does not change. Previously, with a VPN consuming the traffic,
  each delegation would hang for 75–95 s until the operating system timed out the connection.
- **After 3 consecutive connection failures, `local_*` stop trying for a while.** They respond
  immediately with "the backend has not responded for X min... you do this task," without calling it and without counting
  as a delegation or a failure. After 60 s (doubling up to 600 s), the next call tries again, and `local_status`
  closes it as soon as it sees the backend. See
  [Cutoff due to unreachable backend](Configuration.en.md#unreachable-backend-breaker).

If the backend is on another machine:

- `dns` (or `Could not resolve host` with `curl`): MagicDNS is not resolving; first try
  `tailscale status` and `tailscale ping <PC>` from the Mac.
- `connect_timeout` or `no_route` (`Operation timed out` with `curl`): DNS resolved, but the
  route/grant is missing, Tailscale Serve is not active, or a VPN is consuming the traffic.
- `credential` (`401`): the network is working; save the key in the Keychain (service
  `local-delegate-remote`, see [Credentials in the Keychain](Remote-backend.en.md#credentials-in-the-keychain-claude-code-and-claude-desktop))
  and see what source `local-delegate doctor` says in "backend credential."
- Do not switch to full remote MCP to "fix" `path`: the MCP must remain local on the Mac.

Complete guide: [Remote Backend Mac → PC](Remote-backend.en.md).

## `[local-delegate error] <model> responded 404` (or "model not found")

The configured model ids do not exist in your backend. Adjust
`LOCAL_DELEGATE_MODEL_MECHANICAL/_LONG/_CODE/_VISION` to the actual ids (e.g., with Ollama,
`llama3.1`, `qwen2.5-coder:14b`…). See [Configuration](Configuration.en.md).

**If it started after updating to 0.28.0:** the long, code, and vision defaults changed to
`gemma4-26b-a4b`, `qwen36-35b-a3b`, and `gemma4-12b`. If your llama-swap `config.yaml` still uses
`llama31-8b`, `qwen25-coder-14b`, or `qwen3-vl-8b`, rename them there or set the variables to the ids
you have.

**If `local_describe_image` started failing after updating to 0.55.0:** the default vision model changed from `gemma4-12b` to `qwen36-35b-a3b-vision` (Qwen3.6 35B-A3B with `--mmproj`). If your
catalog does not have that entry, set `LOCAL_DELEGATE_MODEL_VISION=gemma4-12b` or add it (see the
`docs/recipes/llama-swap-vision.md` recipe). `doctor` reports this under "model for each role".

**If `local_explain_code`, `local_boilerplate`, or `local_commit_msg` started failing after
updating to 0.56.0:** the default code model changed from `qwen36-35b-a3b` to
`inkling2-mini` (Inkling 2 Mini), which requires llama.cpp b12828 or later and its entry in the
llama-swap catalog. If you don't have it, set `LOCAL_DELEGATE_MODEL_CODE=qwen36-35b-a3b`. `doctor`
reports this under "model for each role".

## `Error executing tool <name>` without further text

Since 0.48.0 (issue #552), an input validation error (missing `text` or `path`,
`fields=[]`, a `target` that already exists, a protected path or one outside of
`LOCAL_DELEGATE_ALLOWED_DIRS`, an invalid image) arrives with its message following it:
`Error executing tool <name>: <what to fix>`, via stdio and via the daemon's HTTP. If you see the
line without text following it, or you have an older version (update), or it is an internal failure,
which is still being intentionally masked.

## `UserPromptSubmit operation blocked by hook` — Claude Code won't let you type

Exact symptom, in every prompt:

```
UserPromptSubmit operation blocked by hook:
python.exe: can't open file 'C:\\UsersTuUsuario.claudehookslocal-delegatesuggest_delegate_prompt.py'
```

Notice the path: **it lost the slashes**. Versions **prior to 0.14.0** registered the
hook as `python C:\Users\...\hook.py` without quotes, and the shell to which Claude Code delivers that
command interprets each `\` as an escape and deletes it. This only affects Windows, and with
`UserPromptSubmit` it doesn't degrade: it blocks.

How to fix:

1. Remove the local-delegate entries from `~/.claude/settings.json` (those pointing to
   `hooks/local-delegate/`) so you can type again.
2. Update to **0.14.0 or later** and reinstall: `uvx local-delegate-mcp install`. From that
   version, the path is quoted and uses `/` slashes, which works in sh, cmd, and PowerShell.
3. Check with `local-delegate doctor` — "registered hooks" should show `[ OK ]`.

## `doctor` gives `[WARN] duplicate hooks`

Claude Code has the local-delegate hooks twice: in `~/.claude/settings.json` and in the
plugin. Each event runs twice. This usually happens when downgrading to 0.39 without `uninstall`
beforehand: 0.39 does not know about the plugin and rewrites its hooks in settings.

- To stay on 0.40 or later: `local-delegate update` removes the ones in settings and keeps the
  plugin.
- To go back to 0.39: first `local-delegate uninstall` with the current version, and then
  install 0.39.
- To stay in settings with the current version: `local-delegate install --claude-delivery
  settings`, which uninstalls the plugin and restores the hooks in the same step.

Restart any open Claude Code sessions afterward: hooks are read at startup.

## `doctor` gives `[MISSING]` or `[WARN]` in the Claude Code plugin

- **plugin hooks interpreter** as `[MISSING]`: the `ld_bin` option points to an interpreter
  that no longer exists (the `uv tool` environment was deleted or moved). The plugin hooks
  let everything pass without acting, so you wouldn't notice. `local-delegate install` refills it.
- **Claude Code plugin** with another version or in another language: `local-delegate update` (version)
  or `local-delegate install` (language).
- **Claude Code version** below 2.1.292: update Claude Code (`claude update`);
  until then `install` continues via settings. The Claude Desktop Code tab requires 2.1.286 and
  the VS Code extension requires 2.1.299, and those versions cannot be read from the CLI.

## `doctor` says the backend is DOWN but llama-swap is running

If it responds to `curl` with **401**, it is not down: it is up and **the credential is missing in that
environment**. Since 0.18.1, `doctor` doesn't even get there — it asks the daemon first, which does
have a credential, and only tests on its own if there is no daemon. If you still see this, export
`LOCAL_DELEGATE_API_KEY` in the shell from which you are running it.

Now `doctor` no longer calls it "down": the "backend" check shows the **detail of the cause** (the
table from the previous section about "could not connect to the backend") and a hint that
depends on **who** saw the failure and **where** the backend is:

- A 401 seen by `doctor` in its own probe shows `[ -- ]` (could not check) with the hint "export
  LOCAL_DELEGATE_API_KEY in this environment": what is missing is the key in **this** console.
- A 401 seen by the **daemon** shows `[WARN]` with "the daemon key is invalid: check
  LOCAL_DELEGATE_API_KEY in its launcher".
- With the backend on another machine, no hint says simply "start llama-swap": it says where
  ("start llama-swap on `<host>` or check the port") or tells you to check the network (VPN, firewall,
  Tailscale).

`local_status` uses the same criteria in its `Backend:` line: `up`, `NO ACCESS: <detail>`
(credential), `RESPONDS WITH ERROR: <detail>` (someone answers, but with an error, with an unintelligible
body, or without responding in time) or `DOWN: <detail>` (unreachable). Neither `doctor` nor
`local_status` wait for a second failure like the dashboard: they make a single query and report what they see.
Status probes time out at 3s if they cannot connect and at 2s if no response is received, so with an unreachable
backend, they take at most that long.

## The `local_*` tools return `401` even though `doctor` says the backend is fine

**They are two different paths to the same backend, and only one carries the credential.** The daemon receives it from its launcher (on Windows, decrypted with DPAPI); the MCP process in `stdio` mode is started by the **client** and inherits the client's environment, where it is normally not present. Thus, `doctor` can see everything is fine while each delegation fails.

The **"backend credential"** check warns about this:

```
[WARN] backend credential: the backend requires a credential and Claude Code is communicating via stdio
       without it: its local_* tools will return 401
       fix it with: local-delegate install --mcp-mode http
```

The solution is to point the MCP input to the daemon, which already has the secret:

```bash
local-delegate install --clients claude --clients codex --no-hooks --no-skill --no-memory --mcp-mode http
```

Afterward, **restart the client** and verify that a tool actually responds — `doctor` saying `[ OK ]` does not prove it.

Note: `--api-key-env` does **not** resolve this case. It forwards `${LOCAL_DELEGATE_API_KEY}`, which comes from the same empty environment. It is useful when the variable does exist and only needs to be propagated.

## `uv tool upgrade local-delegate-mcp` says "Nothing to upgrade" and the version does not change

This happens when the package was installed with an exact version (`uv tool install "local-delegate-mcp==X.Y.Z"`): uv saves that pinning in the tool's environment `uv-receipt.toml`, and `uv tool upgrade` respects it, so it updates nothing and exits with code 0.

Reinstall without pinning, using the same extras you used for installation:

```bash
local-delegate service stop   # before reinstalling: see Daemon
uv tool install "local-delegate-mcp[llamaswap]@latest"   # or local-delegate-mcp@latest without extras
local-delegate update
```

Why the first step matters: [Updating the package](Daemon.en.md#updating-the-package).

Since 0.45.1 (issue #488), `local-delegate update` and `local-delegate doctor` detect this automatically: they read the receipt at the root of the tool's environment (on Windows `%APPDATA%\uv\tools\local-delegate-mcp\`, on macOS and Linux `~/.local/share/uv/tools/local-delegate-mcp/`), warn that the installation is pinned, and provide that command with your extras instead of `uv tool upgrade`. If the receipt cannot be read or is not recognized, they continue to recommend `uv tool upgrade`. Do it in another terminal: `update` does not reinstall the environment from which it is currently running.

## `uvx` cannot find the command / Claude does not start the MCP

- Use the absolute path to `uvx` in `command` (Claude Desktop may not inherit your PATH), e.g., `C:\Users\<your>\.local\bin\uvx.exe`.
- The package command is `local-delegate-mcp` (or the alias `local-delegate`).

## The web interface does not appear at `http://127.0.0.1:9393`

- In daemon mode, verify `GET http://127.0.0.1:9393/api/daemon` and run `local-delegate serve` if it does not respond.
- Is `LOCAL_DELEGATE_WEB=0` set? Remove it.
- If there is **another instance** of Claude (Code + Desktop) already serving the port, the second one will not mount a new embedded web interface. Migrate clients to the [shared daemon](Daemon.en.md) to eliminate this dependency on the `stdio` lifecycle.

## The model takes a long time on the first call

It is the *cold-load* in VRAM (llama-swap loads the model on the fly). Subsequent calls are hot.
Adjust the llama-swap `ttl` for the VRAM/latency balance — see
[recipe · VRAM unloading](../recipes/llama-swap-blackwell.md#vram-unloading-ttl).

To know if it was loading or a truly slow model, look at the row in the activity table: "wait
X s · inference Y s" separates what was waiting (turn, slot, llama-swap queue, **loading**) from
generation. If it also shows **"slow ×0.37"**, the model generated at 37% of its normal speed; with
a local backend, the event saves `free_ram_mb`, and very low free RAM usually means
Windows evicted part of the model from VRAM (see [Savings & metrics](Savings-and-metrics.en.md#what-is-measured)).

## Very little free RAM remains with a large model loaded

With large MoEs (`qwen36-35b-a3b`, 16.5 GB GGUF; `gemma4-26b-a4b`, 12.7 GB) and
`--load-mode mmap`, llama-server maps the entire file into RAM and leaves the experts of the
`-ncmoe` layers in the CPU: on a 32 GB PC shared with a browser or video, between 0.4 and 1.4 GB
remain free **while the model waits for its `ttl`** (measured in the 0.36.0 live pass; during
calls, it did not drop below 1.5 GB). It is not a leak: it is the loaded model. The risk is that another heavy app
open at that time forces Windows to evict model pages (a "slow" call) or, in the
worst case, to run out of memory.

`local-delegate` does not unload models on its own: the lever is the `ttl` of each model in the
llama-swap config. Upon unloading, the GGUF pages move to the Windows *standby* list,
which counts as available RAM and recovers itself if another app requests it; if no one requests it,
the next load re-maps them without reading the disk. That is why a short `ttl` for large
models costs little: it shortens the time with tight RAM, and a burst of consecutive calls remains
hot. To lower it to 60 s only for the two large ones:

```bash
local-delegate llamaswap residency --ttl gemma4-26b-a4b=60 --ttl qwen36-35b-a3b=60 --dry-run
local-delegate llamaswap residency --ttl gemma4-26b-a4b=60 --ttl qwen36-35b-a3b=60
```

Writing leaves a copy (`.bak`) and is atomic; with `-watch-config`, llama-swap reloads the config
(and unloads whatever is loaded), so do not do it in the middle of a measurement. To check the
effect: load the model with a long-role call and check the free RAM in the panel (or with
`Get-Counter '\Memory\Available MBytes'`) before and after the `ttl` expires; the
`UNLOADED by ttl` line in the llama-swap monitor marks the moment. If the cold reload of an
isolated call weighs more than the RAM gained, revert to the previous value with `--ttl <model>=120`.

## A delegation is waiting its turn ("waiting for daemon turn")

It is the daemon's **turn**, not a failure: its model clashes in llama-swap with one currently in use (loading it would evict it), and it waits for that operation to finish instead of removing the model. The row's `title` and "In progress" indicate which models have the turn; `local_status` says "Turn: yes (clashes: …; in use: …; waiting: N)".

- **This is expected** when using two different model tools at once (a long summary and a commit message, for example). The wait is recorded in the log as `turn_wait_ms`.
- **A burst mixing models can wait for minutes** (issue #537). Turns are handled in order of arrival and only allow those compatible with everything ahead to move forward; thus, a burst alternating tools of models that do not fit together (interleaved summaries and code explanations) changes the model at every handover. Measured case: a 29,000-character `local_summarize` took 343 s, of which 292 s were waiting for a turn behind four operations and four model changes; inference took 38 s. It is not slowness: Claude Code moves the call to the background after 2 min and the result arrives regardless, because the daemon sends progress every 20 s. Since then, if the turn wait reaches `LOCAL_DELEGATE_TURN_WAIT_NOTICE_S` (60 s), the response includes a notice stating so (`[local-delegate warning: this call waited N s for the common turn…]`; in `local_extract`, `_local_delegate.turn_wait`). **Grouping calls by tool** (all summaries, then all code) avoids model changes and reduces this.
- **If it never progresses**: at `LOCAL_DELEGATE_TURN_MAX_S` (600 s) without any backend calls in flight, the first in the queue is forcibly granted (`turn: "forced"` in the log). If you see forced turns often, something is getting stuck while holding the turn: check "In progress".
- **If the client cuts off early**: Codex cuts off an MCP tool at 60 s and Claude Code after 5 min without an HTTP response. Report them as stated in [Installation](Integration-install.en.md#mcp-client-timeouts). Since #479, the daemon sends progress every `LOCAL_DELEGATE_PROGRESS_INTERVAL_S` (20 s) while the call is waiting or working, so Claude Code's inactivity timeout should not be reached. The daemon does not always realize this cutoff; therefore, it has its own timeout, `LOCAL_DELEGATE_CALL_MAX_S` (1800 s), after which it cancels the call and logs it as a failure (`cancel_reason: "deadline"`).
- **"Queue saturated"**: you had been waiting for a turn or a slot for `LOCAL_DELEGATE_QUEUE_MAX_WAIT_S` (900 s) without the queue advancing (no backend calls finished). Something is stuck or there are too many simultaneous delegations for the backend: retry later or perform the task without delegating. It is logged as `error: "queue_saturated"` and counts as an Error. Lower this value if your client cuts off earlier (for example, below Claude Code's 5-minute inactivity limit) to receive the notice in time.
- **If you don't want a turn**: without `LLAMASWAP_CONFIG` in the daemon, there is no turn, and the daemon allows llama-swap to evict whatever is necessary.

## `llamaswap residency` does not write, or says what llama-swap did

Writing the config causes llama-swap (with `-watch-config`) to reload in about 2 s, **download all models, and cut off any client's ongoing requests**. That is why the command **does not write** if there are ongoing local-delegate delegations, in-flight requests in llama-swap, or loaded models, nor if it cannot know ("unknown": without the daemon and without the llama-swap credential in the shell). The error states which one it is; wait, or use `--now` if you don't mind cutting them off.

After writing, it says what llama-swap did, using the log line that determined it:

| Message | What happened | What to do |
|---|---|---|
| "llama-swap reloaded the config" | The reload went well | Nothing |
| "llama-swap rejected the config and continues with the previous one" | llama-swap did not accept it (`failed to reload config` or `failed to build new server during reload`). The command **restores the copy** so the file matches what is running, and leaves the rejected one in another dated copy | Read its error, correct it, and try again |
| "llama-swap is not watching the file" | "reloading configuration" did not appear within 10 s: llama-swap is running without `-watch-config` | The change applies on the next startup. If the daemon starts it, set `LLAMASWAP_WATCH_CONFIG=1` in its launcher |
| "llama-swap down" | llama-swap is not responding | The change applies on the next startup |

If it started reloading and did not finish within 45 s, it says "unresolved". To go back:
`local-delegate llamaswap residency --restore <config>.<YYYYMMDD-HHMMSS>.bak`.

## The dashboard is empty

There is no `usage-YYYYMM.jsonl` yet (it is created during the first delegation after starting the MCP), or `LOCAL_DELEGATE_LOG_DIR`/`LOCAL_DELEGATE_LOG` points to a different path than the one the web reads. The dashboard footer shows how many files were read (`files_read`) — if it is 0, this is exactly the issue.

## `doctor` gives `[WARN] cost and padding`

The `config.cost` check looks at whether the equivalent cost figure is reliable and whether history is being lost. It does not read transcripts: it reads what `local-delegate recompute-cost` left in `LOG_DIR`. It gives a `warn` for two reasons, and if both are met, it states them together:

- **"N delegation(s) pending padding, the oldest from D days ago"**. There are delegations without an assigned model whose transcript is less than 10 days away from being deleted (Claude Code deletes them after the `cleanupPeriodDays` in `~/.claude/settings.json`, which is 30 if not set). Run `local-delegate recompute-cost`: it assigns them by cross-referencing the log with the transcripts, and the warning disappears. Once the transcript is deleted, that delegation is valued forever using the backup (see [Configuration](Configuration.en.md#equivalent-cost)). It warns even if the command has never been run: it looks at the oldest pending one, not the date of the last padding.
- **"the last check (…) does not match what Claude Code charges"**. The package price table does not reproduce the cost that Claude Code calculates in its transcripts: a model is missing (it names them) or some price does not match. In the meantime, delegations from a model without a price do not sum up dollars, and the panel counts them separately. The fix is an up-to-date table: update the package (the weekly watcher opens a PR when the pricing page changes) and run the command again.

`unknown` ("no check saved") is not an error: it is a machine without Claude Code transcripts or one where the command has not been run. The check never returns `missing`.

## The quota block says "uncalibrated"

This is expected. To determine what part of a 5h or weekly window the delegated amount represents, at least **three statusline measurements from different windows** are needed with a dispersion of less than 25%, and until then, the panel does not show any percentage. These measurements come from the statusline log (`~/.claude/quota-statusline.jsonl` or `~/.claude/cuota-statusline.jsonl`, which are the same), which only exists if your statusline writes to it; without it, the block states so and cannot calibrate. Run `local-delegate recompute-cost` to incorporate new measurements. The block also shows how many were discarded and why (contaminated, small variation, overlapping...): a measurement taken while another session not in the log was spending quota is not useful for calibration. If usage limits change (the watcher opens a PR with the new text), discard the old calibration with `local-delegate recompute-cost --reset-calibration five_hour` (or `seven_day`).
