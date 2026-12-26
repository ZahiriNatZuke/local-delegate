"""A small stand-in for the built panel (panel-redesign-astro), so that no test depends on the
real output of `scripts/build_panel.py`."""

from __future__ import annotations

from pathlib import Path

from local_delegate.web import metrics

THEME_SCRIPT = "document.documentElement.dataset.theme = 'dark';"
APP_JS = "app.Bx1a2_3.js"
APP_CSS = "app.Cq9f-4.css"

INDEX = f"""<!doctype html>
<html><head><meta charset="utf-8">
<script>{THEME_SCRIPT}</script>
<link rel="stylesheet" href="/panel/{APP_CSS}">
</head><body>
<script type="application/json" id="ld-boot">__LD_BOOT__</script>
<script type="module" src="/panel/{APP_JS}"></script>
</body></html>
"""

FILES = {APP_JS: b"export const panel = 1;\n", APP_CSS: b"body { margin: 0; }\n"}


def install_fake_panel(monkeypatch, tmp_path: Path, index: str | None = INDEX) -> Path:
    """Points the daemon at a fake panel in `tmp_path` and returns its folder."""
    root = tmp_path / "fake-panel"
    (root / "panel").mkdir(parents=True, exist_ok=True)
    if index is not None:
        (root / "index.html").write_bytes(index.encode("utf-8"))
    for name, content in FILES.items():
        (root / "panel" / name).write_bytes(content)
    monkeypatch.setattr(metrics, "PANEL_DIR", root)
    monkeypatch.delenv(metrics.PANEL_ENV, raising=False)
    return root
