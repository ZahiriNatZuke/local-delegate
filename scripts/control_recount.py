#!/usr/bin/env python3
"""Second count of `control_measurement.py` from the transcripts its runs left.

The bench counts any ranged `Read` of the big file as "the file entered the context", and any
`local_*` usage row as "delegated", even one the mod made on its own or one that failed. This script
counts again with two stricter questions, fixed before the totals of the measurement were known:

- `asked`: the model itself called a `local_*` tool on the file, and the call worked.
- `light`: the answer has the planted value, and what `Read`, `Grep` and the shell returned from the
  file is at most `LIGHT_SHARE` of its size.

A default changes only if the official rule and both recounts say `remove`.

    python scripts/control_recount.py --bench D:/ld-control
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import _claude_bench as bench
import control_measurement as control

LIGHT_SHARE = 0.20
READERS = ("Read", "Grep", "Bash", "PowerShell")
FILES = ("notes.md", "service.log")


def calls(events: list[dict]) -> list[tuple[str, dict, dict]]:
    """(tool name, input, result) of the main thread, in order."""
    uses: dict[str, dict] = {}
    results: dict[str, dict] = {}
    for event in events:
        if event.get("isSidechain"):
            continue
        content = (event.get("message") or {}).get("content")
        for block in content if isinstance(content, list) else []:
            if block.get("type") == "tool_use":
                uses[block["id"]] = block
            elif block.get("type") == "tool_result":
                results[block.get("tool_use_id", "")] = block
    return [(u["name"], u.get("input") or {}, results.get(i) or {}) for i, u in uses.items()]


def recount(events: list[dict], file: Path) -> dict:
    """`asked`, and the share of `file` that the reading tools loaded into the context."""
    asked = False
    loaded = 0
    for name, entry, result in calls(bench.without_mod_summaries(events)):
        text = bench._text(result.get("content"))
        if name.startswith(bench.LOCAL_PREFIX) and not name.endswith("local_status"):
            on_file = bench._same_path(str(entry.get("path", "")), file)
            failed = bool(result.get("is_error")) or "[local-delegate error]" in text[:200]
            asked = asked or (on_file and not failed)
        elif (
            name in READERS
            and not result.get("is_error")
            # A `Grep` over the folder can only bring text of its one big file.
            and (name == "Grep" or file.name in json.dumps(entry))
        ):
            loaded += len(text.encode("utf-8"))
    return {"asked": asked, "share": round(loaded / file.stat().st_size, 3)}


def transcript(session_id: str, projects: Path) -> list[dict]:
    (path,) = projects.glob(f"*/{session_id}.jsonl")
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


def big_file(events: list[dict]) -> Path:
    folder = Path(next(e["cwd"] for e in events if e.get("cwd")))
    (file,) = [folder / name for name in FILES if (folder / name).is_file()]
    return file


def recounted(rows: list[dict], projects: Path) -> list[dict]:
    out = []
    for row in rows:
        if row["valid"]:
            events = transcript(row["session_id"], projects)
            row = {**row, **recount(events, big_file(events))}
            row["light"] = row["answer_ok"] and row["share"] <= LIGHT_SHARE
        out.append(row)
    return out


def verdicts(rows: list[dict], without_arm: str) -> dict[str, dict]:
    """The rule of REQ-011 with the official count and with each recount."""

    def by(delegated: str, correct: str) -> dict:
        view = [
            {**r, "delegated": r[delegated], "correct": r[correct]} if r["valid"] else r
            for r in rows
        ]
        return control.compare(view, without_arm)

    return {
        "official": by("delegated", "correct"),
        "asked": by("asked", "correct"),
        "light": by("asked", "light"),
    }


def final(counts: dict[str, dict]) -> str:
    names = {c["verdict"] for c in counts.values()}
    if names == {"remove"}:
        return "remove"
    return "inconclusive" if "inconclusive" in names else "keep"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    parser.add_argument("--bench", type=Path, required=True)
    parser.add_argument("--projects", type=Path, default=Path.home() / ".claude" / "projects")
    args = parser.parse_args()
    rows = recounted(control.read_rows(args.bench / "results.jsonl"), args.projects)
    fields = ("delegated", "asked", "correct", "light", "answer_ok")
    for arm in control.ARMS:
        valid = [r for r in rows if r["arm"] == arm and r["valid"]]
        cells = " ".join(f"{f}={sum(bool(r[f]) for r in valid)}" for f in fields)
        cost = sum(r["cost_usd"] for r in valid)
        print(f"{arm:10} valid={len(valid)} {cells} cost_usd={cost:.2f}")
    for arm in ("no_pinned", "no_memory"):
        counts = verdicts(rows, arm)
        print(f"\n{arm}: {final(counts)}")
        for name, count in counts.items():
            print(f"  {name:9} {json.dumps(count)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
