"""La entrada `local-delegate` de `claude_desktop_config.json` (SDD claude-plugin-and-mods, REQ-012).

Todo sobre ficheros temporales: la suite nunca toca el `claude_desktop_config.json` real.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

from local_delegate import checks, desktop_config, i18n

EXE = Path(r"C:\Users\someone\.local\bin\local-delegate.exe")
SENTINEL = "sentinel-port-value-0451"


def _write(path: Path, data: dict) -> None:
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")


def _read(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


@pytest.fixture
def cfg(tmp_path) -> Path:
    folder = tmp_path / "Claude"
    folder.mkdir()
    return folder / "claude_desktop_config.json"


def test_config_path_lives_under_the_base_dir(tmp_path):
    assert desktop_config.config_path(tmp_path) == tmp_path / "Claude" / desktop_config.FILE_NAME


def test_bridge_entry_is_the_absolute_exe_and_the_subcommand():
    assert desktop_config.bridge_entry(EXE) == {"command": str(EXE), "args": ["desktop-bridge"]}


def test_writes_only_our_key(cfg):
    original = {
        "globalShortcut": "Ctrl+Space",
        "mcpServers": {
            "other": {"command": "npx", "args": ["-y", "other-mcp"], "env": {"A": "1"}},
        },
        "preferences": {"x": [1, 2, 3]},
    }
    _write(cfg, original)

    result = desktop_config.write_entry(cfg, EXE)

    data = _read(cfg)
    assert result.changed is True
    assert data["mcpServers"]["local-delegate"] == desktop_config.bridge_entry(EXE)
    expected = json.loads(json.dumps(original))
    expected["mcpServers"]["local-delegate"] = desktop_config.bridge_entry(EXE)
    assert data == expected
    assert list(data) == list(original)  # el orden de las claves de fuera no cambia


def test_creates_the_file_when_missing_without_backup(tmp_path):
    path = tmp_path / "Claude" / desktop_config.FILE_NAME

    result = desktop_config.write_entry(path, EXE)

    assert _read(path) == {"mcpServers": {"local-delegate": desktop_config.bridge_entry(EXE)}}
    assert result.backup is None
    assert desktop_config.backups(path) == []


def test_same_entry_is_a_no_op(cfg):
    _write(cfg, {"mcpServers": {"local-delegate": desktop_config.bridge_entry(EXE)}})
    before = cfg.read_bytes()

    result = desktop_config.write_entry(cfg, EXE)

    assert result.changed is False
    assert result.backup is None
    assert cfg.read_bytes() == before
    assert desktop_config.backups(cfg) == []


def test_backup_once_rotated_in_config_folder(cfg):
    _write(cfg, {"mcpServers": {}})
    states = []
    for n in range(desktop_config.MAX_BACKUPS + 2):
        states.append(cfg.read_bytes())
        result = desktop_config.write_entry(cfg, Path(rf"C:\v{n}\local-delegate.exe"))
        # Una sola copia nueva por escritura, en la misma carpeta, con lo que había antes.
        assert result.backup is not None
        assert result.backup.parent == cfg.parent
        assert result.backup.read_bytes() == states[-1]

    copies = desktop_config.backups(cfg)
    assert len(copies) == desktop_config.MAX_BACKUPS
    assert all(copy.parent == cfg.parent for copy in copies)
    # Más reciente primero: las copias guardan los últimos estados, en orden.
    assert [copy.read_bytes() for copy in copies] == states[::-1][: desktop_config.MAX_BACKUPS]


def test_foreign_existing_key_needs_explicit_replace(cfg):
    foreign = {
        "command": "npx",
        "args": [
            "-y",
            "mcp-remote",
            "http://127.0.0.1:9393/mcp",
            "--header",
            f"Authorization: Bearer {SENTINEL}",
        ],
    }
    _write(cfg, {"mcpServers": {"local-delegate": foreign}})
    before = cfg.read_bytes()

    with pytest.raises(desktop_config.ForeignEntryError) as raised:
        desktop_config.write_entry(cfg, EXE)
    assert SENTINEL not in str(raised.value)
    assert cfg.read_bytes() == before
    assert desktop_config.backups(cfg) == []

    result = desktop_config.write_entry(cfg, EXE, replace_foreign=True)

    assert result.replaced_foreign is True
    assert _read(cfg)["mcpServers"]["local-delegate"] == desktop_config.bridge_entry(EXE)
    # La copia conserva la entrada anterior para poder recuperarla a mano.
    assert result.backup is not None and result.backup.read_bytes() == before


def test_an_older_bridge_entry_is_ours_and_is_rewritten_without_flag(cfg):
    old = desktop_config.bridge_entry(Path(r"D:\old\local-delegate.exe"))
    _write(cfg, {"mcpServers": {"local-delegate": old}})

    result = desktop_config.write_entry(cfg, EXE)

    assert result.replaced_foreign is False
    assert _read(cfg)["mcpServers"]["local-delegate"] == desktop_config.bridge_entry(EXE)


def test_owned_flag_lets_install_rewrite_its_own_entry(cfg):
    _write(cfg, {"mcpServers": {"local-delegate": {"command": "something", "args": []}}})

    result = desktop_config.write_entry(cfg, EXE, owned=True)

    assert result.replaced_foreign is False
    assert _read(cfg)["mcpServers"]["local-delegate"] == desktop_config.bridge_entry(EXE)


def test_invalid_json_is_never_overwritten(cfg):
    cfg.write_text("{ not json", encoding="utf-8")

    with pytest.raises(desktop_config.DesktopConfigError):
        desktop_config.write_entry(cfg, EXE)
    assert cfg.read_text(encoding="utf-8") == "{ not json"


def test_reads_a_file_with_bom(cfg):
    cfg.write_bytes(b"\xef\xbb\xbf" + json.dumps({"mcpServers": {}}).encode("utf-8"))

    desktop_config.write_entry(cfg, EXE)

    assert _read(cfg)["mcpServers"]["local-delegate"] == desktop_config.bridge_entry(EXE)


def test_remove_entry_keeps_the_rest(cfg):
    _write(
        cfg,
        {"mcpServers": {"local-delegate": desktop_config.bridge_entry(EXE), "other": {"a": 1}}},
    )

    result = desktop_config.remove_entry(cfg)

    assert result.changed is True
    assert _read(cfg) == {"mcpServers": {"other": {"a": 1}}}
    assert result.backup is not None
    assert desktop_config.remove_entry(cfg).changed is False


def test_detects_literal_token_without_printing(cfg, capsys):
    entry = {
        "command": "npx",
        "args": [
            "mcp-remote",
            "http://127.0.0.1:9393/mcp",
            "--header",
            f"Authorization: Bearer {SENTINEL}",
        ],
    }
    _write(cfg, {"mcpServers": {"local-delegate": entry}})

    report = desktop_config.check_entry(cfg, token=SENTINEL)

    assert report.present is True
    assert report.is_bridge is False
    assert report.literal_token is True
    assert report.unexpanded_variable is False
    assert SENTINEL not in repr(report)
    out = capsys.readouterr()
    assert SENTINEL not in out.out + out.err


def test_detects_literal_bearer_even_without_knowing_the_token(cfg):
    entry = {"command": "npx", "args": ["mcp-remote", "--header", "Authorization: Bearer abcdef"]}
    _write(cfg, {"mcpServers": {"local-delegate": entry}})

    assert desktop_config.check_entry(cfg, token="").literal_token is True


def test_detects_token_in_env_block(cfg):
    entry = {"command": "x", "args": [], "env": {"LOCAL_DELEGATE_WEB_TOKEN": SENTINEL}}
    _write(cfg, {"mcpServers": {"local-delegate": entry}})

    assert desktop_config.check_entry(cfg, token=None).literal_token is True


def test_detects_unexpanded_var(cfg):
    entry = {
        "command": "npx",
        "args": ["mcp-remote", "--header", "Authorization: Bearer ${LOCAL_DELEGATE_WEB_TOKEN}"],
    }
    _write(cfg, {"mcpServers": {"local-delegate": entry}})

    report = desktop_config.check_entry(cfg, token=SENTINEL)

    assert report.unexpanded_variable is True
    assert report.literal_token is False


def test_a_variable_defined_in_the_entry_env_is_not_unexpanded(cfg):
    """`mcp-remote`'s documented form: it substitutes `${AUTH_HEADER}` from the entry's env (#511)."""
    entry = {
        "command": "npx",
        "args": [
            "mcp-remote",
            "http://127.0.0.1:9393/mcp",
            "--header",
            "Authorization:${AUTH_HEADER}",
        ],
        "env": {"AUTH_HEADER": f"Bearer {SENTINEL}"},
    }
    _write(cfg, {"mcpServers": {"local-delegate": entry}})

    report = desktop_config.check_entry(cfg, token=None)

    assert report.unexpanded_variable is False
    assert report.literal_token is True


def test_a_variable_the_env_leaves_empty_or_unset_is_still_unexpanded(cfg):
    for env in ({}, {"AUTH_HEADER": ""}, {"AUTH_HEADER": "${OTHER}"}, {"OTHER": "x"}):
        entry = {
            "command": "npx",
            "args": ["mcp-remote", "--header", "Authorization:${AUTH_HEADER}"],
            "env": env,
        }
        _write(cfg, {"mcpServers": {"local-delegate": entry}})

        assert desktop_config.check_entry(cfg, token=None).unexpanded_variable is True, env


def test_the_bridge_entry_is_clean(cfg):
    desktop_config.write_entry(cfg, EXE)

    report = desktop_config.check_entry(cfg, token=SENTINEL)

    assert report == desktop_config.EntryReport(
        present=True, is_bridge=True, unexpanded_variable=False, literal_token=False
    )


def test_check_without_file_or_entry(cfg):
    assert desktop_config.check_entry(cfg, token=SENTINEL).present is False
    _write(cfg, {"mcpServers": {"other": {}}})
    assert desktop_config.check_entry(cfg, token=SENTINEL).present is False


# --- macOS (REQ-038): ruta, contenido y copias con `sys.platform` y HOME simulados ---

MAC_EXE = Path("/Users/someone/.local/bin/local-delegate")


def _mac_cfg(home: Path) -> Path:
    return desktop_config.config_path(platform="darwin", home=home)


def test_macos_path_is_under_the_user_app_data_folder(tmp_path):
    assert _mac_cfg(tmp_path) == (
        tmp_path / "Library" / "Application Support" / "Claude" / desktop_config.FILE_NAME
    )


def test_macos_path_uses_the_real_home_when_not_simulated(monkeypatch, tmp_path):
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: tmp_path))
    assert desktop_config.config_path(platform="darwin") == _mac_cfg(tmp_path)


def test_default_platform_is_sys_platform(monkeypatch, tmp_path):
    monkeypatch.setattr(desktop_config.sys, "platform", "darwin")
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: tmp_path))
    assert desktop_config.config_path() == _mac_cfg(tmp_path)


@pytest.mark.parametrize("platform", ["win32", "darwin"])
def test_doctor_offers_the_bridge_where_desktop_exists(platform, monkeypatch):
    """REQ-007. Control: comparing only with `win32` makes the `darwin` case fail."""
    monkeypatch.setattr(checks.sys, "platform", platform)
    assert checks.desktop_fix_hint() == checks.DESKTOP_INSTALL_HINT


def test_doctor_has_no_bridge_to_offer_on_linux(monkeypatch):
    monkeypatch.setattr(checks.sys, "platform", "linux")
    assert checks.desktop_fix_hint() == i18n.t("doctor.probe.desktop_auth.fix_no_bridge")


def test_windows_path_still_uses_appdata(monkeypatch, tmp_path):
    monkeypatch.setenv("APPDATA", str(tmp_path))
    path = desktop_config.config_path(platform="win32", home=tmp_path / "other")
    assert path == tmp_path / "Claude" / desktop_config.FILE_NAME


def test_base_dir_wins_over_the_platform(tmp_path):
    assert desktop_config.config_path(tmp_path, platform="darwin") == (
        tmp_path / "Claude" / desktop_config.FILE_NAME
    )


def test_macos_creates_the_folders_and_writes_the_bridge_without_token(tmp_path):
    path = _mac_cfg(tmp_path)
    result = desktop_config.write_entry(path, MAC_EXE)
    assert result.changed and result.backup is None
    entry = _read(path)["mcpServers"]["local-delegate"]
    assert entry == {"command": str(MAC_EXE), "args": ["desktop-bridge"]}
    text = path.read_text(encoding="utf-8")
    assert "Bearer" not in text and "${" not in text and "env" not in entry
    assert desktop_config.is_bridge_entry(entry)
    report = desktop_config.check_entry(path, SENTINEL)
    assert report.present and report.is_bridge
    assert not report.literal_token and not report.unexpanded_variable


def test_macos_keeps_the_rest_and_makes_one_backup_beside_the_file(tmp_path):
    path = _mac_cfg(tmp_path)
    path.parent.mkdir(parents=True)
    _write(path, {"theme": "dark", "mcpServers": {"other": {"command": "x"}}})
    result = desktop_config.write_entry(path, MAC_EXE)
    data = _read(path)
    assert data["theme"] == "dark" and data["mcpServers"]["other"] == {"command": "x"}
    assert result.backup == path.with_name(path.name + desktop_config.BACKUP_SUFFIX)
    assert result.backup.parent == path.parent
    assert desktop_config.backups(path) == [result.backup]


def test_macos_foreign_entry_needs_replace_and_is_saved_aside(tmp_path):
    path = _mac_cfg(tmp_path)
    path.parent.mkdir(parents=True)
    _write(path, {"mcpServers": {"local-delegate": {"command": "npx", "args": ["mcp-remote"]}}})
    with pytest.raises(desktop_config.ForeignEntryError):
        desktop_config.write_entry(path, MAC_EXE)
    result = desktop_config.write_entry(path, MAC_EXE, replace_foreign=True)
    assert result.replaced_foreign
    assert result.backup.name.endswith(desktop_config.FOREIGN_BACKUP_SUFFIX)
    assert _read(path)["mcpServers"]["local-delegate"]["command"] == str(MAC_EXE)


def test_macos_same_entry_is_a_no_op_and_remove_keeps_the_rest(tmp_path):
    path = _mac_cfg(tmp_path)
    desktop_config.write_entry(path, MAC_EXE)
    assert desktop_config.write_entry(path, MAC_EXE).changed is False
    data = _read(path)
    data["mcpServers"]["other"] = {"command": "x"}
    _write(path, data)
    desktop_config.remove_entry(path)
    assert _read(path)["mcpServers"] == {"other": {"command": "x"}}


# --- #827: the file and its copies may hold tokens ------------------------------------------------


def _mode(path: Path) -> int:
    return path.stat().st_mode & 0o777


posix_only = pytest.mark.skipif(sys.platform == "win32", reason="POSIX permission bits")
_FOREIGN = {"command": "npx", "args": ["x"], "env": {"AUTH_HEADER": f"Bearer {SENTINEL}"}}


@posix_only
@pytest.mark.parametrize("mode", [0o600, 0o644])
def test_the_file_keeps_its_mode_and_the_copies_are_private(cfg, mode):
    _write(cfg, {"mcpServers": {"local-delegate": _FOREIGN}})
    cfg.chmod(mode)

    desktop_config.write_entry(cfg, EXE, replace_foreign=True)

    assert _mode(cfg) == mode
    copies = desktop_config.backups(cfg)
    assert len(copies) == 2
    assert [_mode(copy) for copy in copies] == [0o600, 0o600]
    assert desktop_config.exposed_backups(cfg) == []


@posix_only
def test_a_new_file_is_private(tmp_path):
    path = tmp_path / "Claude" / desktop_config.FILE_NAME
    desktop_config.write_entry(path, EXE)
    assert _mode(path) == 0o600


@posix_only
def test_only_a_readable_copy_with_a_token_is_exposed(cfg):
    _write(cfg, {"mcpServers": {"local-delegate": _FOREIGN}})
    desktop_config.write_entry(cfg, EXE, replace_foreign=True)
    _first, second = desktop_config.backups(cfg)
    second.chmod(0o644)
    assert desktop_config.exposed_backups(cfg) == [second]
    _write(second, {"mcpServers": {}})
    assert desktop_config.exposed_backups(cfg) == []


def test_a_failed_write_leaves_no_temporary_behind(cfg, monkeypatch):
    _write(cfg, {"mcpServers": {}})
    before = cfg.read_bytes()
    monkeypatch.setattr(desktop_config.os, "replace", _raise_os_error)
    with pytest.raises(OSError):
        desktop_config.write_entry(cfg, EXE)
    assert cfg.read_bytes() == before
    assert [p.name for p in cfg.parent.iterdir()] == [cfg.name]


def _raise_os_error(*_args):
    raise OSError("no")
