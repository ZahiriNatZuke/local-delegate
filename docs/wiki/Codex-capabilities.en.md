**English** · [Español](Codex-capabilities.md)

# Codex: what it has and what it lacks from the Claude Code mod

The Claude Code plugin brings a **mod**: JavaScript code that runs inside Claude Code and provides
fixed tools, model-less commands, and a state band. Codex does not load that mod (it rejects the
entire plugin's `hooks/hooks.json`, #668) nor does it have an equivalent engine: in Codex,
`tool.describe`, `command.run`, and `ui.render` do not exist. This page states, surface by surface, what is
in Codex, what local-delegate uses, and what it was verified with.

Measured version: **Codex CLI 0.169.0** (`openai/codex`, tag `rust-v0.169.0`; code
paths are relative to `codex-rs/`). Codex Desktop was not tested: it shares the `core` that assembles the
model input, but no row is considered valid in Desktop.

## How to read the statuses

- **implemented**: there is our code that writes it or performs it.
- **configured**: `install` leaves the configuration; Codex accepts it upon loading.
- **loaded**: verified that Codex loads it at runtime (it is not enough for the file
  to exist).
- **tested**: the effect in real Codex has been verified, with the indicated test.
- **not available**: Codex does not offer the surface; the closest alternative is provided.

## The Matrix

| Surface | In Claude Code | In Codex 0.169.0 | Status in Codex | Evidence |
| --- | --- | --- | --- | --- |
| MCP Server | entry in `~/.claude.json` | `[mcp_servers.local-delegate]` in `~/.codex/config.toml` | implemented, configured, loaded | `install.codex_mcp_block`; `doctor` (`scaffold.mcp_codex`); Codex starts the server and, with direct tools, puts them in the model input (`codex debug prompt-input`, below); without them, they remain behind `tool_search` |
| Instructions | block in `CLAUDE.md` and skill | block in `~/.codex/AGENTS.md` | implemented, configured | `install`, `memory` component |
| Hooks | plugin `local-delegate@local-delegate` | `~/.codex/hooks.json`: four hooks, `UserPromptSubmit` (`codex-prompt`), `SubagentStart` (`codex-subagent-start`) and two `PreToolUse` hooks (`codex-tool-guard` on shell, `apply_patch` and MCP reads; `codex-mcp-call` on local-delegate tools) | implemented, configured (run only after approving them in `/hooks`), loaded and tested (since 0.55.0, #718: Codex CLI 0.171 on Windows dispatches all four) | [Codex Hooks](Integration-install.en.md#codex-hooks), `codex_hooks.SPECS`; `doctor` says how many are approved and when it dispatched each one |
| Pinned Tools | `mod/pinned-tools.js`: the tools in `pinned_tools` (empty by default) with `isDeferred: false` | `omit_tools_from = ["deferred"]` in the server table; **all** server tools, not one by one | implemented (optional), configured, loaded (`codex debug prompt-input`); the effect in a real session is left for live testing | see [Direct tools](#direct-tools-instead-of-tool_search) |
| Model-less Commands | `mod/commands.js`: `/local-summarize`, `/local-commit`, `/local-lint` | no user slash commands; only `!command` (shell without model turn) | not available | see [Model-less Commands](#model-less-commands) |
| Status Bar | `mod/status.js`: `ui.render` over the prompt | `/statusline` and `tui.status_line`: list of fixed Codex fields | not available | see [Status Bar](#status-bar) |
| Savings Panel | daemon web panel | the same web panel (`http://127.0.0.1:9393/`) | implemented (not client-dependent) | [Savings & metrics](Savings-and-metrics.en.md) |
| Session Attribution | hook `record_call.py` (`PreToolUse`) | `_meta` of each MCP call (`callId`, `sessionId`) plus the `codex-mcp-call` hook note (`PreToolUse`) | implemented, configured (since 0.53.0), tested with Codex CLI 0.171 on Windows (0.55.0) | #669; [Codex Hooks](Integration-install.en.md#codex-hooks) ("Global telemetry and session attribution"); [Savings & metrics](Savings-and-metrics.en.md#codex-delegations) |
| Auto-read and Write Guard | read mod and read hooks | hook `codex-tool-guard` (`PreToolUse` with `permissionDecision: "deny"`) on shell, `apply_patch` and MCP reads | implemented, configured (since 0.53.0), tested with the sentinel in Codex CLI 0.171 on Windows (0.55.0: entire read summarized, shell write rejected until a literal segment is read, #724) | #670; [Read summary and write guard](Integration-install.en.md#summary-of-readings-and-write-guard-in-codex) |

## Direct tools instead of `tool_search`

**What happens if you do nothing.** Codex puts all MCP tools behind `tool_search` when the model knows how to search (`core/src/tools/spec_plan.rs`, `apply_mcp_tool_exposure_policy`), and all models in its catalog know how (`codex debug models`: `supports_search_tool: true` in all). It is the same problem that the mod solves in Claude Code: the model rarely searches for a tool it cannot see.

**The native alternative.** An MCP server's table supports `omit_tools_from` (`config/src/mcp_types.rs`, `RawMcpServerConfig`; also in `core/config.schema.json`). With `["deferred"]`, the tools from that server go into the model's initial list. It is **per server**: Codex does not allow setting a single loose tool (the per-tool table only supports `approval_mode` and `output_token_limit`), so all eleven are included.

**How much it costs.** Measured with `codex debug prompt-input` and this repo's server, with the table written by `install`: the model input goes from 83,891 to 99,691 bytes, about 15.8 KB (on the order of 4,000 tokens) per turn.
That is why it is **off by default** and must be turned on manually:

```bash
local-delegate install --clients codex --codex-direct-tools     # turn on
local-delegate install --clients codex --no-codex-direct-tools  # turn off
```

`--codex-direct-tools` adds `"deferred"` to the list (or creates it); `--no-codex-direct-tools` removes only `"deferred"` and leaves everything else you might have put (a list that becomes empty disappears). Without either, `install` and `update` keep the list as is, including one written by hand across several lines (the end-of-line comment is lost, as with deadlines). If the flag cannot take effect (Codex is not among the clients, `--no-mcp`, or an entry of yours that you decide not to replace), `install` reports it. `local-delegate doctor` shows it in the Codex MCP entry line ("direct tools without tool_search"): it says what the table requests, not what Codex did (see the limit below). Open a new Codex session after changing it.

**Known limit.** With Codex's `code_mode_only_strict_3p_tools` function turned on, Codex ignores `omit_tools_from` (`spec_plan.rs`, it logs it and leaves the tools deferred).

**How to check it yourself (without wasting turns).** `codex debug prompt-input` assembles the model input without calling it. The `-c …required=true` only makes it wait for the server to start (without it, it might capture the input before the tools arrive) and does not change your `config.toml`:

```powershell
codex debug prompt-input -c 'mcp_servers.local-delegate.required=true' "hola" |
  Select-String -Pattern '### `mcp__local_delegate__local_' -AllMatches |
  ForEach-Object { $_.Matches.Count } | Measure-Object -Sum
```

With the option on, it outputs 11 (`mcp__local_delegate__local_summarize`, …); off, 0. This same recipe was executed here with the table written by `install` in a temporary `CODEX_HOME`: 11 and 0.

## Model-less commands

**What is in Codex.** Codex slash commands are an internal list (`tui/src/slash_command.rs`, `built_in_slash_commands`): there is no way to register your own. In 0.169.0, there are also no custom prompts (`~/.codex/prompts`): no loader remains in `tui` or `core`. Skills are invoked by mention and **consume a model turn**: they are not a direct command.

**The only model-less thing.** Shell mode: a line starting with `!` runs the command locally, without opening a model turn (`tui/src/bottom_pane/chat_composer.rs`; `core/src/tasks/user_shell.rs`) and leaves its output in the history as a user message (`core/src/context/user_shell_command.rs`), which the model reads in the following turn. It runs **without a sandbox**.

**What is missing to use it.** local-delegate does not yet have a CLI subcommand that calls `local_summarize`, `local_commit_msg`, or `local_lint_summary` (the mod commands call the tool via Claude Code's MCP). Today, via `!`, only what the CLI already does without a model works, for example `!local-delegate doctor` to see the backend status. This remains as follow-up.

## Status bar

**What is in Codex.** `/statusline` and the `tui.status_line` key in `config.toml` select and order fields from a fixed Codex list (`tui/src/bottom_pane/status_line_setup.rs`, `StatusLineItem`: model, directory, branch, used context, limits, tokens…). There is no field for external commands or free text; `terminal_title` has the same limit. Therefore, there is no supported way to show the backend status, ongoing delegation, or savings in the Codex bar.

**Alternatives.** The daemon's web panel (`http://127.0.0.1:9393/`) provides savings and delegations, shared between clients and not per Codex session; `!local-delegate doctor` provides the backend status when requested. Neither is an integrated band.

## Pending live tests (to be performed by the user)

1. With the branch installed (`uv tool install --force --no-cache <checkout>`), run
   `local-delegate install --clients codex --codex-direct-tools` and open a new Codex session.
2. Ask for something mechanical ("summarize this file in five bullet points") and see if the model calls
   `local_summarize` without passing through `tool_search` first.
3. `local-delegate doctor`: the Codex MCP entry line says "direct tools".
4. Revert: `local-delegate install --clients codex --no-codex-direct-tools`.
5. Codex Desktop: repeat point 2 in the app; until then, no row applies to Desktop.
