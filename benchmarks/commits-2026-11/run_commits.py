#!/usr/bin/env python3
"""Run the commit-message corpus of this folder through the production tool (T71, REQ-093).

One model per invocation: `LOCAL_DELEGATE_MODEL_CODE=<model>` is set for a child process per case, so
the real `server.local_commit_msg(path=...)` path (prompt, language rule, map-reduce for big diffs)
is what is measured. No fallback, no cooldown, and a throwaway usage log, so the real log stays clean.
The output is a JSONL with the fields `pair_sheet.py generate-commit` reads (`label`, `case`, `run`,
`outcome`, `discarded`, `response`). It is resumable: a case already in the file is not run again.

This script never reads or prints the environment: the endpoint key, if any, is inherited by the child.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
import time
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
MARK = "COMMIT_JSON:"
ERROR_PREFIX = "[local-delegate error]"
Caller = Callable[[str, Path, argparse.Namespace], dict[str, object]]


def child_run(source: Path) -> int:
    """Child mode: ONE call to the production tool, with the environment the parent already set."""
    from local_delegate import server

    start = time.perf_counter()
    try:
        text = server.local_commit_msg(path=str(source))
    except Exception as exc:  # an exception is also a result of the run
        text = f"{ERROR_PREFIX} {type(exc).__name__}: {exc}"
    ms = round((time.perf_counter() - start) * 1000)
    print(MARK + json.dumps({"text": text, "latency_ms": ms}))  # ASCII only
    return 0


def call_in_child(model: str, source: Path, args: argparse.Namespace) -> dict[str, object]:
    log_dir = Path(args.work_dir)
    log_dir.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ)
    env.pop("LOCAL_DELEGATE_LOG", None)  # an explicit log would win over LOG_DIR
    env.update(
        {
            "LOCAL_DELEGATE_MODEL_CODE": model,
            "LOCAL_DELEGATE_FALLBACK": "0",
            "LOCAL_DELEGATE_COOLDOWN": "0",
            "LOCAL_DELEGATE_ALLOWED_DIRS": "",
            "LOCAL_DELEGATE_LOG_DIR": str(log_dir),
        }
    )
    if args.endpoint:
        env["LOCAL_DELEGATE_BASE_URL"] = args.endpoint
    process = subprocess.run(
        [sys.executable, str(Path(__file__).resolve()), "--child", "--source", str(source)],
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=args.timeout,
        check=False,
    )
    for line in process.stdout.splitlines():
        if line.startswith(MARK):
            return json.loads(line[len(MARK) :])
    return {"text": f"{ERROR_PREFIX} child exited {process.returncode} without a result"}


def make_row(label: str, model: str, case: str, result: dict[str, object]) -> dict[str, object]:
    text = str(result.get("text") or "")
    failed = not text.strip() or text.startswith(ERROR_PREFIX)
    return {
        "schema_version": 2,
        "ts": datetime.now(UTC).isoformat(),
        "label": label,
        "model": model,
        "case": case,
        "role": "code",
        "kind": "quality",
        "run": 1,
        "attempt": 1,
        "outcome": "error" if failed else "ok",
        "discarded": False,
        "latency_ms": result.get("latency_ms"),
        "response": text,
    }


def done_cases(output: Path, label: str) -> set[str]:
    if not output.exists():
        return set()
    seen = set()
    for line in output.read_text(encoding="utf-8").splitlines():
        if line.strip():
            row = json.loads(line)
            if row.get("label") == label and row.get("outcome") == "ok":
                seen.add(row["case"])
    return seen


def run(args: argparse.Namespace, caller: Caller = call_in_child) -> int:
    data = json.loads(args.cases.read_text(encoding="utf-8"))
    cases = [c["id"] for c in data["cases"] if not args.only or c["id"] in args.only]
    sources = args.cases.parent / "fuentes"
    already = done_cases(args.output, args.label)
    todo = [c for c in cases if c not in already]
    print(f"{len(todo)} to run of {len(cases)} ({len(already)} already done) as {args.label}")
    if args.dry:
        for case in todo:
            print(f"  would run {case}")
        return 0
    args.output.parent.mkdir(parents=True, exist_ok=True)
    for case in todo:
        source = sources / next(c["source_file"] for c in data["cases"] if c["id"] == case)
        row = make_row(args.label, args.model, case, caller(args.model, source, args))
        with args.output.open("a", encoding="utf-8", newline="\n") as fh:
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")
        print(f"  {case}: {row['outcome']} ({row['latency_ms']} ms)")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", help="value of LOCAL_DELEGATE_MODEL_CODE for the child")
    parser.add_argument("--label", help="label written in each row (the model id)")
    parser.add_argument("--cases", type=Path, default=HERE / "cases.json")
    parser.add_argument("--output", type=Path, help="JSONL to append to")
    parser.add_argument("--only", action="append", help="run only this case id (repeatable)")
    parser.add_argument("--endpoint", default=None, help="BASE_URL /v1; default the environment's")
    parser.add_argument("--timeout", type=float, default=600.0, help="per case, in seconds")
    parser.add_argument(
        "--work-dir", type=Path, default=Path(tempfile.gettempdir()) / "commits-log"
    )
    parser.add_argument("--dry", action="store_true", help="print the plan and call nothing")
    parser.add_argument("--child", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--source", type=Path, help=argparse.SUPPRESS)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.child:
        return child_run(args.source)
    if not (args.model and args.label and args.output):
        build_parser().error("--model, --label and --output are required")
    return run(args)


if __name__ == "__main__":
    raise SystemExit(main())
