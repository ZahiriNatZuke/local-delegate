"""The built panel in a browser: activity, who delegated, projects and hooks (REQ-003)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from panel_ui import Panel, expect, panel, row, stamp, text, write_log

from local_delegate import config, test_windows

__all__ = ["panel"]


def _many(count: int) -> list[dict]:
    """Rows told apart by their tool, the newest first."""
    return [row(n, tool=f"local_tool_{n:02d}") for n in range(count)]


def _rows(page):
    return page.locator("#activity tbody tr")


def test_a_row_of_activity_says_what_was_delegated(panel: Panel):
    write_log([row(5, path="C:/docs/notes.md")])
    page = panel.open()
    expect(_rows(page)).to_have_count(1)
    line = _rows(page).first
    for part in (
        "summarize",
        "gemma-test",
        "path",
        text("label.origin.local"),
        "4.000 → 400",
        "1,2 s",
    ):
        expect(line).to_contain_text(part)
    expect(line.get_by_role("img", name=text("activity.col.ok"))).to_have_count(1)
    expect(page.locator("#activity-head")).to_contain_text("1")


def test_the_marks_of_a_row(panel: Panel):
    write_log(
        [
            row(5, ok=False, error_class="configuration"),
            row(10, model_requested="first-choice", fallback_reason="timeout"),
            row(15, chunks=4, pieces=3),
            row(20, wait_ms=4000, inference_ms=2000, slow=True, pace_rel=0.37),
        ]
    )
    page = panel.open()
    rows = _rows(page)
    expect(rows).to_have_count(4)
    label = text("label.failureClass.configuration")
    failed = text("activity.cause_title", cause=label)
    expect(rows.nth(0).get_by_role("img", name=failed)).to_have_count(1)
    # The cause is also written on the row, not only said by the icon.
    expect(rows.nth(0).get_by_text(label, exact=True)).to_be_visible()
    expect(rows.nth(1).get_by_text(label, exact=True)).to_have_count(0)
    expect(rows.nth(1)).to_contain_text("↪ first-choice")
    expect(rows.nth(2)).to_contain_text("3 +1")
    expect(rows.nth(3)).to_contain_text(text("activity.split", wait="4,0 s", inference="2,0 s"))
    expect(rows.nth(3)).to_contain_text(text("activity.slow", x="0,37"))
    expect(rows.nth(3).get_by_role("img", name=text("activity.col.ok"))).to_have_count(1)


def test_without_activity_it_says_so_and_there_is_no_pager(panel: Panel):
    page = panel.open()
    expect(page.locator("#activity")).to_contain_text(text("activity.empty"))
    expect(page.locator("#pager")).to_be_hidden()


def test_pagination_changes_the_rows_and_stops_at_both_ends(panel: Panel):
    write_log(_many(23))
    page = panel.open()
    previous, following = page.locator("#pager-previous"), page.locator("#pager-next")
    expect(_rows(page)).to_have_count(10)
    expect(page.locator("#pager-info")).to_have_text("1 / 3")
    expect(previous).to_be_disabled()
    expect(_rows(page).first).to_contain_text("tool_00")
    following.click()
    expect(page.locator("#pager-info")).to_have_text("2 / 3")
    expect(_rows(page).first).to_contain_text("tool_10")
    expect(previous).to_be_enabled()
    following.click()
    expect(_rows(page)).to_have_count(3)
    expect(following).to_be_disabled()
    previous.click()
    expect(page.locator("#pager-info")).to_have_text("2 / 3")


def test_a_new_range_goes_back_to_the_first_page(panel: Panel):
    write_log(_many(23))
    page = panel.open()
    page.locator("#pager-next").click()
    expect(page.locator("#pager-info")).to_have_text("2 / 3")
    page.locator("#range").select_option("7")
    expect(page.locator("#pager-info")).to_have_text("1 / 3")


def test_the_detail_of_a_delegation_opens_with_enter_and_has_no_empty_rows(panel: Panel):
    write_log(
        [
            row(
                5,
                reasoning_chars=1500,
                backend_params={
                    "role": "long",
                    "values": {"enable_thinking": True},
                    "source": {"enable_thinking": "env"},
                },
            )
        ]
    )
    page = panel.open()
    opener = page.locator("#activity tbody button").first
    opener.focus()
    page.keyboard.press("Enter")
    dialog = page.locator("#event-dialog")
    expect(dialog).to_be_visible()
    expect(page.locator("#event-title")).to_have_text("local_summarize")
    for part in ("gemma-test", "long", "enable_thinking = on", "1.500"):
        expect(dialog).to_contain_text(part)
    for value in page.locator("#event-body dd").all_inner_texts():
        assert value.strip()
    page.keyboard.press("Escape")
    expect(dialog).to_be_hidden()
    expect(opener).to_be_focused()


def test_the_whole_row_opens_its_detail(panel: Panel):
    write_log([row(5, tool="local_extract"), row(10, tool="local_classify")])
    page = panel.open()
    _rows(page).nth(1).get_by_role("cell").nth(2).click()
    expect(page.locator("#event-title")).to_have_text("local_classify")


def test_more_rows_than_the_endpoint_gives_is_said(panel: Panel):
    write_log([row(5)])

    def patch(data: dict) -> dict:
        data["meta"]["count"] = 9000
        return data

    panel.patches["events"] = patch
    page = panel.open()
    expect(page.locator("#activity-head")).to_contain_text("9.000")
    expect(page.locator("#activity-head")).to_contain_text(text("activity.capped", n="1"))


def test_who_delegated_lists_each_client_with_its_figures(panel: Panel):
    noted = {"caller_src": "hook"}
    write_log(
        [
            row(5, caller_kind="main", tool_use_id="toolu_plugin_1", **noted),
            row(10, caller_kind="subagent", **noted),
            row(15, client="codex-mcp-client", caller_kind="main", chars_in=400_000, **noted),
        ]
    )
    page = panel.open()
    data = page.request.get(panel.url + "api/stats", params=panel.asked("/api/stats")[-1]).json()
    clients = page.locator("#clients")
    expect(clients).to_be_visible()
    expect(page.locator("#clients tbody tr")).to_have_count(len(data["by_client"]))
    first = page.locator("#clients tbody tr").filter(has_text=text("label.client.claude-code"))
    expect(first).to_contain_text("2")
    expect(first).to_contain_text("66,7 %")
    expect(page.locator("#clients tbody tr").filter(has_text="Codex")).to_have_count(1)
    # The mod's calls are counted apart, without leaving the total.
    mod = first.get_by_title(text("clients.mod_calls", n="1"))
    expect(mod).to_have_text("1")
    # Each client carries its own net saving, the one the server computed for it.
    nets = {entry["client"]: entry["tokens_net"] for entry in data["by_client"]}
    assert len(set(nets.values())) == 2, nets
    for client, label in (
        ("claude-code", text("label.client.claude-code")),
        ("codex-mcp-client", "Codex"),
    ):
        line = page.locator("#clients tbody tr").filter(has_text=label)
        expect(line.locator("th, td").nth(3)).to_have_text(f"{nets[client]:,}".replace(",", "."))
    # No row has an unknown caller: that column is not there.
    headers = page.locator("#clients th")
    expect(headers.filter(has_text=text("clients.col.unknown"))).to_have_count(0)


def test_projects_are_listed_with_their_name_or_the_fallback(panel: Panel):
    write_log([row(5)])

    def patch(data: dict) -> dict:
        data["by_project"] = [
            {
                "project": "aaa",
                "name": "alpha",
                "path": "D:/work/alpha",
                "calls": 3,
                "tokens_net": 30,
            },
            {"project": "bbb", "name": None, "path": None, "calls": 1, "tokens_net": 10},
            {"project": "none", "name": None, "path": None, "calls": 1, "tokens_net": 5},
        ]
        return data

    panel.patches["stats"] = patch
    page = panel.open()
    rows = page.locator("#projects tbody tr")
    expect(rows).to_have_count(3)
    expect(rows.nth(0)).to_contain_text("alpha")
    expect(rows.nth(0)).to_contain_text("60,0 %")
    expect(rows.nth(0).get_by_title("D:/work/alpha")).to_have_count(1)
    expect(rows.nth(1)).to_contain_text(text("project.unnamed"))
    expect(rows.nth(2)).to_contain_text(text("project.none"))
    expect(page.locator("#project option")).to_have_text(
        [text("project.all"), "alpha", text("project.unnamed"), text("project.none")]
    )


def test_clients_and_projects_hide_without_rows(panel: Panel):
    page = panel.open()
    expect(page.locator("#activity")).to_contain_text(text("activity.empty"))
    expect(page.locator("#clients")).to_be_hidden()
    expect(page.locator("#projects")).to_be_hidden()


def test_active_hooks_show_what_they_suggested(panel: Panel):
    page = panel.open()
    hooks = page.locator("#hooks")
    expect(hooks).to_be_visible()
    expect(page.locator("#hooks-head")).to_have_text(
        text("hooks.head", n="3", total="10", pct="30,0")
    )
    expect(hooks).to_contain_text(text("label.hookCategory.read"))
    expect(hooks).to_contain_text("25,0 %")
    expect(hooks).to_contain_text(text("label.hookReason.small"))
    expect(hooks).to_contain_text("100,0 %")


@pytest.mark.parametrize(
    "answer",
    [{"enabled": False, "total": 0}, {"enabled": True, "total": 0}],
    ids=["disabled", "no-events"],
)
def test_hooks_hide_when_they_are_not_active(panel: Panel, answer):
    panel.answers["hooks"] = answer
    page = panel.open()
    expect(page.locator("#activity")).to_contain_text(text("activity.empty"))
    expect(page.locator("#hooks")).to_be_hidden()


def test_test_runs_are_left_out_until_asked_for(panel: Panel):
    # The repo's own scripts delegate as client `mcp`: that is a test run.
    write_log([row(30, tool="local_real"), row(10, tool="local_trial", client="mcp")])
    test_windows.start(config.LOG_DIR, "live", now=datetime.now(UTC) + timedelta(hours=1))
    page = panel.open()
    expect(_rows(page)).to_have_count(1)
    expect(_rows(page)).to_contain_text("real")
    expect(page.locator("#figure-calls")).to_have_text("1")
    expect(page.locator("#tests-dot")).to_be_visible()
    page.locator("#tests").click()
    expect(_rows(page)).to_have_count(2)
    expect(page.locator("#figure-calls")).to_have_text("2")


def test_the_unknown_caller_column_shows_only_with_data(panel: Panel):
    write_log([row(5)])

    def patch(data: dict) -> dict:
        data["by_client"][0]["unknown_caller_calls"] = 1
        return data

    panel.patches["stats"] = patch
    page = panel.open()
    headers = page.locator("#clients th")
    expect(headers.filter(has_text=text("clients.col.unknown"))).to_have_count(1)


_HOSTILE = '<img src=x onerror="window.__xss.push(1)">boom'


def _open_first(page):
    page.locator("#activity tbody button").first.click()
    dialog = page.locator("#event-dialog")
    expect(dialog).to_be_visible()
    return dialog


def test_a_failed_delegation_says_why_on_the_row_and_in_its_detail(panel: Panel):
    write_log(
        [
            row(
                5,
                ok=False,
                error_class="endpoint",
                connection_failure="refused",
                error=_HOSTILE,
            )
        ]
    )
    page = panel.open()
    label = text("label.failureClass.endpoint")
    cause = f"{label} ({text('label.connectionCause.refused')})"
    expect(_rows(page).first.get_by_text(label, exact=True)).to_be_visible()
    dialog = _open_first(page)
    expect(dialog.locator("dt", has_text=text("event.key.result"))).to_have_count(1)
    expect(dialog.get_by_text(text("event.failed", cause=cause), exact=True)).to_be_visible()
    expect(dialog.locator("dt", has_text=text("event.key.error"))).to_have_count(1)
    expect(dialog.get_by_text(_HOSTILE, exact=True)).to_be_visible()
    expect(page.locator("#event-body img")).to_have_count(0)
    assert page.evaluate("window.__xss") == []


def test_a_delegation_that_went_well_has_no_cause_and_no_error(panel: Panel):
    write_log([row(5)])
    page = panel.open()
    expect(_rows(page).first).not_to_contain_text(text("label.failureClass.endpoint"))
    dialog = _open_first(page)
    expect(dialog.get_by_text(text("event.ok"), exact=True)).to_be_visible()
    expect(dialog.locator("dt", has_text=text("event.key.error"))).to_have_count(0)


@pytest.mark.parametrize(
    ("fields", "done", "left"),
    [
        ({"pieces": 3}, 3, 0),
        ({"pieces": 3, "ok": False, "error_class": "model", "steps": [{"kind": "map"}]}, 1, 2),
    ],
    ids=["complete", "failed half way"],
)
def test_the_detail_of_a_split_delegation_draws_one_sheet_per_piece(
    panel: Panel, fields, done, left
):
    write_log([row(5, chunks=4, **fields)])
    page = panel.open()
    strip = _open_first(page).locator(".sheets")
    expect(strip).to_be_visible()
    full, empty = strip.locator("i").first, strip.locator(".empty")
    expect(strip.locator(".active")).to_be_hidden()  # it is over: nothing is in work
    expect(full).to_be_visible()
    widths = [full.bounding_box()["width"]]
    if left:
        expect(empty).to_be_visible()
        widths.append(empty.bounding_box()["width"])
        # Each piece takes the same room, done or not.
        assert widths[1] / left == pytest.approx(widths[0] / done, rel=0.1)
    else:
        expect(empty).to_be_hidden()
    counts = strip.evaluate(
        "e => [...e.children].filter(c => !c.hidden).map(c => c.style.getPropertyValue('--n'))"
    )
    assert counts == [str(n) for n in (done, left) if n]


def test_the_detail_of_a_delegation_in_one_piece_has_no_sheets(panel: Panel):
    write_log([row(5)])
    page = panel.open()
    expect(_open_first(page).locator(".sheets")).to_have_count(0)


def test_an_empty_range_offers_the_whole_history(panel: Panel):
    write_log([row(5, ts=stamp(3 * 86400))])
    page = panel.open()
    activity = page.locator("#activity")
    expect(activity).to_contain_text(text("activity.empty"))
    expect(activity).not_to_contain_text(text("backend.none_yet"))
    button = activity.get_by_role("button", name=text("range.show_all"))
    panel.forget()
    with page.expect_response("**/api/events?*"):
        button.click()
    expect(page.locator("#range")).to_have_value("all")
    expect(_rows(page)).to_have_count(1)
    expect(button).to_have_count(0)


@pytest.mark.parametrize("codex_calls", [0, 2], ids=["without", "with"])
def test_the_card_shows_the_codex_column_only_when_there_is_one(panel: Panel, codex_calls):
    write_log([row(5)])

    def patch(data: dict) -> dict:
        data["by_client"][0]["codex_calls"] = codex_calls
        return data

    panel.patches["stats"] = patch
    page = panel.open()
    expect(page.locator("#clients tbody tr")).to_have_count(1)
    headers = page.locator("#clients th")
    column = headers.filter(has_text=text("clients.col.codex"))
    expect(column).to_have_count(1 if codex_calls else 0)
