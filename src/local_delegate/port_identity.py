"""Who is behind the port, before the token goes there (REQ-017).

Any program can hold the port while the daemon is down, and a permanent token sent to it is a token
given away. So whoever is about to send it asks first for a proof: `GET /api/identity` with a random
nonce answers an HMAC keyed with the token, which only somebody who has it can compute.

A leaf with nothing but the standard library: the reading hook of Codex uses it too.
"""

from __future__ import annotations

import hashlib
import hmac
import http.client
import json
import re
import secrets
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Iterable

PATH = "/api/identity"
_DOMAIN = "ld-identity|v1|"
#: The nonce is lower-case hex, 16 to 64 characters: nothing else is signed.
_NONCE = re.compile(r"[0-9a-f]{16,64}")
_MAX_ANSWER = 4096

#: What the listener turned out to be.
PROVEN = "proven"  # it has one of the tokens
OTHER = "other"  # ours by its answer, with a token that is none of these
OPEN = "open"  # it says it has no token
STRANGER = "stranger"  # it answers something else
SILENT = "silent"  # nobody answers


def proof(token: str, nonce: object) -> str | None:
    """HMAC-SHA256 of the nonce keyed with the token, or ``None`` with no token or a bad nonce."""
    if not token or not isinstance(nonce, str) or not _NONCE.fullmatch(nonce):
        return None
    message = f"{_DOMAIN}{nonce}".encode("ascii")
    return hmac.new(token.encode("utf-8"), message, hashlib.sha256).hexdigest()


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """The proof is of whoever holds that port, not of where it sends the question."""

    def redirect_request(self, *_args: object, **_kwargs: object) -> None:
        return None


def _ask(url: str, nonce: str, timeout: float) -> tuple[int, object]:
    parts = urllib.parse.urlsplit(url)
    question = f"{parts.scheme}://{parts.netloc}{PATH}?nonce={nonce}"
    # No proxy, like every other question to the daemon.
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect)
    try:
        with opener.open(question, timeout=timeout) as response:
            status, raw = response.status, response.read(_MAX_ANSWER)
    except urllib.error.HTTPError as exc:
        with exc:
            status, raw = exc.code, exc.read(_MAX_ANSWER)
    try:
        return status, json.loads(raw)
    except ValueError:
        return status, None


def identify(url: str, tokens: Iterable[str], timeout: float = 1.0) -> tuple[str, str]:
    """`(state, token)`: which of ``tokens`` the listener of ``url`` proves to have. The token is
    empty unless the state is `PROVEN`, and none of them travels."""
    nonce = secrets.token_hex(16)
    try:
        status, answer = _ask(url, nonce, timeout)
    except (OSError, http.client.HTTPException, ValueError):
        return SILENT, ""
    data = answer if isinstance(answer, dict) else {}
    if status == 404 and data.get("error") == "no_token":
        return OPEN, ""
    given = data.get("proof")
    if status != 200 or not isinstance(given, str):
        return STRANGER, ""
    for token in tokens:
        expected = proof(token, nonce)
        if expected and hmac.compare_digest(expected.encode(), given.encode("utf-8", "replace")):
            return PROVEN, token
    return OTHER, ""
