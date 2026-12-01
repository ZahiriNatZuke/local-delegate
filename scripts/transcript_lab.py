"""Lab for REQ-089 (T68): the summary of a raw transcript JSONL against the condensed one.

Without `--run` nothing is spent: for each transcript it only measures the shape and the sizes
(raw characters, condensed characters, turns, tools, errors). With `--run` it also asks
`local_summarize` for both summaries (local backend; the raw one is sent as `text` with the
condensing switched off) and records the sizes and times of the answers.

The output keeps shapes, sizes and the score you give with `--score NAME=good|ok|bad`; never
the content of a transcript or of a summary (REQ-089). Developer tool: it lives in `scripts/`.

    python scripts/transcript_lab.py a.jsonl b.jsonl c.jsonl --out lab.json
    python scripts/transcript_lab.py a.jsonl b.jsonl c.jsonl --run --score a=good --out lab.json
    python scripts/transcript_lab.py a.jsonl b.jsonl --run --sheet-dir DIR --key-dir OTHER --seed 7

`--sheet-dir` writes a blind sheet (the two summaries of each session as A/B in random order, with
the seed recorded) for a judge who has not seen the sessions; `--key-dir` writes which letter is the
raw summary and which the condensed one. Both stay out of the repository: they hold summaries.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import sys
import time
from collections.abc import Callable
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from local_delegate import transcript_digest

Summarize = Callable[[str], str]
NL = "\n"


def measure(
    path: Path,
    scores: dict[str, str],
    summarize: Summarize | None = None,
    keep: dict[str, str] | None = None,
) -> dict:
    """The row of one transcript: shape and sizes only (and the answers' sizes with `summarize`)."""
    raw = path.read_text(encoding="utf-8", errors="replace")
    d = transcript_digest.digest(raw)
    row: dict = {"name": path.stem, "raw_chars": len(raw), "kind": d.kind if d else None}
    if d is None:
        row["note"] = "not recognised as a transcript"
        return row
    row.update(
        digest_chars=len(d.text),
        ratio=round(len(d.text) / max(len(raw), 1), 4),
        **{f"stat_{k}": v for k, v in d.stats.items()},
        score=scores.get(path.stem),
    )
    if summarize is not None:
        for label, text in (("raw", raw), ("digest", d.text)):
            started = time.monotonic()
            answer = summarize(text)
            row[f"{label}_summary_chars"] = len(answer)
            row[f"{label}_seconds"] = round(time.monotonic() - started, 2)
            if keep is not None:
                keep[label] = answer
    return row


def run_lab(
    paths: list[Path],
    scores: dict[str, str],
    summarize: Summarize | None,
    kept: list[dict] | None = None,
) -> dict:
    rows = []
    for p in paths:
        keep: dict[str, str] = {}
        row = measure(p, scores, summarize, keep)
        rows.append(row)
        if kept is not None and {"raw", "digest"} <= keep.keys():
            kept.append({"row": row, "raw": keep["raw"], "digest": keep["digest"]})
    return {"transcripts": rows, "spent": summarize is not None}


SHEET_QUESTIONS = (
    "- **Inventa (si/no)**: ",
    "- **Cubre lo principal (si/parcial/no)**: ",
    "- **Útil para retomar la sesión (si/no)**: ",
)


def _describe(row: dict) -> str:
    return (
        f"{row.get('stat_turns', 0)} turnos, {row.get('stat_tool_calls', 0)} llamadas a "
        f"herramientas, {row.get('stat_errors', 0)} errores, "
        f"{row.get('stat_edited', 0)} ficheros editados"
    )


def blind_sheet(kept: list[dict], seed: int) -> tuple[str, dict]:
    """The blind sheet (Markdown) and its key. A/B is shuffled per session with `seed`."""
    rng = random.Random(seed)
    parts: list[str] = []
    key: dict = {"seed": seed, "pairs": []}
    for index, item in enumerate(kept, start=1):
        first, second = ("raw", "digest") if rng.random() < 0.5 else ("digest", "raw")
        label = f"{index:02d}"
        key["pairs"].append(
            {"pair": label, "session": item["row"]["name"], "A": first, "B": second}
        )
        parts.append(f"## Sesión {label}{NL}{NL}Forma de la sesión: {_describe(item['row'])}.{NL}")
        for letter, source in (("A", first), ("B", second)):
            parts.append(f"### Resumen {letter}{NL}{NL}{item[source].strip()}{NL}")
        parts.append(
            f"### Preguntas{NL}{NL}"
            + "".join(f"{q}{NL}" for q in SHEET_QUESTIONS)
            + f"- **Preferencia (A/B/=)**: {NL}"
        )
    body = NL.join(parts)
    digest = hashlib.sha256(body.encode("utf-8")).hexdigest()
    head = (
        f"# Hoja: resúmenes de sesiones, a ciegas{NL}{NL}Hoja: {digest}{NL}Semilla: {seed}{NL}{NL}"
        "En cada sesión hay dos resúmenes (A y B) de la misma conversación entre una persona y un "
        "asistente de código. No ves la sesión: juzga cada resumen por lo que dice, si es coherente "
        "y si te permitiría retomar el trabajo. Escribe la respuesta detrás de los dos puntos de "
        f"cada línea.{NL}{NL}"
    )
    return head + body, key


def write_blind(kept: list[dict], seed: int, sheet_dir: Path, key_dir: Path) -> tuple[Path, Path]:
    sheet, key = blind_sheet(kept, seed)
    sheet_dir.mkdir(parents=True, exist_ok=True)
    key_dir.mkdir(parents=True, exist_ok=True)
    sheet_path = sheet_dir / "transcript-sheet.md"
    key_path = key_dir / "transcript-key.json"
    sheet_path.write_text(sheet, encoding="utf-8")
    key_path.write_text(json.dumps(key, indent=2, ensure_ascii=False) + NL, encoding="utf-8")
    return sheet_path, key_path


def _backend_summarize() -> Summarize:
    from local_delegate import server

    def summarize(text: str) -> str:
        # The raw transcript would be condensed again: a first line that is not JSON makes the
        # detector skip it, so the model gets the raw text. A digest is plain text already.
        body = "# raw transcript" + chr(10) + text if transcript_digest.detect(text) else text
        return server.local_summarize(text=body)

    return summarize


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("paths", nargs="+", type=Path)
    parser.add_argument("--run", action="store_true", help="also summarize both (local backend)")
    parser.add_argument("--score", action="append", default=[], metavar="NAME=good|ok|bad")
    parser.add_argument("--out", type=Path)
    parser.add_argument("--sheet-dir", type=Path, help="blind sheet for a judge (needs --run)")
    parser.add_argument("--key-dir", type=Path, help="where the A/B key goes (not the sheet's)")
    parser.add_argument("--seed", type=int, default=20261130, help="A/B shuffle seed")
    args = parser.parse_args(argv)
    scores = dict(item.split("=", 1) for item in args.score if "=" in item)
    if bool(args.sheet_dir) != bool(args.key_dir) or (args.sheet_dir and not args.run):
        parser.error("--sheet-dir and --key-dir go together and need --run")
    if args.sheet_dir and args.sheet_dir.resolve() == args.key_dir.resolve():
        parser.error("the key must not live next to the sheet")
    kept: list[dict] = []
    result = run_lab(args.paths, scores, _backend_summarize() if args.run else None, kept)
    if args.sheet_dir:
        sheet_path, key_path = write_blind(kept, args.seed, args.sheet_dir, args.key_dir)
        print(f"sheet: {sheet_path}{NL}key: {key_path}", file=sys.stderr)
    text = json.dumps(result, indent=2, ensure_ascii=False)
    if args.out:
        args.out.write_text(text + "\n", encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
