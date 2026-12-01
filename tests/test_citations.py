"""T65 (REQ-083, REQ-084): citations with their line, computed by program.

The line of a datum comes from searching its text in the input, never from the model: a text the
input does not hold is not cited. Only an input read by `path` has lines to cite.
"""

from __future__ import annotations

import json

import backend_mock
import httpx2

from local_delegate import citations, config, server

SOURCE = (
    "# Informe\n"
    "\n"
    "El servicio escucha en el puerto 9393 y usa `parse_config` para leer la ruta.\n"
    "Config en src/app/settings.toml con 12 claves.\n"
    "El puerto 9393 se repite aqui.\n"
)


def _write(tmp_path, text: str, name: str = "report.md", eol: str = "\n"):
    path = tmp_path / name
    path.write_bytes(text.replace("\n", eol).encode("utf-8"))
    return path


# --- local_extract: {key: {line, text}} ---------------------------------------------------------


def test_extract_cites_a_literal_value_with_its_line():
    found = citations.for_extract({"port": "9393", "keys": 12}, SOURCE)
    assert found["port"]["line"] == 3
    assert "puerto 9393" in found["port"]["text"]
    assert found["keys"] == {"line": 4, "text": "Config en src/app/settings.toml con 12 claves."}


def test_extract_does_not_cite_a_not_literal_or_absent_value():
    found = citations.for_extract({"service": "el servidor web", "port": "8080", "x": None}, SOURCE)
    assert found == {}


def test_extract_cites_the_first_of_several_occurrences_and_keeps_whole_numbers():
    assert citations.for_extract({"port": 9393}, SOURCE)["port"]["line"] == 3
    # `93` is inside `9393`: not a number of the input on its own.
    assert citations.for_extract({"n": 93}, SOURCE) == {}


def test_extract_with_a_crlf_file_counts_lines_and_drops_the_carriage_return():
    crlf = SOURCE.replace("\n", "\r\n")
    found = citations.for_extract({"file_path": "src/app/settings.toml"}, crlf)
    assert found["file_path"]["line"] == 4
    assert "\r" not in found["file_path"]["text"]


def test_extract_truncates_the_text_to_160_chars_and_skips_reserved_and_booleans():
    long_line = "unique-value " + "x" * 400
    found = citations.for_extract(
        {"v": "unique-value", "ok": True, "_local_delegate": "unique-value"}, long_line
    )
    assert list(found) == ["v"]
    assert len(found["v"]["text"]) == citations.MAX_TEXT


# --- local_summarize: the closing block ---------------------------------------------------------


def test_summary_block_cites_figures_paths_and_identifiers_present_in_the_input():
    summary = "Usa `parse_config` y el puerto 9393; lee src/app/settings.toml con 12 claves."
    block = citations.summary_block(summary, SOURCE)
    assert block.startswith(("Datos con su l\u00ednea", "Data with their line"))
    assert "L3" in block and "9393" in block
    assert "parse_config" in block
    assert "src/app/settings.toml" in block and "L4" in block


def test_summary_block_leaves_out_what_the_input_does_not_hold():
    summary = "El puerto 7777 y `other_function` no estan; tampoco 4321."
    assert citations.summary_block(summary, SOURCE) == ""


def test_summary_block_is_capped_and_ignores_program_lines():
    body = "\n".join(f"fila {n} valor {1000 + n}" for n in range(20))
    summary = " ".join(str(1000 + n) for n in range(20)) + "\n[local-delegate aviso 1234]"
    block = citations.summary_block(summary, body)
    assert (
        block.count("\n- ") + 1 == citations.MAX_ENTRIES
        or block.count("\n") == citations.MAX_ENTRIES
    )
    assert "1234" not in block


def test_summary_block_with_a_crlf_file():
    block = citations.summary_block("El puerto 9393.", SOURCE.replace("\n", "\r\n"))
    assert "L3" in block and "\r" not in block


# --- end to end through the tools (fake backend) ------------------------------------------------


def _reply(answer: str):
    def _handler(request: httpx2.Request) -> httpx2.Response:
        return httpx2.Response(
            200,
            json={
                "choices": [{"message": {"content": answer}, "finish_reason": "stop"}],
                "usage": {"prompt_tokens": 10, "completion_tokens": 5},
            },
        )

    return _handler


def _prepare(monkeypatch, tmp_path, answer: str):
    monkeypatch.setattr(config, "LOG_DIR", tmp_path)
    monkeypatch.setattr(config, "USAGE_LOG", tmp_path / "usage.jsonl")
    monkeypatch.setattr(config, "BASE_URL", "http://test-backend/v1")
    monkeypatch.setattr(server, "_summary_language", lambda: "es")
    monkeypatch.setattr(config, "SUMMARIZE_TABLE_LONG", False)
    backend_mock.post("http://test-backend/v1/chat/completions").mock(side_effect=_reply(answer))


@backend_mock.mock
def test_local_summarize_with_path_has_the_block_before_the_receipt(monkeypatch, tmp_path):
    _prepare(monkeypatch, tmp_path, "El servicio usa el puerto 9393 y 12 claves.")
    out = server.local_summarize(path=str(_write(tmp_path, SOURCE, eol="\r\n")))
    paragraphs = out.rstrip().split("\n\n")
    # The savings receipt stays the last paragraph; the block goes right before it.
    assert paragraphs[-1].startswith("(")
    assert paragraphs[-2].splitlines()[-1].startswith("- L")
    assert "L3" in out and "L4" in out


@backend_mock.mock
def test_local_summarize_with_text_has_no_block(monkeypatch, tmp_path):
    _prepare(monkeypatch, tmp_path, "El servicio usa el puerto 9393.")
    assert "- L3" not in server.local_summarize(text=SOURCE)


@backend_mock.mock
def test_the_switch_turns_the_block_off(monkeypatch, tmp_path):
    monkeypatch.setenv("LOCAL_DELEGATE_CITATIONS", "0")
    _prepare(monkeypatch, tmp_path, "El servicio usa el puerto 9393.")
    assert "- L3" not in server.local_summarize(path=str(_write(tmp_path, SOURCE)))


@backend_mock.mock
def test_local_extract_with_path_adds_citations_and_text_does_not(monkeypatch, tmp_path):
    _prepare(monkeypatch, tmp_path, json.dumps({"port": "9393", "other": "inventado"}))
    path = str(_write(tmp_path, SOURCE))
    meta = server.local_extract(fields=["port", "other"], path=path)["_local_delegate"]
    assert meta["citations"] == {"port": {"line": 3, "text": SOURCE.split("\n")[2]}}
    plain = server.local_extract(fields=["port", "other"], text=SOURCE)
    assert "citations" not in plain.get("_local_delegate", {})


def test_candidates_leave_out_a_prose_word_before_a_parenthesis():
    """T65: «calidad (qa)» is no call; the places of the block go to data that locate something."""
    summary = (
        "La calidad (qa) mejora; usa `parse_config`, `render()` y fetch(url) en el puerto 9393."
    )
    found = citations._candidates(summary)
    assert "calidad" not in found
    assert {"parse_config", "render", "fetch", "9393"} <= set(found)


def test_a_prose_word_before_a_parenthesis_does_not_take_a_place_of_the_block():
    source = "calidad del servicio\n" + "".join(f"puerto {9000 + n}\n" for n in range(8))
    summary = "La calidad (qa) del servicio; puertos " + " ".join(str(9000 + n) for n in range(8))
    block = citations.summary_block(summary, source)
    assert "calidad" not in block
    assert "«9007»" in block  # the eighth figure kept the place the word would have taken


# --- T37: no citation of short figures or counts; secrets hidden ---------------------------------


def test_t37_extract_does_not_cite_a_short_figure_or_a_count_field():
    text = "# Release notes\nPython 3 is required.\n- fix A\n- fix B\n- fix C\n"
    assert citations.for_extract({"number_of_fixes": 3}, text) == {}
    assert citations.for_extract({"level": 3}, text) == {}
    # a figure of two digits or more is still cited
    assert citations.for_extract({"port": 9393}, "a\nport 9393\n")["port"]["line"] == 2


FAKE_KEY = "sk-" + "FAKE" + "0123456789abcdef"
SECRET_FILE = f'# settings\nAPI_TOKEN = "{FAKE_KEY}"\nDEBUG = 1\n'


def test_t37_summary_block_hides_the_value_of_a_secret_and_keeps_the_line():
    block = citations.summary_block("The module reads `API_TOKEN` at start.", SECRET_FILE)
    assert "API_TOKEN" in block
    assert FAKE_KEY not in block
    assert "FAKE" not in block
    assert "2" in block  # the line number stays


def test_t37_extract_hides_a_secret_in_the_cited_line():
    found = citations.for_extract({"token_name": "API_TOKEN"}, SECRET_FILE)
    assert found["token_name"]["line"] == 2
    assert FAKE_KEY not in found["token_name"]["text"]
    shaped = citations.for_extract({"note": "see docs"}, f"see docs {FAKE_KEY} here\n")
    assert FAKE_KEY not in shaped["note"]["text"]
