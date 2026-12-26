"""Identical delegations in flight share one piece of work (REQ-098; decision «Coalescencia», option 1).

The measurement of T74 (`evidence/coalescible.md`) found 38 overlapping runs of identical calls in
the real log, 31 of them with the same `path`: past the decision's bar of 3, so it is built.

- **Identical** (`call_key`): the same tool, the same arguments and, for `path`, the same file as
  the operating system sees it now (resolved path, size and modification time). `local_boilerplate`
  and any call with a `target` write to the caller's disk and never join; a call without a
  cancellation token (CLI, hooks, tests that call the function) does not either.
- **One piece of work** (`Registry.run`): the first call starts the work in its own thread, under a
  token of its own (the shared token); an identical call that arrives while it runs waits for the
  same result. Every caller, the first one included, only waits.
- **Cancellation**: a caller whose own token is cancelled leaves; the work goes on while another
  caller waits. Only the last one to leave cancels the shared token, and the work stops at its next
  stopping point (`cancellation.checkpoint`), releasing its turn and slot as always.
- **Failure**: an exception of the work reaches every caller that still waits; a result that is an
  error text is a result like any other, and every caller gets it too.
- **Usage rows, with no double saving**: the work writes its own row, as a direct call does; it
  stands for the *owner*, the first caller still waiting when the work ends. Each other caller
  writes one row of its own through `on_joined`, which the server marks `coalesced: true`: no
  backend call, no local tokens and no saving (`server._accounting`). A caller that leaves early
  is marked `coalesced` on its token, so its cancelled row counts no backend work either; the last
  one to leave carries the work's measurements (its waits and its backend calls), because the
  cancelled work never writes a row of its own. A failure goes the same way: the owner carries the
  work's failure and measurements, the others are `coalesced`.
"""

from __future__ import annotations

import contextvars
import hashlib
import json
import os
import threading
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from typing import Any

from . import cancellation, clients, jobs

#: Tools that never join: they write to the caller's disk, or they are not a delegation.
EXCLUDED_TOOLS = frozenset({"local_boilerplate", "local_job", "local_status"})
#: An argument that makes a call write its output to the caller's disk.
OUTPUT_ARGUMENT = "target"
#: Arguments that name a file the tool reads: their fingerprint goes into the key.
PATH_ARGUMENTS = ("path",)
#: How often a waiting caller looks at its own token when nothing wakes it.
POLL_S = cancellation.POLL_S

#: How a cancelled caller left its flight (`Registry._leave`).
LEFT = "left"
LAST = "last"
DONE = "done"


def _file_fingerprint(value: str) -> list[Any] | None:
    """The file behind `value` as the system sees it now, or `None` if it cannot be read."""
    try:
        real = os.path.realpath(value)
        info = os.stat(real)
    except (OSError, ValueError):
        return None
    return [os.path.normcase(real), info.st_size, info.st_mtime_ns]


def call_key(tool: str, arguments: Mapping[str, Any], variant: str | None = None) -> str | None:
    """The key of an identical call, or `None` when this call must run on its own.

    `variant` (T37) is what the same arguments answer differently for this caller: the answer of
    a delegation switched off for its client. A caller with another variant never shares a flight.
    """
    if tool in EXCLUDED_TOOLS or arguments.get(OUTPUT_ARGUMENT) is not None:
        return None
    files: dict[str, Any] = {}
    for name in PATH_ARGUMENTS:
        value = arguments.get(name)
        if value is None:
            continue
        if not isinstance(value, str):
            return None
        fingerprint = _file_fingerprint(value)
        if fingerprint is None:
            return None  # the tool says what is wrong with the path; nothing to share
        files[name] = fingerprint
    try:
        parts: list[Any] = [tool, dict(arguments), files]
        if variant is not None:
            parts.append(variant)
        raw = json.dumps(parts, sort_keys=True, ensure_ascii=False, default=repr)
    except (TypeError, ValueError):
        return None
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


@dataclass(eq=False)
class Caller:
    """One call waiting for a flight."""

    token: cancellation.Token | None
    wake: threading.Event = field(default_factory=threading.Event)
    started: float = field(default_factory=time.monotonic)
    left: bool = False
    #: who asked, taken in the caller's own thread (T75): the work's row is attributed to the owner
    attribution: dict[str, str | None] = field(default_factory=dict)


@dataclass(eq=False)
class Flight:
    """One piece of work in flight and the calls that wait for it."""

    key: str
    token: cancellation.Token
    callers: list[Caller] = field(default_factory=list)
    done: threading.Event = field(default_factory=threading.Event)
    result: Any = None
    error: BaseException | None = None
    owner: Caller | None = None
    thread: threading.Thread | None = None

    def waiting(self) -> list[Caller]:
        return [c for c in self.callers if not c.left]


#: The measurements of a stopped operation that `server._log_stopped` reads from a token.
_MEASURED = ("entry", "turn_wait_ms", "slot_wait_ms", "concurrency_trace", "role_reason")


def _carry_measurements(source: cancellation.Token, target: cancellation.Token) -> None:
    """`target` writes the row of the work measured in `source` (same `attempts` list)."""
    for name in _MEASURED:
        setattr(target, name, getattr(source, name, None))
    target.attempts = source.attempts
    target.failure = source.failure


def _mark_joined(source: cancellation.Token, target: cancellation.Token) -> None:
    """`target` writes a `coalesced` row: what the call was, none of the work it did not do."""
    if target.entry is None:
        target.entry = source.entry
    target.attempts = []
    target.coalesced = True  # type: ignore[attr-defined]


class Registry:
    """The flights of this process, by `call_key`."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._flights: dict[str, Flight] = {}

    def in_flight(self) -> int:
        with self._lock:
            return len(self._flights)

    def flight(self, key: str) -> Flight | None:
        with self._lock:
            return self._flights.get(key)

    def run(
        self,
        key: str,
        tool: str,
        work: Callable[[], Any],
        on_joined: Callable[[Any, dict | None, float], None] | None = None,
    ) -> Any:
        """`work()` once for every identical call in flight; each caller gets its result.

        `on_joined(result, entry, elapsed_s)` writes the row of a caller that did not own the
        work (`coalesced`); it runs in that caller's thread, so the row carries its attribution.
        """
        token = cancellation.current()
        caller = Caller(
            token,
            attribution={
                "client": clients.current_client(),
                "tool_use_id": clients.current_tool_use_id(),
                "job": jobs.current_job_id(),
                "user": clients.current_user(),
            },
        )
        with self._lock:
            flight = self._flights.get(key)
            joined = flight is not None and not flight.done.is_set() and bool(flight.waiting())
            if not joined:
                flight = Flight(key, cancellation.Token(tool))
                self._flights[key] = flight
            assert flight is not None
            flight.callers.append(caller)
        if token is not None:
            # The progress heartbeat of every caller reads the phase of the one piece of work, and
            # its backend calls are seen live on every caller's token (`_mark_joined` drops them
            # from the row of a caller that leaves early).
            token.status = flight.token.status
            token.attempts = flight.token.attempts
        if not joined:
            self._start(flight, work)
        return self._wait(flight, caller, on_joined)

    def _start(self, flight: Flight, work: Callable[[], Any]) -> None:
        context = contextvars.copy_context()
        threadlocals = getattr(cancellation, "_anyio_threadlocals", None)
        loop_token = getattr(threadlocals, "current_token", None)

        def owner_attribution() -> dict[str, str | None] | None:
            # The row of the work is for whoever still waits; if the one that started it left,
            # it is not theirs (T75). Nobody waiting: the context's own.
            waiting = flight.waiting()
            return waiting[0].attribution if waiting else None

        def body() -> Any:
            cancellation._CURRENT.set(flight.token)
            clients.set_attribution_source(owner_attribution)
            return work()

        def run() -> None:
            if loop_token is not None and threadlocals is not None:
                # `questions.ask` goes back to the event loop from this thread (see
                # `cancellation.run_abandonable`).
                threadlocals.current_token = loop_token
            try:
                flight.result = context.run(body)
            except (Exception, KeyboardInterrupt, SystemExit) as exc:  # handed to every caller
                flight.error = exc
            finally:
                with self._lock:
                    waiting = flight.waiting()
                    flight.owner = waiting[0] if waiting else None
                    if self._flights.get(flight.key) is flight:
                        del self._flights[flight.key]
                    flight.done.set()
                    callers = list(flight.callers)
                for each in callers:
                    each.wake.set()

        flight.thread = threading.Thread(target=run, name="local-delegate-shared-work", daemon=True)
        flight.thread.start()

    def _leave(self, flight: Flight, caller: Caller) -> str:
        """`caller` stops waiting: `LEFT`, `LAST` (the work is cancelled) or `DONE` (too late)."""
        with self._lock:
            if flight.done.is_set():
                return DONE
            caller.left = True
            if flight.waiting():
                return LEFT
            if self._flights.get(flight.key) is flight:
                del self._flights[flight.key]  # a new identical call starts afresh
        assert caller.token is not None
        flight.token.cancel(caller.token.reason or cancellation.REASON_ABORTED)
        return LAST

    def _wait(
        self,
        flight: Flight,
        caller: Caller,
        on_joined: Callable[[Any, dict | None, float], None] | None,
    ) -> Any:
        token = caller.token
        remove = token.on_cancel(caller.wake.set) if token is not None else (lambda: None)
        try:
            while not flight.done.is_set():
                if token is not None and token.cancelled:
                    how = self._leave(flight, caller)
                    if how == LAST:
                        _carry_measurements(flight.token, token)
                    elif how == LEFT:
                        _mark_joined(flight.token, token)
                    if how != DONE:
                        token.check()  # raises `CallCancelled`
                if token is not None and token.entry is None:
                    # What the call is (tool, model, size), as soon as the work knows it: a job's
                    # `status` and a stopped call's row read it from the caller's own token.
                    token.entry = flight.token.entry
                caller.wake.wait(POLL_S)
                caller.wake.clear()
        finally:
            remove()
        return self._outcome(flight, caller, on_joined)

    def _outcome(
        self,
        flight: Flight,
        caller: Caller,
        on_joined: Callable[[Any, dict | None, float], None] | None,
    ) -> Any:
        token = caller.token
        owner = flight.owner is caller
        if token is not None:
            # The turn this call waited for is the work's: the notice of a long wait says so.
            token.turn_wait_ms = flight.token.turn_wait_ms
            if flight.error is not None:
                if owner:
                    _carry_measurements(flight.token, token)
                else:
                    _mark_joined(flight.token, token)
                    if flight.token.failure is not None:
                        token.failure = flight.token.failure
        if flight.error is not None:
            raise flight.error
        if not owner and on_joined is not None:
            try:
                on_joined(flight.result, flight.token.entry, time.monotonic() - caller.started)
            except Exception:
                pass  # a row is best-effort; it never changes the answer
        return flight.result


REGISTRY = Registry()
