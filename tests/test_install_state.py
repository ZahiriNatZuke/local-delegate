"""install_state: what `install` wrote, so `doctor`/`update`/`uninstall` read it instead of guessing.

REQ-007 (SDD claude-plugin-and-mods, F1-delivery-core). The file follows the same write rule as
`language.json`: with a simulated HOME it is only written when `LOCAL_DELEGATE_LOG_DIR` chose the
data directory.
"""

from __future__ import annotations

import json

from local_delegate import install_state


def test_roundtrip(tmp_path):
    home = tmp_path / "home"
    home.mkdir()
    state = install_state.new_state("plugin", "0.40.0")
    state = install_state.with_piece(
        state, "plugin", now="2026-10-21T10:00:00Z", id="local-delegate@local-delegate"
    )
    state = install_state.with_piece(state, "marketplace", now="2026-10-21T10:00:00Z")

    written = install_state.save(home, state)

    assert written is not None and written.name == install_state.STATE_FILE
    loaded = install_state.load(home)
    assert loaded == state
    assert install_state.delivery(loaded) == "plugin"
    assert install_state.piece(loaded, "plugin") == {
        "at": "2026-10-21T10:00:00Z",
        "id": "local-delegate@local-delegate",
    }
    assert install_state.piece(loaded, "desktop_entry") is None
    # Removing a piece leaves the others.
    trimmed = install_state.without_piece(loaded, "plugin")
    assert install_state.piece(trimmed, "plugin") is None
    assert install_state.piece(trimmed, "marketplace") is not None


def test_missing_state_means_unknown_not_empty(tmp_path):
    home = tmp_path / "home"
    home.mkdir()

    # No file: "I don't know", never an empty state that would read as "install wrote nothing".
    assert install_state.load(home) is None
    assert install_state.delivery(None) is None
    assert install_state.piece(None, "plugin") is None

    # A corrupt file is also "I don't know".
    path = install_state.path(home)
    path.write_text("{not json", encoding="utf-8")
    assert install_state.load(home) is None
    path.write_text(json.dumps(["a", "list"]), encoding="utf-8")
    assert install_state.load(home) is None


def test_state_follows_language_dir_rule(tmp_path, monkeypatch):
    home = tmp_path / "home"
    home.mkdir()
    state = install_state.new_state("settings", "0.40.0")

    # Simulated HOME without LOCAL_DELEGATE_LOG_DIR: nothing is written, like language.json.
    monkeypatch.delenv("LOCAL_DELEGATE_LOG_DIR", raising=False)
    assert install_state.path(home) is None
    assert install_state.save(home, state) is None
    assert install_state.load(home) is None
    assert not list(tmp_path.rglob(install_state.STATE_FILE))

    # With the variable, it goes to the data directory (config.LOG_DIR), not into the HOME.
    monkeypatch.setenv("LOCAL_DELEGATE_LOG_DIR", str(tmp_path))
    written = install_state.save(home, state)
    assert written == tmp_path / install_state.STATE_FILE
    assert install_state.load(home) == state

    # An explicit data_dir wins, as in install.data_dir_for.
    other = tmp_path / "other"
    assert install_state.save(home, state, data_dir=other) == other / install_state.STATE_FILE


def test_explicit_delivery_is_optional_and_keeps_schema():
    """A state written before the mark reads as "not chosen"; setting it keeps `schema` at 1."""
    old = install_state.new_state("settings", "0.39.0")
    assert install_state.EXPLICIT_FIELD not in old
    assert install_state.delivery_explicit(old) is False
    assert install_state.delivery_explicit(None) is False

    marked = install_state.with_delivery_explicit(old, True)
    assert install_state.delivery_explicit(marked) is True
    assert marked["schema"] == install_state.SCHEMA_VERSION == 1
    assert install_state.EXPLICIT_FIELD not in old  # a copy, not in place

    removed = install_state.with_delivery_explicit(marked, False)
    assert removed == old


def test_first_at_survives_every_reinstall(tmp_path):
    """REQ-020: `at` and `updated_at` say when `install` last ran; `first_at` keeps the first."""
    home = tmp_path / "home"
    home.mkdir()
    first = install_state.new_state("plugin", "0.40.0", now="2026-10-21T10:00:00Z")
    install_state.save(home, install_state.with_piece(first, "plugin", now="2026-10-21T10:00:00Z"))

    # A later install builds its state from scratch and rewrites every piece with a new `at`.
    later = install_state.new_state("plugin", "0.57.0", now="2026-11-29T09:00:00Z")
    later = install_state.with_piece(later, "plugin", now="2026-11-29T09:00:00Z")
    install_state.save(home, later)

    loaded = install_state.load(home)
    assert loaded["first_at"] == "2026-10-21T10:00:00Z"
    assert loaded["updated_at"] == "2026-11-29T09:00:00Z"
    assert install_state.piece(loaded, "plugin")["at"] == "2026-11-29T09:00:00Z"


def test_first_at_of_a_state_written_before_the_field(tmp_path):
    """No `first_at` on disk: the oldest instant the state records is the best guess."""
    home = tmp_path / "home"
    home.mkdir()
    old = {
        "schema": 1,
        "claude_delivery": "plugin",
        "version": "0.40.0",
        "updated_at": "2026-11-01T00:00:00Z",
        "pieces": {"plugin": {"at": "2026-10-21T10:00:00Z"}},
    }
    install_state.save(home, old)
    assert install_state.load(home)["first_at"] == "2026-10-21T10:00:00Z"


def test_adoption_script_uses_first_at(tmp_path, monkeypatch, capsys):
    """REQ-020: without `--install`, `measure_plugin_adoption` takes `first_at`, not `at`."""
    import importlib.util
    from pathlib import Path

    root = Path(__file__).resolve().parent.parent
    spec = importlib.util.spec_from_file_location(
        "measure_plugin_adoption_first_at", root / "scripts" / "measure_plugin_adoption.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setattr(module.Path, "home", classmethod(lambda cls: home))
    log_dir = tmp_path / "logs"
    state = install_state.new_state("plugin", "0.57.0", now="2026-10-21T10:00:00Z")
    state = install_state.with_piece(state, "plugin", now="2026-11-29T09:00:00Z")
    install_state.save(home, state, log_dir)

    assert module.stored_install_instant(log_dir) == "2026-10-21T10:00:00Z"
    assert module.stored_install_instant(tmp_path / "empty") is None
