"""`local-delegate panel`: one code, one browser session, one minute (REQ-010)."""

from __future__ import annotations

import re
import sys
import webbrowser
from pathlib import Path

import child_daemon
import httpx2
import pytest

from local_delegate import cli, config, daemon_client, panel_link, token_source
from local_delegate.web import auth, host_guard

TOKEN = "the-port-token"
BASE = "http://127.0.0.1:9393"


def _client(token: str = TOKEN, duration: int = 3600) -> httpx2.AsyncClient:
    async def app(scope, _receive, send):
        await send({"type": "http.response.start", "status": 200, "headers": []})
        await send({"type": "http.response.body", "body": b"the panel"})

    guarded = host_guard.protect(auth.PortToken(app, token, duration), "127.0.0.1")
    return httpx2.AsyncClient(transport=httpx2.ASGITransport(app=guarded), base_url=BASE)


async def _enter(client, code: str, **headers):
    return await client.post(
        auth.ENTER_PATH, data={"code": code}, headers={"Origin": "null", **headers}
    )


@pytest.mark.anyio
async def test_a_code_starts_one_session_and_only_one():
    code = None
    async with _client() as client:
        assert (await client.get("/")).status_code == 401
        code = auth.enter_code(TOKEN)
        answer = await _enter(client, code)
        assert (answer.status_code, answer.headers["location"]) == (303, "/")
        assert answer.headers["cache-control"] == "no-store"
        assert answer.headers["referrer-policy"] == "no-referrer"
        assert "HttpOnly" in answer.headers["set-cookie"]
        assert (await client.get("/")).text == "the panel"
        client.cookies.clear()
        again = await _enter(client, code)
        assert again.status_code == 403 and "set-cookie" not in again.headers
        # Another one, asked for later, still works.
        assert (await _enter(client, auth.enter_code(TOKEN))).status_code == 303


@pytest.mark.anyio
@pytest.mark.parametrize("kind", ["empty", "text", "other-token", "session", "unsigned", "huge"])
async def test_a_false_code_gets_nothing(kind):
    code = {
        "empty": "",
        "text": "x",
        "other-token": auth.enter_code("another-token"),
        "session": auth.create_session(TOKEN, 60),
        "unsigned": auth.enter_code(TOKEN)[:-64] + "0" * 64,
        "huge": "9" * 5000,
    }[kind]
    async with _client() as client:
        answer = await _enter(client, code)
        assert answer.status_code == 403 and "set-cookie" not in answer.headers


@pytest.mark.anyio
async def test_only_that_route_admits_a_page_without_an_origin():
    async with _client() as client:
        assert (
            await client.post("/api/llamaswap/watch", headers={"Origin": "null"})
        ).status_code == 403
        assert (await client.get(auth.ENTER_PATH)).status_code == 401
        foreign = await _enter(client, auth.enter_code(TOKEN), Origin="http://evil.example")
        assert foreign.status_code == 403
        rebound = await _enter(client, auth.enter_code(TOKEN), Host="evil.example")
        assert rebound.status_code == 421


@pytest.mark.anyio
async def test_with_the_sessions_off_no_cookie_is_given():
    async with _client(duration=0) as client:
        answer = await _enter(client, auth.enter_code(TOKEN))
        assert answer.status_code == 409 and "set-cookie" not in answer.headers


def test_a_code_dies_in_a_minute_and_with_the_daemon():
    codes = auth.EnterCodes(TOKEN, now=1000)
    assert not codes.spend(auth.enter_code(TOKEN, now=999), now=1001)  # from before it started
    assert not codes.spend(auth.enter_code(TOKEN, now=1000), now=1061)
    assert not codes.spend(auth.enter_code(TOKEN, now=1100), now=1010)  # from the future
    code = auth.enter_code(TOKEN, now=1000)
    assert codes.spend(code, now=1059)
    assert not codes.spend(code, now=1059.5)


def test_what_is_kept_of_the_spent_codes_does_not_grow():
    codes = auth.EnterCodes(TOKEN, now=0)
    for second in range(500):
        assert codes.spend(auth.enter_code(TOKEN, now=second), now=second)
    assert len(codes._spent) <= auth.ENTER_SECONDS + 1


# --- The command --------------------------------------------------------------------------------------
@pytest.fixture
def opened(monkeypatch, tmp_path):
    seen: list[str] = []
    monkeypatch.setattr(webbrowser, "open", lambda url: seen.append(url) or True)
    monkeypatch.setattr(config, "LOG_DIR", tmp_path / "data")
    monkeypatch.setattr(config, "WEB_SESSION_SECONDS", 3600)
    monkeypatch.setattr(token_source, "daemon_token", lambda: TOKEN)
    monkeypatch.setattr(daemon_client, "query_daemon", lambda *_a: {"pid": 1})
    return seen


def test_the_command_opens_a_private_page_without_the_token(opened, capsys):
    assert cli.run(["panel"]) == 0
    page = config.LOG_DIR / panel_link.PAGE_NAME
    assert opened == [page.as_uri()]
    text = page.read_text("utf-8")
    code = re.search(r'name="code" value="([^"]+)"', text).group(1)
    said = capsys.readouterr().out
    assert TOKEN not in text + said and code not in said + opened[0]
    assert auth.EnterCodes(TOKEN, now=0).spend(code)
    if sys.platform != "win32":
        assert page.stat().st_mode & 0o777 == 0o600
    assert [entry.name for entry in config.LOG_DIR.iterdir()] == [panel_link.PAGE_NAME]


@pytest.mark.parametrize("broken", ["daemon", "sessions", "token", "disk"])
def test_when_it_cannot_it_says_so_and_opens_nothing(opened, monkeypatch, capsys, broken, tmp_path):
    if broken == "daemon":
        monkeypatch.setattr(daemon_client, "query_daemon", lambda *_a: None)
    elif broken == "sessions":
        monkeypatch.setattr(config, "WEB_SESSION_SECONDS", 0)
    elif broken == "token":
        monkeypatch.setattr(token_source, "daemon_token", lambda: "")
    else:
        blocked = tmp_path / "a-file"
        blocked.write_text("")
        monkeypatch.setattr(config, "LOG_DIR", blocked)
    assert cli.run(["panel"]) == 1
    assert opened == [] and capsys.readouterr().err.strip()


def test_against_a_real_daemon(tmp_path, monkeypatch):
    port = child_daemon.free_port()
    env = child_daemon.environment(tmp_path, LOCAL_DELEGATE_WEB_PORT=str(port))
    env["BROWSER"] = "true"  # whatever opens nothing
    base = f"http://127.0.0.1:{port}"
    with child_daemon.serving(env, "127.0.0.1", port):
        token = Path(env["LOCAL_DELEGATE_LOG_DIR"], "port-token").read_text()
        with httpx2.Client(base_url=base, trust_env=False) as client:
            data = {"code": auth.enter_code(token)}
            answer = client.post(auth.ENTER_PATH, data=data, headers={"Origin": "null"})
            assert answer.status_code == 303
            assert client.get("/api/stats").status_code == 200
            assert client.get("/").status_code == 200
