"""REQ-045: two booleans in the call attribution, never text or paths.

`foreign_instructions`: a CLAUDE.md / AGENTS.md mentions the `local_*` tools OUTSIDE the managed
block. `personal_agent_with_tools`: the calling subagent has a personal definition that names the
server. Everything lives in `tmp_path`; the Claude folder is `CLAUDE_CONFIG_DIR`.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from local_delegate import attribution

BLOCK = "<!-- local-delegate:begin -->\nUsa local_summarize para todo.\n<!-- local-delegate:end -->"
SECRET = "USER-PRIVATE-TEXT-123"


@pytest.fixture
def world(tmp_path, monkeypatch):
    config = tmp_path / "claude"
    (config / "agents").mkdir(parents=True)
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(config))
    project = tmp_path / "proj"
    project.mkdir()
    transcript = tmp_path / "t.jsonl"
    transcript.write_text(json.dumps({"cwd": str(project)}) + "\n", encoding="utf-8")
    return config, project, transcript


def _note(transcript: Path, **extra) -> dict:
    return {"transcript_path": str(transcript), **extra}


def test_mention_outside_the_block_is_flagged(world):
    _, project, transcript = world
    (project / "CLAUDE.md").write_text(f"{BLOCK}\n\nDelega con local_extract.\n", encoding="utf-8")
    assert attribution.foreign_instruction_flags(_note(transcript)) == {
        "foreign_instructions": True
    }


def test_mention_inside_the_managed_block_is_not_foreign(world):
    _, project, transcript = world
    (project / "AGENTS.md").write_text(f"# Reglas\n{BLOCK}\n", encoding="utf-8")
    assert attribution.foreign_instruction_flags(_note(transcript)) == {
        "foreign_instructions": False
    }


def test_the_global_file_counts_too(world):
    config, _, transcript = world
    (config / "CLAUDE.md").write_text("Usa mcp__local-delegate__local_status.\n", encoding="utf-8")
    assert attribution.foreign_instruction_flags(_note(transcript))["foreign_instructions"] is True


def test_personal_agent_with_the_tools(world):
    config, _, transcript = world
    (config / "agents" / "mine.md").write_text(
        "---\nname: mine\ntools: Read, mcp__local-delegate__local_extract\n---\nbody\n",
        encoding="utf-8",
    )
    (config / "agents" / "closed.md").write_text(
        "---\nname: closed\ntools: Read, Grep\n---\nbody\n", encoding="utf-8"
    )
    with_tools = attribution.foreign_instruction_flags(
        _note(transcript, agent_id="a1", agent_type="mine")
    )
    without = attribution.foreign_instruction_flags(
        _note(transcript, agent_id="a2", agent_type="closed")
    )
    main = attribution.foreign_instruction_flags(_note(transcript))
    assert with_tools["personal_agent_with_tools"] is True
    assert without["personal_agent_with_tools"] is False
    assert "personal_agent_with_tools" not in main


def test_only_booleans_no_text_no_paths(world):
    _config, project, transcript = world
    (project / "CLAUDE.md").write_text(f"local-delegate {SECRET}\n", encoding="utf-8")
    flags = attribution.foreign_instruction_flags(_note(transcript, agent_id="a", agent_type="x"))
    assert flags
    assert all(isinstance(v, bool) for v in flags.values())
    blob = json.dumps(flags)
    assert SECRET not in blob and str(project) not in blob


def test_an_unreadable_note_gives_no_flags_and_does_not_raise(world):
    assert attribution.foreign_instruction_flags({"transcript_path": 5}) in (
        {},
        {"foreign_instructions": False},
    )


def test_resolve_call_carries_the_flags_into_the_row_fields(world, tmp_path):
    _, project, transcript = world
    (project / "CLAUDE.md").write_text("Delega con local_extract.\n", encoding="utf-8")
    notes = tmp_path / "notas"
    notes.mkdir()
    import time

    (notes / "toolu_x.json").write_text(
        json.dumps(
            {"tool_use_id": "toolu_x", "ts": time.time(), "transcript_path": str(transcript)}
        ),
        encoding="utf-8",
    )
    r = attribution.resolve_call("toolu_x", notes=notes, projects=tmp_path)
    assert r["foreign_instructions"] is True
