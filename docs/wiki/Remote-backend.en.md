**English** · [Español](Remote-backend.md)

# Remote Backend Mac → PC

The recommended configuration runs the MCP on the Mac and only sends inference to the llama-swap on the PC. This way, `local_summarize(path="/Users/...")` opens the file on the Mac and preserves context savings; an MCP executed entirely on Windows cannot open that path.

```text
Codex/Claude (Mac) -> local-delegate 0.14.0 (Mac) -> private HTTPS -> llama-swap (PC) -> GPU
```

## Requirements already ready on the PC

- llama-swap listens on loopback and requires `apiKeys` via an environment variable.
- Tailscale Serve publishes `9292` and `9393` only within the tailnet; Funnel and router ports remain closed.
- The policy allows the Mac to reach those ports.
- The Mac saved the same key with the Keychain service `local-delegate-remote`.

Define the PC's MagicDNS name only once and let the rest of the commands reuse the URL:

```bash
export PC_MAGICDNS="PC_MAGICDNS"
export LOCAL_DELEGATE_BASE_URL="https://${PC_MAGICDNS}:9292/v1"
export LOCAL_DELEGATE_AUTOSTART="0"
export LOCAL_DELEGATE_API_KEY="$(security find-generic-password \
  -a "$USER" -s local-delegate-remote -w)"

curl --fail --max-time 5 \
  -H "Authorization: Bearer $LOCAL_DELEGATE_API_KEY" \
  "$LOCAL_DELEGATE_BASE_URL/models"
```

It must return model JSON. `401` means key missing/incorrect; timeout means route, grant, or Serve; DNS error means MagicDNS.

## Serving and joining with the assistant (`setup --serve` and `setup --join`)

To set this up without doing it manually, there are two commands. Neither opens anything to the internet without a key.

**On the serving machine (Linux with NVIDIA GPU, Docker, and the NVIDIA container toolkit):**

```bash
local-delegate setup --serve --dry-run          # shows what would be generated; writes nothing
local-delegate setup --serve --tier 24          # writes serve.sh and cloud-init.yaml
local-delegate setup --serve --tls caddy --domain ld.example.com   # Caddy instead of Tailscale
```

- Generates `serve.sh` (and `cloud-init.yaml`, which carries that same script, to paste it when creating a rented machine). It is copied to the server and executed there with `sudo bash serve.sh`.
- The script downloads the models for the tier with their fixed SHA-256 (if it doesn't match, it deletes the file), starts llama-swap in Docker on `127.0.0.1`, and sets it up as a systemd service.
- **The key (`apiKeys`) is created on the server**, in `/etc/local-delegate/api-key` with `0600` permissions; the llama-swap `config.yaml` is also `0600`. It is not printed to the screen, nor included in the systemd unit, nor in a command line, nor in `docker run -e`. The `cloud-init.yaml` carries no secrets (a provider's user-data is not a place for keys).
- **TLS**: by default, Tailscale Serve (`tailscale serve --bg --https=443`): only within your tailnet and without opening ports. With `--tls caddy --domain …` it puts Caddy in front, which does expose ports 80 and 443, but the backend still requires the key.
- As long as the model hashes remain marked as pending in `profiles.json`, the command refuses to write (with `--dry-run` it does show the plan).

**On the machine using that backend:**

```bash
local-delegate setup --join https://pc.example-tailnet.ts.net --dry-run   # only shows the steps
local-delegate setup --join https://pc.example-tailnet.ts.net
```

- Asks for the key via keyboard (without echo) or takes it from the environment variable whose **name** you provide with `--key-env NAME`; it is never passed as an argument. It can be read on the server with `sudo cat /etc/local-delegate/api-key`.
- Rejects `http://` (except towards this same machine): the key does not travel without TLS.
- Verifies the key with an authenticated request to `<url>/v1/models`. If the server rejects it or does not respond, nothing is saved.
- Saves the key in the system credential store (`local-delegate-remote` service, the same as the Keychain below) and executes `install --base-url <url>`.
- To use a cloud API instead of your own GPU, use `install --provider` (no need to serve anything).

## Automatic loading from Keychain

This block leaves the URL and the secure Keychain reading in `~/.zshrc`. It does not save the key in plain text and avoids repeating `export` in every terminal:

```bash
touch "$HOME/.zshrc"
python3 - <<'PY'
import os
import re
from pathlib import Path

path = Path.home() / ".zshrc"
text = path.read_text() if path.exists() else ""
text = re.sub(
    r"(?ms)^# local-delegate remote begin\n.*?^# local-delegate remote end\n?",
    "",
    text,
)
base_url = os.environ["LOCAL_DELEGATE_BASE_URL"]
block = f'''# local-delegate remote begin
export LOCAL_DELEGATE_BASE_URL="{base_url}"
export LOCAL_DELEGATE_AUTOSTART="0"
export LOCAL_DELEGATE_API_KEY="$(security find-generic-password -a \"$USER\" -s local-delegate-remote -w 2>/dev/null)"
# local-delegate remote end
'''
path.write_text(text.rstrip() + "\n\n" + block)
PY
source "$HOME/.zshrc"
```

## Credentials in the Keychain (Claude Code and Claude Desktop)

The `~/.zshrc` block above only applies to what starts from a terminal. Claude Desktop opened from the Dock only receives the launchd environment, and a Claude Code session launched from Desktop inherits your login shell's environment only if Desktop manages to resolve it in time (otherwise, its log says `Shell environment extraction timed out`). Without the variable, the MCP sent the request without a key and the backend silently replied with `401` (issue #409).

Since 0.41.0, the MCP, the daemon (LaunchAgent), and the plugin mod look for each credential in this order: **the environment variable and, if missing, the Keychain**. Save both once:

| Credential | Variable | Keychain Service |
| --- | --- | --- |
| Backend key (PC's llama-swap) | `LOCAL_DELEGATE_API_KEY` | `local-delegate-remote` |
| Daemon port token (mod, panel) | `LOCAL_DELEGATE_WEB_TOKEN` | `local-delegate-web-token` |

```bash
security add-generic-password -U -a "$USER" -s local-delegate-remote -w
security add-generic-password -U -a "$USER" -s local-delegate-web-token -w   # if the daemon uses a token
```

`-w` at the end makes `security` prompt for the value via keyboard (it won't remain in history); `-U` replaces it if it already existed.

**If you switch backends** (for example, from `http://127.0.0.1:9292` to another machine), the
`local-delegate-remote` entry stays bound to the previous origin (`local-delegate-remote-host`)
and does not work for the new one. Store the key under the service bound to the new origin, the
one `local-delegate doctor` suggests: `security add-generic-password -U -a "$USER" -s
"local-delegate-remote@https://<host>:9292" -w` (#791). To verify it is there **without printing it**:

```bash
security find-generic-password -a "$USER" -s local-delegate-remote >/dev/null && echo KEYCHAIN_OK
```

Behavior:

- The query is `/usr/bin/security find-generic-password -a "$USER" -s <service> -w`, using an absolute path (launchd's `PATH` is minimal) and a **3 s** timeout: if the Keychain is locked, `security` might wait for a dialog, and hanging the MCP would be worse than a `401`. If macOS asks if you allow access, choose "Always Allow".
- It asks **once per process**, even when nothing is found. If you save or change the value, restart the client (or `launchctl kickstart -k gui/$(id -u)/com.local-delegate.daemon` for the daemon).
- The value is not logged, not printed, and not written to any file.
- `local-delegate doctor` reports where the key comes from: `[ OK ]` with "comes from Keychain" or "is in the environment and in the Keychain", and `[WARN]` with the command `security add-generic-password …` when it is **only** in the environment of the shell running `doctor`, which is exactly the case a GUI app cannot see.
- Limit: Claude Code's `--mcp-mode http` input sends `Bearer ${LOCAL_DELEGATE_WEB_TOKEN}`, and Claude Code expands that with its own environment, not via the Keychain. The `stdio` input on this page does not have this problem: the MCP process reads the key itself.

The `remote-env` LaunchAgent from [Codex on Mac](#codex-on-mac) remains the recipe for Codex, which does not read the Keychain; Claude Code and Claude Desktop do not need it.

## Updating the Mac after a release

Since the entry has a pinned version, each new release requires changing the pin. The CLI does this itself:

```bash
local-delegate update --dry-run   # shows what would change, without writing anything
local-delegate update             # applies and leaves the daemon running
```

It checks the actual state of the machine with the same checks as `doctor`, updates the pin where it exists, completes any missing configuration, and finishes by leaving the daemon running: it restarts it if it was running, and starts it if it wasn't. It is idempotent.

This includes **Claude Code hooks**: if those in `~/.claude/hooks/local-delegate/` are not the ones from the installed package, it replaces them, and leaves the read hook as it was —registered if it was, unregistered if not—. Until version 0.31.1 it didn't do this: it only checked if the files existed, so after updating the package, the hooks from the version used for the last `install` were still running. The inference backend **is not touched** unless you request it with `--restart-backend`, because restarting llama-swap would download the models from VRAM.

**What `update` DOES NOT do: update the CLI itself if you installed it with `uv tool`.** It tells you this upon completion, with the command:

```bash
local-delegate service stop   # stops the daemon before reinstalling
uv tool upgrade local-delegate-mcp
local-delegate update         # restores what is out of date and starts the daemon
```

What each step does is described in [Updating the package](Daemon.en.md#updating-the-package).

It does not execute it itself, and it's not laziness: `uv tool` reinstalls the entire environment, which is **the same one from which `update` is currently running**. Tested on Windows, the reinstallation fails when deleting `Scripts/` —the process has it locked— *after* having deleted the package, so it leaves the installation broken: `uv tool list` starts saying "Failed find package" and the executable breaks. That is why you perform the second step yourself, from another terminal.

Afterward, restart Claude Code and Codex; the package downloads itself when starting the client.

**Why this lives in the CLI and not in `scripts/`.** Previously there was a `scripts/update_to_latest.sh` that never managed to do this job: the published package does not package `scripts/`, so the script was not on the machine that needed to be updated. The rule that emerged from that applies to the entire repository — **what the user executes goes to the CLI; what the repository executes stays in `scripts/`**, which is also no longer even published (see `Repo-hardening.md`).

## Claude Code on the Mac

The entry is pinned to the current version during the rollout. **Pin the current one, not an old one**: a pin also freezes the dependency ranges of that wheel, and those prior to 0.12.2 requested `mcp` without a ceiling, so today they die on import. The key is not pasted into the JSON: Claude expands the variable you loaded from Keychain when starting the session and, if it doesn't have it (Claude Code launched without your shell), the MCP reads it itself from the Keychain (see [Credentials in the Keychain](#credentials-in-the-keychain-claude-code-and-claude-desktop)).

```bash
claude mcp remove local-delegate 2>/dev/null || true
claude mcp add-json --scope user local-delegate "$(cat <<JSON
{
  \"type\": \"stdio\",
  \"command\": \"uvx\",
  \"args\": [
    \"--from\",
    \"local-delegate-mcp==0.14.0\",
    \"local-delegate-mcp\"
  ],
  \"env\": {
    \"LOCAL_DELEGATE_BASE_URL\": \"$LOCAL_DELEGATE_BASE_URL\",
    \"LOCAL_DELEGATE_AUTOSTART\": \"0\",
    \"LOCAL_DELEGATE_API_KEY\": \"\${LOCAL_DELEGATE_API_KEY}\"
  }
}
JSON
)"
claude mcp get local-delegate
claude
```

## Codex on Mac

The following block preserves the rest of `~/.codex/config.toml`, replaces only the `local-delegate` entry, and forwards the key from the environment using `env_vars`; it does not write its value to TOML:

```bash
mkdir -p "$HOME/.codex"
python3 - <<'PY'
import json
import os
import re
from pathlib import Path

path = Path.home() / ".codex" / "config.toml"
text = path.read_text() if path.exists() else ""
pattern = r"(?ms)^\[mcp_servers\.local-delegate(?:\.[^]]+)?\]\n.*?(?=^\[|\Z)"
text = re.sub(pattern, "", text).rstrip()
base_url = json.dumps(os.environ["LOCAL_DELEGATE_BASE_URL"])
block = f'''[mcp_servers.local-delegate]
command = "uvx"
args = ["--from", "local-delegate-mcp==0.14.0", "local-delegate-mcp"]
env_vars = ["LOCAL_DELEGATE_API_KEY"]

[mcp_servers.local-delegate.env]
LOCAL_DELEGATE_BASE_URL = {base_url}
LOCAL_DELEGATE_AUTOSTART = "0"
'''
path.write_text((text + "\n\n" if text else "") + block)
PY
codex mcp list
```

Restart Codex after saving the entry. Codex CLI, the app, and the extension share `config.toml`. For the CLI, simply open a new terminal. If you open the app from the Dock, install this LaunchAgent once (only for Codex: Claude Code and Claude Desktop read the Keychain themselves): it retrieves the key from Keychain upon login and places it in the applications' environment without writing it to disk.

```bash
mkdir -p "$HOME/.local/bin" "$HOME/Library/LaunchAgents"
cat > "$HOME/.local/bin/local-delegate-remote-env.zsh" <<EOF
#!/bin/zsh
token="\$(/usr/bin/security find-generic-password -a "\$USER" -s local-delegate-remote -w 2>/dev/null)" || exit 0
[[ -n "\$token" ]] || exit 0
/bin/launchctl setenv LOCAL_DELEGATE_API_KEY "\$token"
/bin/launchctl setenv LOCAL_DELEGATE_BASE_URL "$LOCAL_DELEGATE_BASE_URL"
/bin/launchctl setenv LOCAL_DELEGATE_AUTOSTART "0"
EOF
chmod 700 "$HOME/.local/bin/local-delegate-remote-env.zsh"
cat > "$HOME/Library/LaunchAgents/com.local-delegate.remote-env.plist" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>com.local-delegate.remote-env</string>
  <key>ProgramArguments</key><array>
    <string>$HOME/.local/bin/local-delegate-remote-env.zsh</string>
  </array>
  <key>RunAtLoad</key><true/>
</dict></plist>
EOF
launchctl bootout "gui/$(id -u)" "$HOME/Library/LaunchAgents/com.local-delegate.remote-env.plist" 2>/dev/null || true
launchctl bootstrap "gui/$(id -u)" "$HOME/Library/LaunchAgents/com.local-delegate.remote-env.plist"
launchctl kickstart -k "gui/$(id -u)/com.local-delegate.remote-env"
test -n "$(launchctl getenv LOCAL_DELEGATE_API_KEY)" && echo "CODEX_GUI_KEY_OK"
```

## Common PC+Mac Turn

Since the version that introduced remote turns, Mac operations and PC operations form **a single queue** in the PC daemon. Previously, each machine went its own way: the Mac sent directly to `:9292` and, if the PC was with another model, llama-swap would change it in the middle of a PC operation (or the PC operation would remain waiting inside llama-swap until the `read_timeout`).

```text
Mac: operation ──▶ POST /api/turn/acquire (PC daemon, :9393) ──▶ heartbeat every 5 s ──▶ :9292 ──▶ release
PC:  operation ──▶ local turn ─────────────── same turn.Turn ─────────────────────────▶ :9292
```

How it works:

- **What the Mac requests.** Before each operation (and at each jump to another model), the Mac process requests a turn from the PC daemon with `POST /api/turn/acquire`. It enters the same queue as the PC operations, with a **lease** that it maintains via a heartbeat (`/api/turn/heartbeat`, every `heartbeat_s` specified by the daemon: one third of `LOCAL_DELEGATE_TURN_LEASE_S`, 5 s at most) and releases it upon completion (`/api/turn/release`), also if the call is canceled or fails. If the Mac stops heartbeating, the lease expires after `LOCAL_DELEGATE_TURN_LEASE_S` (30 s) and those waiting behind continue.
- **Yielding.** If a Mac operation has held the turn for `LOCAL_DELEGATE_TURN_YIELD_S` and blocks another that has been waiting for the same amount of time, the daemon replies with `yield` and the Mac releases it before its next chunk, just like a local operation.
- **Visible on the PC.** While active, each lease has its entry in "In progress" on the PC panel and in `/api/inflight`, with the machine (`host`, `host_via: "lease"`) and its status (in queue, processing, or waiting for the backend). The PC daemon **does not** write a usage event for a Mac operation: it is only recorded in the Mac log (no double counting).
- **While waiting**, the call progress on the Mac says "waiting for turn on <machine>", and the wait respects `LOCAL_DELEGATE_QUEUE_MAX_WAIT_S` just like locally.

### Per-machine configuration

| Machine | Requirements | Variables |
|---|---|---|
| PC (daemon with backend) | The new version daemon and **a secret** in its environment: the backend key (`LOCAL_DELEGATE_API_KEY`, the one required by llama-swap) or the port token (`LOCAL_DELEGATE_WEB_TOKEN`). Without either, the endpoint responds `403 turn_needs_secret` | `LOCAL_DELEGATE_TURN_SERVER` (`on`), `LOCAL_DELEGATE_TURN_LEASE_S` (30), `LOCAL_DELEGATE_TURN_MAX_LEASES` (16), `LOCAL_DELEGATE_TURN_YIELD_S` (120) |
| Mac (client with remote backend) | Nothing new: with `LOCAL_DELEGATE_BASE_URL` pointing to the tailnet, `auto` requests a turn from `https://<same host>:9393/` using the backend key it already has | `LOCAL_DELEGATE_TURN_URL` (`auto`), `LOCAL_DELEGATE_REMOTE_WEB_TOKEN` (optional) |

With the configuration on this page (`LOCAL_DELEGATE_BASE_URL=https://pc.example-tailnet.ts.net:9292/v1`),
the Mac requests a turn from `https://pc.example-tailnet.ts.net:9393/`. `tailscale serve` already publishes `9393`.
If the PC's web port is not the same as the Mac's, or there is an `ssh -L` tunnel making the backend appear local, use the explicit URL: `LOCAL_DELEGATE_TURN_URL=https://pc.example-tailnet.ts.net:9393`.

To check it: `local_status` on the Mac says "Remote turn: active at ...", and
`local-delegate doctor` actually tests it on the "daemon turn" line (see
[Integration & install](Integration-install.en.md)): on the Mac, that the PC's daemon accepts its
credential; on the PC, that its daemon has a secret and which models could not name a remote
operation (the endpoint removes `:`, `/` and other characters from the model name, and then responds
`no_turn`; you fix it with an alias without those characters in the llama-swap config, used as
the name on the Mac). The `doctor` test is a `release` of a lease that does not exist: it
does not take a turn nor touch anything.

### Security

- **Credential.** The Mac sends `Authorization: Bearer` with `LOCAL_DELEGATE_REMOTE_WEB_TOKEN` (or the
  Keychain, `local-delegate-remote-web-token` service) if it exists and, if not, **the backend key**
  (`LOCAL_DELEGATE_API_KEY`), the same one it already sends to `:9292`. The PC daemon accepts its token
  from the port or that key, compared in constant time. The **three routes** of `/api/turn/` are
  accessible with the backend key even if you don't have the port token: whoever has it can already
  use the GPU directly, so the turn gives them nothing new. The rest of the port continues to ask
  for its token. Only `Bearer` (neither `Basic` nor the panel cookie, nor requests with `Origin`: a
  browser cannot use them). The credential is never logged or returned.
- **`auto` never asks a public host.** It only discovers private hosts, determined by the text
  and without DNS resolution: loopback, local network, tailnet (`100.64.0.0/10`, `fd7a:…`), or
  link-local IPs; a `.ts.net`, `.local`, `.lan`, `.home.arpa`, or `.internal` name; or a short
  name without dots. With a public backend (`https://api.example.com/v1`), **no** request is made
  and the key does not leave; `local_status` says "unavailable (public_host)".
- **Plain text.** With an explicit `http://` URL to a host that is not private, the client warns
  once in the error log and states it in `local_status` and in `doctor`: the credential would travel
  unencrypted. Use `https` or the tailnet address.
- **Never to itself.** A loopback URL with its own web port, or a daemon with the same
  `daemon_id` as the local `daemon.json`, is `self`: no remote turn is requested.

### Degradation

The turn is an improvement, never a blocker:

- **PC daemon unusable** (does not respond, previous version, or `TURN_SERVER=off` → 404,
  credential rejected → 401/403, unreadable response): the operation **continues without a turn, as
  before**, and the event is stated in `remote_turn` (`unreachable`, `unsupported`, `unauthorized`,
  `needs_secret`, `bad_response`). A 502, 503, or 504 whose body is not part of the turn protocol (a
  reverse proxy like `tailscale serve` or nginx with the daemon behind it down) counts as
  `unreachable`, not as `bad_response` (since 0.47.1, issue #512). The reason is sent once per
  process to the error log and is remembered
  for 60 s (10 min with 404/405, or if it doesn't respond and never gave a turn in that process), to avoid paying the delay on every
  operation.
- **Daemon full** (`429`, more than 16 leases or 8 from a single machine): the Mac **waits** and
  retries, within `LOCAL_DELEGATE_QUEUE_MAX_WAIT_S`; it does not leave without a turn.
- **Lease lost** (`expired`: the Mac stopped heartbeat or the PC restarted the daemon): the ongoing
  call terminates, and before the next send, a turn is requested again at the end of the queue.

Mixed versions: with an older Mac, the Mac goes directly to `:9292` as always; with an older PC,
`acquire` returns 404 and the Mac continues without a turn (`remote_turn: "unsupported"`).

### Rollback

- **On the Mac:** `LOCAL_DELEGATE_TURN_URL=off` (in `~/.zshrc` and in the environment of GUI
  clients, like `LOCAL_DELEGATE_API_KEY` above). It never requests a turn and reverts to the
  previous behavior; `local_status` says "Remote turn: disabled".
- **On the PC:** `LOCAL_DELEGATE_TURN_SERVER=off` in the daemon environment and restart it. The
  endpoint responds with 404, like a previous daemon, and Macs continue without a turn without breaking anything.

### Recommended Topology

As long as `:9292` is published on the tailnet, an old or external client can skip the queue. In order:

1. **Now:** nothing to change; wait for the Mac to have the version with the remote turn.
2. **With the Mac updated and `remote_turn: "granted"` in its log:** restrict `:9292` in the tailnet ACL to devices using local-delegate, so nothing external can use it.
3. **Later, if traffic skipping the queue is measured:** have the daemon publish the backend behind itself (a route requiring a live lease) and remove `:9292` from `tailscale serve` (`tailscale serve --https=9292 off`). This is not done: it's on another card.

## Verification

After restarting the client:

1. run `local_status` and confirm backend available/models;
2. run `local_classify` with small text;
3. create a temporary file in `/tmp` and call `local_summarize(path=...)`;
4. open the dashboard with `open "https://${PC_MAGICDNS}:9393"`.

What the panel says when computation is remote (the Mac daemon panel, if you have it):

- `local_status` says `Backend: up` when everything is fine. If not, it states the cause: `DOWN: name does not resolve …` (MagicDNS), `DOWN: … does not respond to connection` (route, firewall, or a VPN eating the traffic), or `NO ACCESS: …` (the key does not arrive). The full table is in [Troubleshooting](Troubleshooting.en.md).
- The backend badge says the same: "connected", "no access" in amber, or "down · no response" in red. A single failure does not change it; two consecutive failed probes are required.
- The System card has the **Backend** row with the host as a link to that machine's panel (same host, daemon web port, in a new tab; asks for that machine's token). In macOS, the **RAM / VRAM** row says "—". The explanation is in the ⓘ button of the card.
- With the remote backend, a delegation that cannot connect does not ask "Should I start it?" and gives up after 10 s, instead of hanging for as long as it takes macOS to time out the connection (~75 s).

The full canary and rollback are in the
[remote backend technical recipe](../recipes/remote-backend.md).
The authenticated canary passed 20/20,
concurrency 2, two startups, macOS-exclusive `path`, and 401 without key.
