"""Every path that a call may touch, for the policy gate (REQ-019).

`read_classifier.accesses` answers «what is THE read of this call», so a doubt names nothing. The gate
asks another question, «which files could it touch», where a doubt adds a path: one that no policy
rule matches costs nothing. Hence a pass of its own, which shares nothing with what the read block
counts: its own scanner of the shell (quotes, comments, here-documents, every redirection), every
stage of a pipe, every operand, and the commands wrapped in another one.

**The safety net:** a verb that nobody here knows counts each of its words as a file it reads (if
there is such a file) and as one it writes (which only matters if it names a protected file).

What only running the command can tell stays out: most variables, what a program opens by itself,
the files under a folder that a recursive command walks. When a cap of this analysis is reached it
raises `Unsure`, and the gate denies if there is a policy file in sight or a policy in use.

**What changes a path that is not written next to it** (`echo x | xargs rm`, `rm "$f"` in a loop,
`(Get-Item x).Delete()`) leaves a hole, and every word that the command names somewhere else may
fill it (`Analysis.settle`). With no hole, a command that only names a folder does nothing to it.

Standard library only, and no regular expression over the whole command: one pass over its text.
"""

from __future__ import annotations

import errno
import fnmatch
import os
import posixpath
import re
import stat
from collections.abc import Callable, Iterable, Iterator, Sequence
from itertools import islice, pairwise

try:  # as `local_delegate.resources.hooks.policy_paths`
    from . import command_words as cw
except ImportError:  # as a loose module of the hooks folder
    import command_words as cw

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
#: `move`: the path itself is moved, renamed, deleted or covered by another folder (given along with
#: its `write` or `edit`). `make`: written, but a folder that is there stays as it is (`mkdir`).
Touch = tuple[str, str]


class Unsure(Exception):
    """The call could not be analysed whole. `paths`: where else to look for a policy file;
    `touches`: what was found; `only_reads`: what is missing is no more than reads; `only_in_use`:
    it is not a cap but something to refuse while a policy is in use."""

    def __init__(
        self,
        cause: str,
        paths: Iterable[str] = (),
        *,
        only_reads: bool = False,
        only_in_use: bool = False,
    ) -> None:
        super().__init__(cause)
        self.paths = list(paths)
        self.only_reads, self.only_in_use = only_reads, only_in_use
        self.touches: list[Touch] = []


def _together(doubts: Sequence[Unsure], touches: Iterable[Touch], paths: Iterable[str]) -> Unsure:
    """One `Unsure` for them all, as severe as the worst of them."""
    one = next((d for d in doubts if not d.only_reads), doubts[0])
    one.only_reads = all(d.only_reads for d in doubts)
    one.only_in_use = all(d.only_in_use for d in doubts)
    one.touches = [*touches, *(t for d in doubts for t in d.touches)]
    # What was found goes with it: the policy file may be above any of those paths.
    found = [p for d in doubts for p in d.paths]
    one.paths = [*found, *paths, *(path for _kind, path in one.touches)]
    return one


# --- The scanner ----------------------------------------------------------------------------------


# These are not data classes: that module takes `inspect` with it, and longer than the whole gate.


class Token:
    __slots__ = ("operator", "text")

    def __init__(self, text: str, operator: bool = False) -> None:
        self.text = text
        self.operator = operator


class Scan:
    __slots__ = ("bodies", "inner", "tokens")

    def __init__(self) -> None:
        self.tokens: list[Token] = []
        self.bodies: list[str] = []  # of here-documents and here-strings
        self.inner: list[str] = []  # the commands a word or a body substitutes


_PLAIN = cw.lazy_pattern(r"[^\s'\"\\`$|;<>()&{}#^@!?*+]+")
_KEEPS_BACKSLASH = cw.lazy_pattern(r"[\w.\-]")
_DUPLICATED = cw.lazy_pattern(r"&(?:\d{1,4}|-)(?=[\s;|&()<>]|$)")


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


def _plain_quotes(text: str) -> str:
    """`text` with the quotes of PowerShell as the plain ones: it takes the ones of typography too.
    One inside the quotes of the other kind is a character like any other."""
    if not any(ch in text for ch in _SINGLE_QUOTES[1:] + _DOUBLE_QUOTES[1:]):
        return text
    out: list[str] = []
    inside, i = "", 0
    while i < len(text):
        ch = text[i]
        if ch == "`" and inside != _SINGLE_QUOTES:
            out.append(text[i : i + 2])
            i += 2
            continue
        for quotes in (_SINGLE_QUOTES, _DOUBLE_QUOTES):
            if ch in quotes and inside in {"", quotes}:
                inside, ch = "" if inside else quotes, quotes[0]
                break
        out.append(ch)
        i += 1
    return "".join(out)


_SINGLE_QUOTES = "'\u2018\u2019\u201a\u201b"
_DOUBLE_QUOTES = '"\u201c\u201d\u201e'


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
        self.text = _plain_quotes(text) if dialect == POWERSHELL else text
        self.dialect = dialect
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


class Segment:
    """One command of the line: the stages of its pipe and its redirections."""

    __slots__ = (
        "array", "called", "followed", "goes_on", "here_document", "opened", "redirections", "stages",
        "texts",
    )  # fmt: skip

    def __init__(
        self,
        opened: bool = False,
        *,
        called: bool = False,
        goes_on: bool = False,
        array: bool = False,
    ) -> None:
        self.opened = opened  # it comes after `(`: its output or its words go to another command
        self.called = called  # it comes after PowerShell's `&`
        self.goes_on = goes_on  # it comes after `)`: in Bash, more words of the command before
        self.array = array  # `x=(…)`
        self.stages: list[list[str]] = [[]]
        self.redirections: list[tuple[str, str]] = []
        self.texts: list[str] = []  # `<<< text`
        self.here_document = False
        self.followed = False  # by a `(`, whose content is one of its words in PowerShell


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
            current.followed = token.text == "("
            words = current.stages[-1]
            found.append(
                Segment(
                    opened=current.followed,
                    called=token.text == "&",
                    goes_on=token.text == ")",
                    array=current.followed and bool(words) and words[-1][-1:] == "=",
                )
            )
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
    "wsl": frozenset({"-d", "-u", "--cd", "--distribution", "--user"}),
    "xargs": frozenset({"-E", "-I", "-L", "-P", "-a", "-d", "-n", "-s", "--arg-file"}),
}  # fmt: skip
#: Their options that change the folder where the command runs.
_CHANGES_FOLDER = {
    "env": ("--chdir", "-C"),
    "sudo": ("--chdir", "-D"),
    "wsl": ("--cd",),
}
#: Those of them with a word of their own before the command (`timeout 5 cat f`).
_OWN_WORD = frozenset({"chroot", "timeout"})
#: Options of the wrappers that take no value. Any other makes every word count.
_PLAIN_OPTIONS = frozenset(
    {"-0", "-E", "-H", "-S", "-V", "-b", "-e", "-i", "-k", "-n", "-p", "-r", "-t", "-v", "--exec"}
)

_MOVES = frozenset({"cd", "chdir", "pushd", "push-location", "set-location", "sl"})
_SHELLS = frozenset({"bash", "sh", "zsh", "dash", "ksh"})
_POWERSHELLS = frozenset({"powershell", "pwsh"})
_EVALUATORS = frozenset({"eval", "iex", "invoke-expression", "trap", "watch"})
#: What runs the commands it gets, and the dialect of those.
_INTERPRETERS = {
    **dict.fromkeys(_SHELLS, BASH),
    **dict.fromkeys(_POWERSHELLS, POWERSHELL),
    "cmd": CMD,
    "iex": POWERSHELL,
    "invoke-expression": POWERSHELL,
}
#: What gives its own words as its output, and what gives the text it gets as it came.
_SAYS = frozenset({"echo", "printf", "write-host", "write-output"})
_PASSES_ON = frozenset({"cat", "out-string", "tee", "tee-object"})
_READ_WORDS = frozenset({"mapfile", "read", "readarray"})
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
#: What only looks at the folders and files it names: the same as a word that may be read.
_LOOKS = frozenset(
    {
        "compare-object", "du", "explorer", "get-acl", "get-item", "get-itemproperty", "gi", "gp",
        "group-object", "ii", "invoke-item", "join-path", "measure-object", "open", "select-object",
        "sort-object", "split-path", "tree", "where-object", "xdg-open",
    }
)  # fmt: skip
#: What only says something, or keeps the shell going: it writes nothing where it runs.
_ONLY_SAYS = frozenset(
    {
        "?", "alias", "break", "case", "clear", "continue", "cygpath", "df", "expr", "findstr", "fl",
        "free", "ft", "function", "getopts", "history", "hostname", "id", "in", "jobs", "let", "locale",
        "lsof", "man", "measure", "netstat", "nproc", "numfmt", "pgrep", "printenv", "ps", "seq",
        "shift", "shopt", "shuf", "switch", "tasklist", "tr", "tty", "ulimit", "umask", "uname",
        "uptime", "wslpath",
    }
)  # fmt: skip
#: The same for the cmdlets of PowerShell, by their verb.
_SAYING_CMDLETS = (
    "compare-", "convertfrom-", "convertto-", "format-", "get-", "group-", "join-", "measure-",
    "out-default", "out-host", "out-null", "out-string", "resolve-", "select-", "sort-", "split-",
    "test-", "where-", "write-",
)  # fmt: skip
#: What gives the names of the files of a folder.
_LISTS = frozenset({"dir", "fd", "fdfind", "gci", "get-childitem", "ls", "tree"})
_LIST_VALUES = frozenset({"-depth", "-exclude", "-filter", "-include", "-literalpath", "-path"})
#: What starts another program, with the words that say which.
_STARTS = frozenset({"saps", "start", "start-process"})
_START_VALUES = frozenset(
    {
        "-argumentlist", "-credential", "-filepath", "-redirectstandarderror", "-redirectstandardinput",
        "-redirectstandardoutput", "-verb", "-windowstyle", "-workingdirectory",
    }
)  # fmt: skip
_CIM = frozenset({"icim", "invoke-cimmethod", "invoke-wmimethod", "iwmi"})
#: Programs whose output is made to be run by the shell that starts them: `eval "$(ssh-agent -s)"`.
_PRINTS_SETTINGS = frozenset(
    {
        "brew", "conda", "dircolors", "direnv", "fnm", "fzf", "keychain", "mise", "nodenv", "opam",
        "pyenv", "rbenv", "register-python-argcomplete", "ssh-agent", "starship", "zoxide",
    }
)  # fmt: skip
#: Methods of .NET that give a folder of the system or the value of a variable.
_BUILDING_METHODS = ("expandenvironmentvariables", "getenvironmentvariable", "getfolderpath")
_SYSTEM_FOLDERS = {
    "applicationdata": "APPDATA",
    "localapplicationdata": "LOCALAPPDATA",
    "userprofile": "USERPROFILE",
}
#: What puts its words in a variable.
_ASSIGNS = frozenset(
    {
        "declare",
        "export",
        "local",
        "new-variable",
        "readonly",
        "set",
        "set-variable",
        "sv",
        "typeset",
    }
)
_LOOPS = frozenset({"for", "foreach", "select"})
_NAMING = _ASSIGNS | _LOOPS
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
        "ri", "rimraf", "rm", "rmdir", "tee", "tee-object", "touch", "trash", "trash-put", "truncate",
        "unlink",
    }
)  # fmt: skip
_MAKE_FOLDERS = frozenset({"md", "mkdir", "new-item", "ni"})
#: Verbs that take away the thing they name, a folder with all that is in it too.
_REMOVES = frozenset(
    {
        "del", "erase", "rd", "remove-item", "ri", "rimraf", "rm", "rmdir", "trash", "trash-put",
        "unlink",
    }
)  # fmt: skip
#: The methods of .NET that do the same, by how their name starts, and those that only look.
_TAKING_METHODS = ("delete", "move", "remove", "rename")
_LOOKING_METHODS = (
    "combine", "enumerate", "exists", "get", "is", "join", "read", "resolve", "tostring",
)  # fmt: skip
#: Programs that copy whole folders, and those that keep them in an archive.
_TREE_COPIES = frozenset({"robocopy", "rsync", "xcopy"})
_ARCHIVES = frozenset({"compress-archive", "tar", "zip"})
_RSYNC_VALUES = frozenset(
    {
        "-M", "-T", "-e", "-f", "--exclude", "--exclude-from", "--files-from", "--filter", "--include",
        "--rsh",
    }
)  # fmt: skip
_ROBOCOPY_TAKES = frozenset({"mir", "mov", "move", "purge"})
#: What gives a folder another name: a drive, a mount.
_RENAMES_FOLDER = frozenset({"mount", "new-psdrive", "ndr", "subst"})
_COPIES = cw._WRITE_COPY | {"install", "link", "ln"}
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
_GIT_CREATES = frozenset({"clone", "init", "worktree"})
_FIND_NAMES = frozenset({"-iname", "-ipath", "-name", "-path", "-wholename"})
#: Those that change the files of the folder where they run, and what only looks at it.
_GIT_HERE = frozenset(
    {
        "am", "apply", "checkout", "cherry-pick", "clean", "merge", "mv", "pull", "rebase", "reset",
        "restore", "revert", "rm", "stash", "submodule", "switch",
    }
)  # fmt: skip
_GIT_LOOKS = _GIT_READS | {
    "branch", "config", "describe", "log", "ls-files", "reflog", "remote", "rev-parse", "show",
    "status", "tag",
}  # fmt: skip
_FIND_RUNS = frozenset({"-exec", "-execdir", "-ok", "-okdir"})
_FIND_FILES = frozenset({"-fls", "-fprint", "-fprint0", "-fprintf"})
_LINK_TYPES = frozenset({"hardlink", "junction", "symboliclink"})
_NULL_TARGETS = cw._NULL_TARGETS | {"/dev/stderr", "/dev/stdout", "/dev/tty"}
_CMD_SWITCH = cw.lazy_pattern(r"/[A-Za-z]{1,2}(?::.*)?")
_TREE_SWITCH = cw.lazy_pattern(r"//?([A-Za-z]{1,10})(?::(.*))?")
#: `/c`, `/r` or `/k` of `cmd`, behind its other switches and with the command stuck to it.
_CMD_RUNS = cw.lazy_pattern(r"(?:/(?:[adqsu]|[eftv]:[^/]*))*/[ckr](.*)", re.IGNORECASE | re.DOTALL)
#: `rd/s/q`: `cmd` needs no blank between one of its commands and its switches.
_CMD_GLUED = cw.lazy_pattern(
    r"(call|cd|chdir|copy|del|erase|md|mkdir|mklink|move|pushd|rd|ren|rename|rmdir|type|xcopy)(/.*)",
    re.IGNORECASE | re.DOTALL,
)
_SHORT_WITH_T = cw.lazy_pattern(r"-[A-Za-z]{0,20}t")


class Item:
    """A path as the command writes it. `loose`: it may not be one, so it is only read if there is
    such a file. `names`: `raw` is a folder that receives them; `folder`: it surely is one."""

    __slots__ = (
        "aside", "contents", "dialect", "folder", "here", "hidden", "kind", "loose", "names", "raw",
    )  # fmt: skip

    def __init__(
        self,
        kind: str,
        raw: str,
        loose: bool = False,
        names: tuple[str, ...] = (),
        folder: bool = False,
        *,
        hidden: bool = False,
        aside: bool = False,
        here: bool = False,
        contents: bool = False,
        dialect: str = BASH,
    ) -> None:
        self.kind = kind
        self.raw = raw
        self.loose = loose
        self.names = names
        self.folder = folder
        self.hidden = hidden  # its wildcards match hidden files
        #: Only named, for another command to do something with it: a folder is left as it is.
        self.aside = aside
        self.here = here  # `raw` is the folder where the command runs, and only that
        self.contents = contents  # what is in the folders of `names` goes in, and not themselves
        self.dialect = dialect


class Command:
    __slots__ = ("args", "assigned", "from_pipe", "skipped", "verb", "word")

    def __init__(self) -> None:
        self.verb = ""
        self.word = ""  # the verb as written
        self.args: list[str] = []
        self.skipped: list[str] = []  # the words of its wrappers
        self.from_pipe = False  # by `xargs`
        self.assigned = False  # PowerShell's `$x = …`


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


# --- The variables that are known without running the command --------------------------------------

#: The ones of the system that lead to a data folder or to a folder above it.
_KNOWN_VARIABLES = frozenset(
    {"APPDATA", "HOME", "LOCALAPPDATA", "LOCAL_DELEGATE_LOG_DIR", "USERPROFILE", "XDG_DATA_HOME"}
)
_VARIABLE = cw.lazy_pattern(
    r"\$\{(?:env:)?([A-Za-z_]\w*)([^\w{}][^{}]*)?\}"
    r"|\$(?:env:)?([A-Za-z_]\w*)"
    r"|%([A-Za-z_]\w*)(?::[^%]*)?%",
    re.IGNORECASE,
)
_WHERE = frozenset({"get-location", "pwd"})
_SAYS_WHERE = cw.lazy_pattern(r"\$\((?:get-location|pwd)\)", re.IGNORECASE)
_DEFAULT = cw.lazy_pattern(r":?[-=]")
#: What only running the command can tell.
_HOLE = cw.lazy_pattern(r"\$\{[^{}]*\}|\$\w+(?::\w+)?|\$[@*#?!$]|\$$|^\$|\{\}")
_HOLE_POWERSHELL = cw.lazy_pattern(r"\$\{[^{}]*\}|\$\w+(?::\w+)?(?:\.\w+)*|\$$|^\$")
_HOLE_CMD = cw.lazy_pattern(r"%{1,2}~?\w+%?")
_HOLES = {BASH: _HOLE, POWERSHELL: _HOLE_POWERSHELL, CMD: _HOLE_CMD}
_MAX_FILLED = 1000
#: Up to here it is cheaper to look than to ask if a policy is in use.
_FEW = 16
_MAX_VALUES = 256
#: Any variable, with what is done to its value.
_ANY_VARIABLE = cw.lazy_pattern(
    r"\$\{(?:env:)?(\w+)([^\w{}][^{}]*)?\}|\$(?:(?:env|global|script):)?(\w+)", re.IGNORECASE
)
#: `${x%.txt}`, `${x/a/b}`, `${x:0:3}`: a path made out of another one.
_BUILT = cw.lazy_pattern(r"\$\{\w+(?:[%#/^,@]|:[^-=?+])")
_SPLAT = cw.lazy_pattern(r"@[A-Za-z_]\w*")
_ONLY_VARIABLE = cw.lazy_pattern(r"\$\{?[\w:.]+\}?")
_MAX_HOLES = 9
_MAX_PATH = 4096


def _known(name: str, environ) -> str | None:
    name = name.upper()
    if name in {"PWD", "OLDPWD"}:
        return "."  # every folder of the command is tried
    if name == "COMSPEC":
        return "cmd"
    if name not in _KNOWN_VARIABLES:
        return None
    value = str((os.environ if environ is None else environ).get(name) or "").strip()
    if value:
        return value
    home = cw._expand_home("~", environ)
    if name in {"HOME", "USERPROFILE"}:
        return home
    if os.name == "nt" and name in {"APPDATA", "LOCALAPPDATA"}:
        return os.path.join(home, "AppData", "Local" if name == "LOCALAPPDATA" else "Roaming")
    return None


def _expanded(text: str, environ) -> str:
    """`text` with the variables of `_known`, and with the command that says the folder where it
    runs as a dot. The others stay: they are holes."""
    text = _SAYS_WHERE.sub(".", text)

    def value(match: re.Match) -> str:
        found = _known(match[1] or match[3] or match[4], environ)
        rest = match[2] or ""
        if found is None and _DEFAULT.match(rest):
            return _DEFAULT.sub("", rest, count=1)  # `${XDG_DATA_HOME:-…}`
        return match[0] if found is None else found

    for _ in range(3):  # one inside the default of another one
        before, text = text, _VARIABLE.sub(value, text) if "$" in text or "%" in text else text
        if text == before:
            break
    return text


def _changed(value: str, change: str) -> str | None:
    """`${x<change>}` for a `value` of `x`, if it is one of the ordinary ones."""
    mark = change[:2] if change[:2] in {"%%", "##"} else change[:1]
    pattern = change[len(mark) :]
    if len(value) > _MAX_VALUES or "[" in pattern:
        return None
    if mark in {"%", "%%", "#", "##"}:
        cuts = range(len(value) + 1)
        if mark in {"%", "##"}:
            cuts = reversed(cuts)
        for cut in cuts:
            piece = value[cut:] if mark[0] == "%" else value[:cut]
            if fnmatch.fnmatchcase(piece, pattern):
                return value[:cut] if mark[0] == "%" else value[cut:]
        return value
    if mark == "/" and not any(c in pattern for c in "*?"):
        every = pattern[:1] == "/"
        old, _slash, new = pattern.removeprefix("/").partition("/")
        return value.replace(old, new, -1 if every else 1) if old and old[0] not in "%#" else None
    return None


def _said(words: Sequence[str]) -> str | None:
    """The output of `echo rm`, `which rm` or `Get-Command rm`, if it can be told."""
    if not words:
        return None
    name, args = _name(words[0]), [w for w in words[1:] if w[:1] != "-"]
    if name in _SAYS or (name in {"gcm", "get-command", "which"} and len(args) == 1):
        said = " ".join(args)
    elif name in {"command", "type"} and len(args) == 1 and len(words) == 3:
        said = args[0]
    else:
        return None
    return said if said and "$" not in said and "`" not in said else None


def _words_of(text: str) -> list[str]:
    """The words of the only command of `$(…)`, if `text` is that and nothing else."""
    if text[:2] != "$(" or _paren_end(text, 2, "\\") != len(text) - 1:
        return []
    found = segments(_Scanner(text[2:-1], BASH).run().tokens)
    return found[0].stages[0] if len(found) == 1 and len(found[0].stages) == 1 else []


def _without_commands(text: str) -> str:
    """`text` with each `$(…)` as a variable."""
    while (start := text.find("$(")) >= 0:
        end = _paren_end(text, start + 2, "\\")
        text = text[:start] + "${x}" + text[end + 1 :]
    return text


def _joined(words: Sequence[str]) -> list[str]:
    """The command that `words` make, for a program that gets them as one text; with the quotes
    that a word with blanks had, too."""
    quoted = [f'"{w}"' if i and any(map(str.isspace, w)) else w for i, w in enumerate(words)]
    return list(dict.fromkeys((" ".join(words), " ".join(quoted))))


def _is_value(word: str) -> bool:
    """Is the first word of a PowerShell expression a value and not a command?"""
    return word[:1] in {"$", ".", "@", "~", "["} or "/" in word or "\\" in word or "," in word


#: `(command, its dialect, do its words or its output go to another command)`.
Inner = tuple[str, str, bool]


def _yes(*_args: object) -> bool:
    return True


class Context:
    """What the gate knows and the analysis asks only when it matters."""

    __slots__ = ("in_use", "may_match", "reachable")

    def __init__(
        self,
        in_use: Callable[[], bool] = _yes,
        reachable: Callable[[str], bool] = _yes,
        may_match: Callable[[str], bool] = _yes,
    ) -> None:
        #: Is a policy in use? With none, nothing is looked up that costs more than it may tell.
        self.in_use = in_use
        #: May a path be looked at on the disk? One of the network keeps the call waiting.
        self.reachable = reachable
        #: May a file or a folder that is protected have a name like this pattern?
        self.may_match = may_match


class Analysis:
    """The paths, as written, of a command and of those it wraps."""

    def __init__(self, environ=None, context: Context | None = None) -> None:
        self.environ = environ
        self.context = context or Context()
        self.now = Segment()  # the one in course, with the words of the parentheses that follow
        self.following: list[str] = []
        self.after: list[str] = []  # and the words behind those
        self.values: dict[str, dict[str, None]] = {}  # of the variables with a known value
        self.listed: dict[str, None] = {}  # folders whose files may fill a hole
        self.builds = False  # it asks the system for a folder or a variable
        self.items: list[Item] = []
        self.moves: list[str] = []
        self.start: str | None = None  # the folder that the command goes to before anything else
        self.makes_folder = False
        self.dialect = BASH
        self.doubts: list[Unsure] = []
        self.interprets = False  # a shell runs what a `$(…)` or a `<(…)` says
        self.words: dict[str, None] = {}  # what may fill a hole
        self.holes: dict[tuple[str, tuple[str, ...], tuple[str, ...], str], None] = {}

    def expand(self, word: str) -> str:
        return _expanded(word, self.environ)

    def add(
        self,
        kind: str,
        words: Iterable[str],
        loose: bool = False,
        hidden: bool = False,
        aside: bool = False,
    ) -> None:
        hidden = hidden or self.dialect != BASH
        words = list(words)
        if aside and len(words) > _FEW and not self.context.in_use():
            return  # nothing is done to them, and what may be done has no say
        for raw in map(self.expand, words):
            if not raw:
                continue
            ways = self.resolved(raw) if "$" in raw and not aside else [raw]
            if kind != "read" and not loose and any(map(_BUILT.search, ways)):
                self.doubt("built_path")
            for way in dict.fromkeys((raw, *ways)):
                item = Item(kind, way, loose, hidden=hidden, dialect=self.dialect, aside=aside)
                self.items.append(item)
            if kind != "read" and not aside:
                self.hole(kind, raw)

    def doubt(self, cause: str) -> None:
        """Notes something that is refused while a policy is in use, and only then."""
        self.doubts.append(Unsure(cause, only_in_use=True))

    def assign(self, name: str, values: Iterable[str]) -> None:
        kept = self.values.setdefault(name.lower().removeprefix("env:"), {})
        for value in values:
            for one in self.resolved(self.expand(value)):
                # A value that grows with each assignment is of no use to anybody.
                kept[one if len(one) <= _MAX_PATH else "${unknown}"] = None

    def resolved(self, text: str, environ: bool = False) -> list[str]:
        """`text` with every value that the command itself gives to its variables; `environ`: and
        the ones they have in the system. What is not known stays."""
        found = [text]
        names = dict.fromkeys((m[1] or m[3]).lower() for m in _ANY_VARIABLE.finditer(text))
        for name in names:
            values = list(self.values.get(name, ()))
            if not values and environ:
                known = os.environ if self.environ is None else self.environ
                values = [v for v in (known.get(name) or known.get(name.upper()),) if v]
            if not values:
                continue
            if len(found) * len(values) > (_MAX_VALUES if self.many() else _FEW):
                return [text]
            found = [self.put(one, name, value) for one in found for value in values]
        return list(dict.fromkeys(found))

    def many(self) -> bool:
        """Are there so many values that it takes a policy in use to go through them?"""
        return any(len(v) > _FEW for v in self.values.values()) and self.context.in_use()

    @staticmethod
    def put(text: str, name: str, value: str) -> str:
        def one(match: re.Match) -> str:
            if (match[1] or match[3]).lower() != name:
                return match[0]
            if not match[2] or match[2][:2] in {":-", ":=", ":?"} or match[2][0] in "-=?[":
                return value
            changed = _changed(value, match[2])
            return match[0] if changed is None else changed

        return _ANY_VARIABLE.sub(one, text)

    def here(self, extracts: bool = False) -> None:
        """Notes a command that writes in the folder where it runs without naming it; `extracts`:
        what it writes there may be anything, also a folder over the one that was."""
        for kind in ("write", "move") if extracts else ("write",):
            self.items.append(Item(kind, ".", here=True, dialect=self.dialect))

    def extract(self, targets: Sequence[str]) -> None:
        self.add("write", targets)
        self.add("move", targets)
        if not targets:
            self.here(extracts=True)

    def filtered(self, patterns: Sequence[str]) -> bool:
        """Do `patterns` leave out everything that is protected?"""
        return bool(patterns) and not any(map(self.context.may_match, patterns))

    def script(self, text: str, dialect: str, inner: list[Inner]) -> None:
        """A text that a shell runs as a command: what it says, if it can be told."""
        for one in map(str.strip, self.resolved(text)):
            words = _words_of(one) if dialect == BASH else []
            if words and (said := _said(words)):
                inner.append((said, dialect, False))
            elif not (words and _name(words[0]) in _PRINTS_SETTINGS):
                if dialect == POWERSHELL and _ONLY_VARIABLE.fullmatch(one):
                    self.doubt("unknown_command")
                inner.append((one, dialect, False))

    def joined(self, words: Sequence[str]) -> str | None:
        """The text of `('a' + 'b')`, or of a value by itself; `None` if it cannot be told."""
        if not words or any(w != "+" for w in words[1::2]) or not len(words) % 2:
            return None
        found = self.resolved("".join(map(self.expand, words[::2])))
        return found[0] if len(found) == 1 and "$" not in found[0] else None

    def into(
        self, folder: str, names: Iterable[str], sure: bool = False, contents: bool = False
    ) -> None:
        folder = self.expand(folder)
        if kept := tuple(way for n in names if n for way in self.resolved(self.expand(n))):
            for way in dict.fromkeys((folder, *self.resolved(folder))):
                item = Item(
                    "write",
                    way,
                    names=kept,
                    folder=sure,
                    hidden=self.dialect != BASH,
                    dialect=self.dialect,
                    contents=contents,
                )
                self.items.append(item)
            self.hole("write", folder, kept)

    def hole(self, kind: str, raw: str, names: tuple[str, ...] = ()) -> None:
        """Notes a path that has something only running the command can tell."""
        parts = tuple(_HOLES[self.dialect].split(_without_commands(raw)))
        if 1 < len(parts) <= _MAX_HOLES and len(raw) <= _MAX_PATH:  # any other is not a path
            self.holes["write" if kind == "edit" else kind, parts, names, self.dialect] = None

    def name(self, words: Iterable[str]) -> None:
        """Notes words that may be what fills a hole."""
        for word in map(self.expand, words):
            if word[:4].lower() == "env:":  # `(Get-Item env:HOME).Value`
                word = _known(word[4:], self.environ) or word
            pieces = word.split() if any(map(str.isspace, word)) else ()
            self.words |= dict.fromkeys(
                w for w in (word, *pieces) if w and w[0] != "-" and len(w) <= _MAX_PATH
            )

    def settle(self) -> None:
        """Fills every hole with every word."""
        holes = [hole for hole in self.holes if hole[0] != "make" or self.words]
        if self.builds and holes:
            self.doubt("built_path")
        many = len(holes) * (len(self.words) + len(self.listed))
        if many > _FEW and not self.context.in_use():
            return
        count = 0
        for kind, parts, names, dialect in holes:
            hidden = dialect != BASH
            if len(parts) == 3:  # `$folder/$name`
                words = (parts[0] + a + parts[1] + b + parts[2] for a, b in self.pairs_of_words())
            else:
                words = (word.join(parts) for word in self.words)
            filled = [(kind, raw) for raw in islice(words, _MAX_FILLED + 1)]
            if parts[0][-1:] in {"/", "\\"} and kind == "write" and not names:
                filled.append((kind, parts[0]))  # `folder/$name` may be anything of that folder
            for folder in self.listed if not names else ():
                raw = folder.join(parts) if len(parts) == 2 else folder
                # Its files, and those of the folders inside, are what fills the hole.
                for change in {kind, "move"} if kind == "write" else {kind}:
                    if raw == ".":
                        self.items.append(Item(change, raw, here=True, dialect=dialect))
                    else:
                        filled.append((change, raw))
            count += len(filled)
            if count > _MAX_FILLED:
                self.doubt("too_many_words")
                return
            self.items += [
                Item(change, raw, True, names, bool(names), hidden=hidden, dialect=dialect)
                for change, raw in filled
            ]

    def pairs_of_words(self) -> Iterator[tuple[str, str]]:
        return ((a, b) for a in self.words for b in self.words)

    def run(self, text: str, dialect: str, depth: int = 0, opened: bool = False) -> None:
        scan = _Scanner(text, dialect).run()
        if not depth:
            self.start = self.first_folder(scan, text, dialect)
        inner: list[Inner] = [(piece, dialect, True) for piece in scan.inner]
        found = segments(scan.tokens)
        for index, segment in enumerate(found):
            self.dialect = dialect
            segment.opened |= opened
            self.now = segment
            follows = found[index + 1 : index + 3] if segment.followed else []
            single = bool(follows) and len(follows[0].stages) == 1 and not follows[0].followed
            self.following = follows[0].stages[0] if single else []
            self.after = follows[1].stages[0] if len(follows) == 2 and follows[1].goes_on else []
            self.segment(segment, scan.bodies, inner)
        wrapped = [one for one in dict.fromkeys(inner) if one[0].strip()]
        if wrapped and depth >= _MAX_WRAPPED:
            for piece, inner_dialect, _opened in wrapped:
                words = [t.text for t in _Scanner(piece, inner_dialect).run().tokens]
                self.add("edit", words, loose=True)
            raise Unsure("too_nested")
        for piece, inner_dialect, inner_opened in wrapped:
            self.run(piece, inner_dialect, depth + 1, inner_opened)

    def first_folder(self, scan: Scan, text: str, dialect: str) -> str | None:
        """The folder of a command that starts with `cd <folder>;` and never goes back: from there
        on nothing of it happens in the folder of the session. `Lookup` checks that it is there."""
        words = scan.tokens[:3]
        if len(words) < 3 or words[0].operator or words[1].operator or not words[2].operator:
            return None
        lowered = text.lower()
        back = {"-", "+", "popd", "pop-location", "~-"}
        if (
            _name(words[0].text) not in _MOVES
            or words[2].text not in {";", "&&", "\n"}
            or words[1].text[:1] == "-"
            or (dialect == BASH and "\\" in words[1].text)
            or any(t.text.lower() in back for t in scan.tokens if not t.operator)
            or "oldpwd" in lowered
            or "cdpath" in lowered
            # .NET does not follow the folder of PowerShell.
            or (dialect == POWERSHELL and ("::" in text or "new-object" in lowered or "]" in text))
        ):
            return None
        return self.expand(words[1].text)

    def segment(self, segment: Segment, bodies: Sequence[str], inner: list[Inner]) -> None:
        """Notes the paths of one command, and in `inner` the commands it wraps."""
        for kind, raw in segment.redirections:
            if raw.lower() not in _NULL_TARGETS:
                self.add(kind, [raw])
        staged = [(i, self.command(s, inner)) for i, s in enumerate(segment.stages) if s]
        commands = [command for _i, command in staged]
        texts = [*segment.texts, *(bodies if segment.here_document else [])]
        if any(c.from_pipe or c.verb in {"done", *_READ_WORDS} for c in commands):
            self.name(line for text in texts for line in text.splitlines())
        # Does anything behind each one take the names it says?
        reads = pipes = False
        after: list[tuple[bool, bool]] = []
        for command in reversed(commands):
            after.append((reads, pipes))
            reads |= command.from_pipe or command.verb in _READ_WORDS
            pipes |= command.verb in _FROM_PIPE
        after.reverse()
        if not commands and segment.called and segment.followed and self.dialect == POWERSHELL:
            self.call(None, inner)
        for index, (position, command) in enumerate(staged):
            self.add("edit", command.skipped, loose=True, aside=True)
            taken = self.is_taken(command, *after[index], segment.opened)
            last = position == len(segment.stages) - 1
            if taken or segment.opened or not last or command.assigned or command.verb in _NAMING:
                self.flows(command)
            self.name(command.skipped)
            self.call(command, inner)
            self.stage(
                command, taken or (not last and command.verb == "find"), segment.opened, inner
            )
            self.elsewhere(command, position > 0, segment.followed)
            if command.from_pipe:
                words = (word for text in texts for word in text.split())
                self.add("edit", words, loose=True, aside=True)
        self.scripts(segment, commands, texts, bodies, inner)

    def flows(self, command: Command) -> None:
        """Notes the words of a command whose output goes to another one, or to a variable, and the
        folders that it lists."""
        verb, args = command.verb, command.args
        folders: list[str] | None = None
        patterns: list[str] = []
        if verb == "find" and self.dialect == BASH:
            return  # `find` itself does it
        if verb in _LISTS:
            native = self.dialect == POWERSHELL
            folders = _operands(args, _LIST_VALUES if native else ())
            if native:
                folders += _named(args, "-path", "-literalpath")
                found = _named(args, "-filter", "-include")
                patterns = [p for one in found for p in one.split(",") if p]
        elif cw._FAMILY.get(verb) == "grep" and (
            verb in {"ag", "rg"} or any(c in _letters(a) for a in args for c in "rRl")
        ):
            folders = _operands(args, cw._VALUE_FLAGS["grep"])[1:]
        elif verb == "git" and "ls-files" in args:
            folders = []
        if folders is not None:
            if self.filtered(patterns):
                return
            self.listed |= dict.fromkeys(map(self.expand, folders or ["."]))
        self.name([command.word, *args])

    def call(self, command: Command | None, inner: list[Inner]) -> None:
        """A command whose verb comes from a variable or from another command: what it is, if it can
        be told. `None`: PowerShell's `& (…)`."""
        segment, dialect = self.now, self.dialect
        prefix = "& " if dialect == POWERSHELL else ""
        if command is None:
            word, said, rest = "$", _said(self.following) or self.joined(self.following), self.after
            if self.following[:1] and self.following[0].lower() == "[scriptblock]::create":
                return
        else:
            word, rest = self.expand(command.word), command.args
            if dialect == POWERSHELL and not segment.called:
                return
            if not ("%" if dialect == CMD else "$") in word or command.assigned or segment.array:
                return
            if segment.goes_on and command.word == "".join(segment.stages[0][:1]):
                return  # more words of the command before
            said = _said(_words_of(word))
            if word == "$" and segment.followed:
                said, rest = _said(self.following), self.after
        for verb in [said] if said else self.resolved(word, environ=True):
            if _HOLES[dialect].search(_without_commands(verb)):
                self.doubt("unknown_command")
            else:
                inner += [(prefix + text, dialect, False) for text in _joined([verb, *rest])]

    def elsewhere(self, command: Command, piped: bool, followed: bool) -> None:
        """Notes the hole of a command that takes what it changes from a pipe or, in PowerShell,
        from the parentheses that follow or come before it."""
        verb, args = command.verb, command.args
        if not verb or self.looks(command):
            return
        if self.dialect == POWERSHELL and followed:
            built = self.joined(self.following)
            self.name([built] if built else [w.replace("+", "") for w in self.following])
            if built is None and any("+" in w for w in self.following):
                self.builds = True
        whole = command.from_pipe and not any("{}" in a for a in args)
        takes = verb in _REMOVES | _RENAMES | _COPY_MOVES
        if self.dialect == POWERSHELL:
            method = self.method(command)
            takes |= method.startswith(_TAKING_METHODS)
            copies = verb in _COPIES and verb not in _COPY_MOVES
            whole |= bool(method) and takes
            block = verb in {"%", "foreach-object"}  # what is inside is a command of its own
            whole |= piped and verb in _FROM_PIPE and not copies and not block
            whole |= piped and verb in cw._WRITE_CONTENT and not self.content_targets(args)
            whole |= followed and verb not in _LOOPS and (not copies or bool(_operands(args)))
        if whole:
            for kind in ("write", "move") if takes else ("write",):
                self.holes[kind, ("", ""), (), self.dialect] = None

    def method(self, command: Command) -> str:
        """The method of `[IO.File]::Delete`, `.Delete`, `$x.Delete` and `% Delete`."""
        word = command.word.lower()
        if command.verb in {"%", "foreach-object"}:
            return command.args[0].lower() if command.args else ""
        if "::" in word:
            return word.rsplit("::", 1)[1]
        name = word.rsplit(".", 1)[1] if word[:1] in {".", "$"} and "." in word else ""
        # `(…).ForEach('Delete')`
        return self.following[0].lower() if name == "foreach" and self.following else name

    @staticmethod
    def content_targets(args: Sequence[str]) -> list[str]:
        """The files that `Set-Content` and the like name."""
        named = _named(args, "-path", "-literalpath", "-filepath")
        return named + _operands(args, {"-value", "-encoding", "-inputobject", "-width"})

    def looks(self, command: Command) -> bool:
        """Does it surely change none of the files it names?"""
        verb = command.verb
        if verb in _HARMLESS | _LOOKS | _READERS | _MOVES | _ONLY_SAYS:
            return True
        if self.dialect == POWERSHELL and verb.startswith(_SAYING_CMDLETS):
            return True
        if cw._FAMILY.get(verb) in {None, "python"}:
            method = self.method(command) if self.dialect == POWERSHELL else ""
            return bool(method) and (
                method.startswith(_LOOKING_METHODS)
                or (command.word[:1] in {".", "$"} and not method.startswith(_TAKING_METHODS))
            )
        if cw._FAMILY[verb] == "sed":
            return not any(a.startswith("--in-place") or "i" in _cluster(a) for a in command.args)
        if cw._FAMILY[verb] in {"awk", "other"}:
            return not any(a in {"-i", "--inplace", "--in-place"} for a in command.args)
        return True

    def scripts(
        self,
        segment: Segment,
        commands: Sequence[Command],
        texts: Sequence[str],
        bodies: Sequence[str],
        inner: list[Inner],
    ) -> None:
        """The commands that a shell gets from a pipe, a here-document or a here-string."""
        said = list(texts)
        changed = False  # another program has made something else of them
        for command in commands:
            verb = command.verb
            dialect = _INTERPRETERS.get(verb)
            if verb in {".", "source"} and "/dev/stdin" in command.args:
                dialect = BASH
            if dialect:
                if dialect != BASH and self.dialect == POWERSHELL:
                    said += bodies
                for text in dict.fromkeys(said):
                    self.script(text, dialect, inner)
                if said and changed and not set(_operands(command.args)) - {"-"}:
                    self.doubt("unread_script")
            elif verb in _SAYS or (self.dialect == POWERSHELL and _is_value(command.word)):
                words = command.args if verb in _SAYS else [command.word, *command.args]
                while verb in _SAYS and words and re.fullmatch(r"-[neE]{1,3}", words[0]):
                    words = words[1:]
                text = " ".join(words)
                said += dict.fromkeys((text, _ansi(text)))
                changed = False
            elif self.dialect == POWERSHELL and " " in command.word:
                said.append(" ".join([command.word, *command.args]))  # `'a command' | iex`
            elif verb not in _PASSES_ON:
                changed = True
        if self.interprets and segment.opened and said:
            inner += [(text, self.dialect, False) for text in dict.fromkeys(said)]
            if changed:
                self.doubt("unread_script")

    def is_taken(self, command: Command, reads: bool, pipes: bool, opened: bool) -> bool:
        """Do the words of `command`, or its output, name the files of another command?"""
        if reads:
            return True
        if command.verb in cw._FAMILY or command.verb in _READERS:
            return False  # its output is the content of its files, not their names
        return opened or (self.dialect != BASH and pipes)

    def command(self, stage: list[str], inner: list[Inner]) -> Command:
        """The command of a stage, behind keywords, assignments and wrappers with their options."""
        out = Command()
        words, i = list(stage), 0
        while i < len(words):
            glued = _CMD_GLUED.fullmatch(words[i]) if self.dialect == CMD else None
            if glued:
                words[i : i + 1] = glued.groups()
            word, name = words[i], _name(words[i])
            if name in _KEYWORDS:
                i += 1
            elif self.dialect == POWERSHELL and word[:1] == "$" and words[i + 1 : i + 2] == ["="]:
                out.assigned = True
                self.set_variable(word[1:], words[i + 2 :])
                i += 2
            elif self.dialect == POWERSHELL and word[:1] == "$" and "=" in word[1:]:
                out.assigned = True
                words[i] = word.split("=", 1)[1]
                self.set_variable(word[1:].split("=", 1)[0], [w for w in words[i:] if w])
                i += not words[i]
            elif self.dialect == BASH and cw._ASSIGNMENT.match(word):
                name, _equals, value = word.partition("=")
                self.name([value])
                said = _said(_words_of(value))
                if value == "$" and self.now.followed:
                    said = _said(self.following)
                self.assign(name, [said or value])
                i += 1
            elif name in _WRAPPERS:
                out.from_pipe |= name == "xargs"
                start = i + 1
                i, sure = self.wrapper_options(words, start, name, inner)
                i += name in _OWN_WORD
                if name == "wsl" and " " in "".join(words[i : i + 1]):
                    inner.append((words[i], BASH, False))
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

    def set_variable(self, name: str, words: Sequence[str]) -> None:
        """PowerShell's `$x = …`: a value if there is only one, and nobody knows otherwise."""
        said = self.joined(self.following) if not words and self.now.followed else None
        alone = len(words) == 1 and len(self.now.stages) == 1 and not self.now.followed
        self.assign(name, [words[0]] if alone else [said or "${unknown}"])

    def wrapper_options(
        self, words: list[str], i: int, wrapper: str, inner: list[Inner]
    ) -> tuple[int, bool]:
        sure, values = True, _WRAPPERS[wrapper]
        splits = "--split-string" in values
        while i < len(words) and len(words[i]) > 1 and words[i][0] == "-":
            option = words[i]
            i += 1
            if option == "--":
                break
            flag, equals, value = option.partition("=")
            for change in _CHANGES_FOLDER.get(wrapper, ()):
                if option == change:
                    self.moves += words[i : i + 1]
                elif option.startswith(change) and (equals or change[:2] != "--"):
                    self.moves.append(option[len(change) :].removeprefix("="))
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
        family = cw._FAMILY.get(verb)
        if not verb:
            return
        if verb in _MOVES:
            if self.dialect == CMD:
                args = [a for a in args if not _CMD_SWITCH.fullmatch(a)]  # `cd /d folder`
            moves = (_named(args, "-path", "-literalpath") if shell else []) or _operands(args)[:1]
            moves = [way for one in moves for way in self.resolved(self.expand(one))]
            self.moves += moves or ["~"]
            for base in self.values.get("cdpath", ()):
                self.moves += [
                    os.path.join(b, m)
                    for b in base.split(":" if "/" in base[:1] else ";")
                    for m in moves
                ]
        elif verb in _HARMLESS or (verb == "type" and not shell):
            if verb in _WHERE:
                self.name(["."])
            if verb == "printf" and args[:1] == ["-v"]:
                self.name(args[2:])
            for name, equals, value in (a.partition("=") for a in args if verb in _ASSIGNS):
                self.assign(name, [value] if equals and name else [])
        elif verb in _LOOKS:
            self.add("read", args, loose=True)
            if verb == "join-path":
                self.pairs(_operands(args))
        elif verb in _TREE_COPIES:
            self.copy_tree(verb, args)
        elif verb in _ARCHIVES:
            self.archive(command, inner)
        elif verb in _RENAMES_FOLDER:
            self.add("link", args, loose=True)
        elif verb in {".", "source"}:
            self.interprets = True
            self.unknown(command, False, inner)
        elif verb in _STARTS:
            self.launch(args, inner)
        elif verb in _CIM:
            self.cim(args, inner)
        elif verb in _SHELLS or verb in {"cmd", "powershell", "pwsh"}:
            self.shell(verb, args, inner)
        elif verb in _EVALUATORS:
            words = args[1:] if args and "-command".startswith(args[0].lower()) else args
            self.interprets |= not words or words[0][:1] == "$"
            self.evaluate(verb, words, inner)
        elif verb == "find" and not shell:
            self.find(args, taken, inner)
            return
        elif verb == "git":
            self.git(args, inner)
        elif verb in _COPIES:
            self.copy(verb, args)
        elif verb == "mklink":
            names = [a for a in args if not _CMD_SWITCH.fullmatch(a)]
            self.add("write", names[:1])
            self.links(names[1:], names[0] if names else ".")
        elif verb in cw._WRITE_CONTENT and (shell or verb not in cw._POWERSHELL_ONLY):
            self.add("write", self.content_targets(args))
        elif verb in _FILE_VERBS or verb in _RENAMES:
            self.file_verb(verb, args)
        elif verb in _READERS or (
            family not in {None, "python"} and (shell or verb not in cw._POWERSHELL_ONLY)
        ):
            self.reader(verb, family, args)
        elif verb in _LOOPS:
            # What the loop goes through, if it is written there.
            words = args[args.index("in") + 1 :] if "in" in args else args
            if "in" in args and self.dialect == BASH:
                self.assign(args[0], words)
            plain = (w for w in words if not any(c in w for c in "*?["))
            self.add("edit", plain, loose=True, aside=True)
        else:
            self.unknown(command, opened or (taken and shell), inner)
            return
        if verb in _FILE_VERBS | _RENAMES | _COPIES | cw._WRITE_CONTENT and (
            self.dialect == POWERSHELL and any(map(_SPLAT.fullmatch, args))
        ):
            self.doubt("built_path")  # `Remove-Item @options`
        if taken:
            self.loosen(args)

    def evaluate(self, verb: str, words: Sequence[str], inner: list[Inner]) -> None:
        """`eval` and `Invoke-Expression`."""
        text = " ".join(words)
        if self.now.followed and (not words or list(words) == ["$"]):
            if self.dialect == POWERSHELL:
                said = self.joined(self.following)
            else:
                said = _said(self.following)
                if self.following and _name(self.following[0]) in _PRINTS_SETTINGS:
                    return
            if said is None:
                self.doubt("unknown_command")
                return
            text = " ".join((said, *self.after))
        self.script(text, self.dialect, inner)

    def launch(self, args: list[str], inner: list[Inner]) -> None:
        """`Start-Process` and `start`: another way of writing a command."""
        native = self.dialect == POWERSHELL
        if native:
            self.moves += _named(args, "-workingdirectory")
            self.add("write", _named(args, "-redirectstandarderror", "-redirectstandardoutput"))
            program = _named(args, "-filepath")
            plain = [a for a in _operands(args, _START_VALUES) if a not in program]
            words = [*program, *plain[: not program], *_named(args, "-argumentlist")]
            words += plain[not program :]
            words = [piece for word in words for piece in word.split(",") if piece]
        else:
            words = list(args)
            while words and (
                not words[0] or _TREE_SWITCH.fullmatch(words[0]) or words[0][0] == "-"
            ):
                if words.pop(0).lower().lstrip("/") == "d":
                    self.moves += words[:1]
                    words = words[1:]
        if not words:
            if self.now.followed:
                self.doubt("unknown_command")
            return
        prefix = "& " if native else ""
        inner += [(prefix + text, self.dialect, False) for text in _joined(words)]

    def cim(self, args: list[str], inner: list[Inner]) -> None:
        """`Invoke-CimMethod … @{CommandLine='…'}` starts a program."""
        text = " ".join(args)
        at = text.lower().find("commandline")
        if at < 0:
            if any(w.lower() == "create" for w in args) or "@" in text:
                self.doubt("unknown_command")
            return
        command = text[at + len("commandline") :].lstrip(" =").split("}", 1)[0]
        if "$" in command and self.resolved(command) == [command]:
            self.doubt("unknown_command")
        inner += [(one, CMD, False) for one in self.resolved(command)]

    def loosen(self, words: Sequence[str]) -> None:
        """The words of a command whose output names the files of another one: each by itself, and
        inside the others (`Get-ChildItem folder -Filter name`)."""
        plain = _operands(words)
        self.add("edit", plain, loose=True, aside=True)
        self.pairs(plain)

    def pairs(self, words: Sequence[str]) -> None:
        notable = [w for w in dict.fromkeys(words) if _notable(w)]
        for a in dict.fromkeys(words):
            inside = [b for b in (words if a == words[0] else notable) if b != a]
            both = [os.path.join(self.expand(a), self.expand(b)) for b in inside]
            self.add("edit", both, loose=True, hidden=True, aside=True)
            self.name(both)

    def unknown(self, command: Command, itself: bool, inner: list[Inner]) -> None:
        """Every word counts; `itself`: the first one too, since it may be a value
        (`('f')`, `'f' | Remove-Item`)."""
        args = [*([command.word] if itself else []), *command.args]
        if command.verb in _WITH_COMMAND:
            code = [b for a, b in pairwise(args) if a in {"-c", "--command"}]
            inner += [(text, BASH, False) for text in code]
        # `('f')`, `$x = 'f'`: a value, that by itself does nothing to anything.
        value = self.dialect == POWERSHELL and _is_value(command.word) and not self.method(command)
        # `& $tool x` and `C:\\tool.exe x` are commands; `'a', 'b'` is a list.
        value &= not command.args or "," in {command.word[-1:], command.args[0][:1]}
        self.add("edit", args, loose=True, aside=value)
        self.add("edit", _inside_options(args), loose=True, aside=value)
        self.name([command.word, *command.args])
        if self.dialect == POWERSHELL:
            self.methods(command, inner)
        self.leaves(command, value or itself and self.dialect == POWERSHELL)
        notable = [a for a in args if _notable(a)]
        for folder in args if notable else []:
            self.into(folder, [n for n in notable if n is not folder])

    def methods(self, command: Command, inner: list[Inner]) -> None:
        """The methods of .NET that run a command or say where a folder is."""
        word, method = command.word.lower(), self.method(command)
        following = [w.strip(",") for w in self.following if w not in {",", ""}]
        if method.startswith(_BUILDING_METHODS):
            self.builds = True
            for one in following:
                self.name(["$" + _SYSTEM_FOLDERS.get(one.lower(), one)])
        elif (
            (method == "create" and "scriptblock" in word)
            or method in {"invokescript", "newscriptblock"}
            or (method == "start" and "process" in word)
        ):
            starts = method == "start"
            text = self.joined(self.following) if not starts else "& " + " ".join(following)
            if not self.following or text is None:
                self.doubt("unknown_command")
            else:
                self.script(text, POWERSHELL, inner)

    def leaves(self, command: Command, value: bool) -> None:
        """What a command that nobody here knows may leave in the folder where it runs."""
        verb, args = command.verb, command.args
        if (
            value
            or self.now.goes_on
            or self.now.array
            or "$" in command.word
            or self.looks(command)
        ):
            return
        first = args[0].lower() if args else ""
        if verb == "unzip":
            if not any(_letters(a) & set("lptvZ") for a in args):
                self.extract([b for a, b in pairwise(args) if a == "-d"])
        elif verb == "expand-archive":
            operands = _operands(args, {"-destinationpath", "-literalpath", "-path"})
            named = _named(args, "-literalpath", "-path")
            self.extract(_named(args, "-destinationpath") or operands[not named :])
        elif verb in {"7z", "7za", "7zr"}:
            if first in {"e", "x"}:
                self.extract([a[2:] for a in args if a[:2] == "-o"])
        elif verb == "gh" and "download" in args:
            self.extract([b for a, b in pairwise(args) if a in {"-D", "--dir"}])
        elif (
            verb == "unrar"
            or (verb == "jar" and "x" in first)
            or (verb == "cpio" and any("i" in _letters(a) or a == "--extract" for a in args))
        ):
            self.here(extracts=True)
        elif verb != "tar":
            self.here()

    def shell(self, verb: str, args: list[str], inner: list[Inner]) -> None:
        if verb in _POWERSHELLS:
            # It takes `/c` and long dashes too.
            args = [re.sub(r"^[/\u2013\u2014\u2015](?=[A-Za-z]+$)", "-", a) for a in args]
            for flag in (a.lower().split(":", 1)[0] for a in args):
                if flag in {"-e", "-ec"} or (len(flag) > 2 and "-encodedcommand".startswith(flag)):
                    self.doubt("encoded_command")
        if verb == "cmd":
            args = [a[1:] if a[:2] == "//" else a for a in args]  # Git Bash asks for `//c`
            rest: list[str] = []
            for index, arg in enumerate(args):
                if found := _CMD_RUNS.fullmatch(arg):
                    rest = [w for w in (found[1], *args[index + 1 :]) if w]
                    break
        else:
            rest = cw.wrapped_words("sh" if verb in _SHELLS else verb, args)
        if verb in _SHELLS:
            for text in rest:
                self.script(text, BASH, inner)
            self.interprets |= rest[0][:1] == "$" if rest else not _operands(args)
        elif verb == "cmd":
            inner += [(one, CMD, False) for text in _joined(rest) for one in self.resolved(text)]
        else:
            # With no `-File`, whatever is not an option is a command too.
            for text in _joined(rest or args):
                self.script(text, POWERSHELL, inner)
            self.interprets |= bool(rest) and rest[0][:1] == "$"
        others = [a for a in args if a not in rest]
        self.add("edit", others, loose=True)
        self.name(others)

    def reader(self, verb: str, family: str | None, args: list[str]) -> None:
        writes = {
            "sed": any(a.startswith("--in-place") or "i" in _cluster(a) for a in args),
            "awk": "inplace" in args,
            "other": any(a in {"-i", "--inplace", "--in-place"} for a in args),
            None: verb in {"iconv", "sort"} and any(a.startswith(("-o", "--o")) for a in args),
        }.get(family, False)
        operands = _operands(args, cw._VALUE_FLAGS.get(family or "", ()))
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
        links = {v.lower() for v in _named(args, "-itemtype", "-type")} & _LINK_TYPES
        kind = "edit" if verb in _RENAMES else "write"
        if verb == "touch" or (verb in _MAKE_FOLDERS and not links):
            kind = "make"
        flags = ("-path", "-literalpath", "-filepath")
        named = _named(args, *flags) if self.dialect != BASH else []
        operands = _operands(args, {"-value", "-encoding", "-itemtype", "-name", *flags})
        self.add(kind, [*named, *operands])
        if verb in _RENAMES or verb in _REMOVES:
            self.add("move", [*named, *operands])
        self.add(kind, _inside_options(args), loose=True)
        whole = [*named, *operands]
        for name in _named(args, "-name", "-newname") if self.dialect != BASH else []:
            named = [os.path.join(self.expand(folder), name) for folder in whole or ["."]]
            self.add("write" if verb in _RENAMES else kind, named)
        if verb in _RENAMES:
            folder = os.path.dirname(whole[0]) if whole else ""
            self.add("write", (os.path.join(folder, _last(new)) for new in whole[1:]))
        if verb in {"new-item", "ni"} and links:
            self.links(_named(args, "-target", "-value"), whole[0] if whole else ".")

    def links(self, sources: Sequence[str], link: str) -> None:
        sources, link = [self.expand(s) for s in sources], self.expand(link)
        self.add("link", sources)
        # The target of a symbolic link starts at the folder of the link, `link` itself if it is one.
        for folder in dict.fromkeys((os.path.dirname(link) or ".", link)):
            self.add("link", (os.path.join(folder, s) for s in sources))

    def copy(self, verb: str, args: list[str]) -> None:
        shell = self.dialect != BASH
        folders: list[str] = []
        makes_link = verb in {"link", "ln"}
        contents = False  # `-T`: the target is the copy itself and not where it goes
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
                contents |= arg == "--no-target-directory" or (
                    arg[:1] == "-" != arg[1:2] and "T" in arg
                )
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
            self.into(folder, rest, sure or len(rest) > 1, contents)
            if makes_link:
                self.links(rest, folder)

    def copy_tree(self, verb: str, args: list[str]) -> None:
        """Programs that copy what is in a folder into another one, and may take away the first."""
        if verb == "rsync":
            operands = _operands(args, _RSYNC_VALUES)
            sources, target = operands[:-1], operands[-1:]
            files: list[str] = []
            takes = sources if "--remove-source-files" in args else []
            takes += target if any(a.startswith("--del") for a in args) else []
            self.add("edit", _inside_options(args), loose=True)
        else:
            switches = [m for m in map(_TREE_SWITCH.fullmatch, args) if m]
            self.add("write", (m[2] for m in switches if m[2]), loose=True)
            operands = [a for a in args if not _TREE_SWITCH.fullmatch(a)]
            sources, target, files = operands[:1], operands[1:2], operands[2:]
            taking = {m[1].lower() for m in switches} & _ROBOCOPY_TAKES
            takes = [*sources, *target] if verb == "robocopy" and taking else []
        self.add("read", sources)
        self.add("write", target)
        self.add("write", takes)
        self.add("move", takes)
        for folder in target:
            self.into(folder, [*sources, *files], True, contents=True)

    def archive(self, command: Command, inner: list[Inner]) -> None:
        """Packing only reads what goes in, unless it takes it away."""
        verb, args = command.verb, command.args
        if verb == "tar":
            modes = {c for a in args[:1] if a[:2] != "--" for c in a.lstrip("-")}
            modes |= {c for a in args if a[:1] == "-" != a[1:2] and "=" not in a for c in a[1:]}
            modes |= {a[2] for a in args if a in {"--create", "--extract", "--get", "--list"}}
            takes = "--remove-files" in args
            if takes or modes & {"x", "e", "g"} or not modes & {"c", "l", "t"}:
                self.unknown(command, False, inner)
                self.add("move", _operands(args) if takes else [])
                if modes & {"x", "e", "g"}:
                    folders = [b for a, b in pairwise(args) if a in {"-C", "--directory"}]
                    self.extract(folders + [a[12:] for a in args if a.startswith("--directory=")])
                return
            files = [b for a, b in pairwise(args) if a == "--file" or a[-1:] == "f"]
            files += [a[7:] for a in args if a.startswith("--file=")]
            files += [a.split("f", 1)[1] for a in args if a[:1] == "-" != a[1:2] and "f" in a]
            self.add("write" if "c" in modes else "read", files)
            self.add("read", (a for a in args if a not in files), loose=True)
            return
        if verb == "zip":
            operands = _operands(args)
            target, sources = operands[:1], operands[1:]
            takes = any(a == "--move" or (a[:1] == "-" != a[1:2] and "m" in a) for a in args)
        else:
            target = _named(args, "-destinationpath")
            sources = _named(args, "-path", "-literalpath")
            operands = [a for a in _operands(args, {"-path", "-literalpath"}) if a not in target]
            cut = not sources  # the first word is what goes in and the next one, where
            sources += operands[:cut]
            target = target or operands[cut:]
            takes = False
        self.add("write", target)
        self.add("edit" if takes else "read", sources)
        self.add("move", sources if takes else [])

    def git(self, args: list[str], inner: list[Inner]) -> None:
        i = 0
        kept = [*self.values.get("git_dir", ())]
        trees = [*self.values.get("git_work_tree", ())]
        self.moves += trees
        tree = bool(trees)
        while i < len(args) and args[i][:1] == "-":
            flag, equals, value = args[i].partition("=")
            if flag in {"-C", "--work-tree"}:
                self.moves += [value] if equals else args[i + 1 : i + 2]
                tree |= flag != "-C"
            elif flag == "--git-dir":
                kept += [value] if equals else args[i + 1 : i + 2]
            i += 2 if args[i] in {"-C", "-c", "--git-dir", "--work-tree"} else 1
        name, rest = args[i] if i < len(args) else "", args[i + 1 :]
        self.git_files(name, rest)
        if name not in _GIT_LOOKS:
            self.add("write", kept)
        looks = name in {"stash", "submodule"} and rest[:1] in (["list"], ["show"], ["status"])
        if name in _GIT_HERE and not looks:
            self.here()
        if name == "stash":  # the files that it puts away
            self.add("write", [*rest[rest.index("--") + 1 :]] if "--" in rest else [])
            self.add("write", _operands(rest[1:], {"-m"}) if rest[:1] == ["push"] else [])
        elif name == "submodule":
            self.add("write", _operands(rest, {"-b", "--name"})[2:])
        if name == "clean" or (tree and name in _GIT_WRITES):
            where = _operands(rest) or ["."]
            self.add("write", where)
            self.add("move", where)
        if name in _GIT_CREATES:
            self.git_creates(name, _operands(rest, {"-b", "-B", "-o", "--branch", "--depth"}))
        if name in _GIT_HARMLESS:
            return
        operands = _operands(rest)
        if name in _GIT_WRITES:
            self.add("write", operands)
            for folder in operands[-1:] if name == "mv" else []:
                self.into(folder, operands[:-1])
        else:
            self.add("read" if name in _GIT_READS else "edit", operands, loose=True)

    def git_files(self, name: str, args: list[str]) -> None:
        """The files that the options of `git` write, whatever the command."""
        kind, flags = "write", {"--file", "--output", "--output-directory", "--separate-git-dir"}
        if name == "config":
            asks = {"get", "list", "-l", "--list"}
            if any(a in asks or a.startswith("--get") for a in args):
                kind = "read"
            flags |= {"-f"}
        elif name == "apply":
            flags |= {"--directory"}
        elif name in {"archive", "format-patch"}:
            flags |= {"-o"}
        for index, arg in enumerate(args):
            flag, equals, value = arg.partition("=")
            if flag in flags:
                self.add(kind, [value] if equals else args[index + 1 : index + 2])
            elif arg[:2] in flags and arg[:2] != "--":
                self.add(kind, [arg[2:]])

    def git_creates(self, name: str, operands: list[str]) -> None:
        if name == "worktree":
            action, places = operands[:1], operands[1:]
            self.add("write", places)
            self.add("move", places if action in (["move"], ["remove"]) else [])
        elif name == "init":
            self.add("write", operands or ["."])
        else:
            # With no folder, that of the name of the repository.
            names = [_last(o.rstrip("/\\")).removesuffix(".git") for o in operands[:1]]
            self.add("write", operands[1:] or names)

    def find(self, args: list[str], taken: bool, inner: list[Inner]) -> None:
        i = 0
        while i < len(args) and args[i] in {"-H", "-L", "-P"}:
            i += 1
        start = i
        while i < len(args) and args[i][:1] not in {"-", "(", "!"}:
            i += 1
        starts = args[start:i] or ["."]
        names, run, writes = [], None, "-delete" in args
        patterns: list[str] = []
        plain = not {"!", "(", ")", ",", "-not", "-o", "-or"} & set(args[i:])
        for j in range(i, len(args)):
            if args[j] in _FIND_NAMES:
                names += args[j + 1 : j + 2]
                if run is None and "-delete" not in args[i:j] and args[j] in {"-iname", "-name"}:
                    patterns += args[j + 1 : j + 2]
            elif args[j] in _FIND_FILES:
                self.add("write", args[j + 1 : j + 2])
            elif args[j] in _FIND_RUNS and run is None:
                run = args[j + 1 :]
        # Every `-name` has to match: one that leaves the protected files out is enough.
        safe = plain and any(self.filtered([p]) for p in patterns)
        if run:
            run = run[: min((run.index(end) for end in (";", "+") if end in run), default=len(run))]
            command = self.command(run, inner)
            self.stage(command, False, False, inner)
            self.name(a for a in command.args if "{}" not in a)
            writes |= command.verb not in _HARMLESS | _READERS and (
                command.verb not in cw._FAMILY or not self.looks(command)
            )
        if not safe:
            if "-delete" in args:
                self.add("move", starts)
            if run is not None or taken:
                self.name(starts)
                self.listed |= dict.fromkeys(map(self.expand, starts))
        if not writes and not taken and run is None:
            return
        kind = "edit" if writes or taken else "read"
        self.add(kind, starts, loose=True, aside=safe or not writes)
        for folder in starts:
            inside = [*names, *([POLICY_FILENAME] if any(map(names_policy, names)) else [])]
            self.add(kind, (os.path.join(folder, n) for n in inside), loose=True, hidden=True)


def _last(path: str) -> str:
    return path.replace("\\", "/").rsplit("/", 1)[-1]


def _letters(arg: str) -> set[str]:
    """The letters of `-rf`."""
    return set(arg[1:]) if arg[:1] == "-" != arg[1:2] else set()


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


#: `X:` of a disk as WSL, Cygwin and the inside of Git Bash name it.
_MOUNTED = cw.lazy_pattern(r"/(?:mnt|(?:proc/)?cygdrive)/([A-Za-z])(?=/|$)")
#: A name that Windows takes as it is, with its `?` and its `$`: a volume, a share of the system.
_SYSTEM_NAME = cw.lazy_pattern(r"[\\/]{2}(?:[?.][\\/]|[^\\/?*]+[\\/][A-Za-z]\$(?:[\\/]|$))")
_LONG_NAME = cw.lazy_pattern(r"[\\/]{2}[?.][\\/](?:(?=[A-Za-z]:)|(UNC)[\\/])", re.IGNORECASE)
#: `folder::$INDEX_ALLOCATION` and `file::$DATA` are the folder and the file.
_STREAM = cw.lazy_pattern(r":\$?\w*:\$\w+")


_PROVIDER = cw.lazy_pattern(r"(?:microsoft\.powershell\.core\\)?filesystem::", re.IGNORECASE)


def _translated(raw: str) -> str:
    """`raw` with the usual name of a disk or a share of Windows, and without the provider of
    PowerShell."""
    if provider := _PROVIDER.match(raw):
        raw = raw[provider.end() :]
    if os.name != "nt":
        return raw
    if raw[:1] == "/" != raw[1:2] and "/.." in raw:  # `/c/../c/x`, before the disk has its name
        raw = posixpath.normpath(raw)
    if mounted := _MOUNTED.match(raw):
        return f"{mounted[1]}:{raw[mounted.end() :] or '/'}"
    if long := _LONG_NAME.match(raw):
        return ("\\\\" if long[1] else "") + raw[long.end() :]
    return raw


def _may_enter(folder: str) -> bool:
    return os.path.isdir(folder) and os.access(folder, os.X_OK)


class Lookup:
    """Turns the items of an `Analysis` into absolute paths."""

    def __init__(self, cwd: str, environ, analysis: Analysis) -> None:
        self.environ = environ
        self.context = analysis.context
        self.makes_folder = analysis.makes_folder
        self.found: dict[Touch, None] = {}
        self.located: dict[tuple[str, bool], list[str]] = {}
        self.folders = [cwd]
        there: list[str] = []
        if analysis.start:
            there = [p for p in self.at(analysis.start) if os.path.isabs(p) and self.enters(p)]
            if there and cw._ABSOLUTE.match(analysis.start):
                self.folders = there
        self.folders = self.walk(self.folders, analysis.moves)
        #: Where the commands run, without the folder of the session if it is sure that they left.
        self.here = self.walk(there, analysis.moves[1:]) if there else self.folders

    def enters(self, folder: str) -> bool:
        return self.context.reachable(folder) and _may_enter(folder)

    def walk(self, folders: list[str], moves: Iterable[str]) -> list[str]:
        for move in moves:
            words = [word for word, _loose in self.variants(move, True, BASH)]
            moved = [f for word in words for f in self.at(word, folders)]
            folders = list(dict.fromkeys([*folders, *moved]))
            if len(folders) > _MAX_FOLDERS:
                raise Unsure("too_many_folders", folders)
        return folders

    def at(self, raw: str, folders: Sequence[str] | None = None) -> list[str]:
        found: list[str] = []
        raw = _translated(raw)
        if _SYSTEM_NAME.match(raw):
            return [raw]
        for folder in self.folders if folders is None else folders:
            path = cw.resolve(raw, folder, self.environ, normalize=False)
            found += spellings(path) if path else []
        return found

    def is_folder(self, path: str) -> bool:
        return self.context.reachable(path) and os.path.isdir(path)

    def is_file(self, path: str) -> bool:
        return self.context.reachable(path) and _there_is(path)

    def variants(self, raw: str, loose: bool, dialect: str) -> Iterator[tuple[str, bool]]:
        """`(text, loose)`: the words that the shell, or the program, may make of `raw`."""
        words = [(raw, loose)]
        if "{" in raw and ("," in raw or ".." in raw):
            words += [(w, loose) for w in _braces(raw) if w != raw]
        if dialect != BASH and "," in raw:
            words += [(w, loose) for w in raw.split(",")]
        for word, is_loose in dict.fromkeys(words):
            word = _STREAM.sub("", word)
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
        if (raw, hidden) not in self.located:
            self.located[raw, hidden] = self.look_up(_translated(raw), hidden)
        return self.located[raw, hidden]

    def look_up(self, raw: str, hidden: bool) -> list[str]:
        if _SYSTEM_NAME.match(raw):
            return self.at(raw)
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

        if not self.context.reachable(pattern):
            return []
        found = list(islice(iglob(pattern, include_hidden=hidden), _MAX_GLOB_MATCHES + 1))
        if len(found) > _MAX_GLOB_MATCHES:
            raise Unsure("too_many_files", [os.path.dirname(found[0])])
        return found

    def note(self, kind: str, path: str, loose: bool) -> None:
        if loose and kind in {"edit", "read"} and not self.is_file(path):
            if kind == "read":
                return
            kind = "write"
        self.found[(kind, path)] = None

    def item(self, item: Item) -> None:
        if item.here:
            for folder in self.here:
                self.note(item.kind, folder, False)
            return
        for word, loose in self.variants(item.raw, item.loose, item.dialect):
            paths = self.locate(word, item.hidden)
            if not item.names:
                for path in paths:
                    if item.aside and self.is_folder(path):
                        continue
                    self.note(item.kind, path, loose)
                continue
            sure = item.folder or self.makes_folder or word[-1:] in {"/", "\\"}
            folders = [p for p in paths if sure or self.is_folder(p)]
            if folders:
                names = {name for raw in item.names for name in self.last_names(raw, item)}
                for folder in folders:
                    for name, is_folder in sorted(names):
                        target = os.path.join(folder, name) if name else folder
                        self.note("write", target, False)
                        if is_folder:  # what the one that is there had gets covered
                            self.note("move", target, False)

    def last_names(self, raw: str, item: Item) -> Iterator[tuple[str, bool]]:
        """`(name, is it a folder)` of what a copied `raw` leaves in the folder that receives it."""
        for word, _loose in self.variants(raw, True, item.dialect):
            sources = self.locate(word, item.hidden)
            last = _last(word.rstrip("/\\"))
            if any(c in word for c in "*?["):
                yield from ((os.path.basename(path), self.is_folder(path)) for path in sources)
                continue
            # The folder itself or, by how it is written or by the program, what is in it.
            if item.contents or last == "." or word[-1:] in {"/", "\\"}:
                for source in filter(self.is_folder, sources):
                    with os.scandir(source) as entries:
                        inside = list(islice(entries, _MAX_GLOB_MATCHES + 1))
                    if len(inside) > _MAX_GLOB_MATCHES:
                        raise Unsure("too_many_files", [source])
                    yield from ((entry.name, entry.is_dir()) for entry in inside)
            if last != ".":
                yield last, any(map(self.is_folder, sources))


def _file_uri(text: str) -> str:
    from urllib.parse import unquote

    path = unquote(text[7:])
    return path[1:] if os.name == "nt" and re.match(r"/[A-Za-z]:", path) else path


def _literal(path: str, cwd: str, environ) -> list[str]:
    """The absolute path of an argument that is a path as it is (`Read`'s), special characters
    included: the tool opens that very name."""
    if path[:7].lower() == "file://":
        path = _file_uri(path)
    path = cw._expand_home(path, environ)
    path = _translated(path)
    drive = cw._GIT_BASH_DRIVE.match(path) if os.name == "nt" else None
    if drive:
        path = f"{drive.group(1)}:/{drive.group(2)}"
    return spellings(os.path.join(cwd, path))


def _shell(command: str, tool: str, cwd: str, environ, context: Context) -> list[Touch]:
    dialect = POWERSHELL if tool == "PowerShell" else BASH
    analysis = Analysis(environ, context)
    doubts = analysis.doubts
    try:
        analysis.run(command, dialect)
    except Unsure as exc:
        doubts.append(exc)
    except RecursionError:
        doubts.append(Unsure("too_nested"))
    analysis.settle()
    lookup = Lookup(cwd, environ, analysis)
    for item in analysis.items:
        try:
            lookup.item(item)
        except Unsure as exc:
            exc.only_reads = item.kind == "read" and not item.names
            doubts.append(exc)
    if doubts:
        raise _together(doubts, lookup.found, lookup.folders)
    return list(lookup.found)


# --- Tools of other MCP servers -------------------------------------------------------------------

_PATH_KEYS = frozenset(
    {
        "destination", "dir", "directory", "dst", "file", "file_path", "filename", "filepath", "files",
        "folder", "new_path", "old_path", "path", "paths", "source", "src", "target", "uri",
    }
)  # fmt: skip
_COMMAND_KEYS = frozenset({"cmd", "code", "command", "commands", "script"})
#: What the name of a tool says that it does.
_TAKES = cw.lazy_pattern(r"clean|delete|erase|move|purge|remove|rename|trash")
_LOOKING_WORDS = frozenset(
    {
        "exists", "find", "get", "info", "list", "ls", "read", "search", "show", "stat", "tree",
        "view",
    }
)  # fmt: skip
_CHANGING_WORDS = frozenset(
    {
        "add", "append", "copy", "create", "edit", "execute", "insert", "make", "patch", "put",
        "replace", "run", "save", "set", "sync", "update", "write",
    }
)  # fmt: skip
_WITH_SUFFIX = cw.lazy_pattern(r"[^\s/\\]*\.[A-Za-z0-9_]{1,12}")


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


def _mcp(tool: str, tool_input: dict, cwd: str, environ, context: Context) -> list[Touch]:
    """Every path in the arguments of a tool of another MCP server. Only its name says what it does,
    so each one is read and, unless the name is that of a reader, written; one that names a policy
    file is always written."""
    reader = cw.mcp_reader(tool)
    words = set(
        re.split(r"[^a-z]+", re.sub(r"([a-z])([A-Z])", r"\1_\2", tool.split("__")[-1]).lower())
    )
    takes = bool(_TAKES.search(tool.split("__")[-1].lower()))
    looks = not takes and bool(words & _LOOKING_WORDS) and not words & _CHANGING_WORDS
    kind = "make" if words & {"create", "make", "mkdir"} and not takes else "write"
    found: dict[Touch, None] = {}
    doubts: list[Unsure] = []
    try:
        for count, (key, text) in enumerate(_strings(tool_input)):
            if count >= _MAX_STRINGS:
                raise Unsure("too_many_arguments")
            if key in _COMMAND_KEYS:
                unsure: list[Unsure] = []
                shells = ("Bash", "PowerShell") if os.name == "nt" else ("Bash",)
                for name in shells:
                    try:
                        found |= dict.fromkeys(_shell(text, name, cwd, environ, context))
                    except Unsure as exc:
                        unsure.append(exc)
                        found |= dict.fromkeys(exc.touches)
                # What only one of the shells cannot tell may be the other one's language, and a
                # `code` any other.
                sure = key == "code" or len(unsure) < len(shells)
                doubts += [d for d in unsure if not (sure and d.only_in_use)]
            may, loose = _path_like(key, text)
            for path in _literal(text, cwd, environ) if may else []:
                there = context.reachable(path)
                if not loose or (there and _there_is(path)):
                    found[("read", path)] = None
                if names_policy(path) or not (reader or (looks and there and os.path.isdir(path))):
                    found[(kind, path)] = None
                if takes:
                    found[("move", path)] = None
    except Unsure as exc:
        exc.only_reads = reader or looks
        doubts.append(exc)
    if doubts:
        raise _together(doubts, found, ())
    return list(found)


# --- The door -------------------------------------------------------------------------------------


def touched(
    tool_name: str, tool_input: dict, cwd: str | None, environ=None, context: Context | None = None
) -> list[Touch]:
    """`(kind, absolute path)` of every file a call may touch. Our own MCP tools give nothing (the
    server asks the policy itself), and `Grep` is a written limit. Raises `Unsure` at a cap."""
    cwd = cwd or os.getcwd()
    context = context or Context()
    if tool_name in cw.SHELL_TOOLS or (not tool_name and "command" in tool_input):
        command = tool_input.get("command")
        if not isinstance(command, str):
            return []
        return _shell(command, tool_name, cwd, environ, context)
    if tool_name == "Read":
        kind, names = "read", [tool_input.get("file_path")]
    elif tool_name in cw.WRITE_TOOLS:
        # An edit answers with a piece of the file; a write only says it was written.
        kind = "write" if tool_name == "Write" else "edit"
        names = [tool_input.get("file_path"), tool_input.get("notebook_path")]
    elif tool_name.startswith(cw.MCP_PREFIX):
        own = tool_name.split("__")[1:2] and tool_name.split("__")[1] in cw.OWN_MCP_SERVERS
        return [] if own else _mcp(tool_name, tool_input, cwd, environ, context)
    else:
        return []
    texts = [n for n in names if isinstance(n, str) and n]
    return [(kind, path) for text in texts for path in _literal(text, cwd, environ)]
