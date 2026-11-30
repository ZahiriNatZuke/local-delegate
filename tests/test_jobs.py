"""Background jobs for the read tools (T67, REQ-086 and REQ-087).

- The registry (`jobs.Registry`): short wait capped at `MAX_WAIT_S`, expiry `ttl_s` after the job
  ends, cancel that stops the thread and frees its place, the cap on running jobs.
- The tool (`server.local_job`): one usage row per job (the tool's, with `job`), none for the
  status checks; a cancelled job writes one cancelled row; tools that write, `target` and tools
  without `path` are refused; a job does not start with delegation switched off.
- Every surface that lists the tools agrees with `list_tools()`, counted by the program.

Every test ends with no job thread alive (`no_job_left`, join with a cap).
"""

from __future__ import annotations

import asyncio
import json
import re
import threading
import time
from pathlib import Path

import backend_mock
import httpx2
import pytest

from local_delegate import agents, cancellation, config, i18n, install, jobs, server, switch

ROOT = Path(__file__).parents[1]
BASE = "http://jobs-backend/v1"


@pytest.fixture(autouse=True)
def fresh_registry(monkeypatch, tmp_path):
    """A registry per test and a temporary usage log; at the end, no job thread alive."""
    monkeypatch.setenv("LOCAL_DELEGATE_LOG", str(tmp_path / "usage.jsonl"))
    registry = jobs.Registry()
    monkeypatch.setattr(jobs, "REGISTRY", registry)
    yield registry
    registry.shutdown(join_s=5.0)
    alive = [t.name for t in threading.enumerate() if t.name.startswith("local-delegate-job-")]
    assert alive == [], alive


def _rows() -> list[dict]:
    path = server._current_log_path()
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


def _until(predicate, limit_s: float = 10.0) -> None:
    deadline = time.monotonic() + limit_s
    while not predicate():
        assert time.monotonic() < deadline, "timed out"
        time.sleep(0.01)


# --- Registry ------------------------------------------------------------------------------


@pytest.mark.real_io
def test_status_waits_at_most_the_cap_and_then_returns_the_result(monkeypatch, fresh_registry):
    """REQ-086. Control: dropping the `min(…, MAX_WAIT_S)` makes the 30 s wait block past 2 s."""
    monkeypatch.setattr(jobs, "MAX_WAIT_S", 0.3)
    release = threading.Event()
    job = fresh_registry.start("local_summarize", lambda: release.wait(5) and "the summary")
    clock_start = time.monotonic()
    fresh_registry.wait(job, 30)
    assert time.monotonic() - clock_start < 2.0
    assert jobs.snapshot(job)["state"] == jobs.STATE_RUNNING
    assert "progress" in jobs.snapshot(job)
    release.set()
    fresh_registry.wait(job, 30)
    answer = jobs.snapshot(job)
    assert answer["state"] == jobs.STATE_DONE and answer["result"] == "the summary"


@pytest.mark.real_io
def test_a_wait_returns_as_soon_as_the_job_ends(fresh_registry):
    release = threading.Event()
    job = fresh_registry.start("local_summarize", lambda: release.wait(5) and "x")
    threading.Timer(0.1, release.set).start()
    clock_start = time.monotonic()
    fresh_registry.wait(job, 20)
    assert time.monotonic() - clock_start < 5.0 and job.state == jobs.STATE_DONE


def test_a_finished_job_expires_after_its_ttl():
    """REQ-087: 30 minutes after it ends. Control: pruning by `started` instead of `finished`
    forgets the job that ran for 10 minutes before its 30 minutes are up."""
    now = [1000.0]
    registry = jobs.Registry(clock=lambda: now[0])
    release = threading.Event()
    job = registry.start("local_summarize", lambda: release.wait(5) and "x")
    now[0] += 600  # it runs for 10 minutes
    release.set()
    job.thread.join(5)
    assert registry.get(job.id) is job
    now[0] += jobs.JOB_TTL_S - 1
    assert registry.get(job.id) is job
    now[0] += 1
    assert registry.get(job.id) is None


def test_cancel_stops_the_thread_and_logs_once(fresh_registry):
    """REQ-086: cancelling stops the job at its next stopping point and frees its place."""
    stopped: list[cancellation.Token] = []

    def work() -> str:
        while True:
            cancellation.checkpoint()
            time.sleep(0.01)

    job = fresh_registry.start("local_summarize", work, on_stopped=stopped.append)
    assert fresh_registry.cancel(job.id) is job
    assert not job.thread.is_alive()
    assert job.state == jobs.STATE_CANCELLED
    assert len(stopped) == 1 and stopped[0].reason == jobs.REASON_JOB_CANCEL
    assert fresh_registry.active() == []


def test_the_daemon_budget_stops_a_job(fresh_registry):
    def work() -> str:
        while True:
            cancellation.checkpoint()
            time.sleep(0.01)

    job = fresh_registry.start("local_summarize", work, deadline_s=0.1)
    job.thread.join(5)
    assert job.state == jobs.STATE_CANCELLED and job.token.reason == cancellation.REASON_DEADLINE


def test_running_jobs_are_capped():
    registry = jobs.Registry(max_active=1)
    release = threading.Event()
    try:
        registry.start("local_summarize", lambda: release.wait(5))
        with pytest.raises(jobs.TooManyJobs):
            registry.start("local_summarize", lambda: None)
    finally:
        release.set()
        registry.shutdown()


def test_a_job_runs_under_its_own_token_and_id(fresh_registry):
    seen: dict = {}

    def work() -> str:
        seen["token"] = cancellation.current()
        seen["job"] = jobs.current_job_id()
        return "ok"

    job = fresh_registry.start("local_summarize", work)
    job.thread.join(5)
    assert seen["token"] is job.token and seen["job"] == job.id
    assert jobs.current_job_id() is None


# --- The tool --------------------------------------------------------------------------------


def _answer(text: str) -> dict:
    assert not text.startswith(server.ERROR_PREFIX), text
    return json.loads(text)


def _backend(monkeypatch, side_effect=None) -> None:
    monkeypatch.setattr(config, "BASE_URL", BASE)
    monkeypatch.setattr(config, "FALLBACK", False)
    ok = httpx2.Response(
        200,
        json={
            "choices": [{"message": {"content": "A short summary."}, "finish_reason": "stop"}],
            "usage": {"prompt_tokens": 5, "completion_tokens": 5},
        },
    )
    backend_mock.post(f"{BASE}/chat/completions").mock(
        return_value=ok, side_effect=side_effect(ok) if side_effect else None
    )


@backend_mock.mock
def test_a_job_writes_one_row_for_any_number_of_checks(monkeypatch, tmp_path):
    """REQ-087. Control: logging each `status` (a `_log_event` in `local_job`) gives 4 rows."""
    _backend(monkeypatch)
    source = tmp_path / "notes.md"
    source.write_text("Some notes about the release.\n" * 20, encoding="utf-8")
    started = _answer(
        server.local_job("start", tool="local_summarize", arguments={"path": str(source)})
    )
    assert started["state"] == jobs.STATE_RUNNING and started["tool"] == "local_summarize"
    answers = [_answer(server.local_job("status", job_id=started["job_id"])) for _ in range(3)]
    assert answers[-1]["state"] == jobs.STATE_DONE
    assert "A short summary." in answers[-1]["result"]
    rows = _rows()
    assert len(rows) == 1
    assert rows[0]["tool"] == "local_summarize" and rows[0]["job"] == started["job_id"]
    assert rows[0]["source"] == "path" and rows[0]["ok"] is True


@pytest.mark.real_io
@backend_mock.mock
def test_a_cancelled_job_writes_one_cancelled_row(monkeypatch, tmp_path):
    release = threading.Event()

    def blocked(ok):
        def send(_request):
            release.wait(10)
            return ok

        return send

    _backend(monkeypatch, blocked)
    source = tmp_path / "notes.md"
    source.write_text("Some notes.\n" * 20, encoding="utf-8")
    try:
        started = _answer(
            server.local_job("start", tool="local_summarize", arguments={"path": str(source)})
        )
        job = jobs.REGISTRY.get(started["job_id"])
        _until(lambda: job.token.entry is not None)
        # The panel's chip: the in-flight entry says which job runs it.
        assert [e.get("job") for e in server.inflight_snapshot()] == [started["job_id"]]
        running = _answer(server.local_job("status", job_id=started["job_id"], wait_s=0))
        assert running["state"] == jobs.STATE_RUNNING and running["progress"]
        cancelled = _answer(server.local_job("cancel", job_id=started["job_id"]))
        assert cancelled["state"] == jobs.STATE_CANCELLED
        assert not job.thread.is_alive()
    finally:
        release.set()
    rows = _rows()
    assert len(rows) == 1
    assert rows[0]["error"] == "cancelled" and rows[0]["cancel_reason"] == jobs.REASON_JOB_CANCEL
    assert rows[0]["job"] == started["job_id"]


@pytest.mark.parametrize(
    ("tool", "arguments"),
    [
        ("local_boilerplate", {"spec": "x", "language": "python", "target": "/tmp/x.py"}),
        ("local_summarize", {"text": "x", "target": "/tmp/out.md"}),
        ("local_classify", {"text": "x", "labels": ["a", "b"]}),
        ("local_job", {"action": "status"}),
        ("local_status", {}),
        (None, {}),
    ],
)
def test_tools_that_write_target_and_tools_without_path_are_refused(tool, arguments):
    """REQ-087. Control: allowing every registered tool lets `local_boilerplate` start."""
    answer = server.local_job("start", tool=tool, arguments=arguments)
    assert answer.startswith(server.ERROR_PREFIX)
    assert jobs.REGISTRY.active() == [] and _rows() == []


def test_the_job_tools_are_the_read_tools_with_path():
    assert sorted(server._job_tools()) == [
        "local_commit_msg",
        "local_describe_image",
        "local_explain_code",
        "local_extract",
        "local_lint_summary",
        "local_summarize",
        "local_translate",
    ]


def test_invalid_arguments_say_where_and_not_what():
    answer = server.local_job(
        "start", tool="local_summarize", arguments={"max_words": "secret words"}
    )
    assert answer.startswith(server.ERROR_PREFIX) and "max_words" in answer
    assert "secret" not in answer


def test_a_job_does_not_start_with_delegation_switched_off(monkeypatch):
    """T25/T92: the switch's gate. Control: removing `_delegation_off_text` from `_job_start`
    starts the job."""
    monkeypatch.setattr(switch, "off_reason", lambda _client=None: switch.REASON_SWITCH)
    answer = server.local_job("start", tool="local_summarize", arguments={"text": "x"})
    assert answer.startswith(server.ERROR_PREFIX)
    assert jobs.REGISTRY.active() == [] and _rows() == []


def test_unknown_action_missing_and_unknown_ids_are_errors():
    assert server.local_job("run").startswith(server.ERROR_PREFIX)
    assert server.local_job("status").startswith(server.ERROR_PREFIX)
    assert server.local_job("status", job_id="j-nope").startswith(server.ERROR_PREFIX)
    assert server.local_job("cancel", job_id="j-nope").startswith(server.ERROR_PREFIX)


@pytest.mark.parametrize("lang", ["es", "en"])
def test_the_job_messages_exist_in_both_catalogs(lang):
    catalog = i18n.catalog(lang)
    keys = [k for k in i18n.catalog("es") if k.startswith("mcp.job.")]
    assert keys and all(k in catalog for k in keys)


# --- Every surface that lists the tools ------------------------------------------------------


def _registered() -> set[str]:
    return {t.name for t in asyncio.run(server.mcp.list_tools())}


def _skill_tools(name: str) -> set[str]:
    path = install.resources_dir() / "skills" / install.SKILL_NAME / name
    return {tool for tool, _what in agents.tool_catalog(path)}


def test_every_surface_that_lists_the_tools_lists_the_same_ones():
    """Counted by the program, not by eye: titles, the panel's and the tools' catalogs in both
    languages, both skill tables and the wiki's tool page. Control: deleting the `local_job` row
    of `SKILL.en.md` fails the comparison for that surface."""
    names = _registered()
    assert "local_job" in names
    wiki = (ROOT / "docs" / "wiki" / "Tools.md").read_text(encoding="utf-8")
    surfaces = {
        "TOOL_TITLES": set(server.TOOL_TITLES),
        "SKILL.md": _skill_tools("SKILL.md"),
        "SKILL.en.md": _skill_tools("SKILL.en.md"),
        "Tools.md": set(re.findall(r"^## `(local_\w+)`", wiki, re.MULTILINE)),
    }
    for lang in ("es", "en"):
        catalog = i18n.catalog(lang)
        surfaces[f"panel.json ({lang})"] = {
            k.removeprefix("panel.tool.") for k in catalog if k.startswith("panel.tool.local_")
        }
        surfaces[f"tools.json ({lang})"] = {
            k.removeprefix("tools.").removesuffix(".summary")
            for k in catalog
            if k.startswith("tools.local_") and k.endswith(".summary")
        }
    wrong = {
        surface: sorted(found ^ names) for surface, found in surfaces.items() if found != names
    }
    assert wrong == {}, wrong
