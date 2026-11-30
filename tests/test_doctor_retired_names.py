"""REQ-019: `doctor` busca los nombres retirados también en `settings.local.json` y `~/.claude.json`.

El registro real de nombres obsoletos está vacío; estos tests usan uno sintético (el mismo recurso
que `tests/test_checks.py`) para que la maquinaria quede probada.
"""

from __future__ import annotations

import json

from local_delegate import checks, config, deprecations

OLD = "LD_OLD_GONE_TEST_VAR"
NEW = "LD_GONE_FOR_TEST"


def _registry(monkeypatch, tmp_path):
    entries = (
        deprecations.DeprecatedName(
            "retired", OLD, NEW, "0.38.0", "0.40.0", retired_from="env_var"
        ),
    )
    monkeypatch.setattr(deprecations, "DEPRECATED_NAMES", entries)
    monkeypatch.setattr(config, "DEPRECATED_ENV_VALUES", {OLD: None})
    monkeypatch.setattr(config, "HOOK_TELEMETRY_LOG", None)
    (tmp_path / ".claude").mkdir(exist_ok=True)


def _probe(tmp_path):
    return checks._probe_deprecated_names(checks.Context(home=tmp_path))


def test_clean_files_give_ok(monkeypatch, tmp_path):
    _registry(monkeypatch, tmp_path)
    (tmp_path / ".claude" / "settings.local.json").write_text('{"env": {"X": "1"}}')
    (tmp_path / ".claude.json").write_text('{"mcpServers": {"local-delegate": {"env": {}}}}')
    assert _probe(tmp_path).status == checks.OK


def test_old_name_in_settings_local_env_warns_with_rename(monkeypatch, tmp_path):
    _registry(monkeypatch, tmp_path)
    (tmp_path / ".claude" / "settings.local.json").write_text(json.dumps({"env": {OLD: "1"}}))
    result = _probe(tmp_path)
    assert result.status == checks.WARN
    assert "settings.local.json" in result.detail and OLD in result.detail
    assert f"renombra {OLD} a {NEW}" in result.fix_hint


def test_old_name_in_the_mcp_env_of_claude_json_warns(monkeypatch, tmp_path):
    _registry(monkeypatch, tmp_path)
    data = {"mcpServers": {"local-delegate": {"env": {OLD: "1"}}}}
    (tmp_path / ".claude.json").write_text(json.dumps(data))
    result = _probe(tmp_path)
    assert result.status == checks.WARN
    assert "~/.claude.json" in result.detail and OLD in result.detail


def test_old_name_in_a_project_scoped_mcp_entry_warns(monkeypatch, tmp_path):
    _registry(monkeypatch, tmp_path)
    data = {"projects": {"/x": {"mcpServers": {"local-delegate": {"env": {OLD: "1"}}}}}}
    (tmp_path / ".claude.json").write_text(json.dumps(data))
    assert _probe(tmp_path).status == checks.WARN


def test_a_foreign_server_env_is_not_ours_to_judge(monkeypatch, tmp_path):
    _registry(monkeypatch, tmp_path)
    data = {"mcpServers": {"other-server": {"env": {OLD: "1"}}}}
    (tmp_path / ".claude.json").write_text(json.dumps(data))
    assert _probe(tmp_path).status == checks.OK


def test_unreadable_files_do_not_crash_the_probe(monkeypatch, tmp_path):
    _registry(monkeypatch, tmp_path)
    (tmp_path / ".claude" / "settings.local.json").write_text("{no json")
    (tmp_path / ".claude.json").write_text("[1, 2]")
    assert _probe(tmp_path).status == checks.OK
