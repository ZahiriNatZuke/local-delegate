"""The built panel in a browser: the charts add up over the whole range (REQ-011)."""

from __future__ import annotations

from collections import Counter

from panel_ui import Panel, expect, grouped, panel, ready, row, stamp, text, write_log

__all__ = ["panel"]

TOTAL = 5300


def _rows() -> list[dict]:
    """More rows than `/api/events` gives back, over several days, tools, models and sources."""
    return [
        row(
            0,
            ts=stamp(n % 3 * 86_400 + n % 50),
            tool=("local_summarize", "local_extract", "local_classify")[n % 3 if n % 7 else 0],
            model=f"model-{n % 4}",
            source="path" if n % 5 else "inline",
        )
        for n in range(TOTAL)
    ]


def _cells(page, table: str, column: int) -> list[int]:
    texts = page.locator(f"{table} tbody tr td:nth-child({column})").all_text_contents()
    return [int(value.replace(".", "")) for value in texts]


_CHART = "id => Chart.getChart(document.getElementById(id)).data.datasets[0].data"


def test_every_chart_adds_up_to_the_totals_of_the_range(panel: Panel):
    rows = _rows()
    write_log(rows)
    page = panel.open()
    with page.expect_response("**/api/stats?*"), page.expect_response("**/api/events?*"):
        page.locator("#range").select_option("all")
    ready(page)
    data = page.request.get(panel.url + "api/stats", params=panel.asked("/api/stats")[-1]).json()
    assert data["total"]["calls"] == TOTAL
    net = data["tokens_context_net"]

    expect(page.locator("#figure-calls")).to_have_text(grouped(TOTAL))
    expect(page.locator("#saved-net")).to_have_text(grouped(net))
    expect(page.locator("#activity-head")).to_contain_text(grouped(TOTAL))
    # The drawings.
    assert sum(page.evaluate(_CHART, "chart-calls")) == TOTAL
    assert sum(page.evaluate(_CHART, "chart-net")) == net
    assert sum(page.evaluate(_CHART, "chart-tools")) == net
    assert sum(page.evaluate(_CHART, "chart-models")) == TOTAL
    assert page.evaluate(_CHART, "chart-trend")[-1] == net
    # And their tables for who does not see them.
    assert sum(_cells(page, "#data-days", 3)) == TOTAL
    assert sum(_cells(page, "#data-days", 2)) == net
    assert sum(_cells(page, "#data-tools", 2)) == net
    assert sum(_cells(page, "#data-models", 2)) == TOTAL
    # Where the input came from.
    sources = Counter(item["source"] for item in rows)
    for source, count in sources.items():
        legend = page.locator(f"#source-body li[data-source={source}]")
        expect(legend).to_contain_text(grouped(count))
        expect(legend).to_contain_text(text(f"label.source.{source}"))


def test_the_models_past_the_limit_go_together_and_still_add_up(panel: Panel):
    write_log([row(n, model=f"model-{n:02d}") for n in range(20)])
    page = panel.open()
    assert len(page.evaluate(_CHART, "chart-models")) == 12
    assert sum(page.evaluate(_CHART, "chart-models")) == 20
    assert sum(_cells(page, "#data-models", 2)) == 20


def test_the_charts_are_painted_again_with_the_theme(panel: Panel):
    write_log([row(5)])
    page = panel.open()
    colour = (
        "Chart.getChart(document.getElementById('chart-tools')).data.datasets[0].backgroundColor"
    )
    before = page.evaluate(colour)
    page.locator("#theme").click()
    expect(page.locator("html")).to_have_attribute("data-theme", "dark")
    assert page.evaluate(colour) != before


_INK = """() => [...document.querySelectorAll('#charts canvas, #trend canvas')].map((canvas) => {
  const { data } = canvas.getContext('2d').getImageData(0, 0, canvas.width, canvas.height);
  return data.some((value, i) => i % 4 === 3 && value > 0);
})"""


def test_the_charts_stay_after_a_hover_and_a_change_of_range(panel: Panel):
    """A bar under the mouse animates its colour; an error there left every later chart blank."""
    write_log(_rows()[:60])
    page = panel.open()
    for chart, preset in (("chart-tools", "7"), ("chart-net", "all"), ("chart-models", "7")):
        canvas = page.locator(f"#{chart}")
        canvas.scroll_into_view_if_needed()
        box = canvas.bounding_box()
        for step in range(1, 12):  # across the bars, so one of them is under the mouse
            page.mouse.move(box["x"] + box["width"] * step / 12, box["y"] + box["height"] * 0.4)
            page.wait_for_timeout(30)
        page.locator("#range").select_option(preset)
        ready(page)
        page.wait_for_timeout(400)  # past the animation
        assert all(page.evaluate(_INK)), f"blank after {chart} and {preset}"
    assert panel.errors == []


def test_the_charts_come_back_after_the_browser_empties_them(panel: Panel):
    """A reset of the graphics card gives the canvases back blank, and the data has not changed."""
    write_log(_rows()[:60])
    page = panel.open(motion="reduce")
    page.locator("#range").select_option("7")  # the running total needs more than one day
    page.wait_for_function(f"() => ({_INK})().every(Boolean)")
    assert len(page.evaluate(_INK)) == 5
    page.evaluate(
        """() => {
          for (const canvas of document.querySelectorAll('#charts canvas, #trend canvas')) {
            canvas.getContext('2d').clearRect(0, 0, canvas.width, canvas.height);
          }
        }"""
    )
    assert not any(page.evaluate(_INK))  # control: they are blank, as the browser leaves them
    page.evaluate(
        """() => {
          for (const canvas of document.querySelectorAll('#charts canvas, #trend canvas')) {
            canvas.dispatchEvent(new Event('contextrestored'));
          }
        }"""
    )
    page.wait_for_function(f"() => ({_INK})().every(Boolean)")
    assert panel.errors == []
