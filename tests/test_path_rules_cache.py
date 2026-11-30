"""The resolved-bases cache of `path_rules.check` (REQ-061): same answer, short life."""

from __future__ import annotations

import os
import time
from pathlib import Path

import pytest

from local_delegate.resources.hooks import path_rules


def _env(home: Path) -> dict[str, str]:
    return {
        "HOME": str(home),
        "USERPROFILE": str(home),
        "APPDATA": str(home / "AppData" / "Roaming"),
        "PROGRAMDATA": str(home.parent / "ProgramData"),
    }


@pytest.fixture(autouse=True)
def _fresh_cache():
    path_rules.clear_rules_cache()
    yield
    path_rules.clear_rules_cache()


@pytest.fixture
def home(tmp_path) -> Path:
    home = tmp_path / "home"
    home.mkdir()
    return home


def _corpus(home: Path) -> list[str]:
    return [
        str(home / ".ssh" / "id_rsa"),
        str(home / ".aws" / "credentials"),
        str(home / "notes.txt"),
        str(home / "project" / ".git" / "hooks" / "pre-commit"),
        str(home / ".claude" / "settings.json"),
        str(
            home
            / "AppData"
            / "Roaming"
            / "Microsoft"
            / "Windows"
            / "Start Menu"
            / "Programs"
            / "Startup"
            / "x.cmd"
        ),
    ]


def test_cached_result_equals_cold_result(home):
    env = _env(home)
    for mode in (path_rules.READ, path_rules.WRITE):
        for item in _corpus(home):
            path_rules.clear_rules_cache()
            fresh = path_rules.check(item, mode, environ=env)
            warm = path_rules.check(item, mode, environ=env)
            again = path_rules.check(item, mode, environ=env)
            assert fresh == warm == again


def test_second_call_does_not_resolve_bases_again(home, monkeypatch):
    env = _env(home)
    calls = []
    real = path_rules._forms
    monkeypatch.setattr(path_rules, "_forms", lambda p: calls.append(p) or real(p))
    path_rules.check(str(home / "a.txt"), path_rules.READ, environ=env)
    first = len(calls)
    assert first > 10
    path_rules.check(str(home / "b.txt"), path_rules.READ, environ=env)
    assert len(calls) - first <= 2  # only the checked path itself


def test_entry_expires_so_a_new_link_is_seen(home, monkeypatch):
    env = _env(home)
    now = [1000.0]
    monkeypatch.setattr(path_rules.time, "monotonic", lambda: now[0])
    calls = []
    real = path_rules._forms
    monkeypatch.setattr(path_rules, "_forms", lambda p: calls.append(p) or real(p))
    path_rules.check(str(home / "a.txt"), path_rules.READ, environ=env)
    n = len(calls)
    now[0] += path_rules.RULES_CACHE_SECONDS - 1
    path_rules.check(str(home / "a.txt"), path_rules.READ, environ=env)
    assert len(calls) - n <= 2
    n = len(calls)
    now[0] += 2
    path_rules.check(str(home / "a.txt"), path_rules.READ, environ=env)
    assert len(calls) - n > 10


def test_other_home_does_not_share_the_entry(tmp_path):
    h1, h2 = tmp_path / "h1", tmp_path / "h2"
    h1.mkdir()
    h2.mkdir()
    assert path_rules.check(str(h1 / ".ssh" / "id_rsa"), path_rules.READ, environ=_env(h1))
    # h2's key is protected under h2, not under h1's cached bases.
    assert path_rules.check(str(h2 / ".ssh" / "id_rsa"), path_rules.READ, environ=_env(h2))
    assert os.path.isdir(h1)


def test_deny_paths_and_llamaswap_config_are_part_of_the_key(home, tmp_path):
    env = _env(home)
    extra = tmp_path / "secret-dir"
    target = str(extra / "f.txt")
    assert path_rules.check(target, path_rules.READ, environ=env) is None
    assert path_rules.check(target, path_rules.READ, environ=env, deny_paths=[extra]) is not None
    assert path_rules.check(target, path_rules.READ, environ=env) is None
    cfg = tmp_path / "ls.yaml"
    assert path_rules.check(str(cfg), path_rules.WRITE, environ=env) is None
    assert (
        path_rules.check(str(cfg), path_rules.WRITE, environ=env, llamaswap_config=str(cfg))
        is not None
    )


def test_cache_is_bounded(home, tmp_path):
    for i in range(40):
        d = tmp_path / f"d{i}"
        path_rules.check(str(home / "a"), path_rules.READ, environ=_env(home), deny_paths=[d])
    assert len(path_rules._RULES_CACHE) <= 16


@pytest.mark.perf
def test_cached_check_is_fast(home):
    env = _env(home)
    path_rules.check(str(home / "a.txt"), path_rules.READ, environ=env)
    start = time.perf_counter()
    for _ in range(50):
        path_rules.check(str(home / "a.txt"), path_rules.READ, environ=env)
    per_call_ms = (time.perf_counter() - start) / 50 * 1000
    assert per_call_ms < 20  # loose: the card target is < 1 ms; this guards against a regression
