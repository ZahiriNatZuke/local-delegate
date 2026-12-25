**English** · [Español](Extensions.md)

# Extensions

An extension is a Python package installed in the same environment as `local-delegate` that adds
behaviour to the daemon, the MCP server and the CLI. Without extensions, everything works as usual.

Extensions run **inside the process** and see the events of every call: install only ones you trust.

## The entry point

The package declares an entry point in the `local_delegate.extensions` group. Its name is the name of
the extension and its value, a `register(registry)` function:

```toml
[project.entry-points."local_delegate.extensions"]
example = "example_extension:register"
```

It is installed in the environment of the tool, and `local-delegate update` keeps it:

```bash
uv tool install "local-delegate-mcp[llamaswap]" --with ./example-extension
```

Each process finds and registers the extensions only once: after installing one, restart the daemon
and the client. `local-delegate doctor` and `local_status` say which ones there are and whether they
loaded.

That name also says where the extension keeps its state: in the `<name>/` folder and the
`<name>.toml` file of the data folder of local-delegate. While the policy gate is needed, the
assistant cannot change or delete them ([Security](Security.en.md)); what the extension keeps
anywhere else does not have that protection.

## `register` and the methods of `Registry`

A complete example, with one method of each kind. `register` can only add things while it runs: doing
it later raises. Everything is synchronous. Hook processes import the module too, so keep heavy
imports inside the functions.

```python
import sys
from fnmatch import fnmatch

from local_delegate.extensions import USER, Denied, Identity, PolicyDecision


def authenticate(token):
    """The identity of a Bearer token, or None if it is not one of this extension's."""
    if token == "example-token":  # a real extension: check your store, in constant time
        return Identity(user="ana", kind=USER)
    return None


def guard(intent):
    """Before a tool runs. intent: tool, path, user, backend, policy and, sometimes, target."""
    if intent["tool"] == "local_translate" and intent["backend"] == "remote":
        raise Denied("translations do not leave this machine")


def sink(event):
    """After every call. event["event"] is "usage", "call" or "policy"."""
    if event["event"] == "policy":
        # To stderr: standard output belongs to the MCP protocol and to the hooks.
        print(f"policy: {event['action']} {event['path']}", file=sys.stderr)


def policy(path, policy_file):
    """What that policy file says about path: a PolicyDecision, or None for no opinion."""
    import tomllib

    rules = tomllib.loads(policy_file.read_text(encoding="utf-8-sig"))
    mode = rules.get("mode", "enforce")
    for pattern in rules.get("block", []):
        if fnmatch(path.name, pattern):
            return PolicyDecision("block", mode, rule=pattern)
    return None


def configure(parser):
    parser.add_argument("name", nargs="?", default="world")


def run(args):
    print(f"hello, {args.name}")
    return 0


def register(registry):
    from fastapi import APIRouter, Request

    from local_delegate.extensions import request_identity

    router = APIRouter()

    @router.get("/api/example/whoami")
    def whoami(request: Request):
        identity = request_identity(request.scope)
        return {"user": identity.user if identity else None}

    registry.add_authenticator(authenticate)
    registry.add_call_guard(guard)
    registry.add_event_sink(sink)
    registry.add_policy_provider(policy)
    registry.add_web_router(router, kinds=("user",))
    registry.add_cli("example", configure, run)
```

| Method | What it does |
|---|---|
| `add_authenticator(fn)` | `fn(token)` recognizes a `Bearer` token of the port. The first answer wins. The `Identity` is of kind `admin`, `user` or `machine` and carries a user, which goes into the usage row. It creates no browser session |
| `add_call_guard(fn)` | `fn(intent)` before every tool. Any exception stops the call; the message of `Denied` is shown to the caller |
| `add_event_sink(fn)` | `fn(event)` afterwards. `Denied` withholds the answer; any other error is counted and stops nothing |
| `add_policy_provider(fn)` | `fn(path, policy_file)` evaluates a policy file (below) |
| `add_web_router(router, kinds=…)` | A FastAPI `APIRouter` in the daemon, for the identity kinds given (`admin` always gets in). A path of the core is still the core's. Its `lifespan` and WebSocket routes are not served |
| `add_cli(name, configure, run)` | The subcommand `local-delegate <name>`: `configure(parser)` and `run(args)`, which returns the exit code. The name is lowercase letters, digits and hyphens (up to 40), cannot be `hook`, and if the core already uses it, the core wins |

An identity that is not `admin` only reaches the routes registered for its kind.

## Fail closed

An installed extension that does not work is not the same as «no extension»:

| Failure | What happens |
|---|---|
| The import or `register` fails, or it registers something invalid | Everything it had registered is dropped, the port requires a credential (even with no `LOCAL_DELEGATE_WEB_TOKEN`), policy files block and `doctor` reports an error |
| An authenticator raises or returns something that is not an identity with a user | The request is rejected and the next one is not asked |
| A guard raises anything | The call does not run |
| An event sink raises `Denied` | The answer is not delivered |
| An event sink raises anything else | It is counted (`doctor`, `local_status`) and the call goes on |
| A policy provider raises | `block` in `enforce` |

## The policy file as the core sees it

`.local-delegate-policy.toml` governs its folder and the ones below. Every one above a path is looked
at, both for the path as written and for the real one (links resolved), and the strictest answer wins:
first `enforce` over `report`, then `block` over `local_only` over `allow`.

The core requires a regular file, valid TOML in UTF-8 and 1 MiB at most; otherwise it blocks. The
format of the rules is up to the extension. The only key the core reads is `mode`, to protect the file
itself: only if every file that governs it says `mode = "report"` may a client change it past the
policy gate. The local-delegate tools never write it.

With the provider above, this file blocks the `.secret.md` files:

```toml
mode = "enforce"
block = ["*.secret.md"]
```

With no provider installed the file blocks nothing, unless the machine carries the «policy required»
marker (a `policy-required` file in the data folder), and then it is denied. `local_only` also
requires the backend to be declared as your own ([Configuration](Configuration.en.md)). The gate of
the clients and its limits are in [Security](Security.en.md).
