"""Tests for the model lab of benchmarks/modelos-2026-11 (T77, REQ-101). No network and no backend."""

from __future__ import annotations

import argparse
import importlib.util
import json
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[1]
# The lab folder is the one of `benchmarks/` that holds the candidates file.
LAB = next((ROOT / "benchmarks").glob("*/candidates.json")).parent
ROLES = ["mechanical", "long", "code", "vision"]


def _load(name: str, file: str):
    spec = importlib.util.spec_from_file_location(name, LAB / file)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


rc = _load("lab_run_candidate", "run_candidate.py")
vd = _load("lab_verdict", "verdict.py")
RULES = json.loads((LAB / "rules.json").read_text(encoding="utf-8"))
CANDIDATES = json.loads((LAB / "candidates.json").read_text(encoding="utf-8"))["candidates"]
CASES = json.loads((LAB / "cases.json").read_text(encoding="utf-8"))
SOURCE = json.loads((LAB / CASES["source_corpus"]).read_text(encoding="utf-8"))


def _cid(role: str, tool: str, *, ceiling: bool = False, key: str | None = None) -> str:
    """Id of the first case of the role with that tool (ids are Spanish names of the frozen corpus)."""
    for entry in CASES["roles"][role]["cases"]:
        has_key = key is None or key in (entry["call"].get("kwargs") or {})
        if entry["call"]["tool"] == tool and bool(entry.get("ceiling")) == ceiling and has_key:
            return entry["id"]
    raise LookupError((role, tool))


SUMMARIZE = _cid("mechanical", "local_summarize")
CLASSIFY = _cid("mechanical", "local_classify")
DELEGATE = _cid("mechanical", "local_delegate")
EXTRACT = _cid("long", "local_extract")
LINT = _cid("long", "local_lint_summary")
CEILING_LONG = _cid("long", "local_summarize", ceiling=True)
BOILERPLATE = _cid("code", "local_boilerplate")
EXPLAIN = _cid("code", "local_explain_code")
CEILING_CODE = _cid("code", "local_commit_msg", ceiling=True)
DESCRIBE = _cid("vision", "local_describe_image")
READ_FIGURES = _cid("vision", "local_describe_image", key="question_from_case")


# ------------------------------------------------------------------ the files themselves


def test_candidates_cover_every_role_with_one_control() -> None:
    names = [c["name"] for c in CANDIDATES]
    assert len(names) == len(set(names))
    for role in ROLES:
        in_role = [c for c in CANDIDATES if c["role"] == role]
        controls = [c for c in in_role if c["incumbent"]]
        assert len(controls) == 1 and controls[0]["name"] == CASES["roles"][role]["incumbent"]
        assert len(in_role) - 1 >= 3, f"{role} needs real candidates"


def test_candidates_fit_the_declared_budget_and_have_a_source() -> None:
    for cand in CANDIDATES:
        assert cand["vram_est_gb"] <= RULES["gates"]["vram_peak_gb_max"], cand["name"]
        assert cand["ram_est_gb"] <= RULES["gates"]["host_ram_peak_gb_max"], cand["name"]
        assert "${PORT}" in cand["cmd"] and "llama-server.exe" in cand["cmd"]
        if not cand["incumbent"]:
            assert cand["source"].startswith("https://huggingface.co/")
            assert cand["license"]
            for item in cand["files"]:
                assert item["gib"] > 0 and item["file"].endswith(".gguf")
                assert item["dest"] in cand["cmd"]
            if any("mmproj" in f["file"] for f in cand["files"]):
                assert "--mmproj" in cand["cmd"]


def test_no_secret_shaped_text_in_the_lab_files() -> None:
    secret = re.compile(
        r"(?i)(hf_[A-Za-z0-9]{20,}|api[_-]?key\s*[:=]\s*\S{8,}|sk-[A-Za-z0-9]{20,}|bearer\s+\S{20,})"
    )
    for path in LAB.glob("*"):
        if path.suffix in {".json", ".md", ".yaml", ".py"}:
            assert not secret.search(path.read_text(encoding="utf-8")), path.name


def test_stored_swap_config_matches_the_candidates() -> None:
    assert (LAB / "llama-swap-lab.yaml").read_text(encoding="utf-8") == rc.swap_config(CANDIDATES)


def test_cases_point_at_frozen_cases_of_the_same_role() -> None:
    frozen = {c["id"]: c for c in SOURCE["cases"]}
    for role, spec in CASES["roles"].items():
        assert role in ROLES
        for entry in spec["cases"]:
            case = frozen[entry["id"]]
            assert case["role"] == role
            assert case["tool"] == entry["call"]["tool"]
            if entry.get("ceiling"):
                assert case["kind"] == "techo"
            else:
                assert case["kind"] == "calidad"


def test_rules_numbers_are_the_ones_written_in_criteria_md() -> None:
    text = (LAB / "criteria.md").read_text(encoding="utf-8")
    gates = RULES["gates"]
    assert str(gates["vram_peak_gb_max"]).replace(".", ",") in text
    assert f"{gates['host_ram_peak_gb_max']:.0f} GB" in text
    assert str(RULES["quality"]["absolute_floor"]).replace(".", ",") in text
    for role, factor in gates["latency_factor_max"].items():
        assert f"`{role}` {str(factor).replace('.', ',')}x" in text


def test_every_frozen_source_verifies_and_loads() -> None:
    sys.path.insert(0, str(ROOT / "src"))
    from local_delegate import benchmark

    corpus = benchmark.load_corpus(LAB / CASES["source_corpus"])  # raises on a hash mismatch
    assert {c.id for c in corpus.cases} >= {
        e["id"] for r in CASES["roles"].values() for e in r["cases"]
    }


# ------------------------------------------------------------------ run_candidate


def _entry(case_id: str) -> dict:
    return next(e for r in CASES["roles"].values() for e in r["cases"] if e["id"] == case_id)


def _raw(case_id: str) -> dict:
    return next(c for c in SOURCE["cases"] if c["id"] == case_id)


def test_build_call_path_text_fields_and_boilerplate(tmp_path: Path) -> None:
    src = tmp_path / "in.txt"
    src.write_text("hola mundo\n", encoding="utf-8")
    tool, kwargs, target = rc.build_call(_entry(SUMMARIZE), _raw(SUMMARIZE), src, tmp_path, "m")
    assert (tool, kwargs, target) == ("local_summarize", {"path": str(src)}, None)
    tool, kwargs, _ = rc.build_call(_entry(CLASSIFY), _raw(CLASSIFY), src, tmp_path, "m")
    assert kwargs["text"] == "hola mundo" and "bug" in kwargs["labels"]
    tool, kwargs, _ = rc.build_call(_entry(EXTRACT), _raw(EXTRACT), src, tmp_path, "m")
    assert kwargs["fields"] == _raw(EXTRACT)["expected_json_fields"]
    tool, kwargs, target = rc.build_call(_entry(BOILERPLATE), _raw(BOILERPLATE), src, tmp_path, "m")
    assert (
        tool == "local_boilerplate"
        and kwargs["spec"] == "hola mundo"
        and kwargs["overwrite"] is True
    )
    assert target == tmp_path / "boilerplate-m.py" and kwargs["target"] == str(target)
    tool, kwargs, _ = rc.build_call(_entry(READ_FIGURES), _raw(READ_FIGURES), src, tmp_path, "m")
    assert kwargs["question"] == _raw(READ_FIGURES)["user_template"]


def test_plan_runs_quality_three_times_and_ceiling_once() -> None:
    plan = rc.role_plan(CASES, "long", RULES, None)
    assert [n for e, n in plan if e["id"] == LINT] == [1, 2, 3]
    assert [n for e, n in plan if e["id"] == CEILING_LONG] == [1]
    assert len(rc.role_plan(CASES, "long", RULES, 1)) == 5


def _args(tmp_path: Path, candidate: str, **kw) -> argparse.Namespace:
    base = {
        "candidate": candidate,
        "cases": LAB / "cases.json",
        "rules": LAB / "rules.json",
        "output": tmp_path / "out.jsonl",
        "runs": 1,
        "only": None,
        "endpoint": None,
        "timeout": 5.0,
        "work_dir": tmp_path / "w",
        "dry": False,
    }
    return argparse.Namespace(**{**base, **kw})


def test_run_resumes_retries_errors_and_scores(tmp_path: Path) -> None:
    sys.path.insert(0, str(ROOT / "src"))
    calls: list[str] = []
    fail_once = {DELEGATE: True}

    def fake(model: str, role: str, spec: dict, args: argparse.Namespace) -> dict:
        calls.append(spec["tool"])
        assert model == "gemma4-e4b-mech" and role == "mechanical"
        if spec["tool"] == "local_delegate" and fail_once.pop(DELEGATE, False):
            return {"text": f"{rc.ERROR_PREFIX} boom", "latency_ms": 5}
        if spec["tool"] == "local_classify":
            return {"text": "bug", "latency_ms": 7}
        return {"text": "respuesta de prueba", "latency_ms": 9}

    args = _args(tmp_path, "gemma4-e4b-mech")
    assert rc.run(args, fake) == 0
    rows = [json.loads(x) for x in args.output.read_text(encoding="utf-8").splitlines()]
    assert len(rows) == 5 and rows[0]["cold"] and not rows[1]["cold"]
    by = {r["case"]: r for r in rows}
    assert by[DELEGATE]["outcome"] == "error" and by[DELEGATE]["score"] is None
    assert by[CLASSIFY]["score"]["quality"] == 1.0
    assert all(r["label"] == "gemma4-e4b-mech" and r["role"] == "mechanical" for r in rows)
    calls.clear()
    assert rc.run(args, fake) == 0
    assert calls == ["local_delegate"]  # only the error is retried
    assert len(args.output.read_text(encoding="utf-8").splitlines()) == 6


def test_dry_run_and_unknown_candidate_call_nothing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    def boom(*_a, **_k):
        raise AssertionError("must not be called")

    assert rc.run(_args(tmp_path, "gemma4-12b-vision", dry=True), boom) == 0
    assert f"would run {DESCRIBE}" in capsys.readouterr().out
    assert rc.run(_args(tmp_path, "nope"), boom) == 2
    assert not (tmp_path / "out.jsonl").exists()


# ------------------------------------------------------------------ verdict


def _row(label: str, case: str, run: int, **kw) -> dict:
    base = {
        "label": label,
        "role": "code",
        "case": case,
        "run": run,
        "kind": "quality",
        "human": False,
        "expect_lang": None,
        "cold": False,
        "outcome": "ok",
        "discarded": False,
        "latency_ms": 1000,
        "lang": "es",
        "score": {"quality": 1.0, "forbidden_hits": []},
        "response": f"texto {case} {run} {'uno' if label == 'cnd' else 'dos'}",
    }
    return {**base, **kw}


def _ctrl_and_cand(cand_quality: float = 1.0, cand_ms: int = 1000):
    rows = []
    for label, q, ms in (("ctrl", 0.9, 1000), ("cnd", cand_quality, cand_ms)):
        rows += [
            _row(
                label,
                BOILERPLATE,
                n,
                score={"quality": q, "forbidden_hits": []},
                latency_ms=ms,
            )
            for n in (1, 2, 3)
        ]
        rows += [_row(label, EXPLAIN, n, human=True, latency_ms=ms) for n in range(1, 7)]
        rows.append(_row(label, CEILING_CODE, 1, kind="ceiling", score=None))
    return rows


GOOD = {"vram_peak_gb": 12.0, "host_ram_peak_gb": 8.0}


def _decide(rows, resources=GOOD, blind=None, ctrl_res=GOOD):
    return vd.decide(
        "code",
        vd.role_stats(rows, "ctrl", "code"),
        vd.role_stats(rows, "cnd", "code"),
        resources,
        ctrl_res,
        blind,
        RULES,
        True,
    )


def test_stats_use_last_attempt_and_exclude_cold_latency() -> None:
    rows = [
        _row("ctrl", BOILERPLATE, 1, outcome="error", score=None),
        _row("ctrl", BOILERPLATE, 1, latency_ms=50, cold=True),
        _row("ctrl", BOILERPLATE, 2, latency_ms=70),
    ]
    s = vd.role_stats(rows, "ctrl", "code")
    assert s["errors"] == 0 and s["calls"] == 2 and s["median_latency_ms"] == 70 and s["qa"] == 1.0


def test_wins_by_quality_margin() -> None:
    out = _decide(_ctrl_and_cand(cand_quality=0.96))
    assert out["wins"] and out["edge"]["a_quality"] and not out["reasons"][:0]


def test_tie_stays_with_the_control_and_light_breaks_the_tie() -> None:
    assert not _decide(_ctrl_and_cand(cand_quality=0.9))["wins"]
    faster = _decide(_ctrl_and_cand(cand_quality=0.9, cand_ms=700))
    assert faster["wins"] and faster["edge"]["c_light"]


def test_missing_resources_and_gates_block_a_better_model() -> None:
    rows = _ctrl_and_cand(cand_quality=1.0)
    assert not _decide(rows, resources={"vram_peak_gb": None, "host_ram_peak_gb": None})["wins"]
    assert not _decide(rows, resources={"vram_peak_gb": 15.0, "host_ram_peak_gb": 8.0})["wins"]
    assert not _decide(rows, resources={"vram_peak_gb": 12.0, "host_ram_peak_gb": 13.0})["wins"]
    slow = _decide(_ctrl_and_cand(cand_quality=1.0, cand_ms=1300))  # code factor is 1.2
    assert not slow["wins"] and any(r.startswith("G4") for r in slow["reasons"])


def test_ceiling_failure_and_english_block() -> None:
    rows = [r for r in _ctrl_and_cand(1.0) if not (r["label"] == "cnd" and r["kind"] == "ceiling")]
    rows.append(_row("cnd", CEILING_CODE, 1, kind="ceiling", outcome="error", score=None))
    assert not _decide(rows)["wins"]
    rows = _ctrl_and_cand(1.0)
    for r in rows:
        if r["label"] == "cnd" and r["human"]:
            r.update(expect_lang="es", lang="en")
    assert not _decide(rows)["wins"]


def test_blind_block_and_edge() -> None:
    rows = _ctrl_and_cand(
        cand_quality=0.9
    )  # tie on quality: only the blind sheet can give the edge
    assert _decide(rows, blind={"wins": 5, "lost": 1, "ties": 0})["wins"]
    assert not _decide(rows, blind={"wins": 3, "lost": 3, "ties": 0})["wins"]
    block = _decide(_ctrl_and_cand(cand_quality=1.0), blind={"wins": 1, "lost": 5, "ties": 0})
    assert not block["wins"] and any(r.startswith("Block") for r in block["reasons"])
    few = _decide(rows, blind={"wins": 3, "lost": 0, "ties": 0})  # < 6 decided: inconclusive
    assert not few["wins"]


def test_sheet_is_blind_balanced_and_answers_unblind(tmp_path: Path) -> None:
    pairs = vd.human_pairs(_ctrl_and_cand(), "code", "ctrl", "cnd")
    assert len(pairs) == 6
    text, key = vd.build_sheet(pairs, "cnd", "ctrl", seed=3)
    assert "cnd" not in text and "ctrl" not in text
    cand_is_a = sum(1 for p in key["pairs"].values() if p["A"] == "cnd")
    assert cand_is_a == 3
    answers = text
    for number, p in key["pairs"].items():
        pick = "A" if p["A"] == "cnd" else "B"  # always pick the candidate
        answers = answers.replace(f"## Par {number}\n", f"## Par {number}\n", 1)
    parts = vd.PAIR.split(text)
    filled = parts[0]
    for number, body in zip(parts[1::2], parts[2::2], strict=True):
        pick = "A" if key["pairs"][number]["A"] == "cnd" else "B"
        filled += f"## Par {number}" + body.replace(
            "Preferencia (A/B/=): ", f"Preferencia (A/B/=): {pick}"
        )
    assert vd.read_answers(filled, key) == {"wins": 6, "lost": 0, "ties": 0}
    assert vd.read_answers(text, key) == {
        "wins": 0,
        "lost": 0,
        "ties": 0,
    }  # unanswered counts for nothing


def test_resource_peaks_read_the_benchmark_rows() -> None:
    gib = 1024**3
    rows = [
        {
            "label": "cnd",
            "resources": {
                "vram_dedicated_bytes_peak": 10 * gib,
                "host_private_bytes_peak": 4 * gib,
            },
        },
        {
            "label": "cnd",
            "resources": {"vram_dedicated_bytes_peak": 12 * gib, "host_private_bytes_peak": None},
        },
        {"label": "cnd", "discarded": True, "resources": {"vram_dedicated_bytes_peak": 99 * gib}},
        {"label": "other", "resources": {"vram_dedicated_bytes_peak": 99 * gib}},
    ]
    assert vd.resource_peaks(rows, "cnd") == {"vram_peak_gb": 12.0, "host_ram_peak_gb": 4.0}
    assert vd.resource_peaks(rows, "none") == {"vram_peak_gb": None, "host_ram_peak_gb": None}
