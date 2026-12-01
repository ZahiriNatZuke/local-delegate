"""Qué lecturas grandes escapan al bloqueo de lectura (REQ-024 de `puesta-al-dia-board-2026-11`).

El hook de lectura solo bloquea formas simples e inequívocas (`Read` entero de prosa grande y
`cat X`, `type X`, `Get-Content X` sin nada más). Tuberías, redirecciones, `sed`/`awk`, `head`/`tail`,
`python -c "open(...)"` y las tools de lectura de otros MCP **no** se bloquean a propósito: un
bloqueo mal parseado impide lo que el usuario pidió. Este script mide cuánto pesa cada una de esas
vías entre las lecturas grandes, para cerrar solo las que pasen del 5 %.

Recorre los transcripts de Claude Code (`~/.claude/projects/**/*.jsonl`, subagentes incluidos) con
las mismas piezas que `measure_read_paths.py` (el clasificador único `read_classifier`, el mismo que
usan el hook y el mod) y para cada lectura de un fichero **grande** (desde `LARGE_FILE_BYTES`) cuenta
si llegó al contexto (`done`) o la frenó el hook (`blocked`). Cada vía es de uno de tres tipos:

- `blocked`: las que el hook bloquea (`BLOCKED_VIAS`);
- `range`: lecturas dirigidas (franjas, `sed -n`, `head`/`tail`, `grep`, `awk`) que el propio
  mensaje de bloqueo recomienda como salida: no son un escape, son lo que se pide que se haga;
- `escape`: todo lo demás que trae un fichero entero sin pasar por el bloqueo (`cat X | …`, `python -c
  "open(…)"`, `git show`, las tools de lectura de otros MCP…).

Un **hueco** es una vía `escape` cuyas lecturas grandes que llegaron al contexto pasan de
`THRESHOLD` (5 %) del total de lecturas grandes.

Limitaciones que el informe repite: el tamaño es el del fichero hoy en disco, así que una lectura de
un fichero que ya no existe (o de una ruta que no se resuelve, como casi todo `python -c`) no tiene
tamaño y no entra entre las grandes: el informe da cuántas son (`reads_of_unknown_size`) para que se
vea la cota. Solo transcripts de Claude Code: Codex guarda las órdenes como código y no se mide aquí
(usa el mismo clasificador).

**Privacidad.** Solo salen cifras agregadas por vía: ni rutas, ni comandos, ni contenido.

Uso:  uv run python scripts/measure_read_escapes.py [--days 30] [--threshold 0.05]
"""

from __future__ import annotations

import argparse
import collections
import importlib.util
import json
import sys
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from pathlib import Path

from local_delegate import config, test_windows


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
    }
)
LARGE_BUCKETS = frozenset({"8k_32k", "32k_128k", "ge128k"})
#: Una lectura cuenta como «llegó al contexto» solo si terminó bien.
REACHED = "done"


def measure(
    projects: Path,
    log_dir: Path,
    since: datetime,
    until: datetime,
    threshold: float = THRESHOLD,
) -> dict:
    windows = test_windows.load(Path(log_dir))
    large: dict[str, collections.Counter] = collections.defaultdict(collections.Counter)
    sizes: dict[Path, int | None] = {}
    unknown_size: collections.Counter = collections.Counter()
    all_reads: collections.Counter = collections.Counter()
    total_reads = 0
    excluded = 0
    n_transcripts = 0

    for transcript in paths.transcripts(projects, since):
        n_transcripts += 1
        for event in paths.events(transcript):
            try:
                ts = test_windows.parse_instant(event.ts)
            except (ValueError, TypeError):
                continue
            if not since <= ts < until:
                continue
            if windows.find(event.ts):
                excluded += 1
                continue
            if event.name in paths.SHELL_TOOLS:
                calls = paths.classify_shell(str(event.tool_input.get("command") or ""), event.name)
            else:
                single = paths.classify_tool(event.name, event.tool_input)
                calls = [single] if single else []
            for call in calls:
                seen_size = None
                if event.name == "Read":
                    call, seen_size, _lines = paths._refine_read(call, event)
                total_reads += 1
                resolved = (
                    None if call.via.startswith("mcp_") else paths.resolve(call.path, event.cwd)
                )
                if resolved is not None and resolved not in sizes:
                    sizes[resolved] = paths._stat_size(resolved)
                size = seen_size if seen_size is not None else sizes.get(resolved)
                all_reads[call.via] += 1
                if size is None:
                    unknown_size[call.via] += 1
                if paths.size_bucket(size) not in LARGE_BUCKETS:
                    continue
                result = paths.outcome(event.is_error, event.content, event.has_result)
                large[call.via]["all"] += 1
                large[call.via][result] += 1

    large_total = sum(c["all"] for c in large.values())
    rows = []
    for via in all_reads:
        large.setdefault(via, collections.Counter())
    for via, counts in large.items():
        reached = counts[REACHED]
        share = reached / large_total if large_total else 0.0
        kind = "blocked" if via in BLOCKED_VIAS else "range" if via in RANGE_VIAS else "escape"
        escapes = kind == "escape"
        rows.append(
            {
                "via": via,
                "kind": kind,
                "reads": all_reads[via],
                "size_known": all_reads[via] - unknown_size[via],
                "large_reads": counts["all"],
                "reached_context": reached,
                "blocked": counts["blocked"],
                "share_of_large_reads": round(share, 4),
                "gap": escapes and share > threshold,
            }
        )
    rows.sort(key=lambda r: (-r["reached_context"], -r["reads"], r["via"]))
    escaped = sum(r["reached_context"] for r in rows if r["kind"] == "escape")
    return {
        "since": since.isoformat(timespec="seconds"),
        "until": until.isoformat(timespec="seconds"),
        "transcripts": n_transcripts,
        "reads": total_reads,
        "excluded_test_window": excluded,
        "large_file_bytes": paths.LARGE_FILE_BYTES,
        "threshold": threshold,
        "large_reads": large_total,
        "escape_reads_to_context": escaped,
        "escape_reads_of_unknown_size": sum(
            n for via, n in unknown_size.items() if via not in BLOCKED_VIAS | RANGE_VIAS
        ),
        "escape_share": round(escaped / large_total, 4) if large_total else 0.0,
        "by_via": rows,
        "reads_of_unknown_size": dict(sorted(unknown_size.items())),
        "gaps": [r["via"] for r in rows if r["gap"]],
        "scope": "Claude Code transcripts only; Codex is not measured here",
    }


def _parse_args(argv: Sequence[str] | None) -> argparse.Namespace:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--projects", type=Path, default=Path.home() / ".claude" / "projects")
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
    print(json.dumps(measure(args.projects, args.log_dir, since, until, args.threshold), indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
