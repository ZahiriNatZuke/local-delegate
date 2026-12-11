"""#774: don't silently present theme and text-clipping guesses as confirmed UI defects."""

from __future__ import annotations

import json

import backend_mock
import httpx2
import pytest

from local_delegate import config, i18n, server

_QUESTION = (
    "Describe la composición de esta pantalla de app de escritorio y señala "
    "lo que parezca roto, ilegible, vacío o genérico"
)


@backend_mock.mock
def _describe(monkeypatch, tmp_path, answer, *, question=None, lang="es"):
    monkeypatch.setenv("LOCAL_DELEGATE_LANG", lang)
    monkeypatch.setattr(config, "BASE_URL", "http://test-backend/v1")
    monkeypatch.setattr(config, "LOG_DIR", tmp_path)
    monkeypatch.setattr(config, "USAGE_LOG", tmp_path / "usage.jsonl")
    path = tmp_path / "capture.png"
    path.write_bytes(b"\x89PNG\r\n\x1a\n")
    route = backend_mock.post("http://test-backend/v1/chat/completions").mock(
        return_value=httpx2.Response(
            200,
            json={"choices": [{"message": {"content": answer}, "finish_reason": "stop"}]},
        )
    )
    result = server.local_describe_image(str(path), question=question)
    return result, json.loads(route.calls[0].request.content)["messages"]


def _warning(key="mcp.warning.image_low_confidence"):
    return server.WARNING_MARKER + i18n.t(key) + "]"


def test_ui_review_checks_main_area_and_requires_evidence_for_clipping(monkeypatch, tmp_path):
    answer = "La pantalla tiene paleta oscura y muestra textos truncados."
    result, messages = _describe(monkeypatch, tmp_path, answer, question=_QUESTION)
    assert messages[0]["content"] == (
        server._guard("una respuesta en prosa clara sobre la imagen", 200)
        + server._response_language_clause()
    )
    assert messages[1]["content"][0]["text"] == _QUESTION + "\n\n" + i18n.t(
        "mcp.vision.ui_grounding"
    )
    assert messages[1]["content"][1]["type"] == "image_url"
    assert result.startswith(answer)
    assert _warning() in result


@pytest.mark.parametrize(
    ("answer", "lang"),
    [
        ("La captura parece de tema oscuro.", "es"),
        ("Se ven textos truncados al final de la tabla.", "es"),
        ("This app is in dark mode.", "en"),
        ("The last button label is cut off.", "en"),
    ],
)
def test_new_warning_also_checks_unprompted_claims(monkeypatch, tmp_path, answer, lang):
    result, messages = _describe(monkeypatch, tmp_path, answer, lang=lang)
    assert messages[1]["content"][0]["text"] == "Describe esta imagen con detalle."
    assert result.startswith(answer)
    assert _warning() in result
    assert result.count(server.WARNING_MARKER) == 1


def test_short_answer_to_a_direct_question_still_gets_warning(monkeypatch, tmp_path):
    result, _ = _describe(monkeypatch, tmp_path, "Sí.", question="¿El texto está truncado?")
    assert _warning() in result


def test_normal_description_does_not_get_ui_review_warning(monkeypatch, tmp_path):
    result, messages = _describe(
        monkeypatch, tmp_path, "The sky is dark; the cat sleeps.", question="What is the cat doing?"
    )
    assert server.WARNING_MARKER not in result
    assert messages[1]["content"][0]["text"] == "What is the cat doing?"


def test_layout_and_confidence_warnings_can_coexist(monkeypatch, tmp_path):
    result, _ = _describe(
        monkeypatch, tmp_path, "En el tema oscuro, el botón está desplazado 4 px."
    )
    assert _warning("mcp.warning.image_not_a_measurement") in result
    assert _warning() in result
    assert result.count(server.WARNING_MARKER) == 2
