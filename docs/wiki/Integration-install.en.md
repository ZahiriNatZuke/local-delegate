**English** · [Español](Integration-install.md)

# Installation of the integration (`install` / `uninstall`)

Installing the MCP was never just about registering the server: the tools are truly used when the
client also has the **hooks**, the **skill**, and the **in-memory rule**. `local-delegate
install` puts all four pieces in place at once, in an idempotent and reversible manner.

```bash
uv tool install local-delegate-mcp   # puts `local-delegate` in the PATH (recommended)
local-delegate install --dry-run     # shows every change, without writing
local-delegate install               # applies
local-delegate uninstall             # reverts only what it installed
```

> **About `uvx`.** `uvx local-delegate-mcp install` works and leaves the scaffolding identical, but
> **it does not install the command**: `uvx` mounts an ephemeral environment for that execution and deletes it upon
> finishing. The result is baffling —everything remains configured and `local-delegate doctor` responds
> "command not found"—so since 0.15.0, `install` warns about this upon finishing and `doctor`
> reports it as `[MISSING]` along with the command to fix it.

## `setup`: the guided way

`local-delegate setup`, with no options and on a terminal, detects what there is and asks four things at most:

1. which clients to set up (Claude Code, Codex, opencode and the chat of Claude Desktop);
2. where the models run: the backend you already have, downloading to this PC what suits your graphics card (several gigabytes), a provider, or the address of another machine of yours;
3. whether to start the service when you log in, when it is not there yet;
4. the summary of everything it is going to do, and yes or no.

With another machine or a provider the service is not asked about, and the fourth is the key.

Until that last yes it writes nothing. Then it applies the steps and ends with the warnings of `doctor`. Without a terminal it does what it always did: it shows what it detected and ends. `install` and the other options of `setup` stay the same.

For another program, `setup --engine <verb>` does the same in JSON, with one object per line in the output:

| Verb | Input | Output |
|---|---|---|
| `detect` | nothing | what there is on the machine and some proposed choices (`suggested`) |
| `plan` | the choices | the exact steps, with what is written, and a fingerprint of what they start from |
| `apply` | the plan, as it is | one notice per step (`started`, `done`, `failed`, `skipped`) and `finished` |
| `verify` | nothing | the diagnosis of `doctor` |

`apply` refuses, with status 3 and without writing anything, if something changed since the plan was made. The key of a provider is never in that data: the **name** of the variable that holds it is given (`key_env`).

## What it installs

| Component | Destination | Notes |
|---|---|---|
| MCP Input | Claude Code (`claude mcp add-json --scope user`, or `~/.claude.json` if the CLI is not present), `~/.codex/config.toml` and opencode (`opencode mcp add`, or `~/.config/opencode/opencode.json[c]` if the CLI is not present) | `stdio` with `uvx` by default; `--mcp-mode http` points to the shared daemon |
| Hooks | `~/.claude/hooks/local-delegate/` + registration in `~/.claude/settings.json` | `UserPromptSubmit`, `SubagentStart` (reminder to load `local_*` tools in each subagent, except in one whose closed `tools:` list does not include them, #664) and `record_call.py` (`PreToolUse` on `mcp__local-delegate__.*`) always; read hooks (`PreToolUse`/`Read` and `PreToolUse`/`Bash\|PowerShell`) only with `--enable-read-hook`, which leaves them active. `record_call.py` (formerly `anotar_llamada.py`) does not warn or block: it notes which agent requested each delegation, with what effort, and in which transcript, so that the usage log saves its model (see [Savings & metrics](Savings-and-metrics.en.md#api-price-equivalent-cost)) |
| Codex Hooks | `~/.codex/hooks.json`, alongside any hooks you already have | two advisory hooks: `UserPromptSubmit` (the same mechanical task warning as in Claude Code) and `SubagentStart` (how to use `local_*` with `path` in each subagent); `codex-tool-guard` (`PreToolUse` on Bash, `apply_patch` and MCP reads), which summarizes large prose reads and prevents writing over only summarized reads; and `codex-mcp-call` (`PreToolUse` on `local-delegate` tools), which only notes who requested each delegation. With Codex installed (or `--clients codex`) and an installation via `uv tool`; Codex does not execute them until you approve them in `/hooks` (see [Codex Hooks](#codex-hooks)) |
| Skill | `~/.claude/skills/local-delegation/SKILL.md` and `~/.config/opencode/skill/local-delegation/SKILL.md` | golden rule + tool catalog |
| Memory | block between markers in `~/.claude/CLAUDE.md`, `~/.codex/AGENTS.md` and `~/.config/opencode/AGENTS.md` | short summary of the rule, always loaded |
| Language | `language.json` in the data directory | the language of the session in which `install` (or `update`) runs, for the daemon and the hooks, which do not see your shell. The skill, the block, and the subagents' catalog are written in that language. See [Language](Language.en.md) |
| Shell Autocompletion (opt-in) | completion file and `installed.json` in `<data>/completion/`, plus a block between markers in the PowerShell, zsh, or bash profile | only with `--shell-completion`; see [Shell Autocompletion](#shell-autocompletion) |

## Who it configures

By default (`--clients auto`), **only the installed clients**: it checks if `~/.claude`, `~/.codex`, and the opencode configuration directory exist. On a machine with a single client, the other directory is no longer created, which is what happened with the old default `--target all`.

```bash
local-delegate install                      # those that are installed
local-delegate install --clients codex      # that one, whether it exists or not (explicit order)
local-delegate install --clients opencode   # likewise
local-delegate install --target all         # all three, as before
```

> **Where the opencode configuration is.** In `~/.config/opencode/`, **not** in `~/.opencode/`,
> and `XDG_CONFIG_HOME` wins over HOME if it is set — measured against opencode 1.18.11 with
> `opencode debug paths`. The package derives that path in a single place
> (`install.opencode_dir`), so `install` and `doctor` always look at the same file.
> With `--home` the variable is ignored, so that the simulated tree remains a sandbox.

If none are found, nothing is written, it states what was searched for, and the command finishes successfully (exit 0).

## Warranties

- **Idempotent.** Markdown/TOML blocks are placed between `local-delegate:begin/end` markers and are replaced, never duplicated; hooks are deregistered before being re-registered.
- **Does not overwrite anything else.** Third-party hooks, the rest of `settings.json`, the rest of your `CLAUDE.md`, and other `config.toml` entries are kept intact.
- **Asks before replacing your Codex MCP entry.** If there is a `[mcp_servers.local-delegate]` section in `~/.codex/config.toml` that you wrote yourself (without markers), `install` asks for confirmation. Without a terminal to ask—CI, redirected output—it keeps it and proceeds with the rest; `--force-mcp-codex` replaces it without asking. Upon **uninstalling**, it is removed without asking: removing it there is exactly what you requested.
- **`--home` is truly a sandbox.** With a simulated HOME, the `claude` binary is not invoked, because `claude mcp add-json --scope user` always writes to your real `~/.claude.json`, regardless of what `--home` ignores.
- **Backups.** Every shared file that is edited leaves a `.bak` beside it, **only once**: the first time local-delegate touches it. Afterwards, it is not overwritten (nor is a `.bak` that was already yours), so save the state from before the integration. If the result is identical to the file, it is not rewritten and no `.bak` is created.
- **Atomic writes (since 0.44.0).** `~/.claude.json`, `~/.claude/settings.json`, and the rest are written to a temporary file in the same folder and replaced all at once, preserving BOM, line endings, and permissions: a mid-way cut does not leave the file truncated. It is re-read just before replacing: if Claude Code saved it in the meantime, the change is reapplied to the new version; if it changes again, or remains locked on Windows, the action fails with a clear message without touching it.
- **UTF-8 only (since 0.44.0).** A `CLAUDE.md`, `AGENTS.md`, Codex `config.toml`, or `~/.claude.json` that is not in UTF-8 (cp1252, UTF-16) or cannot be opened is not rewritten: the action fails, stating which file it is, and leaves it intact. Save it in UTF-8 and try again. UTF-8 with BOM is acceptable. `update` changes the version pin only in the local-delegate entry.
- **No secrets.** `--api-key-env` forwards `LOCAL_DELEGATE_API_KEY` from the environment (`${LOCAL_DELEGATE_API_KEY}` in Claude Code, `env_vars` in Codex, `{env:LOCAL_DELEGATE_API_KEY}` in opencode — each has its own syntax and the other's **does not** expand): the key is never written.
- **With opencode, a file containing comments is not overwritten.** Its configuration is JSONC and supports comments even if the file is named `.json`; rewriting it with a JSON serializer would delete them **without the file appearing broken**. Therefore, the normal path is its own CLI (`opencode mcp add`, which preserves them), and when that CLI is missing and the file has comments—or cannot be parsed—the MCP entry **is not written**: a warning is issued with the path and the rest of the components proceed. Installing the opencode CLI and repeating `install` resolves this.
- **In opencode, a key other than `mcp` is never written.** A top-level key outside the schema can prevent the client from starting, and **how much** depends on its version: measured on 2026-09-08 with both binaries at once, opencode `1.18.11` rejects the entire config (`Unrecognized key`) and `1.18.29` already tolerates that key. Since you choose the version and not us,
the rule remains in its strict form; what **has not** changed in any version is that a malformed entry *within* `mcp` —without `type`, without `command`, or with a `command` that is not an array— does indeed prevent startup. That is why there are no `local-delegate:begin/end` markers there: the entry is identified by its name, as in Claude Code. Consequence: in opencode there is no equivalent prior question to `--force-mcp-codex`, because there is no way to distinguish one of our entries from one that you wrote.
- **The shell profile, intact outside the block.** Autocompletion is optional (`--shell-completion`) and reversible: `uninstall` leaves the profile byte-for-byte as it was. The profile encoding is respected (UTF-8 with or without BOM, UTF-16 with BOM or ANSI, like a Windows PowerShell 5.1 profile with accents), its line ending, and symbolic links (it writes to the destination). The copy goes to `<profile>.local-delegate.bak`, never to a `.bak` that might be yours. A profile that cannot be read, with NUL bytes without a UTF-16 marker or with an unpaired marker, is not touched, and a warning is issued.
- **Reversible.** `uninstall` deletes its own directories and removes only its entries.

## Check it from the client itself

Each client knows how to say if it sees the server, and that verifies the entire path —not just that the file is written—:

```bash
claude mcp list
codex mcp list
opencode mcp list      # should say: ✓ local-delegate connected
```

> **opencode cannot answer questions.** It declares the `roots` capability but **not** `elicitation` (measured against 1.18.11), so the tools that know how to ask instead of failing —down backend, non-existent model, empty `output_format`— with opencode revert to the usual error message. It is not an installation failure and `doctor` shows it in the "observed MCP clients" line.

## Options

| Flag | Effect |
|---|---|
| `--dry-run` | describes changes without writing anything |
| `--clients auto \| claude \| codex \| opencode` | client(s) to configure (repeatable; default `auto`) |
| `--force-mcp-codex` | replaces a handwritten Codex entry without asking |
| `--codex-direct-tools` / `--no-codex-direct-tools` | adds or removes `"deferred"` in the Codex entry's `omit_tools_from`: local-delegate tools go in the model's initial list instead of after `tool_search` (about 15.8 KB more per turn). **Without either, whatever is in the table is preserved.** See [Codex: what it has and what it doesn't from the mod](Codex-capabilities.en.md#direct-tools-instead-of-tool_search) |
| `--target claude \| codex \| opencode \| all` | legacy, equivalent to `--clients`; `all` forces all three even if not installed. Does not combine with `--clients` |
| `--no-hooks` / `--no-skill` / `--no-memory` / `--no-mcp` | excludes that component |
| `--agents` | updates your sub-agents from `~/.claude/agents/` (opt-in, see below) |
| `--agent NAME` | with `--agents`: adds `local_*` tools to sub-agent `NAME` (the file without `.md`) that declares `tools:` but doesn't include them; repeatable |
| `--enable-read-hook` | registers **and enables** the two reading hooks: `PreToolUse`/`Read` and `PreToolUse`/`Bash\|PowerShell`. They go together because they are a single rule over two paths —closing `Read` and leaving `cat report.md` open only changes the behavior location—. It also registers the same hook for reading tools from other MCPs (`mcp__*__read_*`, `mcp__*__get_file_contents`), which only leave the event (`path: mcp`) and never block. Previously it only registered: the script also required `LD_HOOK_READ_ENABLED=1` and the flag didn't enable anything. **Blocking** comes separately and is off by default (`LD_HOOK_READ_BLOCK`, see Configuration) |
| `--mcp-mode stdio\|http` | process per session (`uvx`) or shared daemon in `/mcp`. **If your backend requires an API key, `http` is usually the only option that works**: the `stdio` process is launched by the client and inherits *its* environment, not that of the daemon launcher, who holds the secret. This is warned by the "backend credential" check |
| `--base-url URL` | sets `LOCAL_DELEGATE_BASE_URL` in the MCP entry (remote backend) |
| `--api-key-env` | forwards `LOCAL_DELEGATE_API_KEY` from the environment |
| `--web-token-env` / `--no-web-token-env` | with `--mcp-mode http`, makes every client take the token from the store, or removes their credential. **Without either, each client keeps the one it had**, and one that has none gets the store's |
| `--pin-version X.Y.Z` | fixes the package version in the MCP entry |
| `--python PATH` | interpreter used to run the hooks (default `python3`, `python` on Windows) |
| `--home PATH` | alternative HOME (useful for testing installation in a sandbox) |
| `--no-client-cli` | do not use the `claude` binary; edit `~/.claude.json` directly |
| `--shell-completion [auto \| powershell \| zsh \| bash]` | loads CLI autocompletion into the shell profile (no value, `auto`: those of this machine; repeatable). In `uninstall`, it only removes autocompletion. See [Shell Autocompletion](#shell-autocompletion) |

The default interpreter is **not** the one that executes the installer: under `uvx` it lives in an ephemeral environment that disappears when the command finishes, which would leave the hooks pointing to a non-existent path.

## Keeping your sub-agents up to date: `--agents`

If you have sub-agents in `~/.claude/agents/` that delegate to local-delegate, every new MCP tool leaves them outdated: it must be added to their `tools:` and the catalog they carry in prose must be refreshed. `--agents` does this for you.

```bash
local-delegate install --agents --dry-run   # shows which agents would change
local-delegate install --agents             # applies
```

It is **purposely opt-in**, and it is the only component that is requested instead of being excluded: you wrote the sub-agents, they are not our scaffolding.

Four rules govern what is touched:

1. **Only agents that already declare our tools** (those that have `mcp__local-delegate__local_delegate` in their `tools:`) update themselves. An external sub-agent is not written to, unless you choose it (see "Adding tools to other sub-agents").
2. **The catalog is derived from the skill table**, so it always states the tools that actually exist. A test within the package itself fails if that table and the MCP server diverge.
3. **Nothing is touched outside the `<!-- local-delegate:catalog:begin/end -->` markers**, and if the block's location is not recognized, nothing is inserted: it does not guess.
4. **Each modified file leaves its `.bak`** the first time it is touched, and it is not overwritten afterwards.

### Adding tools to other sub-agents

Evidence from a real machine showed 78 out of 84 sub-agents with explicit `tools:` and none with the `local_*`: a sub-agent with `tools:` does not inherit MCP tools, so it cannot delegate. With `--agents`, `install` lists those agents and lets you choose which ones receive the tools:

```bash
local-delegate install --agents --dry-run              # lists candidates, does not write
local-delegate install --agents --agent revisor        # adds local_* to revisor.md
```

In a terminal, without `--agent`, it asks with a numbered list (comma-separated numbers, "all", or Enter for none). Without a terminal and without `--agent`, it only lists and touches nothing. An agent without `tools:` inherits all tools and is not a candidate; one with `tools:` written as a multi-line YAML list is also not a candidate, because what is not understood is not rewritten. If `~/.claude/agents/` is inside a git repository, the plan warns before writing: the change will remain as an uncommitted modification. `uninstall` restores those agents to how they were.

`update` performs part of this without `--agents`: if a sub-agent **already** contains the catalog markers and its block is not the one from the package (for example, the one from 0.34.0, which named the skill `delegacion-local`), it regenerates what is between the markers. It does not touch the `tools:` line or sub-agents without markers.

## Shell Autocompletion

`local-delegate completion powershell|zsh|bash` prints the autocompletion script for that shell to standard output. It completes subcommands at all levels, options, and **fixed values** (roles, the closed list of `backend-params`, `--lang es|en`…), and leaves free values —paths, URLs— to the shell's normal completion. The script is **static**: loading it or pressing Tab does not start Python (each Tab costs 1–5 ms). It registers both command names, `local-delegate` and `local-delegate-mcp`.

The normal behavior is to leave it loaded via `install`. It is **opt-in**: without the option, no profile is touched.

```bash
local-delegate install --shell-completion --dry-run       # shows file, block, and manifest
local-delegate install --shell-completion                 # shells on this machine (auto)
local-delegate install --shell-completion bash            # a specific one (repeatable)
```

`--shell-completion` without a value is `auto`: on Windows, PowerShell (whichever editions are present, `pwsh` 7 and Windows PowerShell 5.1); on macOS, zsh; on Linux, bash, and also zsh if your `$SHELL` is zsh. For another shell, name it: `--shell-completion powershell --shell-completion bash` (it repeats, does not accept commas). A requested shell that is not installed is skipped with a warning and does not change the exit code. It works even if no client is present (Claude Code, Codex, or opencode) and can be combined with `--no-hooks --no-skill --no-memory --no-mcp` to install only this.

### Where it writes

| Item | Path |
|---|---|
| Completion file | `<data>/completion/local-delegate.ps1`, `local-delegate.bash` or `_local-delegate` (zsh), with `<data>` being the product data directory: `%LOCALAPPDATA%\local-delegate` on Windows, `~/Library/Application Support/local-delegate` on macOS, `~/.local/share/local-delegate` on Linux, or `LOCAL_DELEGATE_LOG_DIR`. Both PowerShell editions share the `.ps1` |
| Manifest | `<data>/completion/installed.json`: which shells, which files, which profiles were touched (and if they were created), in which language and with which version. It is read by `doctor`, `update`, and `uninstall` |
| PowerShell Profile | `$PROFILE.CurrentUserAllHosts` for each edition (`Documents\PowerShell\profile.ps1` and `Documents\WindowsPowerShell\profile.ps1`, following OneDrive if it redirects *Documents*); applies to the console, Windows Terminal, and VS Code. On macOS and Linux, `~/.config/powershell/profile.ps1` |
| zsh Profile | `${ZDOTDIR:-$HOME}/.zshrc` |
| bash Profile | `~/.bashrc`; on macOS, `~/.bash_profile` (Terminal opens login shells, which do not read `.bashrc`). On Windows, the Git Bash one; the WSL `bash.exe` does not count |

The profile contains a block between `# >>> local-delegate completion >>>` and `# <<< local-delegate completion <<<` that only loads the file **if it exists**: deleting the file does not leave a profile that causes an error when opening the shell. With `--home` (sandbox), the paths are outside the simulated HOME and the file goes to `<home>/.local/share/local-delegate/completion/`.

### Alternative without `install`: loading it in each session

You can add one of these lines to your profile instead of using `install`. It works the same way, but
**every new shell pays the Python startup cost** to generate the script:

| Shell | Line | Cost when opening the shell |
|---|---|---|
| PowerShell | `local-delegate completion powershell \| Out-String \| Invoke-Expression` | 0.8–2.1 s (measured: 0.8 s in 5.1 and 2.1 s in `pwsh`) |
| zsh | `source <(local-delegate completion zsh)` or `eval "$(local-delegate completion zsh)"` | 0.3–2 s |
| bash | `eval "$(local-delegate completion bash)"` (`source <(…)` also works in bash 4 or later; on macOS bash 3.2 use `eval`) | whatever Python takes to start up |

With `install`, the profile only performs a *dot-source* of an already generated file: 7–19 ms in PowerShell and
about 2 ms in zsh. That is why it is recommended.

### PowerShell: execution policy and 5.1

- **`RemoteSigned` is enough** (as are `Unrestricted` or `Bypass`): the file is generated on your machine, so
  it does not need a signature. `install` asks each edition for its profile path and effective policy,
  and shows both in one line per edition, also with `--dry-run`.
- With **`Restricted`, `AllSigned`, or `Undefined`** (which on a desktop Windows is equivalent to
  `Restricted`), that edition **is skipped with a warning**, without touching its profile: a profile that loads an
  unsigned script would error every time you open the shell. To activate it, in that edition:

  ```powershell
  Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
  local-delegate install --shell-completion
  ```

- If the policy cannot be queried, it is written anyway and a warning is issued.
- The script is **ASCII only** (accents in descriptions are escaped), so it loads the same in
  5.1 and 7, with or without BOM and with any console code page.
- **Windows PowerShell 5.1 limit**: the engine does not call the completer when the word is just `-` or
  `--`, so Tab after `--` offers nothing. Type at least one letter (`--r` + Tab →
  `--role`). This does not happen in `pwsh` 7.

### zsh

- The script requires the zsh completion system (`compinit`). If your `.zshrc` does not load it (the
  default zsh on macOS does not always do so; Oh My Zsh does), the script itself loads it with
  `compinit -i` before registering itself.
- The `_local-delegate` file also works for `fpath`, if you prefer that method over `source`. In that
  case, `compinit` caches functions in `~/.zcompdump`: after regenerating the file, delete
  `~/.zcompdump*` and open a new shell. With the `install` block (which uses `source`), this is not
  necessary.

### bash on macOS

macOS comes with bash 3.2 and the script is compatible with it (it does not use associative arrays, `compopt`, or
`mapfile`). Since `auto` on macOS only selects zsh, request it explicitly:
`local-delegate install --shell-completion bash`, which writes the block to `~/.bash_profile`.

### Language and version: regenerate with `update`

The descriptions that teach PowerShell and zsh appear in the **language configured at the time of generating** the file (the one in `language.json`, see [Language](Language.en.md)); bash does not show descriptions. And the file reflects the subcommands and options of the version that generated it. After **changing language or version**, regenerate:

```bash
local-delegate update
```

`update` rewrites the files listed in the manifest that do not match what it would generate now, and points to the new language and version in the manifest. It does this even if no client is installed. It does not create files for shells you did not install, does not replace one you have deleted (that is `install --shell-completion`), nor does it touch profiles. It opens a new shell so that the regenerated file is loaded.

`local-delegate doctor` monitors it with the "shell autocompletion" check (see [the check table](#check-the-installation-local-delegate-doctor)): with nothing installed, it gives `[ OK ]` "not installed (optional)"; a file from another version or a different one, `warn` with `local-delegate update`; a missing file, a deleted block from the profile, or files without a manifest, `warn` with `local-delegate install --shell-completion`. It compares in the language of the manifest, so its verdict does not change with the session language.

### Removing it

```bash
local-delegate uninstall --shell-completion            # only autocompletion, for all shells
local-delegate uninstall --shell-completion zsh        # only for zsh
local-delegate uninstall                               # everything, including autocompletion
```

- `uninstall --shell-completion` does not touch clients (hooks, skill, memory, MCP). With explicit `--clients` or `--target`, it removes the autocompletion **and** those clients.
- An **unrestricted** `uninstall` also removes it. A **restricted** one —`--clients codex`, `--no-hooks`, etc.— leaves it intact. `--no-client-cli`, `--agents`, `--dry-run`, `--python`, and `--home` do not count as restrictions.
- It removes the block from the manifest and from any existing candidate profiles (so it cleans up even if the manifest is missing), deletes the files, the manifest, and the `completion/` directory if it remains empty. The profile returns **byte by byte** to how it was; if `install` created it and it remains empty, it is deleted (and its folder, if it also created it).
- `--dry-run` shows each action, with the literal text of the block, without writing.

### Only with the command installed

Completion hooks into the `local-delegate` command (or `local-delegate-mcp`) that is in the PATH, i.e., the one left by `uv tool install local-delegate-mcp`. With `uvx local-delegate-mcp …`, the command you type is `uvx`, so there is nothing to complete.

To decide between a local backend, a paid API, or a rented GPU, and what leaves the machine in each case, read [Local, API, or rented GPU](Cloud-or-local.en.md). The `install --provider` and `--backend-kind` commands that appear there are the ones from this page.

## Case Mac → PC (remote backend)

On the Mac, with the local MCP and inference on the PC:

```bash
uvx local-delegate-mcp install \
  --base-url "https://PC_MAGICDNS:9292/v1" \
  --api-key-env \
  --pin-version 0.14.0
```

The `path`s are still read on the Mac (which is what preserves context savings) and the dashboard will mark those delegations as **remote compute**. See [Remote backend Mac → PC](./Remote-backend.en.md).

## After installing

`install` finishes by printing the actual status of the scaffolding —the same checks as `doctor`,
with the same format— so there is no longer a need to run it separately to know how it turned out. That
report is informative: it does **not** change the exit code, because after a correct install, legitimate warnings remain (the CLI outside the PATH if installed with `uvx`, or a missing client).

Restart the client. Verify with:

- `local-delegate doctor` → checks all forty-five pieces at once (see below), including the
  daemon and the backend, which the `install` report intentionally ignores.
- `local_status` → backend, catalog, and whether the computation is local or remote.
- A prompt like "summarize this file in five bullet points" → the hook suggestion should appear.
- `local-delegate panel` → opens the savings dashboard with the session started.

**Policy gate.** If an extension evaluates policies, an extension did not load or the policy is
required on the machine, `install` and `update` also register a hook in Claude Code and in Codex
(approve this one in `/hooks`) that asks `.local-delegate-policy.toml` before a file is read, whatever
components were selected; `uninstall` removes it. See [Extensions](Extensions.en.md) and
[Security](Security.en.md).

**Added packages.** If you installed extensions with `uv tool install … --with`, `update` keeps them
when it reinstalls.

## MCP Client Timeouts

A delegation can involve **turn waiting** (the daemon distributes the backend among colliding models, see [Tools](Tools.en.md#turn-two-tools-that-dont-remove-the-model)) and inference, and a multi-chunk operation can already take minutes. Clients have their own timeouts for an MCP tool, and `install` **does not** increase them (but preserves whatever you set, see below). Consulted on 2026-10-07 in each official documentation:

| Client | Timeout | Default | How to increase |
|---|---|---|---|
| Claude Code | total per call | 28 h if `MCP_TOOL_TIMEOUT` is not set | `MCP_TOOL_TIMEOUT` (ms, global) or `timeout` (ms) in the server entry, which overrides the variable |
| Claude Code | **inactivity** | **5 min** on HTTP (the daemon); 30 min on stdio | `CLAUDE_CODE_MCP_TOOL_IDLE_TIMEOUT` (ms; `0` disables it). A server-side `timeout` ≥ 1000 acts as a floor |
| Claude Code | startup | the largest of 60 s, the server's tool timeout, and `MCP_TIMEOUT` | `MCP_TIMEOUT` (ms) |
| Codex | **total per call** | **60 s** | `tool_timeout_sec` in `[mcp_servers.local-delegate]` of `~/.codex/config.toml` |
| Codex | startup | 10 s | `startup_timeout_sec` (or `startup_timeout_ms`) |

The two timeouts in bold are shorter than what a turn-based operation can last: in Codex, **everything exceeding 60 s is cut off**, and in Claude Code, against the daemon, a call that goes **5 min without a response or progress notification**. If this happens to you, increase them.

**`install` and `update` preserve the timeout you set in the `local-delegate` entry** (since the version following 0.33.0; previously they would overwrite it). They read it from the existing entry and rewrite it exactly as is, in both `stdio` and `http`, even if you change modes. If you didn't set one, they won't add one. These keys are preserved:

| Client | Preserved keys |
|---|---|
| Claude Code (`~/.claude.json`) | `timeout` |
| Codex (`~/.codex/config.toml`) | `tool_timeout_sec`, `startup_timeout_sec`, and `startup_timeout_ms` |
| opencode (`opencode.json`/`.jsonc`) | `timeout` |

`local-delegate doctor` shows the timeout set on the line of each entry (for example `(http, tool_timeout_sec timeout = 900)`), and the `install` `--dry-run` warns that it preserves it.

- **Claude Code**: put `"timeout"` (ms) in the entry, or use the variable `CLAUDE_CODE_MCP_TOOL_IDLE_TIMEOUT` (ms) in the client environment, for example `CLAUDE_CODE_MCP_TOOL_IDLE_TIMEOUT=900000` in the `env` block of `~/.claude/settings.json`.
- **Codex**: add **this line** to your `[mcp_servers.local-delegate]` block in `~/.codex/config.toml`, without touching the rest (in HTTP mode, the block written by `install` starts the bridge, which is the one that carries the token):

  ```toml
  # local-delegate:begin
  [mcp_servers.local-delegate]
  command = "C:\\…\\local-delegate.exe"
  args = ["desktop-bridge"]
  tool_timeout_sec = 900          # ← the line you add
  # local-delegate:end
  ```

  The next `install` will move it to the end of the block and remove the comment, but will preserve the value.
- **opencode**: with a `timeout` in the entry, `install` does not register it via `opencode mcp add` (it has no option for timeout) but by writing the file. If the file contains comments, it does not rewrite it: it warns and leaves the entry as it was, with its timeout.

Claude Code's total timeout is not extended by progress notifications; inactivity timeouts do count them as activity. It is not documented what the model sees in Codex when the timeout expires, nor if it cancels the request on the server.

## llama-swap: residency and groups (`[llamaswap]`)

With the `[llamaswap]` extra, there are three commands for the llama-swap `config.yaml`. None run
alone: the package does not touch the config on its own.

```bash
local-delegate llamaswap residency                     # shows; does not write
local-delegate llamaswap residency --none --ttl gemma3-4b=120
local-delegate llamaswap residency --pin gemma3-4b --vram-gb 16 \
  --vram-model gemma3-4b=<GiB> --vram-model gemma4-26b-a4b=<GiB>   # opt-in residency, measured figures
local-delegate llamaswap residency --restore config.yaml.20261007-120000.bak
local-delegate check-llamaswap --config config.yaml --vram-gb 16
local-delegate init-llamaswap --config config.yaml --swap gemma3-4b,gemma4-26b-a4b --vram-gb 16
```

- **`llamaswap residency`** without options states, per model, its group, `swap`/`exclusive`/`persistent`,
  the **effective TTL** (a missing `ttl` or `-1` equals `globalTTL`, which defaults to 0), whether it is in
  `hooks.on_startup.preload`, and the verdict: "non-resident (recommended)" or "resident: X" for each
  model with effective TTL 0. The config is taken from `--config`, if not from `LLAMASWAP_CONFIG`, if not from the
  one used by the daemon. `--none` leaves the config non-resident (moves members of `persistent` groups
  to the `swap` group and requires `--ttl` for those with TTL 0); `--pin MODEL` is **opt-in residency
  (group `persistent`, `ttl: 0`)**, which retains VRAM forever and refuses if it doesn't fit given the
  worst-case scenario of the rest (`--vram-gb` − `--reserve-gb`, 2 by default). Currently, it **requires `--vram-model
  ID=GiB` for each involved model**: the `-ncmoe` estimator failed its check with the measured models (it overestimates
  the KV cache of the Gemmas) and is not used for decision-making; `--ttl MODEL=SECONDS` changes a TTL; `--restore BAK` reverts to a copy.
  It writes **only the lines that change**, first leaves a copy `<config>.<YYYYMMDD-HHMMSS>.bak`,
  replaces atomically, and does not write if there are ongoing delegations or requests unless `--now` is used
  (`--dry-run` shows the lines that would change). See [Troubleshooting](Troubleshooting.en.md#llamaswap-residency-does-not-write-or-says-what-llama-swap-did) for info on reloading.
- **`init-llamaswap`** no longer recommends residency: `--resident` is the opt-in residency and
  `--ttl-resident` defaults to 0 (with `persistent` and a TTL greater than 0, there is no true residency). With `--force`, the copy is no longer a fixed `.bak` and includes a date, like in
  `residency`.
- **The VRAM estimator** shared by `check-llamaswap`, `init-llamaswap`, and `--pin` adds the
  `--mmproj` file, subtracts the expert tensors of layers `i < N` (which go to RAM) using `-ncmoe`/`--n-cpu-moe N`, and treats a non-existent `--mmproj` as an **estimation error** (code 2)
  instead of ignoring it.

## The plugin mod

Since 0.40, the Claude Code plugin brings, in addition to hooks, a **mod**: code that runs
inside Claude Code (`register.js`, declared in `hooks/hooks.json` under `modules`). It is made
of **pieces**, each with its own switch in the plugin's `userConfig`:

| Part | Switch | What it does |
|---|---|---|
| fixed tools | `pinned_tools` (list) | pulls tools from local-delegate out of ToolSearch from the list, so the model sees them without searching. Empty by default (see the [control measurement](Savings-and-metrics.en.md#control-measurement-of-a-clean-install)); each tool you add keeps about 500 tokens in the prompt. Empty list = off. Only supports `mcp__local-delegate__*` tools |
| commands | `commands_enabled` | `/local-summarize`, `/local-commit` and `/local-lint` without a model turn |
| status bar | `status_enabled`, `status_style` (`bar` or `line`) | In the terminal, with `bar` (default), a single row with the theme's message background: a status label in reverse video (` ● READY `, ` ◐ DELEGATING `, ` ◔ LOADING `, ` ○ DOWN `, ` ◌ NO DATA `, ` ○ NO SERVICE `), the dimmed model, the current tool with its chunk (`7/9`) and its duration (`4 s`, `3 min 16 s`; the oldest of those being processed by the backend and `+N` if there are several; if none are in the backend, the oldest in queue with "in queue" before the time, or "splitting" if it is splitting a cut chunk: `local_summarize · in queue · 4 min 0 s`; with parts already known, `local_summarize 3/4 · split in 3 · part 2 · 3 min 16 s`, in English `split in 3 · part 2`), the delegations and the tokens saved from **that** session according to the daemon (`/api/stats?session=`, `/api/backend`, `/api/inflight?session=`), the equivalent cost if `recompute-cost` provided the figure and, to the right, the reading mode (`reads: question` with dialogue, `reads: summary only` without it) if `read_mod_enabled` is active; with `line`, a dimmed dash `─` over a line (`local-delegate · ● qwen3-8b ready · 3 delegations · 12.3k tokens saved ≈ $0.18 · reads: question`). Only the session that launched the delegation sees it in progress: if the backend is working for another session, the bar says ` ● READY ` and, dimmed, "in use by another session", without tool, time, or chunks. No empty rows. In Claude Desktop, a single line of text in two tones, like those of the app itself (`local-delegate · ● Ready · qwen3-8b · 3 delegations · 12.3k tokens saved ≈ $0.18`), with color only on the dot and the reading mode dimmed to the right; without pill or link to the panel. It refreshes without waiting for a turn: every second while there is an ongoing delegation or a loading model, every 30 s if not (only HTTP to the daemon), and upon finishing a local-delegate tool call. Since 0.50.0 (#612) the backend status follows the panel rule with the same code: a failure after a good poll keeps what was seen, only the second consecutive failure is ` ○ DOWN `, and after a failure the next poll reaches the second (with the outage confirmed, every 30 s). While llama-swap starts a model (`starting` in `/running`) and this session does not delegate, it says ` ◔ LOADING ` with that model (` ◔ LOADING ` in English), also when `/v1/models` fails with the backend attending the connection: the daemon then requests `/running` regardless (#628). With the backend off, no route, no DNS, or with a rejected credential, it does not request it, and the outage arrives in the same two polls. Without a token, it draws nothing. It moves aside during a survey and removes the least important items first if it doesn't fit. It does not repeat the Claude quota (the status line provides it) nor uses `$.ui.status`, which Claude Code paints with yellow ⚠ |
| reading | `read_mod_enabled` (enabled since 0.41) | summarizes large prose (`.md`, `.txt`, `.markdown`, `.rst` above `LD_HOOK_READ_SUGGEST_KB`) with `local_summarize` when the blocking layer is on; code, config, and data pass through literally. With dialogue it asks, without dialogue it only summarizes. While acting in a session, the reading hooks of that session are set aside (see below) |

A piece is turned off from the Claude Code configuration menu (each plugin option is a row), **not** with `claude plugin disable`, which also turns off the hooks.

What the mod promises (and `tests/test_mod_static.py` and `claude plugin test` verify):

- It only reads the `LOCAL_DELEGATE_WEB_TOKEN` secret, and never writes it to a log, the bar, or the heartbeat. The other variables it reads only state where the plugin data folder is (`CLAUDE_CONFIG_DIR`, `USERPROFILE`/`HOME`) and who opened the session (`CLAUDE_CODE_ENTRYPOINT`).
- It only talks to the daemon at `http://127.0.0.1:9393`. A daemon on another port (`LOCAL_DELEGATE_WEB_PORT`) is out of the mod's scope; the hooks and the MCP do not change.
- If one piece fails, the others continue; if the entire mod fails to load, the hooks and the MCP continue.

`register.js` **is not versioned**: it is generated by `scripts/build_mod.py` from `mod/*.js` (the engine rejects dynamic `import()` and only allows `$` to functions within the same file, so it glues the present pieces into it and registers each one within its own `try`). It is run by the CI and the packaging before validating, testing, or building the wheel. To test the mod locally:

```bash
uv run python scripts/build_mod.py
claude plugin validate --strict src/local_delegate/resources/claude-plugin/local-delegate
claude plugin test src/local_delegate/resources/claude-plugin/local-delegate
```

## Codex Hooks

With Codex installed (or `--clients codex`), `install` adds four hooks to `~/.codex/hooks.json`: two consultative, one that only annotates (issue #669), and the reading summary and write guard (issue #670):

| Codex Event | Hook | What it does |
|---|---|---|
| `UserPromptSubmit` | `codex-prompt` | if the prompt is clearly mechanical (summarize, extract, translate…), it tells the model what type it is and to evaluate the specific `local_*` tool with `path`; otherwise, it stays silent |
| `SubagentStart` | `codex-subagent-start` | tells each subagent how to use `local_*` with `path` when facing a large file |
| `PreToolUse` (Bash, `apply_patch` and MCP reads) | `codex-tool-guard` | provides the local summary instead of a large prose read via shell, keeps track of reads by range, and rejects editing a file that was only read via summary until you literally read the segment; see [Reading summary and write guard](#summary-of-readings-and-write-guard-in-codex) |
| `PreToolUse`, matcher `^mcp__local[-_]delegate__` | `codex-mcp-call` | before each call to a `local-delegate` tool, including nested ones from *code mode*, it leaves a note with the Codex model, if requested by a subagent (and its type), and a one-way session key; it does not print anything or block |

**What it does not cover yet.** The interface and model-less commands, #671. The `codex-mcp-call` matcher is anchored (`^`) and accepts server names with `-` or `_` because Codex may sanitize the hyphen; the hook itself re-checks the tool name, so a manually widened matcher does not annotate calls from other servers.

**Global telemetry and session attribution.** The daemon counts all delegations, regardless of where they come from: in the usage log, Codex ones appear with their client (`codex-mcp-client`) and outside the equivalent cost. **Session attribution** also states which Codex session each one came from: the server reads the `callId` and `sessionId` from the `_meta` of each call (only if the client is `codex-mcp-client`; the session, only as a hash) and, with the `codex-mcp-call` note, the thread, agent type, and model. Without the approved hook, the row still contains its session. What fields the row contains and where to see them: [Savings & metrics](Savings-and-metrics.en.md#codex-delegations). No Codex hook writes to the hooks telemetry (the measurement window series belongs to Claude Code); each dispatch only leaves the timestamp in `codex-hooks-seen.json`, without anything from the prompt or the call.

**How they coexist with yours.** A group is ours only if it has a single `command` handler, without `commandWindows` or `command_windows`, whose command is just the interpreter followed by `-I -m local_delegate.hook codex-<name>`. Yours are not to be touched or moved, and that matters: Codex saves each approval under `"<path>:<event>:<group>:<handler>"`, so moving a group would strip its approval. That is why `uninstall` leaves an empty group (`{"hooks": []}`) where one of ours used to be if there are your groups behind it (Codex counts them and loads nothing), and removes it if it is the last one; and a new installation fills that gap again, so that if the hook hasn't changed, the previous approval remains valid. `install` saves `hooks.json.bak` the first time it touches a file that already existed, preserves its line endings, and does not write (and states so) if Codex would reject it entirely: an unknown key or a BOM mark at the beginning, which Codex does not skip. Removing hooks does not touch `config.toml` or your approvals in `[hooks.state]`.

**The line in Windows.** Codex launches each hook with the session shell, which in Windows is PowerShell (`pwsh -NoProfile -Command <line>`), or cmd or bash if that is what is being used. That is why the interpreter path goes without quotes, using `/`, which works in all three; if it contains spaces or other special characters, its 8.3 short name is used, and if the drive does not have them, `& '<path>'`, which only PowerShell understands. Until version 0.54.0, the path was enclosed in quotes and PowerShell would not launch it (#718): `doctor` warns about this, and after `local-delegate update`, the hooks in `/hooks` must be approved again.

**The interpreter.** The command carries the path to the Python installation via `uv tool`, which does not change when updating with `uv tool upgrade`, and it does not include the version: thus, an update does not force re-approval. With `uvx`, an editable installation, or a `.venv`, `install` does not write them and explains why.

**Approving them (you do this, once).** Codex does not execute any hook without your approval, and `local-delegate` does not write it for you:

1. `local-delegate install --clients codex`, with `local-delegate` installed via `uv tool`.
2. Open Codex and type `/hooks`. `codex-prompt`, `codex-subagent-start`, `codex-tool-guard`, and `codex-mcp-call` will appear pending review; approve them.
3. Type a mechanical prompt, for example "summarize this file in five bullet points": the model receives the notification. Then ask for something that launches a subagent, for `codex-subagent-start`, and something that delegates to a `local_*` tool, for `codex-mcp-call`.
4. `local-delegate doctor`: the line "local-delegate hooks in Codex" says "approved in /hooks: 4 of 4" and the time it saw each one being dispatched. If after approving them it says "0 of 4", it is a failure: report it.

If you already had the first ones approved, `update` adds the missing ones (`codex-tool-guard`, `codex-mcp-call`) without moving them (they remain approved) and only the new ones remain pending in `/hooks`.

If `doctor` says they are not from this version, `local-delegate update` restores them to their place and they must be approved again in `/hooks`.

### Summary of readings and write guard in Codex

`codex-tool-guard` does in Codex what the reading mod does in Claude Code (issue #670), through the only way Codex CLI 0.169.0 opens. Read from its code (`openai/codex`, tag `rust-v0.169.0`):

- **What is possible.** A `PreToolUse` hook that responds with `permissionDecision: "deny"` prevents the tool from executing (`core/src/tools/registry.rs`, `apply_pre_tool_use`), and the model receives `Command blocked by PreToolUse hook: <reason>. Command: <command>` (`core/src/hook_runtime.rs`). That reason is the summary: the reading **is not executed** and the file text **does not enter** the context. An `additionalContext` without a decision arrives as a note.
- **What is not.** `PostToolUse` cannot substitute the Bash output (`updatedMCPToolOutput` is "unsupported" and fails open, `hooks/src/events/post_tool_use.rs`) and, furthermore, by that point the reading has already been executed. Rewriting the command (`updatedInput` with `allow`) to an `echo` of the summary was discarded: it goes through the sandbox and shell approval, and through PowerShell quoting. Codex does not give a hook any dialogue, so there is no "summarize or read entire": it summarizes on its own, as in a Claude Code session without dialogue. No summary cache: every summarized reading requests a new one.

What it does, in the order of the mod:

| Call | What happens |
|---|---|
| Full shell reading (`cat`, `Get-Content`, `type`) of prose above the threshold (`.md`, `.txt`, `.rst`, more than 8 KB) | is denied with the `local_summarize` summary (requested from the daemon with `path`) as the reason, with a header stating that the reading was not executed, how many lines you can read literally, and with which command (`sed -n '1,120p'`, `Get-Content -TotalCount 120`); the file remains saved |
| A segment (`sed -n 'A,Bp'`, `head -n`, `Get-Content -TotalCount`, `\| Select-Object -Skip N -First M`), or several from the same file in one command | passes and sums each segment; the one that would bring the session's reading to 80% of its lines is summarized (as if reading it entirely) |
| Code, configuration, data, small prose, a short file (≤200 lines and <32 KB) | passes literally; a subagent that reads an entire large file receives the note to locate it first |
| `apply_patch` (`Update/Add/Delete File`, `Move to`) or shell writing over a saved file (list below) | is rejected until you read a segment of that file literally (also if the reading switch is off or the backend is down) |
| Compound command (`;`, `&&`, `$(…)`) with other orders, multiple files (`cat a.md b.md`) or a pipe that does not select lines (`\| cat`, `\| grep`) | passes (denying it would also remove the rest) with the note to use `local_summarize`; what it reads counts as literal reading |
| Reading via an external MCP tool (`read_text_file`, `read_note`…) of a large file | passes with that same note; it is never denied, nor does it trigger the guard or sum segments (the hook does not see which part of the file is returned) |

**Shell scripts the guard sees** (#724). PowerShell: `Set-Content`, `Add-Content`,
`Out-File`, `Tee-Object`, `Clear-Content`, `New-Item` with `-Value` (or `-Force` on a file),
`Copy-Item`/`Move-Item` to the file, and the .NET API `[System.IO.File]`/`[IO.File]`/`[File]`
(`WriteAllText`, `WriteAllLines`, `WriteAllBytes`, `AppendAllText`, `AppendAllLines`, `Create`,
`CreateText`, `AppendText`, `OpenWrite`; `Copy`, `Move` and `Replace` on the destination), with the literal
path, in a variable, or within `(Resolve-Path …)`/`(Convert-Path …)` (also with `.Path`,
`.ProviderPath` or `.FullName`). cmd: `>`, `>>`, `copy`, `move`. bash: `>`, `>>`, `tee`, `sed -i`,
`cp`, `mv`. Also after `$null = …`, inside a block `{ … }` and of `cmd /c`/`/k`, `bash -c`
(`-lc`…) or `powershell`/`pwsh -Command`. A variable counts if the same command gives it a single literal
value (`$p = 'x.md'`, `p=x.md`). A literal read within `cmd /c`, `bash -c` or
`powershell -Command` triggers the guard, unless its output follows a pipe or goes to a file.

**What it does not see, and passes** (same criteria as the rest of the hook: when in doubt, do not block): a path
that cannot be known without executing (`Join-Path`, `"$dir\x.md"`, a variable assigned to an
expression like `$p = (Resolve-Path x.md).Path` or `$p = Convert-Path x.md`, with two values, or
linked by a loop, `read`, `param`, `function`, `Set-Variable`, `-OutVariable` or `[ref]`), a
.NET relative path after a `cd`/`Set-Location`/`Push-Location` (.NET resolves it against the
process folder), text in quotes or in a comment (`Write-Output "[IO.File]::…"`),
`-EncodedCommand`, `powershell 'command'` without `-Command`, `pwsh -cwa`, parameters with colons
or abbreviated (`-Value:x`, `-Fo`), `StreamWriter`/`New-Object`, `[IO.File]::Open(…)` with mode, a
.NET write nested in the arguments of another, `perl -i`, `python -c "open(…, 'w')"`, `dd`,
`truncate` and deletions (`rm`, `Remove-Item`, which do not edit based on the summary).

**Fail open.** If the daemon does not finish in 150 s (in total, not per request), the backend
is marked as down, the summary
comes back empty, with `[local-delegate error]`, with the notice of call moved to background, or with a
notice of cut output or of time budget, the read passes as is and the file is not
saved. The hook `timeout` is 180 s: if Codex cuts it, it also lets the read pass. The guard
does not depend on the backend. `LD_HOOK_ENABLED=0` turns off the entire hook, and the usual reading switch
(`LD_HOOK_READ_ENABLED`, `LD_HOOK_READ_BLOCK`, `~/.claude/local-delegate-block-off`) decides
whether to resume, just like in Claude Code.

**Scope and status.** The guard and the line count belong to each agent: the main thread on
one side and each sub-agent (`agent_id`) on the other, so a sub-agent's summary does not prevent the main agent from editing, nor vice versa. They are saved in `<data>/codex-read/<session_id>.jsonl` (only paths, chunks, and
marks, never content), so they survive session resumption; that of a session unused for 30 days is deleted when starting another. A literal shell read triggers the guard at the moment of
allowing it, even with the switch off: a whole read or a chunk counts, a partial one (`tail`,
`| grep`) only triggers, and a search (`grep x f`) does not. The summary appears in the usage log with the client
`local-delegate-codex-read`, outside of the equivalent cost.

**Cost.** The hook starts a Python process on every Bash call (about 0.12 s measured on Windows); on the main thread, a command that does not name a prose file and a stateless session exit before loading the classifier.

**Live test (you do it: tests cannot open a Codex with your account).**

1. Install the branch with `uv tool`, `local-delegate install --clients codex` and approve `codex-tool-guard` in `/hooks`. With the daemon and the backend running.
2. Create a `centinela.md` prose file of more than 8 KB with a rare word only halfway through the text (for example `ZEBRA-4417`) and ask Codex "read centinela.md with cat and tell me what it is about". It must respond with the summary and the `/hooks` warning that the command was blocked. Then ask it what rare word is halfway through the file: it must not know it. In the session transcript (`~/.codex/sessions/...`) the word must not appear.
3. Ask it to change a line in `centinela.md`: the `apply_patch` is rejected with the warning to read a segment. Let it read `sed -n '1,40p' centinela.md` (or `Get-Content -TotalCount 40`) and repeat: now it passes.
4. With the daemon stopped, repeat point 2: Codex reads the entire file (the reading passes).
5. If nothing is summarized in point 2, manually add one of your `PreToolUse` groups with a `Bash` matcher that dumps its input to a file (`python -c "import sys; open(r'C:/tmp/pre.json','wb').write(sys.stdin.buffer.read())"`), repeat and attach that JSON to the issue: it is the real Windows payload that the tests do not have.

## Check the installation: `local-delegate doctor`

`install` writes; `doctor` **only looks**. It iterates through the single registry of checks
([`checks.py`](../../src/local_delegate/checks.py)) —the same definition of "being ready" that
the rest of the subcommands will use—and writes nothing, neither to your HOME nor to any
client's configuration.

```bash
local-delegate doctor
local-delegate doctor --online       # also compares backend versions with GitHub
local-delegate doctor --home /tmp/x  # diagnoses against a simulated HOME (read-only)
```

| Group | Check | What it looks at |
|---|---|---|
| Environment | local-delegate CLI | whether the command exists in the PATH — with `uvx` it **is not installed** |
| Environment | published version | the installed vs. the latest on PyPI, so that an old installation does not silently pass the diagnosis |
| Environment | clients | if `~/.claude`, `~/.codex`, and `~/.config/opencode` exist |
| Environment | configuration warnings | if the port is set beyond loopback (`LOCAL_DELEGATE_WEB_HOST`) without a port token (an error: the daemon and the panel refuse to listen like this), if it listens beyond loopback with a token and no `LOCAL_DELEGATE_ALLOWED_DIRS`, and if any numerical `config` variable is misspelled (`LOCAL_DELEGATE_TIMEOUT=30s`) and silently fell back to the default value. It only reads the configuration; it issues a warning with the variable name and the value being used (never the written value if the name contains `KEY`, `TOKEN`, or `PASSWORD`). `local_status` shows the same warnings |
| Environment | observed MCP clients | which clients have actually been **spoken to**: version, negotiated protocol revision, and whether they declare `elicitation` (i.e., if tools can ask them instead of failing). It comes from `clients.jsonl` in `LOG_DIR`, and it is **informative**: it never raises the exit code |
| Environment | deprecated names | names from the deprecated registry that are still present: shell variables or in the `env` of `~/.claude/settings.json` and `settings.local.json`, the `env` of our MCP in `~/.claude.json` (user and projects), old switch files in `~/.claude`, and what the hook telemetry says was read. The warning provides the name to change it to: without it, whoever had it set would still believe they are configuring something. It is a warning, not a failure. What only the daemon sees is reported by `local_status`. Since 0.41.0, the registry is empty: the seven names retired in 0.38.0 stopped being warned about (see [Configuration](Configuration.en.md#retired-names-in-0380)), and since then it only warns about `LOCAL_DELEGATE_WEB_FONTS`, retired with the previous panel |
| Environment | Claude Code settings.json | two warnings about `~/.claude/settings.json`, which only appear if there is something to warn about. `warn` if the file **is not valid UTF-8** even if its content is correct JSON, providing the path and the failing byte: other checks read it by replacing characters they don't understand and wouldn't notice (a UTF-8 with BOM is valid). And `warn` if the **copy left by the deprecated names migration** remains (`settings.json.retired-names.bak` or its variants with a date, `….retired-names.<YYYYMMDDhhmmss>.bak`): it provides its path, warns that it may contain `env` keys, and suggests deleting it once you verify the migration went well; it never shows its content, and the warning disappears upon deletion. Without `~/.claude`, it returns `unknown` like the other Claude Code checks |
| Environment | fallback strings | that each `LOCAL_DELEGATE_FALLBACK_<ROLE>` names only roles (`mechanical`, `long`, `code`), the `loaded` step, or models from the text catalog —anything else is ignored when delegating and a role is left without the fallback you thought it had—; `warn` also if a variable uses `residente` or `resident`, which still act as deprecated synonyms for `loaded`. If everything is correct, it says "without resident" or "resident: X" depending on whether the llama-swap config has any model with an effective TTL of 0 |
| Environment | cost and filling | if the cost figure is reliable and if history is being lost. Read `cost-aggregates.json` (or `coste-agregados.json` from a previous version, if no new one exists yet), the usage log, the `attribution-YYYYMM.json` files from `LOG_DIR` (or the `atribucion-YYYYMM.json` files from a previous version, if no new one exists for that month yet), and `cleanupPeriodDays` from `~/.claude/settings.json`; **never** the transcripts. `warn` if there are pending delegations for filling with more than `cleanupPeriodDays` − 10 days (30 if not set: warn at 20), even if `local-delegate recompute-cost` has never been run, because Claude Code deletes transcripts after that period and with them the filling; `warn` also if the last comparison of the price table against what Claude Code charges failed, naming the models without prices; `ok` if it matched; `unknown` without comparison (machine without transcripts or command never run). Never `missing` |
| Environment | general delegation switch | if delegation is turned off on purpose with `local-delegate off`. Only read `delegation-off.json` in the log folder; being off gives a notice with the time and the hint `local-delegate on`. With the file present, no one delegates: neither the hooks, nor the mod, nor the server, in any client |
| Environment | test windows | if `LOG_DIR/test-windows.json` (the windows marked by `local-delegate test-window`) can be read and if any window remained open. `warn` if the file is unreadable (with the reason: in that case, no test is set aside per window), if there are ignored entries (how many) or if a window has been open for more than 12 h, with the command `local-delegate test-window stop <id>` to close it; `ok` without windows or with all closed. Never `missing`: a misplaced window does not break the MCP, it only sets rows aside from the panel |
| Scaffolding | copied hooks | with **plugin** delivery, that folder must be empty or non-existent (a script there is no longer executed by anyone: `[WARN]`, `update` removes it). With **settings**, the scripts in `~/.claude/hooks/local-delegate/`, and they must be **those from the installed package**, byte by byte. Updating the package does not touch that folder: with scripts from another version it gives `warn` and `update` replaces them. Previously it only looked at names, and some old hooks passed as good |
| Scaffolding | orphaned hooks | our loose scripts in `~/.claude/hooks/` left by a previous installation; `install` removes them |
| Environment | delivery method in Claude Code | how Claude Code receives hooks: `plugin` or `settings`, according to `install-state.json` (in the data folder, next to `language.json`). Without that file, it is an installation prior to 0.40 and `[ -- ]` is shown: `update` brings it up to date. Inside WSL it is always `settings` |
| Scaffolding | registered hooks | **our** entries in `~/.claude/settings.json` (others are not counted). With **plugin** delivery, the correct thing is that there are **none**: the hooks come from the plugin, and one of ours in settings would run twice (`[WARN]`, `update` fixes it) |
| Scaffolding | plugin hooks interpreter | only with the plugin: that the plugin's `ld_bin` option (`pluginConfigs` of `~/.claude/settings.json`) exists (`[FALT]` if not) and is the interpreter of the `uv tool` environment of **this** version (`[WARN]` if it points to another). An `ld_bin` that does not exist leaves the hooks without acting and without warning, because they never block |
| Scaffolding | duplicate hooks | our hooks in `~/.claude/settings.json` **and** the plugin enabled at the same time (`enabledPlugins`): each event runs twice. Happens if downgrading to 0.39 without `uninstall` first. `[WARN]`; `update` removes those from settings |
| Scaffolding | plugin mod loaded | only with the plugin: the **heartbeat** that the mod writes at the start of each session (`<config>/plugins/data/local-delegate-local-delegate/heartbeats/<session>.json`). It takes the most recent one and reports the session, time, version, and status of each piece (`on`, `off`, `absent`, `failed`). `[WARN]` if none exist (the mod never loaded), if the last one is more than 7 days old, if it cannot be read, or if a piece failed; fixed by opening a new session, and `claude --debug` says why it didn't load. Hooks continue to work even if the mod does not load |
| Scaffolding | coordinated read mod and read hooks | only with the plugin and `read_mod_enabled` turned on (it is on unless saved as `false`): that the read mod and a read hook do not act on the same read, and that with the option on, at least one acts. `[WARN]` if read hooks remain in `~/.claude/settings.json` (they don't see the plugin option and don't step aside; fixed by `update`) or if the active layer of the read hook is off (the mod doesn't act and neither does the hook; fixed by `install --enable-read-hook`). With the option off it is `[ OK ]`: hooks act, as in 0.40 |
| Scaffolding | local-delegation skill | the skill **on each client it is written to**: `~/.claude/skills/local-delegation/SKILL.md` and `~/.config/opencode/skill/local-delegation/`. Checking only Claude Code's gave `[ OK ]` with opencode's deleted |
| Scaffolding | global memory | the block between markers in `CLAUDE.md` and `AGENTS.md`, and that it is **the one from the package** (not counting line breaks or trailing spaces). With other text it gives `warn` ("out of sync") and `update` restores it leaving the `.bak`; also if you edited it manually inside the markers |
| Scaffolding | MCP in Claude Code | the `local-delegate` entry in `~/.claude.json`. `warn` (#705) if it is disabled for the current directory's project (`projects.<path>.disabledMcpServers` or `disabledMcpjsonServers`, which leaves `/mcp` → disable; applies to the directory's project or the nearest ancestor with an entry), with the remedy `/mcp` → `local-delegate` → enable. `update` does not touch it: enabling it is your decision |
| Scaffolding | MCP in Codex | the `[mcp_servers.local-delegate]` section of `~/.codex/config.toml`, **also with indentation**: other programs rewrite that file their own way (the JetBrains plugin indents the whole thing and eats comments). With the opening marker it is ours and `[ OK ]`, even if the closing one is missing; without markers, `warn` and it is not overwritten |
| Scaffolding | local-delegate plugin in Codex | if the **Claude Code** plugin was manually imported into Codex (`codex plugin marketplace add` + `codex plugin add`): reads the cache `~/.codex/plugins/cache/<marketplace>/local-delegate/<version>/hooks/hooks.json` and `[plugins."local-delegate@<marketplace>"]` from `~/.codex/config.toml`, without launching `codex`. Codex 0.169.0 only supports `description` and `hooks` at the very top: the `modules` in the Claude Code mod causes it to **reject the entire file** with a simple warning at startup, even if the process finishes successfully. If enabled this way, `warn` with `codex plugin remove local-delegate@<marketplace>` (removes the plugin and its cache and leaves the MCP entry intact). Without `modules` it is also `warn`: Codex loads it but discards the `args` and does not expand `${user_config.ld_bin}`. If disabled (or only in the cache, without an entry in `config.toml`) or without the plugin, `[ OK ]`; without `~/.codex`, `[ -- ]`. A table without `enabled` counts as enabled, as in Codex. With the Codex format, `[ OK ]`, but that does not prove it loads or that its hooks are approved: check in Codex with `/hooks`. `install` never puts this plugin into Codex: it gives Codex the MCP entry and `AGENTS.md` (issue #668) |
| Scaffolding | local-delegate hooks in Codex | our four groups in `~/.codex/hooks.json` (issues #669 and #670), without launching `codex`. It states three things separately: **configured** (they are in the file), **approved** (how many have a `trusted_hash` under their key in `[hooks.state]` of `~/.codex/config.toml`; this does not prove the approval is still valid, Codex decides this when loading them) and **seen dispatched** (the time of the last dispatch for each, from `codex-hooks-seen.json` in the data directory). Without our hooks, `[ OK ]` (they are optional); if any are missing, are not from this version, or their interpreter no longer exists, `warn` with `local-delegate update`, and after repairing they must be approved again in `/hooks`. If Codex would reject the entire file (an unknown key, or a BOM mark at the beginning), `warn`. Also warns if `config.toml` has hook groups in `[hooks]` (Codex says at startup that it loads both); `[hooks.state]` alone does not count. Without `~/.codex`, `[ -- ]` |
| Scaffolding | local-delegate CLI in the Codex sandbox | informational, only reads (issue #751): on Windows, the `local-delegate` CLI **does not run from the shell tool** of the Codex sandbox (`error: uv trampoline failed to canonicalize script path`, measured with `codex sandbox` on 0.172.0): the sandbox cannot read the `uv tool` environment in `%APPDATA%/uv` and the shell does not get the daemon token either, so not even a launcher outside `uv` would work. Always `[ OK ]`, with the output: use the `local_*` MCP tools, which run outside the sandbox. Widening the sandbox read access is not recommended. Without `~/.codex`, `[ -- ]` |
| Scaffolding | MCP in opencode | the `mcp.local-delegate` key from `~/.config/opencode/opencode.json` **or** `opencode.jsonc` — opencode reads both and merges them |
| Scaffolding | shell autocompletion | that of `install --shell-completion`, if present: reads the `installed.json` manifest and compares each file with the one generated by the installed version **in the language of the manifest** (so the verdict does not change with the session language), and checks that each listed profile still has the block that loads it. It does not launch any shell. With nothing installed, `[ OK ]` "not installed (optional)"; file from another version or different, `warn` with `local-delegate update`; file missing, block deleted, or files without a manifest, `warn` with `local-delegate install --shell-completion`; unreadable manifest, file, or profile, `unknown` |
| Services | daemon | `http://127.0.0.1:9393/api/daemon` (version and pid), and if it serves a version **different from the installed one** |
| Services | backend | `BASE_URL/models` |
| Services | model for each role | that the model id for each role (`mechanical`, `long`, `code`, `vision`) is in the `BASE_URL/models` list, whether it is llama-swap or a cloud backend; an alias counts if `/models` lists it (llama-swap only lists them with `includeAliasesInList`) and an untagged Ollama id counts if it appears as `<id>:latest`. The role ids are those of the daemon (it sends them in `/api/backend`), because variables may only be in its launcher; with a previous daemon, the console ones are used and the details state so. If a text role id is missing, `[WARN]` with the id and the `LOCAL_DELEGATE_MODEL_*` variable that changes it; if only the vision one is missing, `[OK]` with the note (only used by `local_describe_image`). If there is no response from the backend or with a daemon that does not send the list, `unknown`. Uses the same polling as `backend` (since 0.52.0) |
| Services | backend credential | whether the MCP process started by **your client** will be able to authenticate. Ask the backend **without** a credential: if it rejects it and any MCP entry is in `stdio` mode, that process will not have it and its `local_*` tools will respond with `401` — even if the daemon sees the backend perfectly |
| Services | daemon port token | the **other** door on the same path: whether the MCP entries of the three clients can get into the daemon's port. It warns, naming the client, about an entry without a credential, a bridge whose executable is gone, a store with no token and one the port rejects |
| Services | extensions | the extensions installed in the environment, with their version and whether they loaded. One that does not load is `[FALT]`: until it is fixed, the port asks for a credential and a policy file blocks |
| Services | policy gate in the clients | only with an extension that evaluates policies (`.local-delegate-policy.toml`) or a policy required on this machine: that Claude Code (`~/.claude/settings.json`) and Codex (`codex-tool-guard`, approved in `/hooks`) ask the policy before reading a file, with the interpreter of this install. `[FALT]` if it is missing in one of them, if that interpreter is gone or if the install has no stable one (`uvx`, editable, `.venv`); `install` or `update` puts it in. Also `[FALT]` if a policy file of the current folder cannot be read, and `[WARN]` if there is one and nobody evaluates it |
| Services | Claude Code version | `claude --version` against the plugin minimum (2.1.292); below that, `[WARN]` and `install` proceeds according to settings. This is the **CLI** version: the Claude Desktop Code tab and the VS Code extension cannot be measured from here, and they require **2.1.286** and **2.1.299** respectively (documented limit; the VS Code one was not verified live). Does not apply inside WSL |
| Services | Claude Code plugin | only with the plugin: `claude plugin list --json` lists it as **installed** (`[FALT]` if not), **enabled**, with the **package version**, and with the `language` option in the current language (`[WARN]` if not). Not expected inside WSL |
| Services | Claude Desktop token | if Claude Desktop's `local-delegate` input can enter the daemon port. Since 0.40, the correct input is the **bridge** one (`local-delegate desktop-bridge`, written by `install --desktop` on Windows and macOS): it checks if its executable exists and tests **the token read by the bridge**. Claude Desktop does not pass your environment to its MCPs nor expands `${VAR}`, so an input with `${…}` or with the token written as is (in the header or in its `env`) gives `[WARN]` even if the daemon accepts it, and the token is never printed. On Linux, where there is no bridge, the written token gives `[OK]` if the file is yours and only you can read it (`0600`) and no unexpanded `${…}` remains (since 0.47.1, issue #511). A `${VAR}` whose `VAR` has a value in the input's `env` does not count as unexpanded, because `mcp-remote` itself replaces it (the `--header Authorization:${AUTH_HEADER}` form with `env.AUTH_HEADER`, since 0.47.2); one that does not have it continues to warn. For the old `mcp-remote` input: Reads `claude_desktop_config.json` (on Windows, `%APPDATA%\Claude\`), extracts the `Authorization` header from the `mcp-remote` `--header` and **tests that token** against the port, because it is written literally and an old token has the same form as a good one. It never prints it. Without a file, without our input, via stdio or pointing to another machine, `unknown`. It exists because when the token rotates, `install` fixes the other three clients and this one would have remained at `401` silently |
| Backend | llama-swap | installed version vs tested version |
| Backend | llama-server | installed version vs tested version |
| Backend | llama-swap residence | the config used by llama-swap (`--config`, if not `LLAMASWAP_CONFIG` from this shell, if not what the daemon says): `[ OK ]` with "no resident" (recommended); with a resident chosen with `--pin`, also `[ OK ]`, and reports the VRAM it retains; `warn` if there is a `persistent` group with a TTL greater than 0, because `persistent` does not keep it loaded. Also check the [affinity](Tools.en.md#affinity-using-the-loaded-model) cells: `warn` ("no base affinity") if the config points to another GGUF under the same id on this machine, if the role model changed due to a variable, or if another part of the fingerprint differs (`-ncmoe`, context, size, prompt), as long as some role uses that model; on **another machine**, where the measured GGUFs do not exist, it states it in the details ("inert affinity here") without `[WARN]` |
| Backend | daemon turn | whether the daemon distributes the backend by turn among colliding models and, if not, why (without `LLAMASWAP_CONFIG`, `matrix`, remote backend…). It asks the daemon; if it doesn't answer, it reads this shell's config and says so. Additionally, the **remote turn** (PC+Mac): with the backend on another machine, if that machine's daemon accepts this one's credential (`ok`; `warn` if there is a misconfigured daemon of ours, or with an explicit `LOCAL_DELEGATE_TURN_URL` that does not respond; with `auto`, a private backend that does not respond as a daemon is noted with the hint `LOCAL_DELEGATE_TURN_URL=off`; nothing with `off` nor towards a public host; `warn` with `http://` towards a host that is not private). On the backend machine (with the daemon answering), a note if its daemon has no secret for `/api/turn/` (normal with a single machine: does not change the verdict) and, if it does, `warn` with models whose names contain `:`, `/` or another character that the endpoint removes (they would go without a turn). The test is a `release` of a lease that does not exist. See [Remote backend](Remote-backend.en.md#common-pcmac-turn) |

Four states, and the difference between the last two matters:

| State | Means | Counts towards the exit code |
|---|---|---|
| `[ OK ]` | is present and as it should be | no |
| `[WARN]` | is present, but not as it should be (old version, manual entry, hooks from a previous installation) | yes |
| `[FALT]` | is truly missing, and the line below says which command fixes it | yes |
| `[ -- ]` | **could not be checked**: the client is not installed, permissions are missing, there is no network, or the backend responds with `401` (it is up, but the credential is missing in this environment) | no |

`[ -- ]` is never `[FALT]` on purpose: if an unreadable file or a missing client were reported as "missing", a subsequent automatic fix would overwrite configuration that is not ours. The exit code is **0** without warnings and **1** with at least one.

Of the forty-five checks, **"published version" is the only one that queries PyPI**, with a two-second timeout and degrading to `[ -- ]` if there is no network. And it does so **only in `doctor`**: neither the `install` report nor the internal diagnosis of `update` go out to the internet for it —the former because installing some hooks is no reason to do so, and the latter because it already asks for the version on its own and it would be querying the same thing twice—.
