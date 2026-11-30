"""La CLI no cae con `UnicodeEncodeError` si la salida es un fichero cp1252 (#743, REQ-013)."""

import os
import subprocess
import sys


def test_output_to_cp1252_file_does_not_crash(tmp_path):
    out = tmp_path / "out.txt"
    code = (
        "import sys\n"
        "from local_delegate import cli\n"
        "cli._fix_stream_errors()\n"
        "print('ok \u2192 \u2705 fin')\n"
        "print('err \u2192', file=sys.stderr)\n"
    )
    env = {k: v for k, v in os.environ.items() if k not in ("PYTHONIOENCODING", "PYTHONUTF8")}
    env["PYTHONUTF8"] = "0"
    with out.open("wb") as fh:
        proc = subprocess.run(
            [sys.executable, "-X", "utf8=0", "-c", code],
            stdout=fh,
            stderr=subprocess.PIPE,
            env=env,
            check=False,
        )
    assert proc.returncode == 0, proc.stderr.decode(errors="replace")
    text = out.read_bytes().decode("cp1252", errors="replace")
    assert "ok" in text and "fin" in text
