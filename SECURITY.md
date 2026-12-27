**English** · [Español](SECURITY.es.md)

# Security policy

## Supported versions

Security patches go to the **latest version published** on PyPI (`local-delegate-mcp`). The project
is in the 0.x series: no branches are kept for previous versions.

| Version | Support |
|---|---|
| latest published `0.x` | ✅ |
| previous ones | ❌ (upgrade) |

## How to report a vulnerability

Use GitHub's
**[Private vulnerability reporting](https://github.com/ZahiriNatZuke/local-delegate/security/advisories/new)**
(*Security* tab → *Report a vulnerability*). Do not open a public issue or a PR with the details of
the flaw.

Include, as far as possible: package version, operating system, backend in use (llama-swap,
Ollama…), relevant configuration **without secrets**, and steps to reproduce.

Expected response: an acknowledgement within a few days and an initial assessment as soon as it can
be reproduced. This project is maintained by one person in their spare time; there is no SLA and no
bounty program.

What the maintainer does in an incident is in the
[incident response plan](docs/trust/incident-response.md). Its times are targets, not commitments.

## Attack surface to keep in mind

`local-delegate` runs on your machine and is not an exposed service, but there are three things worth
keeping in mind when reporting or deploying:

- **File reading.** The tools accept a `path` that the server reads *server-side* — that is exactly
  the mechanism that saves context. If the MCP is reachable by something you do not control, that is
  arbitrary file reading with the user's permissions. Limit the allowed roots with
  `LOCAL_DELEGATE_ALLOWED_DIRS`.
- **Listening ports.** The dashboard and the daemon listen on `127.0.0.1` by default, **without
  authentication**: any program on your machine can use the port. Beyond loopback
  (`LOCAL_DELEGATE_WEB_HOST=0.0.0.0` or another interface) they **refuse to listen without a port
  token**: the daemon says so and exits with status 78, and the dashboard of the stdio mode does not start.
  There is no switch to turn this off. With a token, what is published on the network is a panel
  with your activity, the paths of the delegated files and the tools that read files: limit them
  with `LOCAL_DELEGATE_ALLOWED_DIRS` (`local-delegate doctor` warns when it is empty). Serving the
  panel application by hand with `uvicorn` is not supported: it mounts no port gate. Beyond
  loopback the port speaks plain HTTP, so the token and the session cookie travel in clear: put a
  TLS proxy or a private network (a VPN) in front. The refusal acts when a process starts: a daemon
  of an earlier version keeps listening until it is restarted (`local-delegate update` does it).

  **And `127.0.0.1` is not a guarantee either:** any proxy you put in front publishes it just the
  same without touching that variable — a tunnel, an nginx, a VPN port forward. The port exposes the
  panel **and** the MCP endpoint, and that endpoint runs inside the daemon, that is, **with the
  backend credential already loaded**: whoever reaches it can delegate without having any key.

  **The SDK's anti-DNS-rebinding protection does not help here**, and it is worth saying because it
  is misleading: it rejects with `421` a request whose `Host` is not loopback, but that only stops a
  tricked browser. It is bypassed by sending `Host: 127.0.0.1:9393` by hand — verified.

  **How to close it:** set `LOCAL_DELEGATE_WEB_TOKEN` in the daemon's environment. With that
  variable, the whole port requires the token — the MCP endpoint, the dashboard and `/api/*` — via
  `Authorization: Bearer <token>` or via `Basic` (any user, the token as the password, which is what
  lets you open the panel from a browser). Without the variable nothing changes on loopback,
  so default installations do not break; beyond loopback nothing listens without it. See [Daemon](docs/wiki/Daemon.en.md#port-authentication).

  After signing in once with Basic, the browser receives a **session cookie** and does not ask for
  the token again for a year. There is no server-side state: the cookie carries its expiry signed
  with HMAC-SHA256 using the token as the key, so it cannot be forged or extended without knowing it,
  and **rotating the token invalidates all live sessions**. It is `HttpOnly` and `SameSite=Lax` —
  which here stands in for a CSRF token — and only whoever authenticates with Basic receives it,
  never an MCP client. It exists for security rather than convenience: a protection that asks for the
  secret several times a day ends up being turned off.

  The token **is not written to any configuration file**: `local-delegate install --mcp-mode http
  --web-token-env` leaves the clients referencing the environment variable
  (`${LOCAL_DELEGATE_WEB_TOKEN}` in Claude Code, `bearer_token_env_var` in Codex).
- **Remote backend.** `LOCAL_DELEGATE_BASE_URL` can point to another machine; the delegated content
  travels there. Use HTTPS and a private network (see
  [Remote backend](docs/wiki/Remote-backend.en.md)), never a port open to the internet.

Secrets (`LOCAL_DELEGATE_API_KEY`) are never written to the usage log, to the configuration that
`local-delegate install` generates or to error messages: they are referenced by environment variable.

## Dependencies

The project policy is not to add a direct dependency whose Socket *depscore* falls below **0.7** in
any of its five dimensions. Direct dependencies are kept to a minimum, and that lightness is part of
the case for the package.

### `pywin32`: inherited, not chosen

Since the migration to the `mcp` 2.x SDK, an installation **on Windows** pulls in `pywin32`, which
the SDK declares mandatory for `sys_platform == "win32"`. Its scores are close to the threshold:

| Package | license | maintenance | quality | supplyChain | vulnerability |
|---|---|---|---|---|---|
| `pywin32` 312 | **70** | 100 | 100 | **73** | 100 |

It is documented rather than silenced, with three clarifications:

- **The project did not choose it and does not use it.** No line of `local_delegate` imports it. In
  fact it was avoided on purpose: `_pid_alive` checks processes with `ctypes` precisely so as not to
  depend on it. It comes in through the SDK's tree, underneath.
- **It cannot be avoided without giving up the 2.x SDK.** It is not an optional extra and there is no
  alternative that can be declared from here; excluding it would break the installation of `mcp`
  itself.
- **It only affects Windows.** It is not pulled in on Linux or macOS.

If the SDK made it optional in the future, or its scores fell below the threshold, that is a reason
to reassess the dependency on the SDK, not to accept it silently.

What data leaves your machine, the threat model and how to verify a release are on the
[Security](docs/wiki/Security.en.md) wiki page.
