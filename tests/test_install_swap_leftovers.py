"""T87 (H7): a leftover of a copy does not break the next install, and the skill is staged outside `skills/`."""

from __future__ import annotations

from pathlib import Path

from local_delegate import install


def _tree(root: Path, name: str, text: str) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    (root / name).write_text(text, encoding="utf-8")
    return root


def test_an_stuck_old_leftover_does_not_break_the_next_install(tmp_path, monkeypatch):
    src = _tree(tmp_path / "src", "a.txt", "new")
    dst = _tree(tmp_path / "dst", "a.txt", "old")
    # Leftovers of earlier versions, and a folder that refuses to be deleted.
    _tree(tmp_path / "dst.old", "locked.txt", "x")
    _tree(tmp_path / "dst.new", "x.txt", "x")
    real_delete = install.shutil.rmtree

    def refuse(path, *args, **kwargs):
        if Path(path).name == "dst.old":
            if kwargs.get("ignore_errors"):
                return None
            raise PermissionError("in use")
        return real_delete(path, *args, **kwargs)

    monkeypatch.setattr(install.shutil, "rmtree", refuse)
    install._swap_tree(src, dst)
    assert (dst / "a.txt").read_text(encoding="utf-8") == "new"


def test_a_leftover_work_folder_only_warns(tmp_path, monkeypatch, capsys):
    src = _tree(tmp_path / "src", "a.txt", "new")
    dst = _tree(tmp_path / "dst", "a.txt", "old")
    real_delete = install.shutil.rmtree
    calls = []

    def stuck(path, *args, **kwargs):
        calls.append(path)
        # Deletion does nothing: the work folder survives the end of the swap.

    monkeypatch.setattr(install.shutil, "rmtree", stuck)
    install._swap_tree(src, dst)
    capsys.readouterr()
    assert (dst / "a.txt").read_text(encoding="utf-8") == "new"
    for leftover in tmp_path.glob(".dst-*"):
        real_delete(leftover)
    assert calls


def test_the_work_parent_folder_has_no_visible_skill_inside_skills(tmp_path):
    src = _tree(tmp_path / "src", "SKILL.md", "skill")
    skills = tmp_path / ".claude" / "skills"
    skills.mkdir(parents=True)
    dst = skills / "local-delegate"
    seen: list[list[str]] = []

    def finish(folder: Path) -> None:
        seen.append(sorted(p.name for p in skills.iterdir()))
        assert not folder.is_relative_to(skills)

    install._swap_tree(src, dst, work_parent=skills.parent, finish=finish)
    assert seen == [[]]
    assert sorted(p.name for p in skills.iterdir()) == ["local-delegate"]
    assert not list(skills.parent.glob(".local-delegate-*"))
