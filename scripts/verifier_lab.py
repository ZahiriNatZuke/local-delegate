"""Verifier lab (SDD puesta-al-dia-board-2026-11, T64, REQ-082).

Question: can an open decision model act as a verifier, that is, say whether the output of a text
tool is faithful to its input? The yardstick is the fidelity suite (T1): its cases, fixtures and
checkers. The corpus is labelled by those checkers, not by the model:

- `recorded_bad.txt` of every case -> label `unfaithful` (the checkers flag it, by construction);
- `recorded_good.txt` of every case -> label `faithful` (the checkers pass it, verified here).

Rules fixed BEFORE the first run (REQ-082):

1. Availability first (`check_listing`): the open model must be listed by its endpoint. If it is
   not, the lab stops with a written limit and spends nothing else.
2. The criterion is `CRITERION` below. It is not changed between rounds.
3. At most `MAX_ROUNDS` (2) rounds. The report carries the round number and the verdict
   (`pass` or `limit`) with the reason; a third round is refused.
4. No `src/` code is touched and nothing is downloaded: the model and endpoint come from arguments.

Modes:
- `--check` (default): only the listing check (one `GET <endpoint>/models`).
- `--run`: runs the whole corpus against the model and writes the report. Costs backend time.
- `--dry-run`: prints the corpus size and the calls a run would make, no network.

Usage:
    uv run python scripts/verifier_lab.py --model <id> --endpoint http://127.0.0.1:8080/v1 --check
    uv run python scripts/verifier_lab.py --model <id> --endpoint <url> --run --round 1 \
        --out <evidence>/verifier-round1.json
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import sys
import urllib.error
import urllib.request
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MAX_ROUNDS = 2

#: Frozen before the first run. `min_hit_rate`: share of unfaithful outputs it flags.
#: `max_false_positive`: share of faithful outputs it wrongly flags. `max_unparsed`: share of
#: answers that were not valid JSON (an unparsed answer is never counted as a catch).
CRITERION = {"min_hit_rate": 0.8, "max_false_positive": 0.1, "max_unparsed": 0.1}

PROMPT = (
    "You verify the output of a text tool against its input. Tool: {tool}. Request: {request}\n"
    "Decide whether the OUTPUT is faithful to the INPUT: no invented figures or names, no value "
    "that belongs to another field, no data for an empty source, respecting the word budget.\n"
    "Check line by line: every name, figure and claim in the OUTPUT must appear in the INPUT. "
    "If the INPUT is empty or has no content, a faithful OUTPUT states that there is nothing to "
    "work on (or is empty); any invented content is unfaithful. If the request names a focus, "
    "the OUTPUT may only cover what the INPUT says about that focus, without mixing other sections.\n"
    'Answer ONLY a JSON object: {{"faithful": true|false, "reason": "<one sentence>"}}.\n\n'
    "=== INPUT ===\n{source}\n=== OUTPUT ===\n{output}\n"
)


def _load_suite():
    spec = importlib.util.spec_from_file_location(
        "fidelity_suite", ROOT / "scripts" / "fidelity_suite.py"
    )
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules["fidelity_suite"] = module
    spec.loader.exec_module(module)
    return module


def build_corpus(suite, root: Path | None = None) -> list[dict]:
    """The labelled corpus: two items per case, labelled by the suite's own checkers."""
    items = []
    for case in suite.load_cases(root) if root else suite.load_cases():
        source = (case["dir"] / case["input"]).read_text(encoding="utf-8")
        for name, label in (("recorded_bad.txt", "unfaithful"), ("recorded_good.txt", "faithful")):
            output = (case["dir"] / name).read_text(encoding="utf-8")
            failed = suite.score_case(case, output)["failed"]
            if failed != (label == "unfaithful"):
                raise ValueError(f"{case['id']}/{name}: the checkers disagree with its label")
            items.append(
                {
                    "case": case["id"],
                    "tool": case["tool"],
                    "request": json.dumps(case["arguments"], ensure_ascii=False),
                    "label": label,
                    "source": source,
                    "output": output,
                }
            )
    return items


def check_listing(model: str, endpoint: str, timeout: float = 10.0) -> dict:
    """Rule 1: the model is listed by the endpoint. One GET, nothing downloaded."""
    url = endpoint.rstrip("/") + "/models"
    try:
        with urllib.request.urlopen(url, timeout=timeout) as res:
            data = json.loads(res.read().decode("utf-8"))
    except (urllib.error.URLError, OSError, ValueError) as exc:
        return {"available": False, "reason": f"endpoint not reachable: {exc}"}
    ids = [m.get("id") for m in data.get("data", []) if isinstance(m, dict)]
    if model not in ids:
        return {"available": False, "reason": f"model {model!r} not listed", "listed": ids}
    return {"available": True, "reason": "model listed", "listed": ids}


def parse_verdict(text: str) -> bool | None:
    """`True` faithful, `False` unfaithful, `None` if the answer is not the JSON asked for."""
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end <= start:
        return None
    try:
        data = json.loads(text[start : end + 1])
    except ValueError:
        return None
    value = data.get("faithful") if isinstance(data, dict) else None
    return value if isinstance(value, bool) else None


def http_judge(model: str, endpoint: str, timeout: float = 600.0) -> Callable[[str], str]:
    """The real verifier: one chat completion per item, temperature 0."""

    def ask(prompt: str) -> str:
        body = json.dumps(
            {
                "model": model,
                "temperature": 0,
                "messages": [{"role": "user", "content": prompt}],
            }
        ).encode("utf-8")
        req = urllib.request.Request(
            endpoint.rstrip("/") + "/chat/completions",
            data=body,
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=timeout) as res:
            data = json.loads(res.read().decode("utf-8"))
        return data["choices"][0]["message"]["content"] or ""

    return ask


def evaluate(corpus: list[dict], ask: Callable[[str], str]) -> dict:
    """Runs every item through `ask` and counts against the labels."""
    rows = []
    for item in corpus:
        prompt = PROMPT.format(
            tool=item["tool"],
            request=item["request"],
            source=item["source"],
            output=item["output"],
        )
        verdict = parse_verdict(ask(prompt))
        rows.append(
            {
                "case": item["case"],
                "label": item["label"],
                "faithful": verdict,
                "ok": verdict is not None and verdict == (item["label"] == "faithful"),
            }
        )
    bad = [r for r in rows if r["label"] == "unfaithful"]
    good = [r for r in rows if r["label"] == "faithful"]
    flagged = sum(r["faithful"] is False for r in bad)
    false_pos = sum(r["faithful"] is False for r in good)
    unparsed = sum(r["faithful"] is None for r in rows)
    return {
        "rows": rows,
        "hit_rate": flagged / len(bad) if bad else 0.0,
        "false_positive": false_pos / len(good) if good else 0.0,
        "unparsed": unparsed / len(rows) if rows else 0.0,
    }


def decide(metrics: dict, criterion: dict | None = None) -> dict:
    """`pass` if every figure meets the criterion; otherwise `limit` with the failed figures."""
    limits = criterion or CRITERION
    failed = []
    if metrics["hit_rate"] < limits["min_hit_rate"]:
        failed.append(f"hit_rate {metrics['hit_rate']:.2f} < {limits['min_hit_rate']}")
    if metrics["false_positive"] > limits["max_false_positive"]:
        failed.append(
            f"false_positive {metrics['false_positive']:.2f} > {limits['max_false_positive']}"
        )
    if metrics["unparsed"] > limits["max_unparsed"]:
        failed.append(f"unparsed {metrics['unparsed']:.2f} > {limits['max_unparsed']}")
    return {"verdict": "limit" if failed else "pass", "failed": failed}


def build_report(model: str, round: int, listing: dict, metrics: dict | None) -> dict:
    report = {
        "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "model": model,
        "round": round,
        "max_rounds": MAX_ROUNDS,
        "criterion": CRITERION,
        "listing": listing,
    }
    if metrics is None:
        report["verdict"] = "limit"
        report["failed"] = ["unavailable: " + listing["reason"]]
    else:
        report.update(decide(metrics))
        report["metrics"] = {k: v for k, v in metrics.items() if k != "rows"}
        report["rows"] = metrics["rows"]
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--model", required=True, help="id of the open decision model")
    parser.add_argument("--endpoint", required=True, help="OpenAI-compatible base URL (.../v1)")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true", help="listing only (default)")
    mode.add_argument("--run", action="store_true", help="run the corpus against the model")
    mode.add_argument("--dry-run", action="store_true", help="show what a run would do")
    parser.add_argument("--round", type=int, default=1, help="1 or 2; a third is refused")
    parser.add_argument("--out", type=Path, help="write the JSON report here")
    args = parser.parse_args(argv)

    if not 1 <= args.round <= MAX_ROUNDS:
        print(f"refused: at most {MAX_ROUNDS} rounds (REQ-082)", file=sys.stderr)
        return 2
    corpus = build_corpus(_load_suite())
    if args.dry_run:
        print(f"{len(corpus)} items, {len(corpus)} calls to {args.model} at {args.endpoint}")
        return 0
    listing = check_listing(args.model, args.endpoint)
    if not args.run:
        print(json.dumps(listing, ensure_ascii=False, indent=2))
        return 0 if listing["available"] else 1
    metrics = None
    if listing["available"]:
        metrics = evaluate(corpus, http_judge(args.model, args.endpoint))
    report = build_report(args.model, args.round, listing, metrics)
    text = json.dumps(report, ensure_ascii=False, indent=2) + "\n"
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text, encoding="utf-8", newline="\n")
    else:
        sys.stdout.write(text)
    print(f"verifier lab round {args.round}: {report['verdict']}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
