"""`local-delegate panel`: the panel in the browser, already signed in (REQ-010).

The port always demands a token and nobody has seen it, so typing it is not an option. This writes a
small local page that sends the daemon a code by POST: it works once and for a minute, and neither
the code nor the token ever goes in a URL, where the history and other programs would find it.
"""

from __future__ import annotations

import html
import os
import tempfile
from pathlib import Path

from . import config
from .i18n import t
from .web import auth

PAGE_NAME = "open-panel.html"


def page(base: str, code: str) -> str:
    """The page: it submits itself, and has a button for a browser without scripts."""
    title, button = html.escape(t("panel.enter.title")), html.escape(t("panel.enter.button"))
    action = html.escape(f"{base}{auth.ENTER_PATH}", quote=True)
    return (
        f'<!doctype html><meta charset="utf-8"><meta name="referrer" content="no-referrer">'
        f"<title>{title}</title>"
        f'<form method="post" action="{action}">'
        f'<input type="hidden" name="code" value="{html.escape(code, quote=True)}">'
        f"<button>{button}</button></form><script>document.forms[0].submit()</script>"
    )


def write_page(base: str, token: str) -> Path:
    """Leaves the page in the data folder, only for this user, over the one of the last time."""
    folder = config.LOG_DIR
    folder.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=folder, prefix=f".{PAGE_NAME}.")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(page(base, auth.enter_code(token)))
        os.replace(tmp, folder / PAGE_NAME)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise
    return folder / PAGE_NAME
