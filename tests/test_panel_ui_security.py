"""The built panel in a browser: data is text, the content policy holds, nothing leaves (REQ-015)."""

from __future__ import annotations

from urllib.parse import urlsplit

import pytest
from panel_ui import Panel, expect, inflight_call, last_event, panel, ready, row, text, write_log

pytestmark = pytest.mark.xdist_group("dashboard_ui")

__all__ = ["panel"]


def hostile(field: str) -> str:
    """What each field tries: if it runs, it leaves its name in `window.__xss`."""
    return f"\"'><img src=x onerror=\"window.__xss.push('{field}')\">{field}"


#: Fields the panel words as labels.
LABELLED = ("category", "reason", "client")


def _fill_with_hostile_names(panel: Panel) -> None:
    write_log(
        [
            row(
                5,
                **{
                    name: hostile(name)
                    for name in ("tool", "model", "source", "model_requested", "backend", "chunks")
                },
                error_class=hostile("error_class"),
                ok=False,
                routing="fallback",
                fallback_reason=hostile("fallback_reason"),
            )
        ]
    )
    panel.answers["inflight"] |= {
        "inflight": [
            inflight_call(
                tool=hostile("call-tool"),
                model=hostile("call-model"),
                host=hostile("call-host"),
                job=hostile("call-job"),
            )
        ],
        "last_event": last_event(tool=hostile("last-tool"), model=hostile("last-model")),
    }
    panel.answers["backend"] |= {
        "models": [{"id": hostile("model-id"), "status": hostile("model-status")}],
        "host": hostile("backend-host"),
    }
    panel.answers["status"] |= {
        "version": hostile("version"),
        "tools": [{"name": hostile("tool-name"), "summary": hostile("tool-summary")}],
        "catalog": [{"role": "r", "label": hostile("role"), "model": hostile("model-id")}],
    }
    panel.answers["system"]["processes"][0]["name"] = hostile("process")
    panel.answers["hooks"] |= {
        "by_category": [{"category": hostile("category"), "total": 1, "suggested": 1}],
        "by_reason": [{"reason": hostile("reason"), "total": 1}],
    }

    def stats(data: dict) -> dict:
        data["by_project"] = [
            {
                "project": hostile("project-id"),
                "name": hostile("project-name"),
                "path": hostile("project-path"),
                "calls": 1,
                "tokens_net": 1,
            }
        ]
        data["by_client"][0]["client"] = hostile("client")
        data["cost"] = {
            "figure": {"low_bound": 1, "estimate": 2},
            "breakdown": [
                {
                    "name": hostile("cost-model"),
                    "thread": hostile("thread"),
                    "effort": "low",
                    "cases": 1,
                    "T": 1,
                    "low_bound": 1,
                    "estimate": 2,
                }
            ],
        }
        data["backend_spend"] = {
            "events": 1,
            "total": 1,
            "by_model": [{"model": hostile("spend-model"), "calls": 1, "cost": 1, "reported": 1}],
            "prices": {"models": {hostile("priced-model"): {"input": 1, "output": 1}}},
        }
        data["open_test_windows"] = [{"id": hostile("window"), "start": "2026-12-25T00:00:00Z"}]
        return data

    panel.patches["stats"] = stats


def _visit_everything(page) -> None:
    """Every place that builds itself only when asked: the dialogs."""
    expect(page.locator("#activity tbody tr")).to_have_count(1)
    expect(page.locator("#calls-running li")).to_have_count(1)
    expect(page.locator("#hooks-body")).to_contain_text("category", ignore_case=True)
    page.locator("#activity tbody button").click()
    expect(page.locator("#event-dialog")).to_contain_text(hostile("model"))
    page.keyboard.press("Escape")
    page.locator("#spend").get_by_role("button", name=text("spend.info_aria")).click()
    expect(page.locator("#info-dialog")).to_contain_text(hostile("priced-model"))
    page.keyboard.press("Escape")


@pytest.mark.parametrize("theme", ["light", "dark"])
def test_hostile_names_are_painted_as_text(panel: Panel, theme):
    _fill_with_hostile_names(panel)
    page = panel.open(theme=theme)
    _visit_everything(page)
    shown = {
        "#activity": ("tool", "model", "source", "model_requested"),
        "#now": ("call-tool", "call-model", "call-host", "last-tool", "last-model", "model-id"),
        "#machine": ("tool-name", "process"),
        "#detail": ("category", "reason", "project-name", "client"),
        "#cost": ("cost-model",),
        "#spend": ("spend-model",),
    }
    for section, fields in shown.items():
        for field in fields:
            # A value shown as a label has its underscores read as spaces.
            wanted = hostile(field)
            if field in LABELLED:
                wanted = wanted.replace("_", " ")
            expect(page.locator(section)).to_contain_text(wanted, ignore_case=True)
    expect(page.locator("#project option").nth(1)).to_have_text(hostile("project-name"))
    assert page.locator("img").count() == 0
    assert page.evaluate("window.__xss") == []
    assert page.evaluate("window.__csp") == []
    assert not panel.errors


def test_the_policy_blocks_nothing_of_the_panel_and_does_block_an_inline_handler(panel: Panel):
    write_log([row(5), row(10, tool="local_extract")])
    page = panel.open(theme="dark")
    expect(page.locator("#hooks")).to_be_visible()
    for select, value in (("#range", "7"), ("#lang", "en")):
        page.locator(select).select_option(value)
        ready(page)
    page.locator("#theme").click()
    page.locator("#tests").click()
    page.locator("#help").click()
    page.keyboard.press("Escape")
    ready(page)
    assert page.evaluate("window.__csp") == []
    assert not panel.errors
    # Control: the same listener does see an inline handler being blocked.
    page.evaluate(
        "document.body.insertAdjacentHTML('beforeend', "
        "'<img src=missing-x onerror=\"window.__probe=1\">')"
    )
    expect(page.locator("body > img")).to_have_count(1)
    for _ in range(100):
        if page.evaluate("window.__csp.length"):
            break
        page.evaluate("new Promise(done => requestAnimationFrame(done))")
    assert any("script-src" in entry for entry in page.evaluate("window.__csp"))
    assert page.evaluate("window.__probe === undefined")


def test_no_request_leaves_the_daemon(panel: Panel):
    write_log([row(5)])
    page = panel.open()
    page.locator("#theme").click()
    page.locator("#lang").select_option("en")
    ready(page)
    page.wait_for_load_state("networkidle")
    origin = urlsplit(panel.url).netloc
    assert len(panel.urls) > 10
    assert {urlsplit(address).netloc for address in panel.urls} == {origin}
