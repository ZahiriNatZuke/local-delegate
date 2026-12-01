"""T86, H4 and H5: what the cause of a fallback keeps and hides (REQ-006)."""

from __future__ import annotations

import pytest

from local_delegate import server

MODEL_ID = "Qwen3-Coder-30B-A3B-Instruct-UD-Q4_K_XL"


@pytest.mark.parametrize(
    ("body", "secret"),
    [
        ('{"api_key": "abc123SECRETvalue"}', "abc123SECRETvalue"),
        ('bad request: "token": "tok-9999" rejected', "tok-9999"),
        ("GET https://x.example/v1/models?key=AIzaSECRET99&alt=json failed", "AIzaSECRET99"),
        ("POST https://x.example/v1?a=1&token=hunter2xyz failed", "hunter2xyz"),
        (
            "auth failed with ghp_abcdefghijklmnopqrstuvwxyz0123",
            "ghp_abcdefghijklmnopqrstuvwxyz0123",
        ),
    ],
)
def test_the_cause_hides_json_keys_and_url_credentials(body: str, secret: str) -> None:
    out = server._sanitize_detail(body)
    assert out is not None and secret not in out


def test_a_long_model_id_is_kept() -> None:
    out = server._sanitize_detail(f"model {MODEL_ID} does not fit in memory")
    assert out is not None and MODEL_ID in out


def test_a_long_run_without_hyphens_is_still_hidden() -> None:
    secret = "x1" * 20  # 40 characters, no hyphens
    out = server._sanitize_detail(f"denied for {secret}")
    assert out is not None and secret not in out


def test_a_closing_bracket_in_the_cause_does_not_break_the_notice() -> None:
    detail = server._sanitize_detail("tensor [1, 2] out of range ] now")
    assert detail is not None and "]" not in detail and "[" not in detail
    info = {"answered_by": "b", "instead_of": "a", "reason": "http_500", "detail": detail}
    notice = server._fallback_notice(info)
    assert notice.count("]") == 1 and notice.endswith("]")
