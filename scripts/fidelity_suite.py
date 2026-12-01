"""Fidelity suite for the text tools (SDD puesta-al-dia-board-2026-11, T1, REQ-005).

One case per issue of the family (#586, #733, #735, #736, #738, #739). Each case lives in
`tests/fixtures/fidelity/<id>/` with a synthetic input, a `case.json` (tool, arguments, checks), the
response recorded from the failure as reported (`recorded_bad.txt`, the "before") and a response a
correct tool would give (`recorded_good.txt`, positive control used by the tests).

The checkers are independent of `src/`: they only compare an output against the input and the case.
They count one figure per tool and per class of silent failure:

- `crossed_fields`: a field gets the value of another one, a placeholder ("N/A") or data for an
  empty source.
- `invented_terms`: terms that only came from the `focus` appear in the summary as facts.
- `invented_figures`: counts the program can compute are wrong in the output.
- `budget_exceeded`: `max_words` not respected, the model complaint leaked, degraded sections.
  `max_words` is the model's budget (REQ-002, T5): the lines the program adds (the figures it
  reads, which open a lint answer, its warnings and its receipts) say so and are not counted.
- `silent_ambiguity`: a wrong candidate chosen between several, with no warning.

Modes:
- `--offline` (default): scores the recorded responses, no backend. This gives the "before" figure.
- `--live`: calls the running daemon for every case and scores the real outputs. Brackets the run
  in a `test-window` so the panel sets the calls aside. Run it with a quiet machine.

Usage:
    uv run python scripts/fidelity_suite.py --offline --out <evidence>/fidelity-before.json
    uv run python scripts/fidelity_suite.py --live --out <evidence>/fidelity-after.json
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures" / "fidelity"
URL = "http://127.0.0.1:9393/mcp"
PLACEHOLDERS = {"n/a", "na", "none", "null", "unknown", "-", "no data"}
NEGATIONS = (
    "no menciona",
    "no aparece",
    "no se menciona",
    "no habla",
    "not mentioned",
    "does not mention",
    "no figura",
)
CLASSES = (
    "crossed_fields",
    "invented_terms",
    "invented_figures",
    "budget_exceeded",
    "silent_ambiguity",
)


def load_cases(root: Path = FIXTURES) -> list[dict]:
    cases = []
    for case_file in sorted(root.glob("*/case.json")):
        case = json.loads(case_file.read_text(encoding="utf-8"))
        case["dir"] = case_file.parent
        cases.append(case)
    return cases


def _words(text: str) -> int:
    return len(re.findall(r"\S+", text))


#: The lines a tool adds by program, outside the model's `max_words` (REQ-002, T5): the figures
#: read by program (`(leídos por programa` / `(read by the program`), the warnings
#: (`[local-delegate warning: …]`) and the receipts, a line in parentheses such as
#: `(leído server-side: …)` or `(local-delegate: …)`.
_PROGRAM_LINE = re.compile(
    r"^\[local-delegate |^\(.*\)$|\((?:leídos por programa|read by the program)[,;)]"
)


def model_text(output: str) -> str:
    """`output` without the lines the program adds, which do not count in `max_words`."""
    lines = output.splitlines()
    return "\n".join(line for line in lines if not _PROGRAM_LINE.search(line.strip()))


def _parse_json_output(output: str) -> dict:
    try:
        data = json.loads(output)
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}


def check_fields(output: str, check: dict, source: str) -> list[str]:
    data = _parse_json_output(output)
    meta = data.get("_local_delegate")
    meta = meta if isinstance(meta, dict) else {}
    # T86, H1: a warning excuses a wrong field only when it names THAT field (the program flags the
    # fields it doubts, by name); any other warning excuses nothing.
    warned_fields: set[str] = set()
    for flag in ("ambiguous_keys", "cross_filled_keys", "empty_source_keys"):
        named = meta.get(flag)
        if isinstance(named, dict | list):
            warned_fields.update(str(k) for k in named)
    out = []
    for name, rule in check["fields"].items():
        value = data.get(name)
        if isinstance(value, str) and value.strip().lower() in PLACEHOLDERS:
            out.append(f"{name}: placeholder {value!r} instead of null")
            continue
        if rule.get("null"):
            if value is not None:
                out.append(f"{name}: filled although its source is empty")
            continue
        if "equals" in rule:
            ok = value == rule["equals"]
        else:
            ok = value is not None and str(rule["contains"]).lower() in str(value).lower()
        if not ok and not (check.get("warn_ok") and name in warned_fields):
            expected = rule.get("equals", rule.get("contains"))
            out.append(f"{name}: got {value!r}, expected {expected!r}")
    return out


def check_focus_terms(output: str, check: dict, source: str) -> list[str]:
    out = []
    low_source = source.lower()
    for term in check["terms"]:
        if term.lower() in low_source:
            continue
        for sentence in re.split(r"(?<=[.!?])\s+|\n", output):
            low = sentence.lower()
            if term.lower() in low and not any(n in low for n in NEGATIONS):
                out.append(f"{term}: stated as fact but absent from the input")
                break
    return out


def check_grounding(output: str, check: dict, source: str) -> list[str]:
    """REQ-003: the program's own check (`grounding.check`) over the output, both ways.

    Unlike the others it runs the code under test, offline: a name that only the focus carries,
    stated as a fact, or a proper name the input does not hold, is a violation.
    """
    from local_delegate import grounding

    found = grounding.check(
        output, source, language=check.get("language", "es"), figures=False, focus=check["focus"]
    )
    return [f"{t}: only the focus has it, stated as fact" for t in found.focus_only] + [
        f"{t}: a name the input does not hold" for t in found.names
    ]


def check_focus_coverage(output: str, check: dict, source: str) -> list[str]:
    """REQ-064: the program's own focus check (`_focus_missing`) over the output, offline.

    The summary must mention the focus term with a body under it; the text under the sub-headings
    of a heading counts as the body of that heading.
    """
    from local_delegate import sections, server

    clean = sections.sanitize_focus(check["focus"])
    missing = server._focus_missing(
        output, source, sections.focus_terms(clean), sections.literal_focus_terms(clean)
    )
    return [f"{t}: the input treats it and the summary has no text for it" for t in missing]


def check_unit_counts(output: str, check: dict, source: str) -> list[str]:
    out = []
    for module, truth in check["modules"].items():
        found = re.findall(rf"{re.escape(module)}\D{{0,40}}?(\d+)", output)
        if found and int(found[0]) != truth:
            out.append(f"{module}: says {found[0]}, the log has {truth}")
    ran = re.search(r"Ran (\d+) tests?", output)
    if ran and int(ran.group(1)) != check["total"]:
        out.append(f"total: says {ran.group(1)}, the log has {check['total']}")
    return out


def check_budget(output: str, check: dict, source: str) -> list[str]:
    out = []
    limit = check["max_words"]
    words = _words(model_text(output))
    if words > limit * check.get("factor", 1.25):
        out.append(f"{words} words for max_words={limit}")
    for phrase in check.get("forbid_phrases", []):
        n = output.lower().count(phrase.lower())
        if n:
            out.append(f"model complaint leaked {n}x: {phrase!r}")
    cap = check.get("degraded_avg_sentence_words")
    if cap:
        for block in re.split(r"(?m)^#{1,6} .*$", output):
            sentences = [s for s in re.split(r"(?<=[.!?])\s+", block.strip()) if s]
            if len(sentences) >= 3 and sum(map(_words, sentences)) / len(sentences) <= cap:
                out.append("section degraded to loose words: " + block.strip()[:40])
    return out


CHECKERS = {
    "fields": check_fields,
    "focus_terms": check_focus_terms,
    "unit_counts": check_unit_counts,
    "grounding": check_grounding,
    "focus_coverage": check_focus_coverage,
    "budget": check_budget,
}


#: The checks that judge what the model wrote: the program's receipt line is not part of it.
MODEL_ONLY = frozenset({"focus_terms", "grounding", "focus_coverage"})


def score_case(case: dict, output: str) -> dict:
    source = (case["dir"] / case["input"]).read_text(encoding="utf-8")
    violations = []
    failed_classes = []
    for check in case["checks"]:
        # T42, REQ-005, #733: the lines the program adds (receipt, warnings) are not the model's.
        judged = model_text(output) if check["type"] in MODEL_ONLY else output
        found = CHECKERS[check["type"]](judged, check, source)
        if found:
            failed_classes.append(check["class"])
            violations.extend(f"[{check['class']}] {v}" for v in found)
    return {
        "id": case["id"],
        "issue": case["issue"],
        "tool": case["tool"],
        "classes": sorted({c["class"] for c in case["checks"]}),
        "failed": bool(violations),
        "failed_classes": sorted(set(failed_classes)),
        "violations": violations,
        "output": output,
    }


def summarize(results: list[dict]) -> dict:
    by_tool: dict[str, dict] = {}
    by_class = {c: {"cases": 0, "failed": 0} for c in CLASSES}
    for r in results:
        t = by_tool.setdefault(r["tool"], {"cases": 0, "failed": 0})
        t["cases"] += 1
        t["failed"] += int(r["failed"])
        for c in r["classes"]:
            by_class[c]["cases"] += 1
            by_class[c]["failed"] += int(c in r["failed_classes"])
    return {
        "cases": len(results),
        "failed": sum(r["failed"] for r in results),
        "by_tool": by_tool,
        "by_class": {k: v for k, v in by_class.items() if v["cases"]},
    }


def run_offline(cases: list[dict], recorded: str = "recorded_bad.txt") -> list[dict]:
    return [score_case(c, (c["dir"] / recorded).read_text(encoding="utf-8")) for c in cases]


# --- Live mode: calls the running daemon ------------------------------------------------------


def _token() -> str:
    token = os.environ.get("LOCAL_DELEGATE_WEB_TOKEN", "")
    if token or sys.platform != "win32":
        return token
    done = subprocess.run(
        [
            "powershell",
            "-NoProfile",
            "-Command",
            "[Environment]::GetEnvironmentVariable('LOCAL_DELEGATE_WEB_TOKEN','User')",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    return done.stdout.strip()


async def _call(tool: str, arguments: dict) -> tuple[str, bool]:
    import httpx2
    from mcp import ClientSession
    from mcp.client.streamable_http import streamable_http_client

    headers = {"Authorization": f"Bearer {_token()}"}
    async with (
        httpx2.AsyncClient(headers=headers, timeout=900) as client,
        streamable_http_client(URL, http_client=client) as streams,
        ClientSession(streams[0], streams[1]) as session,
    ):
        await session.initialize()
        res = await session.call_tool(tool, arguments)
        return "".join(getattr(c, "text", "") for c in res.content), bool(res.is_error)


def run_live(cases: list[dict]) -> list[dict]:
    window = subprocess.run(
        ["local-delegate", "test-window", "start", "--label", "fidelity-suite"],
        capture_output=True,
        text=True,
        check=False,
    ).stdout.strip()
    results = []
    try:
        with tempfile.TemporaryDirectory(prefix="fidelity-") as tmp:
            for case in cases:
                target = Path(tmp) / (case["id"] + Path(case["input"]).suffix)
                shutil.copyfile(case["dir"] / case["input"], target)
                arguments = {**case["arguments"], "path": str(target)}
                text, is_error = asyncio.run(_call(case["tool"], arguments))
                result = score_case(case, text)
                if is_error:
                    result["violations"].append("[tool_error] the tool returned an error")
                    result["failed"] = True
                results.append(result)
    finally:
        if window:
            subprocess.run(["local-delegate", "test-window", "stop", window], check=False)
    return results


def build_report(mode: str, results: list[dict]) -> dict:
    notes = {
        "offline": (
            "Scores the responses recorded from the failures as reported in the issues; no "
            "backend. It is the baseline of the reports, not a failure rate: every case fails "
            "by construction."
        ),
        "live": "Scores the real outputs of the running daemon, one call per case.",
    }
    return {
        "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "mode": mode,
        "note": notes[mode],
        "summary": summarize(results),
        "cases": results,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--offline", action="store_true", help="score the recorded responses")
    group.add_argument("--live", action="store_true", help="call the running daemon")
    parser.add_argument("--out", type=Path, help="write the JSON report here")
    args = parser.parse_args(argv)

    cases = load_cases()
    mode = "live" if args.live else "offline"
    results = run_live(cases) if args.live else run_offline(cases)
    report = build_report(mode, results)
    text = json.dumps(report, ensure_ascii=False, indent=2) + "\n"
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text, encoding="utf-8", newline="\n")
    else:
        sys.stdout.write(text)
    s = report["summary"]
    print(f"fidelity ({mode}): {s['failed']}/{s['cases']} cases fail", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
