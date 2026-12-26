"""The policy decision of the extensions (REQ-019): `extensions.decide` and its use in the server.

It fails closed, so each case that blocks has next to it the same case without its cause, which
passes: a test that only saw blocks would not tell a policy from a broken evaluation.
"""

from __future__ import annotations

import importlib
import importlib.metadata
import os
import threading
from pathlib import Path

import pytest

from local_delegate import cancellation, clients, config, extensions, i18n, server

FIXTURES = Path(__file__).parent / "fixtures" / "extensions"
LOCAL = "http://127.0.0.1:9292/v1"
OWN_PUBLIC = "https://models.example.com/v1"
PAID = "https://openrouter.ai/api/v1"


def _entry(name: str, module: str) -> importlib.metadata.EntryPoint:
    return importlib.metadata.EntryPoint(name, f"{module}:register", extensions.GROUP)


POLICY = _entry("policy", "policy_extension")
RAISING = _entry("raising", "raising_extension")


class Inline:
    dist = None

    def __init__(self, name, register):
        self.name, self.value, self._register = name, name, register

    def load(self):
        return self._register


@pytest.fixture
def install(monkeypatch):
    """`install(entry, ..., name=register)`: those extensions and no others."""
    monkeypatch.syspath_prepend(str(FIXTURES))

    def install_these(*entries, **registers):
        found = [*entries, *(Inline(n, r) for n, r in registers.items())]
        monkeypatch.setattr(
            extensions, "_entry_points", lambda: sorted(found, key=lambda e: e.name)
        )
        extensions.reset()
        return extensions.load()

    yield install_these
    extensions.reset()


@pytest.fixture
def team(install):
    install(POLICY)
    module = importlib.import_module("policy_extension")
    module.clear()
    return module


def _write_policy(folder: Path, mode: str = "enforce", **rules: str) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    file = folder / extensions.POLICY_FILENAME
    body = "".join(f'"{glob}" = "{action}"\n' for glob, action in rules.items())
    file.write_text(f'mode = "{mode}"\n[rules]\n{body}', encoding="utf-8")
    return file


def _file(path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("top secret content", encoding="utf-8")
    return path


def _decide(path, tool="local_summarize"):
    return extensions.decide(path, tool=tool, origin="mcp")


def _outcome(decision) -> tuple[str, str]:
    return decision.action, decision.mode


def _link(link: Path, target: Path) -> None:
    link.parent.mkdir(parents=True, exist_ok=True)
    try:
        link.symlink_to(target, target_is_directory=target.is_dir())
    except OSError:
        pytest.skip("symlinks need a privilege here")


def _backend(monkeypatch, url: str, *, kind: str = "auto", origin: str = "auto") -> None:
    monkeypatch.setattr(config, "BASE_URL", url)
    monkeypatch.setattr(config, "BACKEND_KIND_OVERRIDE", kind)
    monkeypatch.setattr(config, "BACKEND_ORIGIN_OVERRIDE", origin)


# --- The cheap way out --------------------------------------------------------------------------


def test_without_a_policy_file_nothing_is_loaded(tmp_path, monkeypatch):
    def fail():
        raise AssertionError("loaded")

    monkeypatch.setattr(extensions, "load", fail)
    target = _file(tmp_path / "a.txt")
    decision = _decide(target)
    assert _outcome(decision) == ("allow", "report") and decision.rule is None
    # Control: with a policy file it does load, and that failure blocks.
    _write_policy(tmp_path)
    assert _outcome(_decide(target)) == ("block", "enforce")


def test_a_path_without_a_policy_costs_a_few_stat_calls(tmp_path, monkeypatch):
    looked = []
    present = extensions._present
    monkeypatch.setattr(extensions, "_present", lambda p: looked.append(p) or present(p))
    target = tmp_path / "a" / "b" / "c.txt"
    _decide(target)
    # At most one per ancestor of the written path and of the real one.
    assert 0 < len(looked) <= 2 * (len(target.parts) + 1)


# --- Combining ----------------------------------------------------------------------------------

MODES_BY_ACTION = [(a, m) for a in extensions.ACTIONS for m in extensions.MODES]


@pytest.mark.parametrize("low", MODES_BY_ACTION)
@pytest.mark.parametrize("top", MODES_BY_ACTION)
def test_the_mode_counts_first_and_then_the_action(team, tmp_path, top, low):
    """Whatever the folder of each: the file below neither loosens nor hides the one above."""
    _write_policy(tmp_path, top[1], **{"*": top[0]})
    _write_policy(tmp_path / "sub", low[1], **{"*": low[0]})
    pairs = {top, low}
    enforced = {p for p in pairs if p[1] == "enforce"} or pairs
    strength = {"allow": 0, "local_only": 1, "block": 2}
    expected = max(enforced, key=lambda p: strength[p[0]])
    assert _outcome(_decide(tmp_path / "sub" / "x.txt")) == expected


def test_a_report_file_below_does_not_relax_an_enforce_one(team, tmp_path):
    top = _write_policy(tmp_path, "enforce", **{"sub/*": "local_only"})
    _write_policy(tmp_path / "sub", "report", **{"*": "block"})
    decision = _decide(tmp_path / "sub" / "x.txt")
    assert decision == extensions.PolicyDecision("local_only", "enforce", "sub/*", str(top))
    # Control: out of the rule of the one above, the one below decides.
    top.write_text('mode = "enforce"\n', encoding="utf-8")
    assert _outcome(_decide(tmp_path / "sub" / "x.txt")) == ("block", "report")


def test_every_provider_is_asked_and_the_strictest_wins(install, tmp_path):
    def answer(action):
        return lambda r: r.add_policy_provider(
            lambda path, file: extensions.PolicyDecision(action, "enforce", action)
        )

    _write_policy(tmp_path)
    install(a=answer("allow"), b=answer("local_only"))
    assert _decide(tmp_path / "x").action == "local_only"
    install(a=answer("allow"), b=answer("allow"))
    assert _decide(tmp_path / "x").action == "allow"


# --- Links --------------------------------------------------------------------------------------


def test_a_link_that_leaves_the_repo_stays_under_its_policy(team, tmp_path):
    outside = _file(tmp_path / "outside" / "a.txt")
    _write_policy(tmp_path / "repo", **{"secrets/*": "block"})
    _link(tmp_path / "repo" / "secrets" / "a.txt", outside)
    assert _outcome(_decide(tmp_path / "repo" / "secrets" / "a.txt")) == ("block", "enforce")
    assert _decide(outside).action == "allow"


def test_a_link_from_outside_is_under_the_policy_of_the_real_file(team, tmp_path):
    secret = _file(tmp_path / "repo" / "secrets" / "a.txt")
    _write_policy(tmp_path / "repo", **{"secrets/*": "block"})
    _link(tmp_path / "outside" / "b.txt", secret)
    assert _outcome(_decide(tmp_path / "outside" / "b.txt")) == ("block", "enforce")


def test_a_link_inside_the_repo_is_asked_by_both_names(team, tmp_path):
    """The same policy file governs both, and only the real name matches the rule."""
    secret = _file(tmp_path / "secrets" / "a.txt")
    _write_policy(tmp_path, **{"secrets/*": "block"})
    _link(tmp_path / "docs" / "innocent.txt", secret)
    assert _outcome(_decide(tmp_path / "docs" / "innocent.txt")) == ("block", "enforce")
    assert _decide(_file(tmp_path / "docs" / "plain.txt")).action == "allow"


def test_both_names_are_asked_without_a_real_link(team, tmp_path, monkeypatch):
    """The two above need a privilege on Windows; this one runs everywhere."""
    _write_policy(tmp_path, **{"secrets/*": "block"})
    link = tmp_path / "docs" / "innocent.txt"
    assert _decide(link).action == "allow"
    real = {str(link): str(tmp_path / "secrets" / "a.txt")}
    monkeypatch.setattr(extensions.os.path, "realpath", lambda p: real.get(str(p), str(p)))
    assert _outcome(_decide(link)) == ("block", "enforce")


# --- Fail closed --------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("content", "cause"),
    [
        (b'mode = "enforce"\n[rules\n', "invalid_toml, line 2"),
        (b'mode = "enforce"\nsecret_word = \n', "invalid_toml, line 2"),
        (b'mode = "enforce"\n\n# \xff\n', "not_utf8, line 3"),
        (b"#" * (extensions._MAX_POLICY_BYTES + 1), "too_large"),
    ],
)
@pytest.mark.parametrize("provider", [True, False])
def test_a_policy_file_that_is_not_readable_blocks(install, tmp_path, content, cause, provider):
    """Always, also with nobody to evaluate it, and the cause has the line but not the text."""
    install(*[POLICY] * provider)
    file = _write_policy(tmp_path)
    assert _decide(tmp_path / "x").action == "allow"
    file.write_bytes(content)
    decision = _decide(tmp_path / "x")
    assert _outcome(decision) == ("block", "enforce")
    assert decision.rule == f"unreadable_policy_file ({cause})" and decision.source == str(file)
    assert "secret_word" not in decision.rule


def test_a_policy_file_that_cannot_be_opened_blocks(team, tmp_path, monkeypatch):
    _write_policy(tmp_path)
    assert _decide(tmp_path / "x").action == "allow"

    def denied(*_args, **_kwargs):
        raise PermissionError("no")

    monkeypatch.setattr(extensions, "open", denied, raising=False)
    decision = _decide(tmp_path / "x")
    assert _outcome(decision) == ("block", "enforce") and "PermissionError" in decision.rule


def test_a_folder_with_the_name_of_a_policy_file_blocks(team, tmp_path):
    (tmp_path / extensions.POLICY_FILENAME).mkdir()
    assert "not_a_regular_file" in _decide(tmp_path / "x").rule


def test_a_policy_file_with_a_byte_order_mark_is_readable(install, tmp_path):
    install(p=lambda r: r.add_policy_provider(lambda path, file: None))
    file = _write_policy(tmp_path)
    file.write_bytes(b"\xef\xbb\xbf" + file.read_bytes())
    assert _decide(tmp_path / "x").action == "allow"


def _raise(error):
    def provide(_path, _file):
        raise error

    return provide


@pytest.mark.parametrize(
    ("provide", "cause"),
    [
        (_raise(ValueError("private detail")), "ValueError"),
        (_raise(SystemExit(0)), "SystemExit"),
        (_raise(extensions.Denied("bad mode, line 3")), "bad mode, line 3"),
        (lambda path, file: "allow", "TypeError"),
        (lambda path, file: extensions.PolicyDecision("allow", "loose"), "ValueError"),
        (lambda path, file: extensions.PolicyDecision("allow", "enforce", 7), "TypeError"),
    ],
)
def test_a_provider_that_fails_blocks(install, tmp_path, provide, cause):
    file = _write_policy(tmp_path / "repo")
    loaded = install(POLICY, wrong=lambda r: r.add_policy_provider(provide))
    decision = _decide(tmp_path / "repo" / "x")
    assert _outcome(decision) == ("block", "enforce") and decision.source == str(file)
    assert decision.rule == f"provider_failed (wrong: {cause})"
    assert loaded.failure_rows()[0]["hook"] == "policy_provider"
    # Controls: out of the policy it is not asked, and without it the healthy one lets it through.
    assert _decide(tmp_path / "x").action == "allow"
    install(POLICY)
    assert _decide(tmp_path / "repo" / "x").action == "allow"


def test_an_extension_that_did_not_load_blocks(install, tmp_path):
    install(POLICY, RAISING)
    _write_policy(tmp_path / "repo")
    decision = _decide(tmp_path / "repo" / "x")
    assert _outcome(decision) == ("block", "enforce")
    assert decision.rule == "extension_not_loaded (raising)"
    assert _decide(tmp_path / "x").action == "allow"
    install(POLICY)
    assert _decide(tmp_path / "repo" / "x").action == "allow"


@pytest.mark.parametrize("broken", ["_check_policy_file", "load"])
def test_any_other_failure_of_the_evaluation_blocks(team, tmp_path, monkeypatch, broken):
    _write_policy(tmp_path)
    assert _decide(tmp_path / "x").action == "allow"

    def fail(*_args):
        raise RecursionError

    monkeypatch.setattr(extensions, broken, fail)
    assert _outcome(_decide(tmp_path / "x")) == ("block", "enforce")


def test_a_path_that_cannot_be_evaluated_blocks(install):
    install()
    decision = _decide("a\0b")
    assert _outcome(decision) == ("block", "enforce") and decision.source is None


# --- No provider --------------------------------------------------------------------------------


@pytest.mark.parametrize("folder", ["LOCAL_DELEGATE_LOG_DIR", "default"])
def test_a_policy_nobody_evaluates_blocks_only_with_the_marker(
    install, tmp_path, monkeypatch, folder
):
    from local_delegate import read_switch

    data = tmp_path / "data"
    monkeypatch.setenv("LOCAL_DELEGATE_LOG_DIR", str(data / "log"))
    monkeypatch.setattr(read_switch, "data_dir", lambda environ=None: data / "default")
    install()
    file = _write_policy(tmp_path / "repo")
    decision = _decide(tmp_path / "repo" / "x")
    assert decision.action == "allow" and not extensions.policy_required()
    # The warning: what the caller looks at, and the file.
    assert decision.rule == extensions.RULE_NO_PROVIDER and decision.source == str(file)

    marker = data / ("default" if folder == "default" else "log")
    marker.mkdir(parents=True)
    (marker / extensions.POLICY_REQUIRED_FILENAME).touch()
    assert extensions.policy_required()
    assert _outcome(_decide(tmp_path / "repo" / "x")) == ("block", "enforce")
    assert _decide(tmp_path / "x").action == "allow"
    # With a provider the marker changes nothing.
    install(POLICY)
    assert _decide(tmp_path / "repo" / "x").action == "allow"


# --- The event ----------------------------------------------------------------------------------


@pytest.mark.parametrize(("action", "mode"), MODES_BY_ACTION)
def test_a_decision_other_than_allow_is_emitted_without_content(team, tmp_path, action, mode):
    file = _write_policy(tmp_path, mode, **{"*.txt": action})
    target = _file(tmp_path / "a.txt")
    _decide(target)
    if action == "allow":
        assert team.events == []
        return
    [event] = team.events
    written = event.pop("ts")
    assert written
    assert event == {
        "event": "policy",
        "path": str(target),
        "tool": "local_summarize",
        "origin": "mcp",
        "action": action,
        "mode": mode,
        "rule": "*.txt",
        "policy_file": str(file),
    }


@pytest.mark.parametrize(
    ("mode", "error", "expected"),
    [
        ("enforce", extensions.Denied("disk full"), "block"),
        ("report", extensions.Denied("disk full"), "local_only"),
        ("enforce", RuntimeError("a bug"), "local_only"),
        ("enforce", None, "local_only"),
    ],
)
def test_a_sink_that_denies_blocks_in_enforce(install, tmp_path, mode, error, expected):
    def sink(_event):
        if error:
            raise error

    install(POLICY, audit=lambda r: r.add_event_sink(sink))
    _write_policy(tmp_path, mode, **{"*": "local_only"})
    decision = _decide(tmp_path / "x")
    assert _outcome(decision) == (expected, mode)
    assert ("disk full" in decision.rule) is (expected == "block")


# --- The server ---------------------------------------------------------------------------------

BACKENDS = {
    # What `auto` finds out from the host is not a declaration: it may be a proxy to a paid API.
    "undeclared_loopback": (LOCAL, "auto", "auto", False),
    "undeclared_tailnet": ("http://pc.tail1.ts.net:9292/v1", "auto", "auto", False),
    "undeclared_private": ("http://192.168.1.5:9292/v1", "auto", "auto", False),
    "undeclared_name": ("http://proxy:9292/v1", "auto", "auto", False),
    "declared_tailnet": ("http://pc.tail1.ts.net:9292/v1", "llama-swap", "auto", True),
    "declared_loopback": (LOCAL, "llama-swap", "auto", True),
    "loopback_said_local": (LOCAL, "auto", "local", True),
    "declared_remote": (LOCAL, "llama-swap", "remote", False),
    "own_public": (OWN_PUBLIC, "llama-swap", "auto", True),
    "undeclared_public": (OWN_PUBLIC, "auto", "auto", False),
    "paid": (PAID, "auto", "auto", False),
    "paid_said_local": (PAID, "auto", "local", False),
    "loopback_proxy": (LOCAL, "other", "auto", False),
    "loopback_engine": (LOCAL, "other", "local", True),
}


@pytest.mark.parametrize("backend", BACKENDS)
@pytest.mark.parametrize(("action", "mode"), MODES_BY_ACTION)
def test_check_path_by_action_mode_and_backend(team, tmp_path, monkeypatch, action, mode, backend):
    url, kind, origin, own = BACKENDS[backend]
    _backend(monkeypatch, url, kind=kind, origin=origin)
    file = _write_policy(tmp_path, mode, **{"*.txt": action})
    target = str(_file(tmp_path / "a.txt"))
    denied = mode == "enforce" and (action == "block" or (action == "local_only" and not own))
    for read in (
        lambda: server._check_path(target, server.path_guard.READ),
        lambda: server._read_input(None, target, 100),
        lambda: server._probe_len(None, target),
    ):
        if not denied:
            read()
            continue
        with pytest.raises(server.InputError) as error:
            read()
        assert "*.txt" in str(error.value) and str(file) in str(error.value)
        assert "top secret" not in str(error.value)
    # `report` leaves its event all the same.
    assert bool(team.events) is (action != "allow")


@pytest.mark.parametrize("lang", ["es", "en"])
@pytest.mark.parametrize("key", ["block", "local_only"])
def test_the_messages_exist_in_both_languages(lang, key):
    text = i18n.t(f"extensions.policy.{key}", lang=lang, source="S", rule="R", path="P")
    assert all(part in text for part in "SRP") and "extensions.policy" not in text


def _tool(name: str):
    return next(t.fn for t in server.mcp._tool_manager.list_tools() if t.name == name)


@pytest.fixture
def no_backend(monkeypatch):
    """Fails the test if a tool gets as far as asking the model."""
    asked = []
    monkeypatch.setattr(server, "_post_chat", lambda *a, **k: asked.append(a))
    yield
    assert asked == []


READERS = {
    "local_summarize": {},
    "local_extract": {"fields": ["a"]},
    "local_lint_summary": {},
    "local_commit_msg": {},
    "local_translate": {"target_lang": "en"},
    "local_explain_code": {},
    "local_describe_image": {},
}


def test_the_list_of_readers_is_complete():
    with_path = {
        t.name
        for t in server.mcp._tool_manager.list_tools()
        if "path" in t.parameters["properties"]
    }
    assert with_path == set(READERS)


@pytest.mark.parametrize("name", READERS)
def test_every_tool_that_reads_a_path_is_blocked(team, tmp_path, no_backend, name):
    _write_policy(tmp_path, **{"*": "block"})
    target = str(_file(tmp_path / "a.png"))
    with pytest.raises(server.InputError):
        _tool(name)(path=target, **READERS[name])
    # Asked once per call, so audited once.
    assert [(e["event"], e["tool"]) for e in team.events] == [("policy", name)]


@pytest.mark.parametrize("name", READERS)
def test_a_broken_extension_blocks_every_tool_over_stdio(install, tmp_path, no_backend, name):
    """There is no port to ask for a credential there, and no guard or sink left."""
    assert not install(RAISING).watches_calls
    _write_policy(tmp_path / "repo")
    target = str(_file(tmp_path / "repo" / "a.png"))
    try:
        answer = _tool(name)(path=target, **READERS[name])
    except server.InputError as exc:
        answer = f"{server.ERROR_PREFIX}{exc}"  # what `local_describe_image` already returns
    assert answer.startswith(server.ERROR_PREFIX) and "extension_not_loaded (raising)" in answer
    # Control: with no policy file above, the check lets the path through.
    server._check_path(str(_file(tmp_path / "a.png")), server.path_guard.READ)


# --- The intent of the guards -------------------------------------------------------------------


@pytest.fixture
def body(monkeypatch):
    """`body(fn)`: `local_summarize` with the wrappers of the import around `fn`."""

    def wrap(fn, name="local_summarize"):
        inner = server._with_coalescing(name, server._with_event_sinks(name, fn))
        return server._with_call_guards(name, inner)

    return wrap


def test_the_intent_has_the_decision_of_its_path(team, tmp_path, monkeypatch, body):
    _backend(monkeypatch, LOCAL, kind="llama-swap")
    file = _write_policy(tmp_path, **{"a.txt": "local_only"})
    target = str(_file(tmp_path / "a.txt"))
    tool = body(lambda text=None, path=None: server._read_input(text, path, 100)[0])
    assert tool(path=target) == "top secret content"
    assert team.intents[-1]["policy"] == extensions.PolicyDecision(
        "local_only", "enforce", "a.txt", str(file)
    )
    # The read used the decision of the guard: one event, not one per check.
    assert [e["event"] for e in team.events] == ["policy", "call"]
    tool(path=str(_file(tmp_path / "b.txt")))
    assert team.intents[-1]["policy"].action == "allow"
    tool(text="hi")
    assert team.intents[-1]["policy"] is None and "target" not in team.intents[-1]


def test_another_path_than_the_one_decided_is_decided_too(team, tmp_path, body):
    _write_policy(tmp_path, **{"a.txt": "block"})
    secret = str(_file(tmp_path / "a.txt"))
    plain = str(_file(tmp_path / "b.txt"))
    assert body(lambda path: server._read_input(None, path, 100)[0])(path=plain)
    with pytest.raises(server.InputError):
        body(lambda path: server._read_input(None, secret, 100)[0])(path=plain)


def test_a_guard_can_refuse_the_target_before_it_is_written(install, tmp_path, no_backend):
    seen = []

    def guard(intent):
        seen.append(intent)
        raise extensions.Denied("not there")

    install(strict=lambda r: r.add_call_guard(guard))
    target = tmp_path / "out.py"
    with pytest.raises(server.CallRefused):
        _tool("local_boilerplate")(spec="s", language="python", target=str(target))
    assert seen[0]["target"] == str(target) and seen[0]["path"] is None
    assert seen[0]["policy"] is None and not target.exists()


def test_who_joins_the_work_of_another_is_checked_too(install, tmp_path, monkeypatch, body):
    """The audit refuses the event of one of the two callers: that one gets nothing, although the
    work it would have shared was allowed."""
    _backend(monkeypatch, LOCAL, kind="llama-swap")

    def sink(event):
        if event["event"] == "policy" and clients.current_user() == "ben":
            raise extensions.Denied("no audit for ben")

    install(POLICY, audit=lambda r: r.add_event_sink(sink))
    _write_policy(tmp_path, **{"*": "local_only"})
    target = str(_file(tmp_path / "a.txt"))
    running, release = threading.Event(), threading.Event()

    def work(path):
        running.set()
        release.wait(10)
        return server._read_input(None, path, 100)[0]

    tool, results = body(work), {}

    def call(user):
        clients._CURRENT_IDENTITY.set(extensions.Identity(user, "user"))
        cancellation._CURRENT.set(cancellation.Token())
        try:
            results[user] = tool(path=target)
        except Exception as exc:
            results[user] = exc

    ana = threading.Thread(target=call, args=("ana",))
    ben = threading.Thread(target=call, args=("ben",))
    ana.start()
    assert running.wait(10)
    ben.start()
    ben.join(1)
    release.set()
    ana.join(10)
    ben.join(10)
    assert results["ana"] == "top secret content"
    assert isinstance(results["ben"], server.InputError), results["ben"]


def test_a_relative_path_is_decided_from_the_working_directory(team, tmp_path, monkeypatch):
    _write_policy(tmp_path, **{"a.txt": "block"})
    monkeypatch.chdir(tmp_path)
    assert _decide("a.txt").action == "block"
    assert _decide(os.path.join("sub", "..", "b.txt")).action == "allow"
