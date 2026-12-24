"""`hook classify`'s answer, in a module that imports nothing of the hook machinery.

`hook_entry` (the CLI and the daemon's `POST /api/hook/classify`) and `codex_reads` (the Codex read
hook) both need it. It lives here so that `codex_reads` does not import `hook_entry`, which imports
`codex_hooks`, which imports `codex_reads`: that cycle is what CodeQL's `py/cyclic-import` flagged.
`hook_entry.classify_text` stays, as a lazy wrapper of this one.
"""

from __future__ import annotations


def classify_text(payload: object, environ, *, policy: bool = True) -> str:
    """La respuesta de `hook classify`, el JSON tal cual sale por stdout (sin el salto final).

    La única implementación: la usan el CLI (con `os.environ`) y el endpoint del daemon
    `POST /api/hook/classify` (con el entorno que manda el mod, `CLASSIFY_ENV`). No lee
    `os.environ` cuando le pasan otro entorno ni lo toca: el daemon atiende peticiones a la vez.
    Importa el clasificador como módulo del paquete, sin tocar `sys.path` (en el daemon, el
    `sys.path` es de todos).

    A call the policy denies (REQ-019, `policy_gate`) also carries `"policy": {"deny": message}`: a
    mod that answers a read by itself keeps the `PreToolUse` hooks from running, so it has to know.
    ``policy=False`` is for a caller that already asked the gate.
    """
    import json

    from . import read_switch
    from .resources.hooks import hook_common, policy_gate, read_classifier

    if not isinstance(payload, dict):
        payload = {}
    if read_switch.enabled(environ=environ):
        state = hook_common.block_state(environ)
    else:
        state = "inactive"
    if state == "on" and hook_common.backend_down(environ):
        # Corte por backend inalcanzable (issue #436): el mod de lectura solo actúa con `on`, así
        # que con este valor deja pasar la lectura sin resumir ni avisar, igual que con el bloqueo
        # apagado. Sin tocar el mod: la condición vive aquí, en una sola implementación.
        state = "backend_down"
    answer = read_classifier.classify(payload, state, environ)
    if policy and isinstance(payload.get("tool_input"), dict):
        verdict = policy_gate.check(payload, origin="claude-mod", environ=environ)
        if verdict and "deny" in verdict:
            answer["policy"] = verdict
    return json.dumps(answer, ensure_ascii=False)
