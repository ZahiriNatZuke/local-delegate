"""The SBOM of the panel (`scripts/panel_sbom.py`): npm packages, Chart.js and the font."""

from __future__ import annotations

import hashlib
import importlib.util
import json
import shutil
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[1]
SCRIPT = ROOT / "scripts" / "panel_sbom.py"
if not SCRIPT.is_file():
    pytest.skip("scripts/ is not in the tree (sdist)", allow_module_level=True)

_spec = importlib.util.spec_from_file_location("panel_sbom", SCRIPT)
assert _spec and _spec.loader
panel_sbom = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(panel_sbom)

PANEL = "pkg:npm/%40local-delegate/panel"


def _npm(*names: str) -> dict:
    refs = [f"pkg:npm/{name}@1.0.0" for name in names]
    return {
        "bomFormat": "CycloneDX",
        "specVersion": "1.5",
        "metadata": {
            "component": {
                "name": "panel",
                "version": "0.0.0",
                "purl": f"{PANEL}@0.0.0",
                "bom-ref": f"{PANEL}@0.0.0",
            }
        },
        "components": [
            {"type": "library", "name": name, "version": "1.0.0", "bom-ref": ref}
            for name, ref in zip(names, refs, strict=True)
        ],
        "dependencies": [
            {"ref": f"{PANEL}@0.0.0", "dependsOn": refs},
            *({"ref": ref, "dependsOn": []} for ref in refs),
        ],
    }


def test_the_document_joins_the_npm_packages_and_the_copied_files():
    document = panel_sbom.build("9.8.7", _npm("astro", "tailwindcss"))
    assert document["metadata"]["component"]["bom-ref"] == f"{PANEL}@9.8.7"
    parts = {c["name"]: c for c in document["components"]}
    assert set(parts) == {"astro", "tailwindcss", "chart.js", "jost"}
    # Every reference exists, and the panel depends on what was copied too.
    refs = {c["bom-ref"] for c in document["components"]} | {f"{PANEL}@9.8.7"}
    assert {entry["ref"] for entry in document["dependencies"]} == refs
    (panel,) = [e for e in document["dependencies"] if e["ref"] == f"{PANEL}@9.8.7"]
    assert set(panel["dependsOn"]) == refs - {f"{PANEL}@9.8.7"}


def test_the_hashes_are_those_of_the_files_the_wheel_carries():
    parts = {c["name"]: c for c in panel_sbom.copied_components()}
    package = ROOT / "src" / "local_delegate" / "resources"
    chart = (package / "vendor" / "chart.umd.min.js").read_bytes()
    (font,) = (package / "panel" / "panel").glob("jost-latin-wght.*.woff2")
    for name, content in (("chart.js", chart), ("jost", font.read_bytes())):
        assert parts[name]["hashes"] == [
            {"alg": "SHA-256", "content": hashlib.sha256(content).hexdigest()}
        ]


@pytest.mark.parametrize(
    ("npm", "message"),
    [
        (_npm("astro"), "lacks tailwindcss"),
        ({**_npm("astro", "tailwindcss"), "specVersion": "1.7"}, "CycloneDX 1.5"),
        ({}, "CycloneDX 1.5"),
    ],
)
def test_a_list_that_is_not_the_panels_is_refused(npm, message):
    with pytest.raises(panel_sbom.SbomError, match=message):
        panel_sbom.build("9.8.7", npm)


def test_without_pnpm_it_fails_and_writes_nothing(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(panel_sbom.shutil, "which", lambda name: None)
    out = tmp_path / "sbom" / "panel.cdx.json"
    assert panel_sbom.main(["--version", "9.8.7", "--out", str(out)]) == 1
    assert not out.exists()
    assert "pnpm" in capsys.readouterr().err


@pytest.mark.skipif(shutil.which("pnpm") is None, reason="pnpm is not in PATH")
def test_the_real_lockfile_gives_the_whole_list(tmp_path):
    out = tmp_path / "panel.cdx.json"
    assert panel_sbom.main(["--version", "9.8.7", "--out", str(out)]) == 0
    document = json.loads(out.read_text(encoding="utf-8"))
    assert len(document["components"]) > 100
    declared = json.loads(
        (ROOT / "frontend" / "apps" / "panel" / "package.json").read_text(encoding="utf-8")
    )["dependencies"]
    listed = {(c.get("group"), c["name"], c.get("version")) for c in document["components"]}
    for name, version in declared.items():
        if version.startswith("workspace:"):
            continue
        group, _, short = name.rpartition("/")
        assert (group or None, short, version) in listed, name
