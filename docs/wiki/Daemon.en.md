**English** · [Español](Daemon.md)

# Shared Daemon

## Why it exists

The MCP `stdio` transport requires one process per client or session. This is compatible and simple, but the embedded dashboard lives and dies with the process that won port `9393`. If that process terminates, the other `stdio` instances do not reclaim the port.

`local-delegate serve` avoids this ephemeral lifecycle: it maintains a single process per user that serves MCP Streamable HTTP and the dashboard together.

```text
Codex ───────┐
Claude Code ─┼── HTTP /mcp ──▶ local-delegate daemon ──▶ backend OpenAI-compatible
other client ┘                       │
                                    └── dashboard /
```

## The panel

The daemon serves at `/` the built panel (Astro and Tailwind), with no connection to third parties.
It has four parts: **now** (backend, models and what is in progress), **savings**, **detail**
(activity, clients, projects and hooks) and **machine** (memory, processes, performance and tools).
If the built output is missing, `/` answers 503 and says how to fix it; `/api/*` keeps answering.
What each part shows: [Savings and metrics](Savings-and-metrics.en.md#the-web).

## Startup

```powershell
uv tool install local-delegate-mcp
local-delegate serve
```

With `uvx` or `pip` it starts too, but its path does not last: the daemon cannot give the credential of the port to the clients, and says so in its log.

Defaults:

- MCP: `http://127.0.0.1:9393/mcp`
- Dashboard: `http://127.0.0.1:9393/`
- Status: `http://127.0.0.1:9393/api/daemon`
- Lock/state: user data directory (`daemon.lock` / `daemon.json`)
- Daemon's own errors: `daemon-errors.log` in that same directory (warnings and errors, up to two 256 KB files). With `pythonw`, this is the only trace of why it stopped.

On Windows, a client that resets its connection before it is accepted no longer crashes the listening socket: the daemon re-issues that `accept`. If the socket still closes while the process is alive, the daemon **exits with code 75** (`EX_TEMPFAIL`) instead of remaining unattended: the scheduled task remains free to restart it. And if a `serve` finds the lock held by a registered daemon that has been alive for more than a minute and whose port **refuses** connections, it stops it and starts in its place; a slow daemon, which accepts the connection even if it takes time to respond, is never touched.

`--host`, `--port`, and `--log-level` allow changing the listening settings. Keep `127.0.0.1` unless you have designed authentication and a firewall to expose it: the daemon should not be published on the LAN.

Backend/model environment variables must belong to the **daemon process**, not to each client. For example, to autostart llama-swap:

```powershell
$env:LOCAL_DELEGATE_AUTOSTART='1'
$env:LLAMASWAP_EXE='D:\\path\\to\\llama-swap.exe'
$env:LLAMASWAP_CONFIG='D:\\path\\to\\config.yaml'
$env:LLAMASWAP_WATCH_CONFIG='1'
local-delegate serve
```

## Clients

Codex (`~/.codex/config.toml`):

```toml
[mcp_servers.local-delegate]
url = "http://127.0.0.1:9393/mcp"
```

Claude Code:

```powershell
claude mcp add --transport http --scope user local-delegate http://127.0.0.1:9393/mcp
```

opencode (`~/.config/opencode/opencode.json`, or its CLI):

```jsonc
{
  "$schema": "https://opencode.ai/config.json",
  "mcp": {
    "local-delegate": { "type": "remote", "url": "http://127.0.0.1:9393/mcp" }
  }
}
```

```bash
opencode mcp add local-delegate --url http://127.0.0.1:9393/mcp
```

Configure all clients against the same URL. The daemon and `llama-swap` remain the only two relevant persistent processes: the former owns MCP/dashboard/telemetry; the latter owns the model lifecycle and routing.

The daemon also applies global backpressure with `LOCAL_DELEGATE_MAX_CONCURRENT_REQUESTS` (default `2`). This limit prevents a burst of clients from creating unlimited requests; `llama-swap` remains the sole source of truth for deciding which models can coexist in VRAM.

## llama-swap from the daemon's perspective

**Turn.** If the backend is a **local** llama-swap and the daemon has `LLAMASWAP_CONFIG` (with the `[llamaswap]` extra), it reads the groups from that config hot and distributes the backend by **turn** among colliding models: a delegation whose model would displace the one in use waits, and the panel displays it as waiting locally ("waiting for daemon turn (in use: …)"). The turn is requested before the `MAX_CONCURRENT_REQUESTS` slot, and a queue that does not advance unblocks itself after `LOCAL_DELEGATE_TURN_MAX_S` (600 s) without in-flight calls. Without config, with `matrix`, with a config that llama-swap would reject, or with a remote backend, the daemon proceeds without a turn, as before, and `local_status` and `doctor` explain why. Only the daemon distributes: a loose `stdio` process or the Mac do not request a turn, although their in-flight requests are considered when deciding affinity. Details in [Architecture](Architecture.en.md#turn-affinity-and-slowness) and [Tools](Tools.en.md#turn-two-tools-that-dont-remove-the-model).

**Endpoints for the CLI and `doctor`.** The llama-swap API key lives in the daemon launcher, not in your shell, so `local-delegate llamaswap residency` and `doctor` ask the daemon. All three are behind the port token (`LOCAL_DELEGATE_WEB_TOKEN`) and **never** return `cmd`, headers, or keys:

| Endpoint | Returns |
|---|---|
| `GET /api/llamaswap/status` | `llamaswap` (`ok`, `down`, `unknown`) and `detail`; `models` (`id`, `state`, `ttl`); `in_flight` (in-flight requests per model, from **any** client); `own_delegations` (active own delegations); `config_path` (the config the daemon is using); `watch_config`, `autostart`; and the turn: `turn_active`, `turn_reason` (the reason for "no turn") and `turn_detail` (collisions by group) |
| `POST /api/llamaswap/watch` | Opens a **reload watcher**: subscribes to llama-swap's `/api/events` using the daemon's key and responds `{"id": …}` once it has consumed the initial load, so it sees whatever is written afterwards. `502` with `error` if it fails |
| `GET /api/llamaswap/watch/<id>` | `outcome` (`null` while unknown; then `reloaded`, `rejected`, `not_watching`, `down` or `unresolved` if llama-swap started reloading and did not finish within 45 s) and `line`, the llama-swap line that decided it. `404` if that watcher does not exist |

If the daemon does not respond, the CLI tries against llama-swap using the `LOCAL_DELEGATE_API_KEY` from its shell; if that also fails, the status is "unknown", it does not write unless using `--now`, and it **does not ask for the key**.

For `llamaswap residency` to see the reload, llama-swap must run with `-watch-config`: if started by the daemon, set `LLAMASWAP_WATCH_CONFIG=1` in its launcher (as in the [Startup](#startup) example).

## The `Host` of each request

The token is not the only gate. Without looking at the `Host`, the port would be open **to any website you visit**: with *DNS rebinding*, a page makes its own name resolve to `127.0.0.1` and the browser treats it as if it were from the same origin as the panel. Thus it could read `/api/events`, `/api/status`, `/api/system`, and `/api/hooks`, and used `POST /api/hook/classify` to find out if any file exists and how much it weighs.

What that page cannot change is the `Host` header: it carries its own name, not `127.0.0.1`. Therefore, since 0.42.0, **the entire port** —the panel, `/api/*`, `/daemon/status`, and `/mcp`, as well as the `stdio` mode web— responds with **421** to a `Host` that is not:

- `127.0.0.1`, `localhost`, or `[::1]`, on any port;
- the `LOCAL_DELEGATE_WEB_HOST` itself, if it is a specific interface;
- one of `LOCAL_DELEGATE_WEB_ALLOWED_HOSTS` (comma-separated).

And it responds with **403** to a request with an `Origin` from another website (`http(s)://` from another host, or `null`): an external page could send a direct POST to `127.0.0.1` without rebinding, and its `Host` would be valid.

**If the port is behind a proxy**, add the name it arrives with. With `tailscale serve` it is the tailnet name, and this is what makes the link to the backend machine's panel (`panel_url`) work from the other:

```powershell
$env:LOCAL_DELEGATE_WEB_ALLOWED_HOSTS = 'own-pc.tailXXXX.ts.net'
```

The same list applies to `/mcp`, which previously had its own check (the SDK's) only for loopback: one variable opens both sites at once.

An **empty** `LOCAL_DELEGATE_WEB_HOST` (or containing only spaces) counts as not set and defaults to `127.0.0.1`: previously, an entry with `"${LOCAL_DELEGATE_WEB_HOST}"` that expanded to nothing left the port listening on all interfaces without this check.

With `LOCAL_DELEGATE_WEB_HOST=0.0.0.0` and an empty variable, nothing is checked —there is no way to know which IP the LAN will arrive through—; with names in the variable, the list is applied. `*` disables it entirely.

Beyond loopback and with no port token, the daemon **does not start**, with or without extensions: it says so (also in the daemon's error log) and exits with status 78 (configuration), without relieving another daemon and without the installed service starting it again; the web of the stdio mode does not open the port either, and `doctor` and `local_status` report it. There is no switch to turn this off: to publish on the local network, set `LOCAL_DELEGATE_WEB_TOKEN`. With a token, `doctor` warns when `LOCAL_DELEGATE_ALLOWED_DIRS` is empty, because whoever has the token reads through the tools any file that is not on the protected list. The development entry point (`python -m local_delegate.web.metrics`) only listens on loopback, and serving the panel application by hand with `uvicorn` is not supported: neither mounts the port gate.

This **is not access control**: a client that is not a browser can send any `Host` it wants. For that, there is the token, below.

## Port Authentication

Since 0.60.0 the port **always requires a token**, on loopback too: without it, any program on the machine could delegate with the backend credential that the daemon holds, and read the dashboard. There is nothing to do. When there is none, the daemon generates it at startup, keeps it in the [system store](#the-token-in-the-system-store) and never shows it. If it cannot keep it, it does not listen: it says so and exits with status 75, so that the service manager tries again later.

A token of your own goes in the **daemon's** environment, and wins over the one in the store:

```powershell
$env:LOCAL_DELEGATE_WEB_TOKEN = '<a long and random secret>'
```

The **entire** port requires it: the MCP endpoint, the dashboard, and `/api/*`. Also, the web interface that starts a `stdio` process when the daemon is not running and port 9393 is free: it serves the same dashboard on the same port and requires the same token. The mod, the CLI and `doctor` take it by themselves, and they do not know which process holds the port. It is accepted in three ways, because there are three classes of client:

| How it arrives | Who uses it |
| --- | --- |
| `Authorization: Bearer <token>` | MCP clients, `curl`, the CLI itself |
| `Authorization: Basic <base64(user:token)>` | the browser, the **first** time |
| `Cookie: ld_session=…` | the browser, from the second time onwards |

To open the panel in the browser, `local-delegate panel`: it comes in already signed in, without you seeing the token. It leaves in the data folder a page that only you can read and that sends the daemon a code by POST; the code works once and for one minute, and neither it nor the token appears in any URL. With `LOCAL_DELEGATE_WEB_SESSION_DAYS=0` there is no session to open, and it says so. A browser installed as a snap may not be allowed to read that folder: there, type the token by hand.

The token can also be typed. In the browser, the username does not matter —only the password is compared— and it is enough to paste the token where the key is requested: the 401 includes `WWW-Authenticate`, so the dialog box appears automatically.

### The browser session

Basic has a practical problem: the browser only remembers it as long as the window lives, and for exact reasons. In practice, the panel would ask for the token again upon reopening the browser, and again when entering via `localhost` instead of `127.0.0.1`. A long secret that must be pasted several times a day is a secret that eventually gets removed.

That is why, when you log in with Basic, the daemon returns a session cookie and from then on asks for nothing for **one year**, renewing it on every visit. There is no login screen, no state saved on the server, and no session file: the cookie carries its own expiration date signed with HMAC-SHA256 **using the token as the key**. From this, three properties emerge:

- it cannot be forged without knowing the token;
- it cannot be manually extended — the date is *inside* the signed content;
- **rotating the token invalidates all sessions** simply by virtue of rotating it.

The cookie is `HttpOnly` and `SameSite=Lax`, which serves as CSRF protection: an external page cannot get your browser to attach it to a `fetch` or a POST against the daemon's port. It does not carry `Secure` on purpose, because the daemon speaks plain HTTP even when TLS is provided by a proxy in front (`tailscale serve`), and with `Secure`, direct access via `http://<ip>` would break.

Only the browser receives it: an MCP client or the CLI sends a Bearer token in every call and has nowhere to store it.

`LOCAL_DELEGATE_WEB_SESSION_DAYS` changes the duration; `0` disables the session and leaves the door asking for credentials on every request.

Since 0.35.0, the cookie is named `ld_session` (previously `ld_sesion`) and is signed with the prefix `ld-session|v1`. Sessions opened with a previous version become invalid upon updating: the browser asks for the token again **once**, without any error, and from then on continues as usual.

### Keeping clients working

The token **is never written to a configuration file**. Each client takes it from the store:

```powershell
local-delegate install --mcp-mode http
```

- **Claude Code** runs `local-delegate token --header` when it connects (`headersHelper`).
- **Codex and opencode** have no header command: their entry starts `local-delegate desktop-bridge`, the same stdio bridge as Claude Desktop, which reads the token and talks to the daemon. Timeouts and `omit_tools_from` are kept.

**The entries you already had fix themselves.** At startup, the daemon looks in Claude Code, Codex and opencode for the `local-delegate` entry that points to it without a credential, and gives it one; what it changes is in its log (`daemon-errors.log`). It does not touch an entry with another address or one with a credential of its own (another variable, a written token, another program), nor an opencode file with comments: that one is reported. `local-delegate update` does the same and corrects the path if the executable moved. Open clients see it when they restart.

When **reinstalling**, no flag is needed: each client keeps the credential it had. `--web-token-env` moves all of them to the store, and `--no-web-token-env` removes the credential on purpose. If `local-delegate` runs from `uvx` or from a clone, its path does not last and it is not written in any entry: install it with `uv tool install`.

### The token in the system store

The token lives in the system credential store, without new dependencies and without ever being displayed:

| System | Store | Name |
| --- | --- | --- |
| Windows | Credential Manager (generic credential, encrypted with user's DPAPI, machine-only) | `local-delegate-web-token` |
| macOS | Keychain (`security`) | service `local-delegate-web-token`, account `$USER` |
| Linux | session keyring via `secret-tool` (libsecret) | attributes `service local-delegate-web-token` and `account $USER` |

On a Linux without `secret-tool`, or whose keyring does not answer, it goes in `~/.config/local-delegate/port-token`, a file only your user can read; when it exists it wins over the store for everyone. With `LOCAL_DELEGATE_CREDENTIAL_STORE=file` (containers and tests) it is the only place, inside the data folder, and neither the store nor the configuration of any client is touched.

If the store is there but does not answer (a locked Keychain), it is not written to: there may already be a token inside. On Linux one is made in the file, which wins. On Windows and macOS the daemon tries for a few seconds and, if nothing changes, it does not listen and says so.

What `install --web-token-env` does, in this order:

- if it is already in the store, it does not touch it;
- if it is in plaintext in `HKCU\Environment` (Windows), it copies it to the store, re-reads it, compares it, and **only then** deletes the variable; if something fails, the variable remains as it was and the output states so;
- if it is only in the process environment (an `export` in the shell profile), it copies it;
- if it is nowhere, it generates one (`secrets.token_urlsafe`, 43 characters) and saves it.

The daemon, the Claude Desktop bridge, the CLI, and `doctor` read it from the store when the variable is missing. The backend key (`local-delegate-remote`) is read the same way, from the Keychain, the Credential Manager, or `secret-tool`.

**On Windows, `local-delegate update` removes the plaintext variable.** It moves the entries that read it to the store and deletes it only when the store returns the same value and no client uses it, Claude Desktop included; if one still reads it, the variable stays and the output says which. `doctor` warns, under "daemon authentication", as long as the token remains in plaintext in the registry, and states if it is also already in the store.

If the store already has **another** token, neither is touched: it deletes the extra one in the Credential Manager (or with `secret-tool clear` / `security delete-generic-password`) and repeats.

**Going back to 0.59.0** works: it reads the same store and already had the bridge. Two things change: its Claude Code mod needs the variable on Windows and Linux, and it does not know the Linux file.

The CLI authenticates with its environment variable or, if missing, with the store. If it cannot find it, `local-delegate doctor` says so explicitly —"our daemon is listening on ... but this environment does not have its token"— instead of accusing the port of being busy with another process.

## Login and rollback

The daemon registers itself in each system's user service manager, using these **canonical names** —the same ones `local-delegate update` looks for to restart it:

| System | Mechanism | Name |
|---|---|---|
| Windows | *AtLogOn* Scheduled Task | `LocalDelegateDaemon` |
| macOS | LaunchAgent | `com.local-delegate.daemon` |
| Linux | `systemd --user` | `local-delegate.service` |

If the name does not match, `update` fails to find the service and falls back (terminating the process and relaunching `serve` decoupled), which works but leaves the automatic startup unused. The command must be executed in the **foreground** within the manager; it is not necessary for `local-delegate` to daemonize itself.

### The `service` command

There is no need to write the templates by hand: `local-delegate service install` registers the daemon upon login using the names from the table, `service status` tells whether it is registered (exit code 0 or 1) and whether the daemon answers, and `service uninstall` removes it. On Windows, it creates the task using the environment's `pythonw.exe`, direct and without a window, with `InteractiveToken` (never S4U or "run whether user is logged on or not"): the port token and backend key are read from the Credential Manager, and that only works with the user's session open. On macOS, it writes the LaunchAgent, and on Linux, the `systemd --user` unit. It is idempotent: repeating `install` replaces what was registered, and `local-delegate update` finds it using the same names. The following sections explain what the command does internally, for those who prefer to register it manually.

`service stop` really stops the daemon, service and process, and checks that its port went quiet;
`service start` starts it through the same mechanism (or detached when there is no service) and waits
until it answers. Stopping the service by hand is not enough: on Windows `schtasks /End` can leave the
process alive. `service stop` only terminates the process the daemon itself confirmed on `/api/daemon` and that is
also the one listening on the port (on Linux that check needs `lsof` or `ss`; without it, it warns and
terminates nothing),
and exits with 0 when it ended up stopped (also if it already was) or with 1 when it is still up or
another process holds the port. `service start` exits with 0 when the daemon answers. Neither touches
the inference backend. On macOS, `stop` unloads the LaunchAgent and `start` (or `update`) loads it
again. `service uninstall` first stops the daemon the way `stop` does and then removes
the registration; it also stops a daemon that was answering with no service registered. If the daemon
still answers after that, it removes nothing and exits with 1, so you can close it and run it again.

### Updating the package

If you installed with `uv tool`, stop the daemon before reinstalling. On Windows, with the daemon
running the reinstall fails with “Access is denied” and can leave the tool half removed.

```bash
local-delegate service stop
uv tool upgrade local-delegate-mcp
local-delegate update
```

If you installed with a pinned version or with extras, replace the second line with the matching
`uv tool install` (see [Troubleshooting](Troubleshooting.en.md)). `update` restores hooks, skill and
blocks that were left out of date, and brings the daemon back up if any client uses it; if none does,
start it with `local-delegate service start`.

### Windows without a visible window

A task marked as `Hidden` remains hidden in the Task Scheduler, but a console executable can still display a window. There are two cases depending on whether or not you need to decrypt a secret.

**Simple case (without authenticated backend).** Use the `pythonw.exe` from the environment where `local-delegate` is installed. Since it belongs to the GUI subsystem, it never creates a console:

```powershell
$pythonw = 'C:\path\to\env\Scripts\pythonw.exe'
$action = New-ScheduledTaskAction `
  -Execute $pythonw `
  -Argument '-m local_delegate serve --log-level warning' `
  -WorkingDirectory 'C:\path\to\workspace'
$trigger = New-ScheduledTaskTrigger -AtLogOn -User $env:USERNAME
$settings = New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew
Register-ScheduledTask -TaskName 'LocalDelegateDaemon' -Action $action `
  -Trigger $trigger -Settings $settings -Description 'Shared local MCP daemon' -Force
```

**Case with DPAPI secret.** If the backend is authenticated, the action can no longer be a direct `pythonw`: a PowerShell launcher is required to import the `SecureString` before starting the daemon (see [Remote-backend](Remote-backend.en.md)). This launcher **reintroduces the window**, and `-WindowStyle Hidden` does not prevent it:

- `powershell.exe` belongs to the console subsystem, so Windows creates a console for it when launched in a task with `LogonType = InteractiveToken`.
- In Windows 11, the default terminal ("Whatever Windows decides", `DelegationConsole` / `DelegationTerminal` to null GUID in `HKCU:\Console\%%Startup`) is Windows Terminal, which **ignores the `SW_HIDE` request** when receiving the console handoff. The window appears anyway, titled with the raw path of the `.exe`.
- `Settings.Hidden` does not intervene: it only hides the task in the Task Scheduler list.

The solution is to wrap the launcher in `conhost --headless`, which creates a pseudoconsole without a window:

```powershell
$ps1exe  = "$env:SystemRoot\System32\WindowsPowerShell\v1.0\powershell.exe"
$conhost = "$env:SystemRoot\System32\conhost.exe"
$arg = '--headless ' + $ps1exe +
       ' -NoProfile -NonInteractive -ExecutionPolicy Bypass -File "C:\path\to\launcher.ps1"'
$action = New-ScheduledTaskAction -Execute $conhost -Argument $arg `
  -WorkingDirectory 'C:\path\to\workspace'
Set-ScheduledTask -TaskName 'LocalDelegateDaemon' -Action $action
```

Keep `LogonType = InteractiveToken`. The alternative of setting the task to "run whether user is logged on or not" also eliminates the window —it runs in session 0—, but it only works if the account password is saved: the S4U variant does not unlock the user's DPAPI master key, and the launcher's `Import-Clixml` fails.

If the launcher performs `WaitForExit()` on the daemon, the window was not a flicker but persistent. If closed manually, the daemon survives as an orphan, but the task records `LastTaskResult = 0xC000013A` (`STATUS_CONTROL_C_EXIT`); this is the signature of this problem.

The task is **Windows-level at the user level**. It does not belong to Codex or Claude Code: it starts once upon entering Windows and serves all clients via the same URL. `IgnoreNew` and the daemon's internal lock are two defenses against duplicate instances.

### macOS: LaunchAgent

The label **must** be `com.local-delegate.daemon`. Save this in
`~/Library/LaunchAgents/com.local-delegate.daemon.plist`, replacing the two paths:

```xml
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN"
  "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key>
  <string>com.local-delegate.daemon</string>
  <key>ProgramArguments</key>
  <array>
    <string>/path/to/env/bin/python3</string>
    <string>-m</string>
    <string>local_delegate</string>
    <string>serve</string>
    <string>--log-level</string>
    <string>warning</string>
  </array>
  <key>RunAtLoad</key>
  <true/>
  <key>EnvironmentVariables</key>
  <dict>
    <key>LOCAL_DELEGATE_SUPERVISOR</key>
    <string>launchd</string>
  </dict>
  <key>KeepAlive</key>
  <dict>
    <key>SuccessfulExit</key>
    <false/>
  </dict>
  <key>StandardOutPath</key>
  <string>/tmp/local-delegate.log</string>
  <key>StandardErrorPath</key>
  <string>/tmp/local-delegate.err</string>
</dict>
</plist>
```

It is loaded and checked like this:

```bash
launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/com.local-delegate.daemon.plist
launchctl print gui/$(id -u)/com.local-delegate.daemon   # what `update` queries
```

To restart it manually, use the same command as `update`:

```bash
launchctl kickstart -k gui/$(id -u)/com.local-delegate.daemon
```

`KeepAlive` with `SuccessfulExit` set to false makes launchd replace it if it dies of a failure,
and not if it ends well. launchd cannot spare one exit status, so `LOCAL_DELEGATE_SUPERVISOR`
tells the daemon who runs it: if it refuses its configuration (beyond loopback without a port
token) it leaves the reason in its log and ends well, and launchd does not
start it again without end. It is what `local-delegate service install` writes. For the same
reason, if another daemon already answers at start (one started by hand or by `update`), under
launchd it does not end well but asks to be tried again (status 75), so that the service takes
over once that other one is gone.

If the backend is authenticated, the key cannot
be in the plist. **Save it in the Keychain** and the daemon will read it itself when the variable is not
in its environment (which, when launched by launchd, contains nothing from your `~/.zshrc`). The same applies to the
port token:

```bash
security add-generic-password -U -a "$USER" -s local-delegate-remote -w      # backend key
security add-generic-password -U -a "$USER" -s local-delegate-web-token -w   # port token
```

With `-w` at the end, `security` asks for the value via keyboard: it is not left in the shell history. `-U`
replaces it if it already existed. The order is always the same: first the environment variable and, if
missing, the Keychain, with a 3s timeout (a locked Keychain can leave `security` waiting for a
dialog) and a single query per process: if you change the value, restart the daemon with
`launchctl kickstart -k`. Details and diagnostics in [Remote backend](Remote-backend.en.md#credentials-in-the-keychain-claude-code-and-claude-desktop).

### Linux: `systemd --user`

The unit **must** be named `local-delegate.service`. In
`~/.config/systemd/user/local-delegate.service`:

```ini
[Unit]
Description=Shared local MCP daemon (local-delegate)
After=network.target

[Service]
Type=simple
ExecStart=/path/to/env/bin/python3 -m local_delegate serve --log-level warning
Restart=on-failure
RestartSec=5
RestartPreventExitStatus=78

[Install]
WantedBy=default.target
```

```bash
systemctl --user daemon-reload
systemctl --user enable --now local-delegate.service
systemctl --user cat local-delegate.service    # what `update` queries
systemctl --user restart local-delegate.service
```

`RestartPreventExitStatus=78` leaves stopped a daemon that refuses its configuration (beyond
loopback without a port token): it would refuse again on every start. A
daemon that dies of anything else is still replaced.

If the daemon needs to survive logout, enable *lingering* for your user with
`loginctl enable-linger $USER`; otherwise systemd closes user services upon logout.

### What "DAEMON MCP" means in the dashboard

The "Backend Processes" table shows the daemon, `llama-swap`, and the detected `llama-server` processes. The `DAEMON MCP` badge marks the shared server process; there should be only one row with that badge. It does not count Codex/Claude sessions or HTTP connections. A new session should not create another row: it only opens another connection to the same daemon.

With the backend on another machine, the card carries a **Backend** row with the host as a link to that machine's panel (same host, daemon web port; requests the token from that machine), and the process table is hidden if there are none here. Where RAM and VRAM are not measured (currently, macOS), the **RAM / VRAM** row says "—", and without a process list, the **Processes** row does as well. The explanation is in the ⓘ button of the card, not in the card itself.

Rollback: stop the service/task and restore the `command`/`args` block of `stdio` on each client:

```json
{"command":"uvx","args":["local-delegate-mcp"]}
```

The `stdio` mode continues to be supported; it does not depend on the HTTP daemon.
