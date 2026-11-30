#!/usr/bin/env python3
"""Hook PreToolUse (matcher: Bash|PowerShell) para local-delegate.

Existe porque cerrar un camino no cierra los de al lado. El hook de `Read` puede bloquear la
lectura completa de un documento grande, pero `cat informe.md` hace exactamente lo mismo y no
pasa por ahí: la conducta se mueve al comando de shell, la adopción medida sube y no se ahorra un
solo token. La regla se declara sobre la **superficie de lectura**, no sobre una tool.

**Falso negativo antes que falso positivo.** Solo se bloquean formas simples e inequívocas de
volcar un fichero entero: `cat X`, `more X`, `Get-Content X` y, en PowerShell, `type X` y `gc X`.
Cualquier otra cosa —una tubería, una redirección, dos comandos encadenados, una sustitución,
varios ficheros, un flag, o `head X`, que solo saca diez líneas— **no se bloquea**, y se registra
con su vía y su alcance para tener el denominador. Bloquear un comando mal parseado no es un
consejo malo: es impedir algo que el usuario pidió, y se apaga el primer día.

Qué lee cada comando lo decide `read_classifier.py` (REQ-019), el mismo módulo que usa el mod de
lectura de la entrega por plugin: este hook no lleva reglas de lectura propias.

Se apaga igual que el de lectura: `LD_HOOK_READ_BLOCK=0`, un backend que no responde, o el
interruptor general `LD_HOOK_ENABLED=0`. Sin dependencias (stdlib únicamente).
"""

from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path

import read_classifier
from hook_common import (
    MOD_NO_BLOCK_NOTE,
    already_recorded,
    backend_available,
    backend_down,
    block_state,
    context_of,
    cooled_model,
    deny,
    emit,
    hook_text,
    local_tools_absent,
    mod_decision_fields,
    mod_record_id,
    new_id,
    path_digest,
    record,
    record_block,
    summary_model,
    utf8_stdio,
)
from suggest_delegate_read import (
    PROSE_EXTENSIONS,
    block_on,
    extension_of,
    is_enabled,
    step_aside_for_read_mod,
)

# --- Sugerencia para tests y lint (T22, REQ-023) ----------------------------------------------
#
# Solo comandos conocidos y solo una línea. Como el hook corre ANTES del comando, no sabe cuánto
# sacará: lo que se decide aquí es si Claude Code ya guardaría en fichero una salida grande. Su
# umbral es `bashOutputMaxChars` (por defecto 30000); con 8000 o menos ya la guarda y avisar sería
# repetir. Un comando que redirige a fichero o pasa por `tee` ya hizo lo que se sugiere.

#: Un comando de tests o de lint que se sugiere volcar a fichero.
DUMP_HINT_TOOLS = frozenset({"pytest", "jest", "ruff", "eslint", "tsc"})
DUMP_HINT_PAIRS = frozenset({("cargo", "test"), ("go", "test")})
#: Si Claude Code guarda la salida a partir de este umbral (o menos), la sugerencia sobra.
CLAUDE_STORES_OUTPUT_AT = 8000
DEFAULT_OUTPUT_MAX_CHARS = 30000

_SEPARATORS = re.compile(r"&&|\|\||;|\||\r?\n")
_ASSIGNMENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")
#: Envoltorios que no cambian cuál es el comando: se saltan para ver el de verdad.
_WRAPPERS = frozenset(
    {"uv", "run", "npx", "pnpm", "exec", "dlx", "poetry", "time", "env", "bun", "bunx", "yarn"}
)


def _command_words(segment: str) -> list[str]:
    words: list[str] = []
    for raw in segment.split():
        word = raw.strip("\"'")
        base = os.path.basename(word.replace("\\", "/")).lower()
        for suffix in (".exe", ".cmd", ".ps1"):
            base = base.removesuffix(suffix)
        words.append(base)
    return words


def known_test_or_lint(command: str) -> bool:
    """¿Algún tramo del comando arranca (tras envoltorios) con un comando de tests o lint conocido?"""
    for segment in _SEPARATORS.split(command):
        words = [w for w in _command_words(segment) if w and not _ASSIGNMENT.match(w)]
        index = 0
        while index < len(words):
            word = words[index]
            if word in _WRAPPERS or word in {"-m", "bash", "sh"} or word.endswith(".sh"):
                index += 1
            elif word in {"python", "python3", "py"} and words[index + 1 : index + 2] == ["-m"]:
                index += 2
            else:
                break
        head = words[index : index + 2]
        if head and (head[0] in DUMP_HINT_TOOLS or tuple(head) in DUMP_HINT_PAIRS):
            return True
    return False


def already_to_a_file(command: str) -> bool:
    """El comando ya manda la salida a un fichero (redirección o `tee`): no hay nada que sugerir."""
    return ">" in command or bool(re.search(r"(^|[\s|])tee(\s|$)", command))


def _settings_files(cwd: str) -> list[Path]:
    base = os.environ.get("CLAUDE_CONFIG_DIR") or os.path.join(os.path.expanduser("~"), ".claude")
    files = [Path(base) / "settings.json"]
    if cwd:
        folder = Path(cwd) / ".claude"
        files += [folder / "settings.json", folder / "settings.local.json"]
    return files


def output_max_chars(cwd: str) -> int:
    """`bashOutputMaxChars` vigente (el último fichero que lo fija gana); el de Claude Code si ninguno."""
    override = os.environ.get("LD_HOOK_BASH_OUTPUT_MAX_CHARS")
    if override:
        try:
            return int(override)
        except ValueError:
            pass
    value = DEFAULT_OUTPUT_MAX_CHARS
    for path in _settings_files(cwd):
        try:
            if path.stat().st_size > 1024 * 1024:
                continue
            found = json.loads(path.read_text(encoding="utf-8")).get("bashOutputMaxChars")
        except (OSError, ValueError, AttributeError):
            continue
        if isinstance(found, int) and not isinstance(found, bool):
            value = found
    return value


def dump_hint(command: str, cwd: str) -> str | None:
    """La sugerencia de una línea para este comando, o None si no corresponde."""
    if not known_test_or_lint(command) or already_to_a_file(command):
        return None
    if output_max_chars(cwd) <= CLAUDE_STORES_OUTPUT_AT:
        return None
    return hook_text("shell.dump_hint")


def main() -> None:
    utf8_stdio()
    if not is_enabled():
        return

    try:
        payload = json.load(sys.stdin)
    except (json.JSONDecodeError, ValueError):
        return

    command = (payload.get("tool_input") or {}).get("command")
    if not isinstance(command, str) or not command.strip():
        return

    tool_name = str(payload.get("tool_name") or "")
    if step_aside_for_read_mod(payload, __file__, category="shell", route="shell"):
        return

    found = read_classifier.classify_shell(command, tool_name)
    access = read_classifier.primary(found)
    common = {
        "category": "shell",
        "route": "shell",
        "block": block_state(),
        **context_of(payload, __file__),
        "via": access.via if access else "none",
        "scope": access.scope if access else "unclassifiable",
    }

    path = read_classifier.simple_whole_dump(found)
    if path is None:
        hint = None
        if not backend_down() and not local_tools_absent(payload):
            hint = dump_hint(command, str(payload.get("cwd") or ""))
        if hint:
            emit("PreToolUse", hint, reason="dump_hint", **common)
            return
        # Se cuenta igual: sin el denominador no se sabe cuánta lectura se va por aquí, y esa era
        # justo la pregunta que la cuarta medición no pudo responder.
        record("PreToolUse", suggested=False, reason="not_a_dump", **common)
        return

    # Absoluta con el `cwd` de la sesión (revisión del plan, B2): `cat docs/x.md` trae una ruta
    # relativa, y el daemon —otro proceso, otro directorio— la resolvería contra el suyo. Con la
    # relativa, la huella de la nota no casaba con la de la delegación y el bloqueo no se contaba
    # como aceptado.
    if not os.path.isabs(path):
        path = os.path.normpath(os.path.join(str(payload.get("cwd") or os.getcwd()), path))

    ext = extension_of(path)
    try:
        suggest_kb = float(os.environ.get("LD_HOOK_READ_SUGGEST_KB", "8"))
        size_kb = os.path.getsize(path) / 1024
    except (OSError, ValueError):
        record("PreToolUse", suggested=False, ext=ext, reason="no_file", **common)
        return

    common = {**common, "ext": ext, "size_kb": round(size_kb, 1), "path_sha": path_digest(path)}

    if ext not in PROSE_EXTENSIONS:
        record("PreToolUse", suggested=False, reason="not_prose", **common)
        return
    if size_kb <= suggest_kb:
        record("PreToolUse", suggested=False, reason="small", **common)
        return
    if not block_on():
        record("PreToolUse", suggested=False, reason="block_off", **common)
        return
    if read_classifier.protected(path):
        # `local_summarize` refuses a protected path: blocking would leave no way to read it.
        record("PreToolUse", suggested=False, reason="protected_path", **common)
        return
    if backend_down():
        record("PreToolUse", suggested=False, reason="backend_down", **common)
        return
    if local_tools_absent(payload):
        # Issue #595: la sesion no tiene `local_summarize`; bloquear no dejaria a donde ir.
        record("PreToolUse", suggested=False, reason="mcp_absent", **common)
        return
    if not backend_available():
        record("PreToolUse", suggested=False, reason="backend_missing", **common)
        return
    if cooled_model(summary_model(int(size_kb * 1024))):
        record("PreToolUse", suggested=False, reason="model_cooled", **common)
        return

    block_id = new_id()
    record_block(block_id, path)
    # La ruta que se ofrece es la absoluta: con la relativa, el daemon la resolvería contra su
    # propio directorio y no encontraría el fichero.
    deny(
        "PreToolUse",
        hook_text("shell.block", size_kb=f"{size_kb:.0f}", path=path),
        reason="large_prose",
        id=block_id,
        **common,
    )


def record_decision(entry: dict) -> None:
    """`hook record-read` de una vía de shell: la línea que habría escrito este hook, con la
    decisión del mod (`hook_common.mod_decision_fields`)."""
    # El mismo `id` por todas las vias del mod: una decision ya escrita no se escribe otra vez.
    record_id = mod_record_id(entry)
    if record_id and already_recorded(record_id):
        return
    path = entry.get("path") if isinstance(entry.get("path"), str) else None
    payload = {"session_id": entry.get("session_id")}
    fields: dict = {
        "category": "shell",
        "route": "shell",
        "block": block_state(),
        **context_of(payload, __file__),
        "via": str(entry.get("via") or "none"),
        "scope": str(entry.get("scope") or "unclassifiable"),
        **mod_decision_fields(entry.get("decision")),
    }
    if path:
        fields["ext"] = extension_of(path)
        if isinstance(entry.get("bytes"), int):
            fields["size_kb"] = round(entry["bytes"] / 1024, 1)
        fields["path_sha"] = path_digest(path)
    if fields.get("blocked") and path and fields["decision"] not in MOD_NO_BLOCK_NOTE:
        fields["id"] = record_id or new_id()
        record_block(fields["id"], path)
    elif record_id:
        fields["id"] = record_id
    record("PreToolUse", **fields)


if __name__ == "__main__":
    main()
