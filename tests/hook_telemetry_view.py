"""How the tests read the hook telemetry written by `hook_common.record` (REQ-068).

The hooks write `<stem>-AAAAMM<suffix>` next to the configured `LD_HOOK_TELEMETRY_LOG`; a test that
configured `telemetry.jsonl` reads it through these helpers, which see the old single file and this
month's file alike. For a path with no month file they behave as the plain `Path` methods do.
"""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path


def month_file(base: Path, when: datetime | None = None) -> Path:
    """The file `hook_common.record` appends to for `base` in the month of `when` (now, UTC)."""
    return base.with_name(f"{base.stem}-{when or datetime.now(UTC):%Y%m}{base.suffix}")


def files(base: Path) -> list[Path]:
    """`base` and this month's file, without listing the folder: some tests count the `os.scandir`
    calls of the hooks, and a reader that scanned would count itself."""
    return [path for path in (base, month_file(base)) if path.is_file()]


def exists(base: Path) -> bool:
    return bool(files(base))


def read_bytes(base: Path) -> bytes:
    found = files(base)
    if not found:
        raise FileNotFoundError(str(base))
    return b"".join(f.read_bytes() for f in found)


def read_text(base: Path) -> str:
    return read_bytes(base).decode("utf-8").replace("\r\n", "\n")


def remove(base: Path) -> None:
    for found in files(base):
        found.unlink()
