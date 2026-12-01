"""T73, REQ-095, REQ-096: structural prefilter of a large JSON or block-style YAML document.

`local_extract` over a document larger than the role's window used to chunk it whole, so no piece
saw the whole structure and a field could stay null in every piece (#473). When the document is
JSON, or YAML in block style, the program indexes its keys by path and keeps only the subtrees
whose keys match the requested fields; only those go to the model.

How a field is tied to keys (decision «Prefiltro: cómo se emparejan campos y claves», option 1):

1. By program: the field's words and stems against each key's words and those of its ancestors.
   For each field, the keys that match the most words win (ties are all kept).
2. If a field has words but the program found no key, the model picks paths from the index of
   paths built here (`path_index`); the program checks every path it names (`resolve`).
3. If a field is still without a path, nothing is filtered: the caller chunks as before and says so.

Only the standard library; the YAML reader is a small line reader of block style by indentation,
with no regular expression that can backtrack. Flow-style YAML (`{...}`, `[...]`) is not indexed.
"""

from __future__ import annotations

import json
import unicodedata
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from typing import Any, cast

from local_delegate import extract_schema

FORMAT_JSON = "json"
FORMAT_YAML = "yaml"
#: `detect` answers this (not a document) for YAML in flow style: it follows the current path.
YAML_FLOW = "yaml_flow"

_YAML_SUFFIXES = (".yaml", ".yml")
#: A word shorter than this says nothing about a key (`a` does not, `id` does).
_MIN_WORD = 2
#: Two stems match when one starts with the other and the shorter has at least this length.
_MIN_PREFIX = 5
#: A key named exactly as the field outranks every partial match (a field has fewer words).
_EXACT_RANK = 1000
_STOPWORDS = frozenset(
    {
        # English
        "the", "and", "for", "with", "from", "into", "all", "any", "each", "that", "this",
        "are", "its", "of", "in", "on", "to", "by", "or", "an", "is", "as", "at", "it",
        # Spanish
        "de", "la", "el", "los", "las", "del", "con", "por", "para", "una", "uno", "que",
        "en", "y", "o", "al", "su", "sus", "lo", "se", "es",
    }
)  # fmt: skip
#: The wildcard of the index for a list element: `/items/*/price` names every `price` of `items`.
WILDCARD = "*"


@dataclass(frozen=True)
class Node:
    """A key of the document: its path, and for YAML the lines of its subtree (0-based, inclusive)."""

    path: tuple[str | int, ...]
    start: int = 0
    end: int = 0

    @property
    def key(self) -> str | None:
        last = self.path[-1] if self.path else None
        return last if isinstance(last, str) else None


@dataclass
class Document:
    """A parsed document: its format, its keys in document order and what renders a subtree."""

    format: str
    nodes: list[Node]
    root: Any = None
    lines: list[str] = field(default_factory=list)


def path_text(path: Sequence[str | int]) -> str:
    """`path` as text: `/`-joined, `~` and `/` escaped as in JSON Pointer (RFC 6901)."""
    parts = [str(p).replace("~", "~0").replace("/", "~1") for p in path]
    return "/" + "/".join(parts)


def _general(path: Sequence[str | int]) -> tuple[str, ...]:
    return tuple(WILDCARD if isinstance(p, int) else p for p in path)


# --- words and stems ---------------------------------------------------------------------------


def _split_words(text: str) -> list[str]:
    """Words of a name: split at non-alphanumerics, `_` and camelCase boundaries (linear)."""
    words: list[str] = []
    current: list[str] = []
    previous = ""
    for char in text:
        if not char.isalnum():
            if current:
                words.append("".join(current))
                current = []
            previous = ""
            continue
        if current and char.isupper() and (previous.islower() or previous.isdigit()):
            words.append("".join(current))
            current = []
        current.append(char)
        previous = char
    if current:
        words.append("".join(current))
    return words


def _fold(word: str) -> str:
    decomposed = unicodedata.normalize("NFKD", word.lower())
    return "".join(c for c in decomposed if not unicodedata.combining(c))


def _stem(word: str) -> str:
    if any(c.isdigit() for c in word):
        return word
    if len(word) > 4 and word.endswith("ies"):
        return word[:-3] + "y"
    if len(word) > 3 and word.endswith("s") and not word.endswith("ss"):
        return word[:-1]
    return word


def stems(name: str) -> frozenset[str]:
    """The significant stems of a name (field or key), folded to lowercase without accents."""
    out = set()
    for word in _split_words(name):
        folded = _fold(word)
        if len(folded) < _MIN_WORD or folded in _STOPWORDS:
            continue
        out.add(_stem(folded))
    return frozenset(out)


def _same(a: str, b: str) -> bool:
    if a == b:
        return True
    if any(c.isdigit() for c in a) or any(c.isdigit() for c in b):
        return False  # `rule7` never matches `rule70`
    short, long_ = (a, b) if len(a) <= len(b) else (b, a)
    return len(short) >= _MIN_PREFIX and long_.startswith(short)


def _hits(field_stems: Iterable[str], key_stems: Iterable[str]) -> set[str]:
    keys = list(key_stems)
    return {f for f in field_stems if any(_same(f, k) for k in keys)}


# --- detection and parsing ---------------------------------------------------------------------


def detect(content: str, path: str | None) -> Document | str | None:
    """The document behind `content`, `YAML_FLOW`, or None when it is neither JSON nor block YAML."""
    head = content.lstrip("﻿ \t\r\n")
    is_yaml_path = bool(path) and str(path).lower().endswith(_YAML_SUFFIXES)
    if head[:1] in ("{", "["):
        try:
            root = json.loads(head)
        except (ValueError, RecursionError):
            return YAML_FLOW if is_yaml_path else None
        if isinstance(root, dict | list):
            return Document(FORMAT_JSON, list(_json_nodes(root)), root=root)
        return None
    if not head:
        return None
    lines = content.lstrip("﻿").splitlines()
    if not is_yaml_path and not _looks_like_block_yaml(lines):
        return None
    nodes = _yaml_nodes(lines)
    if len([n for n in nodes if n.key is not None]) < 2:
        return None
    return Document(FORMAT_YAML, nodes, lines=lines)


def _json_nodes(root: Any) -> Iterable[Node]:
    """Every key of every object, in document order (iterative: no recursion limit)."""
    stack: list[tuple[tuple[str | int, ...], Any]] = [((), root)]
    while stack:
        path, value = stack.pop()
        children: list[tuple[tuple[str | int, ...], Any]] = []
        if isinstance(value, dict):
            for key, child in value.items():
                child_path = (*path, str(key))
                yield Node(child_path)
                children.append((child_path, child))
        elif isinstance(value, list):
            children = [((*path, i), child) for i, child in enumerate(value)]
        stack.extend(reversed(children))


def _is_content_line(line: str) -> bool:
    stripped = line.strip()
    return bool(stripped) and not stripped.startswith("#")


def _indent(line: str) -> int:
    return len(line) - len(line.lstrip(" "))


def _yaml_key(text: str) -> tuple[str, str] | None:
    """`(key, value)` of a `key: value` line of block YAML (without its indent), or None."""
    if not text or text[0] in "#{[|>%@`!&*,?":
        return None
    if text[0] in "\"'":
        quote = text[0]
        close = text.find(quote, 1)
        if close < 0 or text[close + 1 : close + 2] != ":":
            return None
        rest = text[close + 2 :]
        if rest and not rest[0].isspace():
            return None
        return text[1:close], rest.strip()
    colon = text.find(": ")
    if colon < 0:
        if not text.endswith(":"):
            return None
        colon = len(text) - 1
    key = text[:colon].strip()
    if not key or " #" in key:
        return None
    return key, text[colon + 1 :].strip()


def _looks_like_block_yaml(lines: list[str]) -> bool:
    """Without a `.yaml` path: every top-level line is a key, a list item or a document marker."""
    keys = 0
    for line in lines:
        if not _is_content_line(line) or _indent(line) > 0:
            continue
        text = line.rstrip()
        if text in ("---", "..."):
            continue
        if text == "-" or text.startswith("- "):
            continue
        if _yaml_key(text) is None:
            return False
        keys += 1
    return keys >= 2


def _yaml_nodes(lines: list[str]) -> list[Node]:
    """Keys and list items of block YAML, by indentation, with the lines of their subtree."""
    nodes: list[Node] = []
    #: (indent, path, start line, index into `nodes` or -1 when the entry is not recorded)
    stack: list[tuple[int, tuple[str | int, ...], int, int]] = []
    counters: dict[tuple[tuple[str | int, ...], int], int] = {}
    last = 0
    scalar_indent: int | None = None
    #: document number of each node: a `---` stream repeats the same paths in every document (T73)
    doc_of: list[int] = []
    document = 0
    seen_content = False

    def close(limit: int) -> None:
        while stack and stack[-1][0] >= limit:
            _, path, start, slot = stack.pop()
            if slot >= 0:
                nodes[slot] = Node(path, start, last)

    def push(indent: int, path: tuple[str | int, ...], number: int) -> None:
        nonlocal seen_content
        nodes.append(Node(path, number, number))
        doc_of.append(document)
        seen_content = True
        stack.append((indent, path, number, len(nodes) - 1))

    for number, line in enumerate(lines):
        if not line.strip():
            continue
        indent = _indent(line)
        if scalar_indent is not None:
            if indent > scalar_indent:
                last = number  # content of a `|` or `>` block scalar
                continue
            scalar_indent = None
        if not _is_content_line(line):
            continue
        text = line.strip()
        if text in ("---", "..."):
            close(0)
            last = number
            if seen_content:
                document += 1
                seen_content = False
                counters.clear()
            continue
        if text != "-" and not text.startswith("- ") and _yaml_key(text) is None:
            last = number  # continuation of a plain scalar of the open key
            continue
        close(indent)
        parent = stack[-1][1] if stack else ()
        while text == "-" or text.startswith("- "):
            item = counters.get((parent, indent), 0)
            counters[(parent, indent)] = item + 1
            parent = (*parent, item)
            push(indent, parent, number)
            rest = text[1:]
            stripped = rest.lstrip(" ")
            indent += 1 + (len(rest) - len(stripped))
            text = stripped
        pair = _yaml_key(text) if text else None
        if pair is not None:
            key, value = pair
            push(indent, (*parent, key), number)
            if value[:1] in ("|", ">"):
                scalar_indent = indent
        last = number
    close(-1)
    if document > 0:
        # Several documents repeat the same paths (`metadata/name` in each): the document number
        # leads every path so that none is deduplicated or overwritten when rendering.
        nodes = [Node((doc_of[i], *n.path), n.start, n.end) for i, n in enumerate(nodes)]
    return nodes


# --- matching, index, resolution and rendering -------------------------------------------------


def field_words(name: str) -> frozenset[str]:
    """The stems of a requested field; empty when it has no word that can name a key."""
    return stems(name)


def match_fields(fields: Sequence[str], doc: Document) -> dict[str, list[tuple[str | int, ...]]]:
    """By program: for each field, the paths of the keys that match the most of its words.

    A key counts only if its own name matches a word of the field; its ancestors add to the score.
    A key whose whole name is the field (folded, any length) always counts and beats the partial
    ones: `a` finds the key `a` and nothing else, never a letter inside other keys (#748).
    A field whose words match no key and that is no key is absent from the answer.
    """
    names = list(dict.fromkeys(fields))
    wanted = {name: field_words(name) for name in names}
    whole = {name: _fold(name.strip()) for name in names}
    whole = {name: text for name, text in whole.items() if text}
    best: dict[str, tuple[int, list[tuple[str | int, ...]]]] = {}
    stem_cache: dict[str, frozenset[str]] = {}

    def key_stems(key: str) -> frozenset[str]:
        found = stem_cache.get(key)
        if found is None:
            found = stem_cache[key] = stems(key)
        return found

    for node in doc.nodes:
        key = node.key
        if key is None:
            continue
        own = key_stems(key)
        folded_key = _fold(key)
        for name in names:
            words = wanted[name]
            exact = whole.get(name) == folded_key
            if not exact and not (own and _hits(words, own)):
                continue
            around: set[str] = set(own)
            for part in node.path[:-1]:
                if isinstance(part, str):
                    around |= key_stems(part)
            score = len(_hits(words, around)) + (_EXACT_RANK if exact else 0)
            current = best.get(name)
            if current is None or score > current[0]:
                best[name] = (score, [node.path])
            elif score == current[0]:
                current[1].append(node.path)
    return {name: paths for name, (_score, paths) in best.items()}


def minimal(paths: Iterable[tuple[str | int, ...]]) -> list[tuple[str | int, ...]]:
    """The paths without those inside another one, in document order of first appearance."""
    unique = list(dict.fromkeys(paths))
    chosen = set(unique)
    out = []
    for path in unique:
        if any(path[:i] in chosen for i in range(len(path))):
            continue
        out.append(path)
    return out


def path_index(doc: Document, budget_chars: int) -> list[str]:
    """The paths of the keys, list indices as `*`, shallow first, within `budget_chars`."""
    seen: dict[tuple[str, ...], None] = {}
    for node in doc.nodes:
        if node.key is not None:
            seen.setdefault(_general(node.path), None)
    ordered = sorted(seen, key=len)  # stable: document order within a depth
    out: list[str] = []
    used = 0
    for path in ordered:
        text = path_text(path)
        if used + len(text) + 1 > budget_chars:
            break
        out.append(text)
        used += len(text) + 1
    return out


def resolve(doc: Document, names: Iterable[Any]) -> list[tuple[str | int, ...]]:
    """The real paths that `names` (texts of `path_index`, maybe with `*`) designate."""
    by_text: dict[str, list[tuple[str | int, ...]]] = {}
    for node in doc.nodes:
        if node.key is not None:
            by_text.setdefault(path_text(_general(node.path)), []).append(node.path)
            by_text.setdefault(path_text(node.path), []).append(node.path)
    out: list[tuple[str | int, ...]] = []
    for name in names:
        if isinstance(name, str):
            out.extend(by_text.get(name.strip(), []))
    return list(dict.fromkeys(out))


def _json_value(root: Any, path: Sequence[str | int]) -> Any:
    value = root
    for part in path:
        value = value[cast(int, part)] if isinstance(value, list) else value[str(part)]
    return value


def exact_values(doc: Document, found: dict[str, list[tuple[str | int, ...]]]) -> dict[str, Any]:
    """#748: the fields whose key matched ONE subtree of a JSON, with that subtree as the source has it.

    An object or a list found whole by its key is data of the source, not something to ask the
    model for: the name-based kind of a field (a list for a plural name) would flatten it. Only a
    JSON subtree (YAML has no parsed value) found by a single path counts; with several equal
    candidates the program cannot know which one the field means. T37: only when the key is the
    WHOLE name of the field and the name does not ask for a figure or a yes/no: `number_of_comments`
    or `has_tags` only mention the list, the model (or the recount by program) answers them.
    """
    if doc.format != FORMAT_JSON:
        return {}
    exact: dict[str, Any] = {}
    for name, paths in found.items():
        if len(paths) != 1:
            continue
        last = paths[0][-1] if paths[0] else None
        if not isinstance(last, str) or _fold(last) != _fold(name.strip()):
            continue
        if extract_schema.field_kind(name, False) in {"count", "boolean"}:
            continue
        value = _json_value(doc.root, paths[0])
        if isinstance(value, (dict, list)):
            exact[name] = value
    return exact


def render(doc: Document, paths: Sequence[tuple[str | int, ...]]) -> str:
    """The text the model sees: each kept subtree under its path."""
    if doc.format == FORMAT_JSON:
        picked = {path_text(p): _json_value(doc.root, p) for p in paths}
        return json.dumps(picked, ensure_ascii=False, indent=1)
    spans = {node.path: (node.start, node.end) for node in doc.nodes}
    blocks = []
    for path in paths:
        start, end = spans[path]
        body = "\n".join(doc.lines[start : end + 1])
        blocks.append(f"# {path_text(path)}\n{body}")
    return "\n\n".join(blocks)
