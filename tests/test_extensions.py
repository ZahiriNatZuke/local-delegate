"""The core's extension points (REQ-016, REQ-017, REQ-018), with one test per path of REQ-017.

Nothing is installed: the entry points are simulated over the modules of `tests/fixtures/extensions`
(`install_extensions`), and one test writes a real `dist-info` in a temporary folder.
"""

from __future__ import annotations

import importlib
import importlib.metadata
import os
import subprocess
import sys
from pathlib import Path

import pytest

from local_delegate import extensions

FIXTURES = Path(__file__).parent / "fixtures" / "extensions"
SRC = Path(extensions.__file__).resolve().parents[1]


def _entry(name: str, module: str) -> importlib.metadata.EntryPoint:
    return importlib.metadata.EntryPoint(name, f"{module}:register", extensions.GROUP)


HEALTHY = _entry("healthy", "healthy_extension")
MISSING = _entry("missing", "missing_import_extension")
RAISING = _entry("raising", "raising_extension")


@pytest.fixture
def install_extensions(monkeypatch):
    """`install(entry, ...)` or `install(name=register)`: those extensions and no others."""
    monkeypatch.syspath_prepend(str(FIXTURES))

    class Inline:
        dist = None

        def __init__(self, name, register):
            self.name, self.value, self._register = name, name, register

        def load(self):
            return self._register

    def install(*entries, **registers):
        found = [*entries, *(Inline(n, r) for n, r in registers.items())]
        monkeypatch.setattr(
            extensions, "_entry_points", lambda: sorted(found, key=lambda e: e.name)
        )
        extensions.reset()
        return extensions.load()

    yield install
    extensions.reset()


@pytest.fixture
def healthy(install_extensions):
    install_extensions(HEALTHY)
    module = importlib.import_module("healthy_extension")
    module.clear()
    return module


# --- T8: discovery, registry and state ----------------------------------------------------------


def test_no_extension_installed_is_empty_and_open(install_extensions):
    loaded = install_extensions()
    assert loaded.extensions == []
    assert not loaded.gate_required and not loaded.watches_calls


def test_healthy_extension_registers_every_hook(install_extensions):
    loaded = install_extensions(HEALTHY)
    assert loaded.extensions == [{"name": "healthy", "version": None, "ok": True, "error": None}]
    registry = loaded.registry
    hooks = [
        *registry.authenticators,
        *registry.call_guards,
        *registry.event_sinks,
        *registry.policy_providers,
        *registry.web_routers,
        *registry.commands,
    ]
    assert len(hooks) == 7 and {h.extension for h in hooks} == {"healthy"}
    assert registry.web_routers[0].kinds == {"admin", "user"}
    assert registry.web_routers[1].kinds == {"admin"}
    assert loaded.gate_required and loaded.watches_calls


@pytest.mark.parametrize(
    ("entry", "error"), [(MISSING, "a_module_that_is_not_installed"), (RAISING, "went wrong")]
)
def test_extension_that_does_not_load_is_kept_as_broken(install_extensions, entry, error):
    loaded = install_extensions(entry, HEALTHY)
    assert loaded.broken == [entry.name]
    state = next(e for e in loaded.extensions if e["name"] == entry.name)
    assert state["ok"] is False and error in state["error"]
    # The healthy one still counts, and nothing the broken one registered is left.
    assert {h.extension for h in loaded.registry.authenticators} == {"healthy"}


def test_broken_extension_alone_requires_the_gate(install_extensions):
    assert install_extensions(RAISING).gate_required
    assert install_extensions(MISSING).gate_required


def test_extension_that_exits_on_import_is_broken_and_does_not_stop_the_process(
    install_extensions,
):
    def register(_registry):
        raise SystemExit(3)

    assert install_extensions(leaving=register).broken == ["leaving"]


def test_unreadable_entry_points_are_not_no_extensions(install_extensions, monkeypatch):
    def fail():
        raise OSError("broken metadata")

    monkeypatch.setattr(extensions, "_entry_points", fail)
    extensions.reset()
    loaded = extensions.load()
    assert loaded.gate_required and "broken metadata" in loaded.extensions[0]["error"]


def _lambda(*_args):
    return None


@pytest.mark.parametrize(
    "register",
    [
        lambda r: r.add_authenticator("not callable"),
        lambda r: r.add_web_router(object()),
        lambda r: r.add_web_router(type("R", (), {"routes": []})(), kinds="user"),
        lambda r: r.add_web_router(type("R", (), {"routes": []})(), kinds=("root",)),
        lambda r: r.add_web_router(type("R", (), {"routes": []})(), kinds=()),
        lambda r: r.add_cli("hook", _lambda, _lambda),
        lambda r: r.add_cli("--bad", _lambda, _lambda),
        lambda r: (r.add_cli("twin", _lambda, _lambda), r.add_cli("twin", _lambda, _lambda)),
    ],
)
def test_invalid_registration_breaks_the_extension(install_extensions, register):
    assert install_extensions(wrong=register).broken == ["wrong"]


def test_registry_is_closed_after_register(install_extensions):
    kept = []
    install_extensions(late=kept.append)
    with pytest.raises(RuntimeError):
        kept[0].add_authenticator(_lambda)
    with pytest.raises(RuntimeError):
        extensions.load().registry.add_call_guard(_lambda)


def test_identity_and_decision_refuse_unknown_values():
    with pytest.raises(ValueError):
        extensions.Identity("ana", "root")
    with pytest.raises(ValueError):
        extensions.PolicyDecision("maybe", "enforce")
    with pytest.raises(ValueError):
        extensions.PolicyDecision("block", "loose")


def test_installed_distribution_is_found_with_its_version(tmp_path, monkeypatch):
    """Through the real metadata, not the simulated entry points."""
    info = tmp_path / "ld_sample-1.2.3.dist-info"
    info.mkdir()
    (info / "METADATA").write_text(
        "Metadata-Version: 2.1\nName: ld-sample\nVersion: 1.2.3\n", encoding="utf-8"
    )
    (info / "entry_points.txt").write_text(
        f"[{extensions.GROUP}]\nsample = ld_sample:register\n", encoding="utf-8"
    )
    (tmp_path / "ld_sample.py").write_text("def register(registry): pass\n", encoding="utf-8")
    monkeypatch.syspath_prepend(str(tmp_path))
    extensions.reset()
    try:
        state = next(e for e in extensions.load().extensions if e["name"] == "sample")
        assert state == {"name": "sample", "version": "1.2.3", "ok": True, "error": None}
    finally:
        extensions.reset()


def test_importing_and_loading_does_not_pull_the_server():
    code = (
        "import sys; from local_delegate import extensions; extensions.load();"
        "extensions.policy_files('x.txt');"
        "print([m for m in ('fastapi', 'starlette', 'mcp', 'uvicorn', 'httpx2',"
        " 'local_delegate.server', 'local_delegate.config') if m in sys.modules])"
    )
    out = subprocess.run(
        [sys.executable, "-c", code],
        capture_output=True,
        text=True,
        timeout=60,
        check=True,
        env={**os.environ, "PYTHONPATH": str(SRC)},
    )
    assert out.stdout.strip() == "[]"


# --- T8: policy files ---------------------------------------------------------------------------


def _policy(folder: Path) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    file = folder / extensions.POLICY_FILENAME
    file.write_text("", encoding="utf-8")
    return file


def _inside(files: list[Path], root: Path) -> list[Path]:
    return [f for f in files if f.is_relative_to(root)]


def test_policy_files_of_every_ancestor_nearest_first(tmp_path):
    top, low = _policy(tmp_path / "repo"), _policy(tmp_path / "repo" / "a" / "b")
    _policy(tmp_path / "other")
    target = tmp_path / "repo" / "a" / "b" / "c" / "missing.txt"
    assert _inside(extensions.policy_files(target), tmp_path) == [low, top]
    dotted = tmp_path / "other" / ".." / "repo" / "x.txt"
    assert _inside(extensions.policy_files(dotted), tmp_path) == [top]


def test_policy_files_by_the_written_path_and_the_real_one(tmp_path):
    written, real = _policy(tmp_path / "repo"), _policy(tmp_path / "vault")
    try:
        (tmp_path / "repo" / "link").symlink_to(tmp_path / "vault", target_is_directory=True)
    except OSError:
        pytest.skip("symlinks need a privilege here")
    found = _inside(extensions.policy_files(tmp_path / "repo" / "link" / "x.txt"), tmp_path)
    # Through the link the vault's file shows up twice (as written and as real): both are kept.
    assert written in found and real in found


def test_policy_file_that_cannot_be_looked_at_counts_as_present(tmp_path, monkeypatch):
    folder = tmp_path / "repo"
    folder.mkdir()
    hidden = folder / extensions.POLICY_FILENAME
    original = os.lstat

    def lstat(path, *args, **kwargs):
        if os.fspath(path) == str(hidden):
            raise PermissionError(13, "denied")
        return original(path, *args, **kwargs)

    monkeypatch.setattr(extensions.os, "lstat", lstat)
    assert hidden in extensions.policy_files(folder / "x.txt")


def test_policy_files_refuses_a_null_character():
    with pytest.raises(ValueError):
        extensions.policy_files("a\0b")


def test_policy_file_beyond_the_windows_path_limit_is_seen(tmp_path):
    folder = tmp_path
    while len(str(folder)) < 270:
        folder = folder / ("d" * 40)
    system = extensions._system_path(str(folder))
    os.makedirs(system)
    file = folder / extensions.POLICY_FILENAME
    with open(extensions._system_path(str(file)), "w", encoding="utf-8"):
        pass
    assert file in extensions.policy_files(folder / "x.txt")
