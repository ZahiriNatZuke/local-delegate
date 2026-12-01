"""T87 (H8): the mod asks the daemon for its identity again after a failed connection, and sends no
token where there is no `crypto.getRandomValues`. Runs `common.js` with `node` (skipped without it)."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

MOD_DIR = (
    Path(__file__).resolve().parent.parent
    / "src"
    / "local_delegate"
    / "resources"
    / "claude-plugin"
    / "local-delegate"
    / "mod"
)

HARNESS = r"""
import { daemonFetch, daemonIdentityProof, setup } from './common.js'

const TOKEN = 'tok-secret-123'

function engine(fetchImpl) {
  const seen = []
  return {
    seen,
    $: {
      env: { get: async name => (name === 'LOCAL_DELEGATE_WEB_TOKEN' ? TOKEN : undefined) },
      clock: { now: async () => 1000, sleep: () => new Promise(() => {}) },
      http: { fetch: async (url, init) => { seen.push({ url, init }); return fetchImpl(url, init, seen) } },
    },
  }
}

const reply = (json) => ({ status: 200, ok: true, text: JSON.stringify(json) })
const out = {}

// 1. A failed connection drops the remembered proof: the next request proves itself again.
{
  setup({})
  let down = false
  const e = engine(async (url, init) => {
    if (down) throw new Error('ECONNREFUSED')
    if (url.includes('/api/identity')) {
      const nonce = new URL(url).searchParams.get('nonce')
      return reply({ proof: daemonIdentityProof(TOKEN, nonce) })
    }
    return reply({ ok: true })
  })
  await daemonFetch(e.$, '/api/stats')
  await daemonFetch(e.$, '/api/stats')
  const askedBefore = e.seen.filter(c => c.url.includes('/api/identity')).length
  down = true
  await daemonFetch(e.$, '/api/stats')
  down = false
  await daemonFetch(e.$, '/api/stats')
  out.askedBefore = askedBefore
  out.askedAfter = e.seen.filter(c => c.url.includes('/api/identity')).length
}

// 2. Without `getRandomValues` no proof is asked for and the token is not sent.
{
  setup({})
  const saved = Object.getOwnPropertyDescriptor(globalThis, 'crypto')
  Object.defineProperty(globalThis, 'crypto', { value: undefined, configurable: true })
  const e = engine(async (url) => reply({ proof: daemonIdentityProof(TOKEN, 'x') }))
  await daemonFetch(e.$, '/api/stats')
  out.noSourceAuth = e.seen.some(c => (c.init.headers || {}).Authorization)
  out.noSourceAsked = e.seen.some(c => c.url.includes('/api/identity'))
  if (saved) Object.defineProperty(globalThis, 'crypto', saved)
}
console.log(JSON.stringify(out))
"""


@pytest.fixture(scope="module")
def mod_run(tmp_path_factory) -> dict:
    node = shutil.which("node")
    if node is None:
        pytest.skip("node no está en el PATH")
    folder = tmp_path_factory.mktemp("mod-proof")
    shutil.copyfile(MOD_DIR / "common.js", folder / "common.js")
    (folder / "package.json").write_text('{"type": "module"}', encoding="utf-8")
    (folder / "harness.js").write_text(HARNESS, encoding="utf-8")
    done = subprocess.run(
        [node, "harness.js"], cwd=folder, capture_output=True, text=True, timeout=60
    )
    assert done.returncode == 0, done.stderr[-2000:]
    return json.loads(done.stdout.strip().splitlines()[-1])


def test_the_proof_is_repeated_after_a_failed_connection(mod_run):
    assert mod_run["askedBefore"] == 1  # the second request reused the proof
    assert mod_run["askedAfter"] == 2  # after the failure, one more proof


def test_without_a_random_source_the_token_is_not_sent(mod_run):
    assert mod_run["noSourceAuth"] is False
    assert mod_run["noSourceAsked"] is False


def test_the_nonce_has_no_weak_fallback():
    text = (MOD_DIR / "common.js").read_text(encoding="utf-8")
    assert ".random(" not in text
