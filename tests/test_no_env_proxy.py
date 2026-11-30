"""REQ-014: no HTTP client of the product inherits the proxy from the environment.

The test walks the source (like `test_ci_gate`) and fails on any `httpx2` call that opens a
client or makes a request without `trust_env=False`. A new client added without it fails here.
"""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parent.parent / "src" / "local_delegate"
CALLS = {
    "Client",
    "AsyncClient",
    "get",
    "post",
    "put",
    "patch",
    "delete",
    "head",
    "options",
    "request",
    "stream",
}
# Provisional: the clients of server.py are replaced in T11 (puesta-al-dia-board-2026-11).
PROVISIONAL_EXCEPTIONS = {"server.py"}


def _offenders(source: str) -> list[int]:
    """Lines of `httpx2.<call>(...)` calls without `trust_env=False`."""
    found = []
    for node in ast.walk(ast.parse(source)):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        if not (
            isinstance(func, ast.Attribute)
            and func.attr in CALLS
            and isinstance(func.value, ast.Name)
            and func.value.id in {"httpx", "httpx2"}
        ):
            continue
        ok = any(
            kw.arg == "trust_env" and isinstance(kw.value, ast.Constant) and kw.value.value is False
            for kw in node.keywords
        )
        if not ok:
            found.append(node.lineno)
    return found


def test_every_client_turns_the_environment_proxy_off() -> None:
    problems = []
    for path in sorted(SRC.rglob("*.py")):
        if path.name in PROVISIONAL_EXCEPTIONS and path.parent == SRC:
            continue
        for line in _offenders(path.read_text(encoding="utf-8")):
            problems.append(f"{path.relative_to(SRC)}:{line}")
    assert not problems, f"httpx2 call without trust_env=False: {problems}"


@pytest.mark.parametrize(
    "code",
    [
        "import httpx2\nhttpx2.Client(timeout=1)",
        "import httpx2\nhttpx2.get('u')",
        "import httpx2\nhttpx2.AsyncClient(trust_env=True)",
        "import httpx2\nhttpx2.post('u', timeout=1)",
    ],
)
def test_the_scan_detects_a_client_without_the_guard(code: str) -> None:
    assert _offenders(code) == [2]


def test_the_scan_accepts_a_guarded_client() -> None:
    assert _offenders("import httpx2\nhttpx2.Client(timeout=1, trust_env=False)") == []
