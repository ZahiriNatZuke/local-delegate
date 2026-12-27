#!/usr/bin/env python3
"""Writes the CycloneDX SBOM of the web panel that travels inside the wheel.

The SBOM of the release (`uv export`) covers the Python dependencies. The wheel also carries the built
panel, which comes from npm packages, and two things copied into the repository: Chart.js
(`resources/vendor/vendor.json`) and the Jost font. This lists the three:

- the npm packages of `frontend/pnpm-lock.yaml`, with `pnpm sbom --lockfile-only`: nothing is installed
  and no package runs. They are what the panel is BUILT with; only part of them reaches the output.
- the vendored files, with the version and the SHA-256 of `vendor.json`.
- the font, with the SHA-256 of its file. Its version is not recorded in the repository.

Only the standard library, like `build_panel.py`.

Usage:
    python scripts/panel_sbom.py --version 0.59.0 --out sbom/local-delegate-mcp-panel-0.59.0.cdx.json
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FRONTEND = ROOT / "frontend"
PACKAGE = "@local-delegate/panel"
VENDOR = ROOT / "src" / "local_delegate" / "resources" / "vendor" / "vendor.json"
FONT = FRONTEND / "packages" / "ui" / "src" / "fonts" / "jost-latin-wght.woff2"
SPEC_VERSION = "1.5"
#: Without these the list is not the panel's: the build changed and this script did not.
EXPECTED = ("astro", "tailwindcss", "chart.js", "jost")


class SbomError(Exception):
    """A failure with a message for whoever runs the script."""


def npm_sbom() -> dict:
    """The CycloneDX document pnpm makes from the lockfile."""
    pnpm = shutil.which("pnpm")
    if pnpm is None:
        raise SbomError("pnpm is not in PATH: the npm packages cannot be listed.")
    with tempfile.TemporaryDirectory() as folder:
        out = Path(folder) / "npm.cdx.json"
        command = [
            *(pnpm, "sbom", "--sbom-format", "cyclonedx", "--sbom-spec-version", SPEC_VERSION),
            *("--lockfile-only", "--prod", "--sbom-type", "application"),
            *("--filter", PACKAGE, "--out", str(out)),
        ]
        done = subprocess.run(command, cwd=FRONTEND, capture_output=True, text=True, check=False)
        if done.returncode != 0 or not out.is_file():
            raise SbomError(f"`pnpm sbom` failed: {(done.stderr or done.stdout).strip()}")
        return json.loads(out.read_text(encoding="utf-8"))


def copied_components() -> list[dict]:
    """The files of the wheel that no lockfile knows: the vendored ones and the font."""
    components = []
    for entry in json.loads(VENDOR.read_text(encoding="utf-8"))["files"]:
        name, version = entry["name"], entry["version"]
        purl = f"pkg:{entry['ecosystem']}/{name}@{version}"
        components.append(
            {
                "type": "library",
                "name": name,
                "version": version,
                "purl": purl,
                "bom-ref": purl,
                "licenses": [{"license": {"id": entry["license"]}}],
                "hashes": [{"alg": "SHA-256", "content": entry["sha256"]}],
                "externalReferences": [{"type": "distribution", "url": entry["source"]}],
            }
        )
    components.append(
        {
            "type": "file",
            "name": "jost",
            "bom-ref": f"file:{FONT.name}",
            "licenses": [{"license": {"id": "OFL-1.1"}}],
            "hashes": [
                {"alg": "SHA-256", "content": hashlib.sha256(FONT.read_bytes()).hexdigest()}
            ],
        }
    )
    return components


def build(version: str, npm: dict) -> dict:
    """`npm` plus the copied files, as the SBOM of the panel of `version`."""
    if npm.get("bomFormat") != "CycloneDX" or npm.get("specVersion") != SPEC_VERSION:
        raise SbomError(f"`pnpm sbom` did not return a CycloneDX {SPEC_VERSION} document.")
    root = npm["metadata"]["component"]
    # The workspace package has no version of its own (0.0.0): the panel's is the release's.
    old_ref = root["bom-ref"]
    ref = f"{old_ref.rpartition('@')[0]}@{version}"
    copied = copied_components()
    dependencies = []
    for entry in npm.get("dependencies", []):
        if entry["ref"] == old_ref:
            refs = [*entry.get("dependsOn", []), *(c["bom-ref"] for c in copied)]
            entry = {**entry, "ref": ref, "dependsOn": refs}
        dependencies.append(entry)
    dependencies += [{"ref": c["bom-ref"], "dependsOn": []} for c in copied]
    component = {**root, "version": version, "purl": ref, "bom-ref": ref}
    document = {
        **npm,
        "metadata": {**npm["metadata"], "component": component},
        "components": [*npm.get("components", []), *copied],
        "dependencies": dependencies,
    }
    names = {c["name"] for c in document["components"]}
    if missing := [name for name in EXPECTED if name not in names]:
        raise SbomError(f"the SBOM of the panel lacks {', '.join(missing)}.")
    return document


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="SBOM of the web panel inside the wheel.")
    parser.add_argument("--version", required=True, help="version of the release")
    parser.add_argument("--out", required=True, type=Path, help="file to write")
    args = parser.parse_args(argv)
    try:
        document = build(args.version, npm_sbom())
    except SbomError as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    args.out.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(document, indent=2, ensure_ascii=False) + "\n"
    args.out.write_text(text, encoding="utf-8", newline="\n")
    print(f"{args.out}: {len(document['components'])} components")
    return 0


if __name__ == "__main__":
    sys.exit(main())
