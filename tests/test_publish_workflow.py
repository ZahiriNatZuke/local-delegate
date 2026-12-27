"""Static checks of `.github/workflows/publish.yml`: SBOM and attestations of every release.

A release that ships without its SBOM or its attestations looks exactly like one that has them, so
the workflow is checked here: the steps exist, they run on the files that go to PyPI, the job that
runs the build cannot sign or write to the release, and nothing fails silently.
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).parents[1]
RELEASE_STEP = "Adjuntar los ficheros firmados y los SBOM a la GitHub Release y publicarla"
WORKFLOW = ROOT / ".github" / "workflows" / "publish.yml"

if not WORKFLOW.is_file():
    pytest.skip(
        ".github/ is not in the tree (sdist): these tests need the repository",
        allow_module_level=True,
    )

SHA_PIN = re.compile(r"^[\w.-]+/[\w./-]+@[0-9a-f]{40}$")
SIGNING_ACTIONS = (
    "actions/attest-build-provenance",
    "actions/attest",
    "actions/upload-artifact",
    "actions/download-artifact",
)


@pytest.fixture(scope="module")
def workflow() -> dict:
    return yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))


def _steps(workflow: dict, job: str) -> list[dict]:
    return workflow["jobs"][job]["steps"]


def _index(steps: list[dict], *, name: str | None = None, uses: str | None = None) -> int:
    for position, step in enumerate(steps):
        if name is not None and step.get("name") == name:
            return position
        if uses is not None and str(step.get("uses", "")).startswith(uses + "@"):
            return position
    raise AssertionError(f"step not found: {name or uses}")


def test_no_default_permissions_and_build_job_cannot_write(workflow):
    assert workflow["permissions"] == {}
    # The job that runs the build (third-party build hooks included) only reads and gets its OIDC
    # token for PyPI: signing and writing to the release belong to `attest`.
    assert workflow["jobs"]["pypi"]["permissions"] == {"contents": "read", "id-token": "write"}


def test_attest_job_has_exactly_the_permissions_it_needs(workflow):
    job = workflow["jobs"]["attest"]
    assert job["permissions"] == {
        "contents": "write",
        "id-token": "write",
        "attestations": "write",
    }
    assert set(job["needs"]) == {"check-version", "pypi"}


def test_sbom_is_built_from_the_lockfile_before_publishing(workflow):
    steps = _steps(workflow, "pypi")
    sbom = _index(steps, name="SBOM (CycloneDX) de las dependencias de ejecución")
    upload = _index(steps, uses="actions/upload-artifact")
    publish = _index(steps, name="Publish to PyPI (trusted publishing)")
    build = _index(steps, name="Build")
    assert build < sbom < upload < publish
    command = steps[sbom]["run"]
    for piece in ("uv export", "--format cyclonedx1.5", "--frozen", "--no-dev"):
        assert piece in command
    # The step validates what it wrote: an empty or malformed file stops the release.
    assert "bomFormat" in command and "sys.exit" in command


def test_the_files_sent_to_pypi_are_the_ones_signed(workflow):
    upload = _steps(workflow, "pypi")[
        _index(_steps(workflow, "pypi"), uses="actions/upload-artifact")
    ]
    assert upload["with"]["if-no-files-found"] == "error"
    assert "dist/" in upload["with"]["path"] and "sbom/" in upload["with"]["path"]
    steps = _steps(workflow, "attest")
    download = steps[_index(steps, uses="actions/download-artifact")]
    assert download["with"]["name"] == upload["with"]["name"]
    provenance = steps[_index(steps, uses="actions/attest-build-provenance")]
    # `actions/attest-sbom` was deprecated in favour of `actions/attest`, with the same inputs.
    sbom = steps[_index(steps, uses="actions/attest")]
    assert not any(str(step.get("uses", "")).startswith("actions/attest-sbom@") for step in steps)
    assert provenance["with"]["subject-path"] == "dist/*"
    assert sbom["with"]["subject-path"] == "dist/*"
    assert sbom["with"]["sbom-path"].startswith("sbom/local-delegate-mcp-")
    assert sbom["with"]["sbom-path"].endswith(".cdx.json")


def test_the_panel_has_its_own_sbom_signed_and_out_of_the_job_with_the_pypi_token(workflow):
    job = workflow["jobs"]["panel-sbom"]
    assert job["permissions"] == {"contents": "read"}
    # No version reaches PyPI without the list of its panel.
    assert "panel-sbom" in workflow["jobs"]["pypi"]["needs"]
    command = job["steps"][_index(job["steps"], name="SBOM (CycloneDX) of the web panel")]["run"]
    assert "set -euo pipefail" in command
    written = "sbom/local-delegate-mcp-panel-${VERSION}.cdx.json"
    assert f'--out "{written}"' in command
    upload = job["steps"][_index(job["steps"], uses="actions/upload-artifact")]["with"]
    assert upload["if-no-files-found"] == "error" and upload["path"] == "sbom/"

    steps = _steps(workflow, "attest")
    downloads = [s["with"] for s in steps if "download-artifact@" in str(s.get("uses", ""))]
    assert {"name": upload["name"], "path": "sbom/"} in downloads
    signed = steps[_index(steps, name="Attestation del SBOM del panel")]
    assert signed["uses"].startswith("actions/attest@")
    assert signed["with"]["subject-path"] == "dist/*"
    assert signed["with"]["sbom-path"].startswith("sbom/local-delegate-mcp-panel-")


def test_the_release_ends_with_the_signed_files(workflow):
    """`release.py` creates it empty: a local build has other hashes and no signature."""
    steps = _steps(workflow, "attest")
    release = _index(steps, name=RELEASE_STEP)
    assert release == len(steps) - 1  # after every signature
    command = steps[release]["run"]
    for piece in ("dist/*.whl", "dist/*.tar.gz", "--clobber", "-panel-${VERSION}.cdx.json"):
        assert piece in command


def test_signing_actions_are_pinned_by_commit(workflow):
    seen = set()
    for job in workflow["jobs"].values():
        for step in job["steps"]:
            uses = str(step.get("uses", ""))
            action = uses.split("@")[0]
            if action in SIGNING_ACTIONS:
                seen.add(action)
                assert SHA_PIN.match(uses), f"{uses} must be pinned by a full commit SHA"
    assert seen == set(SIGNING_ACTIONS)


def test_every_action_of_the_release_is_pinned_by_commit(workflow):
    """The jobs that publish hold `id-token: write`: a moved tag must not change what they run."""
    seen = []
    for job in workflow["jobs"].values():
        for step in job["steps"]:
            if uses := str(step.get("uses", "")):
                seen.append(uses)
                assert SHA_PIN.match(uses), f"{uses} must be pinned by a full commit SHA"
    assert {"actions/checkout", "astral-sh/setup-uv"} <= {uses.split("@")[0] for uses in seen}


def test_nothing_in_the_attest_job_fails_silently(workflow):
    job = workflow["jobs"]["attest"]
    assert "continue-on-error" not in job
    for step in job["steps"]:
        assert "continue-on-error" not in step, step.get("name")
        assert "|| true" not in step.get("run", ""), step.get("name")
    release = job["steps"][_index(job["steps"], name=RELEASE_STEP)]
    assert "set -euo pipefail" in release["run"]
    assert "gh release upload" in release["run"]
    assert job["steps"][-1] is release, "publishing the release is the last thing"


#: A `gh` that remembers what it was asked and holds a release: `DRAFT` and the names in `assets`.
FAKE_GH = """#!/usr/bin/env bash
echo "$*" >> "$STATE/calls"
case "$*" in
  *"--json isDraft"*) [ -f "$STATE/draft" ] || exit 1; cat "$STATE/draft" ;;
  *"--json assets"*) cat "$STATE/assets" ;;
  "release upload"*) for file in "$@"; do
      case "$file" in dist/*|sbom/*) [ "$file" = "$LOST" ] || basename "$file" >> "$STATE/assets" ;; esac
    done ;;
  *"--draft=false"*) echo false > "$STATE/draft" ;;
esac
"""


@pytest.mark.skipif(sys.platform == "win32", reason="the step runs in the bash of the runner")
@pytest.mark.parametrize(
    ("draft", "lost", "code", "changes"),
    [
        ("true", "", 0, ["upload", "edit"]),
        ("true", "sbom/local-delegate-mcp-1.2.3.cdx.json", 1, ["upload"]),
        ("false", "", 1, []),  # published and without its files: it cannot be touched
        ("", "", 1, []),  # nobody made the release
    ],
    ids=["draft", "a-file-is-lost", "already-published", "missing"],
)
def test_the_release_is_published_last_and_only_when_complete(
    workflow, tmp_path, draft, lost, code, changes
):
    steps = workflow["jobs"]["attest"]["steps"]
    state = tmp_path / "state"
    for folder in ("dist", "sbom", "bin", "state"):
        (tmp_path / folder).mkdir()
    for name in (
        "dist/local_delegate_mcp-1.2.3-py3-none-any.whl",
        "dist/local_delegate_mcp-1.2.3.tar.gz",
        "sbom/local-delegate-mcp-1.2.3.cdx.json",
        "sbom/local-delegate-mcp-panel-1.2.3.cdx.json",
    ):
        (tmp_path / name).write_text("x")
    gh = tmp_path / "bin" / "gh"
    gh.write_text(FAKE_GH)
    gh.chmod(0o755)
    (state / "assets").write_text("")
    if draft:
        (state / "draft").write_text(draft + "\n")
    env = {
        "PATH": f"{gh.parent}{os.pathsep}{os.environ['PATH']}",
        "STATE": str(state),
        "LOST": lost,
        "VERSION": "1.2.3",
        "GITHUB_REPOSITORY": "o/r",
    }

    def run() -> int:
        script = steps[_index(steps, name=RELEASE_STEP)]["run"]
        return subprocess.run(["bash", "-c", script], cwd=tmp_path, env=env).returncode

    def changed() -> list[str]:
        calls = [line.split()[1] for line in (state / "calls").read_text().splitlines()]
        return [call for call in calls if call != "view"]

    assert run() == code
    assert changed() == changes
    if code == 0:
        assert run() == 0, "a second run over a complete one only looks"
        assert changed() == changes
