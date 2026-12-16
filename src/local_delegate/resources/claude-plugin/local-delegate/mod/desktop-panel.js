// mod/desktop-panel.js — a dashboard pane for Claude Desktop (REQ-080, REQ-081; SDD
// puesta-al-dia-board-2026-11, T63). What the mod API offers there: `evidence/desktop-mod-surfaces.md`.
//
// Desktop's band is one line of text. A `Pane` (`$.ui.open`, drawn by a `ui.render` hook on
// `{ component: 'Pane' }`) takes a whole tree on that surface, so this piece opens one when a
// `desktop` surface attaches (`session.attach`) and never on the terminal: nothing changes there.
// The tree is data only, no prose: state, the delegation at work with its progress, the session's
// figures, the panel address and the switch of REQ-027 (`local-delegate off` / `on`).
//
// With delegation off it draws the state and the button to turn it back on, and nothing that
// asks to delegate. Only semantic colors (`success`, `warning`, `error`) and `dimColor`, so the
// light and dark themes of Desktop decide the rest.
//
// Only `session.attach` and a timer drive it: the module may register `session.measure`, `session.end`
// and `tool.call` without a matcher once (the band has them), so this piece leaves them alone. The
// timer ends with the module.
//
// A piece of the mod: `scripts/build_mod.py` pastes it into `register.js` after `status`, whose
// helpers (`statusRead`, `statusShownBackend`, `statusSnapshot`, `statusTokens`, `statusMoney`,
// `statusDuration`) it calls; with `status` absent it registers nothing. It shares the
// `status_enabled` switch. Its top-level names carry `dpanel`, so they cannot clash with another piece's.

import { delegationOff, language, runLd, t, DAEMON_HOST, DAEMON_PORT } from './common.js'

export const DPANEL_ID = 'local-delegate'
export const DPANEL_HOT_MS = 1000
export const DPANEL_COLD_MS = 10000
const DPANEL_COLOR = { ready: 'success', shared: 'success', busy: 'warning', loading: 'warning', down: 'error' }
const DPANEL_ADDRESS = `http://${DAEMON_HOST}:${DAEMON_PORT}`

/** What the pane draws, from the status snapshot: plain data, so a test reads it without drawing. */
export function dpanelModel(snapshot, off) {
  if (off) {
    return { kind: 'off', canTurnOn: off === 'switch' }
  }
  if (!snapshot || snapshot.daemon === 'down') {
    return { kind: 'down' }
  }
  const task = snapshot.task || null
  const progress = task && task.progress ? { value: task.progress.chunk, max: task.progress.chunks } : null
  return {
    kind: 'up',
    state: snapshot.backend,
    model: snapshot.model,
    task: task ? { tool: task.tool, seconds: task.seconds, progress, more: task.more || 0 } : null,
    calls: snapshot.calls,
    failed: snapshot.failed,
    images: snapshot.images || 0,
    net: snapshot.net,
    cost: snapshot.cost,
  }
}

function dpanelLabel(key) {
  return t(`desktop.${key}`)
}

/** One row: a dim label and its value. */
function dpanelRow($, e, label, value) {
  const { Box, Text } = $.ui.resolve(e)
  return h(
    Box,
    { flexDirection: 'row', justifyContent: 'space-between', width: '100%' },
    h(Text, { dimColor: true }, label),
    h(Text, {}, value),
  )
}

/** The tree of the pane. `view` carries the button handlers. */
export function dpanelTree($, e, model, view) {
  const { Box, Text, Button, Link, Progress } = $.ui.resolve(e)
  const lang = language()
  const rows = []
  if (model.kind === 'off') {
    rows.push(h(Text, { color: 'warning' }, dpanelLabel('off')))
    if (model.canTurnOn) {
      rows.push(h(Button, { onPress: () => dpanelToggle($, view, 'on') }, dpanelLabel('turn_on')))
    }
    return h(Box, { flexDirection: 'column' }, ...rows)
  }
  if (model.kind === 'down') {
    rows.push(h(Text, { color: 'error' }, dpanelLabel('state_down')))
  } else {
    const word = dpanelLabel(`state_${model.state || 'no_data'}`)
    const color = DPANEL_COLOR[model.state]
    rows.push(h(Text, color ? { color } : { dimColor: true }, model.model ? `${word} · ${model.model}` : word))
    if (model.task) {
      const more = model.task.more ? ` +${model.task.more}` : ''
      const label = `${model.task.tool || dpanelLabel('task')} · ${statusDuration(model.task.seconds)}${more}`
      const p = model.task.progress
      rows.push(h(Progress, p ? { label, value: p.value, max: p.max } : { label }))
    }
    rows.push(dpanelRow($, e, dpanelLabel('calls'), String(model.calls)))
    if (model.failed > 0) {
      rows.push(dpanelRow($, e, dpanelLabel('failed'), String(model.failed)))
    }
    if (model.images > 0) {
      // Issue #793: the image delegations, whose saving is not measured (REQ-038).
      rows.push(dpanelRow($, e, dpanelLabel('images'), t('desktop.images_value', { n: model.images })))
    }
    rows.push(dpanelRow($, e, dpanelLabel('saved'), statusTokens(model.net, lang)))
    if (model.cost !== null && model.cost !== undefined) {
      rows.push(dpanelRow($, e, dpanelLabel('cost'), statusMoney(model.cost, lang)))
    }
  }
  rows.push(h(Link, { href: DPANEL_ADDRESS, label: dpanelLabel('panel') }))
  rows.push(h(Button, { onPress: () => dpanelToggle($, view, 'off') }, dpanelLabel('turn_off')))
  return h(Box, { flexDirection: 'column' }, ...rows)
}

async function dpanelOffNow($) {
  let cwd = null
  try {
    cwd = await $.session.cwd()
  } catch {
    cwd = null
  }
  try {
    return (await delegationOff($, cwd)) || null
  } catch {
    return null
  }
}

/** Reads the daemon and the switch; redraws only when the picture changed. */
async function dpanelRefresh($, view, full) {
  if (view.stopped || view.reading) {
    return
  }
  view.reading = true
  try {
    if (!(await statusRead($, view.status, full))) {
      return
    }
    view.snapshot = statusSnapshot(view.status.stats, statusShownBackend(view.status), view.status.inflight)
    view.off = await dpanelOffNow($)
    const picture = JSON.stringify([view.snapshot, view.off])
    if (picture !== view.picture) {
      view.picture = picture
      await $.ui.invalidate('ui.render')
    }
    const hot = Boolean(view.snapshot) && (view.snapshot.backend === 'busy' || view.snapshot.loading === true)
    dpanelArm($, view, hot ? DPANEL_HOT_MS : DPANEL_COLD_MS)
  } catch {
    // The pane is a courtesy: a failed beat waits for the next one.
  } finally {
    view.reading = false
    // A failed first read (no token yet, no session id) must not leave the pane without a beat.
    if (!view.timer) {
      dpanelArm($, view, DPANEL_COLD_MS)
    }
  }
}

function dpanelArm($, view, period) {
  if (view.stopped || (view.timer && view.period === period)) {
    return
  }
  dpanelCancel(view)
  view.period = period
  view.timer = $.clock.every(period, () => dpanelRefresh($, view, true))
}

function dpanelCancel(view) {
  if (view.timer) {
    try {
      view.timer.cancel()
    } catch {
      // A timer the engine already dropped.
    }
  }
  view.timer = null
  view.period = 0
}

/** Turns delegation `on` or `off` through the CLI, the same switch file as the hooks and the server. */
async function dpanelToggle($, view, which) {
  await runLd($, ['-I', '-m', 'local_delegate', which], undefined, 10000)
  view.picture = null
  await dpanelRefresh($, view, true)
}

/** Registers the attach hook, the refreshes and the hook that draws the pane. */
export function register(on, options) {
  if (options.status_enabled === false || typeof statusRead !== 'function') {
    return
  }
  const view = {
    status: { stats: null, backend: null, backendView: null, inflight: null },
    snapshot: null,
    off: null,
    picture: null,
    opened: false,
    reading: false,
    stopped: false,
    timer: null,
    period: 0,
  }
  on('session.attach', async ($, e, next) => {
    const attached = await next(e)
    if (e.surface === 'desktop' && !view.opened && !view.stopped) {
      view.opened = true
      try {
        await $.ui.open({ id: DPANEL_ID, title: t('status.name'), placement: 'widget' })
        await dpanelRefresh($, view, true)
      } catch {
        // No pane: the band still shows the state.
      }
    }
    return attached
  })
  on('ui.render', { component: 'Pane', requestId: DPANEL_ID }, async ($, e, next) => {
    if (e.surface !== 'desktop' || view.snapshot === null) {
      return next(e)
    }
    return dpanelTree($, e, dpanelModel(view.snapshot, view.off), view)
  })
}
