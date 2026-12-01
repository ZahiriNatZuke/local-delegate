#!/usr/bin/env python3
"""Proof of concept for a rented GPU (REQ-094): measures a backend that is ALREADY running.

It never creates an account, an instance or a payment. Renting the GPU and starting the server with
`setup --serve` are manual steps (T81, "Para Yohan"); this script only measures what answers at a URL.

    python scripts/remote_gpu_poc.py --base-url https://host:8000/v1 --model NAME \
        --gpu-price-per-hour 0.40 --hours-per-day 4 --requests-per-day 200 \
        --api-price-in 0.25 --api-price-out 1.25

The key is read from the environment variable (default `LOCAL_DELEGATE_API_KEY`) and, if missing,
from the key store bound to that host (`keychain.backend_credential`). It is never an argument and
never printed. Requests ignore the proxy of the environment.

Criteria fixed beforehand (the verdict compares against them, they are not tuned afterwards):
cold start <= 600 s, warm median latency <= 8 s, throughput >= 20 tokens/s, and a week of rented GPU
cheaper than the same tokens on the API.
"""

from __future__ import annotations

import argparse
import json
import os
import statistics
import sys
import time
import urllib.error
import urllib.request
from dataclasses import asdict, dataclass, field
from urllib.parse import urlsplit

#: Criteria fixed in advance (see the module docstring).
MAX_COLD_START_S = 600.0
MAX_WARM_MEDIAN_S = 8.0
MIN_TOKENS_PER_S = 20.0
PROMPT = "Summarize in two sentences why measuring before renting hardware is sensible."


class _KeepKeyOnOrigin(urllib.request.HTTPRedirectHandler):
    """Follows a redirect but drops `Authorization` when it leaves the origin (scheme, host, port)."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        new = super().redirect_request(req, fp, code, msg, headers, newurl)
        if new is not None and _origin(new.full_url) != _origin(req.full_url):
            for store in (new.headers, new.unredirected_hdrs):
                for name in [n for n in store if n.lower() == "authorization"]:
                    del store[name]
        return new


def _origin(url: str) -> tuple[str, str, int | None]:
    parts = urlsplit(url)
    return (parts.scheme, (parts.hostname or "").lower(), parts.port)


# No proxy from the environment and no key on a redirect to another origin: the key must only
# reach the host it is bound to.
_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}), _KeepKeyOnOrigin)


@dataclass
class Sample:
    seconds: float
    prompt_tokens: int
    completion_tokens: int


@dataclass
class Report:
    base_url: str
    ready_after_s: float | None = None
    first_request_s: float | None = None
    warm_median_s: float | None = None
    warm_p95_s: float | None = None
    tokens_per_s: float | None = None
    avg_tokens_per_request: float | None = None
    gpu_cost_7d: float | None = None
    api_cost_7d: float | None = None
    checks: dict[str, bool] = field(default_factory=dict)
    verdict: str = "inconclusive"


def _request(url: str, key: str, body: dict | None, timeout: float) -> dict:
    data = json.dumps(body).encode() if body is not None else None
    headers = {"Content-Type": "application/json"}
    if key:
        headers["Authorization"] = f"Bearer {key}"
    req = urllib.request.Request(url, data=data, headers=headers)
    with _OPENER.open(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def resolve_key(env_name: str, base_url: str) -> str:
    """The key from the environment or from the store bound to `base_url`; empty if none."""
    value = os.environ.get(env_name, "")
    try:
        from local_delegate import keychain

        key, _source = keychain.backend_credential(value, base_url)
        return key
    except Exception:  # the store is optional for the measurement
        return value.strip()


def wait_ready(base_url: str, key: str, timeout_s: float, poll_s: float = 5.0) -> float | None:
    """Seconds until `GET /models` answers; `None` if it never does within `timeout_s`."""
    start = time.perf_counter()
    while True:
        try:
            _request(f"{base_url}/models", key, None, 10.0)
            return time.perf_counter() - start
        except (urllib.error.URLError, OSError, ValueError):
            if time.perf_counter() - start >= timeout_s:
                return None
            time.sleep(min(poll_s, max(timeout_s, 0.1)))


def one_completion(base_url: str, key: str, model: str, max_tokens: int, timeout: float) -> Sample:
    body = {
        "model": model,
        "messages": [{"role": "user", "content": PROMPT}],
        "max_tokens": max_tokens,
        "temperature": 0,
    }
    start = time.perf_counter()
    data = _request(f"{base_url}/chat/completions", key, body, timeout)
    elapsed = time.perf_counter() - start
    usage = data.get("usage") or {}
    return Sample(
        elapsed, int(usage.get("prompt_tokens", 0)), int(usage.get("completion_tokens", 0))
    )


def costs_7d(
    avg_in: float,
    avg_out: float,
    *,
    gpu_price_per_hour: float,
    hours_per_day: float,
    requests_per_day: float,
    api_price_in: float,
    api_price_out: float,
) -> tuple[float, float]:
    """`(week of rented GPU, week of the same tokens on the API)`; API prices per million tokens."""
    gpu = gpu_price_per_hour * hours_per_day * 7
    api = requests_per_day * 7 * (avg_in * api_price_in + avg_out * api_price_out) / 1_000_000
    return gpu, api


def evaluate(report: Report) -> None:
    c = report.checks
    c["cold_start"] = report.ready_after_s is not None and report.ready_after_s <= MAX_COLD_START_S
    c["warm_latency"] = (
        report.warm_median_s is not None and report.warm_median_s <= MAX_WARM_MEDIAN_S
    )
    c["tokens_rate"] = report.tokens_per_s is not None and report.tokens_per_s >= MIN_TOKENS_PER_S
    if report.gpu_cost_7d is not None and report.api_cost_7d is not None:
        c["cost_below_api"] = report.gpu_cost_7d < report.api_cost_7d
    if report.warm_median_s is None:
        report.verdict = "inconclusive"
    else:
        report.verdict = "pass" if all(c.values()) else "fail"


def run(args: argparse.Namespace, key: str) -> Report:
    base = args.base_url.rstrip("/")
    report = Report(base_url=base)
    report.ready_after_s = wait_ready(base, key, args.ready_timeout)
    if report.ready_after_s is None:
        evaluate(report)
        return report
    first = one_completion(base, key, args.model, args.max_tokens, args.timeout)
    report.first_request_s = first.seconds
    warm = [
        one_completion(base, key, args.model, args.max_tokens, args.timeout)
        for _ in range(args.requests)
    ]
    times = sorted(s.seconds for s in warm)
    report.warm_median_s = statistics.median(times)
    report.warm_p95_s = times[min(len(times) - 1, int(len(times) * 0.95))]
    total_time = sum(s.seconds for s in warm)
    total_out = sum(s.completion_tokens for s in warm)
    report.tokens_per_s = total_out / total_time if total_time > 0 and total_out else None
    avg_in = statistics.mean(s.prompt_tokens for s in warm)
    avg_out = statistics.mean(s.completion_tokens for s in warm)
    report.avg_tokens_per_request = avg_in + avg_out
    if args.gpu_price_per_hour is not None and args.api_price_in is not None:
        report.gpu_cost_7d, report.api_cost_7d = costs_7d(
            avg_in,
            avg_out,
            gpu_price_per_hour=args.gpu_price_per_hour,
            hours_per_day=args.hours_per_day,
            requests_per_day=args.requests_per_day,
            api_price_in=args.api_price_in,
            api_price_out=args.api_price_out or 0.0,
        )
    evaluate(report)
    return report


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        description="Mide un backend remoto ya levantado; no alquila ni paga."
    )
    p.add_argument("--base-url", required=True, help="URL del backend, p. ej. https://host:8000/v1")
    p.add_argument("--model", required=True)
    p.add_argument("--api-key-env", default="LOCAL_DELEGATE_API_KEY", help="variable con la clave")
    p.add_argument("--requests", type=int, default=10, help="peticiones tras la de arranque")
    p.add_argument("--max-tokens", type=int, default=128)
    p.add_argument("--timeout", type=float, default=120.0)
    p.add_argument("--ready-timeout", type=float, default=MAX_COLD_START_S)
    p.add_argument("--gpu-price-per-hour", type=float)
    p.add_argument("--hours-per-day", type=float, default=4.0)
    p.add_argument("--requests-per-day", type=float, default=200.0)
    p.add_argument("--api-price-in", type=float, help="USD por millón de tokens de entrada")
    p.add_argument("--api-price-out", type=float, help="USD por millón de tokens de salida")
    p.add_argument("--json", action="store_true")
    return p


def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)
    if urlsplit(args.base_url).scheme not in ("http", "https"):
        print("La URL debe ser http o https.", file=sys.stderr)
        return 2
    key = resolve_key(args.api_key_env, args.base_url)
    try:
        report = run(args, key)
    except (urllib.error.URLError, OSError, ValueError) as exc:
        print(f"Medición fallida: {type(exc).__name__}", file=sys.stderr)  # never echo the request
        return 1
    if args.json:
        print(json.dumps(asdict(report), indent=2))
    else:
        for name, value in asdict(report).items():
            print(f"{name}: {value}")
    return 0 if report.verdict == "pass" else 1


if __name__ == "__main__":
    sys.exit(main())
