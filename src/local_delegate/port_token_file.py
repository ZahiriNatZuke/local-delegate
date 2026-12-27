"""The port token in a file only its user can read: where the system has no usable credential store.

A Linux without a desktop has none (`secret-tool` missing, or no keyring behind it), and there the
daemon still has to demand a token. When the file exists it wins over the store, for the daemon and
for every client alike: two places with two values would leave somebody at a 401.

It lives in the home and not in the data folder, which a variable can move: a client starts our
commands with whatever environment it likes. With `LOCAL_DELEGATE_CREDENTIAL_STORE=file` (containers
and tests) it is the only place, inside the data folder, and nothing of the user is touched.

`keychain` reads through it. The value never goes into an error.
"""

from __future__ import annotations

import importlib
import os
import stat
import sys
import tempfile
from pathlib import Path

from . import credential_store

FILE_NAME = "port-token"
only_file = credential_store.only_file
_MAX_BYTES = 4096


def supported() -> bool:
    """Windows has its own store for every user, and there 0600 restricts nothing."""
    return only_file() or sys.platform != "win32"


def path() -> Path:
    if only_file():
        return Path(importlib.import_module(f"{__package__}.config").LOG_DIR) / FILE_NAME
    return Path.home() / ".config" / "local-delegate" / FILE_NAME


def read() -> str | None:
    """The token, or ``None`` when there is no file or it is not one only this user can touch."""
    if not supported():
        return None
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    try:
        fd = os.open(path(), flags)
    except OSError:
        return None
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode):
            return None
        if sys.platform != "win32" and (info.st_uid != os.getuid() or info.st_mode & 0o077):
            return None
        return os.read(fd, _MAX_BYTES).decode("ascii", "replace").strip() or None
    except OSError:
        return None
    finally:
        os.close(fd)


def write(value: str) -> None:
    """Keeps ``value``. The file is born as 0600 under another name and takes its own complete.
    Raises `OSError`."""
    target = path()
    target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=target.parent, prefix=f".{FILE_NAME}.")
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(value.encode("ascii"))
        os.replace(tmp, target)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass  # raising here would hide the real error
        raise
