"""`install --provider` (T19, REQ-031): URL, un modelo por rol y la clave solo en el almacén.

Todo simulado: HOME en `tmp_path`, almacén en memoria (conftest) y sin llamar nunca a `claude`
(`--no-client-cli`). La clave es un valor falso y se comprueba que no aparece en ningún fichero.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from conftest import make_home

from local_delegate import cli, install, keychain, providers

FAKE_KEY = "sk-fake-provider-key-for-tests"
# T91, H1: the key is bound to the provider host (`local-delegate-remote@https://openrouter.ai:443`).
SERVICE = keychain.api_key_service("https://openrouter.ai/api/v1")
BASE = ["--no-client-cli", "--clients", "claude", "--no-hooks", "--no-skill", "--no-memory"]


@pytest.fixture
def home(tmp_path) -> Path:
    return make_home(tmp_path, codex=False, opencode=False, complete=False)


@pytest.fixture(autouse=True)
def offline_catalog(monkeypatch):
    """Ningún test sale a la red: el catálogo no se puede leer salvo que el test diga otra cosa."""
    monkeypatch.setattr(providers, "catalog_ids", lambda *_a, **_k: None)
    keychain._CACHE.clear()


def _install(home, *args) -> int:
    return cli.run(["install", "--home", str(home), *BASE, *args])


def _claude_env(home) -> dict:
    data = json.loads((home / ".claude.json").read_text(encoding="utf-8"))
    return data["mcpServers"]["local-delegate"]["env"]


def _tree_text(home: Path) -> str:
    return "\n".join(
        p.read_text(encoding="utf-8", errors="replace") for p in home.rglob("*") if p.is_file()
    )


def test_openrouter_profile_writes_url_and_one_model_per_role(home, monkeypatch, capsys):
    monkeypatch.setenv("LOCAL_DELEGATE_API_KEY", FAKE_KEY)

    assert _install(home, "--provider", "openrouter") == 0

    env = _claude_env(home)
    assert env["LOCAL_DELEGATE_BASE_URL"] == "https://openrouter.ai/api/v1"
    assert env["LOCAL_DELEGATE_BACKEND_KIND"] == "other"
    assert env["LOCAL_DELEGATE_MODEL_MECHANICAL"] == "google/gemma-3-4b-it"
    assert env["LOCAL_DELEGATE_MODEL_LONG"] == "google/gemma-4-26b-a4b-it"
    # Decision 7: `code` on Inkling 2 Mini where the provider has it (T92).
    assert env["LOCAL_DELEGATE_MODEL_CODE"] == "thinkingmachines/inkling-2-mini"
    # T91, H7: decision 7 says Qwen3.6 with vision; OpenRouter lists it with image input.
    assert env["LOCAL_DELEGATE_MODEL_VISION"] == "qwen/qwen3.6-35b-a3b"
    assert "LOCAL_DELEGATE_API_KEY" not in env
    assert FAKE_KEY not in capsys.readouterr().out


def test_privacy_notice_is_shown_before_anything_is_written(home, monkeypatch, capsys):
    monkeypatch.setenv("LOCAL_DELEGATE_API_KEY", FAKE_KEY)
    seen = {}
    real = install.apply

    def spy(actions, dry_run=False):
        seen["out"] = capsys.readouterr().out
        seen["written"] = (home / ".claude.json").exists()
        return real(actions, dry_run=dry_run)

    monkeypatch.setattr(install, "apply", spy)

    assert _install(home, "--provider", "openrouter") == 0

    assert "AVISO DE PRIVACIDAD" in seen["out"]
    assert "OpenRouter" in seen["out"]
    assert seen["written"] is False


def test_dry_run_writes_nothing_and_asks_for_no_key(home, credential_store_memory, monkeypatch):
    monkeypatch.delenv("LOCAL_DELEGATE_API_KEY", raising=False)
    monkeypatch.setattr(cli.getpass, "getpass", lambda *_: pytest.fail("no se pide con --dry-run"))
    before = sorted(p.relative_to(home) for p in home.rglob("*"))

    assert _install(home, "--provider", "scaleway", "--dry-run") == 0

    assert sorted(p.relative_to(home) for p in home.rglob("*")) == before
    assert not (home / ".claude.json").exists()
    assert credential_store_memory.values == {}


def test_key_goes_to_the_store_and_to_no_file(home, credential_store_memory, monkeypatch):
    monkeypatch.setattr(install, "is_simulated_home", lambda _home: False)
    monkeypatch.delenv("LOCAL_DELEGATE_API_KEY", raising=False)
    monkeypatch.setattr(cli, "_has_terminal", lambda: True)
    monkeypatch.setattr(cli.getpass, "getpass", lambda *_: f"  {FAKE_KEY}  ")

    assert _install(home, "--provider", "openrouter") == 0

    assert credential_store_memory.values[SERVICE] == FAKE_KEY
    assert FAKE_KEY not in _tree_text(home)


def test_session_key_is_moved_to_the_store(home, credential_store_memory, monkeypatch):
    monkeypatch.setattr(install, "is_simulated_home", lambda _home: False)
    monkeypatch.setenv("LOCAL_DELEGATE_API_KEY", FAKE_KEY)

    assert _install(home, "--provider", "openrouter") == 0

    assert credential_store_memory.values[SERVICE] == FAKE_KEY
    assert FAKE_KEY not in _tree_text(home)


def test_key_already_in_the_store_is_not_asked_again(home, credential_store_memory, monkeypatch):
    credential_store_memory.values[SERVICE] = FAKE_KEY
    monkeypatch.delenv("LOCAL_DELEGATE_API_KEY", raising=False)
    monkeypatch.setattr(cli.getpass, "getpass", lambda *_: pytest.fail("ya estaba en el almacén"))

    assert _install(home, "--provider", "openrouter") == 0


def test_simulated_home_never_writes_the_system_store(
    home, credential_store_memory, monkeypatch, capsys
):
    monkeypatch.setenv("LOCAL_DELEGATE_API_KEY", FAKE_KEY)

    assert _install(home, "--provider", "openrouter") == 0

    assert credential_store_memory.values == {}
    assert "NO se guarda" in capsys.readouterr().out


def test_paid_provider_without_key_and_without_terminal_fails_before_writing(
    home, credential_store_memory, monkeypatch, capsys
):
    monkeypatch.delenv("LOCAL_DELEGATE_API_KEY", raising=False)
    monkeypatch.setattr(cli, "_has_terminal", lambda: False)

    assert _install(home, "--provider", "openrouter") == 2

    assert not (home / ".claude.json").exists()
    assert "necesita una clave" in capsys.readouterr().err


def test_custom_needs_a_url_and_accepts_model_overrides(home, monkeypatch, capsys):
    monkeypatch.delenv("LOCAL_DELEGATE_API_KEY", raising=False)
    monkeypatch.setattr(cli, "_has_terminal", lambda: False)

    assert _install(home, "--provider", "custom") == 2
    assert "--base-url" in capsys.readouterr().err

    code = _install(
        home,
        "--provider",
        "custom",
        "--base-url",
        "https://llm.example.org/v1/",
        "--model-code",
        "my-coder",
    )

    assert code == 0
    env = _claude_env(home)
    assert env["LOCAL_DELEGATE_BASE_URL"] == "https://llm.example.org/v1"
    assert env["LOCAL_DELEGATE_MODEL_CODE"] == "my-coder"
    assert "LOCAL_DELEGATE_MODEL_LONG" not in env
    assert "no conoce" in capsys.readouterr().out


def test_model_flag_overrides_the_profile(home, monkeypatch):
    monkeypatch.setenv("LOCAL_DELEGATE_API_KEY", FAKE_KEY)

    assert _install(home, "--provider", "scaleway", "--model-code", "other-model") == 0

    env = _claude_env(home)
    assert env["LOCAL_DELEGATE_MODEL_CODE"] == "other-model"
    assert env["LOCAL_DELEGATE_MODEL_LONG"] == "gemma-4-26b-a4b-it"


def test_http_mode_is_refused(home, monkeypatch, capsys):
    monkeypatch.setenv("LOCAL_DELEGATE_API_KEY", FAKE_KEY)

    assert _install(home, "--provider", "openrouter", "--mcp-mode", "http") == 2
    assert "stdio" in capsys.readouterr().err


def test_catalog_check_reports_missing_models_and_never_blocks(home, monkeypatch, capsys):
    monkeypatch.setenv("LOCAL_DELEGATE_API_KEY", FAKE_KEY)
    monkeypatch.setattr(providers, "catalog_ids", lambda *_a, **_k: {"google/gemma-3-4b-it"})

    assert _install(home, "--provider", "openrouter") == 0

    out = capsys.readouterr().out
    assert "no lista estos modelos" in out
    assert "qwen/qwen3.6-35b-a3b" in out


class _Response:
    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def read(self, _n):
        return b'{"data": [{"id": "a"}, {"id": "b"}]}'


def test_catalog_ids_reads_models_with_an_opener_without_proxies(monkeypatch):
    seen = {}

    class Opener:
        def open(self, request, timeout):
            seen["auth"] = request.get_header("Authorization")
            seen["url"] = request.full_url
            return _Response()

    def build(*handlers):
        seen["handlers"] = handlers
        return Opener()

    monkeypatch.undo()
    monkeypatch.setattr(providers.urllib.request, "build_opener", build)

    assert providers.catalog_ids("https://x.example/v1/", "k") == {"a", "b"}
    assert seen["auth"] == "Bearer k"
    assert seen["url"] == "https://x.example/v1/models"
    assert seen["handlers"] and seen["handlers"][0].proxies == {}


def test_profiles_cover_every_role():
    for name in ("openrouter", "scaleway"):
        assert set(providers.PROFILES[name].models) == set(providers.ROLES)


def test_doctor_warns_that_content_leaves_the_machine(monkeypatch):
    from local_delegate import checks, config

    base = checks.Result(checks.UNKNOWN, "sin turno")
    monkeypatch.setattr(config, "BACKEND_KIND_OVERRIDE", "other")
    monkeypatch.setattr(config, "backend_is_llamaswap", lambda url=None: False)
    monkeypatch.setattr(config, "backend_host", lambda url=None: "openrouter.ai")

    monkeypatch.setattr(config, "provider_preferences", lambda url=None: {"zdr": True})
    kept = checks._with_content_leaves_machine(base)
    assert kept.status == checks.UNKNOWN and "retención cero activa" in kept.detail

    monkeypatch.setattr(config, "provider_preferences", lambda url=None: None)
    warned = checks._with_content_leaves_machine(base)
    assert warned.status == checks.WARN and "no hay garantía" in warned.detail

    monkeypatch.setattr(config, "BACKEND_KIND_OVERRIDE", "auto")
    assert checks._with_content_leaves_machine(base) is base  # sin declarar: como antes


# --- T91: H2 (doctor reads the installed entry), H3/H12 (declared backend kind) ------------------


def test_doctor_reads_the_installed_entry_after_install_provider(home, monkeypatch):
    """H2: `doctor` runs in a shell without the entry's variables, and still warns."""
    from local_delegate import checks, config

    monkeypatch.setenv("LOCAL_DELEGATE_API_KEY", FAKE_KEY)
    assert _install(home, "--provider", "scaleway") == 0
    monkeypatch.setattr(config, "BACKEND_KIND_OVERRIDE", "auto")
    monkeypatch.setattr(config, "BASE_URL", "http://127.0.0.1:9292/v1")
    base = checks.Result(checks.UNKNOWN, "sin turno")

    warned = checks._with_content_leaves_machine(base, checks.Context(home=home))

    assert warned.status == checks.WARN
    assert "no hay garantía" in warned.detail and "api.scaleway.ai" in warned.detail


def test_doctor_reads_the_zero_retention_of_the_installed_openrouter_entry(home, monkeypatch):
    from local_delegate import checks, config

    monkeypatch.setenv("LOCAL_DELEGATE_API_KEY", FAKE_KEY)
    assert _install(home, "--provider", "openrouter") == 0
    monkeypatch.setattr(config, "BACKEND_KIND_OVERRIDE", "auto")
    base = checks.Result(checks.UNKNOWN, "sin turno")

    kept = checks._with_content_leaves_machine(base, checks.Context(home=home))

    assert kept.status == checks.UNKNOWN and "retención cero activa" in kept.detail


def test_doctor_without_a_paid_entry_says_what_it_said(home, monkeypatch):
    from local_delegate import checks, config

    monkeypatch.setattr(config, "BACKEND_KIND_OVERRIDE", "auto")
    base = checks.Result(checks.UNKNOWN, "sin turno")

    assert checks._with_content_leaves_machine(base, checks.Context(home=home)) is base


def test_custom_is_not_marked_as_a_paid_api_unless_declared(home, monkeypatch):
    """H12: `custom` gets no kind (detected by its host) unless `--backend-kind` says it."""
    monkeypatch.delenv("LOCAL_DELEGATE_API_KEY", raising=False)
    monkeypatch.setattr(cli, "_has_terminal", lambda: False)
    url = ["--provider", "custom", "--base-url", "https://llm.example.org/v1"]

    assert _install(home, *url) == 0
    assert "LOCAL_DELEGATE_BACKEND_KIND" not in _claude_env(home)

    assert _install(home, *url, "--backend-kind", "other") == 0
    assert _claude_env(home)["LOCAL_DELEGATE_BACKEND_KIND"] == "other"


def test_backend_kind_llama_swap_is_written_for_a_plain_base_url(home):
    """H3: what `setup --join` passes so a public domain is not a paid API."""
    code = cli.run(
        [
            "install",
            "--home",
            str(home),
            *BASE,
            "--base-url",
            "https://gpu.example.net/v1",
            "--backend-kind",
            "llama-swap",
        ]
    )

    assert code == 0
    env = _claude_env(home)
    assert env["LOCAL_DELEGATE_BACKEND_KIND"] == "llama-swap"
    assert env["LOCAL_DELEGATE_BASE_URL"] == "https://gpu.example.net/v1"


def test_vision_is_qwen36_in_every_provider_profile():
    """H7 (decision 7): `vision` is Qwen3.6 with vision in both catalogs (checked 2026-11-30)."""
    assert providers.PROFILES["openrouter"].models["vision"] == "qwen/qwen3.6-35b-a3b"
    assert providers.PROFILES["scaleway"].models["vision"] == "qwen3.6-35b-a3b"


def test_code_is_inkling_2_mini_where_the_provider_has_it():
    """Decision 7 (T92): `code` on Inkling 2 Mini in OpenRouter, which lists it (checked on
    2026-11-30); Scaleway does not, so its `code` stays on Qwen3.6."""
    assert providers.PROFILES["openrouter"].models["code"] == "thinkingmachines/inkling-2-mini"
    assert providers.PROFILES["scaleway"].models["code"] == "qwen3.6-35b-a3b"
