"""The built panel in a browser: no data, failures, a lost daemon, no Chart.js, no loops (REQ-007)."""

from __future__ import annotations

import threading
from pathlib import Path

import pytest
from panel_ui import Panel, expect, inflight_call, panel, ready, row, stamp, text, write_log

from local_delegate import config, server

__all__ = ["panel"]


def test_without_any_data_every_section_says_so(panel: Panel):
    panel.answers["inflight"] |= {
        "inflight": [],
        "count": 0,
        "last_event": None,
        "last_event_ts": None,
    }
    panel.answers["hooks"] = {"enabled": False, "total": 0}
    page = panel.open()
    expect(page.locator("#figure-calls")).to_have_text("0")
    expect(page.locator("#saved-stayed")).to_have_text("–")
    # A log where nothing was ever written is not an empty range: both places say it, and there
    # is no whole history to offer.
    expect(page.locator("#activity")).to_contain_text(text("backend.none_yet"))
    expect(page.locator("#activity")).not_to_contain_text(text("activity.empty"))
    expect(page.locator("#show-all")).to_have_count(0)
    expect(page.locator("#charts")).to_have_attribute("data-state", "empty")
    expect(page.locator("#charts-note")).to_have_text(text("backend.none_yet"))
    expect(page.locator("#trend")).to_be_hidden()
    expect(page.locator("#last-event")).to_have_text(text("backend.none_yet"))
    for block in ("spend", "quota", "images", "clients", "projects", "hooks", "pager"):
        expect(page.locator(f"#{block}")).to_be_hidden()
    expect(page.locator("[data-notice]:visible")).to_have_count(0)


#: route -> (its path, the section whose notice has to say it)
FAILURES = {
    "stats": ("/api/stats", "#saving"),
    "events": ("/api/events", "#activity"),
    "hooks": ("/api/hooks", "#hooks"),
    "system": ("/api/system", "#system"),
    "inflight": ("/api/inflight", "#now"),
    "backend": ("/api/backend", "#now"),
    "status": ("/api/status", "#now"),
    "backend_stats": ("/api/backend/stats", "#performance"),
}


@pytest.mark.parametrize("name", list(FAILURES))
def test_a_failing_route_is_said_in_its_section_and_the_rest_goes_on(panel: Panel, name):
    path, section = FAILURES[name]
    write_log([row(5)])
    panel.failing[name] = 500
    page = panel.open(settled=False)
    notice = page.locator(f"{section} [data-notice]:visible")
    expect(notice).to_have_text(text("error.http", path=path, status=500))
    expect(page.locator("[data-notice]:visible")).to_have_count(1)
    # The neighbours are painted as usual.
    if name != "stats":
        expect(page.locator("#figure-calls")).to_have_text("1")
    if name != "events":
        expect(page.locator("#activity tbody tr")).to_have_count(1)
    if name not in ("backend", "inflight"):
        expect(page.locator("#models > li")).to_have_count(2)
    if name != "system":
        expect(page.locator("#system-body .meter")).to_have_count(3)


def test_with_the_stats_down_the_charts_do_not_stay_loading(panel: Panel):
    panel.failing["stats"] = 500
    page = panel.open(settled=False)
    expect(page.locator("#charts")).to_have_attribute("data-state", "failed")
    # Where the charts would be, the failure is said instead of an endless wait.
    expect(page.locator("#charts-note")).to_have_text(
        text("error.http", path="/api/stats", status=500)
    )
    expect(page.locator("#ranged [aria-busy]")).to_have_count(0)


@pytest.mark.parametrize(
    ("failure", "key"), [("abort", "error.unreachable"), (401, "token.missing")]
)
def test_no_answer_and_no_access_have_their_own_words(panel: Panel, failure, key):
    panel.failing["events"] = failure
    page = panel.open(settled=False)
    wanted = text(key, path="/api/events")
    expect(page.locator("#activity [data-notice]")).to_contain_text(wanted, ignore_case=True)


def test_a_lost_daemon_does_not_keep_saying_connected(panel: Panel):
    panel.failing |= {"backend": "abort", "inflight": "abort"}
    page = panel.open(settled=False)
    expect(page.locator("#now")).to_have_attribute("data-stale", "true")
    expect(page.locator("#backend-state")).not_to_contain_text(
        text("badge.connected"), ignore_case=True
    )
    expect(page.locator("#now")).to_contain_text("/api/inflight")


def test_a_backend_that_stays_down_is_said_and_comes_back(panel: Panel):
    up = panel.answers["backend"]
    panel.answers["backend"] = {
        "available": False,
        "cause": "dns",
        "label": "label-from-daemon",
        "detail": "detail-from-daemon",
    }
    page = panel.open()
    # Two failures in a row: the second poll is two seconds later.
    expect(page.locator("#now")).to_have_attribute("data-field", "slab", timeout=15000)
    expect(page.locator("#backend-state[data-tone=bad]")).to_have_count(1)
    expect(page.locator("#backend-detail")).to_have_text("detail-from-daemon")
    panel.forget()
    with page.expect_request("**/api/status?*", timeout=15000):
        panel.answers["backend"] = up
    expect(page.locator("#now")).to_have_attribute("data-field", "ground")
    expect(page.locator("#backend-state[data-tone=ok]")).to_have_count(1)
    expect(page.locator("#backend-detail")).to_be_hidden()


def test_a_backend_that_rejects_the_credential_is_not_a_backend_down(panel: Panel):
    panel.answers["backend"] = {
        "available": False,
        "cause": "credential",
        "label": "label-from-daemon",
        "detail": "detail-from-daemon",
    }
    page = panel.open()
    expect(page.locator("#backend-state[data-tone=warn]")).to_have_count(1, timeout=15000)
    expect(page.locator("#backend-detail")).to_have_text("detail-from-daemon")


def test_without_chart_js_the_panel_goes_on(panel: Panel):
    write_log([row(5), row(10)])
    page = panel.open(before=lambda p: p.route("**/vendor/chart.umd.min.js", lambda r: r.abort()))
    assert page.evaluate("typeof window.Chart") == "undefined"
    expect(page.locator("#charts")).to_have_attribute("data-state", "missing")
    expect(page.locator("#charts-note")).to_have_text(text("chart.unavailable"))
    expect(page.locator("#data-tools tbody tr")).to_have_count(1)
    expect(page.locator("#source-share")).to_have_text("100,0 %")
    expect(page.locator("#figure-calls")).to_have_text("2")
    expect(page.locator("#activity tbody tr")).to_have_count(2)
    page.locator("#theme").click()
    assert not [e for e in panel.errors if "Failed to load resource" not in e]


_VISIBILITY = """state => {
  Object.defineProperty(document, 'visibilityState', {configurable: true, get: () => state});
  document.dispatchEvent(new Event('visibilitychange'));
}"""
_FAST = ("/api/inflight", "/api/backend", "/api/system")


def test_a_hidden_page_stops_the_fast_poll_and_asks_on_return(panel: Panel):
    page = panel.open(before=lambda p: p.clock.install())
    expect(page.locator("#models > li")).to_have_count(2)
    with page.expect_response("**/api/inflight"):
        page.clock.run_for(2500)
    page.evaluate(_VISIBILITY, "hidden")
    panel.forget()
    with page.expect_response("**/api/stats?*"):
        page.clock.run_for(20_000)
    # A round that was already planned when the tab was hidden does not ask either.
    assert [panel.asked(path) for path in _FAST] == [[], [], []]
    panel.answers["inflight"] |= {"inflight": [inflight_call(model="came-back")], "count": 1}
    with page.expect_response("**/api/inflight"):
        page.evaluate(_VISIBILITY, "visible")
    expect(page.locator("#calls-running")).to_contain_text("came-back")


_ANIMATIONS = """() => document.getAnimations().map(a => ({
  loops: a.effect.getComputedTiming().iterations === Infinity,
  duration: a.effect.getComputedTiming().duration,
  piece: a.effect.target.matches('.sheets .active'),
}))"""


def _a_new_call_arrives(panel: Panel, page) -> None:
    calls = [inflight_call(), inflight_call(id="call-2", tool="local_extract", chunks=5, chunk=2)]
    panel.answers["inflight"] |= {"inflight": calls, "count": 2}
    expect(page.locator("#calls-running li")).to_have_count(2, timeout=15000)


def test_nothing_moves_in_a_loop(panel: Panel):
    """The only loop is the piece in work, and only while there is one (test_panel_ui_now)."""
    write_log([row(5)])
    page = panel.open()
    _a_new_call_arrives(panel, page)
    assert [a["piece"] for a in page.evaluate(_ANIMATIONS) if a["loops"]] == [True]
    looping = page.evaluate(
        "[...document.querySelectorAll('*:not(.sheets .active)')].filter("
        "e => getComputedStyle(e).animationIterationCount.includes('infinite')).length"
    )
    assert looping == 0


def test_the_age_of_the_last_delegation_grows_without_new_data(panel: Panel):
    panel.answers["inflight"]["last_event"]["ts"] = stamp(10)
    page = panel.open(before=lambda p: p.clock.install())
    last = page.locator("#last-event")
    expect(last).to_contain_text("extract")
    before = last.inner_text()
    page.clock.run_for(5000)
    ready(page)
    expect(last).not_to_have_text(before, use_inner_text=True)


def test_a_turn_wait_of_the_real_daemon_shows_as_a_local_wait(panel: Panel, tmp_path, monkeypatch):
    """End to end: one operation holds the turn, another waits for it, and `/api/inflight` (the
    real one) is what the panel paints."""
    today = Path(__file__).parent / "fixtures" / "topology" / "today.yaml"
    topology = tmp_path / "llamaswap.yaml"
    topology.write_bytes(today.read_bytes())
    monkeypatch.setenv("LLAMASWAP_CONFIG", str(topology))
    monkeypatch.setattr(config, "BASE_URL", "http://127.0.0.1:9292/v1")
    monkeypatch.setattr(server, "_chat_slots", threading.BoundedSemaphore(2))
    holding, release = threading.Event(), threading.Event()

    def post_chat(model, _payload):
        if model == "gemma4-26b-a4b":
            holding.set()
            release.wait(30)
        return server.ChatResult(text="ok", ok=True, finish_reason="stop")

    monkeypatch.setattr(server, "_post_chat", post_chat)

    def operation(model: str, tool: str) -> None:
        server._chat(model, "s", "u", 8, tool=tool, role="long")

    del panel.answers["inflight"]
    panel.answers["backend"] |= {
        "models": [{"id": "qwen36-35b-a3b"}],
        "running": [{"model": "qwen36-35b-a3b", "state": "ready"}],
    }
    threads = [
        threading.Thread(target=operation, args=("gemma4-26b-a4b", "op_x"), daemon=True),
        threading.Thread(target=operation, args=("qwen36-35b-a3b", "op_y"), daemon=True),
    ]
    try:
        threads[0].start()
        assert holding.wait(5), "the first operation did not reach the backend"
        threads[1].start()
        page = panel.open()
        model = page.locator("#models > li").filter(has_text="qwen36-35b-a3b")
        expect(model).to_contain_text(
            text("model.state.local_queue"), ignore_case=True, timeout=15000
        )
        waiting = page.locator("#now").get_by_title(text("model.turn", models="gemma4-26b-a4b"))
        expect(waiting.first).to_be_visible()
    finally:
        release.set()
        for thread in threads:
            thread.join(10)


def test_with_reduced_motion_nothing_moves_and_everything_is_there(panel: Panel):
    write_log([row(5)])
    page = panel.open(motion="reduce")
    assert page.evaluate("matchMedia('(prefers-reduced-motion: reduce)').matches")
    _a_new_call_arrives(panel, page)
    assert not [a for a in page.evaluate(_ANIMATIONS) if a["duration"] > 1]
    for selector in (
        "#now",
        "#saving",
        "#machine",
        "#breakdown",
        "#detail",
        "#calls-running li >> nth=1",
    ):
        expect(page.locator(selector)).to_be_visible()
    see_through = page.evaluate(
        "[...document.querySelectorAll('main *')].filter("
        "e => getComputedStyle(e).opacity === '0' && !e.closest('[hidden]')).length"
    )
    assert see_through == 0
    assert page.evaluate("Chart.defaults.animation") is False
