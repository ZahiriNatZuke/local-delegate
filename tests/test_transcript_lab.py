"""Tests for the blind sheet of the transcript lab (T78, REQ-089). No backend."""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path(__file__).parents[1]


def _load():
    lab = ROOT / "scripts" / "transcript_lab.py"
    spec = importlib.util.spec_from_file_location("transcript_lab", lab)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules["transcript_lab"] = module
    spec.loader.exec_module(module)
    return module


tl = _load()


def _kept(n: int) -> list[dict]:
    return [
        {
            "row": {
                "name": f"sess{i}",
                "stat_turns": i,
                "stat_tool_calls": 2,
                "stat_errors": 0,
                "stat_edited": 1,
            },
            "raw": f"RAWTEXT{i}",
            "digest": f"DIGESTTEXT{i}",
        }
        for i in range(n)
    ]


def test_sheet_hides_the_origin_and_key_resolves_it():
    sheet, key = tl.blind_sheet(_kept(8), seed=3)
    assert "sess" not in sheet
    for pair in key["pairs"]:
        n = int(pair["pair"]) - 1
        block = sheet.split(f"## Sesión {pair['pair']}")[1].split("## Sesión")[0]
        a = block.split("### Resumen A")[1].split("### Resumen B")[0]
        want = f"RAWTEXT{n}" if pair["A"] == "raw" else f"DIGESTTEXT{n}"
        assert want in a
    assert {p["A"] for p in key["pairs"]} == {"raw", "digest"}
    assert sheet.count("Preferencia (A/B/=)") == 8


def test_same_seed_same_sheet_other_seed_other_order():
    a = tl.blind_sheet(_kept(12), seed=1)
    assert a == tl.blind_sheet(_kept(12), seed=1)
    assert a[1]["pairs"] != tl.blind_sheet(_kept(12), seed=2)[1]["pairs"]


def test_write_blind_keeps_key_apart(tmp_path):
    sheet, key = tl.write_blind(_kept(2), 5, tmp_path / "s", tmp_path / "k")
    assert sheet.parent != key.parent
    assert json.loads(key.read_text(encoding="utf-8"))["seed"] == 5
    assert "RAWTEXT" not in key.read_text(encoding="utf-8")


def test_run_lab_keeps_both_summaries_without_backend(tmp_path):
    lines = [
        {"type": "user", "message": {"role": "user", "content": "hola"}, "sessionId": "x"},
        {
            "type": "assistant",
            "message": {"role": "assistant", "content": [{"type": "text", "text": "ok"}]},
        },
    ]
    p = tmp_path / "s.jsonl"
    p.write_text("\n".join(json.dumps(x) for x in lines) + "\n", encoding="utf-8")
    kept: list[dict] = []
    result = tl.run_lab([p], {}, lambda text: "sum", kept)
    if result["transcripts"][0].get("kind"):
        assert kept[0]["raw"] == "sum" and kept[0]["digest"] == "sum"
