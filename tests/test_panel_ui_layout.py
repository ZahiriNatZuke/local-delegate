"""The built panel in a browser: order, widths, contrast and focus (REQ-002, REQ-005, REQ-006)."""

from __future__ import annotations

import pytest
from panel_ui import DESKTOP, SMALL, Panel, expect, inflight_call, panel, row, text, write_log

__all__ = ["panel"]

_LONG = "gemma4-26b-a4b-long-custom-quantised-with-a-very-long-suffix:latest"


def _fill_every_block(panel: Panel) -> None:
    """Long names, huge figures and every block on screen: what stretches a layout."""
    write_log(
        [
            row(
                n,
                tool="local_describe_image" if n == 3 else "local_summarize",
                model=_LONG,
                chars_in=987_654_321,
                latency_ms=116_900,
                caller_project=f"project-{n % 3}",
            )
            for n in range(14)
        ]
    )
    calls = [
        inflight_call(
            id="a", model=_LONG, chunks=14, chunk=9, host="a-very-long-host-name", job="job-1"
        ),
        inflight_call(
            id="b", model=_LONG, state="queued", local_wait="turn", wait_s=4000, turn_in_use=[_LONG]
        ),
    ]
    panel.answers["inflight"] |= {"inflight": calls, "count": 2}

    def stats(data: dict) -> dict:
        data["tokens_context_net"] = 987_654_321_012
        data["cost"] = {
            "figure": {"low_bound": 123456.78, "estimate": 234567.89},
            "events": 1234567,
            "T": 987654321,
            "breakdown": [
                {
                    "name": _LONG,
                    "thread": "subagent",
                    "effort": "xhigh",
                    "cases": 123456,
                    "T": 987654321,
                    "low_bound": 123456.78,
                    "estimate": 234567.89,
                }
            ],
        }
        data["backend_spend"] = {
            "events": 1234567,
            "total": 123456.78,
            "unpriced": {"n": 1234567},
            "by_model": [
                {"model": _LONG, "calls": 1234567, "cost": 123456.78, "reported": 1, "estimated": 1}
            ],
        }
        data["quota"] = {
            "five_hour": {"status": "calibrated", "points": 4, "a_pct": 93.4, "b_pct": 99.9}
        }
        return data

    panel.patches["stats"] = stats


_OVERFLOW = """() => ({
  wide: document.documentElement.scrollWidth - document.documentElement.clientWidth,
  body: document.body.scrollWidth - document.documentElement.clientWidth,
})"""


@pytest.mark.parametrize("width", [1440, 1024, 390])
@pytest.mark.parametrize("locale", ["es-UY", "en-US"])
def test_no_horizontal_scroll(panel: Panel, width, locale):
    _fill_every_block(panel)
    page = panel.open(viewport={"width": width, "height": 800}, locale=locale)
    expect(page.locator("#cost")).to_be_visible()
    expect(page.locator("#images")).to_be_visible()
    expect(page.locator("#activity tbody tr")).to_have_count(10)
    overflow = page.evaluate(_OVERFLOW)
    assert overflow["wide"] <= 0 and overflow["body"] <= 0, overflow


#: Is the middle of the element on screen, without anything on top of it?
_IS_SHOWN = """e => {
  const box = e.getBoundingClientRect();
  if (!box.width || box.top < 0 || box.bottom > innerHeight) return false;
  const hit = document.elementFromPoint(box.left + Math.min(box.width, 40) / 2,
                                        box.top + box.height / 2);
  return !!hit && (e === hit || e.contains(hit) || hit.contains(e));
}"""


@pytest.mark.parametrize("viewport", [DESKTOP, SMALL], ids=["desktop", "small"])
def test_the_state_of_now_is_in_the_first_view(panel: Panel, viewport):
    write_log([row(5)])
    page = panel.open(viewport=viewport)
    expect(page.locator("#calls-running li")).to_have_count(1)
    expect(page.locator("#models > li")).to_have_count(2)
    assert page.evaluate("scrollY") == 0
    for selector in ("#backend-state", "#models > li >> nth=0", "#calls-running li >> nth=0"):
        assert page.locator(selector).evaluate(_IS_SHOWN), selector


_SECTIONS = ("now", "saving", "machine", "breakdown", "detail")


@pytest.mark.parametrize("viewport", [DESKTOP, SMALL], ids=["desktop", "small"])
def test_the_sections_follow_the_order_of_the_page(panel: Panel, viewport):
    write_log([row(5)])
    page = panel.open(viewport=viewport)
    ys = [page.locator(f"#{name}").bounding_box()["y"] for name in _SECTIONS]
    assert ys == sorted(ys) and len(set(ys)) == len(_SECTIONS)
    expect(page.get_by_role("heading", level=1)).to_have_count(1)
    for name in _SECTIONS[1:]:
        expect(page.locator(f"#{name} > h2")).to_have_text(text(f"section.{name}"))


@pytest.mark.parametrize("viewport", [DESKTOP, SMALL], ids=["desktop", "small"])
def test_the_price_equivalent_is_below_the_machine(panel: Panel, viewport):
    _fill_every_block(panel)
    page = panel.open(viewport=viewport)
    expect(page.locator("#cost")).to_be_visible()
    machine = page.locator("#machine").bounding_box()
    assert page.locator("#cost").bounding_box()["y"] >= machine["y"] + machine["height"]


def test_old_figures_are_dimmed_and_the_machine_is_not(panel: Panel):
    write_log([row(5)])
    page = panel.open()
    colour = "e => getComputedStyle(e).color"
    ink = page.locator("#machine").evaluate(colour)
    assert page.locator("#breakdown").evaluate(colour) == ink
    panel.failing |= {"backend": "abort", "inflight": "abort"}
    expect(page.locator("#ranged")).to_have_attribute("data-stale", "true", timeout=15000)
    expect(page.locator("#breakdown")).not_to_have_css("color", ink)
    soft = page.locator("#saving").evaluate(colour)
    assert page.locator("#breakdown").evaluate(colour) == soft
    assert page.locator("#machine").evaluate(colour) == ink


def test_a_new_range_keeps_the_machine_out_of_the_busy_figures(panel: Panel):
    write_log([row(5)])
    page = panel.open()
    # Read in the same task as the change, before any answer can arrive.
    busy = page.locator("#range").evaluate(
        """(select, names) => {
          select.value = '7';
          select.dispatchEvent(new Event('change', {bubbles: true}));
          return names.map(name => !!document.getElementById(name).closest('[aria-busy]'));
        }""",
        ["saving", "machine", "breakdown", "detail"],
    )
    assert busy == [True, False, True, True]


def test_an_empty_range_has_no_bare_breakdown(panel: Panel):
    write_log([row(40 * 24 * 3600, ts="2020-01-15T10:00:00-05:00")])
    page = panel.open()
    link = page.locator('nav a[href="#breakdown"]')
    expect(page.locator("#charts")).to_have_attribute("data-state", "empty")
    expect(page.locator("#breakdown")).to_be_hidden()
    expect(link).to_be_hidden()
    # The twin: with figures in the range both come back.
    page.locator("#range").select_option("all")
    expect(page.locator("#breakdown")).to_be_visible()
    expect(link).to_be_visible()


#: What the drop-down leaves between the end of its longest option and its right edge.
_ROOM = """select => {
  const style = getComputedStyle(select);
  const ink = document.createElement('canvas').getContext('2d');
  ink.font = `${style.fontWeight} ${style.fontSize} ${style.fontFamily}`;
  const widest = Math.max(...[...select.options].map(o => ink.measureText(o.text).width));
  const box = select.getBoundingClientRect().width;
  const room = box - parseFloat(style.paddingLeft) - widest;
  return {appearance: style.appearance, arrow: style.backgroundImage,
          room: Math.max(room, parseFloat(style.paddingRight)), overflow: style.textOverflow};
}"""


@pytest.mark.parametrize("viewport", [DESKTOP, SMALL], ids=["desktop", "small"])
def test_the_drop_downs_leave_room_for_their_own_arrow(panel: Panel, viewport):
    write_log([row(5, caller_project="a-project-with-a-very-long-name-" * 4)])
    page = panel.open(viewport=viewport)
    expect(page.locator("#project option")).to_have_count(2)
    for name in ("range", "project", "lang"):
        found = page.locator(f"#{name}").evaluate(_ROOM)
        assert found["appearance"] == "none", (name, found)
        assert found["arrow"].startswith("linear-gradient"), (name, found)
        assert found["room"] >= 12, (name, found)
        assert found["overflow"] == "ellipsis", (name, found)


#: Contrast of every text on screen against what is painted behind it (WCAG 2.x).
_READABLE = """() => {
  const canvas = document.createElement('canvas');
  canvas.width = canvas.height = 1;
  const ink = canvas.getContext('2d', {willReadFrequently: true});
  const rgba = color => {
    ink.clearRect(0, 0, 1, 1);
    ink.fillStyle = color;
    ink.fillRect(0, 0, 1, 1);
    const [r, g, b, a] = ink.getImageData(0, 0, 1, 1).data;
    return [r, g, b, a / 255];
  };
  const over = (top, under) =>
    [0, 1, 2].map(i => top[i] * top[3] + under[i] * (1 - top[3])).concat(1);
  const behind = element => {
    const layers = [];
    for (let e = element; e; e = e.parentElement) {
      const layer = rgba(getComputedStyle(e).backgroundColor);
      if (layer[3]) layers.push(layer);
      if (layer[3] === 1) break;
    }
    return layers.reverse().reduce((under, top) => over(top, under), [255, 255, 255, 1]);
  };
  const light = ([r, g, b]) => [r, g, b]
    .map(v => v / 255)
    .map(v => v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4)
    .reduce((sum, v, i) => sum + v * [0.2126, 0.7152, 0.0722][i], 0);
  const low = [];
  let seen = 0;
  for (const e of document.body.querySelectorAll('*')) {
    const words = [...e.childNodes].filter(n => n.nodeType === 3 && n.textContent.trim());
    if (!words.length || e.closest('.sr-only, noscript, [aria-hidden=true], :disabled, option'))
      continue;
    const box = e.getBoundingClientRect();
    if (!box.width || !box.height || !e.checkVisibility({visibilityProperty: true})) continue;
    const style = getComputedStyle(e);
    const background = behind(e);
    const [a, b] = [light(over(rgba(style.color), background)), light(background)];
    const ratio = (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05);
    const size = parseFloat(style.fontSize);
    const large = size >= 24 || (size >= 18.66 && Number(style.fontWeight) >= 700);
    seen++;
    if (ratio < (large ? 3 : 4.5))
      low.push(`${words[0].textContent.trim()} (${e.tagName}.${e.className}) ${ratio.toFixed(2)}`);
  }
  return {seen, low};
}"""


@pytest.mark.parametrize("theme", ["light", "dark"])
def test_every_text_is_readable_at_level_aa(panel: Panel, theme):
    _fill_every_block(panel)
    page = panel.open(theme=theme)
    expect(page.locator("#activity tbody tr")).to_have_count(10)
    result = page.evaluate(_READABLE)
    assert result["seen"] > 80, result["seen"]
    assert not result["low"], result["low"]


@pytest.mark.parametrize("theme", ["light", "dark"])
def test_the_focus_is_always_visible(panel: Panel, theme):
    write_log([row(5)])
    page = panel.open(theme=theme)
    expect(page.locator("#hooks")).to_be_visible()
    seen = set()
    for _ in range(25):
        page.keyboard.press("Tab")
        name, visible = page.evaluate(
            """() => {
              const e = document.activeElement, s = getComputedStyle(e);
              return [e.id || e.tagName + ':' + (e.textContent || e.getAttribute('aria-label')),
                      (s.outlineStyle !== 'none' && parseFloat(s.outlineWidth) > 0)
                      || s.boxShadow !== 'none'];
            }"""
        )
        if name.startswith("BODY"):
            # Past the last control the focus leaves the document.
            continue
        assert visible, name
        seen.add(name)
    assert {"range", "project", "tests", "reload", "lang", "theme", "help"} <= seen


#: Figures and rows whose parts must neither spill out of their box nor land on each other.
_OUT_OF_BOX = """() => {
  const out = [];
  let seen = 0;
  const parts = '#saved-net, [id^=figure-], .stat-value, .stat .unit, #calls-running li *, '
    + '#calls-queued li *, #last-event > *';
  for (const e of document.querySelectorAll(parts)) {
    const box = e.getBoundingClientRect();
    if (!box.width || !e.checkVisibility()) continue;
    seen++;
    const owner = e.closest('li, .stat, .saved, .ledger > div, #last-event, section');
    const limit = owner.getBoundingClientRect();
    if (box.right > limit.right + 1 || box.left < limit.left - 1)
      out.push('outside: ' + e.textContent.trim().slice(0, 40));
  }
  for (const row of document.querySelectorAll('#calls-running li, #calls-queued li')) {
    const boxes = [...row.querySelectorAll('*')]
      .filter(e => !e.children.length && e.textContent.trim())
      .map(e => [e.textContent.trim().slice(0, 30), e.getBoundingClientRect()])
      .filter(([, b]) => b.width);
    boxes.forEach(([name, a], i) => boxes.slice(i + 1).forEach(([other, b]) => {
      const x = Math.min(a.right, b.right) - Math.max(a.left, b.left);
      const y = Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top);
      if (x > 1 && y > 1) out.push(`overlap: ${name} / ${other}`);
    }));
  }
  return {seen, out};
}"""


@pytest.mark.parametrize("width", [1440, 1366, 1024, 390])
def test_huge_figures_and_long_names_stay_in_their_box(panel: Panel, width):
    _fill_every_block(panel)
    page = panel.open(viewport={"width": width, "height": 800})
    expect(page.locator("#cost")).to_be_visible()
    expect(page.locator("#calls-queued li")).to_have_count(1)
    result = page.evaluate(_OUT_OF_BOX)
    assert result["seen"] > 10 and not result["out"], result


@pytest.mark.parametrize(
    ("language", "locale"), [("es", "es-UY"), ("en", "en-US")], ids=["es", "en"]
)
@pytest.mark.parametrize("viewport", [SMALL, DESKTOP], ids=["small", "desktop"])
def test_the_navigation_reaches_every_section_in_order(panel: Panel, viewport, language, locale):
    write_log([row(n) for n in range(1, 11)])
    page = panel.open(viewport=viewport, locale=locale)
    nav = page.get_by_role("navigation", name=text("section.nav", language))
    links = nav.get_by_role("link")
    expect(links).to_have_text([text(f"section.{name}", language) for name in _SECTIONS])
    if viewport == SMALL:
        # Its own row, big enough for a finger, and the work in progress still in the first view.
        for index in range(5):
            box = links.nth(index).bounding_box()
            assert box["width"] >= 44 and box["height"] >= 44, box
            assert links.nth(index).evaluate("e => e.scrollWidth <= e.clientWidth")
        assert len({links.nth(i).bounding_box()["y"] for i in range(5)}) == 1
        assert page.locator("#calls-running li >> nth=0").evaluate(_IS_SHOWN)
    for section in reversed(_SECTIONS):
        link = nav.get_by_role("link", name=text(f"section.{section}", language), exact=True)
        expect(link).to_have_attribute("href", f"#{section}")
        link.click()
        expect(page.locator(f"#{section}")).to_be_in_viewport()
        if viewport == SMALL:
            # The row follows the reader down the page.
            expect(link).to_be_in_viewport()


def test_the_stuck_navigation_keeps_its_whole_links_on_screen(panel: Panel):
    write_log([row(n) for n in range(1, 11)])
    page = panel.open(viewport=SMALL)
    nav = page.get_by_role("navigation", name=text("section.nav"))
    nav.get_by_role("link", name=text("section.machine"), exact=True).click()
    expect(page.locator("#machine")).to_be_in_viewport()
    for index in range(5):
        expect(nav.get_by_role("link").nth(index)).to_be_in_viewport(ratio=1, timeout=2000)
