"""panel-redesign-astro: the panel's front, its own tests and the built page (REQ-005, REQ-010)."""

from __future__ import annotations

import html
import importlib.util
import itertools
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from local_delegate import cost, legacy_names
from local_delegate.web import metrics

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "frontend" / "apps" / "panel"
SOURCE = APP / "src"
BUILT = ROOT / "src" / "local_delegate" / "resources" / "panel"
CATALOG = ROOT / "src" / "local_delegate" / "resources" / "i18n"
#: The first line that runs TypeScript without flags, as `frontend/package.json` asks.
MIN_NODE = (22, 23, 4)
#: Without the typeface; the frozen drawing library is not part of the build.
MAX_BUILT_BYTES = 380 * 1024

if not APP.is_dir():
    pytest.skip("frontend/ is not in the tree (sdist)", allow_module_level=True)


def _node() -> str:
    node = shutil.which("node")
    if not node:
        pytest.skip("node is not installed")
    said = subprocess.run([node, "--version"], capture_output=True, text=True, timeout=30).stdout
    version = tuple(int(part) for part in re.findall(r"\d+", said)[:3])
    if version < MIN_NODE:
        pytest.skip(f"node {said.strip()} does not run TypeScript; {MIN_NODE} or later is needed")
    return node


def _sources(*suffixes: str) -> list[Path]:
    files = [f for f in sorted(SOURCE.rglob("*")) if f.suffix in suffixes]
    assert files, f"no {suffixes} under {SOURCE}"
    return files


def _page() -> str:
    return (BUILT / "index.html").read_text(encoding="utf-8")


def _built(suffix: str) -> str:
    files = sorted((BUILT / "panel").glob(f"*{suffix}"))
    assert files, f"no {suffix} in the built panel"
    return "\n".join(f.read_text(encoding="utf-8") for f in files)


# --- The front's own tests -----------------------------------------------------------------------


def test_the_front_passes_its_own_tests():
    run = subprocess.run(
        [_node(), "--test", *(str(f) for f in sorted((APP / "test").glob("*.test.ts")))],
        cwd=APP,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=120,
    )
    assert run.returncode == 0, run.stdout[-4000:] + run.stderr[-2000:]
    passed = re.search(r"^\S+ pass (\d+)$", run.stdout, re.MULTILINE)
    assert passed and int(passed.group(1)) >= 55, run.stdout[-1000:]


def _rows() -> list[dict]:
    """The shapes a usage row can have, crossed: each field that changes the accounting."""
    base = {"ts": "2026-12-20T12:00:00+00:00", "tool": "local_summarize", "model": "m"}
    caller = {"caller_model": "claude-opus-5-5", "caller_thread": "main"}
    shapes = itertools.product(
        ({"ok": True}, {"ok": False}, {"ok": False, "connection_failure": True, "chunks": 2}),
        ({"source": "path"}, {"source": "inline"}, {}),
        ({}, {"input_unit": "bytes"}, {"tool": "local_describe_image"}),
        ({}, {"output_to_file": True}, {"coalesced": True}, {"program_only": True}),
        (
            {"chars_in": 40_001, "chars_out": 1_203},
            {
                "chars_in": "9000",
                "chars_out": "x",
                "tokens_in": 2_500,
                "tokens_out": 90,
                "chunks": 4,
            },
            {"chars_in": 10, "chars_out": 9_999, "tokens_in": 0, "tokens_out": 0},
            {},
        ),
    )
    rows = [{**base, **caller, **dict(itertools.chain(*(d.items() for d in s)))} for s in shapes]
    extras = (
        {"model_requested": "a"},
        {"model_requested": "a", "routing": "affinity"},
        {"ok": False, "error_class": "configuracion"},
        {"fallback_class": "timeout"},
        # Only `ok` exactly false is a failure.
        {"ok": None},
        {"ok": 0},
    )
    rows += [{**base, **caller, "source": "path", "chars_in": 8_000, **e} for e in extras]
    return rows + _density_rows()


def _density_rows() -> list[dict]:
    """One row per way the server resolves a density: the panel follows the row, never its own."""
    base = {"ts": "2026-12-20T12:00:00+00:00", "tool": "local_summarize", "model": "m", "ok": True}
    text = {**base, "source": "path", "chars_in": 4_000, "tokens_in": 1_100, "tokens_out": 90}
    opus = {"caller_model": "claude-opus-5-5"}
    haiku = {"caller_model": "claude-haiku-4-5"}
    image = {"tool": "local_describe_image", "input_unit": "bytes", "path": "C:/img/shot.png"}
    return [
        {**text, **opus, "path": "C:/docs/guide.md"},
        {**text, **opus, "source": "inline", "chars_out": 4_000, "output_to_file": True},
        {**text, **haiku, "path": "C:/docs/notes.md"},
        {**text, **opus, "path": "C:/data/dump.bin"},
        {**text, **haiku, **image, "chars_in": 250_000, "chars_out": 800},
        {**text, "caller_model": "claude-unknown-9", "path": "C:/src/app.py"},
    ]


#: Name in the panel -> name in the server.
SAME_FIGURE = {
    "calls": "backend_calls",
    "tokensIn": "tokens_in",
    "tokensOut": "tokens_out",
    "saved": "saved",
    "returned": "returned",
    "net": "net",
    "estimated": "estimated",
    "fallback": "fallback",
    "cause": "cause",
    "charsSavedText": "chars_saved_text",
    "bytesSavedImage": "bytes_saved_image",
    "charsSavedOutput": "chars_saved_output",
    "charsReturned": "chars_returned",
    "failed": "failed",
    "connectionFailed": "connection_failed",
}


def test_the_detail_of_a_delegation_counts_like_the_server(tmp_path):
    rows = cost.merge(_rows(), log_dir=tmp_path)
    script = f"""
import {{ readFileSync }} from "node:fs";
import {{ loadTexts }} from "{(SOURCE / "lib" / "i18n.ts").as_uri()}";
import {{ acct }} from "{(SOURCE / "lib" / "accounting.ts").as_uri()}";
const {{ rows, legacy }} = JSON.parse(readFileSync(0, "utf-8"));
loadTexts({{ i18n: {{ es: {{}}, en: {{}} }}, legacy_values: legacy }});
console.log(JSON.stringify(rows.map(acct)));
"""
    run = subprocess.run(
        [_node(), "--input-type=module", "-e", script],
        input=json.dumps({"rows": rows, "legacy": legacy_names.PANEL_VALUE_ALIASES}),
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=60,
    )
    assert run.returncode == 0, run.stderr[-2000:]
    seen = json.loads(run.stdout)
    assert len(seen) == len(rows)
    for row, js in zip(rows, seen, strict=True):
        server = metrics._accounting(row)
        assert {k: js[k] for k in SAME_FIGURE} == {k: server[v] for k, v in SAME_FIGURE.items()}, (
            row
        )
    # The sample has to reach the figures, or every comparison is zero against zero.
    assert any(js["net"] > 0 for js in seen)
    assert any(js["net"] < 0 for js in seen)
    assert any(js["cause"] == "configuration" for js in seen)
    cells = [row["density"]["text"] for row in rows if row["density"]["text"]]
    assert {origin for _c100, origin in cells} >= {"measured", "unnumbered", "conservative"}
    assert {row["family"] for row in rows} >= {"new", "previous"}
    assert any("assumed_family" in row["marks"] for row in rows)


def test_the_js_uses_a_single_failure_predicate():
    """`ok: null`, `ok: 0` and a missing `ok` are not failures: the rule is `ok === false`."""
    # `response.ok` is the one of HTTP, not of a delegation.
    loose = re.compile(
        r"!\s*(?!response\b)[\w?.]+\.ok\b|\b(?!response\b)[\w?]+\.ok\s*(?:\?(?!\?)|&&|\|\|)"
    )
    sources = {f.name: f.read_text(encoding="utf-8") for f in _sources(".ts", ".astro")}
    assert sorted(name for name, text in sources.items() if loose.search(text)) == []
    assert any("e.ok === false" in text for text in sources.values())
    assert loose.search("if (!e.ok) return") and loose.search("e.ok ? 'ok' : 'err'")


# --- The source ----------------------------------------------------------------------------------


def test_only_the_client_layer_talks_to_the_network():
    """REQ-010: a section never asks by itself; the scheduler and its cancellation see them all."""
    outside = re.compile(r"\bfetch\s*\(|XMLHttpRequest|EventSource|WebSocket|sendBeacon")
    found = {
        f.relative_to(SOURCE).as_posix()
        for f in _sources(".ts", ".astro")
        if outside.search(f.read_text(encoding="utf-8"))
    }
    assert found == {"api/request.ts"}


def test_the_data_is_painted_as_text():
    """The log carries names of folders and answers of a model: none of it is ever markup."""
    markup = re.compile(r"innerHTML|outerHTML|insertAdjacentHTML|document\.write|set:html|\beval\(")
    # Our own mark, read from the package while building: no data goes through it.
    brand = '<span class="mark" aria-hidden="true" set:html={mark} />'
    for file in _sources(".ts", ".astro"):
        for number, line in enumerate(file.read_text(encoding="utf-8").splitlines(), 1):
            line = line.replace(brand, "")
            assert not markup.search(line) or line.lstrip().startswith(("//", "*", "/*")), (
                f"{file.name}:{number}: {line.strip()}"
            )


def _keys_in_use() -> set[str]:
    literal = re.compile(r"""\bT\(\s*"([\w.]+)"|data-t(?:-rich|-title|-aria)?="([\w.]+)\"""")
    return {
        one or other
        for file in _sources(".ts", ".astro")
        for one, other in literal.findall(file.read_text(encoding="utf-8"))
    }


@pytest.mark.parametrize("language", ["es", "en"])
def test_every_text_asked_for_is_in_the_catalogue(language):
    texts = json.loads((CATALOG / language / "panel.json").read_text(encoding="utf-8"))
    used = _keys_in_use()
    assert len(used) > 100
    assert sorted(key for key in used if f"panel.{key}" not in texts) == []


def test_every_reason_a_hook_records_has_its_label():
    """With the real log, «mcp_absent» and «step_aside» came out raw: the list was kept by hand."""
    hooks = ROOT / "src" / "local_delegate" / "resources" / "hooks"
    recorded = {
        reason
        for file in hooks.glob("*.py")
        for reason in re.findall(
            r"""["']?reason["']?\s*[=:]\s*["'](\w+)["']""", file.read_text(encoding="utf-8")
        )
    }
    assert {"small", "step_aside", "mcp_absent"} <= recorded
    known = (SOURCE / "lib" / "labels.ts").read_text(encoding="utf-8")
    known = re.search(r"hookReason: \[(.*?)\]", known, re.DOTALL).group(1)
    assert sorted(recorded - set(re.findall(r'"(\w+)"', known))) == []


def test_every_known_value_has_its_text():
    known = (SOURCE / "lib" / "labels.ts").read_text(encoding="utf-8")
    table = re.search(r"const KNOWN.*?= \{(.*?)\n\};", known, re.DOTALL).group(1)
    kinds = re.findall(r"(\w+): \[(.*?)\]", table, re.DOTALL)
    assert len(kinds) >= 8
    for language in ("es", "en"):
        texts = json.loads((CATALOG / language / "panel.json").read_text(encoding="utf-8"))
        for kind, values in kinds:
            for value in re.findall(r'"([\w-]+)"', values):
                assert f"panel.label.{kind}.{value}" in texts


def _markup_texts(text: str) -> list[str]:
    """The texts an `.astro` file writes itself between its tags, instead of by a catalogue key."""
    allowed = {"local-delegate", "local·delegate", "–", "tok", "0 %", "100 %", "ES", "EN", "/", "%"}
    body = text.split("---", 2)[2] if text.startswith("---") else text
    body = re.sub(
        r"<script\b.*?</script\b[^>]*>|\{/\*.*?\*/\}|<!--.*?-->",
        "",
        body,
        flags=re.DOTALL | re.IGNORECASE,
    )
    # What is inside braces is code; from the inside out, because they nest.
    while (bare := re.sub(r"\{[^{}]*\}", "", body)) != body:
        body = bare
    pieces = (html.unescape(piece).strip() for piece in re.findall(r">([^<>]+)<", body))
    return [said for said in pieces if said and said not in allowed]


def test_the_markup_has_no_text_of_its_own():
    """REQ-045 for `.astro`: a text for people comes from the catalogue, by its key."""
    for file in _sources(".astro"):
        assert _markup_texts(file.read_text(encoding="utf-8")) == [], file.name


def test_the_guard_over_the_markup_sees_a_text_between_tags():
    frame = '---\nconst a = "<p>code</p>";\n---\n<section>{a}<!-- <b>note</b> -->%s</section>\n'
    assert _markup_texts(frame % "<p>Hello there</p>") == ["Hello there"]
    assert _markup_texts(frame % '<p data-t="section.now"></p><span class="unit">tok</span>') == []


#: What a person reads that is the same in every language: units, names and acronyms.
UNIT_WORDS = frozenset(
    {"s", "min", "h", "d", "M", "mil M", "B", "KiB", "MiB", "GiB", "UTC", "RAM", "VRAM",
     "RAM / VRAM", "PID", "p50", "p95", "v"}
)  # fmt: skip
#: Names of DOM nodes the program compares against; never painted.
NODE_NAMES = frozenset({"P", "B", "I", "CODE", "SPAN", "DIV", "BR", "ApiError"})
READ_ATTRIBUTES = ("title", "aria-label", "alt", "placeholder")
#: Where a string is read by a person: these properties, keys and calls.
_SINK_PROPERTIES = frozenset(
    {"textContent", "innerText", "title", "alt", "placeholder", "ariaLabel"}
)
_SINK_KEYS = frozenset({"title", "text", "alt", "placeholder", "aria-label"})
_SINK_CALLS = frozenset({"setText", "setTitle", "h"})
#: Strings with spaces or capitals that a program reads: selectors, classes, errors of a developer.
_MACHINE_KEYS = frozenset({"class", "className", "rel", "family", "d"})
_MACHINE_CALLS = frozenset(
    {
        "querySelector",
        "querySelectorAll",
        "matchMedia",
        "closest",
        "Error",
        "ApiError",
        "super",
        "add",
    }
)


def _tokenizer():
    """The JavaScript tokenizer of the name detector: it knows comments, regex and templates."""
    name = "detect_spanish_names"
    if name not in sys.modules:
        spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        spec.loader.exec_module(module)
    return sys.modules[name].tokenize_js


def _place(tokens: list, index: int) -> str:
    """Where the string at `index` goes: "sink", "machine" or "" (the code does not say)."""
    if index and tokens[index - 1].value in ("==", "===", "!=", "!=="):
        return "machine"  # a value compared with
    depth = 0
    for at in range(index - 1, -1, -1):
        kind, value = tokens[at].kind, tokens[at].value
        before = tokens[at - 1].value if at else ""
        if kind != "punct":
            continue
        if value in (")", "]", "}"):
            depth += 1
        elif value in ("(", "[", "{"):
            if depth:
                depth -= 1
            elif value == "(" and before in _MACHINE_CALLS:
                return "machine"
            elif value == "(" and before in _SINK_CALLS:
                # The first argument of `h` is the tag.
                return "" if before == "h" and at == index - 1 else "sink"
            elif value == "(" and tokens[at - 1].kind == "name":
                return ""  # the argument of another call: a name of something, not a text
        elif not depth and value == "," and tokens[at - 1].value in READ_ATTRIBUTES:
            if at >= 3 and tokens[at - 3].value == "setAttribute":
                return "sink"
        elif not depth and value == ";":
            return ""
        elif not depth and value == ":":
            if before in _MACHINE_KEYS:
                return "machine"
            if before in _SINK_KEYS:
                return "sink"
            if at >= 2 and tokens[at - 2].value in ("{", ","):
                return ""  # the value of another key of an object
        elif not depth and value in ("=", "+="):
            if before in _MACHINE_KEYS:
                return "machine"
            if before in _SINK_PROPERTIES:
                return "sink"
    return ""


def _written_by_hand(source: str) -> list[str]:
    """The strings of a module that a person would read and that did not come from the catalogue."""
    tokens = _tokenizer()(source)
    found = []
    for index, token in enumerate(tokens):
        if token.kind not in ("string", "template"):
            continue
        said = token.value.strip()
        if not re.search(r"[^\W\d_]", said) or said in UNIT_WORDS | NODE_NAMES:
            continue
        place = _place(tokens, index)
        if place == "machine" or re.fullmatch(r"[Mm][-\d .,A-Za-z]*\d[Zz]?", said):
            continue  # the last one is the path of an icon
        # Words: several of them, one next to a value, a capital or a letter English does not have.
        words = token.value != said or " " in said or said[0].isupper() or not said.isascii()
        # In a sink any word is read; a key of the catalogue or a class is not a word.
        if words or (place == "sink" and re.fullmatch(r"[^\W\d_]+[.!?…:]?", said)):
            found.append(said)
    return found


def test_the_modules_write_no_text_of_their_own():
    """REQ-045 for `.ts`, where nearly everything is painted: the words come from the catalogue."""
    found = {
        file.relative_to(SOURCE).as_posix(): said
        for file in _sources(".ts")
        if (said := _written_by_hand(file.read_text(encoding="utf-8")))
    }
    assert found == {}


@pytest.mark.parametrize(
    "line",
    [
        "element.textContent = 'cargando';",
        "element.title = `Open the panel`;",
        "element.title = busy ? 'ocupado' : '';",
        "element.setAttribute('aria-label', 'cerrar');",
        "setText(element, 'sin datos');",
        "setText(element, `${count} llamadas`);",
        "h('span', { class: 'chip' }, 'nuevo');",
        "h('span', { title: 'todavía' });",
        "const chip = { text: `waited ${seconds} s` };",
        "const head = 'Latencia';",
        "return `Nothing to show for ${range}`;",
    ],
)
def test_a_literal_text_in_a_module_is_caught(line):
    assert _written_by_hand(line), line


@pytest.mark.parametrize(
    "line",
    [
        "element.textContent = T('kpi.latency.label');",
        "element.title = row.title; if (element.title === 'x') return;",
        "setText(element, `${int(n)} ${T('unit.chars_short')}`);",
        "h('span', { class: 'chip model-status', title: row.status }, said);",
        "element.querySelector('tbody button');",
        "const size = `${value} GiB`; // Una frase en un comentario",
        "throw new Error(`missing element: #${id}`);",
        "element.dataset.tone = 'bad';",
        "setText(element, row.project === 'none' ? '' : row.name);",
        "h('th', { scope: 'col', role: 'columnheader' }, icon('cross'));",
    ],
)
def test_machine_text_and_keys_in_a_module_are_not_caught(line):
    assert _written_by_hand(line) == [], line


def test_a_real_module_with_one_word_left_untranslated_is_caught():
    source = (SOURCE / "sections" / "now.ts").read_text(encoding="utf-8")
    said = 'T(state.inflight ? "backend.idle" : "state.loading")'
    mutated = source.replace(said, '"ocioso"')
    assert mutated != source
    assert _written_by_hand(mutated) == ["ocioso"]


def _attributes_by_hand(source: str, keys: set[str]) -> list[str]:
    """Literal `title`, `aria-label`, `alt` and `placeholder` of a `.astro` file. A component takes
    the key of a text; an element of the page takes no literal at all."""
    body = source.split("---", 2)[2] if source.startswith("---") else source
    body = re.sub(r"\{/\*.*?\*/\}|<!--.*?-->", "", body, flags=re.DOTALL)
    literal = re.compile(
        rf"""(?<![\w-])(?:{"|".join(READ_ATTRIBUTES)})\s*=\s*\{{?\s*(?:"([^"]*)"|'([^']*)'|`([^`]*)`)"""
    )
    found = []
    for match in literal.finditer(body):
        said = next(group for group in match.groups() if group is not None).strip()
        opened = re.findall(r"<([A-Za-z][\w.-]*)", body[: match.start()])
        component = bool(opened) and opened[-1][0].isupper()
        if not re.search(r"[^\W\d_]", said) or said in UNIT_WORDS | {"local-delegate"}:
            continue
        if not (component and said in keys):
            found.append(said)
    return found


def _panel_keys() -> set[str]:
    texts = json.loads((CATALOG / "es" / "panel.json").read_text(encoding="utf-8"))
    return {key.removeprefix("panel.") for key in texts}


def test_the_attributes_a_person_reads_come_from_the_catalogue():
    found = {
        file.name: said
        for file in _sources(".astro")
        if (said := _attributes_by_hand(file.read_text(encoding="utf-8"), _panel_keys()))
    }
    assert found == {}


@pytest.mark.parametrize(
    "markup",
    [
        '<button title="Cerrar el panel"></button>',
        "<button aria-label='Close'></button>",
        '<img alt={"una captura"} />',
        "<input placeholder={`Search here`} />",
        '<button title="activity.title"></button>',
        '<Block title="Latencia del modelo" />',
    ],
)
def test_a_literal_attribute_is_caught(markup):
    assert _attributes_by_hand(markup, {"activity.title"}), markup


def test_keys_and_values_from_code_are_not_literal_attributes():
    markup = '<Block title="activity.title" /><b data-t-title="help.title" title={name} aria-hidden="true"></b>'
    assert _attributes_by_hand(markup, {"activity.title"}) == []


#: What the markup may paint as it is: the brand and the two language codes.
_MARKUP_WORDS = frozenset({"local-delegate", "local·delegate", "tok", "ES", "EN"})
_TAG_START = re.compile(r"<(?=[A-Za-z/>])")


class _Braces:
    """The literals between braces of a `.astro` template that a person ends up reading: those of
    the content, and those of a read attribute. Other attributes are names for the program."""

    def __init__(self, body: str, keys: set[str]) -> None:
        self.body, self.keys, self.found = body, keys, []
        self._markup(0)

    def _markup(self, at: int) -> int:
        """Children of an element (or the whole template); returns after the closing tag."""
        while at < len(self.body):
            if self.body[at] == "{":
                at = self._expression(at + 1, painted=True)
            elif self.body.startswith("</", at):
                return self.body.index(">", at) + 1
            elif _TAG_START.match(self.body, at):
                at = self._element(at)
            else:
                at += 1
        return at

    def _element(self, at: int) -> int:
        name = re.compile(r"<([\w.:-]*)").match(self.body, at)[1]
        at += 1 + len(name)
        attribute = ""
        while at < len(self.body) and self.body[at] != ">":
            if word := re.compile(r"[^\s=/>{}\"']+").match(self.body, at):
                attribute, at = word[0], word.end()
            elif self.body[at] in "\"'":
                at = self.body.index(self.body[at], at + 1) + 1
            elif self.body[at] == "{":
                read = attribute in (*READ_ATTRIBUTES, "set:text")
                component = name[:1].isupper()
                at = self._expression(at + 1, painted=read, takes_keys=component)
            else:
                at += 1
        void = name in ("br", "img", "input", "meta", "link", "hr", "source", "wbr")
        if self.body[at - 1] == "/" or void:
            return at + 1
        return self._markup(at + 1)

    def _quoted(self, at: int) -> int:
        """The end of the string or template that opens at `at`."""
        quote, at = self.body[at], at + 1
        while self.body[at] != quote:
            if self.body[at] == "\\":
                at += 2
            elif quote == "`" and self.body.startswith("${", at):
                depth, at = 1, at + 2
                while depth:
                    if self.body[at] in "\"'`":
                        at = self._quoted(at)
                        continue
                    depth += {"{": 1, "}": -1}.get(self.body[at], 0)
                    at += 1
            else:
                at += 1
        return at + 1

    def _expression(self, at: int, *, painted: bool, takes_keys: bool = False) -> int:
        """The code after a `{`, with the elements in it read as markup; returns after its `}`."""
        code, depth = [], 0
        while at < len(self.body):
            char = self.body[at]
            before = "".join(code).rstrip()[-1:]
            if self.body.startswith("/*", at):
                at = self.body.index("*/", at) + 2
            elif self.body.startswith("//", at):
                at = self.body.index("\n", at)
            elif char in "\"'`":
                end = self._quoted(at)
                code.append(self.body[at:end])
                at = end
            elif _TAG_START.match(self.body, at) and before in ("", "(", "?", ":", "&", "|", ">"):
                at = self._element(at)
                code.append(" 0 ")
            elif char == "}" and not depth:
                break
            else:
                depth += {"{": 1, "}": -1}.get(char, 0)
                code.append(char)
                at += 1
        if painted:
            self._read("".join(code), takes_keys)
        return at + 1

    def _read(self, code: str, takes_keys: bool) -> None:
        tokens = _tokenizer()(code)
        calls: list[bool] = []  # one per open parenthesis or bracket: an argument or an index
        compared = ("==", "===", "!=", "!==")
        for index, token in enumerate(tokens):
            previous = tokens[index - 1] if index else None
            if token.kind == "punct" and token.value in ("(", "["):
                calls.append(previous is not None and previous.kind == "name")
            elif token.kind == "punct" and token.value in (")", "]") and calls:
                calls.pop()
            if token.kind not in ("string", "template") or any(calls):
                continue
            around = [t.value for t in tokens[max(index - 1, 0) : index + 2]]
            said = token.value.strip()
            if not re.search(r"[^\W\d_]", said) or set(around) & set(compared):
                continue
            if said not in UNIT_WORDS | _MARKUP_WORDS and not (takes_keys and said in self.keys):
                self.found.append(said)


def _braces_by_hand(source: str, keys: set[str]) -> list[str]:
    body = source.split("---", 2)[2] if source.startswith("---") else source
    body = re.sub(
        r"<(script|style)\b.*?</\1\b[^>]*>|<!--.*?-->|<!doctype[^>]*>",
        "",
        body,
        flags=re.DOTALL | re.IGNORECASE,
    )
    return _Braces(body, keys).found


def test_the_braces_of_the_markup_hold_no_text_of_their_own():
    found = {
        file.name: said
        for file in _sources(".astro")
        if (said := _braces_by_hand(file.read_text(encoding="utf-8"), _panel_keys()))
    }
    assert found == {}


def test_every_component_is_read_to_its_end():
    """A literal added after the last element of a real file is seen: nothing stops the walk."""
    for file in _sources(".astro"):
        source = file.read_text(encoding="utf-8") + '\n<p>{"ocioso"}</p>\n'
        assert _braces_by_hand(source, _panel_keys()) == ["ocioso"], file.name


@pytest.mark.parametrize(
    "markup",
    [
        '<p>{"texto"}</p>',
        "<p>{'Nothing here'}</p>",
        "<p>{`Van ${count} llamadas`}</p>",
        '<p>{busy ? "ocupado" : ""}</p>',
        "<p>{busy && <b>{'ahora'}</b>}</p>",
        '<ul>{rows.map((row) => <li title={"Abrir"}>{row}</li>)}</ul>',
        '<button title={open ? "Cerrar" : "Abrir"}></button>',
        '<p>{"activity.title"}</p>',
    ],
)
def test_a_literal_between_braces_is_caught(markup):
    assert _braces_by_hand(markup, {"activity.title"}), markup


@pytest.mark.parametrize(
    "markup",
    [
        '<Block title={"activity.title"} />',
        '<p class={"chip soft"} class:list={["block", extra]} id={`${id}-title`}></p>',
        '<svg>{name === "info" && <circle r="9" />}</svg>',
        '<p data-t={`range.${value.replace("-", "_")}`}>{T("panel.title")}</p>',
        '<p>{unit && <span class="unit">tok</span>}{/* "a comment" */}{count}</p>',
    ],
)
def test_keys_and_names_between_braces_are_not_caught(markup):
    assert _braces_by_hand(markup, {"activity.title"}) == [], markup


# --- The built page ------------------------------------------------------------------------------


def test_the_page_has_one_place_for_the_boot_data():
    page = _page()
    assert page.count(metrics.PANEL_BOOT_MARKER) == 1
    assert '<script type="application/json" id="ld-boot">__LD_BOOT__</script>' in page


def test_the_page_asks_nobody_else():
    """REQ-005: neither a font, nor a script, nor an image from another origin."""
    for text in (_page(), _built(".css")):
        links = re.findall(r"""(?:src|href|action)=["']?([^"'\s>]+)|url\(["']?([^"')]+)""", text)
        assert links
        for one, other in links:
            assert re.match(r"[/#](?!/)", one or other), one or other
    # In the program the only absolute address is the one of the SVG namespace, if any.
    absolute = set(re.findall(r"""["'`](https?://[^"'`]*)""", _built(".js")))
    assert absolute <= {"http://www.w3.org/2000/svg", "http://", "https://"}, absolute


def test_the_page_obeys_its_content_policy():
    page, styles = _page(), _built(".css")
    assert not re.search(r"<style|\sstyle=|\son\w+=", page)
    assert "data:" not in page and "data:" not in styles
    # One inline script that runs: the theme, before the first paint. The daemon signs it.
    assert len(metrics.inline_scripts(page, executable_only=True)) == 1


def test_nothing_moves_by_itself_and_whoever_asks_gets_stillness():
    styles = _built(".css")
    # One exception, asked for by the owner: the piece of a document in work beats while it lasts.
    assert re.findall(r"([^{}]+)\{[^{}]*infinite", styles) == [".sheets .active"]
    assert "prefers-reduced-motion:reduce" in styles.replace(" ", "")


def test_whoever_has_no_javascript_reads_why():
    """The text is baked at build time: an empty paragraph went out once without a word."""
    page = html.unescape(_page())
    for language in ("es", "en"):
        texts = json.loads((CATALOG / language / "panel.json").read_text(encoding="utf-8"))
        assert f'<p lang="{language}">{texts["panel.noscript.message"]}</p>' in page


def test_the_built_panel_stays_light():
    weight = sum(f.stat().st_size for f in BUILT.rglob("*") if f.is_file() and f.suffix != ".woff2")
    assert weight <= MAX_BUILT_BYTES, f"{weight} bytes"


def test_the_daemon_serves_the_built_page_and_all_it_links():
    client = TestClient(metrics.app, client=("127.0.0.1", 50000))
    response = client.get("/")
    assert response.status_code == 200
    assert 'id="ld-boot"' in response.text
    assert "style-src 'self'" in response.headers["content-security-policy"]
    linked = set(re.findall(r"""(?:src|href)="(/[^"#]+)\"""", response.text))
    linked |= {
        f"/panel/{f.relative_to(BUILT / 'panel').as_posix()}"
        for f in (BUILT / "panel").rglob("*")
        if f.is_file()
    }
    assert {"/favicon.svg", "/vendor/chart.umd.min.js"} < linked
    for address in sorted(linked):
        assert client.get(address).status_code == 200, address
    stats = client.get("/api/stats", params={"tz_offset_min": -180})
    assert stats.status_code == 200
    assert set(stats.json()["series"]) == {
        "by_day", "by_tool", "by_model", "by_source", "latency_avg_ms"
    }  # fmt: skip
