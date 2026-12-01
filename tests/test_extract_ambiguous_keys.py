"""#735, #736 (REQ-004): `local_extract` warns when the source does not settle a value.

`cross_fill.ambiguous` reads a JSONL file or a JSON array as records (`record 2.avg_ts`) and finds
the values that come from a label several records share, or that have another value of the same
shape in the source (`org/name`, `x.gguf`) with a field name that does not tell them apart. A
warning only: the value is never changed. Backend faked, no network.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from local_delegate import config, cross_fill, i18n, server

FIXTURES = Path(__file__).parent / "fixtures" / "fidelity"
JSONL = (FIXTURES / "n735_jsonl_crossed" / "input.jsonl").read_text(encoding="utf-8")
REPOS = (FIXTURES / "n736_two_repos" / "input.md").read_text(encoding="utf-8")


def test_jsonl_is_read_as_records_with_their_index() -> None:
    rows, _plain = cross_fill.labelled_rows(JSONL)
    labels = [row["label"] for row in rows]
    assert "record 2.avg_ts" in labels and "record 1.stddev_ts" in labels
    assert len(rows) == 8


def test_a_json_array_is_read_as_records() -> None:
    source = json.dumps([{"a": 1, "b": {"c": "x"}}, {"a": 2, "b": {"c": "y"}}])
    rows, _plain = cross_fill.labelled_rows(source)
    assert [row["label"] for row in rows][:2] == ["record 1.a", "record 1.b.c"]


def test_a_single_object_or_one_line_is_not_a_record_source() -> None:
    assert cross_fill.records('{"a": 1}') is None
    assert cross_fill.records('{"a": 1}\n{"a": 2') is None
    assert cross_fill.records("[1, 2]") is None


def test_the_crossed_jsonl_answer_of_735_is_ambiguous() -> None:
    answer = {"prefill_avg_ts": 88.2, "decode_avg_ts": 1.4}
    flagged = cross_fill.ambiguous(JSONL, ["prefill_avg_ts", "decode_avg_ts"], answer)
    assert set(flagged) == {"prefill_avg_ts", "decode_avg_ts"}
    assert flagged["prefill_avg_ts"]["value"] == "88.2"
    # T86, H8: the candidates are the OTHERS (as in the text path), never the chosen value.
    assert flagged["prefill_avg_ts"]["candidates"] == ["record 1.avg_ts: 1234.5"]
    assert all(not c.endswith(": 1.4") for c in flagged["decode_avg_ts"]["candidates"])


def test_a_value_of_a_label_in_one_record_only_is_not_ambiguous() -> None:
    source = '{"a": 1, "only": "zeta"}\n{"a": 2}'
    assert cross_fill.ambiguous(source, ["x", "y"], {"x": "zeta"}) == {}


def test_the_two_repos_of_736_are_ambiguous_either_way() -> None:
    fields = ["huggingface_repo", "gguf_file"]
    bad = cross_fill.ambiguous(REPOS, fields, {"huggingface_repo": "orgA/Model"})
    assert bad == {"huggingface_repo": {"value": "orgA/Model", "candidates": ["orgB/Model-GGUF"]}}
    good = cross_fill.ambiguous(REPOS, fields, {"huggingface_repo": "orgB/Model-GGUF"})
    assert good["huggingface_repo"]["candidates"] == ["orgA/Model"]


def test_a_field_that_tells_the_candidates_apart_is_not_ambiguous() -> None:
    source = "Original: `orgA/Model` (weights).\nQuantized: `orgB/Model-GGUF` (gguf files).\n"
    assert cross_fill.ambiguous(source, ["gguf_repo", "x"], {"gguf_repo": "orgB/Model-GGUF"}) == {}


def test_urls_paths_and_one_candidate_stay_quiet() -> None:
    url = "See https://huggingface.co/orgA/Model and `src/pkg/mod.py`."
    assert cross_fill.ambiguous(url, ["repo", "x"], {"repo": "orgA/Model"}) == {}
    one = "Only `orgA/Model` here, twice: orgA/Model."
    assert cross_fill.ambiguous(one, ["repo", "x"], {"repo": "orgA/Model"}) == {}
    assert cross_fill.ambiguous("a\nb", ["repo"], {"repo": None}) == {}


def test_two_gguf_files_are_ambiguous() -> None:
    source = "Files: Model-Q3.gguf and Model-Q8.gguf."
    flagged = cross_fill.ambiguous(source, ["file", "x"], {"file": "Model-Q3.gguf"})
    assert flagged["file"]["candidates"] == ["Model-Q8.gguf"]


def test_an_odd_source_never_breaks_the_answer() -> None:
    assert cross_fill.ambiguous("", ["a"], {"a": "x"}) == {}
    assert cross_fill.ambiguous("x" * 500_000, ["a"], {"a": "x"}) == {}
    assert cross_fill.ambiguous("[{}, {}]", ["a"], {"a": ["x"]}) == {}


# --- `local_extract` reports it -----------------------------------------------------------------


@pytest.fixture
def backend(monkeypatch, tmp_path):
    state = {"answer": "{}"}

    def run_chat(model, system, user, max_tokens, temperature, **_):
        result = server.ChatResult(text=state["answer"], ok=True, finish_reason="stop")
        return result, 0, None, [server.Attempt(model, True, None, None, 0)]

    monkeypatch.setattr(server, "_run_chat", run_chat)
    monkeypatch.setattr(config, "FEEDBACK_ENABLED", False)
    monkeypatch.setattr(config, "LOG_DIR", tmp_path)
    monkeypatch.setattr(config, "USAGE_LOG", tmp_path / "usage.jsonl")
    monkeypatch.setenv("LOCAL_DELEGATE_LANG", "en")
    i18n.reset()
    return state


def test_local_extract_reports_ambiguous_keys_and_keeps_the_value(backend, tmp_path) -> None:
    path = tmp_path / "bench.jsonl"
    path.write_text(JSONL, encoding="utf-8")
    backend["answer"] = json.dumps({"prefill_avg_ts": 88.2, "decode_avg_ts": 1.4})
    data = server.local_extract(fields=["prefill_avg_ts", "decode_avg_ts"], path=str(path))
    assert data["prefill_avg_ts"] == 88.2
    meta = data["_local_delegate"]
    assert set(meta["ambiguous_keys"]) == {"prefill_avg_ts", "decode_avg_ts"}
    assert "ambiguous_keys" in meta["warning"]


def test_local_extract_says_nothing_when_the_source_decides_it(backend) -> None:
    backend["answer"] = json.dumps({"author": "Lima", "title": "Peru"})
    data = server.local_extract(fields=["city", "country"], text="city: Lima\ncountry: Peru")
    assert "ambiguous_keys" not in data.get("_local_delegate", {})


# --- #733 evidence of 2026-11-30: a task_list item ends before its next sibling ---------------


PLAN = """# Plan

## Olas

| Ola | Tareas |
|---|---|
| 1 | T11, T12 |

## Ordered tasks

- [ ] T11 — First task
  - Files: a.py
  - Depends on: none
- [x] T12 — Second task
  - Files: b.py
  - Verification: sub
    - deeper detail
  - Depends on: T11
- [ ] T13 — Third task
  - Depends on: T12

## Test strategy

Nothing about T12 here except this mention.
"""


def test_a_task_list_item_ends_before_the_next_sibling() -> None:
    from local_delegate import locate

    lines = PLAN.split("\n")
    index = locate.build_index(PLAN, "plan.md")
    items = {b.name[:9]: b for b in index.blocks if b.kind == "list_item" and "[" in b.name[:4]}
    t11, t12, t13 = items["- [ ] T11"], items["- [x] T12"], items["- [ ] T13"]
    assert t12.end == t13.start - 1
    assert t11.end == t12.start - 1
    assert lines[t13.end - 1].strip() == "- Depends on: T12"


def test_an_id_field_gets_the_task_list_item_not_the_section() -> None:
    from local_delegate import locate

    index = locate.build_index(PLAN, "plan.md")
    lines = PLAN.split("\n")
    for task, last_line in (("T12", "  - Depends on: T11"), ("T13", "  - Depends on: T12")):
        req = locate.classify_field(f"{task}_con_lineas")
        [item] = locate.answer_by_program(req, index, PLAN)
        assert item.reason is None and item.start is not None
        assert lines[item.start - 1].startswith("- [") and task in lines[item.start - 1]
        assert lines[item.end - 1] == last_line


# --- the fidelity suite accepts the real warning name -------------------------------------------


def _suite():
    import importlib.util
    import sys

    root = Path(__file__).parents[1]
    spec = importlib.util.spec_from_file_location(
        "fidelity_suite_t9", root / "scripts" / "fidelity_suite.py"
    )
    module = importlib.util.module_from_spec(spec)
    sys.modules["fidelity_suite_t9"] = module
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize("case_id", ["n735_jsonl_crossed", "n736_two_repos"])
def test_the_suite_accepts_a_wrong_but_ambiguous_answer_and_rejects_a_silent_one(case_id) -> None:
    suite = _suite()
    case = next(c for c in suite.load_cases() if c["id"] == case_id)
    wrong = (case["dir"] / "recorded_bad.txt").read_text(encoding="utf-8")
    assert suite.score_case(case, wrong)["failed"]
    warned = json.loads(wrong)
    # T86, H1: a warning excuses a field only if it names THAT field; «x» excuses nothing.
    warned["_local_delegate"] = {"ambiguous_keys": {"x": {"value": "1", "candidates": ["2"]}}}
    assert suite.score_case(case, json.dumps(warned))["failed"]
    names = {n: {"value": "1", "candidates": ["2"]} for n in case["arguments"]["fields"]}
    warned["_local_delegate"] = {"ambiguous_keys": names}
    assert not suite.score_case(case, json.dumps(warned))["failed"]
