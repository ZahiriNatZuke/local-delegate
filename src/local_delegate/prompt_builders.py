"""The system prompts whose text is part of the affinity footprint (`matrix`), and what they are made
of. A leaf module, without the MCP SDK: `doctor` rebuilds them to tell whether a measured cell still
has its base. `server` uses these same functions, so the two cannot differ.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from . import i18n, matrix

# Códigos de idioma que se traducen a un nombre legible en la orden de `local_commit_msg`. Un mapa
# corto a propósito: lo que no esté aquí se usa tal cual lo escribió quien configuró la variable
# (`LOCAL_DELEGATE_COMMIT_LANGUAGE=catalán` ya funciona sin tocar nada).
_LANGUAGE_NAMES: dict[str, str] = {
    "es": "español",
    "en": "inglés",
    "fr": "francés",
    "pt": "portugués",
    "de": "alemán",
    "it": "italiano",
}


def _language_name(code: str) -> str:
    """Un código de idioma con su nombre legible para el prompt; lo que no se conoce, tal cual.

    `es-CU` y `es_ES` se reconocen por su primera parte.
    """
    first_part = code.lower().replace("_", "-").split("-")[0]
    return _LANGUAGE_NAMES.get(first_part, code)


def _guard(output_format: str, max_words: int | None = None) -> str:
    limit = f" Máximo {max_words} palabras." if max_words else ""
    return (
        "Responde directo desde el input. NO uses herramientas, NO busques en internet. "
        f"Output EXACTO: {output_format}.{limit} Nada fuera del formato."
    )


def _written_language_head(name: str) -> str:
    """What both hardened orders share: every sentence is written in `name`, not copied."""
    return (
        f" Escribe toda la respuesta en {name}, aunque el contenido esté en otro idioma: redacta "
        f"en {name} cada frase, también la descripción de cada error o regla, con frases "
        "completas y sin copiar frases del contenido."
    )


def _lint_count_clause() -> str:
    """The count rule of `local_lint_summary` (B2d-3), in the single call and in the reduce.

    The format asked for "the count per error type/rule" with no condition, and when the log had
    no figures the model made them up: in the live measurement of B2d-2 `fidelity_total` went from
    9 to 12 over the 10 logs of set 3, with per-item counts in parentheses ("Claude Code Client
    (3)") that the log does not carry. A count now comes only from the log: the one it writes (a
    total line or a written count) or the one obtained by counting lines it repeats; otherwise no
    number at all.

    Step 1b (2026-10-17): a total line of the log ("Found 10 errors.", "57 passed") is copied as
    it is. In the live measurement of step 1 the answers of `ruff` lost theirs ("Found 10
    errors.", "Found 7 errors."; `evidence/B2d-3/live.md`). The examples carry no figures, so
    that the model has none to copy from the prompt; with no total line, no total.

    B2d-4 (second round, 2026-10-17): no sentence of its own for the compacted block. The marker
    of `compact_repeated_lines` writes both figures ("y N más", "M en total"), so it is a count the
    content writes, which this rule already covers. With a sentence of its own, in the first round
    the model of A12 counted the lines it saw instead of copying N (`evidence/B2d-4/live.md`).
    """
    return (
        " La cantidad sale solo del contenido: la que el contenido escribe (una línea de total o "
        "un recuento) o la que cuentas tú con las líneas que el contenido repite. Si el contenido "
        "no la da y no se puede contar, no pongas ningún número: nada de recuentos entre "
        "paréntesis. Si el contenido trae una línea de total (la que dice cuántos errores, "
        "avisos o tests hay, como «Found … errors.» o «… passed»), cópiala tal cual, con sus "
        "cifras; si no la trae, no inventes ninguna."
    )


def _lint_language_clause() -> str:
    """The language order of `local_lint_summary`: the hardened one, plus its labels (B2d-fix).

    In the live probe X (`evidence/B2d-fix/live-probe-X.json`) the model wrote its sentences in
    English but copied 5-8 bold labels and check names of the Spanish `doctor` report as they were
    ("Cadenas de respaldo", "Coste y relleno", "Servicios"), which the plain hardened order allowed:
    it said nothing about labels, and it listed "the headings asked for verbatim", which a lint
    summary does not have and the model could take for its labels. So here the labels, section
    names and check names are named explicitly as text to write in the requested language, and
    the verbatim list is only paths, code, identifiers and rule or error codes. `local_summarize`
    keeps `_written_language_clause`: its `##` headings must stay verbatim.
    """
    name = _language_name(i18n.response_language().value)
    return _written_language_head(name) + (
        f" También van en {name} las etiquetas en negrita, los nombres de sección y los nombres "
        "de cada chequeo o prueba: tradúcelos aunque en el contenido aparezcan en otro idioma. "
        "Solo se quedan tal cual las rutas, el código, los identificadores y los códigos de regla "
        "o de error."
    )


def _lint_system(max_words: int) -> str:
    """El prompt de sistema de `local_lint_summary`. También entra en la huella (T15). Con la orden
    de idioma de REQ-028 depende del idioma de respuesta; B2-affinity lo midió en `es` y en `en`
    y la celda de afinidad de lint no llegó al criterio (ni con el 26B ni con Qwen3.6: dejan de
    nombrar los códigos de regla), así que salió de `matrix.CELLS`. Volvió con la afinidad por
    idioma (2026-10-19): una celda por idioma, con el inventario también en la llamada mecánica
    (`_lint_single_user`). B2d-3: la cantidad, solo cuando se puede saber
    (`_lint_count_clause`)."""
    return (
        _guard(
            "un resumen de los problemas agrupados por archivo, con la cantidad por tipo de "
            "error/regla cuando se pueda saber y los más relevantes primero",
            max_words,
        )
        + _lint_count_clause()
        + _lint_language_clause()
    )


def _translate_system(target_lang: str) -> str:
    """El prompt de sistema de `local_translate`. También entra en la huella (T15)."""
    return _guard(f"la traducción fiel al {target_lang}, conservando el formato y sin comentarios")


def _affinity_prompt(tool: str) -> str | None:
    """El prompt de la huella de una tool, construido con el código VIGENTE (REQ-010).

    Los mismos parámetros que usó el corpus de la evaluación (`matrix.PROMPT_INPUTS`) pasan por
    las mismas funciones que usa la tool: si cambia `_guard` o el texto de la tool, cambia la
    huella y la celda queda «sin base». `None` si la tool no tiene celda posible.
    """
    builders: dict[str, Callable[[Any], str]] = {
        "local_translate": _translate_system,
        "local_lint_summary": _lint_system,
        "local_delegate": _guard,
    }
    inputs = matrix.PROMPT_INPUTS.get(tool)
    builder = builders.get(tool)
    if inputs is None or builder is None:
        return None
    return matrix.joined_prompt([builder(value) for value in inputs])
