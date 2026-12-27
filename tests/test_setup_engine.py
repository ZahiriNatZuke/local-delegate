"""`setup --engine` (REQ-011) and `setup` on a terminal (REQ-012)."""

from __future__ import annotations

import io
import json
from pathlib import Path

import pytest
from conftest import make_home

from local_delegate import (
    checks,
    cli,
    daemon_client,
    desktop_config,
    hardware,
    install,
    keychain,
    service,
    setup,
    setup_engine,
    setup_wizard,
    update,
)
from local_delegate.setup_engine import Choices, EngineError

NAME = install.SERVER_NAME


@pytest.fixture
def machine(monkeypatch, tmp_path):
    """A machine of paper: a home with every client, no network, no service and no real program."""
    home = make_home(tmp_path, codex=True, opencode=True, complete=False)
    executable = tmp_path / "bin" / "local-delegate.exe"
    executable.parent.mkdir()
    executable.write_text("")
    done: list[str] = []
    detection = setup.Detection(
        hw=hardware.Hardware(os="windows", ram_gb=32, gpus=()),
        backends={"llama-server": None, "llama-swap": None},
        ports={9393: False, 9292: False},
        recommendation=setup.Recommendation(kind=setup.KIND_LOCAL, tier=16, reasons=()),
    )
    monkeypatch.setattr(setup, "detect", lambda: detection)
    monkeypatch.setattr(setup, "recommend", lambda *_a: detection.recommendation)
    monkeypatch.setattr(hardware, "detect", lambda: detection.hw)
    monkeypatch.setattr(setup, "run_local", lambda opts: done.append(f"models:{opts.tier}") or 0)
    monkeypatch.setattr(daemon_client, "query_daemon", lambda *_a, **_k: None)
    monkeypatch.setattr(daemon_client, "query_backend", lambda *_a, **_k: None)
    monkeypatch.setattr(install, "desktop_executable", lambda _opts: executable)
    monkeypatch.setattr(install, "desktop_unstable_reason", lambda _opts: None)
    monkeypatch.setattr(service, "install", lambda: done.append("service") or 0)
    monkeypatch.setattr(update, "restart_daemon", lambda _opts, **_k: done.append("daemon") or 0)
    monkeypatch.setattr(setup_engine, "_service_registered", lambda _home: False)
    monkeypatch.setattr(checks, "run_all", lambda _ctx, **_k: [])
    return home, done


@pytest.fixture
def real(machine, monkeypatch):
    """The same with the home counted as the real one, so the service has a part too."""
    monkeypatch.setattr(install, "is_simulated_home", lambda _home: False)
    monkeypatch.setattr(install, "_cli_exe", lambda _name: None)
    monkeypatch.setattr(install.sys, "platform", "win32")
    monkeypatch.setattr(
        install, "desktop_config_path", lambda opts: opts.home / "Claude" / desktop_config.FILE_NAME
    )
    return machine


def _files(home: Path) -> dict[str, bytes]:
    return {str(path): path.read_bytes() for path in home.rglob("*") if path.is_file()}


def _apply(approved: dict, home: Path, **kwargs) -> tuple[bool, list[dict]]:
    events: list[dict] = []
    return setup_engine.apply(approved, events.append, home, **kwargs), events


def test_detect_and_plan_change_nothing_and_are_json(machine):
    home, done = machine
    before = _files(home)
    found = json.loads(json.dumps(setup_engine.detect(home)))
    assert {client["id"] for client in found["clients"]} >= {"claude", "codex", "opencode"}
    assert found["suggested"]["service"] is True
    approved = json.loads(
        json.dumps(setup_engine.plan(Choices.from_json(found["suggested"]), home))
    )
    assert approved["steps"] and approved["needs_key"] is False
    assert (_files(home), done) == (before, [])


def test_apply_does_what_was_planned_and_tells_each_step(real):
    home, done = real
    choices = Choices(clients=("claude", "codex", "opencode", "desktop"), service=True)
    approved = json.loads(json.dumps(setup_engine.plan(choices, home)))
    ok, events = _apply(approved, home)
    assert ok, events
    ids = [step["id"] for step in approved["steps"]]
    assert [event["id"] for event in events if event["event"] == "started"] == ids
    assert [event["id"] for event in events if event["event"] == "done"] == ids
    assert events[-1] == {"event": "finished", "ok": True, "failures": 0}
    assert done == ["service", "daemon"]
    assert desktop_config.is_bridge_entry(install.codex_mcp_installed(home))
    assert desktop_config.is_bridge_entry(install.opencode_mcp_installed(home))
    desktop = json.loads((home / "Claude" / desktop_config.FILE_NAME).read_text("utf-8"))
    assert desktop_config.is_bridge_entry(desktop["mcpServers"][NAME])


@pytest.mark.parametrize("change", ["file", "steps", "choices", "version"])
def test_apply_refuses_when_something_changed(machine, monkeypatch, change):
    home, done = machine
    approved = setup_engine.plan(Choices(clients=("codex",)), home)
    if change == "file":
        (home / ".codex" / "config.toml").write_text('model = "x"\n', encoding="utf-8")
    elif change == "steps":
        monkeypatch.setattr(install, "default_python", lambda: "another-python")
        monkeypatch.setattr(setup_engine, "COMPONENTS", ("mcp",))
    elif change == "choices":
        approved["choices"]["service"] = True
    else:
        monkeypatch.setattr(setup_engine, "get_version", lambda: "9.9.9")
    before = _files(home)
    with pytest.raises(EngineError) as error:
        _apply(approved, home)
    assert error.value.code == "changed"
    assert (_files(home), done) == (before, [])


def test_the_sessions_of_claude_code_do_not_spoil_a_plan(machine):
    home, _done = machine
    approved = setup_engine.plan(Choices(clients=("codex",)), home)
    (home / ".claude.json").write_text('{"numStartups": 7}', encoding="utf-8")
    assert _apply(approved, home)[0]


def test_an_essential_step_that_fails_stops_the_rest(real, monkeypatch):
    home, done = real
    monkeypatch.setattr(setup, "run_local", lambda _opts: 1)
    approved = setup_engine.plan(Choices(clients=("codex",), backend="local", service=True), home)
    assert approved["steps"][0]["kind"] == "models" and approved["notes"]
    before = _files(home)
    ok, events = _apply(approved, home)
    assert not ok and done == []
    kinds = [event["event"] for event in events]
    assert kinds[:2] == ["started", "failed"] and set(kinds[2:-1]) == {"skipped"}
    assert _files(home) == before


def test_a_step_that_fails_does_not_stop_the_other_clients(machine, monkeypatch):
    home, _done = machine
    monkeypatch.setattr(install, "_register_opencode_mcp", lambda *_a: 1 / 0)
    ok, events = _apply(setup_engine.plan(Choices(clients=("codex", "opencode")), home), home)
    assert not ok and events[-1]["failures"] == 1
    assert install.codex_mcp_installed(home)


# --- The backend ----------------------------------------------------------------------------------
def test_keeping_the_backend_of_another_machine_does_not_lose_it(machine):
    home, _done = machine
    env = {
        "LOCAL_DELEGATE_BASE_URL": "https://pc.example/v1",
        "LOCAL_DELEGATE_BACKEND_KIND": "llama-swap",
        "LOCAL_DELEGATE_AUTOSTART": "0",
    }
    entry = {"type": "stdio", "command": "uvx", "args": [], "env": env}
    (home / ".claude.json").write_text(json.dumps({"mcpServers": {NAME: entry}}), encoding="utf-8")
    found = setup_engine.detect(home)
    assert found["backend"]["elsewhere"] and found["suggested"]["service"] is False
    choices = Choices(clients=("claude", "codex"), service=True)
    approved = setup_engine.plan(choices, home)
    assert len(approved["notes"]) == 1  # the service would not use that backend
    assert _apply(approved, home)[0]
    assert install.codex_mcp_installed(home)["env"] == env
    assert setup_engine._entries(home)["claude"]["env"] == env


@pytest.mark.parametrize("backend", ["remote", "provider"])
def test_a_key_is_asked_for_kept_in_the_store_and_never_shown(
    real, monkeypatch, credential_store_memory, backend
):
    home, _done = real
    secret = "the-key-of-the-backend"
    url = "https://pc.example/v1"
    monkeypatch.setattr(setup, "pair_check", lambda *_a: None)
    extra = {"url": url} if backend == "remote" else {"provider": "openrouter"}
    choices = Choices(clients=("codex",), backend=backend, **extra)
    approved = setup_engine.plan(choices, home)
    assert approved["needs_key"]
    with pytest.raises(EngineError) as error:
        _apply(approved, home)
    assert error.value.code == "no_key" and credential_store_memory.values == {}
    ok, events = _apply(approved, home, key=secret)
    assert ok, events
    ids = [event["id"] for event in events if event["event"] == "started"]
    assert ids == [step["id"] for step in approved["steps"]]
    assert secret in credential_store_memory.values.values()
    assert secret not in json.dumps([approved, events])
    assert all(secret.encode() not in data for data in _files(home).values())
    assert keychain.bound_key(install.codex_mcp_installed(home)["env"]["LOCAL_DELEGATE_BASE_URL"])


def test_the_key_can_come_from_a_variable(real, monkeypatch, credential_store_memory):
    home, _done = real
    monkeypatch.setattr(setup, "pair_check", lambda *_a: None)
    monkeypatch.setenv("MY_KEY", "from-the-variable")
    choices = Choices(
        clients=("codex",), backend="remote", url="https://pc.example", key_env="MY_KEY"
    )
    assert _apply(setup_engine.plan(choices, home), home)[0]
    assert "from-the-variable" in credential_store_memory.values.values()


@pytest.mark.parametrize(
    "extra",
    [
        {"LOCAL_DELEGATE_REMOTE_WEB_TOKEN": "a-secret"},
        {"LOCAL_DELEGATE_API_KEY": "a-secret"},
        {"LOCAL_DELEGATE_BASE_URL": "https://me:a-secret@pc.example/v1"},
    ],
)
def test_a_secret_written_in_an_entry_is_neither_shown_nor_copied_nor_lost(machine, extra):
    home, _done = machine
    env = {"LOCAL_DELEGATE_BASE_URL": "https://pc.example/v1", **extra}
    entry = {"type": "stdio", "command": "uvx", "args": [], "env": env}
    (home / ".claude.json").write_text(json.dumps({"mcpServers": {NAME: entry}}), encoding="utf-8")
    before = _files(home)
    assert "a-secret" not in json.dumps(setup_engine.detect(home))
    with pytest.raises(EngineError) as error:
        setup_engine.plan(Choices(clients=("claude", "codex")), home)
    assert error.value.code == "secret_in_entry" and "a-secret" not in str(error.value)
    assert _files(home) == before
    # And for whoever gets there by another way: not on the screen and not in an argument.
    assert install.has_literal_token(entry)
    assert "a-secret" not in json.dumps(install._without_secrets(entry))
    reference = {"env": {"LOCAL_DELEGATE_API_KEY": "${LOCAL_DELEGATE_API_KEY}"}}
    assert not install.has_literal_token(reference)


def test_a_codex_entry_written_by_hand_is_left_alone(machine):
    home, _done = machine
    path = home / ".codex" / "config.toml"
    text = f'[mcp_servers.{NAME}]\nurl = "http://127.0.0.1:1/mcp"\n'
    path.write_text(text, encoding="utf-8")
    approved = setup_engine.plan(Choices(clients=("codex",)), home)
    assert approved["notes"] and _apply(approved, home)[0]
    assert path.read_text("utf-8") == text
    replacing = setup_engine.plan(Choices(clients=("codex",), replace_codex=True), home)
    assert _apply(replacing, home)[0]
    assert install.TOML_BEGIN in path.read_text("utf-8")


@pytest.mark.parametrize(
    ("data", "code"),
    [
        ([], "bad_choices"),
        ({"clients": ["vim"]}, "bad_choices"),
        ({"clients": "codex"}, "bad_choices"),
        ({"clients": [["codex"]]}, "bad_choices"),
        ({"clients": ["codex"], "service": 1}, "bad_choices"),
        ({"clients": ["codex"], "tier": True}, "bad_choices"),
        ({"clients": ["codex"], "backend": "cloud"}, "bad_choices"),
        ({"clients": ["codex"], "api_key": "x"}, "bad_choices"),
        ({}, "nothing"),
        ({"backend": "remote", "clients": ["codex"], "url": "http://pc.example"}, "bad_url"),
        ({"backend": "provider", "clients": ["codex"], "provider": "nobody"}, "bad_provider"),
    ],
)
def test_choices_that_make_no_sense_are_refused(machine, data, code):
    home, _done = machine
    with pytest.raises(EngineError) as error:
        setup_engine.plan(Choices.from_json(data), home)
    assert error.value.code == code


# --- By the command ---------------------------------------------------------------------------------
def _engine(verb: str, given: object = "") -> tuple[int, list[dict], str]:
    sink, log = io.StringIO(), io.StringIO()
    text = given if isinstance(given, str) else json.dumps(given)
    code = setup_engine.run(verb, io.StringIO(text), sink, log)
    return code, [json.loads(line) for line in sink.getvalue().splitlines()], log.getvalue()


def test_the_command_speaks_only_json(machine, monkeypatch):
    home, _done = machine
    monkeypatch.setattr(Path, "home", classmethod(lambda _cls: home))
    monkeypatch.setattr(install, "is_simulated_home", lambda _home: True)
    assert _engine("detect")[0] == 0
    code, (approved,), _log = _engine("plan", {"clients": ["codex"]})
    assert code == 0

    def noisy(*_a):
        print("not json")
        return "written"

    monkeypatch.setattr(install, "upsert_codex_mcp", noisy)
    code, events, log = _engine("apply", approved)
    assert code == 0 and events[-1]["ok"] and "not json" in log
    assert _engine("apply", approved)[0] == setup_engine.EXIT_CHANGED
    assert _engine("plan", "{")[1][0]["code"] == "bad_json"
    assert _engine("apply", {"schema": 99})[0] == 2
    code, (answer,), _log = _engine("verify")
    assert code == 0 and answer["ok"] is True


# --- The questions ------------------------------------------------------------------------------------
class Person:
    """Answers in order and remembers what it was asked and told."""

    def __init__(self, *answers: str, secret: str = "") -> None:
        self.answers, self.secret = list(answers), secret
        self.asked: list[str] = []
        self.told: list[str] = []

    def ask(self, question: str) -> str:
        self.asked.append(question)
        if not self.answers:
            raise EOFError
        return self.answers.pop(0)

    def run(self, home: Path) -> int:
        wizard = setup_wizard.Wizard(
            home, ask=self.ask, ask_secret=lambda _q: self.secret, say=self.told.append
        )
        return wizard.run()


def test_four_times_enter_sets_up_everything(real):
    home, done = real
    (home / "Claude").mkdir()
    person = Person("", "", "", "")
    assert person.run(home) == 0, person.told
    assert len(person.asked) == 4
    assert done == ["models:16", "service", "daemon"]
    assert desktop_config.is_bridge_entry(install.codex_mcp_installed(home))


def test_a_service_already_there_is_not_asked_about(real, monkeypatch):
    home, done = real
    monkeypatch.setattr(setup_engine, "_service_registered", lambda _home: True)
    person = Person("", "", "")
    assert person.run(home) == 0
    assert len(person.asked) == 3 and done == ["models:16", "daemon"]


def test_only_the_chosen_client_is_set_up(machine):
    home, _done = machine
    ids = [client["id"] for client in setup_engine.detect(home)["clients"] if client["present"]]
    # The last option of the backend is «I will take care of it».
    person = Person(str(ids.index("codex") + 1), "4", "n", "")
    assert person.run(home) == 0, person.told
    assert install.codex_mcp_installed(home) and not install.opencode_mcp_installed(home)


@pytest.mark.parametrize("answers", [("", "", "", "n"), ("",), ("what", "what", "what")])
def test_saying_no_leaving_or_not_answering_writes_nothing(real, answers):
    home, done = real
    before = _files(home)
    assert Person(*answers).run(home) == 1
    assert (_files(home), done) == (before, [])


def test_another_machine_with_its_key(real, monkeypatch, credential_store_memory):
    home, done = real
    monkeypatch.setattr(setup, "pair_check", lambda *_a: None)
    person = Person("", "http://insecure.example", "https://pc.example", "", secret="the-key")
    assert person.run(home) == 0, person.told
    env = install.codex_mcp_installed(home)["env"]
    assert env["LOCAL_DELEGATE_BASE_URL"] == "https://pc.example/v1"
    # The address that was refused is asked for again; with the key, the limit is four.
    assert (
        len(person.asked) == 4
        and done == []
        and "the-key" in credential_store_memory.values.values()
    )
    assert "the-key" not in "".join(map(str, person.told))


def test_a_provider_is_one_question_too(real, credential_store_memory):
    home, _done = real
    person = Person("", "2", "", secret="the-key")
    assert person.run(home) == 0, person.told
    assert len(person.asked) + 1 == 4  # the key is the fourth
    env = install.codex_mcp_installed(home)["env"]
    assert env["LOCAL_DELEGATE_BASE_URL"].startswith("https://openrouter.ai/")


def test_the_backend_the_service_already_uses_goes_first(real, monkeypatch):
    """With entries by HTTP only the daemon knows it: downloading models would be for nothing."""
    home, done = real
    answer = {"available": True, "base_url": "https://pc.example/v1"}
    monkeypatch.setattr(daemon_client, "query_backend", lambda *_a, **_k: answer)
    person = Person("", "", "", "")
    assert person.run(home) == 0
    assert any("https://pc.example/v1" in str(line) for line in person.told)
    assert done == ["service", "daemon"]


def test_without_clients_it_says_so(machine, monkeypatch, tmp_path):
    empty = tmp_path / "empty"
    empty.mkdir()
    monkeypatch.setattr(install.sys, "platform", "linux")
    person = Person()
    assert person.run(empty) == 1 and person.asked == [] and person.told


@pytest.mark.parametrize(("terminal", "wizard"), [(True, True), (False, False)])
def test_only_a_terminal_is_asked(machine, monkeypatch, capsys, terminal, wizard):
    ran = []
    monkeypatch.setattr(cli, "_talks_to_a_person", lambda: terminal)
    monkeypatch.setattr(setup_wizard.Wizard, "run", lambda _self: ran.append(1) or 0)
    assert cli.run(["setup"]) == 0
    assert bool(ran) is wizard
    assert cli.run(["setup", "--detect"]) == 0
    assert len(ran) == int(wizard)
    assert capsys.readouterr().out
