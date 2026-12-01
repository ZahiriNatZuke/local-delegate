"""Tests for scripts/check_bilingual_docs.py (REQ-039)."""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

_SPEC = importlib.util.spec_from_file_location(
    "check_bilingual_docs",
    Path(__file__).resolve().parent.parent / "scripts" / "check_bilingual_docs.py",
)
bilingual = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(bilingual)


def _page(selector_to: str, h2: int) -> str:
    body = "".join(f"\n## Sección {i}\n\ntexto\n" for i in range(h2))
    return f"# Título\n\n[Idioma]({selector_to})\n{body}"


def _make(root: Path, *, es_h2=2, en_h2=2, wiki_en=True, with_links=True) -> None:
    (root / "docs" / "wiki").mkdir(parents=True)
    (root / "README.md").write_text(
        _page("README.es.md" if with_links else "x", 2), encoding="utf-8"
    )
    (root / "README.es.md").write_text(_page("README.md", 2), encoding="utf-8")
    (root / "docs/wiki/Home.md").write_text(_page("Home.en.md", es_h2), encoding="utf-8")
    if wiki_en:
        (root / "docs/wiki/Home.en.md").write_text(_page("Home.md", en_h2), encoding="utf-8")


def test_complete_pair_passes(tmp_path):
    _make(tmp_path)
    assert bilingual.check(tmp_path) == []
    assert bilingual.main(["--root", str(tmp_path)]) == 0


def test_changing_only_one_version_fails(tmp_path):
    _make(tmp_path, en_h2=3)
    failures = bilingual.check(tmp_path)
    assert len(failures) == 1 and "`##`" in failures[0]
    assert bilingual.main(["--root", str(tmp_path)]) == 1


def test_missing_twin_fails(tmp_path):
    _make(tmp_path, wiki_en=False)
    assert any("Home.en.md: falta" in f for f in bilingual.check(tmp_path))


def test_orphan_english_page_fails(tmp_path):
    _make(tmp_path)
    (tmp_path / "docs/wiki/Home.md").unlink()
    assert any("Home.md: falta" in f for f in bilingual.check(tmp_path))


def test_missing_selector_fails(tmp_path):
    _make(tmp_path, with_links=False)
    assert any("README.md: sin selector" in f for f in bilingual.check(tmp_path))


def test_headings_in_code_fences_do_not_count():
    assert bilingual.h2_count("## a\n```\n## no\n```\n### no\n## b\n") == 2


def test_warn_only_exits_zero_with_failures(tmp_path, capsys):
    _make(tmp_path, wiki_en=False)
    assert bilingual.main(["--root", str(tmp_path), "--warn-only"]) == 0
    assert "AVISO" in capsys.readouterr().out


@pytest.mark.parametrize("flag", [[], ["--warn-only"]])
def test_real_repo_runs(flag):
    assert bilingual.main(flag) in (0, 1)


def test_release_aborts_when_docs_are_not_bilingual(tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location(
        "release_mod", Path(__file__).resolve().parent.parent / "scripts" / "release.py"
    )
    release = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(release)
    _make(tmp_path, wiki_en=False)
    scripts = tmp_path / "scripts"
    scripts.mkdir()
    (scripts / "check_bilingual_docs.py").write_text(
        (Path(__file__).resolve().parent.parent / "scripts" / "check_bilingual_docs.py").read_text(
            encoding="utf-8"
        ),
        encoding="utf-8",
    )
    assert any("Home.en.md" in f for f in release._bilingual_docs_failures(tmp_path))
    monkeypatch.setattr(release, "_declared_versions", lambda: {"x": "1.2.3"})
    monkeypatch.setattr(release, "_stale_generated", lambda v: [])
    monkeypatch.setattr(release, "_bilingual_docs_failures", lambda root=tmp_path: ["falta algo"])
    with pytest.raises(SystemExit):
        release._checks("1.2.3")
