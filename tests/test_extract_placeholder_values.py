"""#586: `local_extract` turns "no data" markers into null and counts a JSON input's lists.

The model answered `"N/A"` for fields the text does not hold (not null, so not in `missing_keys`
and no warning), and counted the 2 reviews as the comments of `"comments": []`. Backend faked
(`_run_chat` doubled), no network.
"""

from __future__ import annotations

import json

import pytest

from local_delegate import config, i18n, server


def _ok(text: str, finish: str = "stop"):
    return server.ChatResult(text=text, ok=True, finish_reason=finish)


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


#: The shape of the issue's input: `gh pr view --json body,comments,reviews`.
_PR_JSON = json.dumps(
    {
        "body": "## Qué cambia\n\n- Arreglo.\n- **Tras la revisión**: se ajustó el test.\n",
        "comments": [],
        "reviews": [
            {"author": {"login": "bot"}, "body": ""},
            {"author": {"login": "bot"}, "body": ""},
        ],
    }
)


# --- REQ-001 / REQ-003: what is a marker ------------------------------------------------------


@pytest.mark.parametrize(
    "value",
    [
        "N/A",
        "n/a",
        " N/A. ",
        "n.a.",
        "NULL",
        "unknown",
        "Unknown.",
        "desconocido",
        "No disponible",
        "no consta",
        "not specified",
        "-",
        "—",
        "?",
        "…",
        "",
        "   ",
        "Sin información",
    ],
)
def test_markers(value):
    assert server._is_no_data_marker(value)


@pytest.mark.parametrize(
    "value",
    [
        "none",
        "None",
        "ninguno",
        "NA",
        "0",
        "false",
        "N/A en Windows",
        "unknown host",
        "a",
        0,
        False,
        None,
        ["N/A"],
        {"x": "N/A"},
        1.5,
        ".",
        " . ",
        "--",
        "...",
    ],
)
def test_legitimate_values_are_not_markers(value):
    assert not server._is_no_data_marker(value)


# --- REQ-001 / REQ-002: end to end ------------------------------------------------------------


def test_markers_become_null_and_missing(backend):
    """The issue's first case: three "N/A" that passed for values, with no warning."""
    _calls, state = backend
    state["answer"] = lambda call: _ok(
        '{"review_verdict": "N/A", "closes_issue": "#586", "review_location": "unknown",'
        ' "adjustments": ""}'
    )
    fields = ["review_verdict", "closes_issue", "review_location", "adjustments"]
    data = server.local_extract(fields=fields, text="texto")
    meta = data.pop("_local_delegate")
    assert data == {
        "review_verdict": None,
        "closes_issue": "#586",
        "review_location": None,
        "adjustments": None,
    }
    assert meta["missing_keys"] == ["review_verdict", "review_location", "adjustments"]
    assert meta["placeholder_keys"] == {
        "review_verdict": "N/A",
        "review_location": "unknown",
        "adjustments": "",
    }
    assert meta["warning"] == i18n.t(
        "mcp.warning.extract_placeholder_keys",
        fields="review_verdict, review_location, adjustments",
    )


def test_omitted_and_marker_keys_in_request_order(backend, monkeypatch):
    """`missing_keys` has both kinds; the "left out" warning names only the omitted one."""
    _calls, state = backend
    monkeypatch.setattr(config, "JSON_SCHEMA_MODE", "off")
    state["answer"] = lambda call: _ok('{"b": "N/A", "c": "x"}')
    data = server.local_extract(fields=["a", "b", "c"], text="texto")
    meta = data.pop("_local_delegate")
    assert data == {"a": None, "b": None, "c": "x"}
    assert meta["missing_keys"] == ["a", "b"]
    assert meta["warning"] == (
        i18n.t("mcp.warning.extract_missing_keys", fields="a")
        + "; "
        + i18n.t("mcp.warning.extract_placeholder_keys", fields="b")
    )


def test_marker_on_a_renamed_key(backend, monkeypatch):
    """A key spelled another way is mapped first, then its marker is null."""
    _calls, state = backend
    monkeypatch.setattr(config, "JSON_SCHEMA_MODE", "off")
    state["answer"] = lambda call: _ok('{"Review_Verdict": "N/A"}')
    data = server.local_extract(fields=["review_verdict"], text="texto")
    meta = data.pop("_local_delegate")
    assert data == {"review_verdict": None}
    assert meta["renamed_keys"] == {"Review_Verdict": "review_verdict"}
    assert meta["placeholder_keys"] == {"review_verdict": "N/A"}
    assert meta["missing_keys"] == ["review_verdict"]


def test_legitimate_values_pass_untouched(backend):
    _calls, state = backend
    answer = {
        "breaking": "none",
        "code": "NA",
        "n": 0,
        "ok": False,
        "list": ["N/A"],
        "t": "N/A en Mac",
    }
    state["answer"] = lambda call: _ok(json.dumps(answer))
    data = server.local_extract(fields=list(answer), text="texto")
    assert "_local_delegate" not in data
    assert data == answer


# --- REQ-004: chunked fill skips markers ------------------------------------------------------


def test_fill_from_partials_skips_a_marker():
    data = {"a": None, "b": "N/A"}
    partials = ['{"a": "N/A", "b": "-"}', '{"a": "real", "b": "otro"}']
    server._fill_nulls_from_partials(data, ["a", "b"], partials)
    assert data == {"a": "real", "b": "otro"}


def test_fill_from_partials_keeps_a_real_value():
    data = {"a": "del reduce"}
    server._fill_nulls_from_partials(data, ["a"], ['{"a": "de un trozo"}'])
    assert data == {"a": "del reduce"}


# --- REQ-006: counts of a top-level list ------------------------------------------------------


def test_the_issue_comment_case(backend):
    """`number_of_comments: 2` over `"comments": []` (copied from `reviews`) is 0."""
    _calls, state = backend
    state["answer"] = lambda call: _ok(
        '{"review_verdict": "N/A", "number_of_comments": 2, "number_of_reviews": 2}'
    )
    fields = ["review_verdict", "number_of_comments", "number_of_reviews"]
    data = server.local_extract(fields=fields, text=_PR_JSON)
    meta = data.pop("_local_delegate")
    assert data == {"review_verdict": None, "number_of_comments": 0, "number_of_reviews": 2}
    assert meta["recounted_keys"] == {
        "number_of_comments": {"model": 2, "count": 0, "source": "comments"}
    }
    assert meta["missing_keys"] == ["review_verdict"]
    assert meta["warning"] == (
        i18n.t("mcp.warning.extract_placeholder_keys", fields="review_verdict")
        + "; "
        + i18n.t("mcp.warning.extract_recounted_keys", pairs="number_of_comments = 0 (comments)")
    )


@pytest.mark.parametrize(
    "name", ["commentCount", "comments_count", "num_comments", "count_comments"]
)
def test_count_key_spellings(backend, name):
    _calls, state = backend
    state["answer"] = lambda call: _ok(json.dumps({name: "N/A"}))
    data = server.local_extract(fields=[name], text=_PR_JSON)
    meta = data.pop("_local_delegate")
    assert data == {name: 0}
    assert meta["recounted_keys"] == {name: {"model": "N/A", "count": 0, "source": "comments"}}
    # Recounted, so neither missing nor a marker any more.
    assert "missing_keys" not in meta
    assert "placeholder_keys" not in meta


def test_an_omitted_count_is_filled_and_not_missing(backend, monkeypatch):
    _calls, state = backend
    monkeypatch.setattr(config, "JSON_SCHEMA_MODE", "off")
    state["answer"] = lambda call: _ok("{}")
    data = server.local_extract(fields=["number_of_reviews"], text=_PR_JSON)
    meta = data.pop("_local_delegate")
    assert data == {"number_of_reviews": 2}
    assert "missing_keys" not in meta
    assert meta["recounted_keys"]["number_of_reviews"] == {
        "model": None,
        "count": 2,
        "source": "reviews",
    }


@pytest.mark.parametrize(
    ("text", "fields", "answer"),
    [
        # Not JSON: no count.
        ("comments: ninguno", ["number_of_comments"], {"number_of_comments": 2}),
        # A JSON list, not an object.
        ("[1, 2]", ["number_of_comments"], {"number_of_comments": 2}),
        # The key is not a list.
        ('{"comments": 5}', ["number_of_comments"], {"number_of_comments": 2}),
        # Nested list: only the top level counts.
        ('{"data": {"comments": []}}', ["number_of_comments"], {"number_of_comments": 2}),
        # Two top-level keys match (`comment` and `comments`): ambiguous.
        ('{"comment": [], "comments": [1]}', ["comment_count"], {"comment_count": 7}),
        # Not a count key (with an EMPTY `comments` it would be null: T42, REQ-004).
        ('{"comments": [1]}', ["comments_summary"], {"comments_summary": "algo"}),
        # The model's count is right, as an int or a numeric string.
        ('{"comments": [1, 2]}', ["number_of_comments"], {"number_of_comments": 2}),
        ('{"comments": [1, 2]}', ["number_of_comments"], {"number_of_comments": "2"}),
        ('{"comments": [1, 2]}', ["number_of_comments"], {"number_of_comments": 2.0}),
        # The JSON already holds the count (a page of a longer list): the document's figure wins.
        ('{"comments": [1, 2], "comment_count": 57}', ["comment_count"], {"comment_count": 57}),
        (
            '{"items": [1], "total_count": 125, "count_items": 125}',
            ["count_items"],
            {"count_items": 125},
        ),
        # (a) A legitimate total under another name, at the top level or in a top-level object.
        (
            '{"comments": [1, 2], "total_comments": 57}',
            ["comment_count"],
            {"comment_count": 57},
        ),
        (
            '{"comments": [1, 2], "commentCount": 57}',
            ["number_of_comments"],
            {"number_of_comments": 57},
        ),
        (
            '{"comments": [1, 2], "comments_total": 57}',
            ["num_comments"],
            {"num_comments": 57},
        ),
        ('{"files": ["a"], "meta": {"file_count": 9}}', ["file_count"], {"file_count": 9}),
        (
            '{"total_count": 125, "items": [' + ", ".join(["1"] * 30) + "]}",
            ["item_count"],
            {"item_count": 125},
        ),
        # (b) A figure smaller than the list's length is the model's, not corrected.
        ('{"comments": [1, 2, 3]}', ["number_of_comments"], {"number_of_comments": 2}),
        # An integer longer than Python's 4300-digit limit: no count, and no exception.
        (
            '{"comments": [], "n": ' + "9" * 5000 + "}",
            ["number_of_comments"],
            {"number_of_comments": 3},
        ),
    ],
)
def test_no_recount(backend, text, fields, answer):
    _calls, state = backend
    state["answer"] = lambda call: _ok(json.dumps(answer))
    data = server.local_extract(fields=fields, text=text)
    assert "_local_delegate" not in data
    assert data == answer


@pytest.mark.parametrize("field", ["number_of_items", "entryCount", "num_records"])
@pytest.mark.parametrize("model", [42, 50, "N/A"])
def test_root_array_total_is_recounted_via_path(backend, tmp_path, field, model):
    _calls, state = backend
    state["answer"] = lambda call: _ok(json.dumps({field: model}))
    path = tmp_path / "input.json"
    path.write_text(json.dumps([{"id": i, "enabled": True} for i in range(47)]), encoding="utf-8")

    data = server.local_extract(fields=[field], path=str(path))

    assert data[field] == 47
    meta = data["_local_delegate"]
    assert meta["recounted_keys"] == {field: {"model": model, "count": 47, "source": "$"}}
    assert "unverified_count_keys" not in meta
    assert "missing_keys" not in meta


def test_short_count_for_root_without_type_is_warned_and_kept(backend, tmp_path):
    _calls, state = backend
    state["answer"] = lambda call: _ok('{"number_of_rules": 42}')
    path = tmp_path / "rules.json"
    path.write_text(json.dumps([{"id": f"rule-{i}"} for i in range(47)]), encoding="utf-8")

    data = server.local_extract(fields=["number_of_rules"], path=str(path))

    assert data["number_of_rules"] == 42
    meta = data["_local_delegate"]
    assert meta["unverified_count_keys"] == {"number_of_rules": {"model": 42, "root_length": 47}}
    assert meta["warning"].endswith(
        i18n.t("mcp.warning.extract_unverified_count_keys", pairs="number_of_rules = 42 (47)")
    )
    assert "recounted_keys" not in meta


def test_only_total_count_is_recounted_when_root_declares_type(backend):
    _calls, state = backend
    state["answer"] = lambda call: _ok('{"number_of_rules": 1, "number_of_enabled_rules": 1}')
    content = '[{"type": "rule", "enabled": true}, {"type": "rule", "enabled": false}]'

    data = server.local_extract(fields=["number_of_rules", "number_of_enabled_rules"], text=content)

    assert data["number_of_rules"] == 2
    assert data["number_of_enabled_rules"] == 1
    meta = data["_local_delegate"]
    assert meta["recounted_keys"] == {"number_of_rules": {"model": 1, "count": 2, "source": "$"}}
    assert meta["unverified_count_keys"] == {
        "number_of_enabled_rules": {"model": 1, "root_length": 2}
    }


def test_mixed_types_are_not_recounted_as_one_type(backend):
    _calls, state = backend
    state["answer"] = lambda call: _ok('{"number_of_rules": 1}')
    data = server.local_extract(
        fields=["number_of_rules"], text='[{"type": "rule"}, {"type": "other"}]'
    )
    assert data["number_of_rules"] == 1
    assert "recounted_keys" not in data["_local_delegate"]


def test_bom_and_empty_root_array_are_recounted(backend):
    _calls, state = backend
    state["answer"] = lambda call: _ok('{"number_of_items": 2}')
    data = server.local_extract(fields=["number_of_items"], text=chr(0xFEFF) + "[]")
    assert data["number_of_items"] == 0
    assert data["_local_delegate"]["recounted_keys"]["number_of_items"]["source"] == "$"


def test_a_json_with_bom_is_recounted(backend):
    _calls, state = backend
    state["answer"] = lambda call: _ok('{"number_of_comments": 2}')
    bom = chr(0xFEFF)
    data = server.local_extract(fields=["number_of_comments"], text=bom + _PR_JSON)
    meta = data.pop("_local_delegate")
    assert meta["recounted_keys"]["number_of_comments"]["count"] == 0
    assert data == {"number_of_comments": 0}


# --- Warnings and chunks, end to end ----------------------------------------------------------


def test_an_earlier_warning_keeps_its_text_and_the_marker_one_follows(backend):
    """#455: the truncation warning keeps its exact text; the marker notice goes after `; `."""
    _calls, state = backend
    state["answer"] = lambda call: _ok('{"a": "N/A"}', finish="length")
    data = server.local_extract(fields=["a"], text="texto")
    meta = data.pop("_local_delegate")
    assert meta["truncated"] is True  # guard: the cut call really happened
    assert meta["warning"] == (
        server._truncated_calls_notice(1, 1)
        + "; "
        + i18n.t("mcp.warning.extract_placeholder_keys", fields="a")
    )


def test_chunked_reduce_marker_is_replaced_by_a_chunk_value(backend):
    """#473 + #586: the reduce says "N/A", one chunk found the value: the value wins."""
    calls, state = backend

    def answer(call):
        if "Combina los objetos parciales" in call["system"]:
            return _ok('{"a": "N/A"}')
        return _ok('{"a": "ZZZ"}' if "a = ZZZ" in call["user"] else '{"a": "N/A"}')

    state["answer"] = answer
    text = "Línea de relleno sin datos útiles.\n" * 1800 + "a = ZZZ\n"
    data = server.local_extract(fields=["a"], text=text)
    # Guard: chunked, and the reduce was really asked.
    assert any("Combina los objetos parciales" in c["system"] for c in calls)
    meta = data.pop("_local_delegate", {})
    assert "placeholder_keys" not in meta
    assert data == {"a": "ZZZ"}


# --- T42, REQ-004: a field of an empty key of the input (#586) -----------------------------------


def test_field_of_an_empty_key_is_null_and_warned(backend) -> None:
    """The model copies the body into `comments_text`; the key `comments` is `[]`."""
    calls, state = backend
    body = json.loads(_PR_JSON)["body"]
    state["answer"] = lambda call: _ok(json.dumps({"comments_text": body, "closes_issue": "101"}))
    out = server.local_extract(text=_PR_JSON, fields=["comments_text", "closes_issue"])
    data = out
    assert data["comments_text"] is None
    assert data["closes_issue"] == "101"
    meta = data["_local_delegate"]
    assert meta["empty_source_keys"] == {"comments_text": "comments"}
    assert (
        i18n.t("mcp.warning.extract_empty_source_keys", fields="comments_text (comments)")
        in meta["warning"]
    )
    assert len(calls) == 1  # nothing else to retry: the other field has its value


def test_other_null_field_is_not_retried_for_an_empty_key(backend) -> None:
    """T86, H4: the retry of the null fields changed nothing live (3 of 3) and cost a call."""
    calls, state = backend
    state["answer"] = lambda call: _ok(json.dumps({"comments_text": "x", "adjustments": None}))
    data = server.local_extract(text=_PR_JSON, fields=["comments_text", "adjustments"])
    assert len(calls) == 1
    assert data["adjustments"] is None
    assert data["comments_text"] is None  # the empty key's field stays null, with its warning
    assert data["_local_delegate"]["empty_source_keys"] == {"comments_text": "comments"}


def test_a_full_key_that_extends_an_empty_one_is_not_nulled() -> None:
    """T86, H2: `labels_url` is its own full key; `labels` being empty must not null it."""
    content = json.dumps({"labels": [], "labels_url": "https://x/labels", "milestone": None})
    found = server._empty_source_keys(content, ["labels_url", "labels_text", "milestone"])
    assert found == {"labels_text": "labels", "milestone": "milestone"}


def test_non_empty_key_and_plain_text_are_untouched(backend) -> None:
    calls, state = backend
    state["answer"] = lambda call: _ok(json.dumps({"reviews_summary": "ok"}))
    full = json.dumps({"reviews": [{"body": "a"}]})
    data = server.local_extract(text=full, fields=["reviews_summary"])
    assert data["reviews_summary"] == "ok"
    assert "_local_delegate" not in data
    assert len(calls) == 1
