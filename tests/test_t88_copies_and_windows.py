"""S-3 (T88): `remove` borra una entrada mal formada y las copias fechadas llevan hora UTC."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta, timezone

from local_delegate import residency
from local_delegate import test_windows as tw


def test_remove_deletes_a_malformed_entry_by_id(tmp_path):
    good = tw.start(tmp_path, "ok", now=datetime(2026, 11, 30, 12, 0, tzinfo=UTC))
    path = tw.path_for(tmp_path)
    data = json.loads(path.read_text(encoding="utf-8"))
    data["windows"].append({"id": "w-bad", "start": "not-a-date", "end": None})
    path.write_text(json.dumps(data), encoding="utf-8")
    removed = tw.remove(tmp_path, "w-bad")
    assert removed.id == "w-bad"
    left = json.loads(path.read_text(encoding="utf-8"))["windows"]
    assert [e["id"] for e in left] == [good.id]


def test_dated_copy_name_uses_utc_whatever_the_local_zone(tmp_path, monkeypatch):
    fixed = datetime(2026, 10, 7, 12, 0, 0, tzinfo=UTC)

    class FrozenClock(datetime):
        @classmethod
        def now(cls, tz=None):
            # Un huso local de UTC-3: sin `tz`, la hora local es distinta de la UTC.
            return fixed.astimezone(tz if tz is not None else timezone(timedelta(hours=-3)))

    monkeypatch.setattr(residency, "datetime", FrozenClock)
    cfg = tmp_path / "config.yaml"
    cfg.write_bytes(b"a: 1\n")
    target = residency.dated_copy(cfg)
    assert target.name == "config.yaml.20261007-120000.bak"
