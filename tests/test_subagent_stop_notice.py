"""REQ-022: al terminar un subagente, el hook cuenta sus llamadas `local_*` y avisa."""

from __future__ import annotations

import importlib.util
import io
import json
import sys
from pathlib import Path

import pytest

HOOKS = Path(__file__).parents[1] / "src" / "local_delegate" / "resources" / "hooks"
sys.path.insert(0, str(HOOKS))


def _load(name: str):
    spec = importlib.util.spec_from_file_location(name, HOOKS / f"{name}.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


stop = _load("subagent_stop")


def _tool_use(name: str) -> str:
    block = {"type": "tool_use", "id": "t1", "name": name, "input": {}}
    return json.dumps({"type": "assistant", "message": {"role": "assistant", "content": [block]}})


def _transcript(tmp_path: Path, names: list[str]) -> Path:
    path = tmp_path / "agent-ag1.jsonl"
    lines = [json.dumps({"type": "user", "message": {"role": "user", "content": "hola"}})]
    lines += [_tool_use(name) for name in names]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def _run(monkeypatch, capsys, payload, *, lang="es", enabled="1"):
    monkeypatch.setenv("LD_HOOK_ENABLED", enabled)
    monkeypatch.setenv("LOCAL_DELEGATE_LANG", lang)
    monkeypatch.setattr(sys, "stdin", io.TextIOWrapper(io.BytesIO(json.dumps(payload).encode())))
    stop.main()
    return capsys.readouterr().out


def test_counts_only_local_tools_of_the_mcp(tmp_path, monkeypatch, capsys):
    path = _transcript(
        tmp_path,
        [
            "mcp__local-delegate__local_summarize",
            "mcp__local-delegate__local_summarize",
            "mcp__local-delegate__local_extract",
            "mcp__local-delegate__local_status",
            "mcp__other__local_summarize",  # otro servidor: no cuenta
            "Read",
            "Grep",
        ],
    )
    out = _run(monkeypatch, capsys, {"agent_transcript_path": str(path)})
    message = json.loads(out)["systemMessage"]
    assert "4 llamadas" in message
    assert "local_summarize x2" in message
    assert "mcp__" not in message


def test_zero_calls_is_reported_not_hidden(tmp_path, monkeypatch, capsys):
    path = _transcript(tmp_path, ["Read", "Grep"])
    message = json.loads(_run(monkeypatch, capsys, {"agent_transcript_path": str(path)}))
    assert "ninguna tool" in message["systemMessage"]


def test_english_text(tmp_path, monkeypatch, capsys):
    path = _transcript(tmp_path, ["mcp__local-delegate__local_extract"])
    out = _run(monkeypatch, capsys, {"agent_transcript_path": str(path)}, lang="en")
    assert "1 `local_*` call" in json.loads(out)["systemMessage"]


def test_builds_the_subagent_transcript_from_the_session_one(tmp_path, monkeypatch, capsys):
    main = tmp_path / "sess.jsonl"
    main.write_text("", encoding="utf-8")
    own = tmp_path / "sess" / "subagents"
    own.mkdir(parents=True)
    (own / "agent-ag9.jsonl").write_text(
        _tool_use("mcp__local-delegate__local_summarize") + "\n", encoding="utf-8"
    )
    payload = {"transcript_path": str(main), "agent_id": "ag9"}
    assert "1 llamada `local_*`" in json.loads(_run(monkeypatch, capsys, payload))["systemMessage"]


@pytest.mark.parametrize("agent_id", ["ag404", None])
def test_never_counts_the_main_thread(tmp_path, monkeypatch, capsys, agent_id):
    """T92, H2: without `agent_transcript_path` and without the subagent's own file, the hook stays
    quiet instead of counting the main thread's `local_*` calls."""
    main = tmp_path / "sess.jsonl"
    main.write_text(_tool_use("mcp__local-delegate__local_summarize") + "\n", encoding="utf-8")
    payload = {"transcript_path": str(main)}
    if agent_id is not None:
        payload["agent_id"] = agent_id
    assert _run(monkeypatch, capsys, payload) == ""
    # Control: the same main file named as the subagent's own IS counted, so silence is the rule.
    out = _run(monkeypatch, capsys, {"agent_transcript_path": str(main)})
    assert "1 llamada `local_*`" in json.loads(out)["systemMessage"]


@pytest.mark.parametrize(
    "payload",
    [{}, {"agent_transcript_path": "no/existe.jsonl"}, {"agent_transcript_path": 5}, []],
)
def test_without_a_readable_transcript_it_stays_quiet(monkeypatch, capsys, payload):
    assert _run(monkeypatch, capsys, payload) == ""


def test_broken_input_and_switch_off_stay_quiet(tmp_path, monkeypatch, capsys):
    path = _transcript(tmp_path, ["mcp__local-delegate__local_summarize"])
    assert _run(monkeypatch, capsys, {"agent_transcript_path": str(path)}, enabled="0") == ""
    monkeypatch.setattr(sys, "stdin", io.TextIOWrapper(io.BytesIO(b"{no json")))
    stop.main()
    assert capsys.readouterr().out == ""


def test_corrupt_lines_are_skipped(tmp_path):
    path = tmp_path / "t.jsonl"
    path.write_text(
        "mcp__local-delegate__local_x roto\n" + _tool_use("mcp__local-delegate__local_x") + "\n",
        encoding="utf-8",
    )
    assert stop.count_local_calls(path) == {"local_x": 1}


def test_the_hook_name_is_registered():
    from local_delegate import hook_entry

    assert hook_entry.HOOKS["subagent-stop"] == ("subagent_stop.py", False)
