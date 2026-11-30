"""`benchmark --n-cpu-moe` solo etiqueta: el nombre nuevo es `--label-n-cpu-moe` (#734, REQ-007)."""

import argparse

from local_delegate import benchmark


def _parse(extra):
    parser = argparse.ArgumentParser()
    benchmark.add_parser(parser.add_subparsers())
    base = ["benchmark", "--model", "m", "--label", "l", "--cases", "c", "--output", "o"]
    return parser.parse_args([*base, *extra])


def test_new_name_labels_without_warning(capsys):
    assert _parse(["--label-n-cpu-moe", "12"]).n_cpu_moe == 12
    assert capsys.readouterr().err == ""


def test_old_name_still_works_and_warns_it_only_labels(capsys):
    assert _parse(["--n-cpu-moe", "7"]).n_cpu_moe == 7
    err = capsys.readouterr().err
    assert "--label-n-cpu-moe" in err and "etiqueta" in err or "labels" in err


def test_default_is_none(capsys):
    assert _parse([]).n_cpu_moe is None
    assert capsys.readouterr().err == ""
