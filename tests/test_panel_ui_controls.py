"""The built panel in a browser: every control and what it remembers (REQ-004)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from panel_ui import ZONE, Panel, expect, panel, ready, row, text, write_log

from local_delegate import i18n

pytestmark = pytest.mark.xdist_group("dashboard_ui")

__all__ = ["panel"]

#: Two project hashes, as the hook writes them.
FIRST, SECOND = "a" * 16, "b" * 16
BY_RANGE = ("/api/stats", "/api/events", "/api/hooks")


def _midnight(days_back: int = 0) -> datetime:
    today = datetime.now(ZONE).replace(hour=0, minute=0, second=0, microsecond=0)
    return today - timedelta(days=days_back)


def _instant(value: str) -> datetime:
    return datetime.fromisoformat(value)


def _choose(panel: Panel, page, select: str, value: str) -> list[dict]:
    """Picks a value and gives back the query of the three ranged requests it caused."""
    panel.forget()
    with (
        page.expect_response("**/api/stats?*"),
        page.expect_response("**/api/events?*"),
        page.expect_response("**/api/hooks?*"),
    ):
        page.locator(select).select_option(value)
    ready(page)
    return [panel.asked(path)[-1] for path in BY_RANGE]


def _expected(preset: str) -> tuple[datetime, datetime | None]:
    """Start and, when it is not «now», end of each preset, in the browser's local time."""
    if preset == "today":
        return _midnight(), None
    if preset == "7":
        return _midnight(6), None
    if preset == "30":
        return _midnight(29), None
    if preset == "all":
        return datetime(2000, 1, 1, tzinfo=UTC), None
    this_month = _midnight().replace(day=1)
    return (this_month - timedelta(days=1)).replace(day=1), this_month


def test_the_range_offers_its_six_options_and_starts_on_today(panel: Panel):
    page = panel.open()
    options = page.locator("#range option")
    expect(options).to_have_text(
        [text(f"range.{key}") for key in ("today", "7", "30", "prev_month", "all", "custom")]
    )
    expect(page.locator("#range")).to_have_value("today")
    queries = [panel.asked(path)[-1] for path in BY_RANGE]
    assert {_instant(q["from"]) for q in queries} == {_midnight()}


@pytest.mark.parametrize("preset", ["7", "30", "prev-month", "all", "today"])
def test_each_preset_asks_the_three_routes_for_the_same_local_range(panel: Panel, preset):
    page = panel.open()
    if preset == "today":
        _choose(panel, page, "#range", "7")
    queries = _choose(panel, page, "#range", preset)
    start, end = _expected(preset)
    assert len({q["from"] for q in queries}) == 1
    assert _instant(queries[0]["from"]) == start
    if end:
        assert _instant(queries[0]["to"]) == end
    else:
        assert abs(_instant(queries[0]["to"]) - datetime.now(UTC)) < timedelta(minutes=2)
    assert queries[0]["tz_offset_min"] == "-180"


def test_the_custom_range_shows_two_dates_and_asks_for_the_whole_last_day(panel: Panel):
    page = panel.open()
    expect(page.locator("#range-custom")).to_be_hidden()
    panel.forget()
    page.locator("#range").select_option("custom")
    expect(page.locator("#range-from")).to_be_visible()
    expect(page.locator("#range-to")).to_be_visible()
    # Nothing is asked until there is a date.
    assert not panel.asked("/api/stats")
    with page.expect_response("**/api/stats?*"):
        page.locator("#range-from").fill("2026-03-02")
    with page.expect_response("**/api/stats?*"):
        page.locator("#range-to").fill("2026-03-05")
    ready(page)
    query = panel.asked("/api/stats")[-1]
    assert _instant(query["from"]) == datetime(2026, 3, 2, tzinfo=ZONE)
    assert _instant(query["to"]) == datetime(2026, 3, 5, 23, 59, 59, 999000, tzinfo=ZONE)
    page.locator("#range").select_option("today")
    expect(page.locator("#range-custom")).to_be_hidden()


def test_the_tests_switch_is_sent_and_remembered(panel: Panel):
    page = panel.open()
    switch = page.locator("#tests")
    expect(switch).to_have_attribute("aria-pressed", "false")
    assert all("include_tests" not in q for path in BY_RANGE for q in panel.asked(path))
    panel.forget()
    with page.expect_response("**/api/stats?*"):
        switch.click()
    ready(page)
    expect(switch).to_have_attribute("aria-pressed", "true")
    assert {panel.asked(path)[-1].get("include_tests") for path in BY_RANGE} == {"1"}
    assert page.evaluate("localStorage.getItem('ld-tests')") == "1"
    panel.forget()
    page.reload()
    ready(page)
    expect(page.locator("#tests")).to_have_attribute("aria-pressed", "true")
    assert panel.asked("/api/stats")[0]["include_tests"] == "1"
    page.locator("#tests").click()
    assert page.evaluate("localStorage.getItem('ld-tests')") == "0"


def test_the_project_filters_the_whole_range_and_is_not_remembered(panel: Panel):
    write_log([row(5, caller_project=FIRST), row(10, caller_project=SECOND, tool="local_extract")])
    page = panel.open()
    rows = page.locator("#activity tbody tr")
    expect(rows).to_have_count(2)
    values = page.locator("#project option").evaluate_all("o => o.map(x => x.value)")
    assert sorted(values) == ["", FIRST, SECOND]
    queries = _choose(panel, page, "#project", SECOND)
    assert [q["project"] for q in queries] == [SECOND] * 3
    expect(rows).to_have_count(1)
    expect(rows).to_contain_text("extract")
    expect(page.locator("#figure-calls")).to_have_text("1")
    # The chosen one is still an option and its row of the breakdown is marked.
    expect(page.locator("#project")).to_have_value(SECOND)
    expect(page.locator("#projects tbody tr.selected")).to_have_count(1)
    panel.forget()
    page.reload()
    ready(page)
    expect(page.locator("#project")).to_have_value("")
    assert "project" not in panel.asked("/api/stats")[0]


def _with_clock(page) -> None:
    page.clock.install()


def test_auto_asks_for_the_range_again_and_stops_when_switched_off(panel: Panel):
    page = panel.open(before=_with_clock)
    expect(page.locator("#auto")).to_have_attribute("aria-pressed", "true")
    with page.expect_response("**/api/stats?*"):
        page.clock.run_for(16_000)
    ready(page)
    page.locator("#auto").click()
    expect(page.locator("#auto")).to_have_attribute("aria-pressed", "false")
    panel.forget()
    for _ in range(3):
        with page.expect_response("**/api/inflight"):
            page.clock.run_for(20_000)
    assert [panel.asked(path) for path in BY_RANGE] == [[], [], []]


def test_reload_asks_for_everything_again_even_with_auto_off(panel: Panel):
    page = panel.open()
    page.locator("#auto").click()
    panel.forget()
    wanted = [
        "stats",
        "events",
        "hooks",
        "inflight",
        "backend",
        "system",
        "status",
        "backend/stats",
    ]
    with page.expect_response("**/api/backend/stats?*"), page.expect_response("**/api/stats?*"):
        page.locator("#reload").click()
    ready(page)
    page.wait_for_load_state("networkidle")
    for name in wanted:
        assert panel.asked(f"/api/{name}"), name


@pytest.mark.parametrize(
    ("locale", "language"), [("es-UY", "es"), ("es-AR", "es"), ("en-US", "en"), ("fr-FR", "en")]
)
def test_the_first_paint_follows_the_browser_language(panel: Panel, locale, language):
    page = panel.open(locale=locale)
    expect(page.locator("html")).to_have_attribute("lang", language)
    expect(page.locator("#lang")).to_have_value(language)
    expect(page.locator("#saving-title")).to_have_text(text("section.saving", language))
    assert panel.asked("/api/status")[-1]["lang"] == language


def test_the_language_changes_without_reload_and_is_remembered(panel: Panel):
    write_log([row(5)])
    page = panel.open()
    page.locator("#range").select_option("7")
    page.locator("#tests").click()
    ready(page)
    page.evaluate("window.__same = true")
    panel.forget()
    with page.expect_response("**/api/stats?*"), page.expect_response("**/api/status?*"):
        page.locator("#lang").select_option("en")
    ready(page)
    assert page.evaluate("window.__same") is True
    expect(page.locator("#saving-title")).to_have_text(text("section.saving", "en"))
    expect(page.locator("#activity tbody tr")).to_contain_text(text("label.origin.local", "en"))
    expect(page.locator("#range")).to_have_value("7")
    expect(page.locator("#tests")).to_have_attribute("aria-pressed", "true")
    assert panel.asked("/api/stats")[-1]["lang"] == "en"
    assert panel.asked("/api/status")[-1]["lang"] == "en"
    assert page.title() == text("page.title", "en")
    assert page.evaluate("localStorage.getItem('ld-lang')") == "en"
    page.reload()
    ready(page)
    expect(page.locator("#lang")).to_have_value("en")
    expect(page.locator("#saving-title")).to_have_text(text("section.saving", "en"))


def test_two_visitors_get_their_own_language_from_one_daemon(panel: Panel):
    spanish = panel.open(locale="es-UY")
    english = panel.open(locale="en-US")
    expect(spanish.locator("#detail-title")).to_have_text(text("section.detail", "es"))
    expect(english.locator("#detail-title")).to_have_text(text("section.detail", "en"))


def test_no_spanish_text_is_left_on_the_english_page(panel: Panel):
    write_log([row(5), row(10, ok=False)])
    page = panel.open(locale="en-US")
    expect(page.locator("#hooks")).to_be_visible()
    shown = page.locator("body").inner_text().lower()
    spanish, english = i18n.catalog("es"), i18n.catalog("en")
    everything_english = " ".join(english.values()).lower()
    leftovers = [
        value
        for key, value in spanish.items()
        if key.startswith("panel.")
        and len(value) >= 8
        and "{" not in value
        and value.lower() not in everything_english
        and value.lower() in shown
    ]
    assert not leftovers
    # Control: the same search finds the Spanish page full of them.
    other = panel.open(locale="es-UY").locator("body").inner_text().lower()
    assert spanish["panel.section.saving"].lower() in other


_THEME = "document.documentElement.dataset.theme"


@pytest.mark.parametrize("system", ["light", "dark"])
def test_without_a_choice_the_theme_follows_the_system(panel: Panel, system):
    page = panel.open(theme=system)
    other = "dark" if system == "light" else "light"
    expect(page.locator("html")).to_have_attribute("data-theme", system)
    assert page.evaluate("getComputedStyle(document.documentElement).colorScheme") == system
    page.emulate_media(color_scheme=other)
    expect(page.locator("html")).to_have_attribute("data-theme", other)
    assert page.evaluate("localStorage.getItem('ld-theme')") is None


@pytest.mark.parametrize(("system", "chosen"), [("light", "dark"), ("dark", "light")])
def test_the_theme_button_wins_over_the_system_and_is_remembered(panel: Panel, system, chosen):
    page = panel.open(theme=system)
    background = "getComputedStyle(document.body).backgroundColor"
    before = page.evaluate(background)
    page.locator("#theme").click()
    expect(page.locator("html")).to_have_attribute("data-theme", chosen)
    assert page.evaluate("localStorage.getItem('ld-theme')") == chosen
    assert page.evaluate(background) != before
    assert page.evaluate("getComputedStyle(document.documentElement).colorScheme") == chosen
    page.reload()
    ready(page)
    assert page.evaluate(_THEME) == chosen
    page.emulate_media(color_scheme=chosen)
    page.emulate_media(color_scheme=system)
    expect(page.locator("html")).to_have_attribute("data-theme", chosen)


_BLOCKED_STORAGE = """
Object.defineProperty(window, 'localStorage', {
  get() { throw new DOMException('blocked', 'SecurityError'); }
});
"""


def test_with_storage_blocked_every_choice_works_for_the_visit(panel: Panel):
    page = panel.open(init_script=_BLOCKED_STORAGE)
    page.locator("#lang").select_option("en")
    expect(page.locator("#saving-title")).to_have_text(text("section.saving", "en"))
    page.locator("#theme").click()
    expect(page.locator("html")).to_have_attribute("data-theme", "dark")
    page.locator("#tests").click()
    expect(page.locator("#tests")).to_have_attribute("aria-pressed", "true")
    assert not panel.errors
