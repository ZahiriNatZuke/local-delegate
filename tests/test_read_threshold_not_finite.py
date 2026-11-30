"""S-8 (T88): `nan`, `inf` o un valor negativo en `LD_HOOK_READ_SUGGEST_KB` cuentan como no válidos."""

from __future__ import annotations

import pytest

from local_delegate.resources.hooks import read_classifier as classifier

VAR = classifier.SUGGEST_KB_VARIABLE
DEFAULT_BYTES = int(classifier.SUGGEST_KB_DEFAULT * 1024)


@pytest.mark.parametrize("raw", ["nan", "NaN", "inf", "-inf", "-3", "mal", ""])
def test_invalid_threshold_falls_back_to_the_default(raw):
    assert classifier.prefilter_config({VAR: raw})["min_bytes"] == DEFAULT_BYTES


@pytest.mark.parametrize("raw", ["nan", "inf", "-3"])
def test_summarizable_uses_the_default_for_an_invalid_threshold(tmp_path, raw):
    path = tmp_path / "big.md"
    path.write_bytes(b"x" * (DEFAULT_BYTES + 1024))
    env = {VAR: raw}
    assert classifier.summarizable(str(path), path.stat().st_size, env) is True
    small = tmp_path / "small.md"
    small.write_bytes(b"x" * 1024)
    assert classifier.summarizable(str(small), 1024, env) is False


def test_threshold_truncation_matches_strict_comparison():
    env = {VAR: "8.0009"}
    min_bytes = classifier.prefilter_config(env)["min_bytes"]
    for size in (min_bytes, min_bytes + 1):
        assert (size > min_bytes) == (size / 1024 > 8.0009)
