"""Open the panel from the installed package: no source tree and no Node (CI, `install-smoke`).

Run it with the interpreter of a clean environment that only has the wheel.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

from fastapi.testclient import TestClient

from local_delegate.web import metrics


def main() -> int:
    installed = Path(metrics.__file__).resolve()
    if not installed.is_relative_to(Path(sys.prefix).resolve()):
        print(f"not the installed package: {installed}")
        return 1
    client = TestClient(metrics.app, client=("127.0.0.1", 50000))
    page = client.get("/")
    if page.status_code != 200:
        print(f"/ answered {page.status_code}: {page.text[:200]}")
        return 1
    if metrics.PANEL_BOOT_MARKER in page.text or 'id="ld-boot"' not in page.text:
        print("the boot data is not in the page")
        return 1
    linked = sorted(set(re.findall(r"""(?:src|href)="(/panel/[^"#]+)\"""", page.text)))
    if not any(address.endswith(".js") for address in linked):
        print(f"the page links no program of its own: {linked}")
        return 1
    for address in linked:
        status = client.get(address).status_code
        if status != 200:
            print(f"{address} answered {status}")
            return 1
    print(f"OK: the panel and {len(linked)} of its files are served from {installed.parent}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
