"""T68, REQ-088: a Claude Code or Codex transcript is condensed by program before `local_summarize`.

The transcripts are synthetic (written here in the shape of each client JSONL); nothing real is
copied. The tool runs against a fake backend and every log row goes to the test directory.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from local_delegate import backend_params as bp
from local_delegate import config, i18n, server, transcript_digest

HUGE = "HUGERESULT " * 400  # a tool result: must never reach the model


def _jsonl(rows: list[dict]) -> str:
    return "\n".join(json.dumps(r) for r in rows) + "\n"


def _claude(role: str, content: object, kind: str | None = None) -> dict:
    return {"type": kind or role, "sessionId": "s1", "message": {"role": role, "content": content}}


def claude_transcript() -> str:
    return _jsonl(
        [
            _claude("user", "Fix the parser bug"),
            _claude(
                "assistant",
                [
                    {"type": "thinking", "thinking": "hidden thoughts"},
                    {"type": "text", "text": "I will read the parser first."},
                    {
                        "type": "tool_use",
                        "id": "t1",
                        "name": "Read",
                        "input": {"file_path": "src/parser.py"},
                    },
                ],
            ),
            _claude("user", [{"type": "tool_result", "tool_use_id": "t1", "content": HUGE}]),
            _claude(
                "assistant",
                [
                    {
                        "type": "tool_use",
                        "id": "t2",
                        "name": "Edit",
                        "input": {"file_path": "src/parser.py"},
                    },
                    {
                        "type": "tool_use",
                        "id": "t3",
                        "name": "Bash",
                        "input": {"command": "pytest"},
                    },
                ],
            ),
            _claude(
                "user",
                [
                    {
                        "type": "tool_result",
                        "tool_use_id": "t3",
                        "is_error": True,
                        "content": "2 failed",
                    }
                ],
            ),
            _claude("assistant", "Done, tests still fail."),
        ]
    )


def _item(payload: dict) -> dict:
    return {"timestamp": "2026-01-01T00:00:00Z", "type": "response_item", "payload": payload}


def codex_transcript() -> str:
    patch = "*** Begin Patch\n*** Update File: lib/core.py\n@@\n-a\n+b\n*** End Patch"
    failed = json.dumps({"output": "boom", "metadata": {"exit_code": 2}})
    return _jsonl(
        [
            {"type": "session_meta", "payload": {"id": "c1", "cwd": "/x"}},
            _item(
                {
                    "type": "message",
                    "role": "user",
                    "content": [{"type": "input_text", "text": "Rename the helper"}],
                }
            ),
            _item({"type": "reasoning", "summary": []}),
            _item(
                {
                    "type": "function_call",
                    "name": "shell",
                    "call_id": "k1",
                    "arguments": '{"command": ["ls"]}',
                }
            ),
            _item({"type": "function_call_output", "call_id": "k1", "output": HUGE}),
            _item(
                {"type": "custom_tool_call", "name": "apply_patch", "call_id": "k2", "input": patch}
            ),
            _item({"type": "function_call", "name": "shell", "call_id": "k3", "arguments": "{}"}),
            _item({"type": "function_call_output", "call_id": "k3", "output": failed}),
            _item(
                {
                    "type": "message",
                    "role": "assistant",
                    "content": [{"type": "output_text", "text": "Renamed it."}],
                }
            ),
        ]
    )


def test_detects_both_formats_and_rejects_other_jsonl():
    assert transcript_digest.detect(claude_transcript()) == "claude"
    assert transcript_digest.detect(codex_transcript()) == "codex"
    # Control: a JSON-lines log that is not a transcript, and plain prose, are left alone.
    other = _jsonl([{"tool": "local_summarize", "ok": True}] * 5)
    assert transcript_digest.detect(other) is None
    assert transcript_digest.detect("A plain paragraph.\nAnother line.\n") is None
    assert transcript_digest.digest(other) is None


def test_claude_digest_keeps_turns_tools_files_errors_and_drops_results():
    d = transcript_digest.digest(claude_transcript())
    assert d is not None and d.kind == "claude"
    assert "user: Fix the parser bug" in d.text
    assert "assistant: Done, tests still fail." in d.text
    assert "Read x1" in d.text and "Edit x1" in d.text and "Bash x1" in d.text
    assert "Files edited (1): src/parser.py" in d.text
    assert "[error Bash: 2 failed]" in d.text
    assert "HUGERESULT" not in d.text and "hidden thoughts" not in d.text
    assert d.stats["errors"] == 1 and d.stats["tool_calls"] == 3


def test_codex_digest_reads_patch_files_and_failed_outputs():
    d = transcript_digest.digest(codex_transcript())
    assert d is not None and d.kind == "codex"
    assert "user: Rename the helper" in d.text and "assistant: Renamed it." in d.text
    assert "shell x2" in d.text and "apply_patch x1" in d.text
    assert "Files edited (1): lib/core.py" in d.text
    assert "[error shell: boom]" in d.text
    assert "HUGERESULT" not in d.text


def test_broken_lines_are_skipped_and_counted_and_long_turns_are_clipped():
    rows = claude_transcript().splitlines()
    long_turn = _jsonl([_claude("user", "w " * 2000)])
    d = transcript_digest.digest("\n".join(rows[:2]) + "\n{not json\n" + long_turn)
    assert d is not None and d.stats["skipped_lines"] == 1
    assert max(len(line) for line in d.text.splitlines()) < 700


def test_many_turns_keep_the_head_and_the_tail():
    d = transcript_digest.digest(_jsonl([_claude("user", f"turn number {i}") for i in range(500)]))
    assert d is not None
    assert "turn number 0" in d.text and "turn number 499" in d.text
    assert "turn number 200" not in d.text and "turns omitted" in d.text


class Backend:
    def __init__(self) -> None:
        self.prompts: list[str] = []

    def __call__(self, model: str, payload: dict) -> server.ChatResult:
        self.prompts.append(json.dumps(payload["messages"]))
        return server.ChatResult(text="A short summary.", ok=True, finish_reason="stop")


@pytest.fixture
def backend(reload_config, monkeypatch, tmp_path):
    reload_config()
    bp._forget()
    fake = Backend()
    monkeypatch.setattr(server, "_post_chat", fake)
    monkeypatch.setattr(config, "FEEDBACK_ENABLED", False)
    monkeypatch.setattr(config, "LOG_DIR", tmp_path)
    monkeypatch.setattr(config, "USAGE_LOG", tmp_path / "usage.jsonl")
    yield fake
    bp._forget()


@pytest.mark.parametrize("make", [claude_transcript, codex_transcript])
def test_summarize_sends_the_digest_and_says_so(backend, tmp_path: Path, make):
    file = tmp_path / "session.jsonl"
    file.write_text(make(), encoding="utf-8")
    out = server.local_summarize(path=str(file))
    assert len(backend.prompts) == 1
    assert "HUGERESULT" not in backend.prompts[0]
    assert "condensed by program" in backend.prompts[0]
    kind = transcript_digest.detect(make())
    note = i18n.t("mcp.warning.summarize_transcript", kind=kind, raw=0, digest_len=0)
    assert note.split("(")[0] in out
    assert "Datos con su línea" not in out  # the digest lines are not the file lines: no citations


def test_summarize_leaves_other_jsonl_untouched(backend, tmp_path: Path):
    file = tmp_path / "log.jsonl"
    file.write_text(_jsonl([{"tool": "x", "note": "HUGERESULT"}] * 5), encoding="utf-8")
    out = server.local_summarize(path=str(file))
    assert "HUGERESULT" in backend.prompts[0]
    assert "condensed by program" not in out and "condensado por programa" not in out


def test_lab_measures_without_spending_and_never_writes_content(tmp_path: Path):
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "transcript_lab", Path(__file__).resolve().parents[1] / "scripts" / "transcript_lab.py"
    )
    lab = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(lab)
    files = []
    for name, make in (("a", claude_transcript), ("b", codex_transcript)):
        f = tmp_path / f"{name}.jsonl"
        f.write_text(make(), encoding="utf-8")
        files.append(f)
    plain = tmp_path / "c.jsonl"
    plain.write_text(_jsonl([{"x": 1}] * 4), encoding="utf-8")

    free = lab.run_lab([*files, plain], {"a": "good"}, None)
    assert free["spent"] is False
    a, b, c = free["transcripts"]
    assert a["kind"] == "claude" and b["kind"] == "codex" and c["kind"] is None
    assert a["digest_chars"] < a["raw_chars"] and a["score"] == "good"
    assert "raw_summary_chars" not in a

    seen: list[str] = []

    def fake(text: str) -> str:
        seen.append(text)
        return "SECRETWORDS " * 3

    spent = lab.run_lab(files, {}, fake)
    assert len(seen) == 4 and spent["transcripts"][0]["raw_summary_chars"] == len(
        "SECRETWORDS " * 3
    )
    dumped = json.dumps([free, spent])
    for forbidden in ("Fix the parser bug", "Rename the helper", "HUGERESULT", "SECRETWORDS"):
        assert forbidden not in dumped


_META_ROWS = [
    {"type": "mode", "mode": "normal", "sessionId": "s1"},
    {"type": "permission-mode", "permissionMode": "default", "sessionId": "s1"},
    {"type": "last-prompt", "lastPrompt": "x", "sessionId": "s1"},
    {"type": "ai-title", "aiTitle": "A title", "sessionId": "s1"},
    {"type": "bridge-session", "sessionId": "s1"},
    {"type": "attachment", "attachment": {"type": "x"}},
]


def test_detects_real_session_shape_with_unknown_metadata_lines():
    """Issue 749: real sessions open with metadata lines of types the detector never listed."""
    content = _jsonl([*_META_ROWS, _claude("user", "Fix it"), _claude("assistant", "Done")])
    assert transcript_digest.detect(content) == "claude"
    # A session with a single conversation line still counts; the digest keeps the turns.
    one = _jsonl([*_META_ROWS, _claude("user", "Only one turn")])
    assert transcript_digest.detect(one) == "claude"
    result = transcript_digest.digest(content)
    assert result is not None and "Fix it" in result.text
    # A type nobody has seen yet changes nothing.
    future = _jsonl([{"type": "brand-new-type", "x": 1}, *_META_ROWS, _claude("user", "Hi")])
    assert transcript_digest.detect(future) == "claude"


def test_metadata_only_or_plain_jsonl_is_not_a_transcript():
    # Typed rows with no conversation line, and rows whose `type` is not a string, stay untouched.
    assert transcript_digest.detect(_jsonl(_META_ROWS)) is None
    assert transcript_digest.detect(_jsonl([{"type": 3, "sessionId": "s"}] * 4)) is None
    # A typed log of something else, even with a `message` object, is not a transcript.
    other = _jsonl([{"type": "event", "message": {"a": 1}}] * 5)
    assert transcript_digest.detect(other) is None
    # One transcript row lost among rows without a type (a usage log) is not enough either.
    mixed = _jsonl([_claude("user", "x"), {"tool": "a"}, {"tool": "b"}, {"tool": "c"}])
    assert transcript_digest.detect(mixed) is None


def test_repo_benchmark_results_are_not_transcripts():
    root = Path(__file__).resolve().parent.parent / "benchmarks"
    files = sorted(root.glob("**/results/*.jsonl"))[:5]
    for path in files:
        assert transcript_digest.detect(path.read_text(encoding="utf-8")) is None, path.name
