"""The built panel in a browser: each dialog opens, says its thing and gives the focus back."""

from __future__ import annotations

import html
import re

import pytest
from panel_ui import Panel, expect, panel, row, text, write_log

pytestmark = pytest.mark.xdist_group("dashboard_ui")

__all__ = ["panel"]


def _prose(key: str) -> str:
    """The first words of a rich text of the catalogue, without its markup."""
    plain = re.split(r"</(?:p|li|h\d|dt|dd)>", text(key))[0]
    return " ".join(html.unescape(re.sub(r"<[^>]+>", "", plain)).split())[:60]


def _every_block(data: dict) -> dict:
    """Every optional block on screen, so that every opener is there."""
    data["cost"] = {"figure": {"low_bound": 1.0, "estimate": 2.0}, "events": 1, "T": 10}
    data["backend_spend"] = {
        "events": 1,
        "total": 1.0,
        "by_model": [],
        "prices": {"models": {"priced-model": {"input": 1.5, "output": 2.5}}},
    }
    data["quota"] = {
        "five_hour": {"status": "calibrated", "points": 4, "a_pct": 3.4, "b_pct": 11.9}
    }
    data["images"] = {"n": 1, "bytes": 10, "chars_returned": 5}
    return data


#: name -> (where the opener is, its accessible name, dialog, title, what it has to say)
OPENERS = {
    "help": ("body > header", "help.aria", "#help-dialog", "help.title", ["~help.body_html"]),
    "figures": ("#saving", "kpi.info_aria", "#info-dialog", "info.kpi", ["kpi.saved.tip"]),
    "cost": ("#cost", "cost.info_aria", "#info-dialog", "info.cost", ["cost.line.not_money"]),
    "spend": (
        "#spend",
        "spend.info_aria",
        "#info-dialog",
        "info.cost",
        ["spend.line.what", "=priced-model"],
    ),
    "quota": ("#quota", "quota.info_aria", "#info-dialog", "info.cost", ["quota.title"]),
    "images": ("#images", "images.info_aria", "#info-dialog", "info.cost", ["images.title"]),
    "tests": ("#ranged", "tests.info_aria", "#info-dialog", "info.tests", ["tests.line.rule"]),
    "hooks": (
        "#hooks",
        "hooks.info_aria",
        "#info-dialog",
        "info.hooks",
        ["~dialog.hooks.body_html"],
    ),
    "system": (
        "#system",
        "system.info_aria",
        "#info-dialog",
        "info.system",
        ["~dialog.system.body_html"],
    ),
}


@pytest.mark.parametrize("name", list(OPENERS))
def test_a_dialog_opens_and_closes_and_the_focus_comes_back(panel: Panel, name):
    where, label, selector, title, says = OPENERS[name]
    write_log([row(5)])
    panel.patches["stats"] = _every_block
    page = panel.open()
    opener = page.locator(where).get_by_role("button", name=text(label), exact=True)
    dialog = page.locator(selector)
    expect(dialog).to_be_hidden()

    opener.focus()
    page.keyboard.press("Enter")
    expect(dialog).to_be_visible()
    expect(dialog.get_by_role("heading", level=2)).to_have_text(text(title))
    for item in says:
        wanted = _prose(item[1:]) if item[0] == "~" else item[1:] if item[0] == "=" else text(item)
        # Text between backticks is painted as code, without them.
        expect(dialog).to_contain_text(wanted.replace("`", ""))
    page.keyboard.press("Escape")
    expect(dialog).to_be_hidden()
    expect(opener).to_be_focused()

    opener.click()
    expect(dialog).to_be_visible()
    dialog.get_by_role("button", name=text("dialog.close")).click()
    expect(dialog).to_be_hidden()
    expect(opener).to_be_focused()

    opener.click()
    # A click on the backdrop, outside the box.
    page.mouse.click(3, 3)
    expect(dialog).to_be_hidden()


def test_the_explanation_of_a_block_opens_at_that_block(panel: Panel):
    panel.patches["stats"] = _every_block
    page = panel.open()
    page.locator("#images").get_by_role("button", name=text("images.info_aria")).click()
    heading = page.locator("#info-dialog").get_by_role("heading", name=text("images.title"))
    expect(heading.first).to_be_in_viewport()


def test_the_tests_explanation_counts_what_is_left_out(panel: Panel):
    def patch(data: dict) -> dict:
        data["excluded_tests"] = 3
        data["open_test_windows"] = [{"id": "win-77", "start": "2026-12-25T12:00:00+00:00"}]
        return data

    panel.patches["stats"] = patch
    page = panel.open()
    expect(page.locator("#tests-dot")).to_be_visible()
    page.locator(".filters").get_by_role("button", name=text("tests.info_aria")).click()
    dialog = page.locator("#info-dialog")
    expect(dialog).to_contain_text("3")
    expect(dialog).to_contain_text("win-77")


def test_the_explanation_says_machine_values_in_words(panel: Panel):
    discards = {"small_delta": 1, "overlapping": 2, "expired": 3, "reset": 4, "corrupt_line": 5}

    def patch(data: dict) -> dict:
        data["cost"] = {
            "figure": {"low_bound": 1.0, "estimate": 2.0},
            "bar": {"with_assumed_model": 2, "valued": 2},
            "fallback": {"name": "Claude Test", "thread": "subagent"},
            "density": {"families": {"new": 2, "previous": 1}},
        }
        data["quota"] = {
            "five_hour": {
                "status": "uncalibrated",
                "reason": "reason-from-daemon",
                "discards": discards,
            },
            "seven_day": {
                "status": "calibrated",
                "points": 3,
                "a_pct": 1.0,
                "b_pct": 2.0,
                "warning": "warning-from-daemon",
            },
            "has_aggregates": True,
        }
        return data

    panel.patches["stats"] = patch
    page = panel.open()
    page.locator("#quota").get_by_role("button", name=text("quota.info_aria")).click()
    dialog = page.locator("#info-dialog")
    for why, count in discards.items():
        expect(dialog).to_contain_text(f"{text(f'quota.discard.{why}')} {count}")
    expect(dialog).to_contain_text("reason-from-daemon")
    expect(dialog).to_contain_text("warning-from-daemon")
    for family, count in (("new", 2), ("previous", 1)):
        expect(dialog).to_contain_text(f"{text(f'cost.family.{family}')} {count}")
    expect(dialog).to_contain_text("Claude Test")
    expect(dialog).to_contain_text(text("cost.thread.subagent"))


def test_the_figures_explanation_counts_extra_calls_and_estimates(panel: Panel):
    def patch(data: dict) -> dict:
        data["total"]["calls"] = 3
        data |= {"backend_calls": 8, "fallback_events": 2, "estimated_events": 4}
        return data

    panel.patches["stats"] = patch
    page = panel.open()
    page.locator("#saving").get_by_role("button", name=text("kpi.info_aria")).click()
    dialog = page.locator("#info-dialog")
    expect(dialog).to_contain_text(text("kpi.calls.breakdown", n="5").strip(" ."))
    expect(dialog).to_contain_text(text("kpi.calls.breakdown_fb_more", n="2").strip(" ."))
    estimated = f"4 {text('unit.estimated.other')}"
    expect(dialog).to_contain_text(text("kpi.gen.estimated", what=estimated).strip(" ."))
