"""REQ-006 (#737): the fallback notice and the event carry the cause of the main model's failure."""

from __future__ import annotations

import json

import backend_mock
from test_fallback import CODE, LONG, _backend, _failure, _last_event, _ok, _text

from local_delegate import server


def _run(reload_config, tmp_path, failure):
    reload_config(LOCAL_DELEGATE_FALLBACK_LONG="loaded,code")
    _backend({LONG: failure, CODE: _ok("resumen")})
    return server.local_summarize(text=_text(10_000)), _last_event(tmp_path)


@backend_mock.mock
def test_a_500_with_an_out_of_memory_body_names_that_cause(reload_config, tmp_path):
    body = json.dumps({"error": {"message": "CUDA error: out of memory"}})
    out, event = _run(reload_config, tmp_path, _failure(500, body))

    assert "out of memory" in out
    assert "http_500" in out
    assert event["fallback_reason"] == "http_500"
    assert event["fallback_detail"] == "CUDA error: out of memory"


@backend_mock.mock
def test_a_500_without_body_says_http_500_as_before(reload_config, tmp_path):
    out, event = _run(reload_config, tmp_path, _failure(500, ""))

    assert "(http_500)" in out
    assert "fallback_detail" not in event


@backend_mock.mock
def test_the_detail_is_short_and_carries_no_credentials(reload_config, tmp_path):
    body = (
        "upstream http://user:hunter2@host:8080/x failed, Authorization: Bearer abcdef123456 "
        + "x" * 400
    )
    out, event = _run(reload_config, tmp_path, _failure(500, body))

    detail = event["fallback_detail"]
    assert "hunter2" not in detail
    assert "abcdef123456" not in detail
    assert len(detail) <= 160
    assert "hunter2" not in out
