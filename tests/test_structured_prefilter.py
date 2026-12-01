"""T73, REQ-095, REQ-096: structural prefilter of a large JSON or block YAML in `local_extract`.

A document larger than the role's window used to be chunked whole (#473). Now only the subtrees
whose keys match the requested fields reach the model: by program first, then picked by the model
from an index of paths, and with neither, the old chunking with a notice. Backend faked
(`_run_chat` doubled), no network; the usage log goes to the test's directory (conftest).
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from local_delegate import config, i18n, server
from local_delegate import structured_prefilter as sp

SELECT_MARK = "Índice de rutas de un documento"


def _ok(text: str):
    return server.ChatResult(text=text, ok=True, finish_reason="stop")


@pytest.fixture
def backend(monkeypatch):
    calls: list[dict] = []
    state = {"answer": lambda call: _ok("{}")}

    def run_chat(model, system, user, max_tokens, temperature, **kwargs):
        call = {"system": system, "user": user}
        calls.append(call)
        return state["answer"](call), 0, None, [server.Attempt(model, True, None, None, 0)]

    monkeypatch.setattr(server, "_run_chat", run_chat)
    monkeypatch.setattr(config, "FEEDBACK_ENABLED", False)
    return calls, state


def _rows(tmp_path: Path) -> list[dict]:
    rows: list[dict] = []
    for file in sorted(tmp_path.glob("usage*.jsonl")):
        rows += [json.loads(line) for line in file.read_text(encoding="utf-8").splitlines()]
    return [row for row in rows if row.get("tool") == "local_extract"]


def _schema(chars: int = 780_000) -> dict:
    """A synthetic JSON Schema of about `chars` characters, its rules under `$defs` (REQ-095)."""
    defs: dict[str, dict] = {}
    size = 0
    i = 0
    while size < chars:
        rule = {
            "type": "string",
            "pattern": f"^R{i:05d}-[A-Z]{{3}}$",
            "description": f"Regla de validación número {i} del catálogo sintético " + "x" * 120,
            "minLength": 4,
            "maxLength": 64,
        }
        defs[f"Rule{i}"] = rule
        size += len(json.dumps(rule)) + 16
        i += 1
    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "title": "Synthetic",
        "type": "object",
        "$defs": defs,
    }


def _schema_file(tmp_path: Path) -> Path:
    doc = tmp_path / "schema.json"
    doc.write_text(json.dumps(_schema(), indent=2), encoding="utf-8")
    assert doc.stat().st_size > 780_000  # guard: the size of the case of the requirement
    return doc


# --- the module, by program -------------------------------------------------------------------


def test_words_split_at_case_and_separators():
    assert sp._split_words("licensedUserLimits") == ["licensed", "User", "Limits"]
    assert sp.stems("licensed_user_limits") == {"licensed", "user", "limit"}
    assert sp.stems("propiedades de la configuración") == {"propiedade", "configuracion"}
    assert sp.stems("a") == frozenset()  # a field without words names no key


def test_a_number_in_a_word_must_match_exactly():
    assert sp._same("rule7", "rule7")
    assert not sp._same("rule7", "rule70")
    assert sp._same("config", "configuration")
    assert not sp._same("port", "portfolio")  # a prefix shorter than five letters is not enough


def test_the_ancestors_break_the_tie_between_equal_keys():
    doc = sp.detect(json.dumps(_schema(5_000)), "s.json")
    assert isinstance(doc, sp.Document) and doc.format == sp.FORMAT_JSON
    found = sp.match_fields(["pattern of Rule3", "title"], doc)
    assert found["pattern of Rule3"] == [("$defs", "Rule3", "pattern")]
    assert found["title"] == [("title",)]
    assert "a" not in sp.match_fields(["a"], doc)


def test_index_collapses_list_items_and_resolve_checks_every_path():
    doc = sp.detect(json.dumps({"items": [{"price": 1}, {"price": 2}], "total": 3}), None)
    assert sp.path_index(doc, 1_000) == ["/items", "/total", "/items/*/price"]
    assert sp.resolve(doc, ["/items/*/price", "/nope", 7]) == [
        ("items", 0, "price"),
        ("items", 1, "price"),
    ]
    assert sp.minimal([("a", "b"), ("a",), ("c",)]) == [("a",), ("c",)]


YAML_DOC = """# service
server:
  host: example.org
  ports:
    - name: http
      port: 80
    - name: https
      port: 443
notes: |
  database: not a key, text of a block scalar
  more text
database:
  user: app
  password_env: DB_PASSWORD
"""


def test_block_yaml_is_read_by_indent():
    doc = sp.detect(YAML_DOC, None)
    assert isinstance(doc, sp.Document) and doc.format == sp.FORMAT_YAML
    spans = {sp.path_text(n.path): (n.start, n.end) for n in doc.nodes}
    assert spans["/server"] == (1, 7)
    assert spans["/server/ports/1/port"] == (7, 7)
    assert spans["/notes"] == (8, 10)
    assert "/notes/database" not in spans  # inside a block scalar there are no keys
    assert spans["/database"] == (11, 13)
    found = sp.match_fields(["database user"], doc)
    assert found["database user"] == [("database", "user")]
    assert sp.render(doc, [("database", "user")]) == "# /database/user\n  user: app"


def test_multi_document_yaml_keeps_every_document():
    """T73: three `Service` manifests share `metadata/name`; none may be lost when rendering."""
    text = "".join(
        f"---\napiVersion: v1\nkind: Service\nmetadata:\n  name: web-{i}\nspec:\n  type: ClusterIP\n"
        for i in range(3)
    )
    doc = sp.detect(text, "web.yaml")
    assert isinstance(doc, sp.Document)
    found = sp.match_fields(["metadata_name"], doc)
    paths = sp.minimal(found["metadata_name"])
    assert len(paths) == 3
    rendered = sp.render(doc, paths)
    assert all(f"name: web-{i}" in rendered for i in range(3))


def test_single_document_yaml_with_leading_marker_keeps_plain_paths():
    doc = sp.detect("---\n" + YAML_DOC, None)
    assert isinstance(doc, sp.Document)
    assert ("database", "user") in [n.path for n in doc.nodes]


def test_flow_yaml_and_prose_are_left_whole():
    assert sp.detect("{a: 1, b: [x, y]}", "config.yaml") == sp.YAML_FLOW
    assert sp.detect("# Title\n\nSome prose: here\nand more prose\n", None) is None
    assert sp.detect("just: one\n", None) is None  # one key is not a document worth indexing


# --- local_extract ---------------------------------------------------------------------------


def test_req095_only_the_matching_part_reaches_the_model(backend, tmp_path):
    """The case of #473: a ~780 000-char JSON Schema; one call with one subtree, no chunks."""
    calls, state = backend
    state["answer"] = lambda call: _ok('{"pattern of Rule1234": "^R01234-[A-Z]{3}$"}')
    data = server.local_extract(fields=["pattern of Rule1234"], path=str(_schema_file(tmp_path)))
    assert len(calls) == 1, "the prefiltered document fits in one call"
    user = calls[0]["user"]
    assert '"/$defs/Rule1234/pattern": "^R01234-[A-Z]{3}$"' in user
    assert "Rule1233" not in user and len(user) < 1_000
    assert data["pattern of Rule1234"] == "^R01234-[A-Z]{3}$"
    meta = data["_local_delegate"]
    prefilter = meta["prefilter"]
    assert prefilter["applied"] is True and prefilter["by"] == "program"
    assert prefilter["format"] == "json" and prefilter["paths"] == ["/$defs/Rule1234/pattern"]
    assert prefilter["notice"] == i18n.t(
        "mcp.warning.extract_prefilter_applied",
        format="JSON",
        count=1,
        chars=prefilter["chars"],
        total=prefilter["source_chars"],
    )
    assert "chunked" not in meta and "warning" not in meta
    assert len(_rows(tmp_path)) == 1


def test_req095_control_without_the_prefilter_the_same_call_chunks(backend, tmp_path, monkeypatch):
    """Positive control: with the prefilter off, the same input goes whole and in many pieces."""
    calls, state = backend
    state["answer"] = lambda call: _ok('{"pattern of Rule1234": null}')
    monkeypatch.setattr(server.structured_prefilter, "detect", lambda content, path: None)
    data = server.local_extract(fields=["pattern of Rule1234"], path=str(_schema_file(tmp_path)))
    assert len(calls) > 10
    assert "prefilter" not in data["_local_delegate"]
    assert data["_local_delegate"]["chunked"]["null_fields"] == ["pattern of Rule1234"]


def test_req095_the_model_picks_from_the_index_and_the_program_checks(backend, tmp_path):
    """No key carries the field's words: the model picks paths; an invented one is dropped."""
    calls, state = backend
    field = "regex for the eleventh rule"

    def answer(call):
        if SELECT_MARK in call["user"]:
            return _ok(json.dumps({field: ["/$defs/Rule11/pattern", "/$defs/Invented/pattern"]}))
        return _ok(json.dumps({field: "^R00011-[A-Z]{3}$"}))

    state["answer"] = answer
    doc = tmp_path / "small.json"
    doc.write_text(json.dumps(_schema(120_000), indent=2), encoding="utf-8")
    data = server.local_extract(fields=[field], path=str(doc))
    assert len(calls) == 2
    assert SELECT_MARK in calls[0]["user"] and "/$defs/Rule11/pattern" in calls[0]["user"]
    assert '"/$defs/Rule11/pattern"' in calls[1]["user"] and "Rule12" not in calls[1]["user"]
    prefilter = data["_local_delegate"]["prefilter"]
    assert prefilter["by"] == "model" and prefilter["paths"] == ["/$defs/Rule11/pattern"]
    assert data[field] == "^R00011-[A-Z]{3}$"
    rows = _rows(tmp_path)
    assert len(rows) == 1, "the selection is folded into the extraction's usage row"
    assert rows[0]["chunks"] == 2
    assert rows[0]["steps"][0]["kind"] == "select" and "retried" not in rows[0]["steps"][0]


def test_req095_without_a_match_it_chunks_as_before_and_says_so(backend, tmp_path):
    calls, state = backend
    field = "regex for the eleventh rule"
    state["answer"] = lambda call: _ok("{}" if SELECT_MARK in call["user"] else '{"x": null}')
    data = server.local_extract(fields=[field], path=str(_schema_file(tmp_path)))
    assert len(calls) > 10, "the whole document, chunked as before"
    meta = data["_local_delegate"]
    assert meta["prefilter"] == {
        "format": "json",
        "applied": False,
        "reason": "no_match",
        "fields": [field],
        "notice": i18n.t("mcp.warning.extract_prefilter_no_match", format="JSON", fields=field),
    }
    # The warning keeps the exact text of #473: the prefilter notice has its own key.
    assert meta["warning"] == i18n.t(
        "mcp.warning.extract_null_in_chunks", pieces=meta["chunked"]["pieces"], fields=field
    )


def test_a_json_within_the_window_is_sent_whole(backend):
    calls, state = backend
    state["answer"] = lambda call: _ok('{"title": "Synthetic"}')
    data = server.local_extract(fields=["title"], text=json.dumps(_schema(2_000)))
    assert len(calls) == 1 and data["title"] == "Synthetic"
    assert "prefilter" not in data.get("_local_delegate", {})


def _big_yaml(chars: int) -> str:
    blocks = []
    size = 0
    i = 0
    while size < chars:
        block = (
            f"service{i}:\n  image: registry.example/app{i}:1.{i}\n  replicas: {i % 5 + 1}\n"
            f"  env:\n    - name: MODE\n      value: prod\n  notes: >\n    {'texto ' * 20}\n"
        )
        blocks.append(block)
        size += len(block)
        i += 1
    return "".join(blocks)


def test_req096_block_yaml_sends_only_the_matching_block(backend, tmp_path):
    calls, state = backend
    state["answer"] = lambda call: _ok('{"image of service42": "registry.example/app42:1.42"}')
    doc = tmp_path / "services.yaml"
    doc.write_text(_big_yaml(4 * config.max_chars_for_role("long")), encoding="utf-8")
    data = server.local_extract(fields=["image of service42"], path=str(doc))
    assert len(calls) == 1
    assert "# /service42/image\n  image: registry.example/app42:1.42" in calls[0]["user"]
    assert "service41" not in calls[0]["user"]
    prefilter = data["_local_delegate"]["prefilter"]
    assert prefilter["format"] == "yaml" and prefilter["applied"] is True
    assert data["image of service42"] == "registry.example/app42:1.42"


def test_req096_flow_yaml_follows_the_current_path_with_a_notice(backend, tmp_path):
    calls, state = backend
    state["answer"] = lambda call: _ok('{"replicas": null}')
    items = ", ".join(f"s{i}: {{image: app{i}, replicas: {i}}}" for i in range(3_000))
    doc = tmp_path / "flow.yaml"
    doc.write_text("{" + items + "}\n", encoding="utf-8")
    assert doc.stat().st_size > config.max_chars_for_role("long")
    data = server.local_extract(fields=["replicas"], path=str(doc))
    assert len(calls) > 1
    assert data["_local_delegate"]["prefilter"] == {
        "format": "yaml",
        "applied": False,
        "reason": sp.YAML_FLOW,
        "notice": i18n.t("mcp.warning.extract_prefilter_yaml_flow"),
    }


def _stats_file(tmp_path: Path) -> Path:
    stats = {
        "occurrences_by_category": {"x": 1, "y": 10},
        "top_files": [["f1", 285], ["f2", 73]],
        "other": {"filler": ["z" * 100] * 600},
    }
    doc = tmp_path / "stats.json"
    doc.write_text(json.dumps(stats), encoding="utf-8")
    assert doc.stat().st_size > config.max_chars_for_role("mechanical")  # guard: above the cap
    return doc


def test_748_a_branch_found_by_its_key_keeps_its_shape(backend, tmp_path):
    """#748: an object and a list of pairs come back as the source has them, not as key lists."""
    _calls, state = backend
    # What the name-based kinds (a list of strings for a plural name) made of them.
    state["answer"] = lambda call: _ok(
        '{"occurrences_by_category": ["x", "y"], "top_files": ["f1", "f2"]}'
    )
    data = server.local_extract(
        fields=["occurrences_by_category", "top_files"], path=str(_stats_file(tmp_path))
    )
    assert data["occurrences_by_category"] == {"x": 1, "y": 10}
    assert data["top_files"] == [["f1", 285], ["f2", 73]]
    meta = data["_local_delegate"]
    assert meta["prefilter"]["applied"] is True
    assert meta["prefilter"]["exact"] == ["occurrences_by_category", "top_files"]
    assert "type_mismatch_keys" not in meta and "missing_keys" not in meta


def test_748_a_one_letter_key_that_exists_is_found_and_only_it():
    """#748: `a` is a key of the document, so it matches; no letter inside other keys does."""
    root = {"a": {"x": 1}, "b": [1, 2], "data": {"alpha": 1, "beta": 2}, "Z": 3}
    doc = sp.detect(json.dumps(root), "s.json")
    assert isinstance(doc, sp.Document)
    found = sp.match_fields(["a", "b", "z", "c"], doc)
    assert found == {"a": [("a",)], "b": [("b",)], "z": [("Z",)]}  # `c` is no key: absent


def test_748_an_exact_key_beats_the_partial_match():
    root = {"limit": {"v": 1}, "limits_extra": {"limit": {"v": 2}}, "tail_rows": 3}
    doc = sp.detect(json.dumps(root), "s.json")
    assert isinstance(doc, sp.Document)
    found = sp.match_fields(["tail_rows", "limit"], doc)
    assert found["limit"] == [("limit",), ("limits_extra", "limit")]
    assert found["tail_rows"] == [("tail_rows",)]  # the partial match still works


def test_748_the_reported_case_with_keys_a_and_b_applies_the_prefilter(backend, tmp_path):
    _calls, state = backend
    state["answer"] = lambda call: _ok('{"a": null, "b": null}')
    stats = {"a": {"p": 1, "q": 2}, "b": [["f1", 285]], "other": {"filler": ["z" * 100] * 600}}
    doc = tmp_path / "ab.json"
    doc.write_text(json.dumps(stats), encoding="utf-8")
    assert doc.stat().st_size > config.max_chars_for_role("mechanical")
    data = server.local_extract(fields=["a", "b"], path=str(doc))
    assert data["a"] == {"p": 1, "q": 2}
    assert data["b"] == [["f1", 285]]
    meta = data["_local_delegate"]["prefilter"]
    assert meta["applied"] is True and meta["exact"] == ["a", "b"]


def test_t37_a_count_or_yes_no_field_never_takes_the_whole_list(backend, tmp_path):
    """T37: `number_of_comments` and `has_tags` only mention a list: the model answers them."""
    _calls, state = backend
    state["answer"] = lambda call: _ok('{"number_of_comments": 20, "has_tags": true}')
    root = {
        "comments": [{"id": i, "text": f"c{i}"} for i in range(20)],
        "tags": ["x", "y"],
        "log": ["z" * 100] * 3000,
    }
    doc = tmp_path / "big.json"
    doc.write_text(json.dumps(root), encoding="utf-8")
    assert doc.stat().st_size > config.max_chars_for_role("long")
    data = server.local_extract(fields=["number_of_comments", "has_tags"], path=str(doc))
    assert data["number_of_comments"] == 20
    assert data["has_tags"] is True
    assert (
        "exact" not in data["_local_delegate"].get("prefilter", {})
        or not data["_local_delegate"]["prefilter"]["exact"]
    )


def test_t37_exact_values_needs_the_whole_key_and_a_non_figure_name():
    root = {"comments": [1, 2], "tags": ["a"], "history": {"k": 1}}
    doc = sp.detect(json.dumps(root), "s.json")
    assert isinstance(doc, sp.Document)
    found = sp.match_fields(["number_of_comments", "has_tags", "history", "tags"], doc)
    exact = sp.exact_values(doc, found)
    assert set(exact) == {"history", "tags"}
