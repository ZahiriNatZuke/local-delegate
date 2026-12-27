// REQ-016 (SDD claude-plugin-and-mods, F2-mod-core): what `mod/common.js` promises.
// Run with `claude plugin test <plugin>` after `scripts/build_mod.py` (it builds register.js).
//
// The helpers take a hook's `$`. A test holds the engine's `$`, not a plugin's, and an inline
// plugin is written to its own folder (it cannot reach `common.js`), so the helpers get a `$` made
// here with only the nouns each case needs: a noun that is missing throws when called, as
// `$.process.run` does where it is not available. The heartbeat goes through the real plugin.
import { expect, mock, test } from 'claude-code/testing'
import { daemonFetch, daemonHmacHex, daemonIdentityProof, dataPath, engineCommon, hasDialog, runLd, setup, t, token } from './common.js'
import * as commonModule from './common.js'

const LD_BIN = 'C:/tools/local-delegate/python.exe'
const TOKEN = 'tok-7f3a-never-in-output'
const OPTIONS = { options: { ld_bin: LD_BIN } } as const

function fakeEngine(variables: Record<string, string>, nouns: Record<string, unknown> = {}) {
  return { env: { get: async (name: string) => variables[name] }, ...nouns }
}

test('runLd_null_without_process_run', OPTIONS, async () => {
  setup({ ld_bin: LD_BIN }, {})
  // No `process` noun: the call throws, and runLd answers null instead.
  expect(await runLd(fakeEngine({}), ['--version'])).toBe(null)
  // A `process.run` that rejects (vetoed, cannot start, overran) is null too.
  const refused = fakeEngine({}, { process: { run: async () => Promise.reject(new Error('denied')) } })
  expect(await runLd(refused, ['--version'])).toBe(null)
  // Without `ld_bin` there is nothing to run.
  setup({}, {})
  const seen: unknown[] = []
  const works = fakeEngine({}, { process: { run: async (argv: unknown) => (seen.push(argv), { exitCode: 0 }) } })
  expect(await runLd(works, ['--version'])).toBe(null)
  expect(seen).toEqual([])
})

test('runLd runs ld_bin with the arguments given when process.run answers', OPTIONS, async () => {
  setup({ ld_bin: LD_BIN }, {})
  const seen: unknown[] = []
  const engine = fakeEngine(
    {},
    {
      process: {
        run: async (argv: unknown, init: unknown) => {
          seen.push([argv, init])
          return { exitCode: 3, stdout: 'out', stderr: 'err', isStdoutTruncated: false, isStderrTruncated: false }
        },
      },
    },
  )
  const args = ['-I', '-m', 'local_delegate', 'hook', 'classify']
  expect(await runLd(engine, args, '{}', 5000)).toEqual({ exitCode: 3, stdout: 'out', stderr: 'err' })
  expect(seen).toEqual([[[LD_BIN, ...args], { stdin: '{}', timeoutMs: 5000 }]])
})

test('engineCommon binds the helpers to one $, as the plan names them', OPTIONS, async () => {
  setup({ ld_bin: LD_BIN, language: 'en' }, { catalogs: { en: { k: 'hi {who}' } } })
  const seen: unknown[] = []
  const engine = fakeEngine(
    { CLAUDE_CONFIG_DIR: 'D:/cfg' },
    { process: { run: async (argv: unknown) => (seen.push(argv), { exitCode: 0, stdout: '', stderr: '' }) } },
  )
  const common = engineCommon(engine)
  expect(await common.dataPath('tmp/x.diff')).toBe('D:/cfg/plugins/data/local-delegate-local-delegate/tmp/x.diff')
  expect(await common.runLd(['-I', '-c', ''])).toEqual({ exitCode: 0, stdout: '', stderr: '' })
  expect(seen).toEqual([[LD_BIN, '-I', '-c', '']])
  expect(common.t('k', { who: 'you' })).toBe('hi you')
  expect(await common.token()).toBe(null)
  expect(await common.daemonFetch('http://evil.example/')).toBe(null)
})

// Issue #409 (macos-keychain): on macOS, without the variable, the token comes from the Keychain
// through `/usr/bin/security`, as `token_source` does. `security` here is a fake `process.run`.
const MAC_HOME = { HOME: '/Users/ana' }
const KEYCHAIN_ARGV = ['/usr/bin/security', 'find-generic-password', '-a', 'ana', '-s', 'local-delegate-web-token', '-w']

function keychainEngine(variables: Record<string, string>, answer: () => Promise<unknown>) {
  const seen: unknown[] = []
  const engine = fakeEngine(variables, {
    process: { run: async (argv: unknown, init: unknown) => (seen.push([argv, init]), answer()) },
  })
  return { engine, seen }
}

test('token comes from the macOS Keychain when the variable is missing, asked once', OPTIONS, async () => {
  setup({}, {})
  const { engine, seen } = keychainEngine(MAC_HOME, async () => ({ exitCode: 0, stdout: `${TOKEN}\n`, stderr: '' }))
  expect(await token(engine)).toBe(TOKEN)
  expect(await token(engine)).toBe(TOKEN)
  expect(seen).toEqual([[KEYCHAIN_ARGV, { timeoutMs: 3000 }]])
})

test('the variable wins over the Keychain, which is then not asked', OPTIONS, async () => {
  setup({}, {})
  const { engine, seen } = keychainEngine({ ...MAC_HOME, LOCAL_DELEGATE_WEB_TOKEN: 'from-env' }, async () => ({
    exitCode: 0,
    stdout: TOKEN,
    stderr: '',
  }))
  expect(await token(engine)).toBe('from-env')
  expect(seen).toEqual([])
})

test('a Keychain that fails, is empty or overruns is no token, and is not asked again', OPTIONS, async () => {
  const answers: (() => Promise<unknown>)[] = [
    async () => ({ exitCode: 44, stdout: '', stderr: 'item not found' }),
    async () => ({ exitCode: 0, stdout: '  \n', stderr: '' }),
    async () => Promise.reject(new Error('timed out')),
  ]
  for (const answer of answers) {
    setup({}, {})
    const { engine, seen } = keychainEngine(MAC_HOME, answer)
    expect(await token(engine)).toBe(null)
    expect(await token(engine)).toBe(null)
    expect(seen.length).toBe(1)
  }
})

test('outside macOS the Keychain is never asked', OPTIONS, async () => {
  for (const variables of [{ USERPROFILE: 'C:\\Users\\ana', HOME: '/Users/ana' }, { HOME: '/home/ana' }, {}]) {
    setup({}, {})
    const { engine, seen } = keychainEngine(variables, async () => ({ exitCode: 0, stdout: TOKEN, stderr: '' }))
    expect(await token(engine)).toBe(null)
    expect(seen).toEqual([])
  }
})

// REQ-009 (0.60.0): the port always demands a token and nobody has to define the variable, so without
// it our own program says it (`token --header`, which reads the store of each system).
const TOKEN_ARGV = [LD_BIN, '-I', '-m', 'local_delegate', 'token', '--header']
const WINDOWS_HOME = { USERPROFILE: 'C:\\Users\\ana' }

function programEngine(variables: Record<string, string>, answer: () => Promise<unknown>, extra: Record<string, unknown> = {}) {
  const seen: unknown[] = []
  const clock = { at: 1_000_000 }
  const engine = fakeEngine(variables, {
    process: { run: async (argv: unknown) => (seen.push(argv), answer()) },
    clock: { now: async () => clock.at },
    ...extra,
  })
  return { engine, seen, clock }
}
const printed = (value: string) => ({ exitCode: 0, stdout: `${JSON.stringify({ Authorization: `Bearer ${value}` })}\n`, stderr: '' })

test('without the variable the token comes from our program, asked once even by two hooks', OPTIONS, async () => {
  for (const variables of [WINDOWS_HOME, { HOME: '/home/ana' }]) {
    setup({ ld_bin: LD_BIN }, {})
    const { engine, seen } = programEngine(variables, async () => printed(TOKEN))
    expect(await Promise.all([token(engine), token(engine)])).toEqual([TOKEN, TOKEN])
    expect(await token(engine)).toBe(TOKEN)
    expect(seen).toEqual([TOKEN_ARGV])
  }
})

test('a program with no token is asked again later, not remembered', OPTIONS, async () => {
  const failures = [
    async () => ({ exitCode: 1, stdout: '', stderr: '' }),
    async () => ({ exitCode: 0, stdout: 'not json', stderr: '' }),
    async () => ({ exitCode: 0, stdout: '{"Authorization": "Basic x"}', stderr: '' }),
    async () => Promise.reject(new Error('timed out')),
  ]
  for (const failure of failures) {
    setup({ ld_bin: LD_BIN }, {})
    let answer: () => Promise<unknown> = failure
    const { engine, seen, clock } = programEngine(WINDOWS_HOME, () => answer())
    expect(await token(engine)).toBe(null)
    answer = async () => printed(TOKEN)
    expect(await token(engine)).toBe(null)
    expect(seen.length).toBe(1)
    clock.at += 30_000
    expect(await token(engine)).toBe(TOKEN)
  }
})

test('the variable wins over our program, and without ld_bin nothing runs', OPTIONS, async () => {
  setup({ ld_bin: LD_BIN }, {})
  const withVariable = programEngine({ LOCAL_DELEGATE_WEB_TOKEN: 'from-env' }, async () => printed(TOKEN))
  expect(await token(withVariable.engine)).toBe('from-env')
  expect(withVariable.seen).toEqual([])
  setup({}, {})
  const without = programEngine(WINDOWS_HOME, async () => printed(TOKEN))
  expect(await token(without.engine)).toBe(null)
  expect(without.seen).toEqual([])
})

test('a token the daemon does not hold is never sent and is asked for again', OPTIONS, async () => {
  setup({ ld_bin: LD_BIN }, {})
  let current = 'the-old-one'
  const sent: unknown[] = []
  const http = {
    fetch: async (url: string, init: { headers?: Record<string, string> }) => {
      if (url.includes('/api/identity')) {
        const nonce = new URL(url).searchParams.get('nonce') as string
        return { status: 200, ok: true, headers: {}, text: JSON.stringify({ proof: daemonIdentityProof(TOKEN, nonce) }) }
      }
      sent.push(init.headers?.Authorization)
      return { status: 200, ok: true, headers: {}, text: '{}' }
    },
  }
  const { engine, clock } = programEngine(WINDOWS_HOME, async () => printed(current), { http })
  await daemonFetch(engine, '/api/stats')
  current = TOKEN
  clock.at += 30_000
  await daemonFetch(engine, '/api/stats')
  expect(sent).toEqual([undefined, `Bearer ${TOKEN}`])
})

test('daemonFetch_rejects_non_loopback', OPTIONS, async () => {
  const calls: { url: string; auth: unknown }[] = []
  const engine = fakeEngine(
    { LOCAL_DELEGATE_WEB_TOKEN: TOKEN },
    {
      http: {
        fetch: async (url: string, init: { headers?: Record<string, string> }) => {
          if (url.includes('/api/identity')) {
            // REQ-017: an honest daemon proves it holds the token; the proof asks for no credential.
            expect(init.headers?.Authorization).toBe(undefined)
            const nonce = new URL(url).searchParams.get('nonce') as string
            return { status: 200, ok: true, headers: {}, text: JSON.stringify({ proof: daemonIdentityProof(TOKEN, nonce) }) }
          }
          calls.push({ url, auth: init.headers?.Authorization })
          return { status: 200, ok: true, headers: {}, text: '{"n":1}' }
        },
      },
    },
  )
  expect(await daemonFetch(engine, 'http://evil.example/api/stats')).toBe(null)
  expect(await daemonFetch(engine, '//evil.example/api/stats')).toBe(null)
  expect(await daemonFetch(engine, 'api/stats')).toBe(null)
  expect(await daemonFetch(engine, '@evil.example/x')).toBe(null)
  expect(calls).toEqual([])
  // Guard: the same helper does reach the daemon when the path is its own.
  expect(await daemonFetch(engine, '/api/stats')).toEqual({ status: 200, ok: true, text: '{"n":1}', json: { n: 1 } })
  expect(calls).toEqual([{ url: 'http://127.0.0.1:9393/api/stats', auth: `Bearer ${TOKEN}` }])
})

// REQ-017: the token only goes to a daemon that proved it holds it.
test('daemonFetch never sends the token to a daemon that cannot prove it', OPTIONS, async () => {
  // A proof remembered by the previous case (same token, within its 30 s) must not answer for this one.
  setup({ ld_bin: LD_BIN }, {})
  const seen: { url: string; auth: unknown }[] = []
  const impostor = fakeEngine(
    { LOCAL_DELEGATE_WEB_TOKEN: TOKEN },
    {
      http: {
        fetch: async (url: string, init: { headers?: Record<string, string> }) => {
          seen.push({ url, auth: init.headers?.Authorization })
          // Whoever listens first: it answers the proof with a guess, never with the right MAC.
          return { status: 200, ok: true, headers: {}, text: JSON.stringify({ proof: 'f'.repeat(64) }) }
        },
      },
    },
  )
  expect(await daemonFetch(impostor, '/api/stats')).toEqual({ status: 200, ok: true, text: '{"proof":"' + 'f'.repeat(64) + '"}', json: { proof: 'f'.repeat(64) } })
  expect(seen.length).toBe(2)
  expect(seen.every(call => call.auth === undefined)).toBe(true)
})

test('the identity proof is the HMAC-SHA256 the daemon computes', OPTIONS, async () => {
  // RFC 4231, test case 2.
  expect(daemonHmacHex('Jefe', 'what do ya want for nothing?')).toBe(
    '5bdcc146bf60754e6a042426089575c75a003f089d2739839dec58b964ec3843',
  )
  expect(daemonIdentityProof('k', 'ab')).toBe(daemonHmacHex('k', 'ld-identity|v1|ab'))
})

test('daemonFetch answers null when the daemon does not answer', OPTIONS, async () => {
  const down = fakeEngine({}, { http: { fetch: async () => Promise.reject(new Error('ECONNREFUSED')) } })
  expect(await daemonFetch(down, '/api/stats')).toBe(null)
  // No token: no Authorization header at all, never an empty one.
  const headers: unknown[] = []
  const open = fakeEngine(
    {},
    {
      http: {
        fetch: async (_url: string, init: { headers?: Record<string, string> }) => {
          headers.push(init.headers)
          return { status: 401, ok: false, headers: {}, text: 'no' }
        },
      },
    },
  )
  expect(await daemonFetch(open, '/api/stats')).toEqual({ status: 401, ok: false, text: 'no', json: null })
  expect(headers).toEqual([{}])
})

test('dataPath stays inside the plugin data folder', OPTIONS, async () => {
  const engine = fakeEngine({ CLAUDE_CONFIG_DIR: 'D:/cfg/' })
  expect(await dataPath(engine, 'heartbeats/s1.json')).toBe(
    'D:/cfg/plugins/data/local-delegate-local-delegate/heartbeats/s1.json',
  )
  expect(await dataPath(engine, '../escape.json')).toBe(null)
  expect(await dataPath(engine, 'heartbeats/../../x')).toBe(null)
  expect(await dataPath(engine, '/etc/passwd')).toBe(null)
  expect(await dataPath(engine, 'C:/x.json')).toBe(null)
  expect(await dataPath(engine, 'a\\b')).toBe(null)
  // Without CLAUDE_CONFIG_DIR, the profile's `.claude`, as Claude Code does.
  expect(await dataPath(fakeEngine({ USERPROFILE: 'C:\\Users\\me\\' }), 'x.json')).toBe(
    'C:\\Users\\me/.claude/plugins/data/local-delegate-local-delegate/x.json',
  )
  expect(await dataPath(fakeEngine({ HOME: '/home/me' }), 'x.json')).toBe(
    '/home/me/.claude/plugins/data/local-delegate-local-delegate/x.json',
  )
  expect(await dataPath(fakeEngine({}), 'x.json')).toBe(null)
})

test('t falls back to the other language, then to the key, and fills its variables', OPTIONS, async () => {
  setup({ language: 'en' }, { catalogs: { es: { 'a.only_es': 'solo {n}' }, en: { 'a.both': '{n} files of {who}' } } })
  expect(t('a.both', { n: 3, who: 'you' })).toBe('3 files of you')
  expect(t('a.only_es', { n: 1 })).toBe('solo 1')
  expect(t('a.missing')).toBe('a.missing')
  expect(t('a.both', { n: 1 })).toBe('1 files of {who}')
  setup({ language: 'fr' }, { catalogs: { es: { k: 'es' }, en: { k: 'en' } } })
  expect(t('k')).toBe('es')
})

test('hasDialog follows isInteractive of session.start', OPTIONS, async () => {
  setup({}, {})
  expect(hasDialog({})).toBe(false)
  expect(hasDialog({ isInteractive: true })).toBe(true)
  expect(hasDialog({ tool: 'Read' })).toBe(true)
  expect(hasDialog({ isInteractive: false })).toBe(false)
})

test('the heartbeat is written per session, with the pieces and never the token', OPTIONS, async ($, on) => {
  // `/cfg` is absolute on every OS (a drive-letter path is relative on Linux and macOS).
  mock.env(on, { CLAUDE_CONFIG_DIR: '/cfg', LOCAL_DELEGATE_WEB_TOKEN: TOKEN })
  const writes: { path: string; text: string }[] = []
  on('session.start', (_$, e) => ({ cwd: e.cwd }))
  on('session.id', () => ({ value: 'sess-1' }))
  on('fs.write', (_$, e) => {
    writes.push({ path: e.path, text: e.text })
    return { value: undefined }
  })
  await $.session.start({ cwd: 'D:/work', surface: null, isInteractive: false })
  expect(writes.length).toBe(1)
  // The engine hands the path resolved, in the platform's own separators (`C:\cfg\…` on Windows).
  const written = writes[0].path.split('\\').join('/')
  expect(written.endsWith('/cfg/plugins/data/local-delegate-local-delegate/heartbeats/sess-1.json')).toBe(true)
  expect(written.includes('/claude-plugin/')).toBe(false)
  const beat = JSON.parse(writes[0].text)
  expect(beat.session_id).toBe('sess-1')
  // Nothing saved: the list is empty by default, so the piece says it is off.
  expect(beat.pieces['pinned-tools']).toBe('off')
  // F2-commands' piece loads beside it, and its start ran inside its own `try`.
  expect(beat.pieces.commands).toBe('on')
  expect(beat.dialog).toBe(false)
  // Nothing answers `process.run` beneath: the heartbeat says so instead of failing.
  expect(beat.process_run).toBe(false)
  // F4-live: the read mod ships on, so with the option unset the heartbeat says it is on.
  expect(beat.read_mod_enabled).toBe(true)
  expect(typeof beat.version).toBe('string')
  expect(writes[0].text.includes(TOKEN)).toBe(false)
})

test(
  'a piece switched off is recorded off in the heartbeat',
  { options: { ld_bin: LD_BIN, pinned_tools: [] } },
  async ($, on) => {
    mock.env(on, { CLAUDE_CONFIG_DIR: '/cfg' })
    const writes: string[] = []
    on('session.start', (_$, e) => ({ cwd: e.cwd }))
    on('session.id', () => ({ value: 'sess-2' }))
    on('fs.write', (_$, e) => {
      writes.push(e.text)
      return { value: undefined }
    })
    await $.session.start({ cwd: 'D:/work', surface: 'terminal', isInteractive: true })
    const beat = JSON.parse(writes[0])
    expect(beat.pieces['pinned-tools']).toBe('off')
    expect(beat.dialog).toBe(true)
  },
)

test('toolResultText unwraps the FastMCP `{ result }` of a tool that returns str', OPTIONS, async () => {
  const unwrap = (commonModule as any).toolResultText
  expect(typeof unwrap).toBe('function')
  const text = 'Line one.\nLine two.'
  const block = { type: 'text', text: JSON.stringify({ result: text }) }
  // structuredContent first, then the text block's JSON, then the text blocks as they come
  expect(unwrap({ content: [block], structuredContent: { result: ` ${text} ` } })).toBe(text)
  expect(unwrap({ content: [block] })).toBe(text)
  expect(unwrap({ content: [{ type: 'text', text: 'plain' }, { type: 'image' }, { type: 'text', text: 'more' }] })).toBe('plain\nmore')
  expect(unwrap({ content: [{ type: 'text', text: '{"a": 1}' }] })).toBe('{"a": 1}')
  expect(unwrap({ content: [{ type: 'text', text: '{not json' }] })).toBe('{not json')
  expect(unwrap(null)).toBe('')
  expect(unwrap({})).toBe('')
})
