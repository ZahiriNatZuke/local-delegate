"""The mod's prefilter ignores heredocs and quoted option values (T55, REQ-066).

`git commit -m "$(cat <<'EOF' … CHANGELOG.md … EOF)"` and `gh pr create --body "… X.md …"` quote a
file's name without reading it, yet the prefilter sent them to the classifier (a process each).
`read_classifier.prefilter_words` (Python) and `readShellWords` (`mod/read.js`) now leave out the
text of heredocs and the quoted values of options that carry spaces, and both are held here to the
same answers on the cases below and on the whole classification corpus, which loses nothing: every
file a command is classified as touching is still among the words the prefilter looks at.

JavaScript runs with `node` (skipped without it; the CI has it). Nothing here touches the backend
or the usage log.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import perf
import pytest
from test_read_classifier import ALL_ROWS, _deanonymise, classifier

ROOT = Path(__file__).resolve().parent.parent
MOD_DIR = ROOT / "src" / "local_delegate" / "resources" / "claude-plugin" / "local-delegate" / "mod"

COMMIT = (
    "git commit -m \"$(cat <<'EOF'\nfix: tell the CHANGELOG.md story\n\nSee docs/NOTES.md\nEOF\n)\""
)
PR = 'gh pr create --title "Update README.md" --body "Touches CHANGELOG.md and docs/X.md"'

#: (command, a word that must stay, a word that must go); `None` where there is no such word.
CASES = [
    (COMMIT, None, "CHANGELOG.md"),
    (COMMIT, None, "NOTES.md"),
    (PR, None, "CHANGELOG.md"),
    (PR, None, "README.md"),
    ("cat CHANGELOG.md", "CHANGELOG.md", None),
    ("cd d\ncat ../CHANGELOG.md", "../CHANGELOG.md", None),
    ('cat "docs/CHANGELOG.md"', "docs/CHANGELOG.md", None),
    ("cat 'docs/CHANGELOG.md' | head", "docs/CHANGELOG.md", None),
    ('Get-Content -Path "my notes.md"', "notes.md", None),
    ("python -c \"print(open('a.md').read())\"", "a.md", None),
    ("python - <<'EOF'\nprint(open('b.md').read())\nEOF", "b.md", None),
    ("sudo env A=1 python -c \"open('c.md')\"", "c.md", None),
    ('git log --grep="the X.md story" -- f.txt', "f.txt", "X.md"),
    ('cat -n "My Docs/big.md"', "big.md", None),
    ('Get-Content -Raw "C:/My Files/x.log"', "x.log", None),
    ('tail -f "app logs/x.log"', "x.log", None),
    ('git commit -m "see CHANGELOG.md here"', None, "CHANGELOG.md"),
    ('gh pr create --body "see X.md here"', None, "X.md"),
    ("cat it's.md", "it's.md", None),
    ('cat unterminated "CHANGELOG.md', "CHANGELOG.md", None),
    ("PowerShell: @'\nCHANGELOG.md\n'@ | Set-Content out.txt", "out.txt", "CHANGELOG.md"),
]


def _py(command: str) -> list[str]:
    return classifier.prefilter_words(command)


HARNESS = r"""
import { readShellWords } from './read.js'
import { readFileSync } from 'node:fs'
const { commands, keepVerbs, dropFlags, legacy } = JSON.parse(readFileSync('input.json', 'utf8'))
const started = Date.now()
const words = commands.map(c => readShellWords(c, legacy ? null : keepVerbs, legacy ? null : dropFlags))
console.log(JSON.stringify({ words, ms: Date.now() - started }))
"""


def _js(tmp: Path, commands: list[str], *, legacy: bool = False) -> dict:
    node = shutil.which("node")
    if node is None:
        pytest.skip("node no está en el PATH")
    for name in ("common.js", "read.js"):
        shutil.copyfile(MOD_DIR / name, tmp / name)
    (tmp / "package.json").write_text('{"type": "module"}', encoding="utf-8")
    (tmp / "harness.js").write_text(HARNESS, encoding="utf-8")
    config = classifier.prefilter_config({})
    (tmp / "input.json").write_text(
        json.dumps(
            {
                "commands": commands,
                "keepVerbs": config["text_keep_verbs"],
                "dropFlags": config["text_drop_flags"],
                "legacy": legacy,
            }
        ),
        encoding="utf-8",
    )
    done = subprocess.run(
        [node, "harness.js"], cwd=tmp, capture_output=True, text=True, timeout=120
    )
    assert done.returncode == 0, done.stderr[-2000:]
    return json.loads(done.stdout.strip().splitlines()[-1])


def _corpus_commands() -> list[str]:
    return [
        _deanonymise(row["command"]) for row in ALL_ROWS if row["tool"] in ("Bash", "PowerShell")
    ]


@pytest.mark.parametrize(("command", "stays", "goes"), CASES)
def test_python_prefilter_words(command, stays, goes):
    words = _py(command)
    if stays:
        assert any(stays in word for word in words), words
    if goes:
        assert not any(goes in word for word in words), words


def test_the_classifier_reaches_no_file_for_the_two_commands():
    """The classifier itself reaches no file for them, and still reads the two that must stay."""
    assert classifier.classify_shell(COMMIT) == []
    assert classifier.classify_shell(PR) == []
    cat = classifier.classify_shell("cat CHANGELOG.md")
    assert [(a.kind, a.path) for a in cat] == [("read", "CHANGELOG.md")]
    cd = classifier.classify_shell("cd d\ncat ../CHANGELOG.md")
    assert [a.kind for a in cd] == ["read"] and cd[0].path.endswith("CHANGELOG.md")


def test_js_and_python_give_the_same_words(tmp_path):
    commands = [case[0] for case in CASES] + _corpus_commands()
    got = _js(tmp_path, commands)["words"]
    assert len(got) == len(commands)
    different = [(c, p, j) for c, p, j in zip(commands, map(_py, commands), got) if p != j]
    assert not different, different[:3]


def test_nothing_of_the_corpus_is_lost():
    """Every file a corpus command is classified as touching stays among the prefilter's words.

    What counts is what the old prefilter saw (every word of the command) and the new one loses."""
    commands = _corpus_commands()
    assert len(commands) > 300
    checked = 0
    lost = []
    for command in commands:
        words = _py(command)
        before = classifier._plain_words(command)
        for access in classifier.classify_shell(command):
            if not access.path:
                continue
            name = access.path.replace("\\", "/").rsplit("/", 1)[-1]
            if not any(name in word for word in before):
                continue  # not a word of the command (the classifier's own artefact): never seen
            checked += 1
            if not any(name in word for word in words):
                lost.append((command, access.path))
    assert checked > 100
    assert not lost, lost[:3]


def test_js_keeps_a_quoted_path_after_a_flag_and_drops_free_text(tmp_path):
    """`cat -n "My Docs/big.md"` keeps its path in the mod too; `-m "…"` and `--body "…"` still go."""
    cases = [case for case in CASES if case[1] or case[2]]
    got = _js(tmp_path, [case[0] for case in cases])["words"]
    for (command, stays, goes), words in zip(cases, got):
        if stays:
            assert any(stays in word for word in words), (command, words)
        if goes:
            assert not any(goes in word for word in words), (command, words)


def test_without_the_lists_nothing_is_dropped(tmp_path):
    """An older Python sends no lists: the mod keeps every word, as before the prefilter change."""
    got = _js(tmp_path, [COMMIT, PR], legacy=True)["words"]
    assert any("CHANGELOG.md" in word for word in got[0])
    assert any("CHANGELOG.md" in word for word in got[1])


def test_the_config_carries_the_lists_and_they_are_plain_names():
    config = classifier.prefilter_config({})
    assert {"python", "bash", "powershell"} <= set(config["text_keep_verbs"])
    assert {"-m", "--message", "--body"} <= set(config["text_drop_flags"])
    assert "-path" not in config["text_drop_flags"]
    assert all(flag.startswith("-") and flag == flag.lower() for flag in config["text_drop_flags"])
    json.dumps(config)


def _hostile(n: int) -> list[str]:
    """Untrusted text: unclosed quotes, escapes and heredoc openers, scaled by `n`."""
    return [
        '"' * n,
        "'" * n,
        'a "' + "\\" * n,
        "cat <<EOF " * (n // 10) + "\n" + "x\n" * (n // 10),
        "@'" * (n // 2),
        "-m " + '"x ' * (n // 2),
    ]


@pytest.mark.perf
def test_hostile_input_stays_linear():
    small, big = _hostile(5_000), _hostile(50_000)
    perf.assert_linear(
        lambda: [_py(c) for c in small],
        lambda: [_py(c) for c in big],
        size_ratio=10,
        label="prefilter_words",
    )


@pytest.mark.real_io
def test_hostile_input_stays_fast_in_the_mod(tmp_path):
    # A real `node` process: its own clock, with room for the start of the process.
    out = _js(tmp_path, _hostile(50_000))
    assert out["ms"] < 5000
