"""T93 (REQ-102): a model that serves a role is never shown as «sin rol».

The role names an id or an alias of llama-swap; `/models` may list the real id (and the aliases).
The daemon sends in `/api/status` every name of the entry (`names`) and the panel pairs a row with
its roles by any of them, also when one model serves several roles.
"""

from __future__ import annotations

import json

import backend_mock
import httpx2
import pytest
from fastapi.testclient import TestClient
from test_dashboard_states import _globals, _run

from local_delegate import config
from local_delegate.web import metrics

BASE = "http://127.0.0.1:9292/v1"
CONFIG = """\
models:
  gemma3-4b:
    cmd: llama-server --model /m/4b.gguf
  gemma4-26b-a4b:
    cmd: llama-server --model /m/26b.gguf
  inkling2-mini:
    cmd: llama-server --model /m/ink.gguf
  qwen36-35b-a3b:
    cmd: llama-server --model /m/35b.gguf
  qwen36-35b-a3b-vision:
    cmd: llama-server --model /m/35b.gguf --mmproj /m/mmproj.gguf
    aliases: [vision-qwen]
groups:
  swap:
    swap: true
    exclusive: false
    members: [gemma3-4b, gemma4-26b-a4b, inkling2-mini, qwen36-35b-a3b, qwen36-35b-a3b-vision]
"""
LISTED = [
    "gemma3-4b",
    "gemma4-26b-a4b",
    "inkling2-mini",
    "qwen36-35b-a3b",
    "qwen36-35b-a3b-vision",
]
HEADERS = [
    "function catalogNames(",
    "function servesModel(",
    "function roleLabels(",
    "function fallbackLabels(",
    "function roleLabelsHtml(",
]


@pytest.fixture
def swap_config(tmp_path, monkeypatch):
    path = tmp_path / "config.yaml"
    path.write_text(CONFIG, encoding="utf-8")
    monkeypatch.setenv("LLAMASWAP_CONFIG", str(path))
    monkeypatch.setattr(config, "BASE_URL", BASE)
    monkeypatch.setattr(config, "MODEL_MECHANICAL", "gemma4-26b-a4b")
    monkeypatch.setattr(config, "MODEL_LONG", "gemma4-26b-a4b")
    monkeypatch.setattr(config, "MODEL_CODE", "inkling2-mini")
    # The role points to the ALIAS; llama-swap lists the real id.
    monkeypatch.setattr(config, "MODEL_VISION", "vision-qwen")
    return path


@backend_mock.mock
def _status() -> dict:
    backend_mock.get(f"{BASE}/models").mock(
        return_value=httpx2.Response(200, json={"data": [{"id": m} for m in LISTED]})
    )
    return TestClient(metrics.app).get("/api/status").json()


def test_status_catalog_names_the_real_id_and_aliases_of_each_role(swap_config):
    catalog = {c["role"]: c for c in _status()["catalog"]}
    assert catalog["vision"]["model"] == "vision-qwen"
    assert catalog["vision"]["names"] == ["vision-qwen", "qwen36-35b-a3b-vision"]
    assert catalog["code"]["names"] == ["inkling2-mini"]


def test_the_vision_model_shows_its_role_when_the_role_is_an_alias(swap_config, tmp_path):
    catalog = _status()["catalog"]
    labels = _run(tmp_path, HEADERS, _body(catalog), _globals(), "es")
    assert 'class="mrole"' in labels["qwen36-35b-a3b-vision"], labels
    assert (
        "visión" in labels["qwen36-35b-a3b-vision"]
        and "none" not in labels["qwen36-35b-a3b-vision"]
    )
    # The plain model of the same weights serves no role: it is the one that says «sin rol».
    assert 'class="mrole none"' in labels["qwen36-35b-a3b"], labels


def test_one_model_in_two_roles_shows_both(swap_config, tmp_path):
    labels = _run(tmp_path, HEADERS, _body(_status()["catalog"]), _globals(), "es")
    two = labels["gemma4-26b-a4b"]
    assert two.count('class="mrole"') == 2 and "none" not in two, two
    assert "mecánico" in two and "largo" in two


def test_only_the_models_no_role_points_to_say_none(swap_config, tmp_path):
    labels = _run(tmp_path, HEADERS, _body(_status()["catalog"]), _globals(), "es")
    without = sorted(m for m, html in labels.items() if "none" in html)
    assert without == ["gemma3-4b", "qwen36-35b-a3b"], labels


def test_sort_models_does_not_add_a_row_for_the_alias(swap_config, tmp_path):
    body = f"""
    const cat = {json.dumps(_status()["catalog"])};
    emit(sortModels({json.dumps(LISTED)}, cat));
    """
    ids = _run(tmp_path, [*HEADERS[:2], "function sortModels("], body, _globals(), "es")
    assert "vision-qwen" not in ids, ids
    assert ids.index("qwen36-35b-a3b-vision") < ids.index("qwen36-35b-a3b")


def _body(catalog: list[dict]) -> str:
    return f"""
    const state = {{status: {{catalog: {json.dumps(catalog)}}}}};
    emit(Object.fromEntries({json.dumps(LISTED)}.map(id => [id, roleLabelsHtml(id)])));
    """
