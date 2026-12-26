"""panel-redesign-astro, REQ-018 and REQ-019: the built panel is versioned and packaged."""

from __future__ import annotations

import importlib.util
import io
import shutil
import subprocess
import tarfile
import tomllib
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[1]
SCRIPT = ROOT / "scripts" / "build_panel.py"

if not SCRIPT.is_file():
    pytest.skip("scripts/ is not in the tree (sdist)", allow_module_level=True)


def _load_script():
    spec = importlib.util.spec_from_file_location("build_panel", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


build_panel = _load_script()
PANEL = "src/local_delegate/resources/panel"


def _tree(folder: Path, files: dict[str, str]) -> Path:
    for name, text in files.items():
        path = folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text.encode("utf-8"))
    return folder


def test_equal_folders_have_no_differences(tmp_path):
    files = {"index.html": "page", "panel/a.js": "a"}
    assert build_panel.differences(_tree(tmp_path / "v", files), _tree(tmp_path / "b", files)) == []


def test_each_kind_of_difference_is_named(tmp_path):
    versioned = _tree(tmp_path / "v", {"index.html": "a\r\n", "panel/old.js": "x"})
    built = _tree(tmp_path / "b", {"index.html": "a\n", "panel/new.js": "x"})
    assert build_panel.differences(versioned, built) == [
        "not in the build (left over): panel/old.js",
        "missing: panel/new.js",
        "different content: index.html",
    ]


@pytest.mark.parametrize(
    ("built", "code", "said"),
    [("page", 0, "matches the build"), ("other", 1, "different content: index.html")],
)
def test_check_compares_a_build_made_aside(tmp_path, monkeypatch, capsys, built, code, said):
    versioned = _tree(tmp_path / "versioned", {"index.html": "page"})
    monkeypatch.setattr(build_panel, "OUTPUT_DIR", versioned)
    monkeypatch.setattr(build_panel, "FRONTEND", tmp_path / "frontend")
    monkeypatch.setattr(build_panel, "build", lambda out: _tree(out, {"index.html": built}))
    assert build_panel.main(["--check"]) == code
    output = capsys.readouterr()
    assert said in output.out + output.err
    assert (versioned / "index.html").read_text(encoding="utf-8") == "page"


def test_a_missing_panel_app_fails_with_a_message(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(build_panel, "APP_DIR", tmp_path / "absent")
    assert build_panel.main([]) == 1
    assert "no package.json" in capsys.readouterr().err


def _distributions(folder: Path, files: list[str]) -> Path:
    folder.mkdir()
    with zipfile.ZipFile(folder / "pkg-1-py3-none-any.whl", "w") as wheel:
        for name in files:
            wheel.writestr(f"local_delegate/resources/{name}", "x")
    with tarfile.open(folder / "pkg-1.tar.gz", "w:gz") as sdist:
        for name in files:
            info = tarfile.TarInfo(f"pkg-1/src/local_delegate/resources/{name}")
            info.size = 1
            sdist.addfile(info, io.BytesIO(b"x"))
    return folder


@pytest.mark.parametrize(
    ("files", "code"),
    [
        (["panel/index.html", "panel/panel/a.js"], 0),
        (["panel/index.html"], 1),
        (["panel/panel/a.js"], 1),
        (["brand/favicon.svg"], 1),
    ],
)
def test_the_distributions_must_carry_the_panel(tmp_path, files, code):
    folder = _distributions(tmp_path / "dist", files)
    assert build_panel.main(["--check-dist", str(folder)]) == code


def test_the_workflows_check_the_distributions():
    for name in ("ci.yml", "publish.yml"):
        text = (ROOT / ".github" / "workflows" / name).read_text(encoding="utf-8")
        assert "scripts/build_panel.py --check-dist" in text, name


def test_the_packaging_excludes_nothing_of_the_panel():
    data = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    targets = data["tool"]["hatch"]["build"]["targets"]
    assert targets["wheel"]["packages"] == ["src/local_delegate"]
    assert "exclude" not in targets["wheel"]
    for pattern in targets["sdist"]["exclude"]:
        assert not f"/{PANEL}/index.html".startswith(f"{pattern.rstrip('/')}/"), pattern


def test_git_ignores_no_built_file():
    """Hatch follows `.gitignore`: an ignored file would be missing from the wheel."""
    if shutil.which("git") is None or not (ROOT / ".git").exists():
        pytest.skip("not a git checkout")
    built = ROOT / PANEL
    names = [p.relative_to(ROOT).as_posix() for p in built.rglob("*") if p.is_file()]
    # The shapes of the names the build gives, so the rules are checked before there is a build.
    names += [f"{PANEL}/index.html"]
    names += [f"{PANEL}/panel/app.Bx1a2_3{suffix}" for suffix in (".js", ".css", ".woff2", ".svg")]
    run = subprocess.run(
        ["git", "check-ignore", "--no-index", "--stdin"],
        cwd=ROOT,
        input="\n".join(names),
        capture_output=True,
        text=True,
        check=False,
    )
    # 0 means something is ignored, 1 nothing; anything else is a failure of git itself.
    assert (run.returncode, run.stdout) == (1, "")
