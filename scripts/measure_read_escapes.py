"""Qué lecturas grandes escapan al bloqueo de lectura (REQ-024 de `puesta-al-dia-board-2026-11`).

El hook de lectura solo bloquea formas simples e inequívocas (`Read` entero de prosa grande y
`cat X`, `type X`, `Get-Content X` sin nada más). Tuberías, redirecciones, `sed`/`awk`, `head`/`tail`,
`python -c "open(...)"` y las tools de lectura de otros MCP **no** se bloquean a propósito: un
bloqueo mal parseado impide lo que el usuario pidió. Este script mide cuánto pesa cada una de esas
vías entre las lecturas grandes, para cerrar solo las que pasen del 5 %.

Recorre los transcripts de Claude Code (`~/.claude/projects/**/*.jsonl`, subagentes incluidos) y las
sesiones de Codex (`~/.codex/sessions` y `archived_sessions`, o bajo `CODEX_HOME`) con las mismas
piezas que `measure_read_paths.py` (el clasificador único `read_classifier`, el mismo que usan el
hook y el mod), y para cada lectura de un fichero **grande** (desde `LARGE_FILE_BYTES`) cuenta si
llegó al contexto (`done`), la bloqueó el hook (`blocked`) o la frenó el mod (`mod`: el resultado es
normal, pero es el resumen del modelo local y no el fichero). Cada vía es de uno de tres tipos:

- `blocked`: las que el hook bloquea (`BLOCKED_VIAS`);
- `range`: lecturas dirigidas (franjas, `sed -n`, `head`/`tail`, `grep`, `awk`) que el propio
  mensaje de bloqueo recomienda como salida: no son un escape, son lo que se pide que se haga. Lo
  mismo dicho con `cat`/`Get-Content` (`-TotalCount`, `-Tail`, `| head`, `| grep`, `| Select-String`)
  sale como `shell_cat_slice`, salvo que la franja llegue al 80 % del fichero (`WHOLE_SHARE`);
- `escape`: todo lo demás que trae un fichero entero sin pasar por el bloqueo (`cat X | …`, `python -c
  "open(…)"`, `git show`, las tools de lectura de otros MCP…).

Un **hueco** es una vía `escape` cuyas lecturas grandes que llegaron al contexto pasan de
`THRESHOLD` (5 %) del total de lecturas grandes.

Limitaciones que el informe repite: el tamaño es el del fichero hoy en disco, así que una lectura de
un fichero que ya no existe (o de una ruta que no se resuelve, como casi todo `python -c`) no tiene
tamaño y no entra entre las grandes: el informe da cuántas son (`reads_of_unknown_size`) para que se
vea la cota. Codex guarda las órdenes como código: solo se leen las escritas como literal dentro de
la llamada (las demás se cuentan en `unparsed_commands`), y si un guion lanza varias, el bloqueo se
atribuye a la orden que el mensaje nombra. Codex no tiene mod.

Uso: `python scripts/measure_read_escapes.py [--days 30] [--json]`.
"""

from __future__ import annotations

import argparse
import collections
import importlib.util
import json
import os
import re
import sys
from collections.abc import Iterator, Sequence
from datetime import UTC, datetime, timedelta
from pathlib import Path

from local_delegate import codex_reads, config, test_windows


def _load_sibling():
    path = Path(__file__).with_name("measure_read_paths.py")
    spec = importlib.util.spec_from_file_location("measure_read_paths", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules["measure_read_paths"] = module
    spec.loader.exec_module(module)
    return module


paths = _load_sibling()

#: Parte de las lecturas grandes desde la que una vía que escapa pasa a ser un hueco que se cierra.
THRESHOLD = 0.05
#: Las vías que el hook bloquea (lo demás escapa a propósito): `Read` entero y volcado simple de shell.
BLOCKED_VIAS = frozenset({"read_whole", "shell_cat"})
#: Lecturas dirigidas: lo que el mensaje de bloqueo manda hacer en vez de volcar el fichero.
RANGE_VIAS = frozenset(
    {
        "read_range",
        "read_image",
        "read_document",
        "grep_tool",
        "shell_sed",
        "shell_sed_pipe",
        "shell_head_tail",
        "shell_head_tail_pipe",
        "shell_awk",
        "shell_awk_pipe",
        "shell_grep",
        "shell_grep_pipe",
        "shell_cat_slice",
    }
)
#: The `cat` vias that may bring only a part of the file (`_is_slice` tells).
_CAT_VIAS = frozenset({"shell_cat_pipe", "shell_cat_partial"})
#: A later stage of a pipe that leaves only matches, a count or the end of the file.
_PARTIAL_VERBS = frozenset(
    {"grep", "rg", "findstr", "select-string", "sls", "tail", "wc", "measure-object", "measure"}
)
LARGE_BUCKETS = frozenset({"8k_32k", "32k_128k", "ge128k"})
#: A read counts as "reached the context" only if it ended well.
REACHED = "done"

#: First line of a summary the mod puts in place of a read (`read.summary.header*`, en and es).
_MOD_HEADER = re.compile(r"\s*(?:\d+(?:\t|\u2192))?(?:Summary of|Resumen de) `")
_MOD_MARKS = (
    "made by the local model of `local-delegate`",
    "hecho por el modelo local de `local-delegate`",
)


def mod_stopped(event) -> bool:
    """Whether the result of a Claude Code call is the mod's summary instead of the file."""
    if not event.has_result or event.is_error:
        return False
    first_line = paths._head_text(event.content, 4000).split("\n", 1)[0]
    return bool(_MOD_HEADER.match(first_line)) and any(m in first_line for m in _MOD_MARKS)


# --- Codex rollouts ------------------------------------------------------------------------------

CODEX_SHELL = "codex_shell"
_CODEX_SHELL_TOOLS = ("exec_command", "shell_command", "shell", "local_shell_call")
_CODEX_BLOCK = "Command blocked by PreToolUse hook"
_TOOL_CALL = re.compile(r"tools\.([A-Za-z0-9_]+)\s*\(")
_IDENTIFIER = re.compile(r"[A-Za-z_$][A-Za-z0-9_$]*")
_ESCAPES = {"n": "\n", "t": "\t", "r": "\r"}


def _js_string(code: str, start: int, raw: bool = False) -> tuple[str, int]:
    """The literal whose quote is at ``start``: its value and the index after it."""
    quote = code[start]
    out: list[str] = []
    i = start + 1
    while i < len(code) and code[i] != quote:
        if code[i] == "\\" and i + 1 < len(code):
            nxt = code[i + 1]
            out.append("\\" + nxt if raw else _ESCAPES.get(nxt, nxt))
            i += 2
            continue
        out.append(code[i])
        i += 1
    return "".join(out), i + 1


def _js_object(code: str, start: int) -> dict[str, str]:
    """The top-level keys with a literal string value of the object whose ``{`` is at ``start``."""
    found: dict[str, str] = {}
    depth, i, key, expect_value = 0, start, None, False
    while i < len(code):
        char = code[i]
        if char.isspace():
            i += 1
            continue
        raw = code.startswith("String.raw`", i)
        if raw or char in "\"'`":
            value, i = _js_string(code, i + len("String.raw") if raw else i, raw)
            if depth == 1 and expect_value:
                found[key] = value
                expect_value = False
            elif depth == 1:
                key = value
            continue
        if char in "{[(":
            depth += 1
            expect_value = False
        elif char in "}])":
            depth -= 1
            if depth == 0:
                break
        elif depth == 1 and char == ":":
            expect_value = key is not None
        elif depth == 1 and char == ",":
            key, expect_value = None, False
        elif word := _IDENTIFIER.match(code, i):
            if depth == 1 and not expect_value:
                key = word.group()
            expect_value = False
            i = word.end()
            continue
        i += 1
    return found


def _codex_requests(payload: dict) -> tuple[list[tuple[str, dict]], int]:
    """The reads a Codex call may carry, as ``(name, input)``, and the commands not parsed."""
    name = str(payload.get("name") or payload.get("type") or "")
    if payload.get("type") == "custom_tool_call" and name == "exec":
        code = str(payload.get("input") or "")
        requests: list[tuple[str, dict]] = []
        unparsed = 0
        for match in _TOOL_CALL.finditer(code):
            tool = match.group(1)
            rest = code[match.end() : match.end() + 1]
            brace = match.end()
            while rest.isspace():
                brace += 1
                rest = code[brace : brace + 1]
            args = _js_object(code, brace) if rest == "{" else {}
            if tool in _CODEX_SHELL_TOOLS:
                command = args.get("cmd") or args.get("command")
                if command:
                    requests.append((CODEX_SHELL, {"command": command, **args}))
                else:
                    unparsed += 1
            elif tool.startswith("mcp__"):
                requests.append((tool, args))
        return requests, unparsed
    try:
        args = json.loads(payload.get("arguments") or "{}")
    except (TypeError, ValueError):
        args = {}
    if name == "local_shell_call":
        args = payload.get("action") or {}
    if not isinstance(args, dict):
        return [], 0
    if name in _CODEX_SHELL_TOOLS:
        command = args.get("cmd") or args.get("command")
        if isinstance(command, list):
            command = " ".join(str(part) for part in command)
        if not isinstance(command, str):
            return [], 1
        workdir = args.get("workdir") or args.get("working_directory")
        return [(CODEX_SHELL, {"command": command, "workdir": workdir})], 0
    namespace = str(payload.get("namespace") or "")
    if namespace.startswith("mcp__"):
        return [(f"{namespace.rstrip('_')}__{name}", args)], 0
    return ([(name, args)], 0) if name.startswith("mcp__") else ([], 0)


def _codex_outcome(output: str, request: tuple[str, dict], siblings: int) -> str:
    at = output.find(_CODEX_BLOCK)
    if at >= 0:
        command = str(request[1].get("command") or "")
        if siblings == 1 or (command and f"Command: {command[:200]}" in output[at:]):
            return "blocked"
        return "done"
    return "error" if output.startswith("Script failed") else "done"


def codex_rollouts(codex_home: Path, since: datetime) -> list[Path]:
    found: list[Path] = []
    for folder in ("sessions", "archived_sessions"):
        found += paths.transcripts(Path(codex_home) / folder, since)
    return found


def codex_events(path: Path, seen: set[str], unparsed: collections.Counter) -> Iterator[tuple]:
    """Each read candidate of a rollout as ``(event, outcome)``. ``seen`` holds the call ids
    already counted: a resumed or forked rollout repeats the items of its parent."""
    cwd: str | None = None
    pending: dict[str, tuple[str, str | None, list, int]] = {}

    def emit(call_id: str, output: str | None) -> Iterator[tuple]:
        ts, call_cwd, requests, _ = pending.pop(call_id)
        for name, tool_input in requests:
            event = paths.Event(
                path, False, ts, tool_input.get("workdir") or call_cwd, name, tool_input
            )
            if output is None:
                yield event, "no_result"
            else:
                yield event, _codex_outcome(output, (name, tool_input), len(requests))

    try:
        fh = path.open(encoding="utf-8", errors="replace")
    except OSError:
        return
    with fh:
        for line in fh:
            try:
                data = json.loads(line)
            except ValueError:
                continue
            payload = data.get("payload") if isinstance(data, dict) else None
            if not isinstance(payload, dict):
                continue
            if data.get("type") in ("session_meta", "turn_context"):
                if isinstance(payload.get("cwd"), str):
                    cwd = payload["cwd"]
                continue
            kind = payload.get("type")
            call_id = str(payload.get("call_id") or "")
            if kind in ("function_call", "custom_tool_call", "local_shell_call"):
                if call_id in seen:
                    continue
                seen.add(call_id)
                requests, missed = _codex_requests(payload)
                ts = str(data.get("timestamp") or "")
                unparsed[ts] += missed
                if requests:
                    pending[call_id] = (ts, cwd, requests, missed)
            elif kind in ("function_call_output", "custom_tool_call_output") and call_id in pending:
                output = payload.get("output")
                if isinstance(output, list):
                    output = "\n".join(
                        str(b.get("text") or "") for b in output if isinstance(b, dict)
                    )
                yield from emit(call_id, str(output or ""))
    for call_id in list(pending):
        yield from emit(call_id, None)


def _codex_shell_calls(command: str) -> list:
    """The reads of a Codex command, wrappers included, as its own hook sees them."""
    calls: dict = {}
    for text in codex_reads._shell_texts(command, reads=True):
        variables = codex_reads.literal_variables(text)
        for call in paths.classify_shell(text, codex_reads._shell_tool()):
            call.path = codex_reads._substitute(call.path, variables)
            calls[(call.via, call.path, str(call.lines))] = call
    return list(calls.values())


def _partial_stage(stage: list[str]) -> bool:
    verb, args, _ = paths.read_classifier._verb(stage)
    if verb in ("select-object", "select"):
        return bool({"-last", "-index"} & {a.lower() for a in args})
    return verb in _PARTIAL_VERBS


def _partial_pipes(command: str, codex: bool) -> bool:
    """Whether every `cat`/`Get-Content` pipe of ``command`` ends up showing only a part."""
    rc = paths.read_classifier
    texts = codex_reads._shell_texts(command, reads=True) if codex else [command]
    found: list[bool] = []
    for text in texts:
        for part in rc.segments(rc.tokenize(rc.strip_heredocs(text)[0])):
            if len(part.stages) > 1 and rc._FAMILY.get(rc._verb(part.stages[0])[0]) == "cat":
                found.append(any(_partial_stage(stage) for stage in part.stages[1:]))
    return bool(found) and all(found)


def _is_slice(call, path: Path, partial: bool) -> bool:
    """Whether a `cat` read brings only a part of the file: a range short of the share the Codex
    hook counts as reading it whole, a tail, or a pipe that searches, counts or keeps the end."""
    if call.lines is None:
        if call.via == "shell_cat_pipe":
            return partial
        return not codex_reads.reaches_whole(call, str(path))
    total = codex_reads.count_lines(str(path))
    return bool(total) and codex_reads.coverage([call.lines], total) < codex_reads.WHOLE_SHARE


class _Tally:
    """The counts of one client."""

    def __init__(self) -> None:
        self.large: dict[str, collections.Counter] = collections.defaultdict(collections.Counter)
        self.all_reads: collections.Counter = collections.Counter()
        self.unknown_size: collections.Counter = collections.Counter()
        self.transcripts = 0
        self.excluded = 0
        self.unparsed = 0

    def add(self, other: _Tally) -> None:
        for via, counts in other.large.items():
            self.large[via].update(counts)
        self.all_reads.update(other.all_reads)
        self.unknown_size.update(other.unknown_size)
        self.transcripts += other.transcripts
        self.excluded += other.excluded
        self.unparsed += other.unparsed

    def report(self, threshold: float) -> dict:
        large_total = sum(c["all"] for c in self.large.values())
        rows = []
        for via, total_reads in self.all_reads.items():
            counts = self.large.get(via, collections.Counter())
            reached = counts[REACHED]
            share = reached / large_total if large_total else 0.0
            kind = "blocked" if via in BLOCKED_VIAS else "range" if via in RANGE_VIAS else "escape"
            rows.append(
                {
                    "via": via,
                    "kind": kind,
                    "reads": total_reads,
                    "size_known": total_reads - self.unknown_size[via],
                    "large_reads": counts["all"],
                    "reached_context": reached,
                    "blocked": counts["blocked"],
                    "stopped_by_mod": counts["mod"],
                    "share_of_large_reads": round(share, 4),
                    "gap": kind == "escape" and share > threshold,
                }
            )
        rows.sort(key=lambda r: (-r["reached_context"], -r["reads"], r["via"]))
        escaped = sum(r["reached_context"] for r in rows if r["kind"] == "escape")
        return {
            "transcripts": self.transcripts,
            "reads": sum(self.all_reads.values()),
            "excluded_test_window": self.excluded,
            "large_reads": large_total,
            "blocked_by_hook": sum(r["blocked"] for r in rows),
            "stopped_by_mod": sum(r["stopped_by_mod"] for r in rows),
            "targeted": sum(r["reached_context"] for r in rows if r["kind"] == "range"),
            "escapes": {
                r["via"]: r["reached_context"]
                for r in rows
                if r["kind"] == "escape" and r["reached_context"]
            },
            "escape_reads_to_context": escaped,
            "escape_reads_of_unknown_size": sum(
                n for via, n in self.unknown_size.items() if via not in BLOCKED_VIAS | RANGE_VIAS
            ),
            "escape_share": round(escaped / large_total, 4) if large_total else 0.0,
            "by_via": rows,
            "reads_of_unknown_size": dict(sorted(self.unknown_size.items())),
            "gaps": [r["via"] for r in rows if r["gap"]],
        }


def _claude_events(transcript: Path) -> Iterator[tuple]:
    for event in paths.events(transcript):
        if mod_stopped(event):
            yield event, "mod"
        else:
            yield event, paths.outcome(event.is_error, event.content, event.has_result)


def _count(tally: _Tally, event, result: str, sizes: dict) -> None:
    partial = False
    if event.name == CODEX_SHELL:
        command = str(event.tool_input.get("command") or "")
        calls = _codex_shell_calls(command)
        partial = _partial_pipes(command, codex=True)
    elif event.name in paths.SHELL_TOOLS:
        command = str(event.tool_input.get("command") or "")
        calls = paths.classify_shell(command, event.name)
        partial = _partial_pipes(command, codex=False)
    else:
        single = paths.classify_tool(event.name, event.tool_input)
        calls = [single] if single else []
    for call in calls:
        seen_size = None
        # A summary of the mod says nothing about the file's size: the disk does.
        if event.name == "Read" and result != "mod":
            call, seen_size, _lines = paths._refine_read(call, event)
        resolved = None if call.via.startswith("mcp_") else paths.resolve(call.path, event.cwd)
        if resolved is not None and resolved not in sizes:
            sizes[resolved] = paths._stat_size(resolved)
        size = seen_size if seen_size is not None else sizes.get(resolved)
        if (
            call.via in _CAT_VIAS
            and resolved is not None
            and paths.size_bucket(size) in LARGE_BUCKETS
            and _is_slice(call, resolved, partial)
        ):
            call.via = "shell_cat_slice"
        elif (
            call.via == "shell_head_tail"
            and resolved is not None
            and paths.size_bucket(size) in LARGE_BUCKETS
            and codex_reads.reaches_whole(call, str(resolved))
        ):
            call.via = "shell_head_tail_whole"  # `tail -n 100000`: not a slice, so an escape
        tally.all_reads[call.via] += 1
        if size is None:
            tally.unknown_size[call.via] += 1
        if paths.size_bucket(size) not in LARGE_BUCKETS:
            continue
        tally.large[call.via]["all"] += 1
        tally.large[call.via][result] += 1


def measure(
    projects: Path,
    log_dir: Path,
    since: datetime,
    until: datetime,
    threshold: float = THRESHOLD,
    codex_home: Path | None = None,
) -> dict:
    """The report of the window. Without ``codex_home`` only Claude Code is read."""
    windows = test_windows.load(Path(log_dir))
    sizes: dict[Path, int | None] = {}
    tallies = {"claude_code": _Tally(), "codex": _Tally()}
    seen_calls: set[str] = set()
    unparsed: collections.Counter = collections.Counter()

    def inside(ts: str) -> bool | None:
        try:
            return since <= test_windows.parse_instant(ts) < until
        except (ValueError, TypeError):
            return None

    sources = [("claude_code", p, _claude_events(p)) for p in paths.transcripts(projects, since)]
    if codex_home is not None:
        sources += [
            ("codex", p, codex_events(p, seen_calls, unparsed))
            for p in codex_rollouts(codex_home, since)
        ]
    for client, _path, found in sources:
        tally = tallies[client]
        tally.transcripts += 1
        for event, result in found:
            if not inside(event.ts):
                continue
            if windows.find(event.ts):
                tally.excluded += 1
                continue
            _count(tally, event, result, sizes)
    tallies["codex"].unparsed = sum(n for ts, n in unparsed.items() if inside(ts))

    combined = _Tally()
    for tally in tallies.values():
        combined.add(tally)
    clients = {name: tally.report(threshold) for name, tally in tallies.items()}
    clients["codex"]["unparsed_commands"] = tallies["codex"].unparsed
    return {
        "since": since.isoformat(timespec="seconds"),
        "until": until.isoformat(timespec="seconds"),
        "days": round((until - since).total_seconds() / 86400, 1),
        "large_file_bytes": paths.LARGE_FILE_BYTES,
        "threshold": threshold,
        **combined.report(threshold),
        "clients": clients,
    }


def render(report: dict) -> str:
    """The report as text: the window, then each client and the total."""
    lines = [
        (
            f"Ventana: {report['since']} a {report['until']} ({report['days']} días). "
            f"Lectura grande: desde {report['large_file_bytes']} bytes. "
            f"Hueco: más del {report['threshold']:.0%} de las lecturas grandes."
        )
    ]
    for name, data in [*report["clients"].items(), ("total", report)]:
        lines += [
            "",
            (
                f"[{name}] sesiones: {data['transcripts']}; lecturas: {data['reads']}; "
                f"grandes: {data['large_reads']}"
            ),
            f"  bloqueadas por el hook: {data['blocked_by_hook']}",
            f"  frenadas por el mod: {data['stopped_by_mod']}",
            f"  dirigidas: {data['targeted']}",
            (
                f"  escapes al contexto: {data['escape_reads_to_context']} "
                f"({data['escape_share']:.2%}; {data['escape_reads_of_unknown_size']} sin tamaño "
                "conocido)"
            ),
        ]
        for via, count in data["escapes"].items():
            share = count / data["large_reads"] if data["large_reads"] else 0.0
            lines.append(f"    {via}: {count} ({share:.2%})")
        lines.append(f"  huecos: {', '.join(data['gaps']) or 'ninguno'}")
        if "unparsed_commands" in data:
            lines.append(f"  órdenes de Codex sin literal legible: {data['unparsed_commands']}")
    return "\n".join(lines)


def _parse_args(argv: Sequence[str] | None) -> argparse.Namespace:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--projects", type=Path, default=Path.home() / ".claude" / "projects")
    codex_home = os.environ.get("CODEX_HOME") or Path.home() / ".codex"
    ap.add_argument("--codex-home", type=Path, default=Path(codex_home))
    ap.add_argument("--json", action="store_true", help="print the report as JSON")
    ap.add_argument("--log-dir", type=Path, default=Path(config.LOG_DIR))
    ap.add_argument("--days", type=int, default=30, help="how many days back (default 30)")
    ap.add_argument("--since", help="start instant (ISO 8601); overrides --days")
    ap.add_argument("--until", help="end instant (ISO 8601); now by default")
    ap.add_argument("--threshold", type=float, default=THRESHOLD, help="gap share (default 0.05)")
    return ap.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    args = _parse_args(argv)
    until = test_windows.parse_instant(args.until) if args.until else datetime.now(UTC)
    since = (
        test_windows.parse_instant(args.since) if args.since else until - timedelta(days=args.days)
    )
    report = measure(
        args.projects, args.log_dir, since, until, args.threshold, codex_home=args.codex_home
    )
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    print(json.dumps(report, indent=1) if args.json else render(report))
    return 0


if __name__ == "__main__":
    sys.exit(main())
