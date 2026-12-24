"""checks_extensions.py — what the `doctor` check of the extensions says (REQ-017).

Like `checks_plugin`, it never builds a `Result` nor imports `checks`, which imports this module
(CodeQL `py/cyclic-import`): `extensions_state` returns the three fields of one.
"""

from __future__ import annotations

from . import extensions, i18n

# The values of `checks.OK`, `checks.MISSING` and `checks.WARN`; a test keeps them the same.
_OK = "ok"
_MISSING = "missing"
_WARN = "warn"


def extensions_state(port_token: str) -> tuple[str, str, str]:
    """`(status, detail, fix_hint)`: every installed extension with its version and state.

    An error if any did not load: until it is fixed the port asks for a credential and a policy
    file blocks. A warning if a hook failed in this process, or if the gate is up with no port
    token, since then the CLI, the panel and the mod of this machine cannot get in.
    """
    loaded = extensions.load()
    if not loaded.extensions:
        return _OK, i18n.t("extensions.check.none"), ""
    parts = [
        i18n.t(
            "extensions.check.ok" if e["ok"] else "extensions.check.broken",
            name=e["name"],
            version=e["version"] or "?",
            error=e["error"] or "",
        )
        for e in loaded.extensions
    ]
    failures = loaded.failure_rows()
    parts += [i18n.t("extensions.check.failure", **row) for row in failures]
    detail = "; ".join(parts)
    if loaded.broken:
        hint = i18n.t("extensions.check.hint.broken", extensions=", ".join(loaded.broken))
        return _MISSING, detail, hint
    if loaded.gate_required and not port_token:
        return _WARN, detail, i18n.t("extensions.check.hint.no_port_token")
    return (_WARN if failures else _OK), detail, ""
