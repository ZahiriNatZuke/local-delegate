"""Check that the README and the wiki exist in Spanish and English (REQ-039).

Convention (the one that needs the fewest renames):

* ``README.md`` is English and ``README.es.md`` is Spanish (decided 2026-11-29).
* In ``docs/wiki/`` the pages are already Spanish as ``Page.md``; the English twin is
  ``Page.en.md``. A ``Page.en.md`` without its ``Page.md`` is also a failure.

For each pair the check verifies that both files exist, that each has the language selector
near the top (a link to its twin) and that both have the same number of ``##`` headings
(headings inside code fences do not count). Exit 1 with the list of failures; with
``--warn-only`` it prints them and exits 0 (informational mode used by CI until the
bilingual README and wiki exist).
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SELECTOR_LINES = 12
_FENCE = re.compile(r"^\s*(```|~~~)")


def pairs(root: Path = ROOT) -> list[tuple[Path, Path]]:
    """Return ``(base, twin)`` for every page: Spanish/English pairs (README: English/Spanish)."""
    found = [(root / "README.md", root / "README.es.md")]
    wiki = root / "docs" / "wiki"
    names: set[str] = set()
    if wiki.is_dir():
        for path in wiki.glob("*.md"):
            names.add(
                path.name[: -len(".en.md")] + ".md" if path.name.endswith(".en.md") else path.name
            )
    for name in sorted(names):
        found.append((wiki / name, wiki / f"{name.removesuffix('.md')}.en.md"))
    return found


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def h2_count(text: str) -> int:
    count = 0
    in_fence = False
    for line in text.splitlines():
        if _FENCE.match(line):
            in_fence = not in_fence
        elif not in_fence and re.match(r"##(?!#)\s", line):
            count += 1
    return count


def has_selector(text: str, twin: Path) -> bool:
    head = "\n".join(text.splitlines()[:SELECTOR_LINES])
    return re.search(r"\]\([^)]*" + re.escape(twin.name) + r"[^)#]*(#[^)]*)?\)", head) is not None


def check(root: Path = ROOT) -> list[str]:
    failures: list[str] = []
    for base, twin in pairs(root):
        rel = lambda p: p.relative_to(root).as_posix()
        missing = [p for p in (base, twin) if not p.is_file()]
        for p in missing:
            failures.append(f"{rel(p)}: falta (su par es {rel(twin if p == base else base)})")
        if missing:
            continue
        for mine, other in ((base, twin), (twin, base)):
            if not has_selector(_read(mine), other):
                failures.append(
                    f"{rel(mine)}: sin selector de idioma hacia {other.name} en las primeras líneas"
                )
        a, b = h2_count(_read(base)), h2_count(_read(twin))
        if a != b:
            failures.append(
                f"{rel(base)} / {rel(twin)}: distinto número de encabezados `##` ({a} frente a {b})"
            )
    return failures


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--warn-only", action="store_true", help="informar sin fallar")
    parser.add_argument("--root", type=Path, default=ROOT, help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    failures = check(args.root)
    for line in failures:
        print(("AVISO " if args.warn_only else "FALLO ") + line)
    if not failures:
        print("Documentación bilingüe: OK")
        return 0
    return 0 if args.warn_only else 1


if __name__ == "__main__":
    sys.exit(main())
