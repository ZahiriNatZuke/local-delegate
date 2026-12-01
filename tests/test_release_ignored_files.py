"""S-1 (T88): `scripts/release.py` se niega a construir con ficheros ignorados por git en `src/`."""

from __future__ import annotations

import importlib.util
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[1]
SCRIPTS = ROOT / "scripts"

if not SCRIPTS.is_dir():
    pytest.skip("scripts/ no está en el árbol (sdist)", allow_module_level=True)


def _load_script():
    spec = importlib.util.spec_from_file_location("release_script_copy", SCRIPTS / "release.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _git(repo: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True)


def test_ignored_file_in_src_is_reported(tmp_path):
    release = _load_script()
    _git(tmp_path, "init", "-q")
    (tmp_path / ".gitignore").write_text("*.secret\n__pycache__/\n", encoding="utf-8")
    (tmp_path / "src" / "pkg" / "__pycache__").mkdir(parents=True)
    (tmp_path / "src" / "pkg" / "__pycache__" / "m.pyc").write_bytes(b"x")
    (tmp_path / "src" / "pkg" / "token.secret").write_text("x", encoding="utf-8")
    assert release._ignored_in_package(tmp_path) == ["src/pkg/token.secret"]


def test_clean_src_reports_nothing(tmp_path):
    release = _load_script()
    _git(tmp_path, "init", "-q")
    (tmp_path / "src").mkdir()
    assert release._ignored_in_package(tmp_path) == []
