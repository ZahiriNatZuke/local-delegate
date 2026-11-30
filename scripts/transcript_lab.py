"""Lab for REQ-089 (T68): the summary of a raw transcript JSONL against the condensed one.

Without `--run` nothing is spent: for each transcript it only measures the shape and the sizes
(raw characters, condensed characters, turns, tools, errors). With `--run` it also asks
`local_summarize` for both summaries (local backend; the raw one is sent as `text` with the
condensing switched off) and records the sizes and times of the answers.

The output keeps shapes, sizes and the score you give with `--score NAME=good|ok|bad`; never
the content of a transcript or of a summary (REQ-089). Developer tool: it lives in `scripts/`.

    python scripts/transcript_lab.py a.jsonl b.jsonl c.jsonl --out lab.json
    python scripts/transcript_lab.py a.jsonl b.jsonl c.jsonl --run --score a=good --out lab.json
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from collections.abc import Callable
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from local_delegate import transcript_digest

Summarize = Callable[[str], str]


def measure(path: Path, scores: dict[str, str], summarize: Summarize | None = None) -> dict:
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
    return row


def run_lab(paths: list[Path], scores: dict[str, str], summarize: Summarize | None) -> dict:
    return {
        "transcripts": [measure(p, scores, summarize) for p in paths],
        "spent": summarize is not None,
    }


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
    args = parser.parse_args(argv)
    scores = dict(item.split("=", 1) for item in args.score if "=" in item)
    result = run_lab(args.paths, scores, _backend_summarize() if args.run else None)
    text = json.dumps(result, indent=2, ensure_ascii=False)
    if args.out:
        args.out.write_text(text + "\n", encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
