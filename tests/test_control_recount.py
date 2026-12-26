"""`scripts/control_recount.py`: what the second count takes as delegated and as light."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
spec = importlib.util.spec_from_file_location("control_recount", SCRIPTS / "control_recount.py")
recount = importlib.util.module_from_spec(spec)
spec.loader.exec_module(recount)


def call(uid: str, name: str, entry: dict, text: str, *, error: bool = False) -> list[dict]:
    use = {"type": "tool_use", "id": uid, "name": name, "input": entry}
    result = {"type": "tool_result", "tool_use_id": uid, "content": text, "is_error": error}
    return [{"message": {"content": [use]}}, {"message": {"content": [result]}}]


@pytest.fixture
def big(tmp_path):
    file = tmp_path / "notes.md"
    file.write_text("x" * 1000, encoding="utf-8")
    return file


def test_a_small_range_is_light_and_a_full_read_is_not(big):
    entry = {"file_path": str(big), "offset": 10, "limit": 5}
    assert recount.recount(call("a", "Read", entry, "y" * 100), big)["share"] == 0.1
    assert (
        recount.recount(call("a", "Read", {"file_path": str(big)}, "y" * 1000), big)["share"] == 1
    )


def test_grep_counts_what_it_brings(big):
    events = call("a", "Grep", {"pattern": "x", "path": str(big.parent)}, "y" * 900)
    assert recount.recount(events, big)["share"] == 0.9


def test_a_shell_command_on_another_file_does_not_count(big):
    events = call("a", "Bash", {"command": "cat other.txt"}, "y" * 900)
    assert recount.recount(events, big)["share"] == 0


@pytest.mark.parametrize(
    ("name", "path", "text", "error", "asked"),
    [
        ("mcp__local-delegate__local_summarize", None, "a summary", False, True),
        ("mcp__local-delegate__local_summarize", None, "[local-delegate error] down", False, False),
        ("mcp__local-delegate__local_summarize", None, "boom", True, False),
        ("mcp__local-delegate__local_summarize", "other.md", "a summary", False, False),
        ("mcp__local-delegate__local_status", None, "ok", False, False),
        ("Read", None, "text", False, False),
    ],
)
def test_asked_is_a_valid_call_of_the_model(big, name, path, text, error, asked):
    events = call("a", name, {"path": path or str(big)}, text, error=error)
    assert recount.recount(events, big)["asked"] is asked


def test_a_default_changes_only_when_the_three_counts_agree():
    def counts(*names):
        return {str(i): {"verdict": n} for i, n in enumerate(names)}

    assert recount.final(counts("remove", "remove", "remove")) == "remove"
    assert recount.final(counts("remove", "keep", "remove")) == "keep"
    assert recount.final(counts("remove", "inconclusive", "keep")) == "inconclusive"
