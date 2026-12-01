"""Condenses a Claude Code or Codex transcript (JSONL) by program, before any model sees it.

REQ-088 (T68). A transcript is mostly tool results and big blocks; what a summary needs is the
conversation (turns), which tools ran (by name), which files were touched and what failed. This
module recognises the shape of the JSONL (`detect`) and writes that digest (`digest`); the model
only ever reads the digest. Nothing here touches the disk or the network: it is text in, text out.
"""

from __future__ import annotations

import json
import re
from collections import Counter
from dataclasses import dataclass, field

#: Lines looked at to recognise the format, and how many must fit it.
_PROBE_LINES = 40
_MIN_MATCHES = 1

#: Characters kept of one turn / one error, and turns kept (the first and the last ones).
_TURN_CHARS = 600
_ERROR_CHARS = 200
_MAX_TURNS = 300
_HEAD_TURNS = 60
_MAX_FILES = 40

_CLAUDE_TYPES = {
    "user",
    "assistant",
    "system",
    "summary",
    "file-history-snapshot",
    "queue-operation",
}
_CODEX_TYPES = {"session_meta", "response_item", "event_msg", "turn_context", "compacted"}
_EDIT_TOOLS = {"edit", "write", "multiedit", "notebookedit", "apply_patch"}
_PATH_KEYS = ("file_path", "path", "notebook_path")
_PATCH_FILE = re.compile(r"^\*\*\* (Add|Update|Delete) File: (.+)$", re.MULTILINE)
_EXIT_CODE = re.compile(r"exit code:?\s*(-?\d+)", re.IGNORECASE)
_SKIP_PREFIXES = ("<environment_context", "<user_instructions", "<system-reminder", "<command-")


@dataclass
class Digest:
    """The condensed transcript: its `kind`, the `text` for the model and plain `stats`."""

    kind: str
    text: str
    stats: dict[str, int] = field(default_factory=dict)


def _loads(line: str) -> dict | None:
    try:
        value = json.loads(line)
    except (ValueError, RecursionError):
        return None
    return value if isinstance(value, dict) else None


def _kind_of(obj: dict) -> str | None:
    kind = obj.get("type")
    if kind in _CODEX_TYPES and isinstance(obj.get("payload"), dict):
        return "codex"
    if kind in _CLAUDE_TYPES and (isinstance(obj.get("message"), dict) or "sessionId" in obj):
        return "claude"
    return None


def detect(content: str) -> str | None:
    """`"claude"`, `"codex"` or `None`, by the shape of the first lines (no parameter, REQ-088).

    Real sessions open with metadata lines of types that keep appearing (`mode`, `last-prompt`,
    `attachment`...), so the rule does not list them: every probed line must be a JSON object with
    a string `type` (a usage log or a benchmark result does not pass), and at least one of them
    must be conversation lines of a known type (`_kind_of`) that agree on the format.
    """
    if not content or content.lstrip()[:1] != "{":
        return None
    seen = Counter[str]()
    looked = typed = 0
    for line in content.splitlines():
        if not line.strip():
            continue
        looked += 1
        obj = _loads(line)
        if obj is not None and isinstance(obj.get("type"), str):
            typed += 1
            kind = _kind_of(obj)
            if kind:
                seen[kind] += 1
        if looked >= _PROBE_LINES:
            break
    if not seen:
        return None
    kind, count = seen.most_common(1)[0]
    # Every line but a cut last one is a typed object, and enough of them are conversation.
    return kind if typed >= looked - 1 and count >= min(_MIN_MATCHES, looked) else None


def _trim(text: str, limit: int) -> str:
    flat = " ".join(text.split())
    return flat if len(flat) <= limit else flat[:limit].rstrip() + "..."


class _Acc:
    """What the pass over the lines collects."""

    def __init__(self) -> None:
        self.turns: list[tuple[str, str]] = []
        self.tools: Counter[str] = Counter()
        self.edited: dict[str, None] = {}
        self.read: dict[str, None] = {}
        self.errors: list[str] = []
        self.names: dict[str, str] = {}
        self.broken = 0

    def turn(self, role: str, text: str) -> None:
        clean = text.strip()
        if clean and not clean.startswith(_SKIP_PREFIXES):
            self.turns.append((role, _trim(clean, _TURN_CHARS)))

    def tool(self, name: str, call_id: object, args: object) -> None:
        self.tools[name] += 1
        if isinstance(call_id, str) and call_id:
            self.names[call_id] = name
        paths: list[str] = []
        text = ""
        if isinstance(args, str):
            text = args
            parsed = _loads(args)
            args = parsed if parsed is not None else {}
        if isinstance(args, dict):
            paths = [str(args[k]) for k in _PATH_KEYS if isinstance(args.get(k), str)]
            patch = args.get("input") or args.get("patch")
            text = patch if isinstance(patch, str) else text
        for _, path in _PATCH_FILE.findall(text):
            self.edited[path.strip()] = None
        bucket = self.edited if name.lower() in _EDIT_TOOLS else self.read
        for path in paths:
            bucket[path] = None
        label = f"[tool {name}" + (f" {paths[0]}" if paths else "") + "]"
        self.turns.append(("tool", label))

    def error(self, call_id: object, text: str) -> None:
        name = self.names.get(call_id, "tool") if isinstance(call_id, str) else "tool"
        self.errors.append(f"{name}: {_trim(text, _ERROR_CHARS)}")
        self.turns.append(("error", f"[error {name}: {_trim(text, _ERROR_CHARS)}]"))


def _text_of(blocks: object, types: tuple[str, ...]) -> str:
    if isinstance(blocks, str):
        return blocks
    if not isinstance(blocks, list):
        return ""
    parts = [
        b["text"]
        for b in blocks
        if isinstance(b, dict) and b.get("type") in types and isinstance(b.get("text"), str)
    ]
    return "\n".join(parts)


def _claude_line(obj: dict, acc: _Acc) -> None:
    kind = obj.get("type")
    message = obj.get("message")
    if kind not in ("user", "assistant") or not isinstance(message, dict) or obj.get("isMeta"):
        return
    content = message.get("content")
    acc.turn(str(kind), _text_of(content, ("text",)))
    if not isinstance(content, list):
        return
    for block in content:
        if not isinstance(block, dict):
            continue
        if block.get("type") == "tool_use":
            acc.tool(str(block.get("name") or "tool"), block.get("id"), block.get("input"))
        elif block.get("type") == "tool_result" and block.get("is_error"):
            body = block.get("content")
            acc.error(block.get("tool_use_id"), _text_of(body, ("text",)) or str(body or ""))


def _codex_output_failed(output: object) -> str | None:
    """The text of a failed Codex tool output (non-zero exit code), else `None`."""
    text = output if isinstance(output, str) else ""
    parsed = _loads(text) if text.lstrip()[:1] == "{" else None
    if parsed is not None:
        meta = parsed.get("metadata")
        code = meta.get("exit_code") if isinstance(meta, dict) else None
        text = str(parsed.get("output") or text)
        return text if isinstance(code, int) and code != 0 else None
    found = _EXIT_CODE.search(text)
    return text if found and int(found.group(1)) != 0 else None


def _codex_line(obj: dict, acc: _Acc) -> None:
    if obj.get("type") != "response_item":
        return
    payload = obj["payload"]
    kind = payload.get("type")
    if kind == "message" and payload.get("role") in ("user", "assistant"):
        text = _text_of(payload.get("content"), ("input_text", "output_text"))
        acc.turn(str(payload["role"]), text)
    elif kind in ("function_call", "custom_tool_call", "local_shell_call"):
        args = payload.get("arguments") if kind == "function_call" else payload.get("input")
        name = str(payload.get("name") or ("shell" if kind == "local_shell_call" else "tool"))
        acc.tool(name, payload.get("call_id"), args if args is not None else payload.get("action"))
    elif kind in ("function_call_output", "custom_tool_call_output"):
        failed = _codex_output_failed(payload.get("output"))
        if failed is not None:
            acc.error(payload.get("call_id"), failed)


def _render(turns: list[tuple[str, str]]) -> list[str]:
    return [f"{r}: {t}" if r in ("user", "assistant") else t for r, t in turns]


def digest(content: str, kind: str | None = None) -> Digest | None:
    """The condensed `content`, or `None` when it is not a transcript (`detect`)."""
    kind = kind or detect(content)
    if kind is None:
        return None
    acc = _Acc()
    read_line = _claude_line if kind == "claude" else _codex_line
    for line in content.splitlines():
        if not line.strip():
            continue
        obj = _loads(line)
        if obj is None or _kind_of(obj) is None:
            acc.broken += 1
            continue
        read_line(obj, acc)
    turns = acc.turns
    omitted = 0
    if len(turns) > _MAX_TURNS:
        omitted = len(turns) - _MAX_TURNS
        body = _render(turns[:_HEAD_TURNS]) + [f"[... {omitted} turns omitted ...]"]
        body += _render(turns[-(_MAX_TURNS - _HEAD_TURNS) :])
    else:
        body = _render(turns)

    n_user = sum(1 for role, _ in acc.turns if role == "user")
    n_model = sum(1 for role, _ in acc.turns if role == "assistant")

    who = "Claude Code" if kind == "claude" else "Codex"
    head = [
        f"Transcript of {who} condensed by program (tool results and large blocks left out).",
        f"Turns: user {n_user}, assistant {n_model}.",
        "Tools: " + (", ".join(f"{n} x{c}" for n, c in acc.tools.most_common()) or "none") + ".",
        f"Files edited ({len(acc.edited)}): "
        + (", ".join(list(acc.edited)[:_MAX_FILES]) or "none"),
        f"Files read ({len(acc.read)}): " + (", ".join(list(acc.read)[:_MAX_FILES]) or "none"),
        f"Errors ({len(acc.errors)}).",
        "",
    ]
    stats = {
        "turns": len(acc.turns),
        "tool_calls": sum(acc.tools.values()),
        "errors": len(acc.errors),
        "edited": len(acc.edited),
        "skipped_lines": acc.broken,
    }
    return Digest(kind=kind, text="\n".join(head + body) + "\n", stats=stats)
