"""Serves the BUILT panel with made-up data, to look at it and take screenshots.

    python frontend/apps/panel/dev/serve_mock.py [port]
    http://127.0.0.1:8770/?scenario=normal

It does what the daemon does with the page (fills `__LD_BOOT__` and sends the same content policy)
and answers `/api/*` from a scenario. The scenario of a request is read from its `Referer`, so the
panel does not know it is being tested. Standard library only.
"""

from __future__ import annotations

import base64
import hashlib
import json
import random
import re
import sys
import time
from datetime import UTC, datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

ROOT = Path(__file__).resolve().parents[4]
PACKAGE = ROOT / "src" / "local_delegate"
RESOURCES = PACKAGE / "resources"
BUILT = RESOURCES / "panel"
CONTENT_TYPES = {
    ".css": "text/css; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".svg": "image/svg+xml",
    ".woff2": "font/woff2",
    ".txt": "text/plain; charset=utf-8",
}
SCENARIOS = ("normal", "down", "empty", "paid", "hooks", "failing", "many", "remote", "first_run")

LONG, CODE, VISION, SPARE = "qwen38-27b", "inkling2-mini", "qwen36-35b-a3b", "gemma4-26b-a4b"
EXTRA = "qwen35-2b"
PAID = "deepseek/deepseek-v4-pro"
TOOLS = {
    "local_summarize": (LONG, 60_000, 1_400),
    "local_extract": (LONG, 38_000, 900),
    "local_explain_code": (CODE, 41_000, 2_600),
    "local_lint_summary": (SPARE, 52_000, 1_100),
    "local_commit_msg": (CODE, 12_000, 320),
    "local_classify": (SPARE, 1_800, 40),
    "local_translate": (SPARE, 9_000, 9_400),
    "local_boilerplate": (CODE, 600, 2_800),
}
MORE_TOOLS = ("local_delegate", "local_describe_image", "local_job", "local_status")
PROJECTS = (
    ("a1b2c3d4e5f60718", "local-delegate", "D:/Projects/local-delegate"),
    ("b1b2c3d4e5f60718", "taller-app", "D:/Projects/taller-app"),
    ("c1b2c3d4e5f60718", '<img src=x onerror="alert(1)">', "D:/Projects/hostile"),
    ("d1b2c3d4e5f60718", None, None),
    ("none", None, None),
)
CLIENTS = (
    "claude-code",
    "claude-code",
    "claude-code",
    "codex-mcp-client",
    "claude-desktop",
    "unknown",
)


def catalog(language: str) -> dict:
    path = RESOURCES / "i18n" / language / "panel.json"
    return json.loads(path.read_text(encoding="utf-8"))


def role(language: str, name: str) -> str:
    return catalog(language)[f"panel.role.{name}"]


def make_events(scenario: str) -> list[dict]:
    """Newest first, like the log. The seed is fixed: two runs show the same figures."""
    if scenario in ("empty", "first_run"):
        return []
    rng = random.Random(7)
    count = 7200 if scenario == "many" else 900
    now = datetime.now(UTC)
    events = []
    for i in range(count):
        tool = rng.choices(list(TOOLS), weights=(9, 6, 7, 5, 4, 2, 2, 1))[0]
        model, size, answer = TOOLS[tool]
        age = 0.4 + (i / count) ** 1.4 * 110 * 24 * 60 if scenario != "many" else i * 21.0
        chars_in = int(size * rng.uniform(0.2, 1.9))
        chars_out = int(answer * rng.uniform(0.4, 1.7))
        via_path = tool != "local_boilerplate" and rng.random() < 0.84
        event = {
            "ts": (now - timedelta(minutes=age)).isoformat(),
            "tool": tool,
            "model": PAID if scenario == "paid" else model,
            "source": None
            if scenario == "many" and i % 60 == 7
            else ("path" if via_path else "inline"),
            "backend": "remote" if scenario in ("paid", "remote") else "local",
            "backend_host": "127.0.0.1:9292",
            "chars_in": chars_in,
            "chars_out": chars_out,
            "tokens_in": chars_in // 4,
            "tokens_out": chars_out // 4,
            "latency_ms": int(chars_in / 9 + rng.uniform(400, 9_000)),
            "ok": True,
            "density": {"text": [250, "measured"], "returned": [223, "unnumbered"]},
            "client": rng.choice(CLIENTS),
            "project": rng.choices(PROJECTS, weights=(9, 4, 2, 1, 1))[0][0],
            "caller": rng.choice(("main", "main", "subagent", "mod")),
        }
        if chars_in > 70_000:
            pieces = chars_in // 30_000 + 1
            event |= {
                "pieces": pieces,
                "chunks": pieces + (i % 4 == 0),
                "steps": [{"kind": "map"}] * pieces + [{"kind": "reduce"}],
            }
        if i % 23 == 5:
            event |= {
                "ok": False,
                "error_class": "read_timeout",
                "error": "ReadTimeout: no data in 300 s",
                "steps": [{"kind": "map"}] * 2,
                "chars_out": 0,
            }
        if i % 17 == 2:
            event |= {
                "model_requested": LONG,
                "model": SPARE,
                "fallback_reason": "http_500",
                "fallback_class": "model",
            }
        if i % 11 == 3:
            event |= {
                "wait_ms": 47_000,
                "inference_ms": 10_500,
                "slow": True,
                "pace_rel": 0.37,
                "tok_s": 14.2,
            }
        if i % 9 == 1:
            event |= {
                "reasoning_chars": 5_400,
                "backend_params": {
                    "role": "code",
                    "values": {"temperature": 0.2, "enable_thinking": True},
                    "source": {"temperature": "env", "enable_thinking": "model"},
                },
                "backend_params_rejected": i % 27 == 1,
            }
        events.append(event)
    return events


def account(event: dict) -> tuple[int, int]:
    if not event["ok"] or event["source"] != "path":
        return 0, 0
    return event["chars_in"] * 100 // 250, event["chars_out"] * 100 // 223


def grouped(events: list[dict], key) -> dict:
    groups: dict = {}
    for event in events:
        groups.setdefault(key(event), []).append(event)
    return dict(sorted(groups.items(), key=lambda item: -len(item[1])))


def net(events: list[dict]) -> int:
    return sum(saved - returned for saved, returned in map(account, events))


def make_series(events: list[dict], offset_minutes: int) -> dict:
    zone = timezone(timedelta(minutes=offset_minutes))
    days = grouped(
        events, lambda e: datetime.fromisoformat(e["ts"]).astimezone(zone).date().isoformat()
    )
    return {
        "by_day": [
            {"day": day, "net": net(rows), "calls": len(rows)} for day, rows in sorted(days.items())
        ],
        "by_tool": [
            {"tool": k, "net": net(v), "calls": len(v)}
            for k, v in grouped(events, lambda e: e["tool"]).items()
        ],
        "by_model": [
            {"model": k, "calls": len(v)} for k, v in grouped(events, lambda e: e["model"]).items()
        ],
        "by_source": [
            {"source": k, "calls": len(v)}
            for k, v in grouped(events, lambda e: e["source"] or "unknown").items()
        ],
        "latency_avg_ms": round(sum(e["latency_ms"] for e in events) / len(events))
        if events
        else None,
    }


#: Rows of a long history: more than fit in the section.
LONG_TAIL = [
    (f"Claude {name}", thread, effort, 0.08 / 2**i)
    for i, (name, thread, effort) in enumerate(
        (n, t, e)
        for n in ("Opus 5", "Fable 5.2", "Sonnet 5.6", "Haiku 5.5")
        for t, e in (("main", "high"), ("subagent", "medium"), ("subagent", "low"))
    )
]


def make_cost(events: list[dict], language: str, scenario: str) -> dict:
    if not events:
        return {
            "figure": None,
            "reason": catalog(language)["panel.cost.reason.no_delegations"],
            "events": 0,
        }
    total = net(events)
    names = (
        ("Claude Opus 5.5", "main", "medium", 0.5),
        ("Claude Sonnet 5.5", "subagent", "low", 0.42),
    )
    rows = [
        {
            "name": name,
            "thread": thread,
            "effort": effort,
            "cases": int(len(events) * part),
            "T": int(total * part),
            "low_bound": total * part * 5e-6,
            "estimate": total * part * 1.9e-5,
        }
        for name, thread, effort, part in (*names, *(LONG_TAIL if scenario == "many" else ()))
    ]
    rows.append(
        {
            "name": "Claude Haiku 5.5",
            "thread": "subagent",
            "effort": "no_data",
            "cases": 3,
            "T": -120,
            "low_bound": 0,
            "estimate": 0,
        }
    )
    return {
        "figure": {
            "low_bound": sum(r["low_bound"] for r in rows),
            "estimate": sum(r["estimate"] for r in rows),
        },
        "events": len(events),
        "T": total - 12_400 if scenario == "many" else total,
        "breakdown": rows,
        "bar": {
            "at_call": 610,
            "backfilled": 120,
            "pending": 4,
            "assumed": 9,
            "excluded": 31,
            "with_assumed_model": 9,
            "valued": 880,
        },
        "fallback": {"name": "Claude Opus 5.5", "thread": "main"},
        "n_origin": {"backfill": 200, "aggregate": 40, "declared": 12},
        "n_declared": {"main": 30, "subagent": 12},
        "density": {
            "origin": {"measured": 700, "unnumbered": 120, "conservative": 60},
            "families": {"new": 800, "previous": 80},
            "family_density": 4,
            "assumed_family": 2,
        },
        "unpriced": {"n": 2, "ids": ["claude-unknown-9"]},
        "outside_base": {"images": 3, "output_to_file": 5},
        "table": {"consulted": "2026-12-01"},
    }


def make_spend(events: list[dict]) -> dict:
    rows = [
        {
            "model": PAID,
            "calls": len(events) - 8,
            "reported": len(events) - 20,
            "estimated": 12,
            "cost": 1.8431,
        },
        {"model": "vendor/no-price", "calls": 8, "reported": 0, "estimated": 0, "cost": 0},
    ]
    return {
        "events": len(events),
        "total": 1.8431,
        "reported": 1.8207,
        "estimated": 0.0224,
        "n_reported": len(events) - 20,
        "n_estimated": 12,
        "unpriced": {"n": 8, "ids": ["vendor/no-price"]},
        "by_model": rows,
        "prices": {"consulted": "2026-12-20", "models": {PAID: {"input": 0.28, "output": 1.1}}},
    }


QUOTA = {
    "five_hour": {
        "status": "calibrated",
        "a_pct": 3.4,
        "b_pct": 9.8,
        "points": 14,
        "dispersion": 0.12,
        "warning": None,
    },
    "seven_day": {
        "status": "calibrated",
        "a_pct": 11.2,
        "b_pct": 27.5,
        "points": 22,
        "dispersion": 0.09,
    },
    "has_aggregates": True,
    "command": "local-delegate recompute-cost",
}
NO_QUOTA = {
    "five_hour": {
        "status": "uncalibrated",
        "reason": "faltan 4 puntos del statusline",
        "points": 1,
        "rejection_points": 0,
        "discards": {"small_delta": 3},
    },
    "seven_day": None,
    "has_aggregates": False,
    "command": "local-delegate recompute-cost",
}


def stats(scenario: str, query: dict, events: list[dict], language: str) -> dict:
    every, chosen = events, query.get("project")
    if chosen:
        events = [e for e in events if e["project"] == chosen]
    saved = sum(account(e)[0] for e in events)
    returned = sum(account(e)[1] for e in events)
    names = {key: (name, path) for key, name, path in PROJECTS}
    clients = []
    for client, rows in grouped(events, lambda e: e["client"]).items():
        callers = {k: len(v) for k, v in grouped(rows, lambda e: e["caller"]).items()}
        codex = client == "codex-mcp-client"
        clients.append(
            {
                "client": client,
                "calls": len(rows),
                "backend_calls": sum(e.get("chunks") or 1 for e in rows),
                "tokens_net": net(rows),
                "main_calls": 0 if codex else callers.get("main", 0),
                "subagent_calls": 0 if codex else callers.get("subagent", 0),
                "mod_calls": 0 if codex else callers.get("mod", 0),
                "codex_calls": len(rows) if codex else 0,
            }
        )
    paid = scenario == "paid"
    return {
        "total": {"calls": len(events), "errors": sum(not e["ok"] for e in events)},
        "tokens_context_saved": saved,
        "tokens_returned": returned,
        "tokens_context_net": saved - returned,
        "tokens_generated_local": sum(e["tokens_out"] for e in events),
        "tokens_local_input": sum(e["tokens_in"] for e in events),
        "backend_calls": sum(e.get("chunks") or 1 for e in events),
        "estimated_events": 3 if events else 0,
        "fallback_events": sum("model_requested" in e for e in events),
        "by_backend": [
            {"backend": k, "calls": len(v)}
            for k, v in grouped(events, lambda e: e["backend"]).items()
        ],
        "by_client": clients,
        "by_project": [
            {
                "project": key,
                "name": names[key][0],
                "path": names[key][1],
                "calls": len(rows),
                "tokens_net": net(rows),
            }
            for key, rows in grouped(every, lambda e: e["project"]).items()
        ],
        "cost": None if scenario == "first_run" else make_cost(events, language, scenario),
        "images": {"n": 12, "bytes": 17_232_705, "chars_returned": 9_410}
        if paid
        else {"n": 0, "bytes": 0, "chars_returned": 0},
        "backend_kind": "paid" if paid else "llama-swap",
        "backend_spend": make_spend(events) if paid else None,
        "quota": QUOTA if paid else NO_QUOTA,
        "excluded_tests": 0 if query.get("include_tests") else 31,
        "tests_in_range": 31,
        "open_test_windows": [{"id": "w-20261225-1", "start": datetime.now(UTC).isoformat()}]
        if scenario == "hooks"
        else [],
        "series": make_series(events, int(query.get("tz_offset_min") or 0)),
    }


START = time.time()


def inflight(scenario: str) -> dict:
    now = datetime.now(UTC)
    calls: list[dict] = []
    beat = time.time() - START
    if scenario in ("normal", "many", "failing", "paid"):
        model = PAID if scenario == "paid" else LONG
        origin = "remote" if scenario == "paid" else "local"
        calls = [
            {
                "id": "c1",
                "tool": "local_summarize",
                "model": model,
                "chars_in": 118_204,
                "backend": origin,
                "elapsed_s": round(41 + beat, 1),
                "state": "running",
                "chunks": 6,
                "chunk": min(6, 3 + int(beat // 12)),
            },
            {
                "id": "c2",
                "tool": "local_explain_code",
                "model": PAID if scenario == "paid" else CODE,
                "chars_in": 40_118,
                "backend": origin,
                "host": "macbook",
                "elapsed_s": round(12 + beat, 1),
                "state": "queued",
                "wait_s": round(9 + beat, 1),
                "local_wait": "turn",
                "turn_in_use": [model],
                "queue_position": 1,
                "job": "job-41",
            },
        ]
        if scenario == "many":
            calls += [
                {
                    "id": f"m{i}",
                    "tool": "local_extract",
                    "model": SPARE,
                    "chars_in": 22_000,
                    "backend": "local",
                    "elapsed_s": 80.0 + i,
                    "state": "waiting_backend",
                    "backend_wait": {LONG: "ready"},
                }
                for i in range(3)
            ]
    last = (
        None
        if scenario == "first_run"
        else {
            "ts": (
                now - timedelta(hours=9 if scenario in ("empty", "down") else 0, seconds=8)
            ).isoformat(),
            "tool": "local_commit_msg",
            "model": PAID if scenario == "paid" else CODE,
            "backend": "remote" if scenario in ("paid", "remote") else "local",
            "chars_in": 12_480,
            "latency_ms": 5_240,
            "ok": scenario != "down",
        }
    )
    return {
        "inflight": calls,
        "count": len(calls),
        "last_event_ts": last and last["ts"],
        "last_event": last,
        "now": now.isoformat(),
    }


def backend(scenario: str, language: str) -> dict:
    paid = scenario == "paid"
    names = [PAID] if paid else [SPARE, LONG, CODE, VISION, EXTRA]
    base = {
        "origin": "remote" if scenario in ("paid", "remote") else "local",
        "backend_kind": "paid" if paid else "llama-swap",
        "host": {"paid": "openrouter.ai", "remote": "own-pc.example.ts.net:9292"}.get(
            scenario, "127.0.0.1:9292"
        ),
        "role_models": names,
    }
    if scenario == "down":
        words = {
            "es": (
                "nadie escucha",
                "127.0.0.1:9292 no acepta conexiones: ¿está arrancado llama-swap?",
            ),
            "en": (
                "nobody listening",
                "127.0.0.1:9292 refuses connections: is llama-swap running?",
            ),
        }[language]
        return base | {
            "available": False,
            "cause": "refused",
            "label": words[0],
            "detail": words[1],
            "running": [],
            "running_ok": False,
            "models_stale": True,
            "models": [{"id": n, "status": None} for n in names],
        }
    running = (
        [] if scenario in ("empty", "first_run", "paid") else [{"model": LONG, "state": "ready"}]
    )
    return base | {
        "available": True,
        "running": running,
        "running_ok": not paid,
        "models_stale": False,
        "models": [
            {
                "id": n,
                "status": None
                if paid
                else "loaded"
                if any(r["model"] == n for r in running)
                else "unloaded",
            }
            for n in names
        ],
    }


def status(scenario: str, language: str) -> dict:
    roles = {"mechanical": SPARE, "long": LONG, "code": CODE, "vision": VISION}
    if scenario == "paid":
        roles = dict.fromkeys(roles, PAID)
    text = catalog(language)
    return {
        "version": "0.59.0",
        "base_url": "http://127.0.0.1:9292/v1",
        "backend": {},
        "catalog": [
            {"role": r, "label": role(language, r), "model": m, "names": [m]}
            for r, m in roles.items()
        ],
        "fallback": []
        if scenario == "paid"
        else [{"role": "long", "label": role(language, "long"), "model": SPARE, "names": [SPARE]}],
        "tools": [
            {"name": t, "summary": text.get(f"panel.tool.{t}", "")}
            for t in sorted((*TOOLS, *MORE_TOOLS))
        ],
    }


def system(scenario: str) -> dict:
    if scenario == "remote":
        return {
            "ram": None,
            "vram": None,
            "processes": [],
            "platform": "darwin",
            "origin": "remote",
            "host": "own-pc.example.ts.net:9292",
            "panel_url": "https://own-pc.example.ts.net:9393/",
            "backend_kind": "llama-swap",
        }
    # In use, tight and at the limit: the three levels of the memories.
    used = {"hooks": 88, "many": 95}.get(scenario, 73)
    ram = {"used_gb": round(31.9 * used / 100, 1), "total_gb": 31.9, "pct": used}
    card = 98 if scenario == "many" else 91
    if scenario == "paid":
        return {
            "ram": ram,
            "vram": None,
            "processes": [],
            "platform": "win32",
            "origin": "remote",
            "host": "openrouter.ai",
            "backend_kind": "paid",
        }
    return {
        "ram": ram,
        "vram": {
            "used_mb": 163 * card,
            "total_mb": 16_303,
            "pct": card,
            "gpu_util_pct": 97,
        },
        "platform": "win32",
        "origin": "local",
        "host": "127.0.0.1:9292",
        "backend_kind": "llama-swap",
        "processes": []
        if scenario == "empty"
        else [
            {"name": "llama-server.exe", "pid": 21_344, "ram_mb": 5_410, "vram_mb": 13_902},
            {"name": "llama-swap.exe", "pid": 8_112, "ram_mb": 46, "vram_mb": None},
            {"name": "python.exe", "pid": 15_020, "ram_mb": 212, "vram_mb": None, "self": True},
        ],
    }


def backend_stats(scenario: str) -> dict:
    if scenario == "paid":
        return {"available": False, "backend_kind": "paid"}
    if scenario in ("down", "empty"):
        return {
            "available": False,
            "status_http": 404 if scenario == "empty" else None,
            "label": None if scenario == "empty" else "nadie escucha",
        }
    return {
        "available": True,
        "backend_kind": "llama-swap",
        "stats": {
            "total_requests": 14_208,
            "gen_histogram": {"p50": 38.4, "p95": 71.9},
            "prompt_histogram": {"p50": 912.6, "p95": 2140.3},
            "total_input_tokens": 41_220_118,
            "total_output_tokens": 1_904_220,
            "total_cache_tokens": 9_100_442,
        },
    }


def hooks(scenario: str) -> dict:
    if scenario != "hooks":
        return {"enabled": False}
    return {
        "enabled": True,
        "total": 1_204,
        "suggested": 188,
        "rate": 188 / 1_204,
        "read_total": 1_020,
        "by_category": [
            {"category": "read", "suggested": 121, "total": 1_020},
            {"category": "shell", "suggested": 48, "total": 150},
            {"category": "summarize", "suggested": 19, "total": 34},
        ],
        "by_reason": [
            {"reason": "suggested", "total": 121},
            {"reason": "bounded", "total": 402},
            {"reason": "code", "total": 288},
            {"reason": "small", "total": 170},
            {"reason": "foreign_mcp", "total": 39},
        ],
    }


EVENTS = {scenario: make_events(scenario) for scenario in SCENARIOS}


def answer(path: str, scenario: str, query: dict) -> tuple[int, dict]:
    language = "en" if query.get("lang") == "en" else "es"
    if scenario == "failing" and path in ("/api/stats", "/api/hooks", "/api/system"):
        return 500, {"detail": "made up"}
    since, until = (query.get(k) for k in ("from", "to"))
    events = [
        e
        for e in EVENTS[scenario]
        if (not since or datetime.fromisoformat(e["ts"]) >= datetime.fromisoformat(since))
        and (not until or datetime.fromisoformat(e["ts"]) <= datetime.fromisoformat(until))
    ]
    if path == "/api/events":
        chosen = query.get("project")
        rows = [e for e in events if not chosen or e["project"] == chosen]
        meta = {
            "chars_per_token": 4,
            "log_dir": "C:/Users/me/.local-delegate/logs",
            "count": len(rows),
            "files_read": ["usage.jsonl", "usage-2026-11.jsonl"],
        }
        return 200, {"meta": meta, "events": rows[:5000]}
    routes = {
        "/api/stats": lambda: stats(scenario, query, events, language),
        "/api/inflight": lambda: inflight(scenario),
        "/api/backend": lambda: backend(scenario, language),
        "/api/status": lambda: status(scenario, language),
        "/api/system": lambda: system(scenario),
        "/api/backend/stats": lambda: backend_stats(scenario),
        "/api/hooks": lambda: hooks(scenario),
    }
    return (200, routes[path]()) if path in routes else (404, {})


def index() -> tuple[bytes, str]:
    sys.path.insert(0, str(PACKAGE))
    import legacy_names  # the module alone: the package needs its dependencies

    boot = {
        "i18n": {code: catalog(code) for code in ("es", "en")},
        "legacy_values": legacy_names.PANEL_VALUE_ALIASES,
    }
    page = (BUILT / "index.html").read_bytes().decode()
    page = page.replace("__LD_BOOT__", json.dumps(boot, ensure_ascii=False).replace("</", "<\\/"))
    bodies = re.findall(
        r"<script\b(?![^>]*(?:\bsrc=|application/json))[^>]*>(.*?)</script\b[^>]*>",
        page,
        re.DOTALL | re.IGNORECASE,
    )
    hashes = [
        "'sha256-" + base64.b64encode(hashlib.sha256(b.encode()).digest()).decode() + "'"
        for b in bodies
    ]
    policy = "; ".join(
        [
            "default-src 'self'",
            " ".join(["script-src 'self'", *hashes]),
            "style-src 'self'",
            "img-src 'self'",
            "font-src 'self'",
            "connect-src 'self'",
            "object-src 'none'",
            "base-uri 'none'",
            "form-action 'none'",
            "frame-ancestors 'none'",
        ]
    )
    return page.encode(), policy


class Handler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        url = urlsplit(self.path)
        if url.path == "/":
            page, policy = index()
            return self.reply(
                200, page, "text/html; charset=utf-8", {"Content-Security-Policy": policy}
            )
        if url.path.startswith("/api/"):
            asked = parse_qs(urlsplit(self.headers.get("Referer", "")).query).get(
                "scenario", ["normal"]
            )[0]
            query = {key: values[0] for key, values in parse_qs(url.query).items()}
            code, data = answer(url.path, asked if asked in SCENARIOS else "normal", query)
            return self.reply(
                code, json.dumps(data).encode(), "application/json", {"Cache-Control": "no-store"}
            )
        file = {
            "/favicon.svg": RESOURCES / "brand" / "favicon.svg",
            "/vendor/chart.umd.min.js": RESOURCES / "vendor" / "chart.umd.min.js",
        }.get(url.path)
        if file is None and url.path.startswith("/panel/"):
            file = BUILT / "panel" / Path(url.path).name
        if file is None or not file.is_file():
            return self.reply(404, b"", "text/plain", {})
        return self.reply(200, file.read_bytes(), CONTENT_TYPES[file.suffix], {})

    def reply(self, code: int, body: bytes, kind: str, headers: dict[str, str]) -> None:
        self.send_response(code)
        for name, value in {
            "Content-Type": kind,
            "Content-Length": str(len(body)),
            **headers,
        }.items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *_args) -> None:
        """Quiet: the panel asks several times a second."""


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8770
    print(f"http://127.0.0.1:{port}/?scenario=" + "|".join(SCENARIOS), flush=True)
    ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()
