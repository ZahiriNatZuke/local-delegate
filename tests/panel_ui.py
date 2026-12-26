"""Shared harness of the browser tests of the built panel (`test_panel_ui_*.py`).

The page is the real one, served by the real app over a temporary log. The routes that look at the
machine (backend, models, work in progress, system, hooks) are answered with fixed data; `/api/stats`
and `/api/events` are the real ones unless a test patches them.
"""

from __future__ import annotations

import contextlib
import copy
import json
import os
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta, timezone
from typing import Any
from urllib.parse import parse_qs, urlsplit

import pytest
from panel_server import PanelServer

from local_delegate import config, i18n
from local_delegate.web import metrics

pytest.importorskip("playwright.sync_api", reason="Playwright is not installed (group `ui`)")

from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import (
    Page,
    sync_playwright,
)
from playwright.sync_api import expect as _expect

#: The browser's zone of every page: a fixed offset, so the ranges are computed without tzdata.
ZONE_NAME = "America/Montevideo"
ZONE = timezone(timedelta(hours=-3))


def expect(value, *args, **kwargs):
    """Playwright's `expect`, for the tests: they take it from here, after the `importorskip` above."""
    return _expect(value, *args, **kwargs)


#: Read at import, before any fixture moves it: `conftest.py` points `LOCALAPPDATA` to a temporary
#: folder, where Playwright has no downloads and where no browser must be started.
_LOCAL_APP_DATA = os.environ.get("LOCALAPPDATA")

DESKTOP = {"width": 1440, "height": 790}
SMALL = {"width": 390, "height": 844}

#: Route of each mocked or patched answer.
ROUTES = {
    "/api/inflight": "inflight",
    "/api/backend": "backend",
    "/api/backend/stats": "backend_stats",
    "/api/status": "status",
    "/api/system": "system",
    "/api/stats": "stats",
    "/api/events": "events",
    "/api/hooks": "hooks",
}

#: What the page records about itself from the first line on.
_WATCH = """
window.__xss = [];
window.__csp = [];
document.addEventListener('securitypolicyviolation',
  e => window.__csp.push(e.violatedDirective + ' ' + e.blockedURI));
"""


def text(key: str, language: str = "es", **values: object) -> str:
    """The text of `panel.<key>` in the catalogue, with its blanks filled."""
    out = i18n.catalog(language)[f"panel.{key}"]
    for name, value in values.items():
        out = out.replace("{" + name + "}", str(value))
    return out


def grouped(number: int) -> str:
    """An integer as the Spanish panel writes it: `5.200`."""
    return f"{number:,}".replace(",", ".")


def stamp(seconds_ago: float = 0) -> str:
    return (datetime.now(UTC) - timedelta(seconds=seconds_ago)).isoformat(timespec="seconds")


def row(seconds_ago: float = 0, **fields: object) -> dict:
    """One line of the usage log that is always inside the browser's «today»."""
    midnight = datetime.now(ZONE).replace(hour=0, minute=0, second=0, microsecond=0)
    since = (datetime.now(ZONE) - midnight).total_seconds()
    base = {
        "ts": stamp(min(seconds_ago, max(since - 1, 0))),
        "tool": "local_summarize",
        "model": "gemma-test",
        "source": "path",
        "chars_in": 4000,
        "chars_out": 400,
        "tokens_in": 1000,
        "tokens_out": 100,
        "latency_ms": 1200,
        "ok": True,
        "client": "claude-code",
        "backend": "local",
    }
    return base | fields


def write_log(rows: list[dict]) -> None:
    """Rewrites the month files of the temporary log with `rows`."""
    months: dict[str, list[str]] = {}
    # The real log is appended as things happen: oldest first.
    for item in sorted(rows, key=lambda item: str(item["ts"])):
        month = str(item["ts"])[:7].replace("-", "")
        months.setdefault(month, []).append(json.dumps(item, ensure_ascii=False))
    for month, lines in months.items():
        path = config.LOG_DIR / f"usage-{month}.jsonl"
        path.write_bytes(("\n".join(lines) + "\n").encode("utf-8"))
    metrics._FILE_CACHE.clear()


def inflight_call(**fields: object) -> dict:
    base = {
        "id": "call-1",
        "tool": "local_translate",
        "model": "gemma-test",
        "chars_in": 39110,
        "backend": "local",
        "elapsed_s": 75,
        "state": "running",
    }
    return base | fields


def last_event(**fields: object) -> dict:
    base = {
        "ts": stamp(42),
        "tool": "local_extract",
        "model": "qwen-last",
        "backend": "local",
        "chars_in": 12345,
        "latency_ms": 2500,
        "ok": True,
    }
    return base | fields


def answers() -> dict[str, Any]:
    """A backend that is up, with a model loaded and a delegation in progress."""
    return {
        "inflight": {
            "inflight": [inflight_call()],
            "count": 1,
            "last_event_ts": stamp(42),
            "last_event": last_event(),
            "now": stamp(),
        },
        "backend": {
            "available": True,
            "running_ok": True,
            "running": [{"model": "gemma-test", "state": "ready"}],
            "models": [
                {"id": "gemma-test", "status": "loaded"},
                {"id": "other-model", "status": "unloaded"},
            ],
            "origin": "local",
            "host": "127.0.0.1:9292",
            "backend_kind": "local",
        },
        "status": {
            "version": "9.8.7",
            "base_url": "http://127.0.0.1:9292/v1",
            "backend": {"origin": "local", "host": "127.0.0.1:9292", "kind": "local"},
            "catalog": [
                {"role": "long", "label": "long", "model": "gemma-test", "names": ["gemma-test"]}
            ],
            "fallback": [],
            "tools": [
                {"name": "local_summarize", "summary": "Summarizes a file"},
                {"name": "local_translate", "summary": "Translates a file"},
            ],
        },
        "system": {
            "ram": {"used_gb": 20.5, "total_gb": 32.0, "pct": 64},
            "vram": {"used_mb": 8192, "total_mb": 16384, "pct": 50, "gpu_util_pct": 37},
            "processes": [
                {
                    "name": "llama-server.exe",
                    "pid": 4321,
                    "ram_mb": 2048,
                    "vram_mb": 6144,
                    "self": False,
                },
                {"name": "python.exe", "pid": 99, "ram_mb": 128, "vram_mb": None, "self": True},
            ],
            "backend_kind": "local",
            "platform": "win32",
            "origin": "local",
        },
        "backend_stats": {
            "available": True,
            "backend_kind": "local",
            "stats": {
                "total_requests": 57,
                "gen_histogram": {"p50": 41.5, "p95": 62.3},
                "prompt_histogram": {"p50": 410.2, "p95": 620.9},
                "total_input_tokens": 123456,
                "total_output_tokens": 7890,
                "total_cache_tokens": 4567,
            },
        },
        "hooks": {
            "enabled": True,
            "total": 10,
            "suggested": 3,
            "rate": 0.3,
            "by_category": [{"category": "read", "total": 8, "suggested": 2}],
            "by_reason": [{"reason": "small", "total": 5}],
            "read_total": 5,
        },
    }


class Panel:
    """The served panel plus what the next page will be told and what it asked."""

    def __init__(self, url: str) -> None:
        self.url = url
        self.answers = answers()
        #: `name -> function(data) -> data` over the real answer of that route.
        self.patches: dict[str, Callable[[dict], dict]] = {}
        #: `name -> HTTP status`, or `"abort"` for no answer at all.
        self.failing: dict[str, int | str] = {}
        #: Every request of the page: `(path, query as a dict)`.
        self.requests: list[tuple[str, dict[str, str]]] = []
        self.urls: list[str] = []
        self.errors: list[str] = []
        self._pages: list[Page] = []
        self._browser: Any = None

    def asked(self, path: str) -> list[dict[str, str]]:
        return [query for where, query in self.requests if where == path]

    def forget(self) -> None:
        self.requests.clear()

    def _answer(self, route) -> None:
        url = urlsplit(route.request.url)
        name = ROUTES.get(url.path)
        if name is None:
            route.fallback()
            return
        failure = self.failing.get(name)
        if failure == "abort":
            route.abort()
        elif failure is not None:
            route.fulfill(status=failure, content_type="application/json", body="{}")
        elif name in self.patches:
            response = route.fetch()
            body = self.patches[name](response.json())
            route.fulfill(response=response, body=json.dumps(body))
        elif name in self.answers:
            body = copy.deepcopy(self.answers[name])
            route.fulfill(status=200, content_type="application/json", body=json.dumps(body))
        else:
            route.fallback()

    def _record(self, request) -> None:
        url = urlsplit(request.url)
        self.urls.append(request.url)
        query = {key: values[-1] for key, values in parse_qs(url.query).items()}
        self.requests.append((url.path, query))

    def open(
        self,
        *,
        viewport: dict | None = None,
        locale: str = "es-UY",
        theme: str = "light",
        motion: str = "no-preference",
        init_script: str | None = None,
        before: Callable[[Page], None] | None = None,
        settled: bool = True,
    ) -> Page:
        """A new page with its own storage. `settled` waits for the first figures of the range."""
        context = self._browser.new_context(
            viewport=viewport or DESKTOP,
            locale=locale,
            color_scheme=theme,
            reduced_motion=motion,
            timezone_id=ZONE_NAME,
        )
        page = context.new_page()
        page.add_init_script(_WATCH)
        if init_script:
            page.add_init_script(init_script)
        page.on("request", self._record)
        page.on("pageerror", lambda error: self.errors.append(str(error)))
        page.on(
            "console",
            lambda message: self.errors.append(message.text) if message.type == "error" else None,
        )
        page.route("**/api/**", self._answer)
        if before:
            before(page)
        page.goto(self.url)
        if settled:
            ready(page)
        self._pages.append(page)
        return page


def ready(page: Page) -> None:
    """The script ran and the figures of the range on screen are the ones asked for."""
    page.wait_for_selector("html[data-ready]", state="attached")
    page.wait_for_selector("#ranged:not(:has([aria-busy]))", state="attached")


@contextmanager
def serve(monkeypatch) -> Iterator[Panel]:
    from conftest import CUT_DAEMON

    monkeypatch.delenv("LOCAL_DELEGATE_PANEL", raising=False)
    monkeypatch.setattr(config, "HOOK_TELEMETRY_LOG", None)
    monkeypatch.setattr(metrics, "_NAMES_BACKFILL_TRIED", {})
    port = _SHARED[CUT_DAEMON].port
    monkeypatch.setattr(config, "BASE_URL", f"http://127.0.0.1:{port}/v1")
    metrics._FILE_CACHE.clear()
    environment = dict(os.environ)
    if _LOCAL_APP_DATA:
        environment["LOCALAPPDATA"] = _LOCAL_APP_DATA
    with PanelServer("the built panel") as server, sync_playwright() as playwright:
        # No skip: a browser test that cannot run has failed.
        panel = Panel(server.url)
        browser = panel._browser = playwright.chromium.launch(env=environment)
        try:
            yield panel
        finally:
            # Routes still in flight must not outlive the server.
            for page in panel._pages:
                with contextlib.suppress(PlaywrightError):
                    page.unroute_all(behavior="ignoreErrors")
            browser.close()
            metrics._FILE_CACHE.clear()


_SHARED: Any = None


@pytest.fixture
def panel(request, monkeypatch) -> Iterator[Panel]:
    global _SHARED
    _SHARED = request.node.stash
    with serve(monkeypatch) as served:
        yield served
