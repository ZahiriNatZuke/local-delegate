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


HTTP_PACKAGES = {"httpx", "httpx2"}
#: `update.py` asks PyPI with no credential: the proxy of the environment is legitimate there.
OPEN_ALLOWED = {"update.py"}


def _aliases(tree: ast.AST) -> tuple[set[str], set[str], set[str], set[str]]:
    """Names bound to the HTTP library, to its `CALLS`, to `urllib.request`, and to `urlopen`."""
    http_modules, calls, url_modules, openers = set(), set(), set(), set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for item in node.names:
                if item.name in HTTP_PACKAGES:
                    http_modules.add(item.asname or item.name)
                if item.name == "urllib.request":
                    url_modules.add(item.asname or "urllib")
        elif isinstance(node, ast.ImportFrom):
            for item in node.names:
                if node.module in HTTP_PACKAGES and item.name in CALLS:
                    calls.add(item.asname or item.name)
                elif node.module in HTTP_PACKAGES and item.name == "*":
                    calls |= CALLS
                elif node.module == "urllib" and item.name == "request":
                    url_modules.add(item.asname or item.name)
                elif node.module == "urllib.request" and item.name == "urlopen":
                    openers.add(item.asname or item.name)
    return http_modules, calls, url_modules, openers


def _guarded(node: ast.Call) -> bool:
    return any(
        kw.arg == "trust_env" and isinstance(kw.value, ast.Constant) and kw.value.value is False
        for kw in node.keywords
    )


def _offenders(source: str, allow_open: bool = False) -> list[int]:
    """Lines of HTTP-library calls without `trust_env=False`, or of `urlopen` with no opener.

    Follows aliases (`import httpx2 as h`, `from httpx2 import Client as C`, `from urllib.request
    import urlopen`). `urlopen` always uses the proxy of the environment: build an opener with
    `ProxyHandler({})` instead.
    """
    tree = ast.parse(source)
    http_modules, calls, url_modules, openers = _aliases(tree)
    found = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        if isinstance(func, ast.Attribute) and isinstance(func.value, ast.Name):
            if (
                func.attr in CALLS
                and func.value.id in http_modules
                and not _guarded(node)
                or func.attr == "urlopen"
                and func.value.id in url_modules
                and not allow_open
            ):
                found.append(node.lineno)
        elif isinstance(func, ast.Attribute) and func.attr == "urlopen":
            # `urllib.request.urlopen(...)`
            is_request = isinstance(func.value, ast.Attribute) and func.value.attr == "request"
            if is_request and not allow_open:
                found.append(node.lineno)
        elif isinstance(func, ast.Name) and (
            (func.id in calls and not _guarded(node)) or (func.id in openers and not allow_open)
        ):
            found.append(node.lineno)
    return found


def test_every_client_turns_the_environment_proxy_off() -> None:
    problems = []
    for path in sorted(SRC.rglob("*.py")):
        for line in _offenders(path.read_text(encoding="utf-8"), path.name in OPEN_ALLOWED):
            problems.append(f"{path.relative_to(SRC)}:{line}")
    assert not problems, f"httpx2 call without trust_env=False: {problems}"


@pytest.mark.parametrize(
    "code",
    [
        "import httpx2\nhttpx2.Client(timeout=1)",
        "import httpx2\nhttpx2.get('u')",
        "import httpx2\nhttpx2.AsyncClient(trust_env=True)",
        "import httpx2\nhttpx2.post('u', timeout=1)",
        "import httpx2 as h\nh.Client(timeout=1)",
        "from httpx2 import Client\nClient(timeout=1)",
        "from httpx2 import AsyncClient as C\nC(trust_env=True)",
        "import urllib.request\nurllib.request.urlopen('u')",
        "import urllib.request as r\nr.urlopen('u')",
        "from urllib import request\nrequest.urlopen('u')",
        "from urllib.request import urlopen\nurlopen('u')",
    ],
)
def test_the_scan_detects_a_client_without_the_guard(code: str) -> None:
    assert _offenders(code) == [2]


def test_the_scan_accepts_a_guarded_client() -> None:
    assert _offenders("import httpx2\nhttpx2.Client(timeout=1, trust_env=False)") == []


def test_the_scan_accepts_renamed_guarded_clients_and_an_opener() -> None:
    assert _offenders("import httpx2 as h\nh.Client(trust_env=False)") == []
    assert _offenders("from httpx2 import Client\nClient(trust_env=False)") == []
    assert _offenders("import urllib.request\nurllib.request.build_opener().open('u')") == []
