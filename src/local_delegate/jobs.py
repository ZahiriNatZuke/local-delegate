"""Background jobs for the read tools (REQ-086, REQ-087; decision «Forma de los trabajos», option 1).

One tool, `local_job`, with `action` = `start|status|cancel` (`server.local_job`). This module holds
the jobs behind it, with no MCP in it:

- `start` validates nothing about the tool (the server does) and runs `run()` in its own thread,
  under its own `cancellation.Token`: the same stopping points, turn (`turn.py`) and slot as a
  direct call, so a cancelled job releases its turn and slot through the `finally` of always.
- The thread runs in a copy of the context of the call that started it (the client, its
  `tool_use_id` for the attribution), with three changes: the job's token, no request context for
  `questions.ask` (nobody waits to be asked: the start call already answered) and `current_job_id`,
  which `server._log_event` writes as `job` on the row.
- One usage row per job (REQ-087): the tool writes its own rows as on a direct call; `status` and
  `cancel` write none. A job stopped at a stopping point, or by an exception after its operation
  started, is logged by `on_stopped(token)` (the middleware's `_log_cancelled` / `_log_aborted`).
- A finished job lives `ttl_s` (30 minutes) and is then forgotten; a running one ends by itself
  at the latest at the daemon's own budget (`deadline_s`, `config.CALL_MAX_S`).
- `wait` blocks `MAX_WAIT_S` (20 s) at most, under the 300 s idle cut of the client that asks.
"""

from __future__ import annotations

import contextvars
import secrets
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from . import cancellation, clients, questions

#: How long a finished job keeps its result (REQ-087).
JOB_TTL_S = 30 * 60
#: The longest a `status` waits for the job to finish (REQ-086).
MAX_WAIT_S = 20.0
#: Jobs running at once; the next `start` is refused until one ends.
MAX_ACTIVE = 8
#: How long `cancel` waits for the job's thread to leave its turn and slot before answering.
CANCEL_JOIN_S = 5.0
#: The `cancel_reason` of a job stopped by `local_job(action="cancel")`.
REASON_JOB_CANCEL = "job_cancel"

STATE_RUNNING = "running"
STATE_DONE = "done"
STATE_FAILED = "failed"
STATE_CANCELLED = "cancelled"

_CURRENT_JOB: contextvars.ContextVar[str | None] = contextvars.ContextVar(
    "local_delegate_job_id", default=None
)


def current_job_id() -> str | None:
    """The id of the job whose thread is running, or `None` outside a job."""
    return clients.attributed("job", _CURRENT_JOB.get())


@dataclass
class Job:
    """One background run of a read tool."""

    id: str
    tool: str
    token: cancellation.Token
    started: float
    done: threading.Event = field(default_factory=threading.Event)
    state: str = STATE_RUNNING
    result: Any = None
    error: str | None = None
    finished: float | None = None
    thread: threading.Thread | None = None
    timer: threading.Timer | None = None
    #: Woken when the job finishes (`Registry.wait`); taken under the registry's lock.
    waiters: list[Callable[[], None]] = field(default_factory=list)

    def elapsed_s(self, now: float) -> float:
        end = self.finished if self.finished is not None else now
        return round(max(0.0, end - self.started), 1)


class TooManyJobs(Exception):
    """`MAX_ACTIVE` jobs are running already."""


def _failure_text(exc: BaseException) -> str:
    """What the caller reads of a failed job: a `ToolError` says it itself (it is written for the
    caller); anything else only by its type, since its message may carry the input."""
    from mcp.server.mcpserver.exceptions import ToolError

    if isinstance(exc, ToolError):
        return str(exc)
    return type(exc).__name__


class Registry:
    """The jobs of this process. Thread-safe; every access forgets the expired ones."""

    def __init__(
        self,
        *,
        ttl_s: float = JOB_TTL_S,
        max_active: int = MAX_ACTIVE,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.ttl_s = ttl_s
        self.max_active = max_active
        self._clock = clock
        self._lock = threading.Lock()
        self._jobs: dict[str, Job] = {}

    def _prune(self) -> None:
        now = self._clock()
        for job_id, job in list(self._jobs.items()):
            if job.finished is not None and now - job.finished >= self.ttl_s:
                del self._jobs[job_id]

    def start(
        self,
        tool: str,
        run: Callable[[], Any],
        *,
        deadline_s: float = 0.0,
        on_stopped: Callable[[cancellation.Token], None] | None = None,
        on_failed: Callable[[cancellation.Token], None] | None = None,
    ) -> Job:
        """Starts `run()` in its own thread and returns the job at once. Raises `TooManyJobs`."""
        with self._lock:
            self._prune()
            active = sum(1 for j in self._jobs.values() if j.finished is None)
            if active >= self.max_active:
                raise TooManyJobs
            job_id = "j-" + secrets.token_hex(4)
            while job_id in self._jobs:
                job_id = "j-" + secrets.token_hex(4)
            token = cancellation.Token(tool)
            token.deadline_s = max(0.0, float(deadline_s))
            job = Job(id=job_id, tool=tool, token=token, started=self._clock())
            self._jobs[job_id] = job
        context = contextvars.copy_context()

        def body() -> None:
            # The job's own token: a module-private name of `cancellation`, the one its
            # middleware sets for a direct call (`cancellation.current()` reads it).
            cancellation._CURRENT.set(token)
            questions.CURRENT_CTX.set(None)
            _CURRENT_JOB.set(job_id)
            state, result, error = STATE_FAILED, None, None
            try:
                result = run()
                state = STATE_DONE
            except cancellation.CallCancelled as exc:
                state = STATE_CANCELLED
                error = str(exc) or (token.reason or cancellation.REASON_ABORTED)
            except Exception as exc:
                error = _failure_text(exc)
            finally:
                if job.timer is not None:
                    job.timer.cancel()
                try:
                    if token.observed and on_stopped is not None:
                        on_stopped(token)
                    elif token.failure is not None and on_failed is not None:
                        on_failed(token)
                except Exception:
                    pass  # logging is best-effort; it never changes the job's answer
                with self._lock:
                    job.state, job.result, job.error = state, result, error
                    job.finished = self._clock()
                    waiters, job.waiters = job.waiters, []
                job.done.set()
                for wake in waiters:
                    wake()

        if token.deadline_s > 0:
            job.timer = threading.Timer(
                token.deadline_s, token.cancel, args=(cancellation.REASON_DEADLINE,)
            )
            job.timer.daemon = True
            job.timer.start()
        job.thread = threading.Thread(
            target=context.run, args=(body,), name=f"local-delegate-job-{job_id}", daemon=True
        )
        job.thread.start()
        return job

    def get(self, job_id: str) -> Job | None:
        with self._lock:
            self._prune()
            return self._jobs.get(job_id)

    def wait(self, job: Job, wait_s: float) -> None:
        """Waits up to `min(wait_s, MAX_WAIT_S)` for `job` to finish; returns early if the call
        that waits is cancelled (its own token, set by the middleware)."""
        limit = min(max(0.0, float(wait_s)), MAX_WAIT_S)
        if limit <= 0 or job.done.is_set():
            return
        own = cancellation.current()
        wake = threading.Event()
        with self._lock:
            if job.finished is not None:
                return
            job.waiters.append(wake.set)
        remove_own = own.on_cancel(wake.set) if own is not None else (lambda: None)
        try:
            wake.wait(limit)
        finally:
            remove_own()
            with self._lock:
                if wake.set in job.waiters:
                    job.waiters.remove(wake.set)

    def cancel(self, job_id: str, *, join_s: float = CANCEL_JOIN_S) -> Job | None:
        """Cancels the job (a no-op if it ended) and waits up to `join_s` for its thread, so the
        turn and the slot are free when the answer arrives. `None` if there is no such job."""
        job = self.get(job_id)
        if job is None:
            return None
        if not job.done.is_set():
            job.token.cancel(REASON_JOB_CANCEL)
            if job.thread is not None:
                job.thread.join(join_s)
        return job

    def active(self) -> list[Job]:
        with self._lock:
            return [j for j in self._jobs.values() if j.finished is None]

    def shutdown(self, join_s: float = CANCEL_JOIN_S) -> None:
        """Cancels every running job and waits for its thread (tests, process end)."""
        with self._lock:
            running = [j for j in self._jobs.values() if j.finished is None]
        for job in running:
            job.token.cancel(REASON_JOB_CANCEL)
        deadline = time.monotonic() + join_s
        for job in running:
            if job.timer is not None:
                job.timer.cancel()
            if job.thread is not None:
                job.thread.join(max(0.0, deadline - time.monotonic()))


def snapshot(job: Job, *, now: float | None = None) -> dict[str, Any]:
    """The job as `local_job` answers it: id, tool, state, time and, by state, the progress of
    the running call (`progress` and `inflight`, from its token), its result or its error."""
    current = time.monotonic() if now is None else now
    out: dict[str, Any] = {
        "job_id": job.id,
        "tool": job.tool,
        "state": job.state,
        "elapsed_s": job.elapsed_s(current),
    }
    if job.state == STATE_RUNNING:
        out["progress"] = job.token.progress_message()
        out["inflight"] = dict(job.token.status)
    elif job.state == STATE_DONE:
        out["result"] = job.result
    else:
        out["error"] = job.error
    return out


#: The registry of the process (the daemon's, when the daemon serves the tools).
REGISTRY = Registry()
