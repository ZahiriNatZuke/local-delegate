"""The built panel in a browser: the saving of the range and its optional blocks (REQ-003)."""

from __future__ import annotations

import re

import pytest
from panel_ui import Panel, expect, grouped, panel, row, text, write_log

pytestmark = pytest.mark.xdist_group("dashboard_ui")

__all__ = ["panel"]


def _figures(**changes: object):
    """A patch of `/api/stats` with fixed, distinct figures."""

    def patch(data: dict) -> dict:
        data |= {
            "tokens_context_net": 1234567,
            "tokens_context_saved": 2000000,
            "tokens_returned": 500000,
            "backend_calls": 9,
            "tokens_generated_local": 45678,
            "tokens_local_input": 87654,
        }
        data["total"] |= {"calls": 8, "errors": 2}
        data["series"]["latency_avg_ms"] = 116900
        data |= changes
        return data

    return patch


def test_the_figures_of_the_range(panel: Panel):
    write_log([row(5)])
    panel.patches["stats"] = _figures()
    page = panel.open()
    expect(page.locator("#saved-net")).to_have_text("1.234.567")
    saving = page.locator("#saving")
    expect(saving).to_contain_text(grouped(2000000))
    expect(saving).to_contain_text(grouped(500000))
    expect(page.locator("#saved-stayed")).to_have_text("75,0 %")
    expect(page.locator("#saved-back")).to_have_text("25,0 %")
    expect(page.locator("#figure-calls")).to_have_text("8")
    expect(page.locator("#hint-calls")).to_contain_text("9")
    expect(page.locator("#figure-generated")).to_have_text("45.678")
    expect(page.locator("#figure-cost")).to_have_text("87.654")
    expect(page.locator("#figure-latency")).to_have_text("1 min 57 s")
    expect(page.locator("#figure-latency")).to_have_attribute("title", "116,9 s")
    expect(page.locator("#figure-errors")).to_have_text("25,0 %")
    expect(page.locator("#hint-errors")).to_contain_text("2")


def test_the_figures_of_real_rows_add_up(panel: Panel):
    write_log([row(5), row(10, ok=False, latency_ms=800), row(15), row(20)])
    page = panel.open()
    data = page.request.get(panel.url + "api/stats", params=panel.asked("/api/stats")[-1]).json()
    assert data["total"]["calls"] == 4
    expect(page.locator("#figure-calls")).to_have_text("4")
    expect(page.locator("#saved-net")).to_have_text(grouped(data["tokens_context_net"]))
    expect(page.locator("#figure-errors")).to_have_text("25,0 %")


_COST = {
    "figure": {"low_bound": 1.25, "estimate": 3.5},
    "events": 2,
    "T": 98765,
    "breakdown": [
        {
            "name": "Claude Test One",
            "thread": "main",
            "effort": "high",
            "cases": 2,
            "T": 500,
            "low_bound": 1.25,
            "estimate": 3.5,
        },
        {
            "name": "Claude Test Two",
            "thread": "subagent",
            "effort": "low",
            "cases": 1,
            "T": -5,
            "low_bound": 0,
            "estimate": 0,
        },
    ],
}
_SPEND = {
    "events": 7,
    "total": 0.0123,
    "reported": 0.01,
    "estimated": 0.0023,
    "unpriced": {"n": 3},
    "n_reported": 4,
    "by_model": [
        {"model": "paid-model", "calls": 7, "cost": 0.0123, "reported": 4, "estimated": 3}
    ],
    "prices": {"models": {"paid-model": {"input": 1.5, "output": 2.5}}},
}
_QUOTA = {
    "five_hour": {"status": "calibrated", "points": 4, "a_pct": 3.4, "b_pct": 11.9},
    "seven_day": {"status": "uncalibrated", "points": 1},
    "has_aggregates": True,
}


def _blocks(**blocks: object):
    def patch(data: dict) -> dict:
        data |= {"cost": None, "backend_spend": None, "quota": None, "images": None} | blocks
        return data

    return patch


@pytest.mark.parametrize("block", ["cost", "spend", "quota", "images"])
def test_an_optional_block_is_hidden_without_its_data(panel: Panel, block):
    write_log([row(5)])
    panel.patches["stats"] = _blocks(
        quota={"five_hour": {"status": "uncalibrated"}, "seven_day": None}, images={"n": 0}
    )
    page = panel.open()
    expect(page.locator("#figure-calls")).to_have_text("1")
    expect(page.locator(f"#{block}")).to_be_hidden()


def test_cost_shows_the_two_figures_the_tokens_and_the_breakdown(panel: Panel):
    write_log([row(5)])
    panel.patches["stats"] = _blocks(cost=_COST)
    page = panel.open()
    cost = page.locator("#cost")
    expect(cost).to_be_visible()
    for part in ("$1,25", "~$3,50", "98.765", "Claude Test One", "Claude Test Two"):
        expect(cost).to_contain_text(part)
    # A row without a positive saving says so instead of showing money.
    two = cost.get_by_role("row").filter(has_text="Claude Test Two")
    expect(two).to_contain_text(text("cost.no_saving"))
    expect(two).not_to_contain_text("$")
    for other in ("spend", "quota", "images"):
        expect(page.locator(f"#{other}")).to_be_hidden()


def test_cost_without_a_figure_says_why(panel: Panel):
    write_log([row(5)])
    panel.patches["stats"] = _blocks(cost={"figure": None, "reason": "no-reason-given"})
    page = panel.open()
    expect(page.locator("#cost")).to_contain_text(text("cost.no_figure", reason="no-reason-given"))


def test_spend_of_a_paid_backend(panel: Panel):
    write_log([row(5)])
    panel.patches["stats"] = _blocks(backend_spend=_SPEND)
    page = panel.open()
    spend = page.locator("#spend")
    expect(spend).to_be_visible()
    for part in ("$0,0123", "$0,0100", "$0,0023", "paid-model", text("spend.unpriced")):
        expect(spend).to_contain_text(part)
    expect(page.locator("#spend-head")).to_contain_text("7")


def test_quota_shows_the_calibrated_window_and_says_the_other_is_not(panel: Panel):
    write_log([row(5)])
    panel.patches["stats"] = _blocks(quota=_QUOTA)
    page = panel.open()
    quota = page.locator("#quota")
    expect(quota).to_contain_text("3,4 – 11,9")
    expect(quota).to_contain_text(text("quota.window.five_hour"))
    expect(quota).to_contain_text(text("quota.window.seven_day"))
    # The window without calibration has a dash for a figure and no bar.
    expect(quota.get_by_text("–", exact=True)).to_have_count(1)
    expect(quota.get_by_role("img")).to_have_count(1)
    expect(quota.get_by_role("img")).to_have_attribute("aria-label", re.compile("3,4.*11,9"))


def test_images_of_the_range_come_from_the_log(panel: Panel):
    write_log(
        [
            row(5),
            row(10, tool="local_describe_image", chars_in=250000, chars_out=800),
        ]
    )
    page = panel.open()
    images = page.locator("#images")
    expect(images).to_be_visible()
    # Bytes in a unit that reads at a glance; the exact figure stays one hover away.
    expect(images).to_contain_text("244,1 KiB")
    expect(images.get_by_text("244,1 KiB")).to_have_attribute("title", "250.000 B")
    expect(images).to_contain_text("800")
    expect(images).to_contain_text(text("images.outside_net"))


def _many_costs(count: int) -> dict:
    """`count` rows told apart, the dearest first; the figures of row `n` are multiples of `n`."""
    rows = [
        {
            "name": f"Claude Model {n:02d}",
            "thread": "main",
            "effort": "high",
            "cases": n,
            "T": n * 100,
            "low_bound": n * 1.0,
            "estimate": n * 10.0,
        }
        for n in range(count, 0, -1)
    ]
    return _COST | {"breakdown": rows}


@pytest.mark.parametrize("count", [6, 7, 9])
def test_the_cost_breakdown_folds_only_past_six_rows(panel: Panel, count):
    write_log([row(5)])
    panel.patches["stats"] = _blocks(cost=_many_costs(count))
    page = panel.open()
    body = page.locator("#cost-body tbody tr")
    folded = count > 6
    expect(body).to_have_count(6 if folded else count)
    if folded:
        rest = range(1, count - 4)
        last = body.nth(5)
        expect(last).to_contain_text(text("cost.others", n=count - 5))
        for part in (str(sum(rest)), str(sum(rest) * 100)):
            expect(last.get_by_text(grouped(int(part)), exact=True).first).to_be_visible()
        expect(last).to_contain_text(f"${sum(rest)},00")
        expect(last).to_contain_text(f"${sum(rest) * 10},00")
    else:
        expect(page.locator("#cost-body")).not_to_contain_text(
            text("cost.others", n="").split("(")[0]
        )
    page.get_by_test_id("info-explain-cost").click()
    whole = page.locator("#explain-cost tbody tr")
    expect(whole).to_have_count(count)
    expect(whole.filter(has_text="Claude Model 01")).to_have_count(1)


@pytest.mark.parametrize("paid", [True, False], ids=["paid", "local"])
def test_a_paid_backend_puts_the_spend_first_and_does_not_speak_of_local_work(panel: Panel, paid):
    write_log([row(5)])
    if paid:
        panel.answers["backend"] |= {"backend_kind": "paid", "origin": "remote"}
        panel.answers["status"]["backend"] |= {"kind": "paid", "origin": "remote"}
    panel.patches["stats"] = _blocks(cost=_COST, backend_spend=_SPEND if paid else None)
    page = panel.open()
    suffix = "_backend" if paid else ""
    expect(page.locator("#label-cost")).to_have_text(text(f"kpi.cost.label{suffix}"))
    expect(page.locator("#hint-cost")).to_have_text(text(f"kpi.cost.hint{suffix}"))
    expect(page.locator("#hint-generated")).to_have_text(text(f"kpi.gen.hint{suffix}"))
    expect(page.locator("#cost")).to_have_attribute("data-secondary", str(paid).lower())
    if paid:
        spend = page.locator("#spend")
        expect(spend).to_contain_text(text("spend.title"))
        assert spend.bounding_box()["y"] < page.locator("#cost").bounding_box()["y"]
    else:
        expect(page.locator("#spend")).to_be_hidden()
