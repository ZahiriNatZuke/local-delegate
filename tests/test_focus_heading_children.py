"""REQ-064 (puesta al dia): the body of a heading counts the text under its sub-headings.

The focus warning of `local_summarize` («el resumen no menciona ninguna palabra del enfoque…»)
fired on a summary that had `## local_extract` and the text only under `### Campos` and
`### Ejemplos`: the body of a heading was cut at the next heading of ANY level, so the parent looked
empty. The body now runs to the next heading of its own level or a higher one. A heading with no
text under it, or only under bare sub-headings, still does not count (#593 stays as it was).
"""

from __future__ import annotations

from test_summarize_focus_coverage import FOCUS_WARNING, _summarize, _warning, _write
from test_summarize_focus_heading import CATALOGUE, _missing

CHILDREN_ONLY = (
    "## `local_extract`\n\n"
    "### Campos\n\nDevuelve un objeto JSON con exactamente las claves pedidas.\n\n"
    "### Ejemplos\n\nLee el fichero del lado del servidor con `path`.\n\n"
    "## Cierre\n\nNo quedan procesos en el servidor.\n"
)


def test_text_only_under_the_children_counts_for_the_parent():
    assert _missing(CHILDREN_ONLY, CATALOGUE, "local_extract") == []


def test_bare_children_do_not_give_the_parent_a_body():
    summary = (
        "## `local_extract`\n\n### Campos\n\n### Ejemplos\n\n(sin datos)\n\n"
        "## Cierre\n\nNo quedan procesos en el servidor.\n"
    )
    assert _missing(summary, CATALOGUE, "local_extract") == ["local_extract"]


def test_a_heading_with_nothing_under_it_nor_in_its_children_still_warns():
    summary = "## `local_extract`\n\n## Cierre\n\nNo quedan procesos en el servidor.\n"
    assert _missing(summary, CATALOGUE, "local_extract") == ["local_extract"]


def test_the_body_stops_at_a_heading_of_the_same_or_a_higher_level():
    # The text under the NEXT sibling is not the body of the first one.
    summary = (
        "## `local_extract`\n\n"
        "## Cierre\n\nNo quedan procesos en el servidor, todo quedó cerrado.\n"
    )
    assert _missing(summary, CATALOGUE, "local_extract") == ["local_extract"]
    higher = (
        "## Otra cosa\n\n### `local_extract`\n\n# Resto\n\nTexto largo del resto del documento.\n"
    )
    assert _missing(higher, CATALOGUE, "local_extract") == ["local_extract"]


def test_the_term_in_a_child_heading_with_its_own_text_counts():
    summary = "## Herramientas\n\n### `local_extract`\n\nExtrae campos de un fichero como JSON.\n"
    assert _missing(summary, CATALOGUE, "local_extract") == []


def test_a_level_one_title_over_children_never_counts():
    summary = (
        "# Revisión de `local_extract`\n\n## Campos\n\nDevuelve un objeto JSON con las claves.\n"
    )
    assert _missing(summary, CATALOGUE, "local_extract") == ["local_extract"]


def test_through_the_tool_the_children_do_not_warn(monkeypatch, tmp_path):
    for structured in (False, True):
        output, _seen = _summarize(
            monkeypatch,
            tmp_path,
            CHILDREN_ONLY,
            structured=structured,
            path=_write(tmp_path, CATALOGUE),
            focus="local_extract",
        )
        assert FOCUS_WARNING not in output, structured


def test_through_the_tool_bare_children_still_warn(monkeypatch, tmp_path):
    answer = (
        "## `local_extract`\n\n### Campos\n\n### Ejemplos\n\n"
        "## Cierre\n\nNo quedan procesos en el servidor.\n"
    )
    for structured in (False, True):
        output, _seen = _summarize(
            monkeypatch,
            tmp_path,
            answer,
            structured=structured,
            path=_write(tmp_path, CATALOGUE),
            focus="local_extract",
        )
        assert _warning("local_extract") in output, structured
