#!/usr/bin/env python3
"""Cuenta, en el log de uso real, las delegaciones identicas que se solaparon en el tiempo.

SDD puesta-al-dia-board-2026-11, REQ-097. Es la medicion que decide si compensa unir las
delegaciones identicas en vuelo (T75): si casi nunca se solapan, no se construye.

Identica = misma tool y los mismos argumentos que deja el log (`path`, `chars_in`, `focus`,
`sections`, `input_unit`). El log no guarda el texto de la entrada, asi que la huella es un hash de
esa tupla: las cifras no llevan ningun contenido. Solapadas = el intervalo de ejecucion de una
(`ts - latency_ms` a `ts`; el log estampa `ts` al terminar) cruza el de otra del mismo grupo. Las
filas de pruebas no cuentan (`attribution.test_reason`, la regla comun), y el log se abre solo para
leer.

Uso:
    uv run python scripts/measure_mergeable.py                 # log real, texto
    uv run python scripts/measure_mergeable.py --json
    uv run python scripts/measure_mergeable.py --since 2026-10-01 --report ruta.md
"""

from __future__ import annotations

import argparse
import hashlib
import json
from collections import defaultdict
from datetime import datetime
from pathlib import Path

from local_delegate import attribution

#: Fields of a usage row that make two calls "the same input" (the log keeps no input text).
KEY_FIELDS = ("path", "chars_in", "focus", "sections", "input_unit")


def parse_ts(value: object) -> float | None:
    if not isinstance(value, str):
        return None
    try:
        return datetime.fromisoformat(value).timestamp()
    except ValueError:
        return None


def fingerprint(row: dict) -> str:
    """Hash of the tool and the identifying arguments; never the arguments themselves."""
    raw = json.dumps([row.get("tool")] + [row.get(f) for f in KEY_FIELDS], sort_keys=True)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


def interval(row: dict) -> tuple[float, float] | None:
    end = parse_ts(row.get("ts"))
    latency = row.get("latency_ms")
    if end is None or isinstance(latency, bool) or not isinstance(latency, int | float):
        return None
    return end - max(latency, 0) / 1000.0, end


def measure(rows: list[dict]) -> dict:
    """Overlap groups among identical calls; tests, failed rows and rows without a time are out."""
    skipped = {"tests": 0, "no_interval": 0, "failed": 0}
    groups: dict[str, list[tuple[float, float, str]]] = defaultdict(list)
    total = 0
    for row in rows:
        if attribution.test_reason(row):
            skipped["tests"] += 1
            continue
        if row.get("ok") is False:
            skipped["failed"] += 1
            continue
        span = interval(row)
        if span is None or not row.get("tool"):
            skipped["no_interval"] += 1
            continue
        total += 1
        groups[fingerprint(row)].append((span[0], span[1], str(row["tool"])))
    joined_groups = 0
    extra_calls = 0
    saved_s = 0.0
    by_tool: dict[str, dict[str, float]] = defaultdict(
        lambda: {"groups": 0, "extra_calls": 0, "saved_seconds": 0.0}
    )
    for spans in groups.values():
        spans.sort()
        current: list[tuple[float, float, str]] = []
        reach = 0.0
        for span in [*spans, None]:
            if current and (span is None or span[0] >= reach):
                if len(current) > 1:
                    extra = len(current) - 1
                    # What a shared job would have saved: every call but the longest one.
                    spans_s = sorted(e - s for s, e, _ in current)
                    saved = sum(spans_s[:-1])
                    tool = current[0][2]
                    joined_groups += 1
                    extra_calls += extra
                    saved_s += saved
                    by_tool[tool]["groups"] += 1
                    by_tool[tool]["extra_calls"] += extra
                    by_tool[tool]["saved_seconds"] += saved
                current, reach = [], 0.0
            if span is not None:
                current.append(span)
                reach = max(reach, span[1])
    return {
        "calls_counted": total,
        "skipped": skipped,
        "groups_with_repeats": sum(1 for g in groups.values() if len(g) > 1),
        "overlap_groups": joined_groups,
        "extra_calls_mergeable": extra_calls,
        "share_of_calls": round(extra_calls / total, 5) if total else 0.0,
        "saved_seconds": round(saved_s, 1),
        "by_tool": {
            t: {**v, "saved_seconds": round(v["saved_seconds"], 1)}
            for t, v in sorted(by_tool.items())
        },
    }


def read_rows(paths: list[Path], since: str | None) -> list[dict]:
    rows = []
    for path in paths:
        try:
            lines = path.read_text(encoding="utf-8").splitlines()  # read-only
        except OSError:
            continue
        for line in lines:
            try:
                row = json.loads(line)
            except ValueError:
                continue
            if not isinstance(row, dict):
                continue
            if since and str(row.get("ts", "")) < since:
                continue
            rows.append(row)
    return rows


def render(result: dict, since: str | None, files: int) -> str:
    skipped = result["skipped"]
    lines = [
        "# Llamadas identicas solapadas en el log real (T74, REQ-097)",
        "",
        f"- Ficheros de log leidos: {files}; desde: {since or 'el principio'}.",
        (
            f"- Llamadas contadas: {result['calls_counted']} (fuera: {skipped['tests']} de "
            f"pruebas, {skipped['failed']} fallidas, {skipped['no_interval']} sin tiempo)."
        ),
        f"- Grupos identicos con repeticiones (solapadas o no): {result['groups_with_repeats']}.",
        f"- Rachas solapadas: {result['overlap_groups']}.",
        (
            f"- Llamadas que una union habria ahorrado: {result['extra_calls_mergeable']} "
            f"({result['share_of_calls'] * 100:.2f} % de las contadas)."
        ),
        f"- Tiempo de ejecucion ahorrable: {result['saved_seconds']} s.",
        "",
        "| Tool | Rachas | Llamadas sobrantes | Segundos ahorrables |",
        "|---|---|---|---|",
    ]
    for tool, v in result["by_tool"].items():
        lines.append(f"| {tool} | {v['groups']} | {v['extra_calls']} | {v['saved_seconds']} |")
    if not result["by_tool"]:
        lines.append("| (ninguna) | 0 | 0 | 0 |")
    lines += [
        "",
        (
            "Metodo: identica = misma tool y mismos `path`, `chars_in`, `focus`, `sections` e "
            "`input_unit` (el log no guarda el texto, solo estas huellas); solapada = el "
            "intervalo `ts - latency_ms` a `ts` cruza el de otra del grupo. Sin contenido."
        ),
    ]
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    parser.add_argument("--since", help="solo filas con ts >= este valor (ISO)")
    parser.add_argument(
        "--log-dir", type=Path, help="directorio con usage-*.jsonl (por defecto, el real)"
    )
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--report", type=Path, help="escribe el informe en markdown aqui")
    args = parser.parse_args(argv)
    if args.log_dir is not None:
        log_dir = args.log_dir
    else:
        from local_delegate import config

        log_dir = config.LOG_DIR
    paths = sorted(log_dir.glob("usage-*.jsonl"))
    result = measure(read_rows(paths, args.since))
    text = render(result, args.since, len(paths))
    if args.report:
        args.report.write_text(text, encoding="utf-8", newline="\n")
    print(json.dumps(result, indent=2) if args.json else text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
