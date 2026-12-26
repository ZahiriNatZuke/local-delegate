"""The built panel in a browser: the state of now and the machine (REQ-002, REQ-003)."""

from __future__ import annotations

import re

import pytest
from panel_ui import Panel, expect, inflight_call, last_event, panel, stamp, text

__all__ = ["panel"]


def test_the_backend_says_its_state_origin_version_and_models(panel: Panel):
    page = panel.open()
    expect(page.locator("#backend-state")).to_have_text(text("badge.connected"), ignore_case=True)
    expect(page.locator("#backend-state[data-tone=ok]")).to_have_count(1)
    expect(page.locator("#backend-host")).to_have_text("127.0.0.1:9292")
    expect(page.locator("#backend-kind")).to_have_text(
        text("backend.origin_local"), ignore_case=True
    )
    expect(page.locator("#now")).to_have_attribute("data-field", "ground")
    expect(page.locator("#version")).to_have_text("v9.8.7")
    models = page.locator("#models > li")
    expect(models).to_have_count(2)
    # The model of the role comes first, with its role, and it is busy with the call in progress.
    expect(models.nth(0)).to_contain_text("gemma-test")
    expect(models.nth(0).get_by_text("long", exact=True)).to_be_visible()
    expect(models.nth(0)).to_contain_text(text("model.state.processing"), ignore_case=True)
    expect(models.nth(1)).to_contain_text("other-model")
    expect(models.nth(1)).to_contain_text(text("role.none"), ignore_case=True)
    expect(models.nth(1)).to_contain_text(text("model.state.cold"), ignore_case=True)


@pytest.mark.parametrize(
    ("kind", "origin", "field", "label"),
    [
        ("paid", "remote", "sky", "backend.kind_paid"),
        ("local", "remote", "ground", "backend.origin_remote"),
    ],
)
def test_whose_machine_works_is_said(panel: Panel, kind, origin, field, label):
    panel.answers["backend"] |= {"backend_kind": kind, "origin": origin, "host": "api.test:443"}
    page = panel.open()
    expect(page.locator("#now")).to_have_attribute("data-field", field)
    expect(page.locator("#backend-kind")).to_have_text(text(label), ignore_case=True)
    expect(page.locator("#backend-host")).to_have_text("api.test:443")


def test_a_call_in_progress_shows_tool_model_time_size_and_origin(panel: Panel):
    page = panel.open()
    expect(page.locator("#inflight-count")).to_have_text("(1)")
    call = page.locator("#calls-running li")
    expect(call).to_have_count(1)
    for part in ("translate", "gemma-test", "1 min 15 s", "39.110", text("label.origin.local")):
        expect(call).to_contain_text(part)
    expect(page.locator("#inflight-none")).to_be_hidden()
    expect(page.locator("#calls-waiting")).to_be_hidden()
    expect(page.locator("#calls-queued")).to_be_hidden()
    expect(page.locator("#live[data-tone=busy]")).to_have_count(1)
    expect(page.locator("#live-text")).to_have_text(text("live.busy"))


def test_calls_are_grouped_by_state_with_their_wait_piece_host_and_job(panel: Panel):
    calls = [
        inflight_call(id="a", chunks=14, chunk=9, phase="map", host="backend-host", job="j1"),
        inflight_call(id="b", state="waiting_backend", backend_wait={"big-model": "ready"}),
        inflight_call(id="c", state="queued", local_wait="slot", wait_s=8),
        inflight_call(id="d", chunks=4, chunk=3, part=2, parts=3),
    ]
    panel.answers["inflight"] |= {"inflight": calls, "count": 4}
    page = panel.open()
    running = page.locator("#calls-running li")
    expect(running).to_have_count(2)
    expect(page.locator("#calls-running h4")).to_have_text(f"{text('backend.group_running')} (2)")
    expect(running.nth(0)).to_contain_text(text("backend.chunk", n=9, total=14))
    expect(running.nth(0)).to_contain_text("backend-host")
    expect(running.nth(0)).to_contain_text(text("backend.job_chip"))
    expect(running.nth(1)).to_contain_text(text("backend.part", chunk=3, chunks=4, part=2, parts=3))
    expect(page.locator("#calls-waiting li")).to_have_count(1)
    expect(page.locator("#calls-waiting")).to_contain_text("big-model")
    queued = page.locator("#calls-queued li")
    expect(queued).to_have_count(1)
    expect(queued).to_contain_text(f"{text('backend.waiting_short')} · 8 s")
    expect(page.locator("#live-text")).to_have_text(f"{text('live.busy')} (4)")


def test_the_piece_in_work_is_told_from_the_done_and_the_ones_to_go(panel: Panel):
    calls = [
        inflight_call(id="a", chunks=3, chunk=2, phase="map"),
        inflight_call(id="b", chunks=3, chunk=2, state="queued", local_wait="slot"),
    ]
    panel.answers["inflight"] |= {"inflight": calls, "count": 2}
    page = panel.open()

    def drawn(row):
        return row.locator(".sheets i").evaluate_all(
            "all => all.map(i => i.hidden ? 0 : Number(i.style.getPropertyValue('--n')))"
        )

    running = page.locator("#calls-running li")
    expect(running).to_have_count(1)
    assert drawn(running) == [1, 1, 1]
    active = running.locator(".sheets .active")
    assert active.evaluate("i => getComputedStyle(i).animationName") == "working"
    assert drawn(page.locator("#calls-queued li")) == [1, 0, 2]
    # Without motion it still looks like neither of the others: half full.
    page.emulate_media(reduced_motion="reduce")
    assert active.evaluate("i => getComputedStyle(i).animationName") == "none"
    assert "linear-gradient" in active.evaluate("i => getComputedStyle(i).backgroundImage")


def test_with_nothing_running_it_says_so_and_keeps_the_last_delegation(panel: Panel):
    panel.answers["inflight"] |= {
        "inflight": [],
        "count": 0,
        "last_event": last_event(),
        "last_event_ts": stamp(42),
    }
    page = panel.open()
    expect(page.locator("#inflight-none")).to_have_text(text("backend.idle"))
    expect(page.locator("#inflight-count")).to_have_text("")
    expect(page.locator("#calls-running")).to_be_hidden()
    last = page.locator("#last-event")
    expect(last).to_contain_text("extract")
    expect(last).to_contain_text("qwen-last")
    expect(last).to_contain_text(f"2,5 s · 12.345 {text('unit.chars_short')}")
    expect(last.get_by_role("img", name=text("activity.col.ok"))).to_have_count(1)
    expect(page.locator("#live[data-tone=live]")).to_have_count(1)
    expect(page.locator("#live-text")).to_have_text(text("live.live"))


@pytest.mark.parametrize(
    ("seconds_ago", "level", "label"), [(3600, "idle", "live.idle"), (None, "idle", "live.no_data")]
)
def test_the_live_mark_says_rest_or_no_data(panel: Panel, seconds_ago, level, label):
    last = None if seconds_ago is None else last_event(ts=stamp(seconds_ago), ok=False)
    panel.answers["inflight"] |= {
        "inflight": [],
        "count": 0,
        "last_event": last,
        "last_event_ts": last and last["ts"],
    }
    page = panel.open()
    expect(page.locator(f"#live[data-tone={level}]")).to_have_count(1)
    expect(page.locator("#live-text")).to_have_text(text(label))
    if last:
        failed = page.locator("#last-event").get_by_role("img", name=text("unit.failure.one"))
        expect(failed).to_have_count(1)
    else:
        expect(page.locator("#last-event")).to_have_text(text("backend.none_yet"))


def test_the_system_shows_memory_gpu_and_processes(panel: Panel):
    page = panel.open()
    system = page.locator("#system-body")
    expect(system.locator(".meter")).to_have_count(3)
    expect(system.locator(".meter").nth(0)).to_contain_text("20,5 / 32,0 GiB")
    expect(system.locator(".meter").nth(0)).to_contain_text("64 %")
    expect(system.locator(".meter").nth(1)).to_contain_text(text("system.gpu_load"))
    expect(system.locator(".meter").nth(1)).to_contain_text("37 %")
    expect(system.locator(".meter").nth(2)).to_contain_text("8,0 / 16,0 GiB")
    processes = page.locator("#processes tbody tr")
    expect(processes).to_have_count(2)
    expect(processes.nth(0)).to_contain_text("llama-server.exe")
    expect(processes.nth(0)).to_contain_text("4321")
    expect(processes.nth(0)).not_to_contain_text(text("system.daemon_chip"))
    expect(processes.nth(1)).to_contain_text(text("system.daemon_chip"))
    expect(processes.nth(1).locator("td").nth(3)).to_have_text("—")


def test_a_remote_backend_links_its_panel_and_lists_no_local_processes(panel: Panel):
    panel.answers["system"] = {
        "origin": "remote",
        "host": "gpu-box:9292",
        "panel_url": "https://gpu-box.example:9393/",
        "platform": "win32",
        "processes": [],
    }
    page = panel.open()
    link = page.locator("#system-body a")
    expect(link).to_have_attribute("href", "https://gpu-box.example:9393/")
    expect(link).to_contain_text("gpu-box")
    expect(page.locator("#system-body .meter")).to_have_count(0)
    expect(page.locator("#system-body")).to_contain_text("RAM / VRAM")
    expect(page.locator("#processes")).to_be_hidden()


def test_no_processes_is_said_and_an_address_that_is_not_http_is_not_a_link(panel: Panel):
    panel.answers["system"]["processes"] = []
    panel.answers["system"] |= {"origin": "remote", "panel_url": "javascript:alert(1)"}
    page = panel.open()
    expect(page.locator("#system-body a")).to_have_count(0)
    expect(page.locator("#processes")).to_be_hidden()
    panel.answers["system"]["origin"] = "local"
    local = panel.open()
    expect(local.locator("#processes")).to_contain_text(text("system.no_processes"))


def test_performance_and_tools_of_the_backend(panel: Panel):
    page = panel.open()
    performance = page.locator("#performance")
    expect(performance).to_be_visible()
    expect(page.locator("#performance-head")).to_contain_text("57")
    expect(performance).to_contain_text("41,5 p50 · 62,3 p95")
    expect(performance).to_contain_text("123.456 / 7.890")
    expect(performance).to_contain_text(text("stats.cache", n="4.567"))
    expect(page.locator("#tools-count")).to_have_text("(2)")
    items = page.locator("#tools-body li")
    expect(items).to_have_text(["summarize", "translate"])
    # The tool of the call in progress is marked; the other is not.
    expect(page.locator("#tools-body li[data-busy]:not([data-busy=false])")).to_have_text(
        "translate"
    )
    expect(items.nth(0)).to_have_attribute("title", "local_summarize: Summarizes a file")


def test_a_paid_backend_has_no_performance_block(panel: Panel):
    panel.answers["backend_stats"] = {"available": False, "backend_kind": "paid"}
    page = panel.open()
    expect(page.locator("#performance")).to_be_hidden()
    expect(page.locator("#tools-body li")).to_have_count(2)


def test_the_foot_says_where_the_figures_come_from(panel: Panel):
    from panel_ui import row, write_log

    from local_delegate import config

    write_log([row(5), row(10), row(15)])
    page = panel.open()
    foot = page.locator("#foot")
    expect(foot).to_contain_text(str(config.LOG_DIR))
    expect(foot).to_contain_text("UTC-03:00")
    expect(foot).to_contain_text("America/Montevideo")
    expect(foot.locator("li")).to_have_count(5)
    expect(foot.locator("li").nth(1)).to_contain_text("3")


def test_roles_follow_the_aliases_of_the_backend(panel: Panel):
    panel.answers["inflight"] |= {"inflight": [], "count": 0}
    panel.answers["backend"]["models"] = [
        {"id": name} for name in ("plain-vision", "vision-alias", "both-roles")
    ]
    panel.answers["backend"]["running"] = []
    panel.answers["status"]["catalog"] = [
        {"role": "a", "label": "role-a", "model": "both-roles", "names": ["both-roles"]},
        {"role": "b", "label": "role-b", "model": "both-roles", "names": ["both-roles"]},
        {
            "role": "v",
            "label": "role-vision",
            "model": "vision-short",
            "names": ["vision-short", "vision-alias"],
        },
    ]
    page = panel.open()
    models = page.locator("#models > li")
    # The alias gets no extra row of its own, and the rows go in the order of the roles.
    expect(models).to_have_count(3)
    expect(models.nth(0)).to_contain_text("both-roles")
    expect(models.nth(0)).to_contain_text("role-a")
    expect(models.nth(0)).to_contain_text("role-b")
    expect(models.nth(1)).to_contain_text("vision-alias")
    expect(models.nth(1)).to_contain_text("role-vision")
    expect(models.nth(2)).to_contain_text("plain-vision")
    expect(models.nth(2)).to_contain_text(text("role.none"), ignore_case=True)


_DOWN = {"available": False, "label": "label-from-daemon", "detail": "detail-from-daemon"}


@pytest.mark.parametrize(
    ("age", "key", "tone"), [(42, "live.live", "live"), (7200, "live.idle", "idle")]
)
def test_the_header_speaks_of_activity_while_the_backend_is_well(panel: Panel, age, key, tone):
    panel.answers["inflight"] |= {
        "inflight": [],
        "count": 0,
        "last_event": last_event(ts=stamp(age)),
        "last_event_ts": stamp(age),
    }
    page = panel.open()
    expect(page.locator("#live-text")).to_have_text(text(key))
    expect(page.locator("#live")).to_have_attribute("data-tone", tone)


@pytest.mark.parametrize(
    ("cause", "wanted", "tone"),
    [("dns", "live.down", "bad"), ("credential", None, "warn")],
    ids=["down", "no access"],
)
def test_the_header_does_not_say_activity_over_a_backend_that_fails(
    panel: Panel, cause, wanted, tone
):
    # A call is in progress: without the backend in the way the badge would say so.
    panel.answers["backend"] = _DOWN | {"cause": cause}
    page = panel.open()
    said = text(wanted) if wanted else "LABEL-FROM-DAEMON"
    expect(page.locator("#live-text")).to_have_text(said, timeout=15000)
    expect(page.locator("#live")).to_have_attribute("data-tone", tone)


def test_with_the_daemon_gone_the_last_known_is_marked_old(panel: Panel):
    page = panel.open()
    heard = page.locator("#backend-heard")
    # The twin: while the daemon answers nothing is old.
    expect(page.locator("#now")).to_have_attribute("data-stale", "false")
    expect(page.locator("#ranged")).to_have_attribute("data-stale", "false")
    expect(heard).to_be_hidden()
    panel.failing |= {"backend": "abort", "inflight": "abort"}
    expect(page.locator("#now")).to_have_attribute("data-stale", "true", timeout=15000)
    expect(page.locator("#ranged")).to_have_attribute("data-stale", "true")
    expect(heard).to_be_visible()
    before, after = text("backend.last_data", time="\0").split("\0")
    expect(heard).to_have_text(re.compile(f"^{re.escape(before)}.*\\d.*{re.escape(after)}$"))
    expect(page.locator("#live-text")).to_have_text(text("live.lost"))
    expect(page.locator("#live")).to_have_attribute("data-tone", "bad")
    # What was last known stays on screen, and nobody counts seconds the daemon did not tell.
    expect(page.locator("#calls-running li")).to_have_count(1)
    clock = page.locator("#calls-running .call-meta")
    last_known = clock.inner_text()
    page.wait_for_timeout(4500)
    expect(clock).to_have_text(last_known)
    expect(page.locator("#models > li")).to_have_count(2)


@pytest.mark.parametrize(
    ("kind", "pct", "tone", "word"),
    [
        ("vram", 91, "", None),
        ("vram", 97, "bad", "system.full"),
        ("ram", 84, "", None),
        ("ram", 86, "warn", "system.tight"),
        ("ram", 94, "bad", "system.full"),
    ],
)
def test_memory_speaks_only_when_it_is_a_problem(panel: Panel, kind, pct, tone, word):
    panel.answers["system"][kind]["pct"] = pct
    page = panel.open()
    block = page.locator("#system-body .meter").nth(0 if kind == "ram" else 2)
    expect(block).to_contain_text(f"{pct} %")
    if tone:
        expect(block).to_have_attribute("data-tone", tone)
    else:
        expect(block).not_to_have_attribute("data-tone", re.compile("warn|bad"))
    said = block.locator(".level-word")
    if word:
        expect(said).to_have_text(f"· {text(word)}")
    else:
        expect(said).to_have_count(0)


def test_calls_without_a_state_keep_one_list(panel: Panel):
    """A daemon that does not say the state of each call gets one plain list, without headings."""
    calls = [inflight_call(id="a"), inflight_call(id="b", local_wait="slot")]
    for call in calls:
        del call["state"]
    panel.answers["inflight"] |= {"inflight": calls, "count": 2}
    page = panel.open()
    expect(page.locator("#calls-running li")).to_have_count(2)
    expect(page.locator("#calls-running h4")).to_be_hidden()
    expect(page.locator("#calls-waiting")).to_be_hidden()
    expect(page.locator("#calls-queued")).to_be_hidden()
