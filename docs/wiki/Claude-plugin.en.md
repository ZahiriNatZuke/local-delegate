**English** · [Español](Claude-plugin.md)

# Delivery via Claude Code plugin

From the SDD `claude-plugin-and-mods`, `local-delegate install` delivers Claude Code **hooks** as a **plugin** (`local-delegate@local-delegate`) instead of writing them to `~/.claude/settings.json`. The rest of the integration (MCP input, skill, memory block, subagents) follows the [Integration installation](Integration-install.en.md) account: the MCP does **not** go inside the plugin.

## What it installs

| Piece | Where | Notes |
|---|---|---|
| Marketplace `local-delegate` | the one traveling in the package (`resources/claude-plugin/`) | `claude plugin marketplace add <folder>` |
| Plugin `local-delegate@local-delegate` | Claude Code plugin cache, `user` scope | `claude plugin install … --scope user --config ld_bin=<interpreter> --config language=<es\|en> --json` |
| Hooks | plugin's `hooks/hooks.json` | each hook runs `<ld_bin> -I -m local_delegate.hook <name>`, with `ld_bin` being the interpreter from the `uv tool` environment |
| Read hook switch | `read-hook.json` in the data directory | `{"active": true\|false, "since": …}`: the *active* layer |
| Installation state | `install-state.json` in the data directory | which pieces `install` placed; `uninstall` only removes what is listed there |

When migrating from settings-based delivery (0.39 or earlier), `install` first checks that the plugin was installed and enabled, and only then removes our hooks from `settings.json` and deletes `~/.claude/hooks/local-delegate/`. It leaves a copy of `settings.json` (`settings.json.local-delegate-plugin.bak`). If the read hook was registered, the switch remains on. Other hooks in `settings.json` are not touched.

## When the plugin is chosen

`--claude-delivery plugin|settings` decides it manually. Without the option, `install` chooses the plugin when all of this is met:

- `claude` is in the `PATH` and its version is **2.1.292** or later;
- it is not inside WSL;
- `local-delegate` runs from a **`uv tool`** installation (with `uvx` or an editable environment, there is no stable interpreter to give the plugin as `ld_bin`);
- with a simulated `--home`, the system is one where it is verified that `claude plugin` respects `CLAUDE_CONFIG_DIR` (Windows, Linux, and macOS).

If any fail, `install` uses settings-based delivery and **notifies the reason**. With `--claude-delivery settings`, it does not notify: it is what was requested, and it is noted so that `update` does not undo it (see [How to undo it](#how-to-undo-it)).

```bash
local-delegate install --dry-run                     # shows the chosen path and the `claude plugin …` commands
local-delegate install                               # plugin if conditions are met
local-delegate install --claude-delivery settings    # reverts to settings.json (uninstalls the plugin)
```

Reverting to settings requires `claude` in the `PATH` to uninstall the plugin. If it is not there, it does not revert: hooks would end up duplicated. For the same reason, if the plugin is installed and now cannot be used (old or absent CLI), `install` leaves it as is and does not register hooks in settings.

## The read hook

- `--enable-read-hook` turns on the active layer (writes `{"active": true}`).
- `--disable-read-hook` turns it off (`{"active": false}`). With `uninstall`, it is the only way to turn it off. The two options are mutually exclusive.
- Hot shutdown remains creating `~/.claude/local-delegate-block-off`: it only affects the *blocking* layer, not the active one.

### How the reading mod asks the classifier

The classifier lives only in Python (`read_classifier.py`). For every call that may lead to a decision, the mod first asks **the daemon** via `POST /api/hook/classify` (and once per session via `POST /api/hook/classify-config`), using the panel token and only from `127.0.0.1`. The response is the same, byte for byte, as that of `hook classify` and `hook classify --config`: both come from the same function. Since the daemon does not have the Claude Code environment, the mod sends the variables that the classifier reads in the request (`LD_HOOK_READ_ENABLED`, `LD_HOOK_READ_BLOCK`, `LD_HOOK_READ_SWITCH_FILE`, `LD_HOOK_READ_SUGGEST_KB`, `LOCAL_DELEGATE_LOG_DIR`, `LOCALAPPDATA`, `XDG_DATA_HOME`, `USERPROFILE`, and `HOME`), and the daemon uses those instead of its own. If there is no token, if the daemon does not respond within 300 ms, if it answers with 401, if it does not have the route (another version), or if the response is invalid, the mod launches the usual process (`python -I -m local_delegate.hook classify`) and stops asking the daemon for 5 minutes.

Since 0.44.1, the `hook classify` response also includes `describable`: `true` when the reading is a `Read` of an image that accepts `local_describe_image` (`.png`, `.jpg`, `.jpeg`, `.gif`, `.webp`). With this, the mod recommends that tool using `path` instead of a range-based read; all other images and `.pdf`/`.ipynb` files pass silently.

Decisions (`record-read`) have worked the same way since 0.41.1: first `POST /api/hook/record-read`, which writes the same line as `hook record-read` using the environment sent by the mod (the variables mentioned above plus `LD_HOOK_TELEMETRY_LOG` and `LD_HOOK_ENABLED`), and if the daemon does not accept it, the process is launched. The daemon only writes to **its** telemetry: the destination sent by the mod must be the same file as `LD_HOOK_TELEMETRY_LOG` in the daemon's environment (the launcher). If it is different, or if the daemon does not have it, it responds with 403 without writing anything and launches the process. All three `/api/hook/*` routes require `Content-Type: application/json` and reject any request with an `Origin`, whether there is a token or not: a website open on the same machine also arrives from `127.0.0.1` (security review from 2026-10-23, since 0.42.0; previously any absolute `.jsonl` was valid). In 0.41.0, it only went through the process, and decisions made in the dialogue (`summarized`, `read_whole`, `dismissed`) never reached the telemetry. If neither path accepts it, the mod leaves a trace (one line in the debug log and another in `hook-failures.jsonl`, without route or content) and tries again at the start of the next tool call.

Each decision carries an `id` that the mod sets only once and sends through all paths (daemon, process, and retry); `record-read` checks the telemetry queue (the last 64 KB) and does not write an `id` that already exists. If the daemon does not respond within its limit (1 s), the line is not considered lost, nor is the process launched immediately: it waits for the next call, which retries it with the same `id`, and only if that attempt also fails is a trace left. This way, a line that the daemon wrote late does not appear twice (live test from 2026-10-23).

A decision line also carries `project` and `project_kind`, the project with the session hash and its type (see [By project](Savings-and-metrics.en.md#by-project)). The mod does not send them: `record-read` resolves them using the `session_id` it already carries, searching for the single transcript `<project_root>/*/<id>.jsonl` from the writing process (the daemon or the backup one), never the root nor the `LOG_DIR` of the environment sent by the mod. An ID that is not in UUID format, a session that is not found or is in two directories, or a search that exceeds 50 ms leaves the line without the two fields, without error. The mod does not change, and neither does the `hook classify` response.

Since 0.50.0 (#605), every telemetry line (from hooks, daemon threads, or the CLI) is added under a file lock (`msvcrt.locking` on Windows, `flock` on macOS and Linux) and a single write; the same applies to the hook failure log and the locking notes. Previously, with several processes running at once on Windows, between 10% and 16% of the lines were lost. The lock waits for at most one second, a decision that arrives via two paths simultaneously is written only once, and the dashboard and adoption measurement skip a broken line fragment instead of failing.

### Reading a file literally that arrived summarized

What the mod counts is **how much of the file has been read in the session**, not the size of each
chunk: literal ranges (`Read` with `offset`/`limit`, `sed -n`, `head`…) are summed, and the one
that would reach 80% of the file's lines counts as a full read and is also summarized. The
summary states this with numbers: up to how many lines can be read literally ("up to 79 of its
100 lines") and, if it was a range that was summarized, how many have been read and how many
remain. To edit, only **one** literal reading of the file is needed: it releases the write lock, so
it is practical to read only the chunk that is going to be changed.

Since 0.44.2 (#472), there are three exceptions where a range always passes literally:

- **In a subagent**, a reading by range is never summarized nor added to the 80% count, which
  belongs to the main thread. It releases the write lock like any literal reading, and the
  main thread can continue reading a file by ranges that the subagent read in its entirety.
- **In a short file** (200 lines or fewer and less than 32 KB), also in the main thread.
- **With a range that starts after the last line** of the file, which brings nothing to summarize.

When a range is indeed summarized, the notice says which lines did not arrive literally and how
many can still be requested in shorter chunks, or that there is no margin left in this session.

**Reused summary (since 0.50.0, #608).** As long as Claude Code remains open, a new full
reading of a file whose text has not changed receives the summary that was already made, also
from a subagent, without new delegation: hook telemetry notes it as `summary_reused`, and it
leaves no entry in the usage log nor a lock note, so the panel and adoption measurement do
not count it as new savings. If the text changes, even if it is the same size, it is summarized again.

**Backgrounded call and real-time lines (since 0.51.0, #631).** If `local_summarize`
takes more than 2 min, Claude Code backgrounds it and replies with its own notice ("MCP tool …
is still running after 120s…") without an error mark. The mod treats it as a failed summary:
the reading passes literally and telemetry notes it as `summary_failed`. And the total number
of lines in the summary header and the 80% count is read from the file at the moment, not from
the first reading of the session: a file that has grown no longer appears with its old size.

**Compound commands (since 0.50.0, #595).** A multi-line command or one with `$(…)`, backticks
or `(…)` no longer passes without inspection just because it starts with `cd`, `ls` or `echo`:
it is classified like the others.

### The reading hook and the reading mod

The `read_mod_enabled` option of the plugin is **on by default** since 0.41: no saved value counts as on, and only `false` turns it off (from the plugin configuration menu in Claude Code). Whoever saved it as `false` with 0.40.0 keeps it off: it is turned on in that same menu. Open sessions continue with the mod they loaded when starting: after updating or changing the option, open a new session. With it enabled, the reading mod and the reading hooks (`Read` and `Bash|PowerShell`) do not both act on the same reading. `hooks.json` does not change: the hooks remain declared and **step aside** only when the mod is going to do exactly what they would have done, i.e., when the four conditions are met simultaneously:

1. the `read_mod_enabled` option is on (it reaches the hook as
   `CLAUDE_PLUGIN_OPTION_READ_MOD_ENABLED`; without a saved value the variable does not arrive, and in a plugin
   hook it counts as on);
2. the heartbeat of **the same session** (`heartbeats/<session>.json` in the plugin's data folder)
   says `read_mod_active` and that `process.run` responded, and it is less than 24 h old. The mod writes it
   when starting the session, so it is valid from the first reading;
3. the *blocking* layer is on (in "log only" the mod does not act and the hook logs);
4. the path is classifiable: a reading of a file on disk with known scope, by `Read`,
   `Bash` or `PowerShell`. Tools from other MCPs or a `git show HEAD:x` are still handled by the hook.

Upon stepping aside, the hook leaves a line in `blocks.jsonl` with `step_aside: "read_mod_active"`,
`reason: "step_aside"`, the path, the scope, and the file fingerprint; the mod's decision goes in its
own line (`source: "mod"`). If any of the four conditions are missing, the hook acts as
in 0.40: if the mod is turned off or fails, the hook returns. Reading hooks that remain in
`settings.json` do not see the plugin option and do not step aside; `doctor` warns about it in "coordinated reading mod and reading hooks" (`mod.read_overlap`), just as it warns if the option is on with the active blocking layer off (in which case neither acts).

**Session without the MCP (since 0.50.0, #595).** If the transcript says that the `local_*` tools are not
in the session, the `Read` and shell hooks let the reading pass without suggesting or requiring
any and note it as `mcp_absent`; when in doubt, they warn as before.

**Subagent with a closed list (#664).** A subagent whose definition (a `.claude/agents/*.md` whose `name:` is
its `agent_type`, from the project or the user; without `name:`, the filename) brings a `tools:`
without a wildcard and without any `mcp__local-delegate__*` tool cannot load the `local_*`: it does not have
`ToolSearch`. With it, the `Read` and shell hooks also do not suggest or block (`mcp_absent`), and
`SubagentStart` does not remind it to load them. A `tools:` that names them, `*`, an agent without `tools:`
(inherits from the session), a plugin one, or an integrated one continue as before, and a `tool_use` of a
`local_*` (or a `deferred_tools_delta` that adds them) in the subagent's own transcript wins over the definition; whatever the YAML parser does not read entirely counts as doubt. The transcript alone is not enough:
a closed-list agent has no `deferred_tools_delta`, whether it names the `local_*` or not. The mod
does not change: in a subagent, range reading already passes literally.

**Nudge for a subagent (REQ-099).** A `PreToolUse` hook on `Agent` adds to the subagent's `prompt` a
concrete step to load and use the `local_*` tools, except for closed-list agents without them (they cannot
load them) and for prompts that already name them. It needs the installed Claude Code version to support
`updatedInput`; if not, it changes nothing. It is turned off with `LD_HOOK_SUBAGENT_NUDGE=0` (see
[Configuration](Configuration.en.md)).

**Verification.** Before turning it on by default, it was tested live with `claude -p` on Windows: the positive control (without the mod, `Write` passes), the negative (with the mod, after a summary, `Write` is rejected and the file does not change), the save after `--resume`, that the hook steps aside and the heartbeat.
**Pending verification in interactive session**: that the "summarize with local model / read entire" buttons appear and that the summary arrives as a result, that `Edit` is rejected after the summary and accepted after a `Read` with `offset`/`limit`, and that the save remains active after `--resume` in a terminal session.

## Pinned tools (`pinned_tools`)

The tools of an MCP server wait behind ToolSearch until the model asks for them. The mod can keep in
the prompt the local-delegate ones you list in the `pinned_tools` option, with short names
(`local_summarize`) or full ones; each takes about 500 tokens. **It ships empty**: in the
[control measurement](Savings-and-metrics.en.md#control-measurement-of-a-clean-install) the model
delegated the same with the four it used to pin and with none.

- To pin them: the plugin's configuration menu (`/plugin configure local-delegate@local-delegate`) or
  `pluginConfigs."local-delegate@local-delegate".options.pinned_tools` in `settings.json`, for
  example `["local_summarize", "local_extract", "local_lint_summary", "local_commit_msg"]` (the ones
  it pinned up to 0.58.2).
- When updating from 0.58.2 or earlier: `install` and `update` do not write this option. If it was
  never saved, it becomes empty; a saved list is kept as it is.

## Claude Desktop (`install --desktop`, Windows and macOS)

Claude Desktop chat does not pass its environment to MCPs nor expands `${VAR}`, so the token cannot be provided in the config. `install --desktop` writes a `local-delegate` entry to
`%APPDATA%\Claude\claude_desktop_config.json` (on macOS,
`~/Library/Application Support/Claude/claude_desktop_config.json`) that launches the bridge:

```json
{"command": "C:\\…\\local-delegate.exe", "args": ["desktop-bridge"]}
```

`local-delegate desktop-bridge` is an stdio MCP that forwards to the daemon's `/mcp` (the URL comes from
`daemon.json`; `--url` changes it for testing) and **reads the token itself**:
on Windows, `LOCAL_DELEGATE_WEB_TOKEN` from the system store or `HKCU\Environment` and, if not found there, from the environment; on macOS, from the environment and, if not found there, from the Keychain. The entry does not include
`env` or a token.

- Only the `local-delegate` key is modified; before writing, a rotated copy of the file is saved
  in the same folder (up to three).
- If a `local-delegate` entry already existed that was not placed by `install` (for example, one written by hand),
  `--desktop` replaces it and notifies where the copy was saved. If that entry contained a written token,
  it deletes the copy.
- On Linux, where Claude Desktop does not exist, `--desktop` refuses with an error and writes nothing.
- Restart Claude Desktop for the entry to load.
- If Desktop closes the bridge (closes its stdin) during an ongoing delegation, the bridge does not
  wait for it: after a half-second margin, it sends `notifications/cancelled` for every request that remains
  open, cuts its connections, closes the session with `DELETE`, and exits in 3 s at most. The daemon
  cancels the delegation (stops waiting for its turn, cuts the ongoing transmission so the backend stops
  generating, sends no more chunks, releases the slot, and removes it from `inflight.json`) and records it in the usage log with `ok: false`,
  `error: "cancelled"`, and `cancel_reason`. The same happens with any client that sends
  `notifications/cancelled` (Claude Code's Esc), closes the session, or cuts the connection.

## How to check it

```bash
claude plugin list --json        # "local-delegate@local-delegate" appears, enabled
local-delegate doctor            # scaffolding status
```

With the plugin, `~/.claude/settings.json` must not have `local-delegate` hooks, nor should
`~/.claude/hooks/local-delegate/` exist. The plugin hooks are always declared and, measured on
Windows, add +80 ms median to a `Bash` call with the reading layer off and +125 ms with it on. In Desktop, the tool appears in the chat after restarting it.

The CI exercises the complete sequence against the real CLI on all three systems, in a simulated HOME:
`uv run python scripts/check_plugin_install.py <claude binary>` (migration from settings with the
locking enabled, idempotency, return to settings, `uninstall`, and the `prompt` command read from the
installed `hooks.json`).

## How to undo it

```bash
local-delegate install --claude-delivery settings   # only revert to hooks in settings.json
local-delegate uninstall                            # remove everything
```

`uninstall` reads `install-state.json` and removes **only what is listed in it**: the plugin and its marketplace, the Desktop entry, and what `--agents` added to the sub-agents. A piece that was already there before `install` remains. If `install --desktop` had replaced someone else's entry, `uninstall` **does not restore it** (it might have contained the token): it removes ours and states in which copy the previous one resides. Finally, it deletes the read hook switch and the state.

Reverting an already migrated installation is `install --claude-delivery settings`, and `update` **respects it**: `install` with that flag writes in `install-state.json` that the user chose the path (`"claude_delivery_explicit": true`), and with that mark `update` repairs the hooks in `settings.json` instead of migrating to the plugin. To go back to the plugin, use `install` without the flag or with `--claude-delivery plugin`: both remove the mark. An old installation without the mark (or without state) will indeed be migrated to the plugin in the next `update`.

## Downgrading to 0.39

Version 0.39 does not know about the plugin: it neither installs nor removes it. Therefore, **before downgrading, run `uninstall` with 0.40**, and then install 0.39 and its `install` as usual:

```bash
local-delegate uninstall                                   # with 0.40: removes plugin and marketplace
uv tool install --force "local-delegate-mcp[llamaswap]==0.39.0"
local-delegate install                                     # 0.39 reverts to hooks in settings.json
```

If you downgrade without `uninstall`, the plugin remains and its `ld_bin` continues to point to the `uv tool` interpreter, which now has 0.39. Each hook starts that interpreter with `-I -m local_delegate.hook`, which does not exist in 0.39: it loads the package (measured: **0.7–1.2 s**, because it loads the server) and exits with code 1, a **non-blocking** error, on every call. It doesn't block anything, but it slows down every prompt and every tool, and if you also run the 0.39 `install`, you will have the hooks twice. To fix it later, remove the plugin manually:

```bash
claude plugin uninstall local-delegate@local-delegate --scope user
claude plugin marketplace remove local-delegate
```
