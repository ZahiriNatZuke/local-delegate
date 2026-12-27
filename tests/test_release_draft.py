"""`scripts/release.py` leaves a draft and makes the tag: `publish.yml` completes it and publishes it."""

from __future__ import annotations

import importlib.util
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).parents[1] / "scripts" / "release.py"

if not SCRIPT.is_file():
    pytest.skip("scripts/ is not in the tree (sdist)", allow_module_level=True)


@pytest.fixture
def release(monkeypatch):
    spec = importlib.util.spec_from_file_location("release_script_draft", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.calls = []
    module.failing = ""

    def run(cmd, **_kwargs):
        module.calls.append(cmd)
        answer = "abc123\n" if cmd[0] == "git" else "https://example.test/draft\n"
        failed = bool(module.failing) and module.failing in cmd
        return subprocess.CompletedProcess(cmd, int(failed), answer, "no" if failed else "")

    monkeypatch.setattr(module, "_run", run)
    return module


def test_the_draft_goes_first_and_the_tag_after(release):
    """The tag starts the workflow, which needs the release to be there already."""
    assert release._create_release("1.2.3", "notes") == "https://example.test/draft"
    _commit, draft, tag = release.calls
    assert draft[:4] == ["gh", "release", "create", "v1.2.3"] and "--draft" in draft
    assert draft[draft.index("--target") + 1] == "abc123"
    assert "ref=refs/tags/v1.2.3" in tag and "sha=abc123" in tag
    assert not Path(draft[draft.index("--notes-file") + 1]).exists()


@pytest.mark.parametrize(("failing", "calls"), [("release", 2), ("api", 3)])
def test_a_failure_stops_there_and_says_what_is_left(release, capsys, failing, calls):
    release.failing = failing
    with pytest.raises(SystemExit):
        release._create_release("1.2.3", "notes")
    assert len(release.calls) == calls
    assert ("gh release delete v1.2.3" in capsys.readouterr().err) is (failing == "api")
