"""REQ-011 and REQ-012 (inflight): defects of the MCP tools and of how they read their input.

Each test pins one defect of the card «Defectos menores de las tools MCP, la configuración y el
estado» and the one of «/api/stats lanza ValueError en _accounting».
"""

from __future__ import annotations

import json
import logging
import os
import subprocess
import sys
from pathlib import Path

import backend_mock
import httpx2
import pytest
from filelock import FileLock

from local_delegate import config, server

URL = "http://test-backend/v1/chat/completions"
ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture(autouse=True)
def _backend_local(monkeypatch):
    monkeypatch.setattr(config, "BASE_URL", "http://test-backend/v1")


def _answer(content: str):
    return backend_mock.post(URL).mock(
        return_value=httpx2.Response(
            200,
            json={
                "choices": [{"message": {"content": content}, "finish_reason": "stop"}],
                "usage": {"prompt_tokens": 40, "completion_tokens": 3},
            },
        )
    )


def _fixed_log(tmp_path, monkeypatch) -> Path:
    monkeypatch.setattr(config, "LOG_ROTATION_ENABLED", False)
    log = tmp_path / "usage.jsonl"
    monkeypatch.setattr(config, "USAGE_LOG", log)
    return log


def _event(log: Path) -> dict:
    return json.loads(log.read_text(encoding="utf-8").strip().splitlines()[-1])


# --- local_boilerplate: empty output, failed write, ancestor that is a file -------------------
@backend_mock.mock
def test_boilerplate_with_an_empty_answer_writes_no_file(tmp_path, monkeypatch):
    log = _fixed_log(tmp_path, monkeypatch)
    _answer("```\n```")  # only fences: empty once cleaned
    dest = tmp_path / "out.py"

    output = server.local_boilerplate("algo", "python", str(dest))

    assert output.startswith(server.ERROR_PREFIX)
    assert not dest.exists()
    event = _event(log)
    assert event["tool"] == "local_boilerplate"
    assert event["ok"] is False and event["error"] == "empty_output"
    assert not event.get("output_to_file")


@backend_mock.mock
def test_boilerplate_with_content_still_writes_it(tmp_path, monkeypatch):
    """Positive control of the test above: the same flow with content does write and logs ok."""
    log = _fixed_log(tmp_path, monkeypatch)
    _answer("x = 1\n")
    dest = tmp_path / "out.py"

    output = server.local_boilerplate("algo", "python", str(dest))

    assert dest.read_text(encoding="utf-8") == "x = 1\n"
    assert output.startswith("[escrito] ")
    assert _event(log)["ok"] is True and _event(log)["output_to_file"] is True


@backend_mock.mock
def test_boilerplate_failed_write_is_logged_as_write_failed(tmp_path, monkeypatch):
    log = _fixed_log(tmp_path, monkeypatch)
    _answer("x = 1\n")
    dest = tmp_path / "out.py"

    def boom(*_a, **_k):
        raise PermissionError("denied")

    monkeypatch.setattr(server, "_write_target", boom)
    with pytest.raises(PermissionError):
        server.local_boilerplate("algo", "python", str(dest))

    event = _event(log)
    assert event["ok"] is False and event["error"] == "write_failed"
    assert not event.get("output_to_file")


@backend_mock.mock
def test_target_under_a_file_fails_before_spending_the_backend(tmp_path):
    route = _answer("x = 1\n")
    a_file = tmp_path / "a_file"
    a_file.write_text("i am a file", encoding="utf-8")

    with pytest.raises(ValueError, match="a_file"):
        server.local_boilerplate("algo", "python", str(a_file / "sub" / "out.py"))

    assert route.call_count == 0


# --- the folder control comes before any stat -------------------------------------------------
def test_denied_path_is_not_touched_before_the_folder_control(tmp_path, monkeypatch):
    allowed = tmp_path / "allowed"
    allowed.mkdir()
    outside = tmp_path / "outside.txt"
    outside.write_text("secret", encoding="utf-8")
    monkeypatch.setattr(config, "ALLOWED_DIRS", [allowed.resolve()])

    class Untouchable(type(Path())):
        def is_file(self, *_a, **_k):
            raise AssertionError(f"is_file() before the folder control: {self}")

    # Only the `Path` that `server` uses: a global patch would also break pytest itself.
    monkeypatch.setattr(server, "Path", Untouchable)
    with pytest.raises(ValueError):
        server._probe_len(None, str(outside))


def test_probe_len_of_an_allowed_file_is_its_size(tmp_path, monkeypatch):
    """Positive control: with the same setup an allowed file does give its size."""
    allowed = tmp_path / "allowed"
    allowed.mkdir()
    inside = allowed / "a.txt"
    inside.write_text("12345", encoding="utf-8")
    monkeypatch.setattr(config, "ALLOWED_DIRS", [allowed.resolve()])
    assert server._probe_len(None, str(inside)) == 5
    assert server._probe_len("abc", None) == 3


# --- size cap for `path` -----------------------------------------------------------------------
def test_default_cap_is_200_mb():
    assert config.MAX_INPUT_MB == 200


def test_a_file_over_the_cap_is_refused_before_reading_it(tmp_path, monkeypatch):
    big = tmp_path / "big.txt"
    big.write_bytes(b"a" * (2 * 1024 * 1024))
    monkeypatch.setattr(config, "MAX_INPUT_MB", 1)
    with pytest.raises(ValueError, match="LOCAL_DELEGATE_MAX_INPUT_MB"):
        server._read_input(None, str(big), 10**9)


def test_a_file_under_the_cap_and_a_cap_of_zero_both_read(tmp_path, monkeypatch):
    f = tmp_path / "f.txt"
    f.write_bytes(b"a" * (2 * 1024 * 1024))
    monkeypatch.setattr(config, "MAX_INPUT_MB", 3)
    assert server._read_input(None, str(f), 10**9)[2] == 2 * 1024 * 1024
    monkeypatch.setattr(config, "MAX_INPUT_MB", 0)  # off
    assert server._read_input(None, str(f), 10**9)[2] == 2 * 1024 * 1024


# --- a 400 retries without the schema only if its body asks for it ------------------------------
def _call_with_400(monkeypatch, body: str | None):
    sent: list[dict] = []

    def fake_send(_model, request_body):
        sent.append(dict(request_body))
        if "response_format" in request_body:
            return server.ChatResult(text="HTTP 400", ok=False, error="http_400", error_body=body)
        return server.ChatResult(text="ok", ok=True, finish_reason="stop")

    monkeypatch.setattr(server, "_send", fake_send)
    payload = {"messages": [], "response_format": {"type": "json_schema"}}
    result, status, _ms = server._call_model("m", payload, True, None)
    return result, status, sent


def test_a_400_about_the_schema_retries_without_it(monkeypatch):
    result, status, sent = _call_with_400(
        monkeypatch, '{"error": "Unsupported param: response_format"}'
    )
    assert result.ok and status == "fallback" and len(sent) == 2


def test_a_400_about_something_else_is_not_retried_nor_marked_fallback(monkeypatch):
    result, status, sent = _call_with_400(monkeypatch, '{"error": "unknown model foo"}')
    assert not result.ok and result.error == "http_400"
    assert status != "fallback" and len(sent) == 1


# --- «En curso»: inflight.json broken is not empty, and the write goes under the lock ----------
def test_a_broken_inflight_file_is_not_taken_for_empty_nor_overwritten():
    path = server._inflight_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("{not json", encoding="utf-8")

    server._inflight_mutate(lambda data: data.update({"x": {"tool": "t"}}))

    assert path.read_text(encoding="utf-8") == "{not json"


def test_an_empty_or_missing_inflight_file_gets_the_entry():
    path = server._inflight_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.unlink(missing_ok=True)
    server._inflight_mutate(lambda data: data.update({"a": 1}))
    assert json.loads(path.read_text(encoding="utf-8")) == {"a": 1}
    path.write_text("{}", encoding="utf-8")
    server._inflight_mutate(lambda data: data.update({"b": 2}))
    assert json.loads(path.read_text(encoding="utf-8")) == {"b": 2}


def test_without_the_lock_nothing_is_written(monkeypatch):
    path = server._inflight_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text('{"keep": 1}', encoding="utf-8")
    monkeypatch.setattr(server, "_INFLIGHT_LOCK_TIMEOUT_S", 0.05)
    with FileLock(str(path) + ".lock"):
        server._inflight_mutate(lambda data: data.update({"x": 1}))
    assert json.loads(path.read_text(encoding="utf-8")) == {"keep": 1}
    server._inflight_mutate(lambda data: data.update({"x": 1}))  # lock free: it does write
    assert json.loads(path.read_text(encoding="utf-8")) == {"keep": 1, "x": 1}


@pytest.mark.parametrize("content", ["", "  \n\t"])
def test_an_empty_inflight_file_is_absent_not_broken(content):
    """T86, I-1: a file of 0 bytes (a cut write) used to blank «En curso» for good."""
    path = server._inflight_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    server._inflight_mutate(lambda data: data.update({"a": 1}))
    assert json.loads(path.read_text(encoding="utf-8")) == {"a": 1}


def test_a_broken_inflight_file_leaves_one_warning_in_the_daemon_log(caplog, monkeypatch):
    """T86, I-1: skipping a broken file used to be silent; now one line, not one per call."""
    monkeypatch.setitem(server._inflight_flags, "broken_warned", False)
    path = server._inflight_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("{not json", encoding="utf-8")
    with caplog.at_level(logging.WARNING, logger="local_delegate.daemon"):
        server._inflight_mutate(lambda data: data.update({"x": 1}))
        server._inflight_mutate(lambda data: data.update({"y": 1}))
    lines = [r.getMessage() for r in caplog.records if r.name == "local_delegate.daemon"]
    assert len(lines) == 1 and "inflight.json" in lines[0] and str(path.parent) not in lines[0]


def test_a_busy_lock_is_waited_once_and_the_write_is_skipped(monkeypatch):
    """T86, M-1: one wait of 2 s at most (it used to wait 2 s and then 8 s more)."""
    from filelock import Timeout

    waits: list[float] = []

    class Busy:
        def __init__(self, _path, timeout):
            waits.append(timeout)

        def __enter__(self):
            raise Timeout("lock")

        def __exit__(self, *_a):
            return False

    path = server._inflight_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text('{"keep": 1}', encoding="utf-8")
    monkeypatch.setattr(server, "FileLock", Busy)
    server._inflight_mutate(lambda data: data.update({"x": 1}))
    assert waits == [server._INFLIGHT_LOCK_TIMEOUT_S] and server._INFLIGHT_LOCK_TIMEOUT_S <= 2
    assert json.loads(path.read_text(encoding="utf-8")) == {"keep": 1}


# --- T86: a number with too many digits, a file that vanishes between is_file() and stat() ----
def test_a_text_number_with_too_many_digits_counts_as_zero():
    assert server._num("9" * 5000) == 0  # `int()` raises ValueError over 4300 digits
    assert server._num("12") == 12


def test_a_file_that_vanishes_between_is_file_and_stat_is_an_input_error(tmp_path, monkeypatch):
    allowed = tmp_path / "allowed"
    allowed.mkdir()
    ghost = allowed / "gone.txt"  # never created: `stat()` raises as if it had just been removed
    monkeypatch.setattr(config, "ALLOWED_DIRS", [allowed.resolve()])
    monkeypatch.setattr(Path, "is_file", lambda self, *a, **k: True)
    with pytest.raises(server.InputError):
        server._probe_len(None, str(ghost))
    with pytest.raises(server.InputError):
        server._read_input(None, str(ghost), 10**9)


def test_a_400_with_an_empty_body_retries_without_the_schema(monkeypatch):
    """T86, I-2: the body that really arrives is a `str`; an empty one gives no reason to skip."""
    for body in ("", "  \n"):
        result, status, sent = _call_with_400(monkeypatch, body)
        assert result.ok and status == "fallback" and len(sent) == 2


# --- LOCAL_DELEGATE_LOG empty counts as unset --------------------------------------------------
def _rotation_with(value: str | None) -> str:
    env = {k: v for k, v in os.environ.items() if not k.startswith("LOCAL_DELEGATE_")}
    env["PYTHONPATH"] = str(ROOT / "src")
    if value is not None:
        env["LOCAL_DELEGATE_LOG"] = value
    code = "from local_delegate import config; print(config.LOG_ROTATION_ENABLED)"
    out = subprocess.run(
        [sys.executable, "-c", code], env=env, capture_output=True, text=True, check=True
    )
    return out.stdout.strip()


def test_an_empty_log_variable_keeps_the_rotation_on():
    assert _rotation_with("") == "True"
    assert _rotation_with("   ") == "True"
    assert _rotation_with(None) == "True"


def test_a_log_variable_with_a_path_turns_the_rotation_off(tmp_path):
    """Positive control: the subprocess does see the variable when it has a value."""
    assert _rotation_with(str(tmp_path / "u.jsonl")) == "False"


# --- the URL in the texts has no credentials ---------------------------------------------------
@backend_mock.mock
def test_status_does_not_show_the_credentials(monkeypatch):
    monkeypatch.setattr(config, "BASE_URL", "http://bob:hunter2@test-backend/v1")
    backend_mock.get("http://test-backend/running").mock(side_effect=httpx2.ConnectError("down"))
    backend_mock.get("http://test-backend/v1/models").mock(side_effect=httpx2.ConnectError("down"))
    text = server.local_status()
    assert "hunter2" not in text and "bob" not in text
    assert "test-backend" in text  # guard: the host is still shown


# --- _accounting tolerates a non-numeric field --------------------------------------------------
@pytest.mark.parametrize("bad", ["abc", "12 KB", None, [], {}, float("nan"), True])
@pytest.mark.parametrize("field", ["chunks", "chars_in", "chars_out", "tokens_in", "tokens_out"])
def test_accounting_does_not_raise_with_a_non_numeric_field(field, bad):
    row = {"ok": True, "source": "path", "chars_in": 100, "chars_out": 10, field: bad}
    result = server._accounting(row)
    assert isinstance(result["tokens_in"], int) and isinstance(result["backend_calls"], int)


def test_accounting_reads_a_number_written_as_text():
    row = {"ok": True, "chars_in": "300", "chars_out": "30", "chunks": "3"}
    assert server._accounting(row)["backend_calls"] == 3
    assert server._accounting({"ok": True, "chunks": "abc"})["backend_calls"] == 1
