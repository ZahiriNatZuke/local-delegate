"""T76 (REQ-099, REQ-100): el hook `PreToolUse` sobre `Agent` empuja al subagente y lo marca.

Todo es sintetico y vive en `tmp_path`: el `HOME` y `CLAUDE_CONFIG_DIR` apuntan alli, el log de
telemetria tambien, y las notas se escriben en una carpeta de la prueba. Ninguna llamada va al
backend.
"""

from __future__ import annotations

import importlib.util
import io
import json
import sys
from pathlib import Path

import pytest

from local_delegate import attribution

HOOKS = Path(__file__).parents[1] / "src" / "local_delegate" / "resources" / "hooks"
sys.path.insert(0, str(HOOKS))

import hook_common


def _load(name: str):
    spec = importlib.util.spec_from_file_location(name, HOOKS / f"{name}.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


nudge = _load("subagent_nudge")

TASK = "Revisa el modulo de pagos y dime los riesgos."


@pytest.fixture(autouse=True)
def world(tmp_path, monkeypatch):
    home = tmp_path / "home"
    (home / ".claude" / "agents").mkdir(parents=True)
    for key in ("HOME", "USERPROFILE"):
        monkeypatch.setenv(key, str(home))
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(home / ".claude"))
    monkeypatch.delenv("CLAUDE_PROJECT_DIR", raising=False)
    monkeypatch.setenv("LD_HOOK_ENABLED", "1")
    monkeypatch.setenv("LOCAL_DELEGATE_LANG", "es")
    monkeypatch.delenv("LD_HOOK_SUBAGENT_NUDGE", raising=False)
    monkeypatch.setenv("LD_HOOK_TELEMETRY_LOG", str(tmp_path / "telemetry.jsonl"))
    for module in (hook_common, nudge):
        if hasattr(module, "backend_down"):
            monkeypatch.setattr(module, "backend_down", lambda *a, **k: False)
    monkeypatch.setattr(hook_common, "delegation_off", lambda *a, **k: False)
    monkeypatch.setattr(hook_common, "claude_mcp_disabled", lambda *a, **k: False)
    return home


def _payload(prompt=TASK, subagent_type="general-purpose", **extra):
    tool_input = {"description": "revisar", "prompt": prompt, "subagent_type": subagent_type}
    return {"tool_name": "Agent", "tool_input": tool_input, "permission_mode": "default", **extra}


def _run(monkeypatch, capsys, payload):
    monkeypatch.setattr(sys, "stdin", io.TextIOWrapper(io.BytesIO(json.dumps(payload).encode())))
    nudge.main()
    return capsys.readouterr().out


def _events(tmp_path) -> list[dict]:
    files = sorted(tmp_path.glob("telemetry-*.jsonl"))
    return [json.loads(line) for f in files for line in f.read_text("utf-8").splitlines()]


def _agent_file(home: Path, name: str, tools: str) -> None:
    (home / ".claude" / "agents" / f"{name}.md").write_text(
        f"---\nname: {name}\ntools: {tools}\n---\ncuerpo\n", encoding="utf-8"
    )


# --- REQ-099: el empujon --------------------------------------------------------------------------


def test_the_hook_returns_the_whole_input_with_the_step_at_the_end_of_the_prompt(
    monkeypatch, capsys, tmp_path
):
    out = json.loads(_run(monkeypatch, capsys, _payload()))
    specific = out["hookSpecificOutput"]
    assert specific["hookEventName"] == "PreToolUse"
    # `updatedInput` REPLACES the input: the other fields must travel with it (doc de hooks)
    updated = specific["updatedInput"]
    assert updated["description"] == "revisar"
    assert updated["subagent_type"] == "general-purpose"
    assert updated["prompt"].startswith(TASK)
    assert "ToolSearch" in updated["prompt"] and "local_extract" in updated["prompt"]
    assert updated["prompt"].rstrip().endswith(hook_common.NUDGE_MARKER)
    # never `allow`: that would skip the user's permission prompt
    assert "permissionDecision" not in specific
    assert _events(tmp_path)[-1]["nudge"] == "prompt"


def test_the_english_text(monkeypatch, capsys):
    monkeypatch.setenv("LOCAL_DELEGATE_LANG", "en")
    out = json.loads(_run(monkeypatch, capsys, _payload()))
    prompt = out["hookSpecificOutput"]["updatedInput"]["prompt"]
    assert "~200 lines" in prompt and hook_common.NUDGE_MARKER in prompt


@pytest.mark.parametrize(
    ("lang", "condition", "skip"),
    [("es", "~200 lineas", "salta este paso"), ("en", "~200 lines", "skip this step")],
)
def test_the_step_depends_on_reading_something_large(lang, condition, skip):
    """Issue #792: a subagent that reads nothing large does not pay for the step.

    The condition is a checkable fact (a file over ~200 lines or a long output), not an
    "if it helps", and the text says what to do when it does not hold.
    """
    text = hook_common.hook_text("subagent.nudge", lang=lang, marker=hook_common.NUDGE_MARKER)
    assert condition in text and skip in text
    assert not text.startswith(("Paso 1", "Step 1"))


@pytest.mark.parametrize("off", ["0", "false", "off", "no"])
def test_the_switch_turns_it_off_and_the_log_says_so(monkeypatch, capsys, tmp_path, off):
    monkeypatch.setenv("LD_HOOK_SUBAGENT_NUDGE", off)
    assert _run(monkeypatch, capsys, _payload()) == ""
    assert _events(tmp_path)[-1]["nudge"] == "off"


def test_the_general_switch_of_delegation_silences_it(monkeypatch, capsys, tmp_path):
    monkeypatch.setattr(hook_common, "delegation_off", lambda *a, **k: True)
    assert _run(monkeypatch, capsys, _payload()) == ""
    assert not list(tmp_path.glob("telemetry-*.jsonl"))


def test_a_closed_agent_without_local_tools_is_left_alone(monkeypatch, capsys, tmp_path, world):
    _agent_file(world, "read-only", "Read, Grep")
    assert _run(monkeypatch, capsys, _payload(subagent_type="read-only")) == ""
    event = _events(tmp_path)[-1]
    assert (event["nudge"], event["reason"]) == ("start_only", "closed_agent")


def test_a_closed_agent_that_lists_the_local_tools_is_nudged(monkeypatch, capsys, world):
    _agent_file(world, "with-local", "Read, mcp__local-delegate__local_extract, ToolSearch")
    out = _run(monkeypatch, capsys, _payload(subagent_type="with-local"))
    prompt = json.loads(out)["hookSpecificOutput"]["updatedInput"]["prompt"]
    assert prompt.endswith(hook_common.NUDGE_MARKER)


@pytest.mark.parametrize(
    "prompt",
    ["Usa mcp__local-delegate__local_extract con path.", "Pasa el log por local_lint_summary."],
)
def test_a_prompt_that_already_names_the_tools_is_left_alone(monkeypatch, capsys, tmp_path, prompt):
    assert _run(monkeypatch, capsys, _payload(prompt=prompt)) == ""
    assert _events(tmp_path)[-1]["reason"] == "already_named"


def test_auto_mode_is_left_alone(monkeypatch, capsys, tmp_path):
    # a changed input without `permissionDecision` can be denied by auto mode (doc de hooks)
    payload = _payload()
    payload["permission_mode"] = "auto"
    assert _run(monkeypatch, capsys, payload) == ""
    assert _events(tmp_path)[-1]["reason"] == "auto_mode"


@pytest.mark.parametrize("payload", [{}, {"tool_input": {}}, {"tool_input": {"prompt": "  "}}, []])
def test_a_broken_input_never_raises_nor_prints(monkeypatch, capsys, payload):
    assert _run(monkeypatch, capsys, payload) == ""


def test_the_hook_is_registered_for_agent_in_settings_and_plugin():
    from local_delegate import hook_entry, install

    assert hook_entry.HOOKS["subagent-nudge"][0] == "subagent_nudge.py"
    assert ("subagent_nudge.py", "PreToolUse", "Agent") in install._HOOK_EVENTS
    assert "subagent_nudge.py" in install._SCRIPT_NAMES
    hooks_json = Path(install.__file__).parent / "resources/claude-plugin/local-delegate/hooks"
    plugin = json.loads((hooks_json / "hooks.json").read_text("utf-8"))
    entries = [e for e in plugin["hooks"]["PreToolUse"] if e.get("matcher") == "Agent"]
    assert entries and entries[0]["hooks"][0]["args"][-1] == "subagent-nudge"


# --- REQ-100: el modo en la fila del log ---------------------------------------------------------


def _subagent_input(tmp_path, *, marked: bool, transcript=True):
    main = tmp_path / "sess.jsonl"
    main.write_text("{}\n", encoding="utf-8")
    own = tmp_path / "sess" / "subagents" / "agent-ag1.jsonl"
    own.parent.mkdir(parents=True)
    first = TASK + ("\n\n" + hook_common.NUDGE_MARKER if marked else "")
    if transcript:
        own.write_text(json.dumps({"type": "user", "message": {"content": first}}) + "\n", "utf-8")
    return {
        "tool_use_id": "toolu_01ABC",
        "agent_id": "ag1",
        "agent_type": "general-purpose",
        "transcript_path": str(main),
        "session_id": "s-1",
    }


def test_mode_prompt_when_the_own_transcript_carries_the_marker(tmp_path):
    assert hook_common.nudge_mode(_subagent_input(tmp_path, marked=True)) == "prompt"


def test_mode_start_only_when_the_prompt_was_not_nudged(tmp_path):
    assert hook_common.nudge_mode(_subagent_input(tmp_path, marked=False)) == "start_only"


def test_mode_start_only_without_a_transcript_of_its_own(tmp_path):
    hook_input = _subagent_input(tmp_path, marked=True, transcript=False)
    assert hook_common.nudge_mode(hook_input) == "start_only"


def test_mode_off_when_the_switch_is_off(tmp_path, monkeypatch):
    monkeypatch.setenv("LD_HOOK_SUBAGENT_NUDGE", "0")
    assert hook_common.nudge_mode(_subagent_input(tmp_path, marked=True)) == "off"


def test_the_main_thread_has_no_mode(tmp_path):
    hook_input = _subagent_input(tmp_path, marked=True)
    del hook_input["agent_id"]
    assert hook_common.nudge_mode(hook_input) is None


def test_the_note_carries_the_mode_and_the_log_row_gets_it(tmp_path):
    notes = tmp_path / "notes"
    hook_input = _subagent_input(tmp_path, marked=True)
    assert hook_common.record_call(hook_input, directory=notes)
    row = attribution.resolve_call("toolu_01ABC", notes=notes, projects=tmp_path)
    assert row["caller_kind"] == "subagent"
    assert row["nudge"] == "prompt"


def test_a_main_thread_row_has_no_nudge_field(tmp_path):
    notes = tmp_path / "notes"
    hook_input = _subagent_input(tmp_path, marked=True)
    del hook_input["agent_id"], hook_input["agent_type"]
    assert hook_common.record_call(hook_input, directory=notes)
    row = attribution.resolve_call("toolu_01ABC", notes=notes, projects=tmp_path)
    assert "nudge" not in row


def test_measure_adoption_compares_the_delegation_per_mode():
    sys.path.insert(0, str(Path(__file__).parents[1] / "scripts"))
    import measure_adoption

    def row(mode):
        base = {"tool": "local_extract", "caller_kind": "subagent", "caller_src": "hook"}
        return {**base, **({"nudge": mode} if mode else {})}

    hooks = [{"event": "subagent_nudge", "nudge": m} for m in ("prompt", "prompt", "off")]
    rows = [row("prompt"), row("prompt"), row("off"), row(None), {"tool": "local_extract"}]
    table = measure_adoption.by_nudge(hooks, rows)
    assert table["prompt"] == {"started": 2, "delegations": 2}
    assert table["off"] == {"started": 1, "delegations": 1}
    assert table["start_only"] == {"started": 0, "delegations": 0}
    # main-thread and unknown rows do not count as subagent delegations
    assert table["unmarked"] == {"started": 0, "delegations": 1}
