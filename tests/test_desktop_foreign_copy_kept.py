"""S-4 (T88): una segunda sustitución de la entrada ajena no pisa la primera copia."""

from __future__ import annotations

import json

from local_delegate import desktop_config


def _foreign(token: str) -> dict:
    return {"mcpServers": {"local-delegate": {"command": "mcp-remote", "args": [token]}}}


def test_second_foreign_replacement_keeps_the_first_copy(tmp_path):
    path = tmp_path / desktop_config.FILE_NAME
    exe = tmp_path / "bin" / "ld.exe"
    path.write_text(json.dumps(_foreign("TOKEN-ONE")), encoding="utf-8")
    first = desktop_config.write_entry(path, exe, replace_foreign=True).backup

    path.write_text(json.dumps(_foreign("TOKEN-TWO")), encoding="utf-8")
    second = desktop_config.write_entry(path, exe, replace_foreign=True).backup

    assert first != second
    assert "TOKEN-ONE" in first.read_text(encoding="utf-8")
    assert "TOKEN-TWO" in second.read_text(encoding="utf-8")
    assert {first, second} <= set(desktop_config.backups(path))
