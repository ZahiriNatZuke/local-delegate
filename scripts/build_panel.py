#!/usr/bin/env python3
"""Builds the panel of the daemon (Astro) and checks that the versioned output is that build.

The sources are in `frontend/apps/panel`; the output is versioned in
`src/local_delegate/resources/panel/`, so nobody needs Node to install local-delegate.

Only the standard library, like `check_vendor.py` and `build_site.py`.

Usage:
    python scripts/build_panel.py                   # build into the package
    python scripts/build_panel.py --check           # build aside and compare (exit 1 if it differs)
    python scripts/build_panel.py --check-dist DIR  # the wheel and the sdist of DIR carry the panel
"""

from __future__ import annotations

import argparse
import hashlib
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FRONTEND = ROOT / "frontend"
APP_DIR = FRONTEND / "apps" / "panel"
OUTPUT_DIR = ROOT / "src" / "local_delegate" / "resources" / "panel"
PACKAGE = "@local-delegate/panel"
#: Where the panel lives inside the wheel; the sdist has it under `<name>-<version>/src/`.
IN_PACKAGE = "local_delegate/resources/panel/"
REGENERATE = "Regenerate it with `python scripts/build_panel.py` and commit the result."


class PanelError(Exception):
    """A failure with a message for whoever runs the script."""


def _pnpm(*arguments: str) -> None:
    pnpm = shutil.which("pnpm")
    if pnpm is None:
        raise PanelError("pnpm is not in PATH: the panel needs Node and pnpm to be built.")
    command = [pnpm, *arguments]
    env = {**os.environ, "ASTRO_TELEMETRY_DISABLED": "1"}
    if subprocess.run(command, cwd=FRONTEND, env=env, check=False).returncode != 0:
        raise PanelError(f"`pnpm {' '.join(arguments)}` failed in {FRONTEND}.")


def build(out_dir: Path | None = None) -> None:
    """Builds the panel into `out_dir`, or into the package (where `astro.config` points)."""
    if not (APP_DIR / "package.json").is_file():
        raise PanelError(f"There is no panel to build: {APP_DIR} has no package.json.")
    _pnpm("install", "--frozen-lockfile")
    target = [] if out_dir is None else ["--outDir", str(out_dir)]
    _pnpm("--filter", PACKAGE, "build", *target)


def _digests(folder: Path) -> dict[str, str]:
    return {
        path.relative_to(folder).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in folder.rglob("*")
        if path.is_file()
    }


def differences(versioned: Path, built: Path) -> list[str]:
    """One line per file that is left over, missing or different in `versioned`."""
    have, want = _digests(versioned), _digests(built)
    return [
        *(f"not in the build (left over): {name}" for name in sorted(have.keys() - want.keys())),
        *(f"missing: {name}" for name in sorted(want.keys() - have.keys())),
        *(
            f"different content: {name}"
            for name in sorted(have.keys() & want.keys())
            if have[name] != want[name]
        ),
    ]


def check() -> None:
    """Rebuilds in a temporary folder and compares it with the versioned output."""
    # Inside the workspace: same drive as the sources, and ignored by git and by Tailwind.
    cache = FRONTEND / "node_modules"
    cache.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".panel-check-", dir=cache) as temporary:
        built = Path(temporary)
        build(built)
        if not (built / "index.html").is_file():
            raise PanelError(f"The build left no index.html in {built}.")
        found = differences(OUTPUT_DIR, built)
    if found:
        lines = "\n".join(f"  {line}" for line in found)
        raise PanelError(f"{OUTPUT_DIR} is not the build of the sources:\n{lines}\n{REGENERATE}")
    print(f"{OUTPUT_DIR} matches the build of the sources.")


def missing_in_distribution(names: list[str], prefix: str) -> list[str]:
    """What the file list of a wheel or sdist lacks of the panel. `prefix` ends in `panel/`."""
    missing = []
    if not any(name.endswith(f"{prefix}index.html") for name in names):
        missing.append(f"{prefix}index.html")
    if not any(f"{prefix}panel/" in name and not name.endswith("/") for name in names):
        missing.append(f"a file under {prefix}panel/")
    return missing


def check_distributions(folder: Path) -> None:
    """The one wheel and the one sdist of `folder` carry the built panel."""
    wheels, sdists = sorted(folder.glob("*.whl")), sorted(folder.glob("*.tar.gz"))
    if len(wheels) != 1 or len(sdists) != 1:
        raise PanelError(f"{folder} must hold one wheel and one sdist.")
    with zipfile.ZipFile(wheels[0]) as wheel:
        lists = [(wheels[0], wheel.namelist(), IN_PACKAGE)]
    with tarfile.open(sdists[0]) as sdist:
        lists.append((sdists[0], sdist.getnames(), f"/src/{IN_PACKAGE}"))
    for archive, names, prefix in lists:
        if missing := missing_in_distribution(names, prefix):
            raise PanelError(f"{archive.name} lacks the panel: {', '.join(missing)}")
        print(f"{archive.name}: carries the panel")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true", help="compare a fresh build")
    mode.add_argument("--check-dist", type=Path, metavar="DIR", help="check wheel and sdist")
    args = parser.parse_args(argv)
    try:
        if args.check_dist:
            check_distributions(args.check_dist)
        elif args.check:
            check()
        else:
            build()
    except PanelError as error:
        print(f"build_panel: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
