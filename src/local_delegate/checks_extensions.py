"""checks_extensions.py — what the `doctor` checks of the extensions and of the policy gate say
(REQ-017, REQ-019).

Like `checks_plugin`, it never builds a `Result` nor imports `checks`, which imports this module
(CodeQL `py/cyclic-import`): both functions return the three fields of one.
"""

from __future__ import annotations

from pathlib import Path

from . import config, extensions, i18n, policy_install

# The values of `checks.OK`, `checks.MISSING` and `checks.WARN`; a test keeps them the same.
_OK = "ok"
_MISSING = "missing"
_WARN = "warn"

#: The id of the check of `policy_gate_state`.
GATE_CHECK = "extensions.policy_gate"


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
        if not config.listens_on_loopback(config.WEB_HOST):
            # Beyond loopback the daemon does not even start like this.
            hint = i18n.t("extensions.check.hint.no_port_token_open", host=config.WEB_HOST)
            return _MISSING, detail, hint
        return _WARN, detail, i18n.t("extensions.check.hint.no_port_token")
    return (_WARN if failures else _OK), detail, ""


def policy_gate_state(home: Path) -> tuple[str, str, str]:
    """`(status, detail, fix_hint)`: does every client here ask the policy before a direct read?

    An error, with a policy provider installed or a policy required, if the gate is missing in a
    client, its interpreter is gone or is another install's, Codex has not approved it, or this
    install has no stable interpreter. Also if a policy file above the working directory cannot be
    read; a warning if there is one and nobody evaluates it.
    """
    t = i18n.t
    files = extensions.policy_files(Path.cwd())
    for file in files:
        try:
            extensions._check_policy_file(file)
        except extensions._PolicyFileError as exc:
            detail = t("extensions.gate.policy_file", path=file, cause=exc)
            return _MISSING, detail, t("extensions.gate.hint.policy_file")
    if not policy_install.needed():
        if files:
            detail = t("extensions.gate.unevaluated", path=files[0])
            return _WARN, detail, t("extensions.gate.hint.no_provider")
        return _OK, t("extensions.gate.not_needed"), ""
    clients = policy_install.present_clients(home)
    if not clients:
        return _OK, t("extensions.gate.no_clients"), ""
    python, reason = policy_install.stable_python()
    if python is None:
        return _MISSING, reason or "", t("extensions.gate.hint.python")
    found = policy_install.problems(home, python)
    if not found:
        return _OK, t("extensions.gate.ok", clients=", ".join(clients)), ""
    only_approval = all(by_hand for _client, _problem, by_hand in found)
    hint = t("extensions.gate.hint.approve" if only_approval else "extensions.gate.hint.install")
    return _MISSING, "; ".join(f"{client}: {problem}" for client, problem, _ in found), hint
