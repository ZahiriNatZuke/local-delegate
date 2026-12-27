// mod/common.js — what every piece of the local-delegate mod shares (SDD claude-plugin-and-mods,
// batch F2-mod-core; interface fixed in plan.md, wave 3).
//
// REQ-016: the mod reads exactly one secret, `LOCAL_DELEGATE_WEB_TOKEN`, never writes it anywhere
// (no log, no status, no heartbeat) and talks only to the daemon on 127.0.0.1. Every helper here
// answers `null` instead of throwing, so a piece that loses the daemon, `$.process.run` or the
// data folder degrades instead of failing its hook.
//
// How a piece uses it, as the engine's validator allows (measured, F2-mod-core evidence): it
// imports the helpers by name from './common.js' and calls them inside its hooks with that hook's
// `$` (`await daemonFetch($, '/api/stats')`), or builds `engineCommon($)` there and hands that
// object to its own top-level functions.
//
// `$` may be handed only to a function declared at the top of the same file (2.1.292 never
// follows it across an import), never to a method (`common.token($)` is refused): so these are
// top-level functions, and `scripts/build_mod.py` pastes this file and the pieces into one
// `register.js`, dropping the imports. The options and the texts are set once by `register.js`
// through `setup`.
//
// The module only declares at load, so loading it cannot throw.

// The only environment variables the mod reads. `test_mod_static.py` holds every `$.env.get` of
// the mod to this list: the token is the one secret; the others locate the plugin's data folder
// (T0: `CLAUDE_PLUGIN_DATA` does not reach the mod) and say who started the session.
export const TOKEN_VARIABLE = 'LOCAL_DELEGATE_WEB_TOKEN'

// The daemon's own default (`config.WEB_PORT`). The mod cannot read `LOCAL_DELEGATE_WEB_PORT`
// without widening REQ-016, so a daemon on another port is out of the mod's reach.
export const DAEMON_HOST = '127.0.0.1'
export const DAEMON_PORT = 9393

// Time limits of the daemon's requests (ms): one that never answers must not hold a hook or the
// band. The proof of identity (REQ-017) is asked again after `DAEMON_PROOF_TTL_MS`: long enough that
// a burst of requests asks once, short enough that a listener that took the port over is not
// trusted for long.
export const DAEMON_TIMEOUT_MS = 8000
export const DAEMON_IDENTITY_TIMEOUT_MS = 3000
export const DAEMON_PROOF_TTL_MS = 30000
export const DAEMON_IDENTITY_PATH = '/api/identity'

// `<plugin>-<marketplace>`: the folder Claude Code gives the plugin's hooks as `CLAUDE_PLUGIN_DATA`.
export const DATA_FOLDER = 'local-delegate-local-delegate'

const LANGUAGES = ['es', 'en']

// macOS (issue #409): without the variable, the token comes from the Keychain, the same service
// `token_source.py` reads. A Mac app opened from the Dock only has launchd's environment, so
// `$.env.get` comes back empty there. The absolute path: launchd's PATH is minimal. The time limit:
// a locked Keychain can leave `security` waiting on a dialog, and a stuck hook is worse than none.
export const KEYCHAIN_SERVICE = 'local-delegate-web-token'
export const SECURITY_PROGRAM = '/usr/bin/security'
export const KEYCHAIN_TIMEOUT_MS = 3000

// Everywhere else (and when the Keychain gave nothing), our own program says it: `token --header`
// reads the store, or the file where there is no store. It starts a Python, so what it answers is
// kept; a failure is not, because the daemon may make its token after this session started, but the
// next try waits.
export const STORED_TOKEN_TIMEOUT_MS = 10000
export const STORED_TOKEN_RETRY_MS = 30000

// What `setup` stores: the plugin's options, the embedded texts, the plugin's version, the
// `isInteractive` of the session's start, and what the Keychain answered (`undefined` until asked;
// `null`, «nothing», is remembered too, so it is asked once per load).
const STATE = { options: {}, catalogs: {}, version: null, interactive: null, keychain: undefined, proof: null, stored: null, asking: null, retryAt: 0 }

function isText(value) {
  return typeof value === 'string' && value.trim() !== ''
}

/**
 * Called once by `register.js`: the plugin's options and what `build_mod.py` embedded.
 *
 * @param {Record<string, unknown>} options what `register(on, options)` received
 * @param {{ catalogs?: Record<string, Record<string, string>>, version?: string | null }} [extras]
 */
/**
 * The read mod's switch (`read_mod_enabled`): on unless switched off. It ships on (F4-live), and a
 * value never saved arrives unset, so only `false` (or the text `'false'`) turns it off.
 * @param {Record<string, unknown> | null | undefined} options
 */
export function readModOn(options) {
  const value = options?.read_mod_enabled
  return value !== false && value !== 'false'
}

export function setup(options, extras = {}) {
  STATE.options = options || {}
  STATE.catalogs = extras.catalogs || {}
  STATE.version = extras.version || null
  STATE.interactive = null
  STATE.keychain = undefined
  STATE.proof = null
  STATE.stored = null
  STATE.asking = null
  STATE.retryAt = 0
}

/**
 * The macOS account to ask the Keychain for, or `null` off macOS.
 *
 * The mod has no platform noun and reads only the variables `test_mod_static.py` allows, so macOS
 * is told by a `HOME` of `/Users/<account>` and no `USERPROFILE` (Windows); `<account>` is the
 * `$USER` the docs store the item under.
 */
async function keychainAccount($) {
  if (isText(await $.env.get('USERPROFILE'))) {
    return null
  }
  const home = await $.env.get('HOME')
  const match = isText(home) ? /^\/Users\/([^/]+)\/?$/.exec(home.trim()) : null
  return match ? match[1] : null
}

/** The token stored in the macOS Keychain, or `null`; asked once per load, with a time limit. */
async function keychainToken($) {
  if (STATE.keychain !== undefined) {
    return STATE.keychain
  }
  let found = null
  try {
    const account = await keychainAccount($)
    if (account !== null) {
      const argv = [SECURITY_PROGRAM, 'find-generic-password', '-a', account, '-s', KEYCHAIN_SERVICE, '-w']
      const done = await $.process.run(argv, { timeoutMs: KEYCHAIN_TIMEOUT_MS })
      if (done && done.exitCode === 0 && isText(done.stdout)) {
        found = done.stdout.trim()
      }
    }
  } catch {
    found = null
  }
  STATE.keychain = found
  return found
}

/**
 * The daemon token, or `null`. Never logged: callers put it in a header and nowhere else.
 *
 * The variable first; without it, on macOS, the Keychain, and then whatever our program answers (the
 * same order as `token_source.py`).
 */
export async function token($) {
  try {
    const value = await $.env.get('LOCAL_DELEGATE_WEB_TOKEN')
    if (isText(value)) {
      return value.trim()
    }
  } catch {
    // An engine without the variable noun: the Keychain is still worth asking.
  }
  return (await keychainToken($)) ?? storedToken($)
}

/** The token that `local-delegate token --header` prints, or `null`. One program at a time. */
async function storedToken($) {
  if (STATE.stored !== null) {
    return STATE.stored
  }
  if (STATE.asking === null) {
    const now = await daemonNow($)
    if (now < STATE.retryAt) {
      return null
    }
    // Another hook may have started it while this one asked the time.
    STATE.asking ??= askStoredToken($).then(found => {
      STATE.stored = found
      STATE.asking = null
      STATE.retryAt = found === null ? now + STORED_TOKEN_RETRY_MS : 0
      return found
    })
  }
  return STATE.asking
}

async function askStoredToken($) {
  const done = await runLd($, ['-I', '-m', 'local_delegate', 'token', '--header'], undefined, STORED_TOKEN_TIMEOUT_MS)
  if (done === null || done.exitCode !== 0) {
    return null
  }
  try {
    const header = JSON.parse(done.stdout).Authorization
    return isText(header) && header.startsWith('Bearer ') ? header.slice(7).trim() || null : null
  } catch {
    return null
  }
}

/**
 * Resolves `promise`, or `null` once `ms` have gone by (`$.clock.sleep`: the module has no timers).
 * The wait is called off as soon as `promise` settles. Without a clock the promise runs unbounded,
 * as it did before this limit existed.
 */
async function daemonWithin($, promise, ms) {
  let stop = null
  let late
  try {
    stop = typeof AbortController === 'function' ? new AbortController() : null
    late = $.clock.sleep(ms, stop ? { signal: stop.signal } : undefined).then(
      () => null,
      () => new Promise(() => {}),
    )
  } catch {
    return promise
  }
  try {
    return await Promise.race([promise, late])
  } finally {
    if (stop) {
      stop.abort()
    }
  }
}

async function daemonNow($) {
  try {
    return await $.clock.now()
  } catch {
    return Date.now()
  }
}

// --- The daemon's identity proof (REQ-017) -------------------------------------------------------
//
// The token must reach only a daemon that holds it: whoever listens on 127.0.0.1:9393 first would
// otherwise read it from the `Authorization` header. So before the first authenticated request (and
// again every `DAEMON_PROOF_TTL_MS`) the mod sends a fresh random nonce to `GET /api/identity`,
// WITHOUT the token, and the daemon answers HMAC-SHA256(token, "ld-identity|v1|" + nonce) in hex;
// the mod computes the same and compares. A listener without the token cannot answer it. The
// HMAC is written here in plain ES because the engine's `crypto.subtle` is not promised to exist.

const DAEMON_SHA_K = [
  0x428a2f98, 0x71374491, 0xb5c0fbcf, 0xe9b5dba5, 0x3956c25b, 0x59f111f1, 0x923f82a4, 0xab1c5ed5,
  0xd807aa98, 0x12835b01, 0x243185be, 0x550c7dc3, 0x72be5d74, 0x80deb1fe, 0x9bdc06a7, 0xc19bf174,
  0xe49b69c1, 0xefbe4786, 0x0fc19dc6, 0x240ca1cc, 0x2de92c6f, 0x4a7484aa, 0x5cb0a9dc, 0x76f988da,
  0x983e5152, 0xa831c66d, 0xb00327c8, 0xbf597fc7, 0xc6e00bf3, 0xd5a79147, 0x06ca6351, 0x14292967,
  0x27b70a85, 0x2e1b2138, 0x4d2c6dfc, 0x53380d13, 0x650a7354, 0x766a0abb, 0x81c2c92e, 0x92722c85,
  0xa2bfe8a1, 0xa81a664b, 0xc24b8b70, 0xc76c51a3, 0xd192e819, 0xd6990624, 0xf40e3585, 0x106aa070,
  0x19a4c116, 0x1e376c08, 0x2748774c, 0x34b0bcb5, 0x391c0cb3, 0x4ed8aa4a, 0x5b9cca4f, 0x682e6ff3,
  0x748f82ee, 0x78a5636f, 0x84c87814, 0x8cc70208, 0x90befffa, 0xa4506ceb, 0xbef9a3f7, 0xc67178f2,
]

function daemonRotr(x, n) {
  return (x >>> n) | (x << (32 - n))
}

/** UTF-8 bytes of `text`, as an array (a lone surrogate becomes U+FFFD). */
function daemonUtf8(text) {
  const out = []
  for (const ch of String(text)) {
    let c = ch.codePointAt(0)
    if (c >= 0xd800 && c <= 0xdfff) {
      c = 0xfffd
    }
    if (c < 0x80) {
      out.push(c)
    } else if (c < 0x800) {
      out.push(0xc0 | (c >> 6), 0x80 | (c & 63))
    } else if (c < 0x10000) {
      out.push(0xe0 | (c >> 12), 0x80 | ((c >> 6) & 63), 0x80 | (c & 63))
    } else {
      out.push(0xf0 | (c >> 18), 0x80 | ((c >> 12) & 63), 0x80 | ((c >> 6) & 63), 0x80 | (c & 63))
    }
  }
  return out
}

/** SHA-256 of an array of bytes, as an array of 32 bytes. */
function daemonSha256(bytes) {
  const h = [0x6a09e667, 0xbb67ae85, 0x3c6ef372, 0xa54ff53a, 0x510e527f, 0x9b05688c, 0x1f83d9ab, 0x5be0cd19]
  const data = bytes.slice()
  const bits = bytes.length * 8
  data.push(0x80)
  while (data.length % 64 !== 56) {
    data.push(0)
  }
  const high = Math.floor(bits / 0x100000000)
  for (const word of [high, bits >>> 0]) {
    data.push((word >>> 24) & 255, (word >>> 16) & 255, (word >>> 8) & 255, word & 255)
  }
  const w = new Array(64)
  for (let offset = 0; offset < data.length; offset += 64) {
    for (let i = 0; i < 16; i++) {
      const j = offset + i * 4
      w[i] = ((data[j] << 24) | (data[j + 1] << 16) | (data[j + 2] << 8) | data[j + 3]) | 0
    }
    for (let i = 16; i < 64; i++) {
      const s0 = daemonRotr(w[i - 15], 7) ^ daemonRotr(w[i - 15], 18) ^ (w[i - 15] >>> 3)
      const s1 = daemonRotr(w[i - 2], 17) ^ daemonRotr(w[i - 2], 19) ^ (w[i - 2] >>> 10)
      w[i] = (w[i - 16] + s0 + w[i - 7] + s1) | 0
    }
    let [a, b, c, d, e, f, g, k] = h
    for (let i = 0; i < 64; i++) {
      const t1 = (k + (daemonRotr(e, 6) ^ daemonRotr(e, 11) ^ daemonRotr(e, 25)) + ((e & f) ^ (~e & g)) + DAEMON_SHA_K[i] + w[i]) | 0
      const t2 = ((daemonRotr(a, 2) ^ daemonRotr(a, 13) ^ daemonRotr(a, 22)) + ((a & b) ^ (a & c) ^ (b & c))) | 0
      k = g
      g = f
      f = e
      e = (d + t1) | 0
      d = c
      c = b
      b = a
      a = (t1 + t2) | 0
    }
    const next = [a, b, c, d, e, f, g, k]
    for (let i = 0; i < 8; i++) {
      h[i] = (h[i] + next[i]) | 0
    }
  }
  const out = []
  for (const word of h) {
    out.push((word >>> 24) & 255, (word >>> 16) & 255, (word >>> 8) & 255, word & 255)
  }
  return out
}

function daemonHex(bytes) {
  return bytes.map(byte => byte.toString(16).padStart(2, '0')).join('')
}

/** HMAC-SHA256 of `message` keyed with `key` (both texts, taken as UTF-8), in lower-case hex. */
export function daemonHmacHex(key, message) {
  let block = daemonUtf8(key)
  if (block.length > 64) {
    block = daemonSha256(block)
  }
  while (block.length < 64) {
    block.push(0)
  }
  const inner = daemonSha256([...block.map(byte => byte ^ 0x36), ...daemonUtf8(message)])
  return daemonHex(daemonSha256([...block.map(byte => byte ^ 0x5c), ...inner]))
}

/** What the daemon must answer to `nonce` if it holds `key` (`web/auth.py: identity_proof`). */
export function daemonIdentityProof(key, nonce) {
  return daemonHmacHex(key, `ld-identity|v1|${nonce}`)
}

/**
 * 16 random bytes in hex from `crypto.getRandomValues`, or `null` where there is none: a nonce that
 * can be guessed would let a fake daemon replay a proof, so without it no proof is asked for and the
 * token is not sent (T87, H8).
 */
function daemonNonce() {
  const bytes = new Uint8Array(16)
  try {
    globalThis.crypto.getRandomValues(bytes)
  } catch {
    return null
  }
  return daemonHex(Array.from(bytes))
}

/** Equal texts, compared without stopping at the first difference. */
function daemonSame(left, right) {
  if (typeof left !== 'string' || typeof right !== 'string' || left.length !== right.length) {
    return false
  }
  let diff = 0
  for (let i = 0; i < left.length; i++) {
    diff |= left.charCodeAt(i) ^ right.charCodeAt(i)
  }
  return diff === 0
}

/**
 * Whether the daemon on the loopback port holds `key` (the token): it answers a fresh nonce with the
 * HMAC only the token's holder can compute. A proof that holds is remembered for
 * `DAEMON_PROOF_TTL_MS` (tied to the key, so a rotated token asks again) and dropped when a later
 * request does not connect; one that fails is not.
 * The request carries no `Authorization`. `false` for anything but a matching proof.
 */
async function daemonProven($, key) {
  const now = await daemonNow($)
  const tag = daemonHmacHex(key, 'ld-proof-cache|v1')
  if (STATE.proof && STATE.proof.tag === tag && now < STATE.proof.until) {
    return true
  }
  STATE.proof = null
  const nonce = daemonNonce()
  if (nonce === null) {
    return false
  }
  const answer = await daemonRequest($, `${DAEMON_IDENTITY_PATH}?nonce=${nonce}`, { method: 'GET' }, DAEMON_IDENTITY_TIMEOUT_MS)
  const proof = answer && answer.ok && answer.json ? answer.json.proof : null
  if (!daemonSame(proof, daemonIdentityProof(key, nonce))) {
    if (answer !== null && key === STATE.stored) {
      // It listens and has another token: the one kept here may be old, so it is asked for again.
      STATE.stored = null
      STATE.retryAt = now + STORED_TOKEN_RETRY_MS
    }
    return false
  }
  STATE.proof = { tag, until: now + DAEMON_PROOF_TTL_MS }
  return true
}

/**
 * `$.http.fetch` to the daemon on loopback, exactly as given (no credentials added here), within
 * `timeoutMs`. `path` is a path of the daemon, never a URL: anything that would leave
 * `127.0.0.1:<port>` is refused before any request. Resolves `{ status, ok, text, json }` (`json`
 * is `null` when the body is not JSON) for any HTTP status, and `null` when the request is refused,
 * does not complete or overruns.
 */
async function daemonRequest($, path, init, timeoutMs) {
  if (typeof path !== 'string' || !path.startsWith('/') || path.startsWith('//')) {
    return null
  }
  let url
  try {
    url = new URL(`http://${DAEMON_HOST}:${DAEMON_PORT}${path}`)
  } catch {
    return null
  }
  if (url.protocol !== 'http:' || url.hostname !== DAEMON_HOST || url.port !== String(DAEMON_PORT)) {
    return null
  }
  try {
    const response = await daemonWithin($, $.http.fetch(url.href, init), timeoutMs)
    if (!response) {
      return null
    }
    let json = null
    try {
      json = JSON.parse(response.text)
    } catch {
      json = null
    }
    return { status: response.status, ok: response.ok, text: response.text, json }
  } catch {
    return null
  }
}

/**
 * The daemon on loopback, with the token as `Bearer` **only once the daemon proved it holds the
 * token** (`daemonProven`, REQ-017): otherwise the request goes without `Authorization` and the
 * token is never sent. `init.timeoutMs` (default `DAEMON_TIMEOUT_MS`) bounds the wait; the engine
 * is not given it. Same answer as `daemonRequest`.
 */
export async function daemonFetch($, path, init = {}) {
  if (typeof path !== 'string' || !path.startsWith('/') || path.startsWith('//')) {
    return null
  }
  const { timeoutMs, ...request } = init || {}
  const limit = typeof timeoutMs === 'number' && timeoutMs > 0 ? timeoutMs : DAEMON_TIMEOUT_MS
  try {
    const secret = await token($)
    const headers = { ...(request.headers || {}) }
    if (secret && (await daemonProven($, secret))) {
      headers.Authorization = `Bearer ${secret}`
    }
    const answer = await daemonRequest($, path, { ...request, headers }, limit)
    if (answer === null) {
      // No connection: the listener may have changed, so the next request proves itself again
      // instead of trusting a proof remembered from before the failure (T87, H8).
      STATE.proof = null
    }
    return answer
  } catch {
    return null
  }
}

/** The language of the output: the `language` option (`es` or `en`), `es` otherwise. */
export function language() {
  return LANGUAGES.includes(STATE.options.language) ? STATE.options.language : 'es'
}

/**
 * The text of `key` in the output language, with each `{name}` replaced by `vars.name`.
 *
 * Falls back to the other language, then to the key itself: a missing text shows its key instead
 * of an empty line. The texts are `mod/i18n/<lang>.json`, embedded by `build_mod.py`.
 */
export function t(key, vars = {}) {
  const lang = language()
  const other = LANGUAGES.find(candidate => candidate !== lang)
  const text = (STATE.catalogs[lang] || {})[key] ?? (STATE.catalogs[other] || {})[key] ?? key
  return String(text).replace(/\{([A-Za-z0-9_]+)\}/g, (whole, name) =>
    Object.prototype.hasOwnProperty.call(vars, name) ? String(vars[name]) : whole,
  )
}

/**
 * Runs `<ld_bin> <args…>` with `$.process.run`: `ld_bin` is the interpreter of the `uv tool`
 * environment, so `['-I', '-m', 'local_delegate', 'hook', 'classify']` runs the CLI and
 * `['-I', '-c', '…']` a line of Python.
 *
 * `null` when `ld_bin` is not set, `$.process.run` is not there (outside the CLI, under a test) or
 * is refused, or the command cannot start or overruns; otherwise `{ exitCode, stdout, stderr }`,
 * whatever the exit code.
 */
export async function runLd($, args, stdin, timeoutMs) {
  const ldBin = STATE.options.ld_bin
  if (!isText(ldBin) || !Array.isArray(args)) {
    return null
  }
  const init = {}
  if (typeof stdin === 'string') {
    init.stdin = stdin
  }
  if (typeof timeoutMs === 'number') {
    init.timeoutMs = timeoutMs
  }
  try {
    const done = await $.process.run([ldBin, ...args.map(String)], init)
    return { exitCode: done.exitCode, stdout: done.stdout, stderr: done.stderr }
  } catch {
    return null
  }
}

/**
 * The absolute path of `name` inside the plugin's data folder, or `null`.
 *
 * Derived as `<CLAUDE_CONFIG_DIR or ~/.claude>/plugins/data/local-delegate-local-delegate`, the
 * folder the hooks get as `CLAUDE_PLUGIN_DATA` (T0). `name` is relative and never climbs out.
 */
export async function dataPath($, name) {
  if (!isText(name) || name.startsWith('/') || name.includes('\\') || /^[A-Za-z]:/.test(name)) {
    return null
  }
  if (name.split('/').some(part => part === '..' || part === '.' || part === '')) {
    return null
  }
  try {
    let base = await $.env.get('CLAUDE_CONFIG_DIR')
    if (!isText(base)) {
      let home = await $.env.get('USERPROFILE')
      if (!isText(home)) {
        home = await $.env.get('HOME')
      }
      if (!isText(home)) {
        return null
      }
      base = `${home.replace(/[\\/]+$/, '')}/.claude`
    }
    return `${base.replace(/[\\/]+$/, '')}/plugins/data/${DATA_FOLDER}/${name}`
  } catch {
    return null
  }
}

/**
 * Whether a person is at the prompt (T0's signal): `isInteractive` of `session.start`.
 *
 * Given that event, it answers and remembers; given any other, it answers what the session's start
 * said, and `false` before it (a `-p` run, the SDK, a test).
 */
export function hasDialog(e) {
  if (e && typeof e.isInteractive === 'boolean') {
    STATE.interactive = e.isInteractive
  }
  return STATE.interactive === true
}

/** Whether `$.process.run` answers: `<ld_bin> -I -c pass` exits with 0. */
export async function processRunWorks($) {
  const ldBin = STATE.options.ld_bin
  if (!isText(ldBin)) {
    return false
  }
  try {
    const done = await $.process.run([ldBin, '-I', '-c', 'pass'], { timeoutMs: 10000 })
    return done.exitCode === 0
  } catch {
    return false
  }
}

/**
 * The plan's interface as an object bound to one hook's `$`: `token()`, `daemonFetch(path, init)`,
 * `t(key, vars)`, `runLd(args, stdin, timeoutMs)`, `dataPath(name)`, `hasDialog(e)`,
 * `heartbeat(fields)` and `language()`.
 *
 * For a piece that passes `common` around its own top-level functions: it is built inside the
 * hook, `($, e) => work($, engineCommon($), e)`, since the engine hands `$` only to functions
 * named at the top of a file and never to a method. The named exports above are the same helpers.
 */
export function engineCommon($) {
  return {
    token: () => token($),
    daemonFetch: (path, init) => daemonFetch($, path, init),
    t,
    language,
    runLd: (args, stdin, timeoutMs) => runLd($, args, stdin, timeoutMs),
    dataPath: name => dataPath($, name),
    hasDialog,
    heartbeat: fields => heartbeat($, fields),
  }
}

/**
 * The text of a `local-delegate` tool's answer to `$.mcp.call`. FastMCP wraps the `str` a tool
 * returns in `{ "result": … }`, as `structuredContent` and as the text block's JSON; without that
 * wrapper the text blocks are taken as they come (a JSON that is not the wrapper stays as it is).
 * Trimmed; `''` when there is no text. Telling an error or an empty answer apart is the caller's.
 */
export function toolResultText(result) {
  const structured = result && result.structuredContent
  if (structured && typeof structured === 'object' && typeof structured.result === 'string') {
    return structured.result.trim()
  }
  const text = ((result && result.content) || [])
    .filter(block => block && block.type === 'text' && typeof block.text === 'string')
    .map(block => block.text)
    .join('\n')
    .trim()
  if (text.startsWith('{')) {
    try {
      const parsed = JSON.parse(text)
      if (parsed && typeof parsed === 'object' && typeof parsed.result === 'string') {
        return parsed.result.trim()
      }
    } catch {
      // not JSON: a plain text answer
    }
  }
  return text
}

/**
 * Writes this session's heartbeat, `heartbeats/<session_id>.json`, for `doctor` and the read hooks
 * (decision 9). One file per session: a session never goes by another one's heartbeat.
 *
 * Resolves the path written, or `null` when it could not be written. Never carries the token.
 */
export async function heartbeat($, fields = {}) {
  try {
    const sessionId = String(await $.session.id())
    if (!/^[A-Za-z0-9_-]{1,128}$/.test(sessionId)) {
      return null
    }
    const path = await dataPath($, `heartbeats/${sessionId}.json`)
    if (!path) {
      return null
    }
    let entrypoint = null
    try {
      entrypoint = (await $.env.get('CLAUDE_CODE_ENTRYPOINT')) || null
    } catch {
      entrypoint = null
    }
    const beat = {
      session_id: sessionId,
      version: STATE.version,
      entrypoint,
      process_run: await processRunWorks($),
      dialog: STATE.interactive === true,
      read_mod_enabled: readModOn(STATE.options),
      ...fields,
      at: new Date().toISOString(),
    }
    await $.fs.write(path, `${JSON.stringify(beat, null, 2)}\n`)
    return path
  } catch {
    return null
  }
}

// REQ-027 (T25): the general delegation switch. `local-delegate off` writes this file in the
// DEFAULT data folder and `on` deletes it; the hooks (`hook_common.delegation_off`), the server
// (`switch.py`) and this mod read the same file. The folder is resolved as `read_switch.data_dir`
// does, never from `LOCAL_DELEGATE_LOG_DIR` (T92, H1: that variable may differ between processes,
// and the switch must be one for all); `tests/test_switch.py` runs this with `node` and ties it to
// the Python.
export const DELEGATION_OFF_FILE = 'delegation-off.json'
export const MCP_SERVER_NAME = 'local-delegate'
const CLAUDE_DISABLED_KEYS = ['disabledMcpServers', 'disabledMcpjsonServers']

// `~/.claude.json`, kept while its size and mtime stay: it is read on every large read.
const DELEGATION_STATE = { claudeJson: null, claudeJsonKey: null }

// T92, H9: above this size `~/.claude.json` is not read, and `/mcp` of the project is not applied
// (as `hook_common.CLAUDE_JSON_MAX_BYTES`).
export const CLAUDE_JSON_MAX_BYTES = 8 * 1024 * 1024

// The variables these helpers read, each a literal `$.env.get` (`test_mod_static.py`); a blank or
// unreadable one is `null`.
async function delegationVars($) {
  const vars = { localAppData: null, profile: null, home: null, xdg: null }
  try { vars.localAppData = await $.env.get('LOCALAPPDATA') } catch { vars.localAppData = null }
  try { vars.profile = await $.env.get('USERPROFILE') } catch { vars.profile = null }
  try { vars.home = await $.env.get('HOME') } catch { vars.home = null }
  try { vars.xdg = await $.env.get('XDG_DATA_HOME') } catch { vars.xdg = null }
  for (const key of Object.keys(vars)) {
    vars[key] = isText(vars[key]) ? vars[key].trim() : null
  }
  return vars
}

function delegationTrim(path) {
  return path.replace(/[\\/]+$/, '')
}

/**
 * The default data folder as `read_switch.data_dir` resolves it, or `null`; never
 * `LOCAL_DELEGATE_LOG_DIR`. The mod has no platform noun: Windows is told by `USERPROFILE`, macOS
 * by a `HOME` under `/Users/`, anything else is Linux.
 */
export function delegationDataDir(vars) {
  if (vars.profile) {
    return `${delegationTrim(vars.localAppData || `${delegationTrim(vars.profile)}/AppData/Local`)}/local-delegate`
  }
  if (!vars.home) return null
  if (/^\/Users\/[^/]+/.test(vars.home)) {
    return `${delegationTrim(vars.home)}/Library/Application Support/local-delegate`
  }
  return `${delegationTrim(vars.xdg || `${delegationTrim(vars.home)}/.local/share`)}/local-delegate`
}

/** Where the switch file lives, or `null`; `vars` as `delegationVars` reads them. */
export function delegationOffPath(vars) {
  const dir = delegationDataDir(vars)
  if (!dir) return null
  return `${delegationTrim(dir)}/${DELEGATION_OFF_FILE}`
}

/** A path as a comparable key: one kind of slash, no trailing one, and lower case on Windows. */
export function delegationComparable(path, windows) {
  const slashed = String(path).replace(/\\/g, '/').replace(/\/+$/, '')
  return windows ? slashed.toLowerCase() : slashed
}

async function delegationClaudeJson($, vars) {
  const home = vars.profile || vars.home
  if (!home) return null
  const path = `${delegationTrim(home)}/.claude.json`
  try {
    const stat = await $.fs.stat(path)
    if (!stat || stat.kind !== 'file') return null
    if (typeof stat.size === 'number' && stat.size > CLAUDE_JSON_MAX_BYTES) return null
    const key = `${stat.size}:${stat.mtimeMs}`
    if (DELEGATION_STATE.claudeJsonKey !== key) {
      const data = JSON.parse(String(await $.fs.read(path)))
      DELEGATION_STATE.claudeJson = data && typeof data === 'object' ? data : null
      DELEGATION_STATE.claudeJsonKey = key
    }
    return DELEGATION_STATE.claudeJson
  } catch {
    return null
  }
}

/**
 * Whether `/mcp` turned our server off in the project of `cwd`, as `~/.claude.json` writes it: the
 * entry of `cwd` itself or, without one, of its nearest ancestor that has one (`hook_common`).
 */
export function delegationMcpDisabled(data, cwd, windows) {
  const projects = data && data.projects
  if (!projects || typeof projects !== 'object' || !isText(cwd)) return false
  const byPath = new Map()
  for (const [key, value] of Object.entries(projects)) {
    if (value && typeof value === 'object') byPath.set(delegationComparable(key, windows), value)
  }
  let candidate = delegationComparable(cwd, windows)
  const seen = new Set()
  while (!seen.has(candidate)) {
    seen.add(candidate)
    const entry = byPath.get(candidate)
    if (entry) {
      return CLAUDE_DISABLED_KEYS.some(name => Array.isArray(entry[name]) && entry[name].includes(MCP_SERVER_NAME))
    }
    const cut = candidate.lastIndexOf('/')
    if (cut > 0) candidate = candidate.slice(0, cut)
    else if (cut === 0) candidate = ''
  }
  return false
}

/**
 * Why the mod must not steer this call: `'switch'` (the general switch is off), `'mcp_disabled'`
 * (`/mcp` turned our server off in this project) or `null`. Never throws: an engine that cannot
 * answer leaves the mod as it was.
 */
export async function delegationOff($, cwd) {
  const vars = await delegationVars($)
  try {
    const path = delegationOffPath(vars)
    if (path && (await $.fs.exists(path))) return 'switch'
  } catch {
    // no `$.fs.exists`: the classifier, which reads the same file, still decides
  }
  const data = await delegationClaudeJson($, vars)
  return delegationMcpDisabled(data, cwd, Boolean(vars.profile)) ? 'mcp_disabled' : null
}

// The backend's VISIBLE state (REQ-028 of the web panel, issue #612 for the band): one slow
// probe is not «down». `web/metrics.py` serves this very block in the panel (without `export`),
// so the panel and the band decide the same from the same probes. Keep it plain ES: no imports.
// backend-view:start
export function initialView(){
  return {status:'checking', available:false, ref:null, lastGood:null, failures:0, last:null};
}

// Estado VISIBLE del backend (REQ-028), lo que pintan el badge y las filas. Un sondeo bueno lo
// deja disponible al instante; un fallo tras uno bueno conserva lo que se pintaba (y el sondeo
// bueno como referencia de las filas); el SEGUNDO fallo seguido lo pasa a caído. Sin ningún
// sondeo bueno todavía, el primer fallo es «comprobando».
export function visibleState(prev, bj){
  const THRESHOLD = 2;   // fallos seguidos antes de «caído»
  const p = prev || initialView();
  if(bj && bj.available) return {status:'connected', available:true, ref:bj, lastGood:bj, failures:0, last:bj};
  const failures = (p.failures||0) + 1;
  if(failures < THRESHOLD && p.lastGood)
    return {status:'connected', available:true, ref:p.lastGood, lastGood:p.lastGood, failures, last:bj};
  if(failures < THRESHOLD)
    return {status:'checking', available:false, ref:bj, lastGood:null, failures, last:bj};
  return {status:'down', available:false, ref:bj, lastGood:p.lastGood, failures, last:bj};
}
// backend-view:end
