"""Issue #761: precios con vigencia por fecha (`prices.json` > `history`).

Las filas son literales, con las cifras reales del comentario con la causa del issue (tokens y
coste que cobró Claude Code). Usan la tabla real del paquete, porque lo que se prueba es su
`history`.
"""

from __future__ import annotations

import pytest

from local_delegate import pricing

MODEL = "claude-sonnet-5-5"

# (input, cache write, cache read, output, real cost): the five rows that fell outside the band.
OLD_ROWS = [
    (218_387, 1_221_463, 48_030_448, 213_357, 15.2301),
    (200_616, 895_274, 48_029_967, 139_009, 13.6355),
    (51_280, 229_673, 9_097_223, 47_249, 2.9687),
    (71_742, 934_638, 30_891_346, 107_041, 9.7288),
    (193_221, 1_467_142, 50_597_961, 250_362, 16.6775),
]


def _row(tokens: tuple, start: str | None, cost: float | None = None) -> dict:
    i, w, r, o, c = tokens
    row = {
        "model": MODEL,
        "inputTokens": i,
        "cacheCreationInputTokens": w,
        "cacheReadInputTokens": r,
        "outputTokens": o,
        "webSearchRequests": 0,
        "costUSD": c if cost is None else cost,
    }
    if start is not None:
        row["startTime"] = start
    return row


def _cost_at(tokens: tuple, read_price: float) -> float:
    i, w, r, o, _ = tokens
    return (i * 2 + w * 2.5 + r * read_price + o * 10) / 1e6


def _judge(row: dict) -> str | None:
    return pricing.check_rows([row], pricing.load_prices())[0]


@pytest.mark.parametrize("tokens", OLD_ROWS)
def test_old_session_rows_are_inside_with_their_date(tokens):
    assert _judge(_row(tokens, "2026-10-05T10:00:00.000Z")) == "inside"


@pytest.mark.parametrize("tokens", OLD_ROWS)
def test_the_same_row_in_a_recent_session_is_outside(tokens):
    # Control: the old cost does not pass for a session after the change.
    assert _judge(_row(tokens, "2026-11-01T10:00:00.000Z")) == "outside"


def test_a_recent_row_that_matches_the_current_price_stays_inside():
    tokens = OLD_ROWS[0]
    cost = _cost_at(tokens, 0.10)
    assert _judge(_row(tokens, "2026-11-01T10:00:00.000Z", cost)) == "inside"


def test_a_recent_row_with_a_cost_over_the_band_stays_outside():
    # Control that discriminates: the band did not widen for sessions after the change.
    tokens = OLD_ROWS[0]
    assert (
        _judge(_row(tokens, "2026-11-01T10:00:00.000Z", _cost_at(tokens, 0.10) * 1.2)) == "outside"
    )


def test_a_current_cost_does_not_pass_for_a_dated_old_session():
    tokens = OLD_ROWS[0]
    assert _judge(_row(tokens, "2026-10-05T10:00:00.000Z", _cost_at(tokens, 0.10))) == "outside"


@pytest.mark.parametrize("start", ["2026-10-09T00:00:00.000Z", "2026-10-11T23:59:59.000Z"])
def test_the_doubtful_window_accepts_both_prices(start):
    tokens = OLD_ROWS[0]
    assert _judge(_row(tokens, start, _cost_at(tokens, 0.10))) == "inside"
    assert _judge(_row(tokens, start, _cost_at(tokens, 0.20))) == "inside"
    assert _judge(_row(tokens, start, _cost_at(tokens, 0.20) * 2)) == "outside"
    assert _judge(_row(tokens, start, _cost_at(tokens, 0.10) * 0.5)) == "outside"


def test_the_window_ends_on_2026_10_12():
    tokens = OLD_ROWS[0]
    assert _judge(_row(tokens, "2026-10-12T00:00:00.000Z", _cost_at(tokens, 0.20))) == "outside"


def test_a_row_without_a_date_accepts_both_prices():
    tokens = OLD_ROWS[0]
    assert _judge(_row(tokens, None, _cost_at(tokens, 0.10))) == "inside"
    assert _judge(_row(tokens, None, _cost_at(tokens, 0.20))) == "inside"
    assert _judge(_row(tokens, "not a date", _cost_at(tokens, 0.20))) == "inside"


def test_a_model_without_history_keeps_a_single_price():
    table = pricing.load_prices()
    row = {**_row(OLD_ROWS[0], "2026-10-05T10:00:00.000Z"), "model": "claude-opus-5-5"}
    assert pricing.price_candidates(row, table) == [pricing.entry("claude-opus-5-5", table)]


def test_cost_state_rows_carry_the_session_start(tmp_path):
    from local_delegate import transcripts

    index = transcripts.Index()
    index.costs[("s1", "2026-10-05T10:00:00.000Z")] = (1, {MODEL: {"costUSD": 1.0}})
    rows = transcripts.cost_state(index)
    assert rows[0]["startTime"] == "2026-10-05T10:00:00.000Z"
