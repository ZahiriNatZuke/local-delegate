"""Every path that a call may touch, for the policy gate (REQ-019).

`read_classifier.accesses` answers «what is THE read of this call», so a doubt names nothing. The gate
asks another question, «which files could it touch», where a doubt adds a path: one that no policy
rule matches costs nothing. Hence a pass of its own, which shares nothing with what the read block
counts: its own scanner of the shell (quotes, comments, here-documents, every redirection), every
stage of a pipe, every operand, and the commands wrapped in another one.

**The safety net:** a verb that nobody here knows counts each of its words as a file it reads (if
there is such a file) and as one it writes (which only matters if it names a protected file).

What only running the command can tell stays out: a variable, what a program opens by itself, the
files under a folder that a recursive command walks. When a cap of this analysis is reached it raises
`Unsure`, and the gate denies if there is a policy file in sight.

Standard library only, and no regular expression over the whole command: one pass over its text.
"""

from __future__ import annotations

import errno
import fnmatch
import os
import re
import stat
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass, field
from itertools import pairwise

try:  # as `local_delegate.resources.hooks.policy_paths`
    from . import read_classifier as rc
except ImportError:  # as a loose module of the hooks folder
    import read_classifier as rc

#: `extensions.POLICY_FILENAME`; a test keeps them the same.
POLICY_FILENAME = ".local-delegate-policy.toml"
#: Names of the files that turn the gate on or off (`extensions.is_protected_config`).
CONFIG_NAMES = frozenset(
    {"policy-required", "settings.json", "settings.local.json", "hooks.json", "config.toml"}
)

_MAX_FOLDERS = 64
_MAX_GLOB_MATCHES = 200
_MAX_WRAPPED = 4
_MAX_BRACES = 128
_MAX_STRINGS = 2000
_MAX_NESTING = 12

BASH, POWERSHELL, CMD = "bash", "powershell", "cmd"

#: `(kind, absolute path)`. `read`: its content may reach the assistant or leave its folder. `write`:
#: it is only written, created or deleted. `edit`: both. `link`: the command makes a link to it.
#: `move`: the path itself is moved, renamed or deleted (given along with its `write` or `edit`).
Touch = tuple[str, str]


class Unsure(Exception):
    """A cap of the analysis was reached. `paths`: where else to look for a policy file."""

    def __init__(self, cause: str, paths: Iterable[str] = ()) -> None:
        super().__init__(cause)
        self.paths = list(paths)


# --- The scanner ----------------------------------------------------------------------------------


@dataclass
class Token:
    text: str
    operator: bool = False


@dataclass
class Scan:
    tokens: list[Token] = field(default_factory=list)
    bodies: list[str] = field(default_factory=list)  # of here-documents and here-strings
    inner: list[str] = field(default_factory=list)  # the commands a word or a body substitutes


_PLAIN = re.compile(r"[^\s'\"\\`$|;<>()&{}#^@!?*+]+")
_KEEPS_BACKSLASH = re.compile(r"[\w.\-]")
_DUPLICATED = re.compile(r"&(?:\d{1,4}|-)(?=[\s;|&()<>]|$)")


def _quote_end(text: str, start: int, escape: str) -> int:
    """The index of the `"` that closes the text starting at `start`, or -1. A `$(…)` inside has
    quotes of its own."""
    i = start
    while i < len(text):
        if text[i] == escape:
            i += 2
        elif text[i] == '"':
            return i
        elif text.startswith("$(", i):
            i = _paren_end(text, i + 2, escape) + 1
        else:
            i += 1
    return -1


def _paren_end(text: str, start: int, escape: str) -> int:
    """The index of the `)` that closes the `(` before `start`, or the end of `text`."""
    depth, i = 1, start
    while i < len(text):
        ch = text[i]
        if ch == escape:
            i += 2
            continue
        if ch in "'\"":
            end = text.find("'", i + 1) if ch == "'" else _quote_end(text, i + 1, escape)
            if end < 0:
                return len(text)
            i = end
        elif ch in "()":
            depth += 1 if ch == "(" else -1
            if not depth:
                return i
        i += 1
    return len(text)


def _backtick_end(text: str, start: int) -> int:
    i = start
    while i < len(text) and text[i] != "`":
        i += 2 if text[i] == "\\" else 1
    return min(i, len(text))


def _substituted(text: str, dialect: str) -> list[str]:
    """The commands a double-quoted text or a here-document runs: `$(…)`, and Bash's backticks."""
    escape = "\\" if dialect == BASH else "`"
    found: list[str] = []
    i = 0
    while i < len(text):
        if text[i] == escape:
            i += 2
        elif text.startswith("$(", i):
            end = _paren_end(text, i + 2, escape)
            found.append(text[i + 2 : end])
            i = end + 1
        elif text[i] == "`":
            end = _backtick_end(text, i + 1)
            found.append(text[i + 1 : end])
            i = end + 1
        else:
            i += 1
    return found


def _ansi(text: str) -> str:
    """The text of Bash's `$'…'`."""
    try:
        return text.encode("latin-1", "backslashreplace").decode("unicode_escape")
    except UnicodeDecodeError:
        return text


class _Scanner:
    """Splits a command into words, without their quotes, and operators. Every output redirection
    is the operator `>`; one that only duplicates a descriptor (`2>&1`) is nothing."""

    def __init__(self, text: str, dialect: str) -> None:
        self.text, self.dialect = text, dialect
        self.escape = {BASH: "\\", POWERSHELL: "`", CMD: "^"}[dialect]
        self.out = Scan()
        self.word: list[str] | None = None
        self.quoted = False  # the word in course has a quote or an escape
        self.unclosed: set[str] = set()  # the quotes with no end from here on
        self.wants_delimiter = False
        self.delimiters: list[tuple[str, bool]] = []
        self.blocks: list[bool] = []
        self.last_line: dict[str, int] | None = None

    def add(self, piece: str) -> None:
        if self.word is None:
            self.word = []
        self.word.append(piece)

    def flush(self) -> None:
        if self.word is None:
            return
        text = "".join(self.word)
        if self.wants_delimiter:
            self.delimiters.append((text, self.quoted))
            self.wants_delimiter = False
        else:
            self.out.tokens.append(Token(text))
        self.word, self.quoted = None, False

    def operator(self, text: str) -> None:
        self.flush()
        self.out.tokens.append(Token(text, True))

    def run(self) -> Scan:
        text, i = self.text, 0
        while i < len(text):
            ch = text[i]
            if ch == "\n":
                self.operator("\n")
                self.wants_delimiter = False
                i = self.here_documents(i + 1)
            elif ch.isspace():
                self.flush()
                i += 1
            elif ch == "#" and self.word is None and self.dialect != CMD:
                end = text.find("\n", i)
                i = len(text) if end < 0 else end
            elif ch in "'\"":
                i = self.quote(i)
            elif ch == self.escape:
                i = self.escaped(i)
            elif ch == "`" and self.dialect == BASH:
                end = _backtick_end(text, i + 1)
                self.out.inner.append(text[i + 1 : end])
                self.add("$")  # its output: a word nobody can tell
                i = end + 1
            elif ch in "{}" and self.dialect != CMD:
                self.brace(i)
                i += 1
            elif ch in "|&;()<>":
                i = self.operators(i)
            elif self.dialect == BASH and ch in "!@?*+" and text[i + 1 : i + 2] == "(":
                # `!(x)`: a pattern with `extglob`, a subshell without it.
                end = _paren_end(text, i + 2, "\\")
                self.out.inner.append(text[i + 2 : end])
                self.add("*")
                i = end + 1
            else:
                plain = _PLAIN.match(text, i)
                self.add(plain.group() if plain else ch)
                i = plain.end() if plain else i + 1
        self.flush()
        return self.out

    def quote(self, i: int) -> int:
        text, mark, dialect = self.text, self.text[i], self.dialect
        here = dialect == POWERSHELL and self.word == ["@"]
        if here and text.startswith(("\n", "\r\n"), i + 1):
            return self.here_string(i)
        if mark in self.unclosed:
            return i + 1
        if mark == "'" and dialect == CMD:
            self.add(mark)
            return i + 1
        ansi = dialect == BASH and bool(self.word) and self.word[-1] == "$"
        if mark == '"':
            end = _quote_end(text, i + 1, self.escape)
        elif ansi:
            end = i + 1
            while end < len(text) and text[end] != "'":
                end += 2 if text[end] == "\\" else 1
            end = end if end < len(text) else -1
        else:
            end = text.find("'", i + 1)
        if end < 0:
            # It does not close: what follows is read as if nothing were quoted.
            self.unclosed.add(mark)
            return i + 1
        body = text[i + 1 : end]
        if ansi and self.word:
            self.word.pop()  # `$'…'` and `$"…"`
        if mark == '"':
            if dialect != CMD:
                self.out.inner += _substituted(body, dialect)
            body = re.sub(r'\\([\\"$`])' if dialect == BASH else r"[`^](.)", r"\1", body)
        elif ansi:
            body = _ansi(body)
        self.add(body)
        self.quoted = True
        return end + 1

    def here_string(self, i: int) -> int:
        """PowerShell's `@'…'@`, whose marks go each on a line of its own."""
        mark = self.text[i]
        end = self.text.find(f"\n{mark}@", i + 1)
        end = len(self.text) if end < 0 else end
        body = self.text[i + 1 : end]
        self.out.bodies.append(body)
        if mark == '"':
            self.out.inner += _substituted(body, POWERSHELL)
        self.word = [""]
        return end + 3

    def escaped(self, i: int) -> int:
        following = self.text[i + 1 : i + 2]
        if following == "\n":
            return i + 2  # the line goes on
        self.quoted = True
        if self.dialect == BASH and _KEEPS_BACKSLASH.fullmatch(following):
            # Perhaps a Windows path: `Lookup.variants` also tries the word without them.
            self.add("\\" + following)
        else:
            self.add(following or self.escape)
        return i + 2

    def brace(self, i: int) -> None:
        """The brace of a block or a group separates commands; any other is part of its word."""
        ch, following = self.text[i], self.text[i + 1 : i + 2]
        if self.dialect == BASH:
            alone = self.word is None and (not following or following in " \t\r\n;|&)")
            if alone:
                self.operator("\n")
            else:
                self.add(ch)
            return
        if ch == "{":
            literal = following == "}" or bool(self.word and self.word[-1][-1:] in {"$", "@"})
            self.blocks.append(not literal)
        else:
            literal = not (self.blocks.pop() if self.blocks else True)
        if literal:
            self.add(ch)
        else:
            self.operator("\n")

    def operators(self, i: int) -> int:
        text, ch = self.text, self.text[i]
        two = text[i : i + 2]
        if ch in "<>" or two == "&>":
            return self.redirection(i + (two == "&>"))
        if self.dialect == BASH and ch == "(" and self.word and self.word[-1] == "$":
            self.operator("(")
            return i + 1
        if two in {"&&", "||", "|&"}:
            self.operator("|" if two == "|&" else two)
            return i + 2
        self.operator(ch)
        return i + 1

    def redirection(self, i: int) -> int:
        text = self.text
        word = "".join(self.word or [])
        if not self.quoted and (word.isdigit() or word == "*"):
            self.word = None  # the descriptor: `2>`, `*>`
        duplicated = _DUPLICATED.match(text, i + 1)
        if duplicated:
            self.flush()
            return duplicated.end()
        if text[i] == ">":
            self.operator(">")
            return i + 1 + (text[i + 1 : i + 2] in {">", "|", "&"})
        if self.dialect == POWERSHELL and text.startswith("<#", i):
            self.flush()
            end = text.find("#>", i + 2)
            return len(text) if end < 0 else end + 2
        for mark in ("<<<", "<>"):
            if text.startswith(mark, i):
                self.operator(mark)
                return i + len(mark)
        if self.dialect == BASH and text.startswith("<<", i):
            self.operator("<<")
            self.wants_delimiter = True
            return i + 2 + (text[i + 2 : i + 3] == "-")
        self.operator("<")
        return i + 1

    def here_documents(self, i: int) -> int:
        """The index after the bodies that start at `i`. With no line that closes it, there is no
        body (`$((1<<2))`): what follows is read as commands."""
        text = self.text
        waiting, self.delimiters = self.delimiters, []
        for delimiter, quoted in waiting:
            if self.last_line is None:
                self.last_line, at = {}, 0
                for line in text.split("\n"):
                    self.last_line[line.strip()] = at
                    at += len(line) + 1
            if self.last_line.get(delimiter, -1) < i:
                continue
            start = i
            while True:
                end = text.find("\n", i)
                end = len(text) if end < 0 else end
                closes = text[i:end].strip() == delimiter
                if closes:
                    body = text[start:i]
                    i = end
                    break
                i = end + 1
            self.out.bodies.append(body)
            if not quoted:
                self.out.inner += _substituted(body, BASH)
        return i


@dataclass
class Segment:
    """One command of the line: the stages of its pipe and its redirections."""

    opened: bool = False  # it comes after `(`: its output or its words go to another command
    stages: list[list[str]] = field(default_factory=lambda: [[]])
    redirections: list[tuple[str, str]] = field(default_factory=list)
    texts: list[str] = field(default_factory=list)  # `<<< text`
    here_document: bool = False


_REDIRECTIONS = {">": "write", "<": "read", "<>": "edit", "<<<": "text"}


def segments(tokens: Sequence[Token]) -> list[Segment]:
    found = [Segment()]
    pending: str | None = None
    for token in tokens:
        current = found[-1]
        if not token.operator:
            if pending == "text":
                current.texts.append(token.text)
            elif pending:
                current.redirections.append((pending, token.text))
            else:
                current.stages[-1].append(token.text)
            pending = None
        elif token.text in _REDIRECTIONS:
            pending = _REDIRECTIONS[token.text]
        elif token.text == "<<":
            current.here_document, pending = True, None
        elif token.text == "|":
            current.stages.append([])
            pending = None
        else:
            found.append(Segment(opened=token.text == "("))
            pending = None
    return found


# --- What each command does with its words --------------------------------------------------------

#: Words in front of a command that are not it.
_KEYWORDS = frozenset(
    {
        "!", "begin", "coproc", "do", "elif", "else", "finally", "if", "process", "return", "then",
        "try", "until", "while", "{", "}",
    }
)  # fmt: skip
#: Commands that run another one, with their options that take a value apart.
_WRAPPERS: dict[str, frozenset[str]] = {
    "builtin": frozenset(),
    "busybox": frozenset(),
    "chroot": frozenset(),
    "command": frozenset(),
    "doas": frozenset({"-C", "-u"}),
    "env": frozenset({"-C", "-S", "-u", "--chdir", "--split-string", "--unset"}),
    "exec": frozenset({"-a"}),
    "ionice": frozenset({"-c", "-n"}),
    "nice": frozenset({"-n", "--adjustment"}),
    "nohup": frozenset(),
    "setsid": frozenset(),
    "stdbuf": frozenset({"-e", "-i", "-o"}),
    "sudo": frozenset(
        {
            "-C", "-D", "-R", "-T", "-U", "-g", "-h", "-p", "-r", "-t", "-u", "--chdir", "--group",
            "--host", "--prompt", "--user",
        }
    ),
    "time": frozenset({"-f", "-o", "--format", "--output"}),
    "timeout": frozenset({"-k", "-s", "--kill-after", "--signal"}),
    "winpty": frozenset(),
    "xargs": frozenset({"-E", "-I", "-L", "-P", "-a", "-d", "-n", "-s", "--arg-file"}),
}  # fmt: skip
#: Those of them with a word of their own before the command (`timeout 5 cat f`).
_OWN_WORD = frozenset({"chroot", "timeout"})
#: Options of the wrappers that take no value. Any other makes every word count.
_PLAIN_OPTIONS = frozenset(
    {"-0", "-E", "-H", "-S", "-V", "-b", "-i", "-k", "-n", "-p", "-r", "-t", "-v"}
)

_MOVES = frozenset({"cd", "chdir", "pushd", "push-location", "set-location", "sl"})
_SHELLS = frozenset({"bash", "sh", "zsh", "dash", "ksh"})
_EVALUATORS = frozenset({"eval", "iex", "invoke-expression", "trap", "watch"})
#: Commands with a `-c` that is a command of the shell.
_WITH_COMMAND = frozenset({"flock", "runuser", "script", "su"})
#: What never gives the content of the files it names, nor changes them.
_HARMLESS = frozenset(
    {
        "[", "[[", "basename", "date", "dir", "dirname", "done", "echo", "esac", "exit", "export",
        "false", "fi", "gci", "get-childitem", "get-location", "hash", "kill", "ls", "printf", "pwd",
        "readlink", "realpath", "resolve-path", "set", "sleep", "stat", "test", "test-path", "true",
        "unset", "wait", "where", "which", "whoami", "write-host", "write-output",
    }
)  # fmt: skip
#: Readers besides those of `read_classifier._FAMILY`.
_READERS = frozenset(
    {
        "base64", "cksum", "column", "comm", "cut", "diff", "file", "fmt", "fold", "get-filehash",
        "iconv", "md5sum", "paste", "rev", "sha1sum", "sha256sum", "sha512sum", "sort", "uniq", "wc",
    }
)  # fmt: skip
_RENAMES = frozenset({"ren", "rename-item", "rni"})
#: Verbs that create, empty or delete what they name.
_FILE_VERBS = frozenset(
    {
        "clc", "clear-content", "del", "erase", "md", "mkdir", "new-item", "ni", "rd", "remove-item",
        "ri", "rm", "rmdir", "tee", "tee-object", "touch", "truncate", "unlink",
    }
)  # fmt: skip
_MAKE_FOLDERS = frozenset({"md", "mkdir", "new-item", "ni"})
#: Verbs that take away the thing they name, a folder with all that is in it too.
_REMOVES = frozenset({"del", "erase", "rd", "remove-item", "ri", "rm", "rmdir", "unlink"})
_COPIES = rc._WRITE_COPY | {"install", "link", "ln"}
_COPY_MOVES = frozenset({"mi", "move", "move-item", "mv"})
_COPY_VALUES = frozenset({"-S", "-g", "-m", "-o", "--group", "--mode", "--owner", "--suffix"})
#: Commands that take from the pipe the files to work on.
_FROM_PIPE = frozenset(
    {
        "%", "cat", "clc", "clear-content", "copy", "copy-item", "cp", "cpi", "del", "erase",
        "foreach", "foreach-object", "gc", "get-content", "mi", "move", "move-item", "mv", "rd",
        "remove-item", "ren", "rename-item", "ri", "rm", "rmdir", "rni", "select-string", "sls",
        "type",
    }
)  # fmt: skip
_GIT_WRITES = frozenset({"checkout", "clean", "mv", "reset", "restore", "rm", "switch"})
_GIT_READS = frozenset({"annotate", "blame", "diff", "grep"})
#: `git show` and the like are what a program opens by itself: a written limit.
_GIT_HARMLESS = frozenset(
    {
        "add", "am", "bisect", "branch", "cherry-pick", "clone", "commit", "config", "describe",
        "fetch", "init", "log", "ls-files", "merge", "pull", "push", "rebase", "reflog", "remote",
        "rev-parse", "show", "stash", "status", "submodule", "tag", "worktree",
    }
)  # fmt: skip
_FIND_NAMES = frozenset({"-iname", "-ipath", "-name", "-path", "-wholename"})
_FIND_RUNS = frozenset({"-exec", "-execdir", "-ok", "-okdir"})
_FIND_FILES = frozenset({"-fls", "-fprint", "-fprint0", "-fprintf"})
_LINK_TYPES = frozenset({"hardlink", "junction", "symboliclink"})
_NULL_TARGETS = rc._NULL_TARGETS | {"/dev/stderr", "/dev/stdout", "/dev/tty"}
_CMD_SWITCH = re.compile(r"/[A-Za-z]{1,2}(?::.*)?")
_SHORT_WITH_T = re.compile(r"-[A-Za-z]{0,20}t")


@dataclass(frozen=True)
class Item:
    """A path as the command writes it. `loose`: it may not be one, so it is only read if there is
    such a file. `names`: `raw` is a folder that receives them; `folder`: it surely is one."""

    kind: str
    raw: str
    loose: bool = False
    names: tuple[str, ...] = ()
    folder: bool = False
    hidden: bool = False  # its wildcards match hidden files
    dialect: str = BASH


@dataclass
class Command:
    verb: str = ""
    word: str = ""  # the verb as written
    args: list[str] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)  # the words of its wrappers
    from_pipe: bool = False  # by `xargs`
    assigned: bool = False  # PowerShell's `$x = …`


def _name(word: str) -> str:
    return word.replace("\\", "/").rsplit("/", 1)[-1].lower().removesuffix(".exe")


def _operands(args: Sequence[str], values: Iterable[str] = ()) -> list[str]:
    """The words that are not options nor the value of one of `values`."""
    found: list[str] = []
    skip = ended = False
    for arg in args:
        if skip:
            skip = False
        elif ended or len(arg) < 2 or arg[0] != "-":
            found.append(arg)
        elif arg == "--":
            ended = True
        else:
            skip = arg in values or (len(arg) > 2 and arg.lower() in values)
    return found


def _named(args: Sequence[str], *names: str) -> list[str]:
    """The values of PowerShell's `-Path x` or `-Path:x`, by any prefix of the name."""
    found = []
    for index, arg in enumerate(args):
        flag, colon, value = arg.partition(":")
        if len(flag) > 1 and any(name.startswith(flag.lower()) for name in names):
            found += [value] if colon else args[index + 1 : index + 2]
    return found


def _inside_options(args: Sequence[str]) -> list[str]:
    """What an option may carry in its own word: `--file=x`, `-Path:x`, `-ox`."""
    found = []
    for arg in args:
        if len(arg) > 2 and arg[0] == "-":
            cut = min((i for i in (arg.find("="), arg.find(":")) if i > 0), default=1)
            found.append(arg[cut + 1 :])
    return found


def names_policy(raw: str) -> bool:
    """May `raw`, wildcards included, be a policy file? By its last part."""
    for text in {raw.replace("\\", "/"), raw.replace("\\", "")}:
        name = text.rstrip("/").rsplit("/", 1)[-1].lower().split(":", 1)[0].rstrip(". ")
        if (
            fnmatch.fnmatchcase(POLICY_FILENAME, name)
            if any(c in name for c in "*?[")
            else (name == POLICY_FILENAME)
        ):
            return True
    return False


def _notable(raw: str) -> bool:
    return names_policy(raw) or _name(raw) in CONFIG_NAMES


#: `(command, its dialect, do its words or its output go to another command)`.
Inner = tuple[str, str, bool]


class Analysis:
    """The paths, as written, of a command and of those it wraps."""

    def __init__(self) -> None:
        self.items: list[Item] = []
        self.moves: list[str] = []
        self.makes_folder = False
        self.dialect = BASH

    def add(
        self, kind: str, words: Iterable[str], loose: bool = False, hidden: bool = False
    ) -> None:
        hidden = hidden or self.dialect != BASH
        self.items += [
            Item(kind, raw, loose, hidden=hidden, dialect=self.dialect) for raw in words if raw
        ]

    def into(self, folder: str, names: Iterable[str], sure: bool = False) -> None:
        if kept := tuple(n for n in names if n):
            hidden = self.dialect != BASH
            item = Item(
                "write", folder, names=kept, folder=sure, hidden=hidden, dialect=self.dialect
            )
            self.items.append(item)

    def run(self, text: str, dialect: str, depth: int = 0, opened: bool = False) -> None:
        scan = _Scanner(text, dialect).run()
        inner: list[Inner] = [(piece, dialect, True) for piece in scan.inner]
        for segment in segments(scan.tokens):
            self.dialect = dialect
            segment.opened |= opened
            self.segment(segment, scan.bodies, inner)
        wrapped = [one for one in dict.fromkeys(inner) if one[0].strip()]
        if wrapped and depth >= _MAX_WRAPPED:
            for piece, inner_dialect, _opened in wrapped:
                words = [t.text for t in _Scanner(piece, inner_dialect).run().tokens]
                self.add("edit", words, loose=True)
            raise Unsure("too_nested")
        for piece, inner_dialect, inner_opened in wrapped:
            self.run(piece, inner_dialect, depth + 1, inner_opened)

    def segment(self, segment: Segment, bodies: Sequence[str], inner: list[Inner]) -> None:
        """Notes the paths of one command, and in `inner` the commands it wraps."""
        for kind, raw in segment.redirections:
            if raw.lower() not in _NULL_TARGETS:
                self.add(kind, [raw])
        commands = [self.command(stage, inner) for stage in segment.stages if stage]
        texts = [*segment.texts, *(bodies if segment.here_document else [])]
        for index, command in enumerate(commands):
            self.add("edit", command.skipped, loose=True)
            taken = self.is_taken(command, commands[index + 1 :], segment.opened)
            self.stage(command, taken, segment.opened, inner)
            if command.verb in _SHELLS:
                inner += [(text, BASH, False) for text in texts]
            if command.from_pipe:
                self.add("edit", (word for text in texts for word in text.split()), loose=True)

    def is_taken(self, command: Command, later: Sequence[Command], opened: bool) -> bool:
        """Do the words of `command`, or its output, name the files of another command?"""
        if any(c.from_pipe or c.verb in {"mapfile", "read", "readarray"} for c in later):
            return True
        if command.verb in rc._FAMILY or command.verb in _READERS:
            return False  # its output is the content of its files, not their names
        return opened or (self.dialect != BASH and any(c.verb in _FROM_PIPE for c in later))

    def command(self, stage: list[str], inner: list[Inner]) -> Command:
        """The command of a stage, behind keywords, assignments and wrappers with their options."""
        out = Command()
        words, i = list(stage), 0
        while i < len(words):
            word, name = words[i], _name(words[i])
            if name in _KEYWORDS:
                i += 1
            elif self.dialect == POWERSHELL and word[:1] == "$" and words[i + 1 : i + 2] == ["="]:
                out.assigned = True
                i += 2
            elif self.dialect == POWERSHELL and word[:1] == "$" and "=" in word[1:]:
                out.assigned = True
                words[i] = word.split("=", 1)[1]
                i += not words[i]
            elif self.dialect == BASH and rc._ASSIGNMENT.match(word):
                i += 1
            elif name in _WRAPPERS:
                out.from_pipe |= name == "xargs"
                start = i + 1
                i, sure = self.wrapper_options(words, start, _WRAPPERS[name], inner)
                i += name in _OWN_WORD
                # An option nobody here knows may take a value: then every word counts.
                out.skipped += words[start:i] if sure else words[start:]
            elif name == "uv" and words[i + 1 : i + 2] == ["run"]:
                start = i = i + 2
                while i < len(words) and words[i][:1] == "-":
                    i += 1
                out.skipped += words[start:] if i > start else []
            else:
                out.verb, out.word, out.args = name, word, words[i + 1 :]
                if out.assigned:
                    out.skipped.append(word)
                break
        return out

    def wrapper_options(
        self, words: list[str], i: int, values: frozenset[str], inner: list[Inner]
    ) -> tuple[int, bool]:
        sure = True
        splits = "--split-string" in values
        while i < len(words) and len(words[i]) > 1 and words[i][0] == "-":
            option = words[i]
            i += 1
            if option == "--":
                break
            flag, equals, value = option.partition("=")
            if splits and flag == "--split-string":
                inner.append((" ".join([value, *words[i:]]), self.dialect, False))
            elif splits and option[:2] == "-S":
                inner.append((" ".join([option[2:], *words[i:]]), self.dialect, False))
            if option in values:
                i += 1
            elif not equals and option not in _PLAIN_OPTIONS:
                sure = False
        return min(i, len(words)), sure

    def stage(self, command: Command, taken: bool, opened: bool, inner: list[Inner]) -> None:
        verb, args = command.verb, command.args
        shell = self.dialect != BASH
        self.makes_folder |= verb in _MAKE_FOLDERS
        family = rc._FAMILY.get(verb)
        if not verb:
            return
        if verb in _MOVES:
            moves = (_named(args, "-path", "-literalpath") if shell else []) or _operands(args)[:1]
            self.moves += moves
        elif verb in _HARMLESS or (verb == "type" and not shell):
            pass
        elif verb in _SHELLS or verb in {"cmd", "powershell", "pwsh"}:
            self.shell(verb, args, inner)
        elif verb in _EVALUATORS:
            inner.append((" ".join(args), self.dialect, False))
        elif verb == "find" and not shell:
            self.find(args, taken, inner)
            return
        elif verb == "git":
            self.git(args)
        elif verb in _COPIES:
            self.copy(verb, args)
        elif verb == "mklink":
            names = [a for a in args if not _CMD_SWITCH.fullmatch(a)]
            self.add("write", names[:1])
            self.links(names[1:], names[0] if names else ".")
        elif verb in rc._WRITE_CONTENT and (shell or verb not in rc._POWERSHELL_ONLY):
            self.add("write", _named(args, "-path", "-literalpath", "-filepath"))
            self.add("write", _operands(args, {"-value", "-encoding", "-inputobject", "-width"}))
        elif verb in _FILE_VERBS or verb in _RENAMES:
            self.file_verb(verb, args)
        elif verb in _READERS or (
            family not in {None, "python"} and (shell or verb not in rc._POWERSHELL_ONLY)
        ):
            self.reader(verb, family, args)
        elif verb in {"for", "foreach", "select"}:
            # What the loop goes through, if it is written there.
            words = args[args.index("in") + 1 :] if "in" in args else args
            self.add("edit", (w for w in words if not any(c in w for c in "*?[")), loose=True)
        else:
            self.unknown(command, opened or (taken and shell), inner)
            return
        if taken:
            self.loosen(args)

    def loosen(self, words: Sequence[str]) -> None:
        """The words of a command whose output names the files of another one: each by itself, and
        inside the others (`Get-ChildItem folder -Filter name`)."""
        plain = _operands(words)
        self.add("edit", plain, loose=True)
        self.pairs(plain)

    def pairs(self, words: Sequence[str]) -> None:
        for a in dict.fromkeys(words):
            inside = [b for b in words if b != a and (a == words[0] or _notable(b))]
            self.add("edit", (os.path.join(a, b) for b in inside), loose=True, hidden=True)

    def unknown(self, command: Command, itself: bool, inner: list[Inner]) -> None:
        """Every word counts; `itself`: the first one too, since it may be a value
        (`('f')`, `'f' | Remove-Item`)."""
        args = [*([command.word] if itself else []), *command.args]
        if command.verb in _WITH_COMMAND:
            code = [b for a, b in pairwise(args) if a in {"-c", "--command"}]
            inner += [(text, BASH, False) for text in code]
        self.add("edit", args, loose=True)
        self.add("edit", _inside_options(args), loose=True)
        notable = [a for a in args if _notable(a)]
        for folder in args if notable else []:
            self.into(folder, [n for n in notable if n is not folder])
        if command.verb == "join-path":
            self.pairs(_operands(command.args))

    def shell(self, verb: str, args: list[str], inner: list[Inner]) -> None:
        if verb == "cmd":
            args = [a[1:] if a[:2] == "//" else a for a in args]  # Git Bash asks for `//c`
        rest = rc.wrapped_words(verb, args)
        if verb in _SHELLS:
            inner += [(text, BASH, False) for text in rest]
        elif verb == "cmd":
            inner.append((" ".join(rest), CMD, False))
        else:
            # With no `-File`, whatever is not an option is a command too.
            inner.append((" ".join(rest or args), POWERSHELL, False))
        self.add("edit", (a for a in args if a not in rest), loose=True)

    def reader(self, verb: str, family: str | None, args: list[str]) -> None:
        writes = {
            "sed": any(a.startswith("--in-place") or "i" in _cluster(a) for a in args),
            "awk": "inplace" in args,
            "other": any(a in {"-i", "--inplace", "--in-place"} for a in args),
            None: verb in {"iconv", "sort"} and any(a.startswith(("-o", "--o")) for a in args),
        }.get(family, False)
        operands = _operands(args, rc._VALUE_FLAGS.get(family or "", ()))
        named = _named(args, "-path", "-literalpath") if self.dialect != BASH else []
        kind = "edit" if writes else "read"
        if family in {"awk", "grep", "sed"} and verb not in {"findstr", "select-string", "sls"}:
            # The first word is a script or a pattern, unless an option gave it.
            self.add(kind, operands[:1], loose=True)
            self.add(kind, operands[1:])
            files = [b for a, b in pairwise(args) if a in {"-f", "--file"}]
            self.add("read", files)
        else:
            self.add(kind, [*named, *operands])
        if verb in {"uniq", "xxd"} and (len(operands) > 1 or "-r" in args):
            self.add("write", operands[-1:])
        self.add(kind, _inside_options(args), loose=True)

    def file_verb(self, verb: str, args: list[str]) -> None:
        kind = "edit" if verb in _RENAMES else "write"
        flags = ("-path", "-literalpath", "-filepath")
        named = _named(args, *flags) if self.dialect != BASH else []
        operands = _operands(args, {"-value", "-encoding", "-itemtype", "-name", *flags})
        self.add(kind, [*named, *operands])
        if verb in _RENAMES or verb in _REMOVES:
            self.add("move", [*named, *operands])
        self.add(kind, _inside_options(args), loose=True)
        whole = [*named, *operands]
        for name in _named(args, "-name", "-newname") if self.dialect != BASH else []:
            self.add("write", (os.path.join(folder, name) for folder in whole or ["."]))
        if verb in _RENAMES:
            folder = os.path.dirname(whole[0]) if whole else ""
            self.add("write", (os.path.join(folder, _last(new)) for new in whole[1:]))
        if verb in {"new-item", "ni"}:
            kinds = {v.lower() for v in _named(args, "-itemtype", "-type")}
            if kinds & _LINK_TYPES:
                self.links(_named(args, "-target", "-value"), whole[0] if whole else ".")

    def links(self, sources: Sequence[str], link: str) -> None:
        self.add("link", sources)
        # The target of a symbolic link starts at the folder of the link, `link` itself if it is one.
        for folder in dict.fromkeys((os.path.dirname(link) or ".", link)):
            self.add("link", (os.path.join(folder, s) for s in sources))

    def copy(self, verb: str, args: list[str]) -> None:
        shell = self.dialect != BASH
        folders: list[str] = []
        makes_link = verb in {"link", "ln"}
        rest: list[str] = []
        if shell:
            folders = _named(args, "-destination")
            named = _named(args, "-path", "-literalpath")
            values = {"-destination", "-path", "-literalpath", "-filter", "-include", "-exclude"}
            rest = [*named, *(a for a in _operands(args, values) if a not in {*named, *folders})]
            if self.dialect == CMD:
                rest = [a for a in rest if not _CMD_SWITCH.fullmatch(a)]
        else:
            i = 0
            while i < len(args):
                arg = args[i]
                if arg == "--target-directory" or _SHORT_WITH_T.fullmatch(arg):
                    folders += args[i + 1 : i + 2]
                    i += 1
                elif arg.startswith("--target-directory="):
                    folders.append(arg.split("=", 1)[1])
                elif arg.startswith("-t"):
                    folders.append(arg[2:])
                elif arg in _COPY_VALUES:
                    i += 1
                elif arg == "--":
                    rest += args[i + 1 :]
                    break
                elif arg[:1] != "-" or arg == "-":
                    rest.append(arg)
                makes_link |= arg in {"--link", "--symbolic-link"} or (
                    verb == "cp" and arg[:1] == "-" != arg[1:2] and bool({"l", "s"} & set(arg[1:]))
                )
                i += 1
        sure = bool(folders) and not shell
        if not folders:
            alone = len(rest) < 2
            folders, rest = (["."], rest) if alone else (rest[-1:], rest[:-1])
            if alone and not makes_link:
                self.add("write", rest)
        kind = "edit" if verb in _COPY_MOVES else "read"
        self.add(kind, rest)
        if verb in _COPY_MOVES:
            self.add("move", rest)
        for folder in folders:
            self.add("write", [folder])
            self.into(folder, rest, sure or len(rest) > 1)
            if makes_link:
                self.links(rest, folder)

    def git(self, args: list[str]) -> None:
        i = 0
        while i < len(args) and args[i][:1] == "-":
            if args[i] == "-C":
                self.moves += args[i + 1 : i + 2]
            i += 2 if args[i] in {"-C", "-c", "--git-dir", "--work-tree"} else 1
        name, rest = args[i] if i < len(args) else "", args[i + 1 :]
        if name in _GIT_HARMLESS:
            return
        operands = _operands(rest)
        if name in _GIT_WRITES:
            self.add("write", operands)
            for folder in operands[-1:] if name == "mv" else []:
                self.into(folder, operands[:-1])
        else:
            self.add("read" if name in _GIT_READS else "edit", operands, loose=True)

    def find(self, args: list[str], taken: bool, inner: list[Inner]) -> None:
        i = 0
        while i < len(args) and args[i] in {"-H", "-L", "-P"}:
            i += 1
        start = i
        while i < len(args) and args[i][:1] not in {"-", "(", "!"}:
            i += 1
        starts = args[start:i] or ["."]
        names, run, writes = [], None, taken or "-delete" in args
        for j in range(i, len(args)):
            if args[j] in _FIND_NAMES:
                names += args[j + 1 : j + 2]
            elif args[j] in _FIND_FILES:
                self.add("write", args[j + 1 : j + 2])
            elif args[j] in _FIND_RUNS and run is None:
                run = args[j + 1 :]
        if run:
            command = self.command(run, inner)
            self.stage(command, False, False, inner)
            writes |= command.verb not in _HARMLESS | _READERS and (
                command.verb not in rc._FAMILY or command.verb == "sed"
            )
        if not writes and run is None:
            return
        kind = "edit" if writes else "read"
        self.add(kind, starts, loose=True)
        for folder in starts:
            inside = [*names, *([POLICY_FILENAME] if any(map(names_policy, names)) else [])]
            self.add(kind, (os.path.join(folder, n) for n in inside), loose=True, hidden=True)


def _last(path: str) -> str:
    return path.replace("\\", "/").rsplit("/", 1)[-1]


def _cluster(arg: str) -> str:
    """The letters of `-ni`, up to the one that takes the rest of the word as its value."""
    if arg[:1] != "-" or arg[:2] == "--":
        return ""
    letters = re.match(r"[^efl]*", arg[1:])
    return letters.group() if letters else ""


# --- From what is written to the files on the disk ------------------------------------------------


def _braces(text: str) -> list[str]:
    """`text` with the braces of Bash (`a.{b,c}`) expanded; a sequence (`{a..c}`) is a `*`."""
    done: list[str] = []
    waiting = [text]
    while waiting:
        word = waiting.pop()
        close = word.find("}")
        opening = word.rfind("{", 0, close) if close >= 0 else -1
        if opening < 0:
            done.append(word)
        else:
            inside = word[opening + 1 : close]
            options = inside.split(",") if "," in inside else ["*" if ".." in inside else inside]
            waiting += [word[:opening] + option + word[close + 1 :] for option in options]
        if len(done) + len(waiting) > _MAX_BRACES:
            raise Unsure("too_many_braces")
    return done


def _there_is(path: str) -> bool:
    """Is there a file (not a folder) at `path`? One that cannot be looked at counts."""
    try:
        return not stat.S_ISDIR(os.stat(path).st_mode)
    except (FileNotFoundError, NotADirectoryError, ValueError):
        return False
    except OSError as exc:
        # A name that the system refuses is not a file.
        refused = getattr(exc, "winerror", None) in {123, 161, 206}
        return not refused and exc.errno not in {errno.ENAMETOOLONG, errno.EINVAL}


def spellings(path: str, windows: bool | None = None) -> list[str]:
    """`path` normalized and, where `..` after a link leaves its target (macOS, Linux), as it is."""
    normal = os.path.normpath(path)
    windows = os.name == "nt" if windows is None else windows
    return [normal] if windows or ".." not in path else list(dict.fromkeys((normal, path)))


class Lookup:
    """Turns the items of an `Analysis` into absolute paths."""

    def __init__(self, cwd: str, environ, analysis: Analysis) -> None:
        self.environ = environ
        self.makes_folder = analysis.makes_folder
        self.found: dict[Touch, None] = {}
        self.folders = [cwd]
        for move in analysis.moves:
            moved = [f for word, _ in self.variants(move, True, BASH) for f in self.at(word)]
            self.folders = list(dict.fromkeys([*self.folders, *moved]))
            if len(self.folders) > _MAX_FOLDERS:
                raise Unsure("too_many_folders", self.folders)

    def at(self, raw: str) -> list[str]:
        found: list[str] = []
        for folder in self.folders:
            path = rc.resolve(raw, folder, self.environ, normalize=False)
            found += spellings(path) if path else []
        return found

    def variants(self, raw: str, loose: bool, dialect: str) -> Iterator[tuple[str, bool]]:
        """`(text, loose)`: the words that the shell, or the program, may make of `raw`."""
        words = [(raw, loose)]
        if "{" in raw and ("," in raw or ".." in raw):
            words += [(w, loose) for w in _braces(raw) if w != raw]
        if dialect != BASH and "," in raw:
            words += [(w, loose) for w in raw.split(",")]
        for word, is_loose in dict.fromkeys(words):
            word = word.split("::$", 1)[0]
            yield word, is_loose
            if "\\" in word and dialect == BASH:
                yield word.replace("\\", ""), True
            if loose:
                if "=" in word:
                    yield word.split("=", 1)[1].lstrip("@"), True
                if word[:1] == "@":
                    yield word[1:], True
                if word[:1] == "[" and "]" in word:  # `[IO.FileInfo]'x'`
                    yield word.split("]", 1)[1], True
            if word[:7].lower() == "file://":
                yield _file_uri(word), True

    def locate(self, raw: str, hidden: bool) -> list[str]:
        """The absolute paths of a word, its wildcards looked up on the disk."""
        if not any(c in raw for c in "*?["):
            found = self.at(raw)
            tail = _last(raw)
            if not found and tail != raw and names_policy(tail):
                return self.at(
                    tail
                )  # `$folder/<policy file>`: the name is there, the folder is not
            return found
        found = self.at(raw) if "[" in raw else []
        for masked in self.at(raw.replace("*", "\1").replace("?", "\2")):
            pattern = masked.replace("\1", "*").replace("\2", "?").replace("[^", "[!")
            # `[.]name` matches no hidden file in Bash, but it does name one.
            found += self.globbed(pattern, hidden or _last(raw)[:1] == "[")
        return found

    def globbed(self, pattern: str, hidden: bool) -> list[str]:
        from glob import iglob
        from itertools import islice

        found = list(islice(iglob(pattern, include_hidden=hidden), _MAX_GLOB_MATCHES + 1))
        if len(found) > _MAX_GLOB_MATCHES:
            raise Unsure("too_many_files", [os.path.dirname(found[0])])
        return found

    def note(self, kind: str, path: str, loose: bool) -> None:
        if loose and kind in {"edit", "read"} and not _there_is(path):
            if kind == "read":
                return
            kind = "write"
        self.found[(kind, path)] = None

    def item(self, item: Item) -> None:
        for word, loose in self.variants(item.raw, item.loose, item.dialect):
            paths = self.locate(word, item.hidden)
            if not item.names:
                for path in paths:
                    self.note(item.kind, path, loose)
                continue
            sure = item.folder or self.makes_folder or word[-1:] in {"/", "\\"}
            folders = [p for p in paths if sure or os.path.isdir(p)]
            if folders:
                names = {name for raw in item.names for name in self.last_names(raw, item)}
                for folder in folders:
                    for name in sorted(names):
                        self.note("write", os.path.join(folder, name), False)

    def last_names(self, raw: str, item: Item) -> Iterator[str]:
        """The names that a copied `raw` has in the folder that receives it."""
        for word, _loose in self.variants(raw, True, item.dialect):
            if any(c in word for c in "*?["):
                yield from (os.path.basename(path) for path in self.locate(word, item.hidden))
            else:
                yield _last(word.rstrip("/\\"))


def _file_uri(text: str) -> str:
    from urllib.parse import unquote

    path = unquote(text[7:])
    return path[1:] if os.name == "nt" and re.match(r"/[A-Za-z]:", path) else path


def _literal(path: str, cwd: str, environ) -> list[str]:
    """The absolute path of an argument that is a path as it is (`Read`'s), special characters
    included: the tool opens that very name."""
    if path[:7].lower() == "file://":
        path = _file_uri(path)
    path = rc._expand_home(path, environ)
    drive = rc._GIT_BASH_DRIVE.match(path) if os.name == "nt" else None
    if drive:
        path = f"{drive.group(1)}:/{drive.group(2)}"
    return spellings(os.path.join(cwd, path))


def _shell(command: str, tool: str, cwd: str, environ) -> list[Touch]:
    dialect = BASH if tool == "Bash" else POWERSHELL
    analysis = Analysis()
    unsure: Unsure | None = None
    try:
        analysis.run(command, dialect)
    except Unsure as exc:
        unsure = exc
    except RecursionError:
        unsure = Unsure("too_nested")
    lookup = Lookup(cwd, environ, analysis)
    for item in analysis.items:
        try:
            lookup.item(item)
        except Unsure as exc:
            unsure = exc
    if unsure:
        # What was found goes with it: the policy file may be above any of those paths.
        unsure.paths += [*lookup.folders, *(path for _kind, path in lookup.found)]
        raise unsure
    return list(lookup.found)


# --- Tools of other MCP servers -------------------------------------------------------------------

_PATH_KEYS = frozenset(
    {
        "destination", "dir", "directory", "dst", "file", "file_path", "filename", "filepath", "files",
        "folder", "new_path", "old_path", "path", "paths", "source", "src", "target", "uri",
    }
)  # fmt: skip
_COMMAND_KEYS = frozenset({"cmd", "command", "script"})
_WITH_SUFFIX = re.compile(r"[^\s/\\]*\.[A-Za-z0-9_]{1,12}")


def _strings(value: object, key: str = "", depth: int = 0) -> Iterator[tuple[str, str]]:
    """`(key it comes under, text)` of every text of the arguments, the keys of an object too."""
    if isinstance(value, str):
        yield key, value
    elif isinstance(value, (dict, list)):
        if depth >= _MAX_NESTING:
            raise Unsure("too_nested")
        for name, inside in value.items() if isinstance(value, dict) else ((key, v) for v in value):
            if isinstance(value, dict):
                yield "", str(name)
            yield from _strings(inside, str(name).lower().replace("-", "_"), depth + 1)


def _path_like(key: str, text: str) -> tuple[bool, bool]:
    """`(may it be a path, is it loose)`."""
    if not text.strip() or len(text) > 4096 or "\n" in text or "\0" in text:
        return False, False
    if "://" in text:
        return text[:7].lower() == "file://", False
    if key in _PATH_KEYS or key.endswith(("_path", "_file", "filepath")):
        return True, False
    if text[0] in "/~" or os.path.isabs(text):
        return True, False
    return "/" in text or "\\" in text or bool(_WITH_SUFFIX.fullmatch(text)) or _notable(text), True


def _mcp(tool: str, tool_input: dict, cwd: str, environ) -> list[Touch]:
    """Every path in the arguments of a tool of another MCP server. Only its name says what it does,
    so each one is read and, unless the name is that of a reader, written; one that names a policy
    file is always written."""
    reader = rc.classify_tool(tool, tool_input) is not None
    found: dict[Touch, None] = {}
    for count, (key, text) in enumerate(_strings(tool_input)):
        if count >= _MAX_STRINGS:
            raise Unsure("too_many_arguments", [path for _kind, path in found])
        if key in _COMMAND_KEYS:
            for name in ("Bash", "PowerShell") if os.name == "nt" else ("Bash",):
                found |= dict.fromkeys(_shell(text, name, cwd, environ))
        may, loose = _path_like(key, text)
        for path in _literal(text, cwd, environ) if may else []:
            if not loose or _there_is(path):
                found[("read", path)] = None
            if not reader or names_policy(path):
                found[("write", path)] = None
    return list(found)


# --- The door -------------------------------------------------------------------------------------


def touched(tool_name: str, tool_input: dict, cwd: str | None, environ=None) -> list[Touch]:
    """`(kind, absolute path)` of every file a call may touch. Our own MCP tools give nothing (the
    server asks the policy itself), and `Grep` is a written limit. Raises `Unsure` at a cap."""
    cwd = cwd or os.getcwd()
    if tool_name in rc.SHELL_TOOLS or (not tool_name and "command" in tool_input):
        command = tool_input.get("command")
        return _shell(command, tool_name, cwd, environ) if isinstance(command, str) else []
    if tool_name == "Read":
        kind, names = "read", [tool_input.get("file_path")]
    elif tool_name in rc.WRITE_TOOLS:
        # An edit answers with a piece of the file; a write only says it was written.
        kind = "write" if tool_name == "Write" else "edit"
        names = [tool_input.get("file_path"), tool_input.get("notebook_path")]
    elif tool_name.startswith(rc.MCP_PREFIX):
        own = tool_name.split("__")[1:2] and tool_name.split("__")[1] in rc.OWN_MCP_SERVERS
        return [] if own else _mcp(tool_name, tool_input, cwd, environ)
    else:
        return []
    texts = [n for n in names if isinstance(n, str) and n]
    return [(kind, path) for text in texts for path in _literal(text, cwd, environ)]
