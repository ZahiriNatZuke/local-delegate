"""Defectos del panel, los hooks y el mod (SDD `puesta-al-dia-board-2026-11`, T10; REQ-016, REQ-017).

Lo del panel y los hooks se prueba en proceso. Lo del mod es JavaScript: se copia `mod/*.js` a una
carpeta temporal como módulos ES y se corre con `node` contra un `$` de mentira que anota lo que el
mod hace (peticiones, escrituras, avisos). Sin `node` en el PATH esas pruebas se saltan; el CI las
corre. Nada de esto toca el backend, el log de uso ni los ficheros reales del usuario.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import re
import shutil
import subprocess
from datetime import UTC, datetime
from pathlib import Path

import hook_telemetry_view as view
import pytest
from starlette.applications import Starlette
from starlette.responses import PlainTextResponse
from starlette.routing import Route
from starlette.testclient import TestClient

from local_delegate import config, hook_entry
from local_delegate.resources.hooks import hook_common
from local_delegate.web import auth, metrics

ROOT = Path(__file__).resolve().parent.parent
MOD_DIR = ROOT / "src" / "local_delegate" / "resources" / "claude-plugin" / "local-delegate" / "mod"
TOKEN = "the-good-token"


# --- Panel: credenciales que no son ASCII dan 401, no 500 (REQ-016) ---------------------------------


def _basic(user: str, password: str) -> str:
    return "Basic " + base64.b64encode(f"{user}:{password}".encode()).decode("ascii")


def test_a_non_ascii_credential_is_refused_without_raising():
    """`secrets.compare_digest` con un `str` no ASCII lanza `TypeError`: llegaba como 500."""
    assert auth.is_request_authorized(_basic("u", "ñandú"), TOKEN) is False
    assert auth.is_request_authorized("Bearer ñandú", TOKEN) is False
    assert auth.valid_session("123.ñandú", TOKEN, now=0) is None
    # Control: un token que sí es no ASCII, presentado tal cual, entra (la comparación es por bytes).
    assert auth.is_request_authorized(_basic("u", "ñandú"), "ñandú") is True
    assert auth.is_request_authorized(_basic("u", "ñandu"), "ñandú") is False


def _gate() -> TestClient:
    async def page(_request):
        return PlainTextResponse("dentro")

    return TestClient(auth.protect(Starlette(routes=[Route("/", page)]), TOKEN))


@pytest.mark.parametrize(
    "headers",
    [
        {"Authorization": "Bearer ñandú".encode("latin-1")},
        {"Authorization": _basic("u", "ñandú")},
        {"Cookie": f"{auth.COOKIE}=999999999999.ñandú".encode("latin-1")},
        {"Cookie": f"{auth.COOKIE}=ñ.ñ".encode("latin-1")},
    ],
    ids=["bearer", "basic", "cookie-signature", "cookie-garbage"],
)
def test_the_gate_answers_401_to_non_ascii_credentials(headers):
    response = _gate().get("/", headers=headers)
    assert response.status_code == 401
    # Control: la misma puerta deja pasar el token bueno.
    assert _gate().get("/", headers={"Authorization": f"Bearer {TOKEN}"}).status_code == 200


# --- Panel: prueba de identidad del daemon (REQ-017) --------------------------------------------------


def _expected_proof(token: str, nonce: str) -> str:
    return hmac.new(token.encode(), f"ld-identity|v1|{nonce}".encode(), hashlib.sha256).hexdigest()


NONCE = "0123456789abcdef0123456789abcdef"


def test_identity_proof_is_the_hmac_of_the_nonce_and_never_the_token(monkeypatch):
    monkeypatch.setattr(config, "WEB_TOKEN", TOKEN)
    client = TestClient(metrics.app)
    response = client.get("/api/identity", params={"nonce": NONCE})
    assert response.status_code == 200
    assert response.json() == {"proof": _expected_proof(TOKEN, NONCE)}
    assert TOKEN not in response.text
    assert response.headers["cache-control"] == "no-store"
    # Otro nonce, otra prueba: no se puede repetir una respuesta vieja.
    other = client.get("/api/identity", params={"nonce": "f" * 32}).json()["proof"]
    assert other == _expected_proof(TOKEN, "f" * 32)
    assert other != response.json()["proof"]
    # Otro token, otra prueba: quien no tiene el token no la calcula.
    assert _expected_proof("other-token", NONCE) != response.json()["proof"]


@pytest.mark.parametrize(
    "nonce",
    ["", "zz" * 8, "ABCDEF0123456789", "ab" * 7, "a" * 65, "0123456789abcdef\n"],
    ids=["empty", "not-hex", "upper-case", "too-short", "too-long", "newline"],
)
def test_identity_rejects_a_nonce_that_is_not_16_to_64_lowercase_hex(monkeypatch, nonce):
    monkeypatch.setattr(config, "WEB_TOKEN", TOKEN)
    response = TestClient(metrics.app).get("/api/identity", params={"nonce": nonce})
    assert response.status_code == 400
    assert "proof" not in response.text


def test_identity_without_a_token_has_nothing_to_prove(monkeypatch):
    monkeypatch.setattr(config, "WEB_TOKEN", "")
    assert TestClient(metrics.app).get("/api/identity", params={"nonce": NONCE}).status_code == 404


def test_the_port_gate_lets_only_the_identity_route_through_without_the_token(monkeypatch):
    """Método y ruta exactos, como las rutas del turno: ni prefijo, ni `//`, ni otro método."""
    monkeypatch.setattr(config, "WEB_TOKEN", TOKEN)
    client = TestClient(auth.protect(metrics.app, TOKEN))
    ok = client.get("/api/identity", params={"nonce": NONCE})
    assert ok.status_code == 200 and ok.json()["proof"] == _expected_proof(TOKEN, NONCE)
    for method, path in [
        ("POST", "/api/identity"),
        ("GET", "/api/identity/x"),
        ("GET", "//api/identity"),
        ("GET", "/api/identity/"),
        ("GET", "/api/stats"),
    ]:
        response = client.request(method, path, params={"nonce": NONCE})
        assert response.status_code == 401, (method, path, response.status_code)


# --- Panel: `Origin` de `POST /api/llamaswap/watch` (REQ-016) -----------------------------------------


@pytest.mark.parametrize(
    "origin",
    [
        "http://localhost",
        "http://localhost:9393",
        "http://127.0.0.1:9393",
        "http://[::1]:9393",
        "https://box.tail1234.ts.net",
        "https://box.tail1234.ts.net:8443",
    ],
)
def test_panel_origins_are_accepted(origin):
    assert auth.is_panel_origin(origin) is True


@pytest.mark.parametrize(
    "origin",
    [
        None,
        "",
        "null",
        "https://evil.example",
        "http://evil.example:9393",
        "http://box.tail1234.ts.net",  # la tailnet va por HTTPS (`tailscale serve`)
        "https://ts.net",
        "https://box.ts.net.evil.com",
        "https://evilts.net",
        "http://localhost.evil.com",
        "http://localhost@evil.com",
        "https://user@box.tail1234.ts.net",
        "http://127.0.0.1.evil.com",
        "http://localhost:notaport",
        "file://localhost/",
        "http://localhost/path",
    ],
)
def test_other_origins_are_refused(origin):
    assert auth.is_panel_origin(origin) is False


@pytest.fixture
def watch_client(monkeypatch):
    """`POST /api/llamaswap/watch` sin red: la vigía y el backend son de mentira."""
    monkeypatch.setattr(config, "WEB_TOKEN", TOKEN)
    monkeypatch.setattr(metrics.llamaswap_api, "local_backend", lambda: object())
    monkeypatch.setattr(metrics.llamaswap_api.watches, "open", lambda _backend: "w1")
    return TestClient(metrics.app)


def test_watch_without_origin_still_works_for_the_cli(watch_client):
    response = watch_client.post(
        "/api/llamaswap/watch", headers={"Authorization": f"Bearer {TOKEN}"}
    )
    assert response.status_code == 200 and response.json() == {"id": "w1"}


@pytest.mark.parametrize(
    ("origin", "status"),
    [
        ("http://localhost:9393", 200),
        ("https://box.tail1234.ts.net", 200),
        ("https://evil.example", 403),
        ("http://localhost:3000", 403),  # otro puerto local con la misma cookie (T87, H1)
        ("http://127.0.0.1:3000", 403),
        ("http://localhost:9393.evil.example", 403),
        ("null", 403),
    ],
)
def test_watch_with_a_session_cookie_needs_a_panel_origin(watch_client, origin, status):
    cookie = f"{auth.COOKIE}={auth.create_session(TOKEN, 3600)}"
    response = watch_client.post(
        "/api/llamaswap/watch", headers={"Origin": origin, "Cookie": cookie}
    )
    assert response.status_code == status, response.text


def test_a_local_origin_may_use_the_port_of_the_host_header(watch_client):
    cookie = f"{auth.COOKIE}={auth.create_session(TOKEN, 3600)}"
    headers = {"Origin": "http://localhost:4000", "Host": "localhost:4000", "Cookie": cookie}
    assert watch_client.post("/api/llamaswap/watch", headers=headers).status_code == 200
    headers["Origin"] = "http://localhost:3000"
    assert watch_client.post("/api/llamaswap/watch", headers=headers).status_code == 403


def test_the_cookie_docstring_says_what_the_cookie_does():
    """La promesa de más («ninguna página ajena…») ya no está: la cookie no se aísla por puerto."""
    text = auth._set_cookie.__doc__ or ""
    assert "no se aísla por puerto" in text
    assert "Origin" in text


# --- Hooks: la banda de `record-read` usa el entorno de la petición (REQ-016) -------------------------


def _record_line(tmp_path: Path, monkeypatch, strong_kb: str | None) -> dict:
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    monkeypatch.delenv("LD_HOOK_READ_STRONG_KB", raising=False)
    target = tmp_path / "work" / "report.md"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("palabra\n" * 3000, encoding="utf-8")  # unos 23 KB
    telemetry = tmp_path / "telemetry.jsonl"
    env = {
        "LOCAL_DELEGATE_LOG_DIR": str(tmp_path / "data"),
        "LD_HOOK_READ_SWITCH_FILE": str(tmp_path / "block-off"),
        "LD_HOOK_READ_ENABLED": "1",
        "LD_HOOK_READ_BLOCK": "1",
        "LD_HOOK_TELEMETRY_LOG": str(telemetry),
    }
    if strong_kb is not None:
        env["LD_HOOK_READ_STRONG_KB"] = strong_kb
    entry = {
        "kind": "read",
        "path": str(target),
        "scope": "whole",
        "bytes": target.stat().st_size,
        "range": None,
        "via": "read_tool",
        "read_switch": "on",
        "summarizable": True,
        "decision": "read_whole",
        "session_id": "sess-band",
        "id": "0123456789ab",
    }
    hook_entry.record_read(entry, env)
    (line,) = [json.loads(x) for x in view.read_text(telemetry).splitlines() if x]
    return line


def test_record_read_band_follows_the_request_environment_not_the_daemons(tmp_path, monkeypatch):
    # El umbral fuerte de la petición (10 KB) manda aunque el proceso tenga el suyo por defecto.
    assert _record_line(tmp_path / "a", monkeypatch, "10")["band"] == "strong"
    # Sin la variable en la petición: el defecto (100 KB), y un fichero de 23 KB es «suggest».
    assert _record_line(tmp_path / "b", monkeypatch, None)["band"] == "suggest"
    # Una variable del PROCESO no entra: es el entorno de Claude Code el que decide.
    monkeypatch.setenv("LD_HOOK_READ_STRONG_KB", "10")
    assert _record_line(tmp_path / "c", monkeypatch, None)["band"] == "suggest"


def test_record_env_carries_the_strong_threshold():
    assert "LD_HOOK_READ_STRONG_KB" in hook_entry.RECORD_ENV


# --- Hooks: el latido de un mod apagado no aparta al hook (REQ-016) ------------------------------------


def _beat(folder: Path, **fields) -> None:
    beats = folder / "heartbeats"
    beats.mkdir(parents=True, exist_ok=True)
    beat = {
        "session_id": "sess-1",
        "process_run": True,
        "read_mod_enabled": True,
        "read_mod_active": True,
        "at": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
    }
    beat.update(fields)
    (beats / "sess-1.json").write_text(json.dumps(beat), encoding="utf-8")


def test_the_hook_steps_aside_only_for_a_mod_that_is_switched_on(tmp_path, monkeypatch):
    monkeypatch.setenv(hook_common.PLUGIN_DATA_VARIABLE, str(tmp_path))
    _beat(tmp_path)
    assert hook_common.read_mod_active("sess-1") is True  # control
    _beat(tmp_path, read_mod_enabled=False)
    assert hook_common.read_mod_active("sess-1") is False


# --- Panel: el espejo JS de `_accounting` no suma texto (REQ-016) ---------------------------------------


def _js_function(source: str, header: str) -> str:
    start = source.index(header)
    depth = 0
    for index in range(source.index("{", start), len(source)):
        depth += {"{": 1, "}": -1}.get(source[index], 0)
        if depth == 0:
            return source[start : index + 1]
    raise AssertionError(header)


def test_the_dashboard_accounting_does_not_add_text_as_text(tmp_path):
    node = shutil.which("node")
    if node is None:
        pytest.skip("node no está en el PATH")
    program = tmp_path / "acct.mjs"
    program.write_text(
        "const tok = c => Math.floor(c / 4);\n"
        "const claudeTokens = (n) => Math.floor(n / 4);\n"
        "const legacyValue = (_kind, value) => value;\n"
        f"{_js_function(metrics.HTML, 'function acct(e){')}\n"
        "const rows = [\n"
        "  {chars_in: 'abc', chars_out: '12 KB', chunks: 'x', tokens_in: 'y', source: 'path'},\n"
        "  {chars_in: '4000', chars_out: '400', chunks: '2', source: 'path'},\n"
        "  {chars_in: 4000, chars_out: 400, chunks: 2, tokens_in: 7, tokens_out: 3, source: 'path'},\n"
        "];\n"
        "console.log(JSON.stringify(rows.map(acct)));\n",
        encoding="utf-8",
    )
    done = subprocess.run([node, str(program)], capture_output=True, text=True, timeout=30)
    assert done.returncode == 0, done.stderr
    garbage, as_text, numbers = json.loads(done.stdout)
    for field in ("calls", "tokensIn", "tokensOut", "saved", "returned", "charsSavedText"):
        assert isinstance(garbage[field], int | float), (field, garbage[field])
    assert garbage["charsSavedText"] == 0 and garbage["calls"] == 1
    # Un número escrito como texto vale lo que dice; uno escrito como número, igual.
    assert as_text["calls"] == 2 and as_text["charsSavedText"] == 4000
    assert numbers["calls"] == 2 and numbers["tokensIn"] == 7 and numbers["tokensOut"] == 3


# --- Mod: lo que hace de verdad, con `node` -------------------------------------------------------------

HARNESS = r"""
import { register as registerRead, readNormalize } from './read.js'
import { register as registerCommands } from './commands.js'
import { daemonFetch, daemonIdentityProof, setup, DAEMON_TIMEOUT_MS } from './common.js'

const TOKEN = 'tok-secret-123'
const out = {}

function engine(over = {}) {
  const calls = { writes: [], mcp: [], http: [], sleeps: [], logs: [] }
  let now = over.now ?? 1000000
  const $ = {
    session: { id: async () => 'sess-1', cwd: async () => over.cwd ?? 'D:\\proj' },
    env: { get: async name => (over.env ?? {})[name] },
    clock: {
      now: async () => now,
      sleep: (ms, opts) => {
        calls.sleeps.push(ms)
        return new Promise((resolve, reject) => {
          const timer = setTimeout(resolve, over.sleepReal ?? 5000)
          opts?.signal?.addEventListener('abort', () => {
            clearTimeout(timer)
            reject(new Error('aborted'))
          })
        })
      },
    },
    fs: {
      read: async path => (over.read ? over.read(path) : ''),
      write: async (path, text) => { calls.writes.push(path) },
      exists: async () => false,
      stat: async () => { throw new Error('no such file') },
    },
    ui: { log: async (text) => { calls.logs.push(text) } },
    mcp: { call: async (...args) => { calls.mcp.push(args) } },
    process: { run: over.run ?? (async () => ({ exitCode: 0, stdout: '', stderr: '' })) },
    http: { fetch: async (url, init) => over.fetch(url, init, calls) },
  }
  return { $, calls, advance: ms => { now += ms } }
}

function hooks(register, options, common) {
  const found = {}
  register((name, a, b) => { found[typeof a === 'function' ? name : `${name}:${a.command}`] = typeof a === 'function' ? a : b }, options, common)
  return found
}

// 1. Normalization of the path the write guard compares.
out.normalize = [
  ['D:\\proj\\a\\..\\b.md', null],
  ['d:/proj//a/./b.md', null],
  ['\\\\?\\D:\\proj\\b.md', null],
  ['\\\\?\\UNC\\srv\\share\\x', null],
  ['/d/proj/b.md', 'D:\\proj'],
  ['/d/proj/b.md', '/home/me'],
  ['../x.md', 'D:\\proj\\sub'],
  ['./x.md', '/home/me/'],
  ['/..', null],
].map(([p, cwd]) => readNormalize(p, cwd))

// 2. The write guard refuses any spelling of a guarded file.
{
  const guarded = JSON.stringify({ session_id: 'sess-1', paths: ['d:/proj/a.md'] })
  const common = { t: key => key, token: async () => null, daemonFetch: async () => null, runLd: async () => null, dataPath: async name => `mem/${name}` }
  const { $ } = engine({ read: () => guarded })
  const on = hooks(registerRead, { read_mod_enabled: true }, common)
  const next = async () => ({ passed: true })
  const spellings = ['D:\\proj\\a.md', 'D:\\proj\\sub\\..\\.\\a.md', 'd:/proj//a.md', '/d/proj/a.md', '\\\\?\\D:\\proj\\a.md', './a.md']
  out.guard = []
  for (const file_path of spellings) {
    const result = await on['tool.call']($, { tool: 'Edit', file_path }, next)
    out.guard.push(result.deny !== undefined)
  }
  const control = await on['tool.call']($, { tool: 'Edit', file_path: 'D:\\proj\\b.md' }, next)
  out.guardControl = control.passed === true
}

// 3. A file of exactly the threshold is not large: no line recorded; one byte more is.
async function readOnce(bytes, now) {
  const recorded = []
  const beats = []
  const answer = { kind: 'read', path: 'D:/proj/notes.md', scope: 'whole', bytes, range: null, via: 'read_tool', read_switch: 'on', summarizable: false, describable: false }
  const common = {
    t: key => key,
    token: async () => 'x',
    runLd: async () => null,
    dataPath: async name => `mem/${name}`,
    heartbeat: async fields => { beats.push(fields) },
    daemonFetch: async (path, init) => {
      if (path === '/api/hook/classify-config') {
        const config = { tools: ['Read', 'Bash', 'PowerShell', 'Grep'], prose_extensions: ['.md', '.txt'], min_bytes: 8192, harmless_first: ['ls'] }
        return { status: 200, ok: true, text: JSON.stringify(config), json: config }
      }
      if (path === '/api/hook/classify') return { status: 200, ok: true, text: JSON.stringify(answer), json: answer }
      if (path === '/api/hook/record-read') { recorded.push(JSON.parse(init.body).payload.decision); return { status: 204, ok: true, text: '', json: null } }
      return null
    },
  }
  const env = engine({ now })
  const on = hooks(registerRead, { read_mod_enabled: true }, common)
  await on['tool.call'](env.$, { tool: 'Read', file_path: 'D:/proj/notes.md' }, async () => ({ passed: true }))
  return { recorded, beats, env, on }
}
out.exact = (await readOnce(8192, 1000)).recorded
out.over = (await readOnce(8193, 1000)).recorded

// 3b. The heartbeat is written again when it is an hour old, not on every read.
{
  const { beats, env, on } = await readOnce(8192, 1000)
  const next = async () => ({ passed: true })
  const again = () => on['tool.call'](env.$, { tool: 'Read', file_path: 'D:/proj/notes.md' }, next)
  out.beats = [beats.length]
  env.advance(30 * 60 * 1000); await again(); out.beats.push(beats.length)
  env.advance(31 * 60 * 1000); await again(); out.beats.push(beats.length)
}

// 4. `/local-commit` with no data folder writes and removes nothing (it used to touch `./null`).
{
  let removed = 0
  const common = {
    t: key => key,
    runLd: async () => { removed += 1; return { exitCode: 0, stdout: '', stderr: '' } },
    dataPath: async () => null,
  }
  const { $, calls } = engine({ cwd: 'D:/p', run: async () => ({ exitCode: 0, stdout: 'diff --git a b\n+x\n', stderr: '' }) })
  const on = hooks(registerCommands, { commands_enabled: true }, common)
  const answer = await on['command.run:local-commit']($, {})
  out.commit = { text: answer.text, exitCode: answer.exitCode, writes: calls.writes.length, removed, mcp: calls.mcp.length }
}

// 5. The token goes only to a daemon that proves it holds it.
function daemon(kind) {
  const seen = { identity: [], requests: [] }
  const real = (url, init) => {
    const parsed = new URL(url)
    if (parsed.pathname === '/api/identity') {
      seen.identity.push({ url, auth: init.headers?.Authorization })
      const nonce = parsed.searchParams.get('nonce')
      if (kind === 'honest') return { status: 200, ok: true, text: JSON.stringify({ proof: daemonIdentityProof(TOKEN, nonce) }) }
      if (kind === 'replay') return { status: 200, ok: true, text: JSON.stringify({ proof: daemonIdentityProof(TOKEN, '0'.repeat(32)) }) }
      if (kind === 'guess') return { status: 200, ok: true, text: JSON.stringify({ proof: 'f'.repeat(64) }) }
      if (kind === 'wrong-token') return { status: 200, ok: true, text: JSON.stringify({ proof: daemonIdentityProof('other', nonce) }) }
      if (kind === 'old') return { status: 404, ok: false, text: 'not found' }
      return new Promise(() => {})
    }
    seen.requests.push({ url, auth: init.headers?.Authorization })
    if (kind === 'hang') return new Promise(() => {})
    return { status: 200, ok: true, text: '{"a":1}' }
  }
  return { seen, real }
}
out.identity = {}
for (const kind of ['honest', 'replay', 'guess', 'wrong-token', 'old', 'silent']) {
  setup({}, {})
  const { seen, real } = daemon(kind)
  const { $ } = engine({ env: { LOCAL_DELEGATE_WEB_TOKEN: TOKEN }, fetch: real, sleepReal: 20 })
  const answer = await daemonFetch($, '/api/stats')
  out.identity[kind] = {
    answered: answer !== null && answer.status === 200,
    sent: seen.requests.map(r => r.auth ?? null),
    identityAuth: seen.identity.map(r => r.auth ?? null),
    tokenInUrl: seen.identity.some(r => r.url.includes(TOKEN)),
  }
}
// the proof is remembered for a while, then asked again with a new nonce
{
  setup({}, {})
  const { seen, real } = daemon('honest')
  const env = engine({ env: { LOCAL_DELEGATE_WEB_TOKEN: TOKEN }, fetch: real })
  await daemonFetch(env.$, '/api/stats')
  await daemonFetch(env.$, '/api/stats')
  const first = seen.identity.length
  env.advance(31000)
  await daemonFetch(env.$, '/api/stats')
  const nonces = seen.identity.map(r => new URL(r.url).searchParams.get('nonce'))
  out.cache = { first, total: seen.identity.length, distinct: new Set(nonces).size, auth: seen.requests.map(r => r.auth ?? null) }
}
// no token: no proof asked, no Authorization
{
  setup({}, {})
  const { seen, real } = daemon('honest')
  const { $ } = engine({ env: {}, fetch: real })
  await daemonFetch($, '/api/stats')
  out.noToken = { identity: seen.identity.length, sent: seen.requests.map(r => r.auth ?? null) }
}
// a path that is not the daemon's asks for nothing at all
{
  setup({}, {})
  const { seen, real } = daemon('honest')
  const { $ } = engine({ env: { LOCAL_DELEGATE_WEB_TOKEN: TOKEN }, fetch: real })
  const results = [await daemonFetch($, 'http://evil.example/'), await daemonFetch($, '//evil.example/x')]
  out.foreign = { results, identity: seen.identity.length, requests: seen.requests.length }
}

// 6. Every wait has a limit: a daemon that never answers returns null, with the time asked for.
{
  setup({}, {})
  const { real } = daemon('hang')
  const { $, calls } = engine({ env: { LOCAL_DELEGATE_WEB_TOKEN: TOKEN }, fetch: real, sleepReal: 10 })
  const started = Date.now()
  const answer = await daemonFetch($, '/api/stats', { timeoutMs: 50 })
  out.hang = { answer, fast: Date.now() - started < 2000, sleeps: calls.sleeps }
  out.defaultTimeout = DAEMON_TIMEOUT_MS
}

console.log(JSON.stringify(out))
"""


@pytest.fixture(scope="module")
def mod_run(tmp_path_factory) -> dict:
    node = shutil.which("node")
    if node is None:
        pytest.skip("node no está en el PATH")
    folder = tmp_path_factory.mktemp("mod-js")
    for name in ("common.js", "read.js", "commands.js"):
        shutil.copyfile(MOD_DIR / name, folder / name)
    (folder / "package.json").write_text('{"type": "module"}', encoding="utf-8")
    (folder / "harness.js").write_text(HARNESS, encoding="utf-8")
    done = subprocess.run(
        [node, "harness.js"], cwd=folder, capture_output=True, text=True, timeout=120
    )
    assert done.returncode == 0, done.stderr[-2000:]
    return json.loads(done.stdout.strip().splitlines()[-1])


def test_mod_write_guard_normalizes_the_path(mod_run):
    assert mod_run["normalize"] == [
        "d:/proj/b.md",
        "d:/proj/a/b.md",
        "d:/proj/b.md",
        "//srv/share/x",
        "d:/proj/b.md",  # Git Bash `/d/...` con una carpeta de Windows
        "/d/proj/b.md",  # en POSIX `/d/...` es una carpeta de verdad
        "d:/proj/x.md",
        "/home/me/x.md",
        "/",
    ]
    # Cada forma de escribir el fichero protegido se rechaza; otro fichero pasa.
    assert mod_run["guard"] == [True] * 6
    assert mod_run["guardControl"] is True


def test_mod_and_classifier_agree_on_exactly_8_kb(mod_run):
    from local_delegate.resources.hooks import read_classifier

    # Python: 8 KB exactos no son «más de 8 KB»; JS tiene que decir lo mismo.
    assert read_classifier.summarizable("x.md", 8192, {}) is False
    assert read_classifier.summarizable("x.md", 8193, {}) is True
    assert mod_run["exact"] == []
    assert mod_run["over"] == ["not_prose"]


def test_mod_heartbeat_is_refreshed_when_it_is_an_hour_old(mod_run):
    assert mod_run["beats"] == [1, 1, 2]


def test_commit_without_a_data_folder_touches_nothing(mod_run):
    assert mod_run["commit"] == {
        "text": "commands.error.no_data_folder",
        "exitCode": 1,
        "writes": 0,
        "removed": 0,
        "mcp": 0,
    }


@pytest.mark.parametrize("kind", ["replay", "guess", "wrong-token", "old", "silent"])
def test_token_is_never_sent_to_a_daemon_that_cannot_prove_it(mod_run, kind):
    seen = mod_run["identity"][kind]
    assert seen["sent"] == [None] or seen["sent"] == [], seen
    assert all(auth is None for auth in seen["identityAuth"]), seen
    assert seen["tokenInUrl"] is False


def test_token_is_sent_to_a_daemon_that_proves_it(mod_run):
    seen = mod_run["identity"]["honest"]
    assert seen["answered"] is True
    assert seen["sent"] == ["Bearer tok-secret-123"]
    assert seen["identityAuth"] == [None]  # la prueba nunca lleva credenciales
    assert seen["tokenInUrl"] is False


def test_proof_is_remembered_briefly_and_asked_again_with_a_new_nonce(mod_run):
    cache = mod_run["cache"]
    assert cache["first"] == 1  # dos peticiones seguidas, una sola prueba
    assert cache["total"] == 2 and cache["distinct"] == 2
    assert cache["auth"] == ["Bearer tok-secret-123"] * 3


def test_without_a_token_nothing_is_proved_and_nothing_is_sent(mod_run):
    assert mod_run["noToken"] == {"identity": 0, "sent": [None]}


def test_a_path_that_is_not_the_daemons_sends_nothing(mod_run):
    assert mod_run["foreign"] == {"results": [None, None], "identity": 0, "requests": 0}


def test_a_daemon_that_never_answers_does_not_hold_the_mod(mod_run):
    hang = mod_run["hang"]
    assert hang["answer"] is None and hang["fast"] is True
    assert 50 in hang["sleeps"]  # el plazo que pidió quien llama
    assert mod_run["defaultTimeout"] == 8000


def test_status_band_and_the_retry_queue_have_a_limit():
    status = (MOD_DIR / "status.js").read_text(encoding="utf-8")
    assert "timeoutMs: STATUS_FETCH_TIMEOUT_MS" in status
    assert len(re.findall(r"daemonFetch\(\$, `/api/[a-z]+\?[^`]*`, ask\)", status)) == 3
    read = (MOD_DIR / "read.js").read_text(encoding="utf-8")
    flush = read[read.index("async function readFlushPending") :]
    flush = flush[: flush.index("\n}\n")]
    assert "READ_FLUSH_BUDGET_MS" in flush
    # Lo que no cabe en el plazo espera a la siguiente llamada, no se pierde.
    assert "readKeepPending(waiting)" in flush
