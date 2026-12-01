"""Latencia de los hooks por subcomando (REQ-003: p95 <= 300 ms, 20 invocaciones en Windows).

Lanza cada hook como lo lanza el plugin, `<python> -I -m local_delegate.hook <nombre>`, con el
intérprete que se le pase (por defecto, el del `.venv` del árbol: ni `uv run`, que suma su propio
arranque, ni el `uv tool` instalado). Todo en un directorio temporal: la telemetría, el estado del
interruptor y las notas no tocan los del usuario, y el backend no se sondea (bloqueo apagado).

    uv run python scripts/measure_hook_latency.py [--python RUTA] [--runs 20] [--json]

Sale con 1 si algún p95 pasa del umbral.

Segundo modo, `--probe-url` (T19, REQ-033): mide cuánto tarda `GET /models` de un backend, que es lo
que espera la sonda del hook (`hook_common.probe_timeout_s`: 0,3 s en local, 1,5 s en remoto, 3 s en
una API de pago). Da mínimo, mediana, p95 y máximo por endpoint y el plazo que cubre el p95 con un
50 % de holgura. No gasta nada: `/models` es el catálogo, no una inferencia. La clave, si hace
falta, se lee de la variable que nombras (`--key-env`) o del almacén del sistema (`--stored-key`),
nunca de la línea de comandos ni se imprime; sin proxy del entorno, igual que el hook.

    uv run python scripts/measure_hook_latency.py --probe-url http://127.0.0.1:9292/v1
    uv run python scripts/measure_hook_latency.py --probe-url https://openrouter.ai/api/v1 \
        --key-env OPENROUTER_API_KEY --samples 20
"""

from __future__ import annotations

import argparse
import json
import math
import os
import statistics
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
THRESHOLD_MS = 300.0
PROBE_SAMPLES = 10
PROBE_TIMEOUT_S = 10.0
PROBE_MARGIN = 1.5  # el plazo recomendado cubre el p95 con un 50 % de holgura


def _default_python() -> Path:
    venv = ROOT / ".venv"
    windows = venv / "Scripts" / "python.exe"
    return windows if windows.exists() else venv / "bin" / "python"


def _percentile(values: list[float], fraction: float) -> float:
    """Percentil por rango más cercano (con 20 muestras, el p95 es la 19.ª)."""
    ordered = sorted(values)
    return ordered[max(0, math.ceil(fraction * len(ordered)) - 1)]


def _cases(base: Path) -> list[tuple[str, str, dict, bool]]:
    """(etiqueta, hook, entrada, ¿capa «activo» encendida?)."""
    docs = base / "docs"
    docs.mkdir()
    prose = docs / "report.md"
    prose.write_text("Texto de prosa para resumir.\n" * 800, encoding="utf-8")
    read = {"tool_name": "Read", "tool_input": {"file_path": str(prose)}}
    return [
        ("prompt", "prompt", {"prompt": "resume este texto"}, False),
        ("record-call", "record-call", {"tool_use_id": "toolu_latency01"}, False),
        ("read (inactive)", "read", read, False),
        ("read", "read", read, True),
        (
            "mcp-read",
            "mcp-read",
            {"tool_name": "mcp__fs__read_text_file", "tool_input": {"path": str(prose)}},
            True,
        ),
        ("shell", "shell", {"tool_input": {"command": f'cat "{prose}"'}, "cwd": str(base)}, True),
    ]


def measure(python: Path, runs: int) -> list[dict]:
    results = []
    with tempfile.TemporaryDirectory(prefix="ld-hook-latency-") as raw:
        base = Path(raw)
        data, tmp = base / "data", base / "tmp"
        data.mkdir()
        tmp.mkdir()
        env = {
            **os.environ,
            "LOCAL_DELEGATE_LOG_DIR": str(data),
            "LD_HOOK_TELEMETRY_LOG": str(base / "telemetry.jsonl"),
            "LD_HOOK_READ_SWITCH_FILE": str(base / "block-off"),
            "LD_HOOK_READ_BLOCK": "0",
            "TMP": str(tmp),
            "TEMP": str(tmp),
            "TMPDIR": str(tmp),
        }
        env.pop("LD_HOOK_READ_ENABLED", None)
        state = data / "read-hook.json"
        for label, hook, payload, active in _cases(base):
            state.write_text(json.dumps({"active": active, "since": "2026-10-21T00:00:00Z"}))
            stdin = json.dumps({"session_id": "latency", **payload}).encode("utf-8")
            command = [str(python), "-I", "-m", "local_delegate.hook", hook]
            # Una pasada de calentamiento: la primera paga la caché de disco y los .pyc.
            subprocess.run(command, input=stdin, capture_output=True, env=env, timeout=60)
            samples, codes = [], set()
            for _ in range(runs):
                start = time.perf_counter()
                done = subprocess.run(
                    command, input=stdin, capture_output=True, env=env, timeout=60
                )
                samples.append((time.perf_counter() - start) * 1000)
                codes.add(done.returncode)
            results.append(
                {
                    "hook": label,
                    "runs": runs,
                    "p50_ms": round(_percentile(samples, 0.50), 1),
                    "p95_ms": round(_percentile(samples, 0.95), 1),
                    "max_ms": round(max(samples), 1),
                    "exit_codes": sorted(codes),
                }
            )
    return results


def probe_sample(url: str, key: str, timeout_s: float) -> tuple[float, str]:
    """Una petición `GET /models`: `(segundos, resultado)` con `ok`, `http_<código>` o `error`.

    Un 401 o un 403 cuentan como respuesta (alguien escucha), igual que en la sonda del hook.
    """
    started = time.perf_counter()
    status = "ok"
    try:
        request = urllib.request.Request(f"{url.rstrip('/')}/models", method="GET")
        if key:
            request.add_header("Authorization", f"Bearer {key}")
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(request, timeout=timeout_s) as response:
            response.read(1_000_000)
            if response.status >= 500:
                status = f"http_{response.status}"
    except urllib.error.HTTPError as exc:
        status = "ok" if exc.code < 500 else f"http_{exc.code}"
    except Exception:
        status = "error"
    return time.perf_counter() - started, status


def summarize_probe(
    url: str, key: str, samples: int, timeout_s: float, clock: Callable = probe_sample
) -> dict:
    """Mide `samples` veces. Las que fallan se cuentan aparte y no entran en los tiempos."""
    times: list[float] = []
    failures = 0
    for _ in range(samples):
        seconds, status = clock(url, key, timeout_s)
        if status == "ok":
            times.append(seconds)
        else:
            failures += 1
    result: dict = {"url": url, "samples": samples, "failures": failures}
    if times:
        p95 = _percentile(times, 0.95)
        result.update(
            {
                "min_s": round(min(times), 3),
                "median_s": round(statistics.median(times), 3),
                "p95_s": round(p95, 3),
                "max_s": round(max(times), 3),
                "recommended_timeout_s": round(max(0.3, p95 * PROBE_MARGIN), 2),
            }
        )
    return result


def _probe_key(args: argparse.Namespace) -> str:
    if args.key_env:
        return os.environ.get(args.key_env, "").strip()
    if args.stored_key:
        from local_delegate import keychain

        return (keychain.read(keychain.API_KEY_SERVICE) or "").strip()
    return ""


def _main_probe(args: argparse.Namespace) -> int:
    key = _probe_key(args)
    results = [summarize_probe(url, key, args.samples, args.timeout) for url in args.probe_url]
    if args.json:
        print(json.dumps(results, indent=2))
    else:
        for item in results:
            print(
                f"{item['url']}: {item['samples'] - item['failures']}/{item['samples']} respuestas"
            )
            if "median_s" in item:
                print(
                    f"  min {item['min_s']} s  mediana {item['median_s']} s  p95 {item['p95_s']} s"
                    f"  max {item['max_s']} s  -> plazo recomendado {item['recommended_timeout_s']} s"
                )
            else:
                print("  sin respuestas: no hay plazo que recomendar")
    return 0 if all("median_s" in item for item in results) else 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--python", type=Path, default=_default_python())
    parser.add_argument("--runs", type=int, default=20)
    parser.add_argument("--json", action="store_true")
    parser.add_argument(
        "--probe-url", action="append", help="mide GET /models de este endpoint (repetible)"
    )
    parser.add_argument("--samples", type=int, default=PROBE_SAMPLES, help="con --probe-url")
    parser.add_argument("--timeout", type=float, default=PROBE_TIMEOUT_S, help="con --probe-url")
    parser.add_argument("--key-env", help="con --probe-url: variable de entorno con la clave")
    parser.add_argument(
        "--stored-key", action="store_true", help="con --probe-url: clave del almacén del sistema"
    )
    args = parser.parse_args(argv)
    if args.probe_url:
        if args.samples < 1:
            parser.error("--samples debe ser al menos 1")
        return _main_probe(args)

    results = measure(args.python, args.runs)
    if args.json:
        print(json.dumps({"python": str(args.python), "results": results}, indent=2))
    else:
        print(f"python: {args.python}  (umbral p95: {THRESHOLD_MS:.0f} ms)")
        print(f"{'hook':<18}{'p50 ms':>9}{'p95 ms':>9}{'max ms':>9}  exit")
        for row in results:
            print(
                f"{row['hook']:<18}{row['p50_ms']:>9}{row['p95_ms']:>9}{row['max_ms']:>9}  "
                f"{row['exit_codes']}"
            )
    over = [r for r in results if r["p95_ms"] > THRESHOLD_MS or r["exit_codes"] != [0]]
    return 1 if over else 0


if __name__ == "__main__":
    sys.exit(main())
