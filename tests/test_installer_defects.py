"""Installer and client defects of the 2026-11 catch-up (REQ-015): one test per defect.

Everything runs against a fake HOME (`tmp_path`) with `use_cli=False` (or with the client binary
replaced): no real client runs and nothing outside `tmp_path` is touched.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from local_delegate import agents, desktop_config, install, update


def _opts(home: Path, **kw) -> install.Options:
    base = dict(  # noqa: C408 - readable kwargs
        home=home,
        components={"hooks"},
        targets={"claude"},
        python_exe="python3",
        use_cli=False,
        claude_delivery="settings",
    )
    base.update(kw)
    return install.Options(**base)


def _apply(actions) -> tuple[int, str]:
    lines: list[str] = []
    failures = install.apply(
        actions, dry_run=False, out=lambda *a: lines.append(" ".join(map(str, a)))
    )
    return failures, "\n".join(lines)


# --- update keeps the --python of the install ------------------------------------------------
@pytest.mark.parametrize("python", ["python3", "C:\\Program Files\\Python312\\python.exe"])
def test_installed_python_is_read_from_the_hooks(tmp_path, python):
    home = tmp_path / "home"
    failures, _ = _apply(install.plan_install(_opts(home, python_exe=python)))
    assert failures == 0
    got = install.installed_python(home)
    assert got is not None
    assert got.replace("\\", "/") == python.replace("\\", "/")


def test_installed_python_is_none_without_hooks(tmp_path):
    assert install.installed_python(tmp_path) is None


def test_update_repairs_with_the_installed_python(tmp_path):
    home = tmp_path / "home"
    _apply(install.plan_install(_opts(home, python_exe="/opt/py/bin/python3.12")))
    opts = update.Options(home=home, data_dir=tmp_path / "data")

    built = update.repair_install_options(opts, components=(), targets=())
    assert built.python_exe == "/opt/py/bin/python3.12"
    assert update.install_options(opts).python_exe == "/opt/py/bin/python3.12"


def test_update_falls_back_to_the_default_python_without_hooks(tmp_path):
    opts = update.Options(home=tmp_path, data_dir=tmp_path / "data")
    built = update.repair_install_options(opts, components=(), targets=())
    assert built.python_exe == install.default_python()


# --- a literal token never goes through a command line ---------------------------------------
def test_literal_token_is_detected_but_a_reference_is_not():
    assert install.has_literal_token({"headers": {"Authorization": "Bearer abc123"}})
    assert not install.has_literal_token({"headers": {"Authorization": "Bearer ${TOKEN}"}})
    assert not install.has_literal_token({"headers": {"Authorization": "Bearer {env:TOKEN}"}})
    assert not install.has_literal_token({"type": "stdio"})


def test_claude_mcp_with_literal_token_skips_the_cli(tmp_path, monkeypatch):
    calls: list = []
    monkeypatch.setattr(install.shutil, "which", lambda name: "/bin/" + name)
    monkeypatch.setattr(install.subprocess, "run", lambda *a, **k: calls.append(a))
    opts = _opts(tmp_path, use_cli=True)
    entry = {
        "type": "http",
        "url": "http://127.0.0.1:1/mcp",
        "headers": {"Authorization": "Bearer SECRET-LITERAL"},
    }

    install._register_claude_mcp(opts, entry)

    assert calls == []
    written = json.loads((tmp_path / ".claude.json").read_text(encoding="utf-8"))
    assert written["mcpServers"][install.SERVER_NAME] == entry


def test_claude_mcp_with_a_reference_still_uses_the_cli(tmp_path, monkeypatch):
    """Control: the literal-token rule is what skips the CLI, not a blanket change."""
    calls: list = []

    class Done:
        returncode = 0

    monkeypatch.setattr(install.shutil, "which", lambda name: "/bin/" + name)
    monkeypatch.setattr(install.subprocess, "run", lambda *a, **k: calls.append(a) or Done())
    entry = {"type": "http", "url": "u", "headers": {"Authorization": "Bearer ${TOKEN}"}}

    install._register_claude_mcp(_opts(tmp_path, use_cli=True), entry)

    assert len(calls) == 2  # remove + add-json


def test_opencode_mcp_with_literal_token_skips_the_cli(tmp_path, monkeypatch):
    calls: list = []
    monkeypatch.setattr(install.shutil, "which", lambda name: "/bin/" + name)
    monkeypatch.setattr(install.subprocess, "run", lambda *a, **k: calls.append(a))
    opts = _opts(tmp_path, use_cli=True, targets={"opencode"})
    entry = {
        "type": "remote",
        "url": "http://127.0.0.1:1/mcp",
        "headers": {"Authorization": "Bearer SECRET-LITERAL"},
    }

    install._register_opencode_mcp(opts, entry)

    assert calls == []


# --- the hooks copy is atomic and the registration depends on it -----------------------------
def test_swap_tree_failure_leaves_the_old_folder_untouched(tmp_path):
    src = tmp_path / "src"
    src.mkdir()
    (src / "new.py").write_text("new", encoding="utf-8")
    dst = tmp_path / "dst"
    dst.mkdir()
    (dst / "old.py").write_text("old", encoding="utf-8")

    def boom(_folder):
        raise OSError("disk full")

    with pytest.raises(OSError, match="disk full"):
        install._swap_tree(src, dst, finish=boom)

    assert (dst / "old.py").read_text(encoding="utf-8") == "old"
    assert not (tmp_path / "dst.new").exists()


def test_swap_tree_replaces_the_folder_and_leaves_no_leftovers(tmp_path):
    src = tmp_path / "src"
    src.mkdir()
    (src / "new.py").write_text("new", encoding="utf-8")
    dst = tmp_path / "dst"
    dst.mkdir()
    (dst / "old.py").write_text("old", encoding="utf-8")

    install._swap_tree(src, dst)

    assert sorted(p.name for p in dst.iterdir()) == ["new.py"]
    assert sorted(p.name for p in tmp_path.iterdir()) == ["dst", "src"]


def test_registration_does_not_run_when_the_hooks_copy_failed(tmp_path, monkeypatch):
    home = tmp_path / "home"

    def broken(*_a, **_k):
        raise OSError("no space left")

    monkeypatch.setattr(install, "_swap_tree", broken)
    failures, text = _apply(install.plan_install(_opts(home)))

    assert failures >= 2  # the copy and the registration that needed it
    assert "no space left" in text
    assert not (home / ".claude" / "settings.json").exists()


# --- install --agents survives an agent that is not UTF-8 -------------------------------------
def test_agents_scan_skips_a_file_that_is_not_utf8(tmp_path):
    folder = tmp_path / "agents"
    folder.mkdir()
    (folder / "latin.md").write_bytes("---\nname: x\n---\nacción\n".encode("cp1252"))
    skill = install.resources_dir() / "skills" / install.SKILL_NAME / "SKILL.md"

    assert agents.pending(folder, skill, "es") == []


# --- the Desktop entry never points into an ephemeral environment ----------------------------
def _desktop_opts(tmp_path, **kw):
    return _opts(
        tmp_path / "home",
        components=set(),
        targets=set(),
        platform="win32",
        desktop_dir=tmp_path / "desktop",
        data_dir=tmp_path / "data",
        **kw,
    )


def test_desktop_entry_is_not_written_from_an_ephemeral_environment(tmp_path, monkeypatch):
    from local_delegate import claude_plugin

    monkeypatch.setattr(
        claude_plugin, "resolve_ld_bin", lambda *a, **k: claude_plugin.LdBin(None, "uvx_cache")
    )
    action = install._desktop_action(_desktop_opts(tmp_path))

    text = action.run()

    assert "uvx_cache" in text
    assert not (tmp_path / "desktop").exists()


def test_desktop_entry_with_an_explicit_executable_is_written(tmp_path):
    exe = tmp_path / "bin" / "local-delegate.exe"
    action = install._desktop_action(_desktop_opts(tmp_path, desktop_executable=exe))

    action.run()

    written = json.loads(desktop_config.config_path(tmp_path / "desktop").read_text("utf-8"))
    assert written["mcpServers"]["local-delegate"]["command"] == str(exe)


# --- the copy that holds the old token has a fixed name ---------------------------------------
def test_foreign_entry_copy_keeps_a_fixed_name_after_more_writes(tmp_path):
    path = tmp_path / desktop_config.FILE_NAME
    foreign = {"mcpServers": {"local-delegate": {"command": "mcp-remote", "args": ["TOKEN-OLD"]}}}
    path.write_text(json.dumps(foreign), encoding="utf-8")

    result = desktop_config.write_entry(path, tmp_path / "bin" / "ld.exe", replace_foreign=True)
    assert result.replaced_foreign
    assert result.backup == path.with_name(path.name + desktop_config.FOREIGN_BACKUP_SUFFIX)

    # Later writes rotate the ordinary copies; the one with the old token does not move.
    for n in range(4):
        desktop_config.write_entry(path, tmp_path / f"bin{n}" / "ld.exe", owned=True)

    assert "TOKEN-OLD" in result.backup.read_text(encoding="utf-8")


# --- OpenCode: a JSON with a huge number reads as unreadable JSON, not AttributeError ---------
def test_opencode_config_with_a_huge_number_gives_a_reason(tmp_path):
    text = '{"n": ' + "9" * 5000 + "}"

    reason = install._reason_not_to_write(text)

    assert reason is not None

    path = tmp_path / "opencode.json"
    path.write_text(text, encoding="utf-8")
    data, why = install.read_opencode_config(path)
    assert data is None
    assert why and "opencode.json" in why
