"""Loaded by the child interpreters of the tests through `PYTHONPATH`, before the package runs.

`conftest.py` keeps the real credential store away from the test process, not from a child: this
does. The port token of a child lives in its data folder, and nothing of the user is read or written.
"""

import os

os.environ["LOCAL_DELEGATE_CREDENTIAL_STORE"] = "file"
