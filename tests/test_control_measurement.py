"""REQ-046: `scripts/control_measurement.py --dry-run` runs with a simulated HOME, spends no quota
(never launches `claude`) and leaves the real `~/.claude.json` as it was."""

from __future__ import annotations

import hashlib
import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "control_measurement.py"


@pytest.fixture
def module():
    spec = importlib.util.spec_from_file_location("control_measurement", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture
def fake_home(tmp_path, monkeypatch):
    home = tmp_path / "realhome"
    home.mkdir()
    (home / ".claude.json").write_text('{"mcpServers": {"x": {}}}', encoding="utf-8")
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    return home


def test_dry_run_changes_nothing_and_launches_no_claude(module, fake_home, monkeypatch, capsys):
    state = fake_home / ".claude.json"
    before = hashlib.sha256(state.read_bytes()).hexdigest()
    launched = []
    real_run = subprocess.run

    def spy(command, *a, **k):
        launched.append(list(command))
        return real_run(command, *a, **k)

    monkeypatch.setattr(module.subprocess, "run", spy)
    code = module.main(["--dry-run", "--tasks", "2", "--json", "--python", sys.executable])
    report = json.loads(capsys.readouterr().out)
    assert code == 0
    assert report["real_state_unchanged"] is True
    assert report["commands"] == [] and report["claude_launched"] is False
    assert hashlib.sha256(state.read_bytes()).hexdigest() == before
    assert launched
    assert all(c[0] != "claude" for c in launched)
    assert all("--no-client-cli" in c and "--dry-run" in c for c in launched)


def test_the_comparison_detects_a_change_of_the_real_file(module, fake_home, monkeypatch):
    """Control: if the install touched the real file, the bench must report it and fail."""
    state = fake_home / ".claude.json"
    real_run = subprocess.run

    def touching(command, *a, **k):
        state.write_text('{"mcpServers": {}}', encoding="utf-8")
        return real_run([sys.executable, "-c", "pass"], *a, **k)

    monkeypatch.setattr(module.subprocess, "run", touching)
    assert module.main(["--dry-run", "--tasks", "1", "--python", sys.executable]) == 1
