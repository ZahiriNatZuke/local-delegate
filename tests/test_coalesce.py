"""Identical delegations in flight share one piece of work (REQ-098, T75)."""

from __future__ import annotations

import json
import os
import threading
import time
from pathlib import Path
from typing import Any

import pytest

from local_delegate import attribution, cancellation, clients, coalesce, config, jobs, server

JOIN_S = 5.0


class Work:
    """A piece of work that blocks until released and counts how many times it ran."""

    def __init__(self, result: Any = "summary", error: BaseException | None = None) -> None:
        self.release = threading.Event()
        self.started = threading.Event()
        self.runs = 0
        self.stopped = False
        self.result = result
        self.error = error

    def __call__(self) -> Any:
        self.runs += 1
        self.started.set()
        token = cancellation.current()
        token.entry = {"tool": "local_summarize", "model": "m", "source": "path", "chars_in": 900}
        token.attempts.append("attempt")
        token.turn_wait_ms = 4000
        try:
            while not self.release.wait(0.01):
                cancellation.checkpoint()
        except cancellation.CallCancelled:
            self.stopped = True
            raise
        if self.error is not None:
            raise self.error
        return self.result


class Call:
    """A caller in its own thread, with its own cancellation token (as `tools/call` gives it)."""

    def __init__(self, run: Any) -> None:
        self.token = cancellation.Token("local_summarize")
        self.result: Any = None
        self.error: BaseException | None = None
        self._run = run
        self.thread = threading.Thread(target=self._body, daemon=True)

    def _body(self) -> None:
        cancellation._CURRENT.set(self.token)
        try:
            self.result = self._run()
        except (Exception, KeyboardInterrupt, SystemExit) as exc:
            self.error = exc

    def start(self) -> Call:
        self.thread.start()
        return self

    def join(self) -> None:
        self.thread.join(JOIN_S)
        assert not self.thread.is_alive(), "a caller hung"


def _wait_for(predicate: Any) -> None:
    """Polls `predicate` a bounded number of times: a cap on tries, not on a clock."""
    for _ in range(500):
        if predicate():
            return
        time.sleep(0.01)
    raise AssertionError("the condition never held")


def _two_callers(registry: coalesce.Registry, work: Work, joined: list) -> tuple[Call, Call]:
    def run() -> Any:
        return registry.run("k", "local_summarize", work, lambda *a: joined.append(a))

    first = Call(run).start()
    work.started.wait(JOIN_S)
    second = Call(run).start()
    # Either the second caller joined, or (without the union) it started a work of its own: so
    # the positive control fails on `runs == 1`, not on this wait.
    _wait_for(lambda: work.runs == 2 or len(getattr(registry.flight("k"), "callers", ())) == 2)
    return first, second


def _join_all(registry: coalesce.Registry, *calls: Call) -> None:
    for call in calls:
        call.join()
    for flight_thread in _threads:
        flight_thread.join(JOIN_S)
        assert not flight_thread.is_alive()
    assert registry.in_flight() == 0


_threads: list[threading.Thread] = []


@pytest.fixture(autouse=True)
def track_threads(monkeypatch):
    """Every shared-work thread is joined at the end of its test: none is left hanging."""
    _threads.clear()
    real = coalesce.Registry._start

    def start(self, flight, work):
        real(self, flight, work)
        _threads.append(flight.thread)

    monkeypatch.setattr(coalesce.Registry, "_start", start)
    yield
    for each in _threads:
        each.join(JOIN_S)
        assert not each.is_alive()


def test_identical_calls_in_flight_share_one_work():
    """Positive control: without the union the work runs twice and `runs == 1` fails."""
    registry, work, joined = coalesce.Registry(), Work(), []
    first, second = _two_callers(registry, work, joined)
    work.release.set()
    _join_all(registry, first, second)
    assert work.runs == 1
    assert first.result == second.result == "summary"
    # One row for the work (the owner adds none), one `coalesced` row for the other caller.
    assert len(joined) == 1
    result, entry, elapsed = joined[0]
    assert result == "summary" and entry["chars_in"] == 900 and elapsed >= 0
    # The notice of a long turn wait reaches both: the wait was the work's.
    assert first.token.turn_wait_ms == second.token.turn_wait_ms == 4000


def test_a_call_after_the_work_ended_runs_again():
    registry, work = coalesce.Registry(), Work()
    work.release.set()
    for _ in range(2):
        call = Call(lambda: registry.run("k", "local_summarize", work)).start()
        _join_all(registry, call)
        assert call.result == "summary"
    assert work.runs == 2


def test_cancelling_one_caller_does_not_cancel_the_work_another_waits_for():
    registry, work, joined = coalesce.Registry(), Work(), []
    first, second = _two_callers(registry, work, joined)
    first.token.cancel(cancellation.REASON_NOTIFICATION)
    first.join()
    assert isinstance(first.error, cancellation.CallCancelled)
    assert first.token.observed
    # It left early: its cancelled row counts no backend work.
    assert getattr(first.token, "coalesced", False) is True
    assert not work.stopped
    work.release.set()
    _join_all(registry, second)
    assert second.result == "summary" and work.runs == 1 and not work.stopped
    # The one still waiting owns the work's own row: no extra row.
    assert joined == []


def test_the_last_caller_to_leave_cancels_the_work_and_carries_its_measurements():
    registry, work, joined = coalesce.Registry(), Work(), []
    first, second = _two_callers(registry, work, joined)
    first.token.cancel(cancellation.REASON_NOTIFICATION)
    first.join()
    second.token.cancel(cancellation.REASON_DISCONNECT)
    _join_all(registry, second)
    assert work.stopped, "the work was not cancelled"
    assert isinstance(second.error, cancellation.CallCancelled)
    assert not getattr(second.token, "coalesced", False)
    assert second.token.attempts == ["attempt"]
    assert second.token.entry["chars_in"] == 900
    assert second.token.turn_wait_ms == 4000


def test_a_failure_reaches_every_caller():
    boom = RuntimeError("backend down")
    registry, work, joined = coalesce.Registry(), Work(error=boom), []
    first, second = _two_callers(registry, work, joined)
    work.release.set()
    _join_all(registry, first, second)
    assert first.error is boom and second.error is boom
    assert work.runs == 1 and joined == []
    # The owner carries the work's measurements; the other one is `coalesced`.
    assert not getattr(first.token, "coalesced", False)
    assert first.token.attempts == ["attempt"]
    assert getattr(second.token, "coalesced", False) is True


def test_an_error_text_reaches_every_caller():
    registry, work, joined = coalesce.Registry(), Work(result=server.ERROR_PREFIX + "x"), []
    first, second = _two_callers(registry, work, joined)
    work.release.set()
    _join_all(registry, first, second)
    assert first.result == second.result == server.ERROR_PREFIX + "x"
    assert len(joined) == 1


def test_call_key(tmp_path):
    source = tmp_path / "a.md"
    source.write_text("one", encoding="utf-8")
    key = coalesce.call_key("local_summarize", {"path": str(source), "max_words": 150})
    assert key is not None
    assert key == coalesce.call_key("local_summarize", {"max_words": 150, "path": str(source)})
    assert key != coalesce.call_key("local_summarize", {"path": str(source), "max_words": 100})
    assert key != coalesce.call_key("local_extract", {"path": str(source), "max_words": 150})
    # The same name with other content is another call.
    source.write_text("one and two", encoding="utf-8")
    stat = source.stat()
    os.utime(source, ns=(stat.st_atime_ns, stat.st_mtime_ns + 10_000_000))
    assert key != coalesce.call_key("local_summarize", {"path": str(source), "max_words": 150})
    # Out: a missing file, the tools that write, and any output with `target`.
    assert coalesce.call_key("local_summarize", {"path": str(tmp_path / "no")}) is None
    assert coalesce.call_key("local_boilerplate", {"spec": "x"}) is None
    assert coalesce.call_key("local_translate", {"text": "x", "target": "out.md"}) is None
    assert coalesce.call_key("local_classify", {"text": "x", "labels": ["a"]}) is not None


def _rows(log: Path) -> list[dict]:
    return [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()]


@pytest.fixture
def temp_log(tmp_path, monkeypatch):
    log = tmp_path / "usage-t75.jsonl"
    monkeypatch.setenv("LOCAL_DELEGATE_LOG", str(log))
    monkeypatch.setattr(config, "LOG_ROTATION_ENABLED", False)
    monkeypatch.setattr(config, "USAGE_LOG", log)
    return log


def test_tool_wrapper_writes_one_coalesced_row_with_no_double_saving(
    tmp_path, temp_log, monkeypatch
):
    registry = coalesce.Registry()
    monkeypatch.setattr(coalesce, "REGISTRY", registry)
    source = tmp_path / "doc.md"
    source.write_text("x" * 900, encoding="utf-8")
    work = Work()

    def tool(path: str, max_words: int = 150) -> str:
        result = work()
        server._log_event(
            tool="local_summarize",
            model="m",
            source="path",
            chars_in=900,
            chars_out=len(result),
            latency_ms=10,
            ok=True,
            path=path,
        )
        return result

    wrapped = server._with_coalescing("local_summarize", tool)
    calls = [Call(lambda: wrapped(path=str(source))) for _ in range(2)]
    calls[0].start()
    work.started.wait(JOIN_S)
    calls[1].start()
    _wait_for(
        lambda: (
            registry.in_flight() == 1 and len(next(iter(registry._flights.values())).callers) == 2
        )
    )
    work.release.set()
    _join_all(registry, *calls)
    assert [c.result for c in calls] == ["summary", "summary"]
    rows = _rows(temp_log)
    assert len(rows) == 2
    joined = [r for r in rows if r.get("coalesced")]
    assert len(joined) == 1
    assert joined[0]["path"] == str(source) and joined[0]["ok"] is True
    accounts = [server._accounting(r) for r in rows]
    assert sum(a["backend_calls"] for a in accounts) == 1
    assert [a["chars_saved_text"] for a in accounts if a["chars_saved_text"]] == [900]
    assert attribution.exclusion_reason(joined[0]) == attribution.COALESCED
    assert all(attribution.exclusion_reason(r) is None for r in rows if not r.get("coalesced"))


def test_a_direct_call_without_token_runs_on_its_own():
    runs = []
    wrapped = server._with_coalescing("local_summarize", lambda **kw: runs.append(kw) or "ok")
    assert cancellation.current() is None
    assert wrapped(text="a") == "ok" and wrapped(text="a") == "ok"
    assert len(runs) == 2


def test_cancelled_row_of_a_caller_that_left_counts_no_backend_work(temp_log):
    token = cancellation.Token("local_summarize")
    token.entry = {"tool": "local_summarize", "model": "m", "source": "path", "chars_in": 900}
    token.reason = cancellation.REASON_NOTIFICATION
    token.coalesced = True
    server._log_cancelled(token)
    (row,) = _rows(temp_log)
    assert row["coalesced"] is True and row["ok"] is False
    assert server._accounting(row)["backend_calls"] == 0


def test_registered_tools_are_wrapped_except_the_excluded():
    tools = {t.name: t for t in server.mcp._tool_manager.list_tools()}

    def chain(fn: Any) -> list:
        out = []
        while fn is not None:
            out.append(fn)
            fn = getattr(fn, "__wrapped__", None)
        return out

    for name in ("local_summarize", "local_extract", "local_explain_code", "local_classify"):
        assert any(getattr(f, "__coalesced__", False) for f in chain(tools[name].fn)), name
    for name in coalesce.EXCLUDED_TOOLS:
        assert not any(getattr(f, "__coalesced__", False) for f in chain(tools[name].fn)), name


def test_the_work_row_is_attributed_to_the_caller_that_still_waits():
    """T75: A starts, B joins, A leaves: the work's attribution is B's, not A's."""
    registry, joined = coalesce.Registry(), []
    seen: dict[str, Any] = {}

    class Attributed(Work):
        def __call__(self) -> Any:
            try:
                return super().__call__()
            finally:
                seen["who"] = (
                    clients.current_client(),
                    clients.current_tool_use_id(),
                    jobs.current_job_id(),
                )

    work = Attributed()

    def as_caller(name: str) -> Any:
        def run() -> Any:
            clients._CURRENT_CLIENT.set(name)
            clients._CURRENT_TOOL_USE_ID.set(f"call-{name}")
            jobs._CURRENT_JOB.set(f"job-{name}")
            return registry.run("k", "local_summarize", work, lambda *a: joined.append(a))

        return run

    first = Call(as_caller("A")).start()
    work.started.wait(JOIN_S)
    second = Call(as_caller("B")).start()
    _wait_for(lambda: len(getattr(registry.flight("k"), "callers", ())) == 2)
    first.token.cancel(cancellation.REASON_NOTIFICATION)
    first.join()
    work.release.set()
    _join_all(registry, second)
    assert seen["who"] == ("B", "call-B", "job-B")


def test_the_work_row_keeps_the_first_caller_attribution_while_it_still_waits():
    registry, joined = coalesce.Registry(), []
    seen: dict[str, Any] = {}

    class Attributed(Work):
        def __call__(self) -> Any:
            try:
                return super().__call__()
            finally:
                seen["who"] = clients.current_tool_use_id()

    work = Attributed()

    def as_caller(name: str) -> Any:
        def run() -> Any:
            clients._CURRENT_TOOL_USE_ID.set(f"call-{name}")
            return registry.run("k", "local_summarize", work, lambda *a: joined.append(a))

        return run

    first = Call(as_caller("A")).start()
    work.started.wait(JOIN_S)
    second = Call(as_caller("B")).start()
    _wait_for(lambda: len(getattr(registry.flight("k"), "callers", ())) == 2)
    work.release.set()
    _join_all(registry, first, second)
    assert seen["who"] == "call-A"


def test_t37_calls_of_clients_with_another_delegation_switch_do_not_share_a_flight(
    tmp_path, temp_log, monkeypatch
):
    """T37: the same call from a client with the plugin off and from one with it on."""
    registry = coalesce.Registry()
    monkeypatch.setattr(coalesce, "REGISTRY", registry)
    source = tmp_path / "doc.md"
    source.write_text("x" * 900, encoding="utf-8")
    work = Work()
    mine = threading.local()
    monkeypatch.setattr(server, "_delegation_off_text", lambda: getattr(mine, "off", None))

    def tool(path: str) -> str:
        return work()

    wrapped = server._with_coalescing("local_summarize", tool)

    def off_call() -> Any:
        mine.off = "plugin disabled"
        return wrapped(path=str(source))

    first = Call(lambda: wrapped(path=str(source))).start()
    work.started.wait(JOIN_S)
    second = Call(off_call).start()
    _wait_for(lambda: registry.in_flight() == 2)  # not joined to the flight of the other client
    work.release.set()
    _join_all(registry, first, second)
    assert work.runs == 2
    assert coalesce.call_key("local_summarize", {"a": 1}) != coalesce.call_key(
        "local_summarize", {"a": 1}, variant="off"
    )
