"""code-role-inkling: the `code` role defaults to `inkling2-mini`, a model that always reasons.

The measurement of 2026-11-29 (llama.cpp b12845): following code step by step, Inkling 2 Mini
(`reasoning_effort=minimal`) got 10 of 11 against 3 of 11 for `qwen36-35b-a3b`, reasoning a median
of 2 156 tokens and up to 4 096. Without the budget added to the tool's cap, the 700 tokens of
`local_explain_code` would be eaten by the reasoning and no answer would come.

REQ-001 the default; REQ-002 the per-model values (source `model`); REQ-003 the body of each tool;
REQ-004 the values stay with their model; REQ-005 only `content` is the answer; REQ-006 `doctor`;
REQ-007 the source is named.
"""

from __future__ import annotations

import importlib.util
import json
import re
from pathlib import Path

import backend_mock
import httpx2
import pytest
from conftest import make_home
from test_checks import make_ctx, result_for

from local_delegate import backend_params as bp
from local_delegate import checks, cli, config, doctor, failures, i18n, server

ROOT = Path(__file__).parents[1]
SCRIPT = ROOT / "scripts" / "capture_request_bodies.py"
INKLING = "inkling2-mini"
QWEN = "qwen36-35b-a3b"
BUDGET = 4096
VARIABLE = "LOCAL_DELEGATE_BACKEND_PARAMS"

if not SCRIPT.is_file():
    pytest.skip(
        "scripts/ is not in the tree (sdist): these tests need the repository",
        allow_module_level=True,
    )


def _load_script():
    spec = importlib.util.spec_from_file_location("capture_request_bodies", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


capture = _load_script()


def _ok(text: str = "- add: suma dos números") -> server.ChatResult:
    return server.ChatResult(text=text, ok=True, finish_reason="stop")


class Backend:
    """The fake backend: records `(model, body)` of every real call, in order."""

    def __init__(self) -> None:
        self.models: list[str] = []
        self.bodies: list[dict] = []
        self.answer = lambda _model, _body: _ok()

    def __call__(self, model: str, payload: dict) -> server.ChatResult:
        self.models.append(model)
        self.bodies.append(json.loads(json.dumps(payload)))
        return self.answer(model, payload)


def _environment(code_model: str) -> dict[str, str]:
    return {**capture.ENVIRONMENT, "LOCAL_DELEGATE_MODEL_CODE": code_model}


@pytest.fixture
def inkling(reload_config, monkeypatch):
    """The capture environment with `code` on Inkling, a fake backend and no parameters file."""
    reload_config(**_environment(INKLING))
    monkeypatch.delenv(VARIABLE, raising=False)
    bp._forget()
    fake = Backend()
    monkeypatch.setattr(server, "_post_chat", fake)
    yield fake
    bp._forget()


@pytest.fixture
def qwen(reload_config, monkeypatch):
    reload_config(**_environment(QWEN))
    monkeypatch.delenv(VARIABLE, raising=False)
    bp._forget()
    fake = Backend()
    monkeypatch.setattr(server, "_post_chat", fake)
    yield fake
    bp._forget()


def _write_roles(roles: dict) -> None:
    bp.path().write_text(json.dumps({"version": 1, "roles": roles}), encoding="utf-8")


# --- REQ-001: the default -------------------------------------------------------------------------


@pytest.fixture
def no_code_variable(reload_config, monkeypatch):
    """The package default: the suite pins `code` to the previous model (conftest), so off."""
    monkeypatch.delenv("LOCAL_DELEGATE_MODEL_CODE", raising=False)
    reload_config()
    return reload_config


def test_code_default_is_inkling(no_code_variable):
    assert config.MODEL_CODE == INKLING
    assert config.models_by_role()["code"] == INKLING


def test_the_variable_still_chooses_qwen(no_code_variable):
    no_code_variable(LOCAL_DELEGATE_MODEL_CODE=QWEN)
    assert config.MODEL_CODE == QWEN


def test_the_previous_default_is_one_constant(no_code_variable):
    assert config.MODEL_CODE_PREVIOUS == QWEN
    assert config.MODEL_CODE_PREVIOUS != config.MODEL_CODE
    # REQ-013: it stays allowed for `local_delegate`, affinity and fallback chains.
    assert config.ALLOWED_MODELS == {
        config.MODEL_MECHANICAL,
        config.MODEL_LONG,
        config.MODEL_LONG_PREVIOUS,
        config.MODEL_CODE,
        config.MODEL_CODE_PREVIOUS,
    }


# --- REQ-002: the values of the model -------------------------------------------------------------

EXPECTED = {
    "temperature": 1.0,
    "enable_thinking": True,
    "reasoning_budget_tokens": BUDGET,
    "reasoning_effort": "minimal",
}


def test_model_defaults_without_file_or_variable(inkling):
    resolved = bp.effective("code")
    assert resolved.values == EXPECTED
    assert set(resolved.source.values()) == {bp.SOURCE_MODEL}
    assert resolved.warnings == []


def test_model_defaults_file_wins_key_by_key(inkling):
    _write_roles({"code": {"temperature": 0.3, "reasoning_budget_tokens": 2048}})
    resolved = bp.effective("code")
    assert resolved.values["temperature"] == 0.3
    assert resolved.values["reasoning_budget_tokens"] == 2048
    assert resolved.source["temperature"] == bp.SOURCE_FILE
    assert resolved.source["reasoning_effort"] == bp.SOURCE_MODEL
    assert resolved.source["enable_thinking"] == bp.SOURCE_MODEL


def test_model_defaults_variable_wins_key_by_key(inkling, monkeypatch):
    monkeypatch.setenv(VARIABLE, "code.reasoning_effort=low")
    bp._forget()
    resolved = bp.effective("code")
    assert resolved.values["reasoning_effort"] == "low"
    assert resolved.source["reasoning_effort"] == bp.SOURCE_ENV
    assert resolved.source["reasoning_budget_tokens"] == bp.SOURCE_MODEL


def test_model_defaults_file_can_turn_thinking_off(inkling):
    _write_roles({"code": {"enable_thinking": False}})
    overrides, extra = bp.to_body(
        bp.effective("code").values, tool_temperature=0.2, tool_max_tokens=700
    )
    assert overrides["max_tokens"] == 700
    assert extra["chat_template_kwargs"] == {"enable_thinking": False}


def test_model_defaults_not_for_another_model(qwen):
    assert bp.effective("code").values == {}


def test_model_defaults_follow_the_model_not_the_role(reload_config, monkeypatch):
    reload_config(**{**_environment(QWEN), "LOCAL_DELEGATE_MODEL_LONG": INKLING})
    monkeypatch.delenv(VARIABLE, raising=False)
    bp._forget()
    assert bp.effective("long").values == EXPECTED
    assert bp.effective("code").values == {}
    bp._forget()


def test_model_defaults_see_a_model_change_without_restart(inkling, monkeypatch):
    """The cache of `effective` is keyed by the models of the roles too."""
    assert bp.effective("code").values == EXPECTED
    monkeypatch.setattr(config, "MODEL_CODE", QWEN)
    assert bp.effective("code").values == {}


def test_model_defaults_are_valid_catalog_values():
    for model, values in bp.MODEL_DEFAULTS.items():
        for key, value in values.items():
            assert bp.validate_value(key, value)[0], (model, key)


# --- REQ-003: the body of each tool ---------------------------------------------------------------


def _assert_reasoning_body(body: dict, tool_cap: int) -> None:
    assert body["max_tokens"] == tool_cap + BUDGET
    assert body["reasoning_budget_tokens"] == BUDGET
    assert body["reasoning_effort"] == "minimal"
    assert body["temperature"] == 1.0
    assert body["chat_template_kwargs"] == {"enable_thinking": True}


def test_body_explain_code_direct(inkling):
    server.local_explain_code(code="def add(a, b):\n    return a + b\n")
    assert inkling.models == [INKLING]
    _assert_reasoning_body(inkling.bodies[0], 700)


def test_body_explain_code_chunked(reload_config, inkling):
    reload_config(**_environment(INKLING), LOCAL_DELEGATE_MAX_CHARS_CODE="3000")
    bp._forget()
    code = "\n\n".join(
        f"def function_{i}(value):\n" + "".join(f"    value = value + {j}\n" for j in range(12))
        for i in range(30)
    )
    server.local_explain_code(code=code)
    assert len(inkling.bodies) >= 3, "map steps and the reduce"
    for index, body in enumerate(inkling.bodies):
        assert body["reasoning_budget_tokens"] == BUDGET, index
        assert body["max_tokens"] > BUDGET, index
        assert body["chat_template_kwargs"] == {"enable_thinking": True}, index
    # F-1: the split itself, not only the budget: every function lands in exactly one map piece,
    # and no piece is bigger than the configured cap (the reduce is the last call).
    *map_bodies, reduce_body = inkling.bodies
    pieces = [body["messages"][-1]["content"] for body in map_bodies]
    for i in range(30):
        assert sum(f"function_{i}(" in piece for piece in pieces) == 1, i
    assert all(len(piece) <= 3000 + 500 for piece in pieces), [len(p) for p in pieces]
    # S-6: no function is cut between two pieces: each piece holds, for every `def` it starts,
    # the 12 lines of that function's body and nothing else (so the counts match exactly).
    for index, piece in enumerate(pieces):
        defs = piece.count("def function_")
        assert piece.count("    value = value + ") == 12 * defs, index
        assert len(re.findall(r"    value = value \+ 11(?:\n|$)", piece)) == defs, index
    assert "function_0(" not in reduce_body["messages"][-1]["content"]


def test_body_boilerplate(inkling, tmp_path):
    target = tmp_path / "generated.py"
    server.local_boilerplate(spec="una suma", language="python", target=str(target))
    _assert_reasoning_body(inkling.bodies[0], 1536)


def test_body_commit_msg(inkling):
    diff = (
        "diff --git a/app.py b/app.py\n--- a/app.py\n+++ b/app.py\n"
        "@@ -1,2 +1,2 @@\n-def add(a, b):\n+def add(a: int, b: int) -> int:\n     return a + b\n"
    )
    server.local_commit_msg(diff=diff)
    assert inkling.models[0] == INKLING
    _assert_reasoning_body(inkling.bodies[0], server.COMMIT_MAX_TOKENS)


def test_body_with_qwen_is_todays(qwen):
    server.local_explain_code(code="def add(a, b):\n    return a + b\n")
    body = qwen.bodies[0]
    assert body["max_tokens"] == 700
    for key in ("reasoning_budget_tokens", "reasoning_effort", "chat_template_kwargs"):
        assert key not in body


# --- REQ-004: the values of the model stay with the model ------------------------------------------


def _inkling_fails(model: str, _body: dict) -> server.ChatResult:
    if model == INKLING:
        return server.ChatResult(
            text="[local-delegate error] HTTP 500",
            ok=False,
            error="http_500",
            error_class=failures.FailureClass.MODEL,
        )
    return _ok()


def test_model_defaults_not_sent_to_fallback(inkling):
    _write_roles({"code": {"top_k": 33}})
    inkling.answer = _inkling_fails
    server.local_explain_code(code="def add(a, b):\n    return a + b\n")
    assert inkling.models[:2] == [INKLING, capture.LONG], "Inkling fails and `long` answers"
    first, hop = inkling.bodies[0], inkling.bodies[1]
    _assert_reasoning_body(first, 700)
    # The fallback gets the tool's body plus the file's key, never Inkling's reasoning or sampling.
    assert hop["max_tokens"] == 700
    assert hop["temperature"] == 0.2
    assert hop["top_k"] == 33
    for key in ("reasoning_budget_tokens", "reasoning_effort", "chat_template_kwargs"):
        assert key not in hop, key


def _long_fails(model: str, _body: dict) -> server.ChatResult:
    if model == capture.LONG:
        return server.ChatResult(
            text="[local-delegate error] HTTP 500",
            ok=False,
            error="http_500",
            error_class=failures.FailureClass.MODEL,
        )
    return _ok("Un resumen.")


def test_a_role_without_values_hopping_to_inkling_gets_inkling_values(reload_config, monkeypatch):
    """`long` falls back to `code` (capture chains): Inkling's budget must travel with the hop."""
    reload_config(**_environment(INKLING), LOCAL_DELEGATE_LONG_INPUT_CHARS="100")
    monkeypatch.delenv(VARIABLE, raising=False)
    bp._forget()
    fake = Backend()
    fake.answer = _long_fails
    monkeypatch.setattr(server, "_post_chat", fake)
    server.local_summarize(text="Un texto de prueba. " * 20)
    assert fake.models[:2] == [capture.LONG, INKLING], fake.models
    first, hop = fake.bodies[0], fake.bodies[1]
    assert "reasoning_budget_tokens" not in first
    assert hop["reasoning_budget_tokens"] == BUDGET
    assert hop["max_tokens"] == first["max_tokens"] + BUDGET
    assert hop["chat_template_kwargs"] == {"enable_thinking": True}
    bp._forget()


def _usage_events() -> list[dict]:
    rows = []
    for log in sorted(Path(config.LOG_DIR).glob("usage*.jsonl")):
        rows += [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines() if line]
    return rows


def _summarize_body(reload_config, monkeypatch, code_model: str | None) -> tuple[list, dict, list]:
    environment = dict(capture.ENVIRONMENT)
    environment.pop("LOCAL_DELEGATE_MODEL_CODE", None)
    monkeypatch.delenv("LOCAL_DELEGATE_MODEL_CODE", raising=False)
    if code_model:
        environment["LOCAL_DELEGATE_MODEL_CODE"] = code_model
    reload_config(**environment)
    monkeypatch.delenv(VARIABLE, raising=False)
    bp._forget()
    fake = Backend()
    monkeypatch.setattr(server, "_post_chat", fake)
    server.local_summarize(text="Un texto corto para resumir.")
    bp._forget()
    events = _usage_events()
    assert events, "no usage event was written"
    return fake.models, events[-1], fake.bodies


def test_production_default_leaves_other_models_untouched(reload_config, monkeypatch):
    """With the package default (Inkling reachable) a `mechanical` call is today's, byte by byte."""
    models, event, bodies = _summarize_body(reload_config, monkeypatch, None)
    assert config.MODEL_CODE == INKLING, "the package default, without the suite's variable"
    assert models == [capture.MECHANICAL], "one call: no 400 retry, no hop"
    assert "backend_params" not in event
    # Control: the same call when Inkling is not reachable at all (the pre-change path).
    control_models, _event, control_bodies = _summarize_body(reload_config, monkeypatch, QWEN)
    assert control_models == models
    assert bodies[0] == control_bodies[0]


def test_explicit_inkling_gets_its_own_values_and_no_role_values(inkling):
    _write_roles({"mechanical": {"top_k": 5}})
    server.local_delegate(task="Saluda", input="Hola.", output_format="una línea", model=INKLING)
    body = inkling.bodies[0]
    assert inkling.models == [INKLING]
    assert body["reasoning_budget_tokens"] == BUDGET
    assert "top_k" not in body


def test_inkling_keeps_reasoning_without_a_known_context(inkling, monkeypatch):
    """Without the llama-swap config (8 192 estimated) reasoning is not switched off for it."""
    from local_delegate import llamaswap_config

    monkeypatch.setattr(llamaswap_config, "model_context_size", lambda _model: (8192, True))
    server.local_explain_code(code="x = 1\n" * 2500)
    body = inkling.bodies[0]
    assert body["chat_template_kwargs"] == {"enable_thinking": True}
    assert body["reasoning_budget_tokens"] == BUDGET
    codes = [w.code for w in bp.context_warnings("code")]
    assert "context_overflow" not in codes
    assert "context_estimated" in codes


# --- REQ-005: only `content` is the answer ---------------------------------------------------------

URL = "http://test-backend/v1/chat/completions"


@pytest.fixture
def http_backend(monkeypatch):
    monkeypatch.setattr(config, "BASE_URL", "http://test-backend/v1")
    monkeypatch.setattr(config, "BACKEND_ORIGIN_OVERRIDE", "local")
    monkeypatch.setattr(config, "AUTOSTART", False)
    return lambda **kwargs: backend_mock.post(URL).mock(**kwargs)


@backend_mock.mock
def test_reasoning_content_never_in_the_answer(http_backend):
    """The shape of an Inkling answer behind `--reasoning-format deepseek`."""
    http_backend(
        return_value=httpx2.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "content": "Devuelve la suma de a y b.",
                            "reasoning_content": "HIDDEN-THOUGHT: a + b, sin efectos.",
                        },
                        "finish_reason": "stop",
                    }
                ],
                "usage": {"prompt_tokens": 40, "completion_tokens": 30},
            },
        )
    )
    result = server._post_chat(INKLING, {"model": INKLING})
    assert result.ok is True
    assert result.text == "Devuelve la suma de a y b."
    assert "HIDDEN-THOUGHT" not in result.text
    assert result.reasoning_chars == len("HIDDEN-THOUGHT: a + b, sin efectos.")


@backend_mock.mock
def test_reasoning_that_runs_out_is_an_error_not_an_empty_success(http_backend, reload_config):
    """The case of `_run_spans` (2026-11-29), from a simulated answer of the backend (F-2).

    The cap is reached while reasoning: `content` is empty, `finish_reason` is `length` and the
    reasoning is long. The program itself has to turn that into the configuration error.
    """
    reload_config(**_environment(INKLING))
    calls = http_backend(
        return_value=httpx2.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {"content": "", "reasoning_content": "pensando " * 2000},
                        "finish_reason": "length",
                    }
                ],
                "usage": {"prompt_tokens": 40, "completion_tokens": 16_000},
            },
        )
    )
    answer = server.local_explain_code(code="def add(a, b):\n    return a + b\n")
    assert answer.startswith(server.ERROR_PREFIX)
    assert "max_tokens" in answer
    # A configuration error is not covered up with a fallback: one call, to Inkling.
    assert calls.call_count == 1
    assert json.loads(calls.calls[0].request.content)["model"] == INKLING


def test_the_event_of_a_role_without_values_that_hops_to_inkling_carries_backend_params(
    reload_config, monkeypatch
):
    """F-3: `long` has no values; the answer came from Inkling, so its values are in the event."""
    reload_config(**_environment(INKLING), LOCAL_DELEGATE_LONG_INPUT_CHARS="100")
    monkeypatch.delenv(VARIABLE, raising=False)
    bp._forget()
    fake = Backend()
    fake.answer = _long_fails
    monkeypatch.setattr(server, "_post_chat", fake)
    server.local_summarize(text="Un texto de prueba. " * 20)
    event = _usage_events()[-1]
    assert event["model"] == INKLING
    assert event["backend_params"]["values"]["reasoning_budget_tokens"] == BUDGET
    assert set(event["backend_params"]["source"].values()) == {bp.SOURCE_MODEL}
    bp._forget()


def test_model_ids_lose_their_edge_spaces_in_config_and_backend_params(reload_config):
    """F-4: `config` and `backend_params` see the same id for a variable with spaces."""
    reload_config(LOCAL_DELEGATE_MODEL_CODE=f"  {INKLING}  ")
    assert config.MODEL_CODE == INKLING
    assert config.models_by_role()["code"] == INKLING
    assert bp._role_model("code") == INKLING


# --- REQ-006: doctor ------------------------------------------------------------------------------

ROLES = {"mechanical": "mech-a", "long": "long-b", "code": INKLING, "vision": "vision-d"}


@pytest.fixture
def roles(monkeypatch):
    for role, model in ROLES.items():
        monkeypatch.setattr(config, checks.ROLE_MODEL_VARS[role][0], model)


def _ctx(tmp_path, models):
    view = failures.BackendView(True, "", None, "direct", models)
    return make_ctx(make_home(tmp_path), backend_models=lambda: view)


def test_doctor_proposes_qwen_when_inkling_is_missing(tmp_path, roles):
    r = result_for("service.role_models", _ctx(tmp_path, ("mech-a", "long-b", QWEN, "vision-d")))
    assert r.status == checks.WARN
    assert f"code: {INKLING}" in r.detail
    assert f"LOCAL_DELEGATE_MODEL_CODE={QWEN}" in r.fix_hint


def test_doctor_without_qwen_keeps_todays_warn(tmp_path, roles):
    r = result_for("service.role_models", _ctx(tmp_path, ("mech-a", "long-b", "vision-d")))
    assert r.status == checks.WARN
    assert "LOCAL_DELEGATE_MODEL_CODE" in r.fix_hint
    assert f"LOCAL_DELEGATE_MODEL_CODE={QWEN}" not in r.fix_hint


def test_doctor_with_inkling_served_is_ok(tmp_path, roles):
    r = result_for("service.role_models", _ctx(tmp_path, tuple(ROLES.values())))
    assert r.status == checks.OK


# --- REQ-007: the source is named -----------------------------------------------------------------


@pytest.mark.parametrize("lang", ["es", "en"])
def test_source_model_has_a_text_in_each_language(lang):
    for key in (
        "cli.backend_params.source.model",
        "mcp.status.backend_params.from_model",
        "doctor.backend_params.from_model",
        "panel.event.source.model",
    ):
        assert i18n.catalog(lang).get(key), (key, lang)


def test_source_model_in_show(inkling, capsys):
    assert cli.run(["backend-params", "show", "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    code = next(row for row in data["roles"] if row["role"] == "code")
    assert {p["source"] for p in code["params"]} == {bp.SOURCE_MODEL}


def test_source_model_in_status_and_doctor(inkling):
    status = "\n".join(server._describe_backend_params())
    assert i18n.t("mcp.status.backend_params.from_model") in status
    lines = "\n".join(doctor.backend_params_lines())
    assert i18n.t("doctor.backend_params.from_model") in lines


def test_source_model_in_the_event(inkling):
    params = server._RoleParams("code", bp.effective("code"))
    fields = server._backend_params_log_fields(params)
    assert set(fields["backend_params"]["source"].values()) == {bp.SOURCE_MODEL}


def test_source_model_in_the_panel():
    from local_delegate.web import metrics

    # The panel's mirror of the source: `model` has its own label, it is not painted as «file».
    assert "'event.source.model'" in metrics.HTML
