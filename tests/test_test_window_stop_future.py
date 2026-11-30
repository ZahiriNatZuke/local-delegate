"""S-2 (T88): `test-window stop --at` rechaza un instante posterior a ahora."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from local_delegate import test_windows as tw

T0 = datetime(2026, 11, 30, 12, 0, 0, tzinfo=UTC)


def test_stop_at_in_the_future_is_rejected_and_leaves_the_window_open(tmp_path):
    w = tw.start(tmp_path, "x", now=T0)
    with pytest.raises(tw.TestWindowError):
        tw.stop(
            tmp_path, w.id, now=T0 + timedelta(minutes=5), at=(T0 + timedelta(hours=2)).isoformat()
        )
    closed = tw.stop(
        tmp_path, w.id, now=T0 + timedelta(minutes=5), at=(T0 + timedelta(minutes=2)).isoformat()
    )
    assert closed.end == T0 + timedelta(minutes=2)
