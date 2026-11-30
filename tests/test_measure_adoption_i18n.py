"""The texts of `scripts/measure_adoption.py` come from the catalogue (T60, REQ-076).

The Spanish output must keep the wording the script printed before the change, and the English one
must not leak a Spanish text or a bare key.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import pytest

from local_delegate import config, i18n

ROOT = Path(__file__).parents[1]
SCRIPT = ROOT / "scripts" / "measure_adoption.py"
_KEY = re.compile(r'"(cli\.script\.measure_adoption\.[A-Za-z0-9_.]+)"')


def _run(monkeypatch, capsys, tmp_path, language: str) -> str:
    import importlib.util

    spec = importlib.util.spec_from_file_location("measure_adoption_i18n", SCRIPT)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    monkeypatch.setenv("LD_HOOK_TELEMETRY_LOG", str(tmp_path / "telemetry.jsonl"))
    monkeypatch.setattr(config, "LOG_DIR", tmp_path / "usage")
    monkeypatch.setattr(sys, "argv", ["measure_adoption.py"])
    with i18n.override(language):
        assert module.main() == 0
    return capsys.readouterr().out


def _write_sample(tmp_path: Path) -> None:
    (tmp_path / "telemetry.jsonl").write_text(
        json.dumps(
            {
                "ts": "2026-09-12T10:00:00Z",
                "category": "read",
                "suggested": True,
                "blocked": True,
                "id": "aaa",
                "session_id": "s1",
            }
        )
        + "\n",
        encoding="utf-8",
    )
    usage = tmp_path / "usage"
    usage.mkdir()
    (usage / "usage-202609.jsonl").write_text(
        json.dumps({"ts": "2026-09-12T10:00:05Z", "tool": "local_summarize", "block_id": "aaa"})
        + "\n",
        encoding="utf-8",
    )


def test_every_key_the_script_uses_is_in_both_languages():
    keys = set(_KEY.findall(SCRIPT.read_text(encoding="utf-8")))
    assert keys, "the script reads no key of its own"
    for language in ("es", "en"):
        missing = sorted(k for k in keys if k not in i18n.catalog(language))
        assert not missing, (language, missing)


@pytest.mark.parametrize("language", ["es", "en"])
def test_the_output_has_no_bare_key(monkeypatch, capsys, tmp_path, language):
    _write_sample(tmp_path)
    out = _run(monkeypatch, capsys, tmp_path, language)
    assert out.strip()
    assert "cli.script." not in out


def test_spanish_and_english_outputs_differ_and_spanish_reads_the_es_catalogue(
    monkeypatch, capsys, tmp_path
):
    _write_sample(tmp_path)
    spanish = _run(monkeypatch, capsys, tmp_path, "es")
    english = _run(monkeypatch, capsys, tmp_path, "en")
    assert spanish != english
    reads_es = i18n.t_lang("es", "cli.script.measure_adoption.reads", reads=1)
    reads_en = i18n.t_lang("en", "cli.script.measure_adoption.reads", reads=1)
    assert reads_es in spanish and reads_es not in english
    assert reads_en in english
