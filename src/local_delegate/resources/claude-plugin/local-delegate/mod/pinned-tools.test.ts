// REQ-013 (SDD claude-plugin-and-mods, F2-mod-core): the pinned tools leave ToolSearch.
// Run with `claude plugin test <plugin>` after `scripts/build_mod.py` (it builds register.js).
import type { On } from 'claude-code'
import { expect, test } from 'claude-code/testing'
import { register } from './pinned-tools.js'

const LD_BIN = 'C:/tools/local-delegate/python.exe'
const PROVIDER = { plugin: 'mcp:local-delegate', tier: 'user' } as const
// The list is empty by default: the cases that exercise pinning set it by hand.
const PINNED = ['local_summarize', 'local_extract', 'local_lint_summary', 'local_commit_msg']

function describeAs(name: string) {
  return { tool: name, description: `${name} does things`, isDeferred: true, provider: PROVIDER } as const
}

// Beneath the plugin, this hook stands for the engine: every MCP tool waits behind ToolSearch.
function engineDefers(on: On) {
  on('tool.describe', (_$, e) => ({
    description: e.description,
    isDeferred: true,
  }))
}

test('by default nothing is pinned', { options: { ld_bin: LD_BIN } }, async ($, on) => {
  engineDefers(on)
  for (const name of PINNED) {
    const described = await $.tool.describe(describeAs(`mcp__local-delegate__${name}`))
    expect(described.isDeferred).toBe(true)
  }
})

test('the listed tools are pinned, the rest stay deferred', { options: { ld_bin: LD_BIN, pinned_tools: PINNED } }, async ($, on) => {
  engineDefers(on)
  for (const name of PINNED) {
    const described = await $.tool.describe(describeAs(`mcp__local-delegate__${name}`))
    expect(described.isDeferred).toBe(false)
    expect(described.description).toBe(`mcp__local-delegate__${name} does things`)
  }
  // Control: a tool of ours that is not in the list keeps the engine's placement.
  const other = await $.tool.describe(describeAs('mcp__local-delegate__local_translate'))
  expect(other.isDeferred).toBe(true)
})

test('an empty list turns the piece off', { options: { ld_bin: LD_BIN, pinned_tools: [] } }, async ($, on) => {
  engineDefers(on)
  const described = await $.tool.describe(describeAs('mcp__local-delegate__local_summarize'))
  expect(described.isDeferred).toBe(true)
})

test(
  'a tool of another server is never pinned, even if listed',
  { options: { ld_bin: LD_BIN, pinned_tools: ['mcp__github__get_file_contents', 'local_translate', 'Read'] } },
  async ($, on) => {
    engineDefers(on)
    const foreign = await $.tool.describe(describeAs('mcp__github__get_file_contents'))
    expect(foreign.isDeferred).toBe(true)
    // Guard: the same list did pin the valid entry, so the test reached the piece.
    const ours = await $.tool.describe(describeAs('mcp__local-delegate__local_translate'))
    expect(ours.isDeferred).toBe(false)
    const summarize = await $.tool.describe(describeAs('mcp__local-delegate__local_summarize'))
    expect(summarize.isDeferred).toBe(true)
  },
)

// T92, H4: with delegation switched off the piece pins nothing. Driven by hand, as read.test.ts does,
// so the switch file and the variables are this test's own.
const SWITCH_VARS: Record<string, string> = { USERPROFILE: 'C:/Users/u', LOCALAPPDATA: 'C:/Users/u/AppData/Local' }
const SWITCH_FILE = 'C:/Users/u/AppData/Local/local-delegate/delegation-off.json'

async function describeByHand(files: Map<string, string>, name: string) {
  const hooks: any[] = []
  register((event: string, matcher: any, hook: any) => hooks.push({ event, matcher, hook }), { pinned_tools: PINNED })
  const entry = hooks.find(h => h.event === 'tool.describe')
  const $ = {
    session: { cwd: async () => 'C:/work' },
    env: { get: async (key: string) => SWITCH_VARS[key] },
    fs: {
      exists: async (p: string) => files.has(p),
      stat: async (p: string) => {
        if (!files.has(p)) throw new Error('ENOENT')
        return { kind: 'file', size: files.get(p)!.length, mtimeMs: 0, isLink: false }
      },
      read: async (p: string) => files.get(p),
    },
  }
  return entry.hook($, describeAs(name), async (e: any) => ({ description: e.description, isDeferred: true }))
}

test('with the switch off nothing is pinned', async () => {
  const off = await describeByHand(new Map([[SWITCH_FILE, '{}']]), 'mcp__local-delegate__local_summarize')
  expect(off.isDeferred).toBe(true)
  // Control: the same call with the switch on is pinned, so the file is what decided.
  const on = await describeByHand(new Map(), 'mcp__local-delegate__local_summarize')
  expect(on.isDeferred).toBe(false)
})

test('with /mcp disabling our server in the project nothing is pinned', async () => {
  const claude = JSON.stringify({ projects: { 'C:/work': { disabledMcpServers: ['local-delegate'] } } })
  const off = await describeByHand(new Map([['C:/Users/u/.claude.json', claude]]), 'mcp__local-delegate__local_extract')
  expect(off.isDeferred).toBe(true)
})
