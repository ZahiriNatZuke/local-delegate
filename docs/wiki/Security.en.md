**English** · [Español](Security.md)

# Security

What data leaves your machine when you use `local-delegate`, what the project protects, what it does
not protect and how to check what you install. Each statement names the module that implements it;
paths are relative to `src/local_delegate/` unless stated otherwise.

## What leaves the machine and what does not

```mermaid
flowchart LR
  subgraph machine["Your machine"]
    client["Client: Claude Code, Codex"]
    hooks["Hooks and mod"]
    mcp["local-delegate MCP (stdio or daemon)"]
    files[("Files")]
    log[("Usage log")]
    panel["Web panel on 127.0.0.1"]
  end
  backend["Backend: local llama-swap or another one you configure"]
  provider["Model provider of your client"]

  client -->|events of each call| hooks
  client -->|tool call| mcp
  hooks -->|check that it answers| backend
  mcp -->|reads path| files
  mcp -->|text or image to process| backend
  mcp -->|result| client
  client -->|conversation context| provider
  mcp -->|one row per call| log
  log --> panel
```

The backend can be inside or outside your machine: `LOCAL_DELEGATE_BASE_URL` decides it (default
`http://127.0.0.1:9292/v1`, in `config.py`).

| Flow | What travels | Module |
| --- | --- | --- |
| Client → hooks and mod | The call the client is about to make (tool, paths, shell command). Processed on your machine | `hook_entry.py`, `codex_hooks.py`, `resources/hooks/`, `resources/claude-plugin/` |
| Hooks → backend | A `GET /models` request, with the backend key if there is one, to see whether it answers. No content | `resources/hooks/hook_common.py:_probe` |
| Client → MCP | The tool arguments: text or a path | `server.py` |
| MCP → files | With `path`, the server reads the file; its content does not go through the client | `server.py:_read_input`, `server.py:_check_path` |
| **MCP → backend** | **The content to process** (text, file chunks or image) and the instructions | `server.py:_post_chat_once` |
| MCP → client | The local model's answer. **It enters the conversation**, so your client's model provider receives it | `server.py` |
| MCP → usage log | One row per call, without the input text or the answer | `server.py:_log_event` |
| Log → panel | The panel reads the log and shows it | `web/metrics.py` |

### If the backend is remote

If `LOCAL_DELEGATE_BASE_URL` points to another machine or to a paid API, **the delegated content
travels there** and is subject to whatever that service does with it.

- The backend key is stored bound to the host it was configured for (`keychain.py`).
- Requests that carry content to the backend do not use the environment proxy (`server.py`,
  `trust_env=False`).
- OpenRouter is asked by default not to retain or collect data (`config.py:provider_preferences`);
  `LOCAL_DELEGATE_PROVIDER_PREFS=off` removes it. Honouring it is up to the provider.
- Your machine name is sent to a llama-swap, not to paid APIs (`config.py:backend_headers`).
- The program does not force HTTPS: use HTTPS or a private network (see
  [Remote backend](Remote-backend.en.md)).
- On a machine that uses another machine's backend, the shared turn sends that machine's daemon the
  host name, tool, model, role and sizes, not the content (`remote_turn.py`).
- If you configure the client to use a daemon on another machine, the arguments of each call travel
  to that daemon and `path` files are read there.

### Other outbound connections

| When | Destination | Module |
| --- | --- | --- |
| `doctor` and `update`, to know whether there is a new version | `pypi.org` | `update.py`, `checks.py` |
| `doctor --online` | `api.github.com` | `probes.py` |
| `setup`, when downloading the engine and models | `github.com`, `huggingface.co` | `setup.py`, `resources/setup/profiles.json` |
| `install --provider`, to check the catalog | The provider you choose | `providers.py` |

We found no code that sends telemetry or analytics to the project's author.

### What stays on your machine

- **Usage log** (`usage-YYYYMM.jsonl`, in the user data folder or wherever `LOCAL_DELEGATE_LOG` /
  `LOCAL_DELEGATE_LOG_DIR` say): date, tool, model, sizes, duration, **file path**, backend host,
  machine name and client. It does not store the text or the answer. `local-delegate` does not delete
  these files on its own. See [Configuration](Configuration.en.md).
- **Hook telemetry**: off unless you set `LD_HOOK_TELEMETRY_LOG`
  (`resources/hooks/hook_common.py`).
- **Dump of intermediate results**: off unless you set `LOCAL_DELEGATE_DUMP_CHUNK_NOTES`. **This one
  does contain text generated** from your files (`server.py:_dump_chunk_notes`).
- To attribute each call, the program reads client transcripts locally (`attribution.py`).

The backend (llama-swap or other) may keep its own logs; this project does not control them.
Extensions installed as Python packages run inside the process and receive the events of each call
(`extensions.py`): install only the ones you trust.

## Threat model

**What it protects**

- **Credentials and system startup against the tools.** A malicious instruction hidden in a document
  could ask a tool to read a key or write a startup script. Reading and writing known credential
  stores, `.env` files and Windows network paths is always refused, as is writing to startup folders
  and to configuration files that run code (`resources/hooks/path_rules.py`, `path_guard.py`). You
  can add paths with `LOCAL_DELEGATE_DENY_PATHS` and limit the tools to some folders with
  `LOCAL_DELEGATE_ALLOWED_DIRS`.
- **The daemon and panel port.** It listens on `127.0.0.1` by default, rejects requests with a
  foreign `Host` or `Origin` (`web/host_guard.py`) and always requires the token
  (`web/auth.py`). The CLI, the bridge and the hooks send it to nobody who does not prove to have it
  already (`port_identity.py`). See [Daemon](Daemon.en.md).
- **The backend key.** It is not sent to a host other than the configured one (`keychain.py`,
  `providers.py:SameOriginRedirect`).

**Against whom**: untrusted content that tries to steer the assistant, web pages that try to reach a
local service and common configuration mistakes.

**What it does not try to protect against**

- Someone who already runs code as your user, or an assistant determined to get around the barriers
  with another program.
- With `LOCAL_DELEGATE_ALLOWED_DIRS` empty (the default), the tools can read any file your user can
  read that is not on the protected list.
- The port always requires a token, but a program that runs as your user can read it from the system
  store, just like your clients do.
- Claude Code itself sends the header that `local-delegate token --header` gives it, without checking
  first who holds the port: with the daemon stopped, another user of the machine who took it would
  receive it.
- With the port published and `LOCAL_DELEGATE_ALLOWED_DIRS` empty, whoever has the token reads
  through the tools any file that is not on the protected list: `doctor` warns about it.
- Serving the panel application by hand with `uvicorn` is not supported: it mounts no port gate.
- The protected list applies to the `local-delegate` tools, not to the client's own tools.
- Hiding values that look like secrets in the answers is best effort and does not affect what is
  sent to the backend (`secrets_mask.py`).
- The local model can be wrong: review what matters.

## The policy gate and its limits

A `.local-delegate-policy.toml` file marks which paths are blocked (`block`) or may only go to your
own backend (`local_only`). **The package ships no policy evaluator**: it takes an extension that
evaluates them. Without one, the file blocks nothing, unless policy is marked as required on the
machine, in which case the call is denied (`extensions.py`). In `report` mode the event is recorded
and nothing is blocked.

The gate is a Claude Code and Codex hook that consults the policy before the assistant reads a file
(`resources/hooks/policy_gate.py`, `policy_install.py`). `install` and `update` put it in; in Codex
you also have to approve it in `/hooks`. `local-delegate doctor` warns if it is missing.

**What it covers, checked in `tests/test_policy_gate.py`, `tests/test_policy_gate_escapes.py` and
`tests/test_policy_paths.py`**

- `Read`, `NotebookEdit` and the commands of `Monitor`, besides those of `Bash` and `PowerShell`.
- `Edit` and `Write` on the policy file itself, also through a link or another name of the same file
  (a hard link). Also, `Edit` on a blocked file is treated as a read.
- Shell commands that name the file (`policy_paths.py`): several files and pipes, redirections, `cd`,
  `$(…)`, wildcards and braces, wrappers with options (`env -i`, `sudo -u`, `timeout`), `eval`,
  `xargs`, `find -delete` or `-exec`, `bash -c`, `cmd /c`, `pwsh -c`, `git rm` and `[IO.File]`. With a
  command the gate does not know, every word that is a file counts as a read, and as a write if it
  names the policy.
- Writing, moving, replacing or deleting the policy in those same forms, including copying another
  one over it (`cp other/.local-delegate-policy.toml .`) and `2>`, `>|` or `&>`.
- Making a link to a file that is under a policy in `enforce`, whether or not it may be read.
- In Claude Code, the tools of other MCP servers: every path in their arguments counts as a read, and
  as a write if it names the policy. In Codex, only those whose name says that they read.
- In Codex, also `apply_patch` on the policy and variables with a value written in the same command.
- With an evaluator installed or a required policy, the assistant cannot change or delete the
  "required policy" marker, the `settings.json` and `settings.local.json` files of a `.claude` folder,
  or `hooks.json` and `config.toml` of a `.codex` folder. `install` and `update` do write them, and so
  can a person.
- In that same case it cannot change or delete what an installed extension keeps in the data folder
  either: the `<name>/` folder and the `<name>.toml` file, by the name of its entry point (its role,
  its audit log). It can read them, and `local_boilerplate` refuses to write them.
- Nor can it, then, move, rename or delete the data folder or a folder that holds it, write or copy
  over the data folder, or make a link to any of them; creating it and reading it is allowed. That
  also counts when the command takes the folder from somewhere else (a pipe, a loop, a variable set
  in the same command) and when it writes it with a system variable (`$HOME`, `$env:LOCALAPPDATA`).
  Nor can it extract an archive, edit in bulk or delete what another command lists when that reaches
  the data folder, or run inside it something that writes where it is (`git reset`, a program the gate
  does not know). A `find -name` whose pattern cannot match anything protected does go through.
- With a policy in use, a command whose program or path cannot be known without running it is denied
  (`$x file`, `eval "$x"`, `Remove-Item @options`). What can be resolved is resolved first: the
  variables set in the same command, those of the system, `$(which x)` and the launchers
  (`Start-Process`, `iex`, `bash -c`).

**What happens if the gate breaks**

- If the evaluation fails (extension error, unreadable policy file, time budget spent) or the command
  exceeds the limits of the analysis (more than 200 files in a wildcard, too many folders or nested
  commands), the call is denied when there is a policy in sight.
- If there is an evaluator installed or policy is required, a command that could not be analysed whole
  is denied wherever it is, unless what is missing is only a read; so is one that arrives encoded
  (`-EncodedCommand`). If neither is the case, a spent time budget or a folder that cannot be looked
  into denies nothing.
- If the gate itself fails (a broken import, no memory), the call is denied with a fixed message. In
  Codex, only if the session folder is under a policy.
- If the registered interpreter no longer exists, the package does not get to load or the client cuts
  the hook for time, **the call goes through**. `doctor` reports an error if the interpreter or the
  gate is missing, or if `disableAllHooks` is on in the settings of the person or of the project.

**What it does not cover**

- The `Grep` tool.
- The policy governs reading: writing with `Write` into a blocked path is not prevented, unless it
  is the policy file.
- An argument with a variable that cannot be resolved without running the command (`cat "$F"`); the
  ones the command itself sets and those of the system that lead to the personal folder and the data
  folder are resolved.
- Whatever a program opens or writes by itself: the ones with a language of their own (`python -c`, a
  script, `sed` with its `w` command, `awk`), `git show` and the like, a list of files kept in another
  file, and another machine or a container (`ssh`, `docker run`).
- Recursive commands over a folder. In a repo with a policy, `git clean -fdx`, `git checkout .` or
  `git stash -u` may take away a policy file without naming it.
- A hard link that already existed: it is another name of the same file.
- In Codex, the tools of other MCP servers that do not read according to their name.
- opencode.

**What `local_only` requires.** The local-delegate tools only process that file if somebody declared
the backend as their own: `LOCAL_DELEGATE_BACKEND_KIND=llama-swap`, or
`LOCAL_DELEGATE_BACKEND_ORIGIN=local` with the backend on this same machine. What is deduced from the
address is not enough, because a local proxy may forward to a paid API, and with
`LOCAL_DELEGATE_BACKEND_ORIGIN=remote` it is always denied (`server.py`,
`tests/test_extension_policy.py`). It is your declaration: the program does not check where that
backend forwards to.

The gate analyses commands: it reduces accidents and direct commands, but it does not isolate the
system, and whoever wants to get around it with a program of their own can. In a team installation
what gives them away is the server, which follows the audit chain of each machine. For files that must
never be read, use operating system permissions or a separate account.

## Vulnerability disclosure

The full policy is in
[`SECURITY.md`](https://github.com/ZahiriNatZuke/local-delegate/blob/main/SECURITY.md)
([Spanish](https://github.com/ZahiriNatZuke/local-delegate/blob/main/SECURITY.es.md)). In short:

- Only the latest published version gets patches.
- Report through
  [Private vulnerability reporting](https://github.com/ZahiriNatZuke/local-delegate/security/advisories/new),
  not in a public issue.
- The project is maintained by one person in their spare time: there is no SLA or bounty program.

## How to verify a release

Since 0.58.0, `publish.yml` publishes with each release a CycloneDX 1.5 SBOM of the runtime
dependencies (attached to the GitHub Release as `local-delegate-mcp-X.Y.Z.cdx.json`) and signed
attestations over the wheel and the sdist: build provenance and the SBOM. From 0.59.0 there is also an
SBOM of the web panel that travels inside the wheel (`local-delegate-mcp-panel-X.Y.Z.cdx.json`), signed
too: its npm packages, Chart.js and the font.

Download the file from PyPI (those of the GitHub Release are the same only from 0.59.0) and check it with the GitHub CLI:

```bash
gh attestation verify local_delegate_mcp-X.Y.Z-py3-none-any.whl --repo ZahiriNatZuke/local-delegate
gh attestation verify local_delegate_mcp-X.Y.Z-py3-none-any.whl --repo ZahiriNatZuke/local-delegate \
  --predicate-type https://cyclonedx.org/bom
```

The attestation proves that the file came out of that workflow in this repository; it does not say
the code is free of defects. See [Publishing](Publishing.en.md).
