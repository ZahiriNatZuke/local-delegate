"""`local_boilerplate` asks whether it may write its target twice: before paying the inference and
again right before the file is opened, because what a path leads to can change in between."""

# ruff: noqa: F811 (the fixtures of `test_policy_gate`)
from __future__ import annotations

import os

import pytest
from test_policy_gate import install_extensions, team  # noqa: F401 (fixtures)

from local_delegate import i18n, server


def _write(path) -> str:
    return server._write_target(path, "x = 1", event={}, overwrite=True)


def test_the_target_is_asked_again_right_before_it_is_written(team, tmp_path):
    kept = tmp_path / "policy.toml"  # the state of the extension `policy` in the data folder
    kept.write_text('role = "client"\n', encoding="utf-8")
    with pytest.raises(server.InputError) as error:
        _write(kept)
    assert str(error.value) == i18n.t("extensions.state.target", target=str(kept))
    assert kept.read_text(encoding="utf-8") == 'role = "client"\n'
    # Control: another file of that folder is written.
    assert "notes.py" in _write(tmp_path / "notes.py")


def test_a_link_put_in_place_during_the_inference_is_not_followed(team, tmp_path, monkeypatch):
    kept = tmp_path / "policy.toml"  # the state of the extension `policy` in the data folder
    kept.write_text('role = "client"\n', encoding="utf-8")
    target = tmp_path / "work" / "a.toml"
    target.parent.mkdir()
    checked = server._validate_target(str(target), True)  # nothing there yet: allowed
    try:
        os.symlink(kept, target)
    except OSError:
        pytest.skip("this account cannot create symbolic links")
    with pytest.raises(server.InputError):
        _write(checked)
    assert kept.read_text(encoding="utf-8") == 'role = "client"\n'
