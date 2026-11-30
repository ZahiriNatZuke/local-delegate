"""S-5 (T88): `first_at` compara fechas y descarta lo que no lo es."""

from __future__ import annotations

from local_delegate import install_state


def test_garbage_does_not_win_over_a_real_date():
    state = {"first_at": "!!not-a-date", "pieces": {}}
    out = install_state.with_first_at(state, "2026-10-21T10:00:00Z")
    assert out["first_at"] == "2026-10-21T10:00:00Z"


def test_dates_are_compared_as_instants_not_as_text():
    # As text "2026-10-21T01:00:00+05:00" > "2026-10-20T23:00:00Z", but it is the earlier instant.
    state = {"first_at": "2026-10-20T23:00:00Z"}
    out = install_state.with_first_at(state, "2026-10-21T01:00:00+05:00")
    assert out["first_at"] == "2026-10-21T01:00:00+05:00"


def test_legacy_state_ignores_non_dates():
    state = {"updated_at": "2026-11-01T00:00:00Z", "pieces": {"p": {"at": "zzz"}}}
    assert install_state.with_first_at(state)["first_at"] == "2026-11-01T00:00:00Z"
