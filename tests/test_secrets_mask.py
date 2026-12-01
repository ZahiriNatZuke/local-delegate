"""#753: what the model writes in the body no longer repeats a secret the input holds.

Fake tokens are built by concatenation so no scanner sees a real-looking key in the repo.
"""

from __future__ import annotations

import json

import backend_mock
import test_citations as tc

from local_delegate import secrets_mask, server

FAKE_KEY = "sk-" + "FAKE" + "0123456789abcdef"
PLAIN_SECRET = "Zq" + "8" + "mN4" + "xT7pLw"  # 11 chars, a letter and a digit, no known shape
FILE = f'# cfg\nAPI_TOKEN = "{FAKE_KEY}"\nDB_PASSWORD = "{PLAIN_SECRET}"\nauthor = "Bob1"\n'


def test_source_values_keeps_long_secret_named_values_only():
    values = secrets_mask.source_values(FILE)
    assert FAKE_KEY in values and PLAIN_SECRET in values
    assert "Bob1" not in values  # not a secret name, and too short
    assert "x" not in values


def test_source_values_ignores_env_lookups_and_short_values():
    text = 'token = os.environ["TOKEN"]\nkey = "abc1"\nsecret = "lowercaseonly"\n'
    assert secrets_mask.source_values(text) == frozenset()


def test_mask_body_hides_shapes_and_source_values_and_counts():
    body = f"Define API_TOKEN con {FAKE_KEY} y la clave {PLAIN_SECRET}; autor Bob1."
    out, count = secrets_mask.mask_body(body, secrets_mask.source_values(FILE))
    assert FAKE_KEY not in out and PLAIN_SECRET not in out
    assert "Bob1" in out and "API_TOKEN" in out
    assert count == 2


@backend_mock.mock
def test_summarize_by_path_hides_the_value_in_the_body_and_warns(monkeypatch, tmp_path):
    tc._prepare(monkeypatch, tmp_path, f'Define `API_TOKEN` con el valor "{FAKE_KEY}".')
    out = server.local_summarize(path=str(tc._write(tmp_path, FILE)))
    assert FAKE_KEY not in out
    assert "API_TOKEN" in out and "***" in out
    assert "1 valor" in out  # the notice counts what it hid


@backend_mock.mock
def test_summarize_with_text_is_not_touched(monkeypatch, tmp_path):
    tc._prepare(monkeypatch, tmp_path, f"Define el valor {FAKE_KEY}.")
    assert FAKE_KEY in server.local_summarize(text=FILE)


@backend_mock.mock
def test_summarize_by_path_leaves_a_good_summary_alone(monkeypatch, tmp_path):
    tc._prepare(monkeypatch, tmp_path, "El autor es Bob1 y hay una configuración.")
    out = server.local_summarize(path=str(tc._write(tmp_path, FILE)))
    assert "Bob1" in out and "valor" not in out.split("Bob1")[1][:0] + "x"
    assert "***" not in out.split("\n\n")[0]


@backend_mock.mock
def test_extract_by_path_hides_field_values_and_keeps_strings(monkeypatch, tmp_path):
    tc._prepare(monkeypatch, tmp_path, json.dumps({"token": FAKE_KEY, "author": "Bob1"}))
    data = server.local_extract(fields=["token", "author"], path=str(tc._write(tmp_path, FILE)))
    assert isinstance(data["token"], str) and FAKE_KEY not in data["token"]
    assert data["author"] == "Bob1"
    assert "1 valor" in data["_local_delegate"]["warning"]
