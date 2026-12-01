// REQ-080/REQ-081 (SDD puesta-al-dia-board-2026-11, T63): the dashboard pane of Claude Desktop.
// Run with `claude plugin test <plugin>` after `scripts/build_mod.py` (it builds register.js).
//
// The pure parts (`dpanelModel`) are tested straight; the pane goes through the real plugin: a
// `desktop` surface attaches, the mod opens the pane, and a surface draws it from the daemon's answers.
import type { On } from 'claude-code'
import { expect, mock, test } from 'claude-code/testing'
import { daemonIdentityProof } from './common.js'
import { dpanelModel } from './desktop-panel.js'

const LD_BIN = 'C:/tools/local-delegate/python.exe'
const TOKEN = 'tok-t63-never-in-output'
const SESSION = 'sess-t63'
const OPTIONS = { ld_bin: LD_BIN, read_mod_enabled: false }

function json(body: unknown, status = 200) {
  return { status, ok: status >= 200 && status < 300, headers: {}, text: JSON.stringify(body) }
}

const READY_SNAPSHOT = { daemon: 'up', calls: 3, failed: 1, net: 12345, cost: 0.18, backend: 'ready', model: 'qwen3-8b', loading: false, task: null }

test('the model: ready, delegating with progress, down, off', () => {
  const ready = dpanelModel(READY_SNAPSHOT, null)
  expect(ready).toMatchObject({ kind: 'up', state: 'ready', calls: 3, failed: 1, net: 12345, task: null })
  const busy = dpanelModel(
    { ...READY_SNAPSHOT, backend: 'busy', task: { tool: 'local_summarize', seconds: 7, more: 1, progress: { chunk: 2, chunks: 5 } } },
    null,
  )
  expect(busy.task).toEqual({ tool: 'local_summarize', seconds: 7, progress: { value: 2, max: 5 }, more: 1 })
  expect(dpanelModel({ daemon: 'down' }, null)).toEqual({ kind: 'down' })
  // Off wins over everything: no figures, so nothing in it asks to delegate.
  expect(dpanelModel(READY_SNAPSHOT, 'switch')).toEqual({ kind: 'off', canTurnOn: true })
  expect(dpanelModel(READY_SNAPSHOT, 'mcp_disabled')).toEqual({ kind: 'off', canTurnOn: false })
})

function engine(on: On, opened: any[], withToken = true) {
  const variables = withToken ? { LOCAL_DELEGATE_WEB_TOKEN: TOKEN } : {}
  mock.env(on, variables)
  on('session.id', () => ({ value: SESSION }))
  on('session.attach', (_$, e) => ({ clientId: (e as any).clientId }) as any)
  on('http.fetch', async (_$, e) => {
    const url = new URL(e.url)
    if (url.pathname === '/api/identity') {
      const nonce = url.searchParams.get('nonce') as string
      return { value: json({ proof: daemonIdentityProof(TOKEN, nonce) }) }
    }
    if (url.pathname === '/api/stats') {
      return { value: json({ total: { calls: 4, errors: 1 }, tokens_context_net: 12345, cost: { figure: { low_bound: 0.1, estimate: 0.18 } } }) }
    }
    if (url.pathname === '/api/backend') {
      return { value: json({ available: true, running: [{ model: 'qwen3-8b', state: 'ready' }], running_ok: true, models: [] }) }
    }
    return { value: json({ inflight: [], count: 0, last_event_ts: null, last_event: null }) }
  })
  on('ui.open', (_$, e) => {
    opened.push(e)
    return { value: { isPlaced: true } } as any
  })
  on('ui.invalidate', () => ({ value: undefined }))
  on('ui.render', ($, e) => {
    const { Text } = $.ui.resolve(e)
    return h(Text, null, 'engine')
  })
}

function pane(surface: string) {
  return {
    plugin: 'local-delegate',
    component: 'Pane',
    requestId: 'local-delegate',
    surface,
    props: { title: 'local-delegate', isFocused: false, bodyColumns: 40, placement: 'dock' },
  } as any
}

async function texts($: any, props: any) {
  const ui = await $.ui.mount(props)
  const all = (await ui.findAll({ type: 'Text' })).map((n: any) => n.text as string)
  const buttons = (await ui.findAll({ type: 'Button' })).map((n: any) => n.text as string)
  const bars = (await ui.findAll({ type: 'Progress' })).length
  await ui.unmount()
  return { all, buttons, bars }
}

test('a desktop surface attaching opens the pane, which draws the data and the switch', { options: OPTIONS }, async ($, on) => {
  const opened: any[] = []
  engine(on, opened)
  await ($.session as any).attach({ surface: 'desktop', clientId: 'd1' })
  expect(opened).toHaveLength(1)
  expect(opened[0]).toMatchObject({ id: 'local-delegate' })
  const drawn = await texts($, pane('desktop'))
  const joined = drawn.all.join('|')
  expect(joined).toMatch(/Listo|Ready/)
  expect(joined).toContain('qwen3-8b')
  expect(joined).toContain('12,3k')
  // 4 attempts, 1 failed: three delegations that answered, one failed.
  expect(drawn.all).toContain('3')
  expect(drawn.all).toContain('1')
  expect(drawn.buttons).toHaveLength(1)
})

test('the terminal gets no pane and nothing changes there', { options: OPTIONS }, async ($, on) => {
  const opened: any[] = []
  engine(on, opened)
  await ($.session as any).attach({ surface: 'terminal', clientId: 't1' })
  expect(opened).toHaveLength(0)
  const drawn = await texts($, pane('terminal'))
  expect(drawn.all).toEqual(['engine'])
})

test('with status_enabled off the piece registers nothing', { options: { ...OPTIONS, status_enabled: false } }, async ($, on) => {
  const opened: any[] = []
  engine(on, opened)
  await ($.session as any).attach({ surface: 'desktop', clientId: 'd1' })
  expect(opened).toHaveLength(0)
})

test('a first read that fails still arms the refresh timer, so the pane recovers', { options: OPTIONS }, async ($, on) => {
  const opened: any[] = []
  const timers: number[] = []
  engine(on, opened, false) // no web token yet: the first read gives `false`
  on('clock.every' as any, ((_$: any, e: any) => {
    timers.push(e.ms ?? e.period ?? e.interval ?? -1)
    return { value: { cancel() {} } }
  }) as any)
  await ($.session as any).attach({ surface: 'desktop', clientId: 'd1' })
  expect(opened).toHaveLength(1)
  expect(timers).toHaveLength(1)
})
