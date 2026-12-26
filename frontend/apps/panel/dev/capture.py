"""Screenshots of the panel, with its checks: console, overflow, untranslated keys and contrast (AA).

    python serve_mock.py 8770          # in another terminal
    python capture.py OUT_DIR          # every scenario, dialog and special state
    python capture.py OUT_DIR --only hooks-390,dialog-cost
    python capture.py OUT_DIR --real http://127.0.0.1:8771

It exits with 1 when a check fails. The browser is Playwright's own Chromium, with an empty profile.
"""

from __future__ import annotations

import argparse
import re
import sys
from collections.abc import Callable
from pathlib import Path

from playwright.sync_api import Page, sync_playwright

DESKTOP, TABLET, PHONE = (1440, 790), (1024, 768), (390, 844)
SCENARIOS = ("down", "empty", "paid", "hooks", "failing", "many", "remote", "first_run")
RANGES = {"many": "all", "empty": None, "first_run": None, "failing": None}
WAITS = {"many": 2000, "down": 2500}

LAYOUT = """() => ({
  overflow: document.documentElement.scrollWidth - innerWidth,
  keys: document.body.innerText.match(/panel\\.[a-z_.]+/g) || [],
  cut: [...document.querySelectorAll('.scroll-x')]
    .filter((e) => e.clientWidth > 1 && e.scrollWidth > e.clientWidth + 1).map((e) => e.parentElement.id),
})"""

#: Contrast of every visible text against the opaque background nearest to it.
CONTRAST = """() => {
  const c = document.createElement('canvas').getContext('2d', { willReadFrequently: true });
  c.canvas.width = c.canvas.height = 1;
  const paint = (colors) => {
    c.clearRect(0, 0, 1, 1);
    for (const color of colors) { c.fillStyle = color; c.fillRect(0, 0, 1, 1); }
    return [...c.getImageData(0, 0, 1, 1).data];
  };
  const linear = (v) => ((v /= 255) <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4);
  const light = ([r, g, b]) => 0.2126 * linear(r) + 0.7152 * linear(g) + 0.0722 * linear(b);
  const bad = new Set();
  const walker = document.createTreeWalker(document.querySelector('dialog[open]') || document.body, NodeFilter.SHOW_TEXT);
  while (walker.nextNode()) {
    const text = walker.currentNode.data.trim();
    const e = walker.currentNode.parentElement;
    if (!text || !e.checkVisibility() || e.closest('.sr-only, option, script, noscript, :disabled')) continue;
    const layers = [];
    for (let n = e; n; n = n.parentElement) {
      layers.unshift(getComputedStyle(n).backgroundColor);
      if (paint([layers[0]])[3] === 255) break;
    }
    const style = getComputedStyle(e);
    const [a, b] = [light(paint(layers)), light(paint([...layers, style.color]))];
    const ratio = (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05);
    const size = parseFloat(style.fontSize);
    const least = size >= 24 || (size >= 18.66 && Number(style.fontWeight) >= 700) ? 3 : 4.5;
    if (ratio < least) bad.add(`${text.slice(0, 30)} ${ratio.toFixed(2)}`);
  }
  return [...bad];
}"""


class Session:
    def __init__(self, page: Page, base: str, out: Path, only: tuple[str, ...]) -> None:
        self.page, self.base, self.out, self.only = page, base, out, only
        self.problems: list[str] = []
        self.taken = 0
        page.set_default_timeout(8000)
        page.on("pageerror", lambda error: self.problems.append(f"page error: {error}"))
        page.on("console", self._console)

    def _console(self, message) -> None:
        # A failed request is part of the scenarios that break something on purpose.
        if message.type in ("error", "warning") and "Failed to load resource" not in message.text:
            self.problems.append(f"console: {message.text}")

    def wants(self, *names: str) -> bool:
        return not self.only or any(n.startswith(o) for n in names for o in self.only)

    def open(self, scenario: str, size=DESKTOP, theme="light", preset: str | None = "30") -> None:
        self.page.set_viewport_size({"width": size[0], "height": size[1]})
        # Without motion no chart is caught halfway.
        self.page.emulate_media(color_scheme=theme, reduced_motion="reduce")
        self.page.goto(f"{self.base}/?scenario={scenario}")
        if preset:
            self.page.select_option("#range", preset)
        self.page.wait_for_timeout(WAITS.get(scenario, 800))

    def shot(self, name: str, full: bool = False) -> None:
        found = self.page.evaluate(LAYOUT)
        if found["overflow"] > 0 or found["keys"] or found["cut"]:
            self.problems.append(f"{name}: {found}")
        if low := self.page.evaluate(CONTRAST):
            self.problems.append(f"{name}: contrast {low}")
        self.page.screenshot(path=self.out / f"{name}.png", full_page=full, scale="css")
        self.taken += 1

    def dialog(self, name: str, theme: str, selector: str) -> None:
        self.page.locator(selector).first.click()
        self.page.wait_for_timeout(300)
        self.shot(f"dialog-{name}-1440-{theme}")
        self.page.keyboard.press("Escape")


def scenarios(s: Session, theme: str) -> None:
    for size in (DESKTOP, TABLET, PHONE):
        name = f"normal-{size[0]}-{theme}"
        if s.wants(name):
            s.open("normal", size, theme, None)
            s.shot(f"{name}-first")
            s.open("normal", size, theme)
            s.shot(name, full=True)
    for scenario in SCENARIOS:
        sizes = (DESKTOP, PHONE) if scenario in ("down", "paid", "hooks", "many") else (DESKTOP,)
        for size in sizes:
            name = f"{scenario}-{size[0]}-{theme}"
            if s.wants(name):
                s.open(scenario, size, theme, RANGES.get(scenario, "30"))
                s.shot(name, full=True)


def dialogs(s: Session, theme: str) -> None:
    if not s.wants("dialog-"):
        return
    s.open("many", DESKTOP, theme, "all")
    for name, selector in {
        "cost": "[data-testid=info-explain-cost]",
        "figures": "[data-testid=info-kpi]",
        "tests": "[data-testid=info-tests]",
        "help": "#help",
        "system": "[data-testid=info-system]",
        "event": ".activity .row-open",
        "event-failed": ".activity tr:has([data-kind=bad]):has-text('3×') .row-open",
    }.items():
        s.dialog(name, theme, selector)
    chunked = s.page.locator(".activity tbody tr", has_text=re.compile(r"\d×")).filter(
        has_not=s.page.locator("[data-kind=bad], [data-kind=slow]")
    )
    for _ in range(30):
        if chunked.count():
            chunked.first.locator(".row-open").click()
            s.page.wait_for_timeout(300)
            s.shot(f"dialog-event-chunks-1440-{theme}")
            break
        s.page.click("#pager-next")
    s.open("paid", DESKTOP, theme)
    s.dialog("spend", theme, "[data-testid=info-explain-spend]")
    s.open("hooks", DESKTOP, theme)
    s.dialog("hooks", theme, "[data-testid=info-hooks]")


def unreachable(s: Session, theme: str) -> None:
    """The daemon stops answering with the page open."""
    if not s.wants(name := f"unreachable-1440-{theme}"):
        return
    s.open("normal", DESKTOP, theme)
    s.page.route("**/api/**", lambda route: route.abort())
    s.page.wait_for_timeout(12_000)
    s.shot(name, full=True)
    s.page.unroute("**/api/**")


def specials(s: Session) -> None:
    page = s.page
    if s.wants("paid-390-light-first"):
        s.open("paid", PHONE, preset=None)
        s.shot("paid-390-light-first")
    if s.wants("many-charts"):
        s.open("many", preset="all")
        page.locator(".charts").screenshot(path=s.out / "many-charts-1440-light.png", scale="css")
        s.taken += 1
    if s.wants("focus"):
        s.open("normal", preset=None)
        for _ in range(5):
            page.keyboard.press("Tab")
        s.shot("focus-1440-light")
    if s.wants("normal-1440-light-en"):
        s.open("normal")
        page.select_option("#lang", "en")
        page.wait_for_timeout(700)
        s.shot("normal-1440-light-en", full=True)
        page.select_option("#lang", "es")
    if s.wants("no-chartjs"):
        page.route("**/vendor/chart*", lambda route: route.abort())
        s.open("normal")
        s.shot("no-chartjs-1440-light", full=True)
        page.unroute("**/vendor/chart*")
    if s.wants("nav-390", "activity-390", "machine-390"):
        s.open("normal", PHONE, preset=None)
        for index, name in ((1, "nav"), (2, "activity"), (3, "machine")):
            page.locator("nav a").nth(index).click()
            page.wait_for_timeout(600)
            s.shot(f"{name}-390-light")
    if s.wants("narrow"):
        s.open("hooks", (360, 740))
        s.shot("narrow-360-light", full=True)
    if s.wants("no-js"):
        context = page.context.browser.new_context(
            java_script_enabled=False, viewport={"width": 1440, "height": 790}
        )
        plain = context.new_page()
        plain.goto(f"{s.base}/?scenario=normal")
        plain.screenshot(path=s.out / "no-js-1440-light.png")
        context.close()
        s.taken += 1


def real(s: Session) -> None:
    """The same page on the log of this machine."""
    WAITS["real"] = 6000
    s.open("real", DESKTOP, "light")
    s.shot("real-1440-light-first")
    s.shot("real-1440-light", full=True)
    s.page.click("[data-testid=info-explain-cost]")
    s.page.wait_for_timeout(300)
    s.shot("real-dialog-cost")
    s.open("real", DESKTOP, "dark")
    s.shot("real-1440-dark-first")
    s.page.locator("nav a").nth(2).click()
    s.page.wait_for_timeout(500)
    s.shot("real-detail-1440-dark")
    s.open("real", TABLET, "dark")
    s.shot("real-1024-dark", full=True)
    s.open("real", PHONE, "light")
    s.shot("real-390-light", full=True)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("out", type=Path)
    parser.add_argument("--base", default="http://127.0.0.1:8770", help="the mock server")
    parser.add_argument("--real", metavar="URL", help="capture a real daemon instead")
    parser.add_argument("--only", default="", help="names to take, by their start, with commas")
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    only = tuple(name for name in args.only.split(",") if name)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_context(locale="es-UY").new_page()
        s = Session(page, (args.real or args.base).rstrip("/"), args.out, only)
        if args.real:
            real(s)
        else:
            steps: tuple[Callable[[Session, str], None], ...] = (scenarios, dialogs, unreachable)
            for theme in ("light", "dark"):
                for step in steps:
                    step(s, theme)
            specials(s)
        browser.close()
    print(f"{s.taken} captures in {args.out}")
    for problem in s.problems:
        print(f"PROBLEM {problem}")
    return 1 if s.problems else 0


if __name__ == "__main__":
    sys.exit(main())
