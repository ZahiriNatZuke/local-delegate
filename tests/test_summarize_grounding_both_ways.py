"""REQ-003 (puesta al dia, #733, #739): the check of a summary goes both ways.

The check after the answer looked for what the focus asked and the summary lacked, never for what
the summary holds and neither the input nor the focus's own truth backs: a name the caller wrote in
the `focus` («Zephyrix») stated as a fact of a text that never mentions it (#733), proper names
the input does not hold, the model's complaint that it got no text (#739), empty chunks sent to the
model, loose fragments in place of a section. The inputs are synthetic, with the shape of the issues.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from local_delegate import grounding, i18n, sections

FIXTURE = Path(__file__).parent / "fixtures" / "fidelity" / "n733_focus_terms"
FOCUS = "instalación, latencia y comparaciones con Zephyrix/Quorrel/Vantaris"


def _check(summary: str, source: str, focus: str | None = None) -> grounding.Findings:
    return grounding.check(summary, source, language="es", focus=focus)


# --- #733: the focus names the summary states as facts --------------------------------------------


def test_the_issue_summary_that_states_the_focus_names_is_marked():
    source = (FIXTURE / "input.txt").read_text(encoding="utf-8")
    bad = (FIXTURE / "recorded_bad.txt").read_text(encoding="utf-8")
    found = _check(bad, source, FOCUS)
    assert found.focus_only == ["Zephyrix", "Quorrel", "Vantaris"]
    assert found  # and the notice has something to say


def test_the_recorded_good_answer_gives_no_finding():
    source = (FIXTURE / "input.txt").read_text(encoding="utf-8")
    good = (FIXTURE / "recorded_good.txt").read_text(encoding="utf-8")
    assert not _check(good, source, FOCUS)


def test_a_focus_name_the_input_does_hold_is_no_finding():
    source = "Comparamos Zephyrix con el servidor local y medimos la latencia de ambos."
    summary = "Compara Zephyrix con el servidor local."
    assert not _check(summary, source, "comparación con Zephyrix")


def test_the_negation_in_english_and_spanish_is_the_right_answer():
    source = "The video covers the install on Windows only."
    for sentence in (
        "The text does not mention vLLM.",
        "Not mentioned: vLLM.",
        "El texto no menciona vLLM.",
    ):
        assert not _check(sentence, source, "comparison with vLLM"), sentence


def test_a_focus_name_in_a_sentence_without_negation_is_a_finding():
    source = "The video covers the install on Windows only."
    found = _check("It compares the install with vLLM.", source, "comparison with vLLM")
    assert found.focus_only == ["vLLM"]


def test_the_words_of_the_focus_that_are_no_names_are_not_judged():
    # «instalación» and «latencia» are plain words of the focus: only names count as «only the focus».
    source = "El video presenta el servidor."
    assert not _check("Habla de la instalación y la latencia.", source, FOCUS)


# --- proper names and technical terms of the summary ------------------------------------------------


def test_a_proper_name_the_input_does_not_hold_is_marked():
    source = "El servidor se instala en Windows y usa llama.cpp para cargar el modelo."
    summary = "El servidor se instala en Windows y usa Ollama y vLLM, además de llama.cpp."
    assert _check(summary, source).names == ["Ollama", "vLLM"]


def test_dotted_and_hyphenated_terms():
    source = "Se lee config.json y el modelo gemma3-4b."
    summary = "Se lee settings.yaml y el modelo Qwen3-Coder, no config.json ni gemma3-4b."
    assert _check(summary, source).names == ["settings.yaml", "Qwen3-Coder"]


def test_what_the_input_holds_in_any_case_or_plural_is_not_marked():
    source = "los windows de trabajo; el fixture de prueba; github actions."
    summary = "Los Windows de trabajo usan Fixtures en GitHub Actions."
    assert not _check(summary, source).names


def test_a_capital_that_opens_a_sentence_a_line_or_a_cell_is_no_name():
    source = "texto sin nada en particular."
    summary = (
        "Resumen breve. Después sigue otra frase.\n\n- Primero algo\n1. Segundo algo\n\n"
        "| Columna | Valor |\n|---|---|\n| Alfa | Beta |\n\n**Nota:** Importante, sigue.\n"
    )
    assert not _check(summary, source).names


def test_acronyms_days_and_figures_are_not_names():
    source = "texto sin nada en particular."
    summary = "El lunes salió la versión 2.5 con SDD y NVIDIA, el 3.14 de marzo en Junio."
    assert not grounding.check(summary, source, language="es", figures=False).names


def test_title_case_in_labels_is_no_name_but_the_shape_still_counts():
    source = "texto sin nada en particular."
    labels = (
        "## Resumen de Problemas Graves\n\n**Línea Demasiado Larga** y más.\n\n"
        "* **E501** Falta coma final: 12 errores.\n* Problemas de Importación: 2 (Este miembro)\n"
    )
    assert not _check(labels, source).names
    # In a label a name that reads as one by its shape is still judged.
    shaped = "## Comparación con vLLM\n\n**Servidor llama.cpp:** listo.\n"
    assert _check(shaped, source).names == ["vLLM", "llama.cpp"]


def test_a_name_in_parentheses_is_still_a_name():
    assert _check("Usa un servidor (Ollama) en casa.", "nada").names == ["Ollama"]


def test_the_code_spans_are_left_out():
    assert not _check("Usa `Ollama.run` y `vLLM`.", "nada").names


def test_a_name_of_the_focus_is_not_counted_twice_as_a_name():
    source = "El video presenta el servidor."
    found = _check("Compara el producto con Zephyrix.", source, "comparar con Zephyrix")
    assert found.names == []
    assert found.focus_only == ["Zephyrix"]


def test_the_detector_is_linear_on_hostile_text():
    text = "A" + "a-" * 20000 + "." + "B." * 20000
    assert isinstance(_check(text, text[::-1]), grounding.Findings)


# --- #739: empty chunks, «no text» template, degraded sections --------------------------------------


@pytest.mark.parametrize(
    "reply",
    [
        "No se ha proporcionado ningún fragmento para resumir.",
        "No se ha proporcionado ningún texto.",
        "No hay texto para resumir en este fragmento.",
        "El fragmento está vacío.",
        "No text was provided to summarize.",
        "There is no text in this fragment.",
    ],
)
def test_the_no_text_template_is_taken_out_and_counted(reply):
    kept, dropped = sections.strip_no_text_replies(
        f"## A\n\nResumen real de la sección A.\n\n{reply}"
    )
    assert dropped == 1
    assert kept == "## A\n\nResumen real de la sección A."


def test_a_long_summary_that_quotes_the_phrase_stays():
    quoted = (
        "El resumen explica por qué el modelo respondía «no se ha proporcionado ningún fragmento» "
        "cuando le llegaba un trozo vacío."
    )
    assert sections.strip_no_text_replies(quoted) == (quoted, 0)


def test_a_whole_partial_made_of_the_template_is_empty():
    assert sections.strip_no_text_replies("No se ha proporcionado ningún fragmento.") == ("", 1)


def _plan(text: str):
    structure = sections.detect(text)
    assert structure is not None
    return sections.sections_for_summary(text, structure)


def test_a_chunk_of_only_blanks_is_not_sent():
    text = "# Doc\n\n## A\n\nTexto de A, largo.\n\n## B\n\nTexto de B.\n   \n   \n"
    plan = _plan(text)

    def split(piece: str, _budget: int) -> list[str]:
        """The generic split leaves the blanks at the end of the section as a part of its own."""
        body = piece.rstrip()
        return [body, piece[len(body) :]] if piece[len(body) :] else [piece]

    chunks = sections.chunks_by_sections(text, plan, 20, split)
    assert chunks
    assert all(c.text.strip() for c in chunks)
    # The positions of the others are untouched: every chunk is still its own slice of the text.
    assert all(text[c.start : c.start + len(c.text)] == c.text for c in chunks)


def test_a_degraded_section_is_named():
    summary = (
        "## Instalación\n\n**Windows** y. **Puerto** y.\n\n"
        "## Latencia\n\nLa primera respuesta tarda unos dos segundos en un equipo común.\n\n"
        "## Lista\n\n- Uno\n- Dos\n"
    )
    assert sections.degraded_sections(summary) == ["Instalación"]


# --- the two ways through the tool -------------------------------------------------------------------


def test_the_focus_clause_asks_to_say_when_the_text_does_not_treat_it():
    from local_delegate import server

    clause = server._focus_clause("latencia")
    assert "el texto no menciona" in clause


def test_through_the_chunked_tool_the_no_text_template_never_reaches_the_result(
    monkeypatch, tmp_path
):
    import test_summarize_retry_missing_sections as retry

    complaint = "No se ha proporcionado ningún fragmento para resumir."

    def _respond(payload, n):
        listed = retry._listed(payload["messages"][1]["content"])
        body = "\n\n".join(f"## {t}\nResumen de {t}." for t in listed) or "Continuación."
        # Every other call adds the model's complaint at the end of its partial.
        return 200, body + (f"\n\n{complaint}" if n % 2 else ""), "stop"

    output, _seen = retry._summarize(monkeypatch, tmp_path, _respond)
    assert complaint not in output
    assert i18n.t("mcp.warning.no_text_replies", count=1).split("{")[0][:20] in output


def test_a_model_line_in_parentheses_that_starts_like_a_receipt_is_still_judged():
    """T86, H8: only the exact receipt shape is the program's; the model's «(read …)» is not."""
    source = "El texto habla de la instalación y nada más."
    own = "(read the docs of Zorblax for details)"
    assert "Zorblax" in _check(f"{own}\nLa instalación va bien.", source).names
    receipt = "(read server-side: 280 chars ≈ 140 Claude tokens that did not enter your context)"
    assert not _check(f"La instalación va bien.\n\n{receipt}", source).names


# --- #739: a section whose summary keeps no datum of its source --------------------------------------

_CHANGELOG = (
    "## 0.55.0\n\nAñade `--max-words` al resumen y sube el límite a 4096 en `config.py`.\n\n"
    "## 0.54.0\n\nCorrige el aviso del hook en Windows.\n\n"
    "## 0.53.0\n\nSe renombra la variable LOCAL_DELEGATE_LOG y el campo job_id.\n"
)


def test_a_section_that_keeps_no_datum_of_its_source_is_named():
    summary = (
        "## 0.55.0\n\nCambios realizados.\n\n"
        "## 0.54.0\n\nCorrige el aviso del hook.\n\n"
        "## 0.53.0\n\nSe renombra LOCAL_DELEGATE_LOG.\n"
    )
    found = sections.sections_without_data(summary, _CHANGELOG, _plan(_CHANGELOG))
    assert found == ["0.55.0"]


def test_a_short_good_section_or_one_without_data_is_not_named():
    summary = (
        "## 0.55.0\n\nAñade --max-words.\n\n"
        "## 0.54.0\n\nCorrecciones varias.\n\n"  # its source has no datum: nothing to compare
        "## 0.53.0\n\nRenombra `job_id`.\n"
    )
    assert sections.sections_without_data(summary, _CHANGELOG, _plan(_CHANGELOG)) == []


def test_through_the_chunked_tool_a_section_without_a_datum_of_its_source_is_warned(
    monkeypatch, tmp_path
):
    import test_summarize_retry_missing_sections as retry

    doc = "# Doc\n\nintro\n\n" + "".join(
        f"## Parte {i}\n\n" + f"Cambia src/mod_{i}.py a la versión 1.{i}.0. " * 60 + "\n\n"
        for i in range(30)
    )
    monkeypatch.setattr(retry, "_long_doc", lambda: doc)

    def _respond(payload, n):
        listed = retry._listed(payload["messages"][1]["content"])
        body = "\n\n".join(f"## {t}\nNuevas funciones añadidas." for t in listed)
        return 200, body or "Continuación.", "stop"

    output, _seen = retry._summarize(monkeypatch, tmp_path, _respond)
    assert i18n.t("mcp.warning.sections_without_data", items="").split("{")[0][:20] in output
    assert "«Parte 3»" in output


# --- #739 residual: sections the summary gives twice, and sections the plan did not name -------------

CHANGELOG = (
    "# Changelog\n\n"
    "## [0.48.0] - 2026-11-03\n\n### Added\n- Flag `--repeat 3` and 14 checks.\n\n"
    "## [0.47.1] - 2026-10-30\n\n### Fixed\n- Timeout of 120 s in `local_job`.\n\n"
    "## [0.47.0] - 2026-10-29\n\n### Fixed\n- Path `src/a_b.py` no longer fails.\n"
)


def test_a_section_given_alone_and_inside_a_group_is_flagged():
    summary = (
        "## [0.48.0] - 2026-11-03\n\nAñade `--repeat 3`.\n\n"
        "## [0.48.0] - 2026-11-03 … [0.47.1] - 2026-10-30\n\nAñade `--repeat 3` y timeout de 120 s.\n"
    )
    assert sections.overlapping_sections(summary, CHANGELOG) == [
        "[0.48.0] - 2026-11-03 … [0.47.1] - 2026-10-30"
    ]


def test_the_same_title_twice_is_flagged():
    summary = (
        "## [0.47.1] - 2026-10-30\n\nTimeout de 120 s.\n\n## [0.47.1] - 2026-10-30\n\nOtra vez.\n"
    )
    assert sections.overlapping_sections(summary, CHANGELOG) == ["[0.47.1] - 2026-10-30"]


def test_a_good_summary_in_order_with_a_section_and_its_subheadings_is_not_flagged():
    summary = (
        "## [0.48.0] - 2026-11-03\n\n### Added\n\n14 checks.\n\n"
        "## [0.47.1] - 2026-10-30 … [0.47.0] - 2026-10-29\n\nTimeout de 120 s; ruta `src/a_b.py`.\n"
    )
    assert sections.overlapping_sections(summary, CHANGELOG) == []


def test_a_template_phrase_under_a_title_the_plan_does_not_hold_has_no_data_and_is_flagged():
    summary = "## [0.47.1] - 2026-10-30\n\nSin información disponible para resumir esta sección.\n"
    assert sections.sections_without_data(summary, CHANGELOG, []) == ["[0.47.1] - 2026-10-30"]


def test_the_same_title_with_its_data_is_not_flagged_without_the_plan():
    summary = "## [0.47.1] - 2026-10-30\n\nTimeout de 120 s en `local_job`.\n"
    assert sections.sections_without_data(summary, CHANGELOG, []) == []


# --- #752: the focus asks for no figures; the focus topic the input never treats ---------------------

QUEUES = (
    "Informe de la migración del servicio de colas. El equipo movió 14 colas hasta el nuevo broker. "
    "La latencia bajó de 310 ms a 95 ms y la tarea llevó 120 horas."
)


@pytest.mark.parametrize(
    "focus",
    ["no des cifras", "sin números", "do not give numbers", "without figures", "omite las cifras"],
)
def test_figures_in_the_summary_under_a_focus_that_excludes_them_are_flagged(focus):
    found = grounding.check("Migró 14 colas en 120 horas.", QUEUES, language="es", focus=focus)
    assert found.excluded_figures == ["14", "120"]
    assert found


@pytest.mark.parametrize(
    "focus", ["no omitas las cifras", "latencia y memoria", "cifras de latencia", None]
)
def test_a_focus_that_does_not_exclude_figures_flags_none(focus):
    found = grounding.check("Migró 14 colas en 120 horas.", QUEUES, language="es", focus=focus)
    assert found.excluded_figures == []


def test_a_summary_without_figures_under_that_focus_is_no_finding():
    summary = "Migraron las colas al nuevo broker y la latencia bajó."
    assert not _check(summary, QUEUES, "no des cifras")


def test_a_subject_of_the_focus_the_input_never_treats_given_as_fact_is_flagged():
    found = _check("Se evitaron problemas de seguridad al migrar.", QUEUES, "seguridad y cifrado")
    assert found.focus_only == ["seguridad"]


def test_the_denial_of_that_subject_is_the_right_answer():
    for sentence in (
        "El texto no trata de seguridad ni de cifrado.",
        "**Seguridad y cifrado** no se mencionan.",
    ):
        assert not _check(sentence, QUEUES, "seguridad y cifrado"), sentence


def test_a_subject_the_input_does_treat_is_not_judged():
    source = QUEUES + " La seguridad de los mensajes no cambió."
    assert not _check("Habla de seguridad en la migración.", source, "seguridad y cifrado")


# --- #733: the subject words of a focus the input does not treat ------------------------------------

_SPANISH_SOURCE = "El video muestra la instalación en Windows y explica los pasos de la guía."


def test_a_subject_word_the_summary_states_as_fact_is_still_a_finding():
    found = _check(
        "Se evitaron problemas de seguridad en el proceso.", _SPANISH_SOURCE, "seguridad"
    )
    assert found.focus_only == ["seguridad"]


@pytest.mark.parametrize(
    "summary",
    [
        "No se reportaron fallos ni saltos.",
        "Sin fallos en el proceso de la instalación.",
        "Ningún fallo en el proceso de la instalación.",
        "No hubo fallos en el proceso de la instalación.",
    ],
)
def test_a_denied_subject_word_is_no_finding(summary):
    assert not _check(summary, _SPANISH_SOURCE, "fallos").focus_only


def test_an_input_in_another_language_than_the_summary_is_not_judged_on_subject_words():
    source = "tests/test_a.py ... the run is on and 750 passed, 2 skipped in 81.33s for the suite"
    found = _check("Se reportó el resultado de la suite.", source, "resultado final, fallos")
    assert found.focus_only == []
