"""Loaded by the child interpreters of the tests through `PYTHONPATH`, before the package runs.

`conftest.py` keeps the real credential store away from the test process, not from a child: an empty
`LOCAL_DELEGATE_WEB_TOKEN` falls back to the store, so on a machine that keeps a port token there
the daemon of a test demanded it and answered 401 to everything.
"""

from local_delegate import credential_store, keychain


class _NoCredentials:
    name = "none"

    def read(self, service: str) -> str | None:
        return None


credential_store._override = _NoCredentials()
keychain.SECURITY_COMMAND = ("/nonexistent/local-delegate-test/security",)
