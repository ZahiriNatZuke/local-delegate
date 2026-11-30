"""REQ-060: no system program is launched by a bare name.

A bare ``schtasks`` / ``nvidia-smi`` / ``powershell`` handed to ``subprocess`` is looked up by the
operating system (on Windows the current folder comes first), so a planted binary would run with
the user's rights. The code resolves them first with ``autostart.resolve_argv`` (the System32
folder, the fixed system folders, or the absolute ``PATH`` folders).

The first half walks the source with ``ast`` and fails on a ``subprocess`` call whose program is a
bare literal, or an opaque variable that is not in ``EXCEPTIONS`` with its reason. The second half
runs the resolver and the default entry points.
"""

from __future__ import annotations

import ast
import os
import subprocess
import sys
import warnings
from pathlib import Path

import pytest

from local_delegate import autostart, hardware, update
from local_delegate.web import sysinfo

SRC = Path(__file__).resolve().parents[1] / "src" / "local_delegate"

_SUBPROCESS_FUNCTIONS = {"run", "Popen", "check_output", "check_call", "call"}
#: Injectable stand-ins for ``subprocess.run`` / ``Popen`` used by the code (``run=subprocess.run``).
_INJECTED_NAMES = {"run", "popen"}
_WRAPPERS = {"resolve_argv"}

#: ``(file, enclosing function)`` -> why a program held in a variable is safe without resolving.
EXCEPTIONS = {
    ("autostart.py", "ensure_backend"): "args[0] is the absolute llama-swap from _find_exe()",
    ("keychain.py", "_query"): "SECURITY_COMMAND is the absolute /usr/bin/security",
    ("credential_store.py", "_run"): "commands come from fixed tuples; T91 owns this file",
}


def _is_subprocess_call(node: ast.Call) -> bool:
    func = node.func
    if isinstance(func, ast.Attribute) and isinstance(func.value, ast.Name):
        if func.value.id == "subprocess" and func.attr in _SUBPROCESS_FUNCTIONS:
            return True
        return func.value.id == "asyncio" and func.attr == "create_subprocess_exec"
    return isinstance(func, ast.Name) and func.id in _INJECTED_NAMES


def _has_path(text: str) -> bool:
    return "/" in text or "\\" in text


def _problem(node: ast.Call) -> str | None:
    """Why this call launches a program by a bare name, or ``None`` if it does not."""
    if not node.args:
        return None
    first = node.args[0]
    if isinstance(first, ast.Call):
        func = first.func
        name = func.attr if isinstance(func, ast.Attribute) else getattr(func, "id", "")
        return None if name in _WRAPPERS else "program comes from a call that is not resolve_argv"
    if isinstance(first, ast.List | ast.Tuple):
        if not first.elts:
            return None
        head = first.elts[0]
        if isinstance(head, ast.Constant) and isinstance(head.value, str):
            return None if _has_path(head.value) else f"bare program name {head.value!r}"
        return None  # sys.executable, a resolved exe variable, *COMMAND ...
    if isinstance(node.func, ast.Name):
        return None  # injectable `run(x)` whose argument is not a list literal: not a program
    return "program held in a variable that is not resolved"


def scan(source: str, filename: str) -> list[tuple[str, int, str]]:
    """``(function, line, problem)`` for every offending call in ``source``."""
    found: list[tuple[str, int, str]] = []

    def visit(node: ast.AST, function: str) -> None:
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            function = node.name
        if isinstance(node, ast.Call) and _is_subprocess_call(node):
            problem = _problem(node)
            if problem and (filename, function) not in EXCEPTIONS:
                found.append((function, node.lineno, problem))
        for child in ast.iter_child_nodes(node):
            visit(child, function)

    with warnings.catch_warnings():
        warnings.simplefilter("ignore")  # invalid escapes in unrelated sources are not our concern
        tree = ast.parse(source, filename)
    visit(tree, "<module>")
    return found


def test_no_system_program_is_launched_by_a_bare_name():
    offenders = []
    for path in sorted(SRC.rglob("*.py")):
        for function, line, problem in scan(path.read_text(encoding="utf-8"), path.name):
            offenders.append(f"{path.relative_to(SRC).as_posix()}:{line} {function}: {problem}")
    assert offenders == [], "\n".join(offenders)


def test_every_exception_still_points_at_a_real_call():
    """An exception whose function lost its call (or moved) must be removed."""
    for (filename, function), reason in EXCEPTIONS.items():
        assert reason
        matches = list(SRC.rglob(filename))
        assert matches, filename
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            tree = ast.parse(matches[0].read_text(encoding="utf-8"))
        calls = [
            call
            for fn in ast.walk(tree)
            if isinstance(fn, ast.FunctionDef) and fn.name == function
            for call in ast.walk(fn)
            if isinstance(call, ast.Call) and _is_subprocess_call(call)
        ]
        assert calls, f"{filename}:{function} has no subprocess call: drop the exception"


@pytest.mark.parametrize(
    "source",
    [
        'import subprocess\nsubprocess.run(["schtasks", "/Query"])\n',
        'import subprocess\nsubprocess.Popen(("nvidia-smi",))\n',
        "import subprocess\ndef f(argv):\n    subprocess.run(argv)\n",
        'import subprocess\nsubprocess.run(helper(["tasklist"]))\n',
        'def f(run):\n    run(["typeperf", "-sc", "1"])\n',
    ],
)
def test_the_scanner_flags_a_bare_name(source):
    """Positive control: the scanner does fire, so a clean run above means something."""
    assert scan(source, "x.py") != []


@pytest.mark.parametrize(
    "source",
    [
        "import subprocess, sys\nsubprocess.run([sys.executable, '-c', 'pass'])\n",
        "import subprocess\nsubprocess.run(['C:/Windows/System32/schtasks.exe', '/Query'])\n",
        "import subprocess\nsubprocess.run(autostart.resolve_argv(['schtasks', '/Query']))\n",
        "import subprocess\nsubprocess.run([exe, '--version'])\n",
    ],
)
def test_the_scanner_accepts_resolved_programs(source):
    assert scan(source, "x.py") == []


# --- the resolver and the default entry points -------------------------------------------------------


@pytest.mark.skipif(sys.platform != "win32", reason="System32")
@pytest.mark.parametrize("name", ["schtasks", "tasklist", "typeperf", "powershell"])
def test_windows_programs_resolve_into_system32(name):
    path = Path(autostart.resolve_argv([name, "x"])[0])
    root = Path(os.environ.get("SystemRoot") or "C:\\Windows")
    assert path.is_absolute() and path.is_file()
    assert (root / "System32").resolve() in path.resolve().parents


def test_a_program_with_a_path_is_left_alone():
    given = str(Path(sys.executable))
    assert autostart.resolve_argv([given, "-V"]) == [given, "-V"]


def test_a_missing_program_is_an_oserror_like_before(monkeypatch):
    monkeypatch.setattr(autostart, "which_absolute", lambda _name: None)
    with pytest.raises(FileNotFoundError):
        autostart.resolve_argv(["no-such-program-xyz", "-v"])


def test_the_current_folder_is_never_searched(monkeypatch, tmp_path):
    planted = tmp_path / ("nvidia-fake.exe" if sys.platform == "win32" else "nvidia-fake")
    planted.write_text("", encoding="utf-8")
    planted.chmod(0o755)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("PATH", "")
    assert autostart.system_exe("nvidia-fake") is None


def test_the_default_entry_points_launch_the_absolute_path(monkeypatch):
    seen: list[list[str]] = []

    def fake_run(argv, *args, **kwargs):
        seen.append(list(argv))
        return subprocess.CompletedProcess(argv, 1, "", "")

    monkeypatch.setattr(subprocess, "run", fake_run)
    # A runner without these programs (Linux CI has no `nvidia-smi`) still resolves them absolute.
    real = autostart.system_exe
    monkeypatch.setattr(
        autostart,
        "system_exe",
        lambda name: real(name) or str(Path("/opt/fake-bin", name).resolve()),
    )
    update._default_runner(["schtasks", "/Query"])
    hardware._default_runner(["nvidia-smi", "--query-gpu=name"])
    sysinfo.vram_stats()
    sysinfo._nvidia_smi_proc_vram()
    assert seen
    for argv in seen:
        assert Path(argv[0]).is_absolute(), argv
