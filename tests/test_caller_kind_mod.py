"""`caller_kind: "mod"` in the usage-log row of a call of the plugin's mod (REQ-067).

The writer (`attribution.resolve_call`) marks the mod; every reader goes through
`attribution.thread_of` (the thread a row is priced and counted on) or `attribution.is_mod_call`
(who asked). The guarantee is "nothing changes": the same synthetic mixed log, once with the
mod rows as they arrived before (`caller_kind: main` + the `toolu_plugin_` prefix) and once with
`caller_kind: mod`, gives the same columns, prices, N aggregates and adoption exclusions. Rows
are synthetic; nothing calls the backend nor writes the real log.
"""

from __future__ import annotations

import copy
import importlib.util
import json
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from local_delegate import attribution, clients, config, cost, recompute, test_windows, valuation
from local_delegate.resources.hooks import hook_common
from local_delegate.web import metrics

ROOT = Path(__file__).parents[1]
NOW = datetime(2026, 10, 6, 12, 0, tzinfo=UTC)
OPUS = "claude-opus-5-5"
MOD_ID = "toolu_plugin_m0001"


def _load_measure():
    spec = importlib.util.spec_from_file_location(
        "measure_plugin_adoption_t56", ROOT / "scripts" / "measure_plugin_adoption.py"
    )
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules["measure_plugin_adoption_t56"] = module
    spec.loader.exec_module(module)
    return module


measure_plugin_adoption = _load_measure()


@pytest.fixture(autouse=True)
def _without_env_fallback(monkeypatch):
    monkeypatch.setattr(config, "COST_FALLBACK", "")


# --- The writer ---------------------------------------------------------------------------------


def _projects(tmp_path: Path) -> Path:
    root = tmp_path / "home" / ".claude" / "projects"
    (root / "D--proyecto").mkdir(parents=True, exist_ok=True)
    return root


def _transcript(root: Path, tool_use_id: str) -> Path:
    line = {
        "type": "assistant",
        "sessionId": "s1",
        "message": {
            "model": OPUS,
            "content": [
                {
                    "type": "tool_use",
                    "id": tool_use_id,
                    "name": "mcp__local-delegate__local_summarize",
                    "input": {},
                }
            ],
        },
    }
    path = root / "D--proyecto" / "s1.jsonl"
    path.write_text(json.dumps(line) + "\n", encoding="utf-8")
    return path


def _resolve(tmp_path: Path, tool_use_id: str, **extra) -> dict:
    root = _projects(tmp_path)
    transcript = _transcript(root, tool_use_id)
    notes = tmp_path / "notas"
    hook_input = {
        "session_id": "synthetic-session",
        "transcript_path": str(transcript),
        "cwd": "C:/proyecto",
        "hook_event_name": "PreToolUse",
        "tool_name": "mcp__local-delegate__local_summarize",
        "tool_use_id": tool_use_id,
        **extra,
    }
    assert hook_common.record_call(hook_input, notes)
    return attribution.resolve_call(tool_use_id, notes=notes, projects=root)


def test_a_mod_call_with_a_hook_note_is_written_as_mod(tmp_path):
    r = _resolve(tmp_path, MOD_ID)
    assert r["caller_kind"] == "mod"
    assert r["caller_src"].startswith("hook")
    assert attribution.caller_column(r | {"tool_use_id": MOD_ID}) == "mod"


def test_a_model_call_of_the_main_thread_stays_main(tmp_path):
    assert _resolve(tmp_path, "toolu_main0001")["caller_kind"] == "main"


def test_a_subagent_is_subagent_even_with_the_mod_prefix(tmp_path):
    """A subagent row was priced as `subagent`: the prefix does not move it to the main thread."""
    r = _resolve(tmp_path, MOD_ID, agent_id="agent-1", agent_type="general-purpose")
    assert r["caller_kind"] == "subagent"


# --- The one rule of the thread ----------------------------------------------------------------


@pytest.mark.parametrize(
    ("kind", "expected"),
    [("main", "main"), ("subagent", "subagent"), ("mod", "main"), (None, None), ("weird", None)],
)
def test_thread_of(kind, expected):
    assert attribution.thread_of({"caller_kind": kind}) == expected


def test_cost_threads_is_the_attribution_one():
    assert cost.THREADS is attribution.THREADS


def test_an_old_mod_row_is_still_told_by_the_prefix():
    old = {"tool_use_id": MOD_ID, "caller_kind": "main", "caller_src": "hook"}
    assert attribution.is_mod_call(old)
    assert attribution.caller_column(old) == "mod"
    assert attribution.is_mod_call({"tool_use_id": "toolu_x", "caller_kind": "mod"})
    assert not attribution.is_mod_call({"tool_use_id": "toolu_x", "caller_kind": "main"})


# --- Before and after on a mixed log -----------------------------------------------------------


def _line(i: int, **extra) -> dict:
    row = {
        "ts": (NOW - timedelta(hours=1, seconds=i)).isoformat(timespec="seconds"),
        "tool": "local_summarize",
        "source": "path",
        "path": f"C:/docs/notas-{i}.md",
        "chars_in": 1_000_000,
        "chars_out": 0,
        "ok": True,
        "tokens_in": 9000,
        "tokens_out": 100,
        "latency_ms": 1000,
        "client": "claude-code",
        "tool_use_id": f"toolu_{i:04d}",
    }
    row.update(extra)
    return row


def _mixed_log(mod_kind: str) -> list[dict]:
    """One row of each kind; only the hook-noted mod rows depend on `mod_kind`."""
    hook = {"caller_src": "hook", "caller_model": OPUS, "caller_effort": "high", "n": 40}
    return [
        _line(1, caller_kind="main", **hook),
        _line(2, caller_kind="subagent", **hook),
        _line(3, tool_use_id=MOD_ID, caller_kind=mod_kind, **hook),
        _line(4, tool_use_id="toolu_plugin_m0002", caller_kind=mod_kind, **hook),
        # A mod call without a hook note: no `caller_kind` in either log.
        _line(5, tool_use_id="toolu_plugin_m0003"),
        # No caller data at all: the fallback prices it.
        _line(6),
        _line(7, client=clients.CODEX_CLIENT, tool_use_id="call_codex1"),
    ]


def _everything(tmp_path: Path, rows: list[dict]) -> dict:
    merged = cost.merge(copy.deepcopy(rows), log_dir=tmp_path)
    windows = test_windows.load(tmp_path)
    return {
        "columns": [attribution.caller_column(r) for r in merged],
        "mod": [attribution.is_mod_call(r) for r in merged],
        "events": [valuation.event_cost(r) for r in merged],
        "cost_block": valuation.cost_block(merged, None, now=NOW),
        "aggregate": metrics._aggregate(merged),
        "n_by_month": recompute._n_of_file(merged),
        "adoption": [measure_plugin_adoption.exclusion(r, windows) for r in merged],
    }


def test_the_mod_kind_changes_no_price_and_no_count(tmp_path):
    before = _everything(tmp_path / "a", _mixed_log("main"))
    after = _everything(tmp_path / "b", _mixed_log("mod"))
    # Guards: the log has every column, and the mod rows are priced on the main thread, which
    # would not be the case if `mod` fell to the fallback (`subagent`).
    assert set(before["columns"]) == {"main", "subagent", "mod", "unknown", "codex"}
    assert cost.fallback()["thread"] == "subagent"
    assert [e["thread"] for e in after["events"][2:4]] == ["main", "main"]
    main_price = valuation.price(OPUS, "main")
    assert main_price is not None and main_price != valuation.price(OPUS, "subagent")
    for key in before:
        assert after[key] == before[key], key


def test_a_mod_row_counts_in_the_n_aggregates_of_the_main_thread(tmp_path):
    merged = cost.merge(_mixed_log("mod"), log_dir=tmp_path)
    groups = recompute._n_of_file(merged)[f"{NOW:%Y%m}"]
    assert groups[f"{OPUS}|main"] == [40, 40, 40]
    assert groups[f"{OPUS}|subagent"] == [40]


def test_the_panel_script_does_not_classify_by_caller_kind():
    """The panel's JS takes the columns `/api/stats` computes with `caller_column`; if it ever
    read `caller_kind` itself it would need a mirror of `thread_of` and a test that both agree."""
    sources = Path(__file__).resolve().parents[1] / "frontend" / "apps" / "panel" / "src"
    if not sources.is_dir():
        pytest.skip("frontend/ is not in the tree (sdist)")
    modules = sorted(sources.rglob("*.ts"))
    assert modules, "positive control: the panel has modules to read"
    assert not [m.name for m in modules if "caller_kind" in m.read_text(encoding="utf-8")]
