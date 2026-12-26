**English** · [Español](Home.md)

# local-delegate Wiki

Extended documentation for the MCP `local-delegate`. To get started quickly, go to the
[README](../../README.md).

## Pages

- **[Tools Catalog](Tools.en.md)** — the eleven `local_*` tools: signature, what they return, what model they use, and what happens when the input doesn't fit.
- **[Architecture](Architecture.en.md)** — HTTP daemon/stdio compatibility → OpenAI-compatible endpoint, guardrail, logging, and dashboard.
- **[Shared Daemon](Daemon.en.md)** — a single persistent MCP for Codex, Claude Code, and other clients.
- **[Integration Installation](Integration-install.en.md)** — `install`/`uninstall`: MCP input, hooks, skill, and memory block in CLAUDE.md/AGENTS.md.
- **[Codex: What it has and what it doesn't of the mod](Codex-capabilities.en.md)** — Claude Code matrix ↔ Codex (fixed tools, commandless model, status bar) with its evidence, and direct tools with `--codex-direct-tools`.
- **[Claude Code Plugin Delivery](Claude-plugin.en.md)** — hooks as a plugin, reverting to settings, `install --desktop` (bridge of Claude Desktop chat) and how to undo it.
- **[Configuration](Configuration.en.md)** — complete reference of environment variables.
- **[Language](Language.en.md)** — Spanish or English: precedence, `language.json`, how to choose, and how to re-follow the system.
- **[Backend Versions](Backend-versions.en.md)** — tested versions of llama-server/llama-swap, reference workspace, and `local-delegate doctor`.
- **[Remote Backend Mac → PC](Remote-backend.en.md)** — MCP local on the Mac, authenticated inference on the PC GPU, and the correct `path`.
- **[Local, API, or Rented GPU](Cloud-or-local.en.md)** — when each backend is suitable, what comes out of the machine, where the key goes, how to see the expense, and the battery fidelity method.
- **[Savings & Metrics](Savings-and-metrics.en.md)** — semantics of savings, the web, and APIs.
- **[Publishing](Publishing.en.md)** — release process (PyPI + MCP registry + CI/OIDC).
- **[Repository Configuration](Repo-hardening.en.md)** — protection of `main`, CI, CodeQL, Dependabot, and secret scanning.
- **[Troubleshooting](Troubleshooting.en.md)** — common problems.
- **[Security](Security.en.md)** — what data leaves the machine, threat model, limits of the policy gate and how to verify a release.
- **[Extensions](Extensions.en.md)** — how to add authentication, guards, policies, web routes and subcommands from another package.
- **[Team edition](Team-edition.en.md)** — in development: what the commercial package adds to the MIT core.

## Recipes

- **[llama-swap (RTX 5060 Ti Blackwell)](../recipes/llama-swap-blackwell.md)**
- **[Ollama](../recipes/ollama.md)**
- **[Claude Code Integration](../recipes/claude-code-integration.md)** (subagents + skill)
- **[Remote Backend Technical Recipe](../recipes/remote-backend.md)** (canary, rollback, and full remote MCP alternative)
- **[llama-swap · groups](../recipes/llama-swap-groups.md)** and **[llama-swap · vision](../recipes/llama-swap-vision.md)**
- **[Claude Code Hooks](../recipes/claude-code-hooks.md)**

## Menu

The sidebar of the published wiki is in [_Sidebar](_Sidebar.en.md) and repeats the list above.
