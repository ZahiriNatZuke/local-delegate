#!/usr/bin/env python3
"""Record `docs/assets/demo.gif`, the ~30 s tour of the dashboard shown in the README (T32).

Everything runs locally, with no paid service: Playwright drives Chromium against the metrics
app, whose `/api/*` answers are replaced by the deterministic sample data of
`scripts/dev/capture_dashboard.py` (so nothing of the recorder's real activity appears), the
session is saved as a WebM video and `ffmpeg` turns it into an optimised GIF.

Serve the metrics app of this checkout (not the daemon, which asks for a token), then record:

    uv run --no-sync python -c "import uvicorn; from local_delegate.web import metrics; \
uvicorn.run(metrics.app, host='127.0.0.1', port=9494)"
    uv run --no-sync python scripts/record_demo.py --url http://127.0.0.1:9494/

Needs Playwright with Chromium (``uv sync --group ui``) and ``ffmpeg`` on the PATH.

Exit codes: 0 written, 1 the panel did not populate, 2 Playwright missing, 3 ffmpeg missing or
failed.
"""

from __future__ import annotations

import argparse
import asyncio
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts" / "dev"))

#: Browser locale of the recording: the README that shows it is in English.
LOCALE = "en-US"
HOLD_START_S = 4.0
HOLD_END_S = 4.0
#: Smooth scroll, one step every ``STEP_MS`` milliseconds (the video is 25 fps).
STEP_MS = 40
SCROLL_JS = "(y) => window.scrollTo(0, y)"
HEIGHT_JS = "() => document.documentElement.scrollHeight - window.innerHeight"


async def record(
    url: str, tmp: Path, width: int, duration: float, theme: str
) -> tuple[Path, float]:
    from capture_dashboard import REFRESH, SEED_AND_MOCK, _package_tables
    from playwright.async_api import async_playwright

    async with async_playwright() as p:
        browser = await p.chromium.launch()
        try:
            context = await browser.new_context(
                viewport={"width": width, "height": 720},
                record_video_dir=str(tmp),
                record_video_size={"width": width, "height": 720},
                timezone_id="UTC",
                locale=LOCALE,
                color_scheme=theme,
            )
            await context.add_init_script("try{localStorage.removeItem('ld-theme')}catch(e){}")
            page = await context.new_page()
            await page.goto(url, wait_until="networkidle")
            await page.evaluate(SEED_AND_MOCK, _package_tables())
            info = await page.evaluate(REFRESH)
            if info["canvas"] < 5 or not info["rows"]:
                print(f"the panel did not populate as expected: {info}", file=sys.stderr)
                raise SystemExit(1)
            await page.evaluate(SCROLL_JS, 0)
            started = time.monotonic()
            await page.wait_for_timeout(int(HOLD_START_S * 1000))
            travel = await page.evaluate(HEIGHT_JS)
            steps = max(1, int((duration - HOLD_START_S - HOLD_END_S) * 1000 / STEP_MS))
            for i in range(1, steps + 1):
                # Ease in and out so the scroll does not start or stop abruptly.
                t = i / steps
                eased = t * t * (3 - 2 * t)
                await page.evaluate(SCROLL_JS, travel * eased)
                await page.wait_for_timeout(STEP_MS)
            await page.wait_for_timeout(int(HOLD_END_S * 1000))
            video = page.video
            await context.close()
            path = Path(await video.path())
        finally:
            await browser.close()
    return path, started


def to_gif(video: Path, out: Path, skip: float, duration: float, width: int, fps: int) -> int:
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        print("ffmpeg is not on the PATH", file=sys.stderr)
        return 3
    filters = (
        f"fps={fps},scale={width}:-1:flags=lanczos,split[a][b];"
        "[a]palettegen=max_colors=64:stats_mode=diff[p];"
        "[b][p]paletteuse=dither=none:diff_mode=rectangle"
    )
    out.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        ffmpeg,
        "-y",
        "-loglevel",
        "error",
        "-ss",
        f"{skip:.2f}",
        "-t",
        f"{duration:.2f}",
        "-i",
        str(video),
        "-vf",
        filters,
        "-loop",
        "0",
        str(out),
    ]
    return subprocess.run(cmd, check=False).returncode and 3


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="http://127.0.0.1:9494/")
    parser.add_argument("--out", type=Path, default=ROOT / "docs" / "assets" / "demo.gif")
    parser.add_argument("--theme", choices=("dark", "light"), default="dark")
    parser.add_argument("--duration", type=float, default=30.0, help="seconds of GIF")
    parser.add_argument("--width", type=int, default=1280, help="viewport width")
    parser.add_argument("--gif-width", type=int, default=720)
    parser.add_argument("--fps", type=int, default=4)
    args = parser.parse_args()
    try:
        import playwright  # noqa: F401
    except ImportError:
        print("Playwright is missing: uv sync --group ui", file=sys.stderr)
        return 2
    with tempfile.TemporaryDirectory(prefix="ld-demo-") as tmp:
        video, _ = asyncio.run(record(args.url, Path(tmp), args.width, args.duration, args.theme))
        # The recording starts at page creation; skip the load and mock phase (everything
        # before the first hold) by cutting from where the hold starts, measured from the end.
        probe = subprocess.run(
            ["ffmpeg", "-i", str(video)], capture_output=True, text=True, check=False
        ).stderr
        total = _duration(probe)
        skip = max(0.0, total - args.duration)
        rc = to_gif(video, args.out, skip, args.duration, args.gif_width, args.fps)
    if rc == 0:
        size = args.out.stat().st_size
        print(f"{args.out} - {size / 1e6:.2f} MB, {args.duration:.0f} s")
    return rc


def _duration(ffmpeg_banner: str) -> float:
    for line in ffmpeg_banner.splitlines():
        if "Duration:" in line:
            h, m, s = line.split("Duration:")[1].split(",")[0].strip().split(":")
            return int(h) * 3600 + int(m) * 60 + float(s)
    return 0.0


if __name__ == "__main__":
    raise SystemExit(main())
