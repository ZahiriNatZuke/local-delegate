#!/usr/bin/env python3
"""Statistics, blind sheet and verdict of the model lab (T77, REQ-101). Needs no network or backend.

The thresholds are `rules.json` (the same numbers as `criteria.md`, written before any run).

    verdict.py stats    --role R --control C --candidate X [--candidate Y] --results F... [--resources F...]
    verdict.py sheet    --role R --control C --candidate X --results F... --sheet-dir D --key-dir K [--seed N]
    verdict.py decide   --role R --control C --candidate X ... --results F... [--resources F...]
                        [--sheet-dir D --key-dir K]  [--output verdict.json]

`--results` are the JSONL of `run_candidate.py`; `--resources` are the JSONL of
`local-delegate benchmark --probe-process llama-server.exe` (rows with `label` and `resources`).
Sizes are compared in GiB (2**30 bytes).
"""

from __future__ import annotations

import argparse
import json
import math
import random
import re
import statistics
import sys
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
GIB = 1024**3
ANSWER = re.compile(r"^Preferencia[^:\n]*:\s*([ABab=])\s*$", re.MULTILINE)
PAIR = re.compile(r"^## Par (\d+)\b", re.MULTILINE)


def read_jsonl(paths: list[Path]) -> list[dict[str, Any]]:
    rows = []
    for path in paths:
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                rows.append(json.loads(line))
    return rows


def last_attempts(
    rows: list[dict[str, Any]], label: str, role: str
) -> dict[tuple[str, int], dict[str, Any]]:
    """The last non-discarded row per (case, run) of a label: a relaunched error replaces the old one."""
    out: dict[tuple[str, int], dict[str, Any]] = {}
    for row in rows:
        if row.get("label") == label and row.get("role") == role and not row.get("discarded"):
            out[(row["case"], int(row["run"]))] = row
    return out


def role_stats(rows: list[dict[str, Any]], label: str, role: str) -> dict[str, Any]:
    """Numbers of one model in one role (see criteria.md, Filtros y Calidad)."""
    runs = last_attempts(rows, label, role)
    quality_rows = [r for r in runs.values() if r["kind"] == "quality"]
    ceiling_rows = [r for r in runs.values() if r["kind"] == "ceiling"]
    auto = [r for r in quality_rows if not r["human"]]
    qualities = [
        float((r.get("score") or {}).get("quality") or 0.0) if r["outcome"] == "ok" else 0.0
        for r in auto
    ]
    forbidden = sum(len((r.get("score") or {}).get("forbidden_hits") or []) for r in quality_rows)
    english = sum(
        1
        for r in quality_rows
        if r.get("expect_lang") == "es" and r["outcome"] == "ok" and r.get("lang") == "en"
    )
    latencies = [
        r["latency_ms"]
        for r in quality_rows
        if r["outcome"] == "ok" and not r["cold"] and r["latency_ms"]
    ]
    return {
        "label": label,
        "calls": len(runs),
        "errors": sum(1 for r in runs.values() if r["outcome"] != "ok"),
        "ceiling_calls": len(ceiling_rows),
        "ceiling_failed": sum(1 for r in ceiling_rows if r["outcome"] != "ok"),
        "auto_calls": len(auto),
        "qa": round(statistics.fmean(qualities), 4) if qualities else None,
        "forbidden": forbidden,
        "english": english,
        "median_latency_ms": round(statistics.median(latencies)) if latencies else None,
    }


def resource_peaks(rows: list[dict[str, Any]], label: str) -> dict[str, float | None]:
    vram, host = [], []
    for row in rows:
        if row.get("label") != label or row.get("discarded"):
            continue
        res = row.get("resources") or {}
        if res.get("vram_dedicated_bytes_peak") is not None:
            vram.append(res["vram_dedicated_bytes_peak"] / GIB)
        if res.get("host_private_bytes_peak") is not None:
            host.append(res["host_private_bytes_peak"] / GIB)
    return {
        "vram_peak_gb": round(max(vram), 2) if vram else None,
        "host_ram_peak_gb": round(max(host), 2) if host else None,
    }


# --------------------------------------------------------------------------- blind sheet


def balanced_sides(rng: random.Random, n: int) -> list[bool]:
    """True = candidate is A. Half and half (the extra one at random), shuffled."""
    sides = [True] * (n // 2) + [False] * (n // 2) + ([rng.random() < 0.5] if n % 2 else [])
    rng.shuffle(sides)
    return sides


def human_pairs(
    rows: list[dict[str, Any]], role: str, control: str, candidate: str
) -> list[dict[str, Any]]:
    a = last_attempts(rows, candidate, role)
    b = last_attempts(rows, control, role)
    keys = sorted(
        k
        for k in a
        if k in b and a[k]["human"] and a[k]["outcome"] == "ok" and b[k]["outcome"] == "ok"
    )
    return [
        {"case": k[0], "run": k[1], "candidate": a[k]["response"], "control": b[k]["response"]}
        for k in keys
    ]


def _fence(text: str) -> str:
    longest = max((len(m) for m in re.findall(r"`+", text)), default=0)
    return "`" * max(3, longest + 1)


def build_sheet(pairs: list[dict[str, Any]], candidate: str, control: str, seed: int):
    rng = random.Random(seed)
    sides = balanced_sides(rng, len(pairs))
    key: dict[str, Any] = {"candidate": candidate, "control": control, "seed": seed, "pairs": {}}
    out = [
        f"# Hoja ciega: {len(pairs)} pares",
        "",
        (
            "Lee cada par y escribe `A`, `B` o `=` (empate) después de `Preferencia:`. Elige la "
            "respuesta que diga lo correcto con menos relleno y sin inventar. No hay nombres de "
            "modelo en esta hoja."
        ),
        "",
    ]
    for number, (pair, cand_is_a) in enumerate(zip(pairs, sides, strict=True), start=1):
        first, second = (
            (pair["candidate"], pair["control"])
            if cand_is_a
            else (pair["control"], pair["candidate"])
        )
        key["pairs"][str(number)] = {
            "case": pair["case"],
            "run": pair["run"],
            "A": candidate if cand_is_a else control,
        }
        for tag, text in (("A", first), ("B", second)):
            fence = _fence(text)
            out += [
                f"## Par {number}" if tag == "A" else "",
                f"### Respuesta {tag}",
                fence,
                text.strip(),
                fence,
                "",
            ]
        out += ["Preferencia (A/B/=): ", ""]
    return "\n".join(out) + "\n", key


def read_answers(sheet_text: str, key: dict[str, Any]) -> dict[str, int]:
    """Wins, lost and ties of the candidate; unanswered pairs are not counted."""
    wins = lost = ties = 0
    chunks = PAIR.split(sheet_text)  # [head, n1, body1, n2, body2, ...]
    for number, body in zip(chunks[1::2], chunks[2::2], strict=True):
        found = ANSWER.findall(body)
        if not found:
            continue
        answer = found[-1].upper()
        if answer == "=":
            ties += 1
            continue
        a_label = key["pairs"][number]["A"]
        winner = (
            a_label
            if answer == "A"
            else (key["control"] if a_label == key["candidate"] else key["candidate"])
        )
        if winner == key["candidate"]:
            wins += 1
        else:
            lost += 1
    return {"wins": wins, "lost": lost, "ties": ties}


# --------------------------------------------------------------------------- decision


def decide(
    role: str,
    control: dict[str, Any],
    candidate: dict[str, Any],
    resources: dict[str, float | None],
    control_resources: dict[str, float | None],
    blind: dict[str, int] | None,
    rules: dict[str, Any],
    has_human_cases: bool,
) -> dict[str, Any]:
    gates, quality, blind_rules = rules["gates"], rules["quality"], rules["blind"]
    reasons: list[str] = []

    def check(name: str, ok: bool, why: str) -> bool:
        if not ok:
            reasons.append(f"{name}: {why}")
        return ok

    vram, host = resources["vram_peak_gb"], resources["host_ram_peak_gb"]
    g1 = check("G1", vram is not None and host is not None, "sin medida de recursos")
    if vram is not None and host is not None:
        g1 = (
            check(
                "G1",
                vram <= gates["vram_peak_gb_max"],
                f"VRAM {vram} GiB > {gates['vram_peak_gb_max']}",
            )
            and g1
        )
        g1 = (
            check(
                "G1",
                host <= gates["host_ram_peak_gb_max"],
                f"RAM {host} GiB > {gates['host_ram_peak_gb_max']}",
            )
            and g1
        )
    g2 = check("G2", candidate["errors"] <= gates["max_errors"], f"{candidate['errors']} errores")
    g2 = check("G2", candidate["ceiling_failed"] == 0, "falla un caso techo") and g2
    g2 = check("G2", candidate["calls"] > 0, "sin llamadas") and g2
    g3 = check(
        "G3",
        candidate["english"] <= gates["max_english_when_spanish_expected"],
        f"{candidate['english']} respuestas en inglés",
    )
    factor = gates["latency_factor_max"][role]
    c_ms, k_ms = candidate["median_latency_ms"], control["median_latency_ms"]
    ratio = round(c_ms / k_ms, 3) if c_ms and k_ms else None
    g4 = check("G4", ratio is not None and ratio <= factor, f"latencia {ratio}x > {factor}x")

    qa, qa_ctrl = candidate["qa"], control["qa"]
    q1 = check(
        "Q1",
        qa is not None and qa >= quality["absolute_floor"],
        f"qa {qa} < suelo {quality['absolute_floor']}",
    )
    q2 = check(
        "Q2",
        qa is not None
        and qa_ctrl is not None
        and qa >= qa_ctrl
        and candidate["forbidden"] <= control["forbidden"],
        f"qa {qa} frente a {qa_ctrl} o más términos prohibidos ({candidate['forbidden']} frente a {control['forbidden']})",
    )

    blind_block = blind_adv = False
    if blind is not None:
        decided = blind["wins"] + blind["lost"]
        if decided >= blind_rules["min_pairs"]:
            blind_block = blind["lost"] > blind["wins"]
            needed = math.ceil(blind_rules["required_wins_fraction"] * decided)
            blind_adv = blind["wins"] >= needed and blind["wins"] > blind["lost"]
    elif has_human_cases:
        reasons.append("ciega: sin hoja contestada; no da ventaja ni block")
    check("Block", not blind_block, "pierde más pares a ciegas de los que gana")

    adv_a = (
        qa is not None and qa_ctrl is not None and qa >= qa_ctrl + quality["margin_over_incumbent"]
    )
    light = (ratio is not None and ratio <= quality["faster_factor"]) or (
        vram is not None
        and control_resources["vram_peak_gb"] is not None
        and control_resources["vram_peak_gb"] - vram >= quality["vram_saving_gb"]
    )
    adv_c = q2 and light
    edge = adv_a or blind_adv or adv_c
    check(
        "Ventaja",
        edge,
        "ni +0,05 de qa, ni ventaja a ciegas, ni claramente más ligero (empate: se queda el control)",
    )
    wins = all([g1, g2, g3, g4, q1, q2, not blind_block, edge])
    return {
        "role": role,
        "candidate": candidate["label"],
        "control": control["label"],
        "wins": wins,
        "edge": {"a_quality": adv_a, "b_blind": blind_adv, "c_light": adv_c},
        "latency_ratio": ratio,
        "blind": blind,
        "stats": candidate,
        "resources": resources,
        "reasons": reasons,
    }


# --------------------------------------------------------------------------- cli


def _load(args: argparse.Namespace):
    rules = json.loads(args.rules.read_text(encoding="utf-8"))
    rows = read_jsonl(args.results)
    res_rows = read_jsonl(args.resources or [])
    return rules, rows, res_rows


def cmd_stats(args: argparse.Namespace) -> int:
    _rules, rows, res_rows = _load(args)
    for label in [args.control, *args.candidate]:
        print(
            json.dumps(
                {**role_stats(rows, label, args.role), **resource_peaks(res_rows, label)},
                ensure_ascii=False,
            )
        )
    return 0


def cmd_sheet(args: argparse.Namespace) -> int:
    _rules, rows, _ = _load(args)
    for candidate in args.candidate:
        pairs = human_pairs(rows, args.role, args.control, candidate)
        if not pairs:
            print(f"{candidate}: no human pairs (both models need ok answers on the same cases)")
            continue
        text, key = build_sheet(pairs, candidate, args.control, args.seed)
        args.sheet_dir.mkdir(parents=True, exist_ok=True)
        args.key_dir.mkdir(parents=True, exist_ok=True)
        (args.sheet_dir / f"sheet-{candidate}.md").write_text(text, encoding="utf-8", newline="\n")
        (args.key_dir / f"key-{candidate}.json").write_text(
            json.dumps(key, indent=1), encoding="utf-8", newline="\n"
        )
        print(f"{candidate}: {len(pairs)} pairs")
    return 0


def cmd_decide(args: argparse.Namespace) -> int:
    rules, rows, res_rows = _load(args)
    cases = json.loads((HERE / "cases.json").read_text(encoding="utf-8"))["roles"][args.role][
        "cases"
    ]
    has_human = any(c.get("human") for c in cases)
    control = role_stats(rows, args.control, args.role)
    control_res = resource_peaks(res_rows, args.control)
    results = []
    for candidate in args.candidate:
        blind = None
        if args.sheet_dir and args.key_dir:
            sheet, key = (
                args.sheet_dir / f"sheet-{candidate}.md",
                args.key_dir / f"key-{candidate}.json",
            )
            if sheet.exists() and key.exists():
                blind = read_answers(
                    sheet.read_text(encoding="utf-8"), json.loads(key.read_text(encoding="utf-8"))
                )
        results.append(
            decide(
                args.role,
                control,
                role_stats(rows, candidate, args.role),
                resource_peaks(res_rows, candidate),
                control_res,
                blind,
                rules,
                has_human,
            )
        )
    winners = sorted(
        (r for r in results if r["wins"]),
        key=lambda r: (-(r["stats"]["qa"] or 0), r["stats"]["median_latency_ms"] or 0),
    )
    verdict = {
        "role": args.role,
        "control": args.control,
        "outcome": f"gana {winners[0]['candidate']}" if winners else f"se queda {args.control}",
        "candidates": results,
    }
    text = json.dumps(verdict, ensure_ascii=False, indent=1)
    if args.output:
        args.output.write_text(text + "\n", encoding="utf-8", newline="\n")
    print(text)
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="cmd", required=True)
    for name, func in (("stats", cmd_stats), ("sheet", cmd_sheet), ("decide", cmd_decide)):
        p = sub.add_parser(name)
        p.add_argument("--role", required=True, choices=["mechanical", "long", "code", "vision"])
        p.add_argument("--control", required=True)
        p.add_argument("--candidate", action="append", required=True)
        p.add_argument("--results", type=Path, nargs="+", required=True)
        p.add_argument("--resources", type=Path, nargs="*")
        p.add_argument("--rules", type=Path, default=HERE / "rules.json")
        p.set_defaults(func=func)
        if name in ("sheet", "decide"):
            p.add_argument("--sheet-dir", type=Path, required=name == "sheet")
            p.add_argument("--key-dir", type=Path, required=name == "sheet")
        if name == "sheet":
            p.add_argument("--seed", type=int, default=1)
        if name == "decide":
            p.add_argument("--output", type=Path)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
