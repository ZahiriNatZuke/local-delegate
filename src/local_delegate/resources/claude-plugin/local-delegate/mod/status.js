// mod/status.js — what local-delegate is doing in this session, in a band above the prompt (REQ-017;
// SDD claude-plugin-and-mods, batches F3-status and F4-band).
//
// The piece asks the daemon three things and keeps the answer for the band:
//   - `/api/stats?session=<id>`: this session's delegations (`total.calls` minus `total.errors`: an
//     attempt that failed, above all one that never reached the backend, is not a delegation; the
//     failures are shown apart, issue #436), the context they saved
//     (`tokens_context_net`, the panel's KPI) and, when `recompute-cost` left its figures, what that
//     is worth at API prices (`cost.figure.estimate`).
//   - `/api/backend`: whether the local backend answers and which model it has mounted (or is still
//     loading: a `running` entry whose state is not `ready`). A model in `starting` reads as
//     «loading» (` ◔ CARGANDO `) unless this session is delegating, also when the probe of
//     `/v1/models` failed and only `/running` answered (issue #628): «down» is for a backend that
//     does not answer.
//   - `/api/inflight?session=<id>`: the delegations running right now, each with its tool, its
//     `elapsed_s` and whether this session asked for it (`mine`, issue #442). Only this session's
//     own make the band say «delegating» with the tool, the time and the chunks; when the backend
//     works for another session alone, the band says just that (` ● LISTO ` and «en uso por otra
//     sesión», state `shared`), with nothing of the other session's call.
//
// When it asks (F4-band, live refresh):
//   - after each `session.measure` (every main-thread turn) and when a call to a local-delegate tool
//     answers: the three of them;
//   - on a `$.clock.every` timer, `/api/backend` and `/api/inflight` alone (plain HTTP to the daemon,
//     never a process): every second while a delegation runs or the backend is loading a model, so
//     the band shows the mounted model and the tool at work as they happen, not when the turn ends;
//     every 30 seconds otherwise, which catches what this session does not cause (the backend going
//     down, a model unloaded by its TTL, another session's delegation) for two loopback requests.
//     A call to a local-delegate tool switches to the quick pace at once. The band is redrawn only
//     when the answer changed, the session's figures are asked again when the last delegation ends,
//     and the timer stops at `session.end` (and with the module, on a reload).
//
// How it looks depends on the surface (`e.surface`):
//   - terminal, `status_style: bar` (the default): one row with the theme's message background, a
//     state chip in inverse video (` ● LISTO `, ` ◐ DELEGANDO `, ` ◔ CARGANDO `, ` ○ CAÍDO `,
//     ` ◌ SIN DATOS `, ` ○ SIN SERVICIO `), the model dim, the tool at work, the figures bold with
//     dim labels, and the read mode dim on the right. No empty row above or below: the background
//     sets it apart.
//   - terminal, `status_style: line`: a dim `─` rule as wide as the band over one plain line,
//     `local-delegate · ● qwen3-8b listo · 3 delegaciones · 12,3k tokens ahorrados ≈ $0,18 ·
//     lecturas: pregunta`, color only on the dot (all of it red when the backend is down). The rule
//     stays because a line without a background would read as the last line of the chat.
//   - any other surface (Claude Desktop): one line of text in two tones, like the app's own
//     (`local-delegate · ● Listo · qwen3-8b · 3 delegaciones · ...`), and the read mode dim on the
//     right; no pill, no link, no typography props (see `statusDesktopTree`). Its `·` sits between
//     en spaces and its width is counted in its own letter (`statusDesktopCells`).
// The read mode follows `hasDialog()`: with a person at the prompt the read mod asks before it
// summarizes («lecturas: pregunta»), without one it summarizes on its own («lecturas: resume solo»).
// While delegating the dot turns (◐◓◑◒) with the seconds the oldest call has run, so the turn costs
// no redraw of its own. When the band is narrow the least important parts go first. The Claude
// quota is NOT here: the person's own status line shows it.
//
// Why a band (`ui.render` on `AbovePrompt`) and not `$.ui.status`: `$.ui.status(text)` takes text
// alone, and the engine (2.1.308) pins it as a notice with no color, drawn like every pinned notice
// as `⚠ <plugin>: <text>` in the theme's `warning` color. The band takes a tree whose colors are
// theme keys, so it follows the person's light or dark theme.
//
// No token: nothing is asked and the band is left to the engine. A daemon that does not answer the
// stats: the band says so. Switched off by the `status_enabled` option (`register.js` does not call
// `register` then).
//
// A piece of the mod: `scripts/build_mod.py` pastes it into `register.js`, which calls its
// `register` inside its own `try`. It only declares at load, so loading it cannot throw. Its
// top-level names carry `status`, so they cannot clash with another piece's.

import { daemonFetch, hasDialog, language, readModOn, t, token, visibleState } from './common.js'

export const STATUS_SWITCH = 'status_enabled'
export const STATUS_STYLE = 'status_style'

const STATUS_SESSION_ID = /^[A-Za-z0-9_-]{1,128}$/
// The most the band waits for each daemon answer: a daemon that does not answer must leave the band
// as it was, not hold its refresh (`daemonFetch` would otherwise wait its own, longer, limit).
const STATUS_FETCH_TIMEOUT_MS = 4000
const STATUS_MODEL_WIDTH = 28
const STATUS_SEPARATOR = ' · '
// Desktop (F4-desktop-spacing, live 2026-10-23: «textos que quedan muy juntos»): its proportional
// letter draws a plain space narrow, so ` · ` read as one smudge. An en space (U+2002) is half an em
// wide whatever the font's own space is, and CSS does not collapse it (only space, tab and line
// breaks collapse), so it survives at the edge of an inline span. A thin space (U+2009) would be
// narrower than the plain one: the opposite of what was asked. The dot is bound to its word with a
// no-break space (U+00A0): the same width as a space, but the two never part.
const STATUS_DESKTOP_SEPARATOR = ' · '
const STATUS_DESKTOP_BIND = ' '
// Desktop's `bodyColumns` counts cells of the app's monospace font (`e.viewport` does too: width
// over the code font's advance), but the band is drawn in its proportional letter, which takes about
// three quarters of a cell (live capture: ~6.1 px a character, in a band whose cells measure 8 to
// 9.8 px). Counting a character as 0.75 of a cell keeps the figures that do fit and still errs on the
// wide side; the en space counts a whole cell. Whatever is left over, `truncate-end` cuts, on one row.
const STATUS_DESKTOP_CELL = 0.75
const STATUS_DESKTOP_WIDE = 1
const STATUS_RULE = '─'
const STATUS_TOOL_PREFIX = 'mcp__local-delegate__'
const STATUS_TOOL = /^mcp__local-delegate__/
const STATUS_HOT_MS = 1000
const STATUS_COLD_MS = 30000

// The glyphs carry the state on their own, for a terminal without color. `shared` (the backend
// works for another session, issue #442) is still ready for this one: the same dot and color.
// `loading` (a model is starting, issue #628) has a dot of its own, from the block of the spinner's.
const STATUS_GLYPH = { ready: '●', shared: '●', loading: '◔', down: '○', none: '◌' }
const STATUS_SPIN = ['◐', '◓', '◑', '◒']
const STATUS_COLOR = { ready: 'success', shared: 'success', busy: 'warning', loading: 'warning', down: 'error' }

/** A token count in a few characters: `850`, `12.3k`, `456k`, `1.2M` (`,` as the decimal in es). */
export function statusTokens(value, lang) {
  const sign = value < 0 ? '-' : ''
  const size = Math.abs(Math.round(value))
  let text
  if (size < 1000) {
    text = String(size)
  } else if (size < 100000) {
    text = `${(size / 1000).toFixed(1)}k`
  } else if (size < 1000000) {
    text = `${Math.round(size / 1000)}k`
  } else {
    text = `${(size / 1000000).toFixed(1)}M`
  }
  text = text.replace(/\.0(?=[kM])/, '')
  return sign + (lang === 'es' ? text.replace('.', ',') : text)
}

/** Dollars with two decimals: `$0.18`, `$0,18` in es. */
export function statusMoney(value, lang) {
  const text = value.toFixed(2)
  return `$${lang === 'es' ? text.replace('.', ',') : text}`
}

function statusNumber(value) {
  return typeof value === 'number' && Number.isFinite(value) ? value : null
}

function statusCut(name) {
  return name.length > STATUS_MODEL_WIDTH ? `${name.slice(0, STATUS_MODEL_WIDTH - 1)}…` : name
}

/** The mounted model's name, cut to a few characters, or `null`. */
function statusModelName(running) {
  const entry = running.find(item => item && item.state === 'ready') || running[0]
  const name = entry && typeof entry.model === 'string' ? entry.model.trim() : ''
  return name ? statusCut(name) : null
}

/**
 * How far a delegation split in chunks has got (`chunks` and the 1-based `chunk` that
 * `/api/inflight` lists), or `null`: one chunk, or none named, is no progress to show.
 */
function statusProgress(item) {
  const chunks = statusNumber(item.chunks)
  const chunk = statusNumber(item.chunk)
  if (chunks === null || chunk === null || chunks <= 1 || chunk < 1) {
    return null
  }
  const total = Math.floor(chunks)
  const progress = { chunk: Math.min(Math.floor(chunk), total), chunks: total }
  // A chunk split again (`part`/`parts`, only while it lasts): `3/4 · dividido en 3 · parte 2`.
  const part = statusNumber(item.part)
  const parts = statusNumber(item.parts)
  if (part !== null && parts !== null && part >= 1 && parts >= 2) {
    progress.parts = Math.floor(parts)
    progress.part = Math.min(Math.floor(part), progress.parts)
  }
  return progress
}

// Which delegation the band names first, by its `state` in `/api/inflight` (issue #477): the one at
// the backend, then one retrying a piece, then one waiting for llama-swap to switch models
// (`waiting_backend`, concurrency PC+Mac), then one waiting in the queue. A daemon from before #477
// sends no `state`: every entry ranks the same and the oldest goes, as it did. A state this mod
// does not know ranks as `running`.
const STATUS_STATE_RANK = { running: 0, retrying: 1, waiting_backend: 2, queued: 3 }
const STATUS_WAITING_STATES = new Set(['queued', 'retrying', 'waiting_backend'])

function statusRank(item) {
  return STATUS_STATE_RANK[item.state] ?? 0
}

/**
 * The delegation the band names as `{ tool, seconds, more, model, progress, waiting }`, or `null`:
 * the oldest among the ones the backend is processing, or else the oldest waiting. `waiting` is
 * `queued`, `retrying` or `waiting_backend` when that is what the named one is doing, `null`
 * otherwise. `model` is always the REQUESTED model, never the one llama-swap has loaded.
 */
function statusTask(list) {
  const items = list.filter(item => item && typeof item === 'object')
  if (items.length === 0) {
    return null
  }
  const oldest = items.reduce((a, b) => {
    const rank = statusRank(b) - statusRank(a)
    if (rank !== 0) {
      return rank < 0 ? b : a
    }
    return (statusNumber(b.elapsed_s) ?? 0) > (statusNumber(a.elapsed_s) ?? 0) ? b : a
  })
  const raw = typeof oldest.tool === 'string' ? oldest.tool.trim() : ''
  const tool = raw.startsWith(STATUS_TOOL_PREFIX) ? raw.slice(STATUS_TOOL_PREFIX.length) : raw
  const model = typeof oldest.model === 'string' && oldest.model.trim() ? statusCut(oldest.model.trim()) : null
  return {
    tool: tool || null,
    seconds: Math.max(0, Math.floor(statusNumber(oldest.elapsed_s) ?? 0)),
    more: items.length - 1,
    model,
    progress: statusProgress(oldest),
    // A split chunk already says it with its parts: no «dividiendo» on top of them.
    waiting: STATUS_WAITING_STATES.has(oldest.state) && !(oldest.state === 'retrying' && statusProgress(oldest)?.parts)
      ? oldest.state
      : null,
  }
}

/**
 * This session's own delegations in flight (`own`, `ownCount`) and how many of other sessions
 * (`others`), from `/api/inflight?session=<id>` (issue #442). An entry is this session's only when
 * the daemon marks it `mine: true`: one without a known session is never taken for its own. A
 * daemon from before #442 marks none and sends no `mine_count`: then all count as this session's,
 * as they did.
 */
export function statusInflight(inflight) {
  const list = inflight && Array.isArray(inflight.inflight) ? inflight.inflight : []
  const count = inflight ? statusNumber(inflight.count) ?? list.length : 0
  const mineCount = inflight ? statusNumber(inflight.mine_count) : null
  if (mineCount === null) {
    return { own: list, ownCount: count, others: 0 }
  }
  const own = list.filter(item => item && item.mine === true)
  return { own, ownCount: mineCount, others: Math.max(0, count - mineCount) }
}

/**
 * What the band shows, from the daemon's three answers (each a parsed body or `null`).
 *
 * `{ daemon: 'down' }` when the stats are not there; otherwise the figures, the backend's state
 * (`ready`, `busy` with a delegation of this session, `loading` while a model is starting and this
 * session delegates nothing, `shared` when only other sessions' run, `down`, or `null` when
 * `/api/backend` did not answer), the model, whether the backend is still loading one, and this
 * session's oldest delegation in flight.
 */
export function statusSnapshot(stats, backend, inflight) {
  const net = stats ? statusNumber(stats.tokens_context_net) : null
  if (net === null) {
    return { daemon: 'down' }
  }
  // `total.calls` counts attempts; the band counts the delegations that answered and shows the
  // failed ones apart (issue #436: 17 «delegaciones» with the backend down, 2 real).
  const attempts = statusNumber(stats.total && stats.total.calls) ?? 0
  const failed = Math.min(attempts, Math.max(0, statusNumber(stats.total && stats.total.errors) ?? 0))
  const calls = attempts - failed
  // Issue #793: the image delegations that answered; their saving is not measured (REQ-038).
  const images = Math.min(calls, Math.max(0, statusNumber(stats.total && stats.total.image_calls) ?? 0))
  const figure = stats.cost && stats.cost.figure
  const cost = figure ? statusNumber(figure.estimate) : null
  const running = backend && Array.isArray(backend.running) ? backend.running : []
  const { own, ownCount, others } = statusInflight(inflight)
  // The model llama-swap is starting, if any (issue #628). The daemon sends `running` also when the
  // probe of `/v1/models` failed but the backend took the connection: a backend that answers
  // `/running` with a model on its way up is loading, not down.
  const starting = running.find(item => item && item.state === 'starting') || null
  let state = null
  let task = null
  if (backend && typeof backend.available === 'boolean') {
    if (!backend.available) {
      state = starting ? 'loading' : 'down'
    } else if (ownCount > 0) {
      state = 'busy'
      task = statusTask(own) || { tool: null, seconds: 0, more: Math.max(0, ownCount - 1), model: null, progress: null, waiting: null }
    } else if (starting) {
      state = 'loading'
    } else if (others > 0) {
      state = 'shared'
    } else {
      state = 'ready'
    }
  }
  const loading = running.some(item => item && typeof item.state === 'string' && item.state !== 'ready')
  // A call that waits for llama-swap to switch models names the model it ASKED for: the loaded
  // one is the one it waits behind (seen on 2026-10-28).
  const waitingBackend = task && task.waiting === 'waiting_backend' && task.model
  // While loading, the model named is the one that is starting, not one already mounted.
  const mounted = state === 'loading' ? statusModelName([starting]) : statusModelName(running)
  const model = waitingBackend || mounted || (task && task.model) || null
  return { daemon: 'up', calls, failed, images, net, cost, backend: state, model, loading, task }
}

/** `asks`, `auto`, or `null` when the mod does not steer the reads. */
function statusReadMode(options) {
  if (!readModOn(options)) {
    return null
  }
  return hasDialog() ? 'asks' : 'auto'
}

/** The dot: the turning one while delegating (one step per second the oldest call has run). */
function statusGlyph(snapshot) {
  if (snapshot.daemon === 'down' || snapshot.backend === 'down') {
    return STATUS_GLYPH.down
  }
  if (snapshot.backend === 'busy') {
    return STATUS_SPIN[(snapshot.task ? snapshot.task.seconds : 0) % STATUS_SPIN.length]
  }
  return STATUS_GLYPH[snapshot.backend] || STATUS_GLYPH.none
}

// A part is `{ joint, rank, pieces }`: `joint` goes before it (dim), each piece is
// `{ text, color?, dim?, bold?, ... }`, and `rank` says which parts go first when the band is
// narrow (higher goes first; rank 0 always stays).
function statusPart(rank, joint, ...pieces) {
  return { rank, joint, pieces }
}

/** The note of `shared`, dim: «en uso por otra sesión». Nothing of the other session's call. */
function statusSharedPart(joint) {
  return { ...statusPart(1, joint, { text: t('status.shared_note'), dim: true }), kind: 'shared' }
}

/** How long a delegation has run: `14 s` under a minute, `3 min 16 s` (`3m 16s`) from there. */
function statusDuration(seconds) {
  if (seconds < 60) {
    return t('status.seconds', { n: seconds })
  }
  return t('status.minutes', { m: Math.floor(seconds / 60), s: seconds % 60 })
}

// The tool at work: its name, its chunk when it is split (`7/9`), and how long
// it has run, dim: `local_summarize 7/9 · 3 min 16 s`, or `local_summarize 14 s` in one piece.
function statusTaskPieces(task, moreKey = 'status.more', separator = STATUS_SEPARATOR) {
  const pieces = []
  if (task.tool) {
    pieces.push({ text: task.tool })
  }
  if (task.progress) {
    const split = task.progress.parts
      ? `${separator}${t('status.part', { parts: task.progress.parts, part: task.progress.part })}`
      : ''
    const progress = `${task.progress.chunk}/${task.progress.chunks}${split}`
    pieces.push({ text: task.tool ? ` ${progress}` : progress })
  }
  const time = statusDuration(task.seconds)
  const lead = task.progress ? separator : task.tool ? ' ' : ''
  // Issue #477: a named delegation that is not at the backend says so: `local_summarize · en cola · 4 min 0 s`.
  const waiting = task.waiting ? `${task.progress || task.tool ? separator : ''}${t(`status.${task.waiting}`)}${separator}` : ''
  pieces.push({ text: waiting ? `${waiting}${time}` : `${lead}${time}`, dim: true })
  if (task.more > 0) {
    pieces.push({ text: ` ${t(moreKey, { n: task.more })}`, dim: true })
  }
  return pieces
}

/**
 * The figures as parts: `3 delegaciones · 12,3k tokens ahorrados ≈ $0,18`, with the failed
 * attempts apart when there are any (`2 delegaciones · 15 fallidas · …`), or the empty note.
 */
function statusFigures(snapshot, lang, joint, separator = STATUS_SEPARATOR) {
  const failed = snapshot.failed > 0 ? snapshot.failed : 0
  if (snapshot.calls <= 0 && failed <= 0) {
    return [{ ...statusPart(2, joint, { text: t('status.empty'), dim: true }), kind: 'empty' }]
  }
  const label = snapshot.calls === 1 ? t('status.calls_label_one') : t('status.calls_label')
  const parts = [
    { ...statusPart(2, joint, { text: String(snapshot.calls), bold: true }, { text: ` ${label}`, dim: true }), kind: 'calls' },
  ]
  // Issue #793: a session that only describes images would show «0 tokens saved» and nothing
  // else; say how many of the delegations are images, whose saving is not measured.
  const images = snapshot.images > 0 ? Math.min(snapshot.images, snapshot.calls) : 0
  if (images > 0) {
    parts.push({ ...statusPart(3, ' ', { text: t('status.images_unmeasured', { n: images }), dim: true }), kind: 'images' })
  }
  if (failed > 0) {
    const failedLabel = failed === 1 ? t('status.failed_label_one') : t('status.failed_label')
    parts.push({ ...statusPart(3, separator, { text: String(failed), bold: true }, { text: ` ${failedLabel}`, dim: true }), kind: 'failed' })
  }
  if (snapshot.calls <= 0) {
    return parts
  }
  parts.push(
    statusPart(
      3,
      separator,
      { text: statusTokens(snapshot.net, lang), bold: true },
      { text: ` ${t('status.saved_label')}`, dim: true },
    ),
  )
  if (snapshot.cost !== null && snapshot.cost >= 0.005) {
    parts.push({ ...statusPart(4, ' ', { text: `≈ ${statusMoney(snapshot.cost, lang)}`, dim: true }), kind: 'cost' })
  }
  return parts
}

/** The terminal line's parts (`status_style: line`). */
export function statusLineParts(snapshot, options, lang) {
  const parts = [statusPart(0, '', { text: t('status.name'), dim: true })]
  const glyph = statusGlyph(snapshot)
  if (snapshot.daemon === 'down') {
    parts.push(statusPart(0, STATUS_SEPARATOR, { text: `${glyph} ${t('status.daemon_down')}`, color: 'error' }))
    return parts
  }
  if (snapshot.backend === 'down') {
    parts.push(statusPart(0, STATUS_SEPARATOR, { text: `${glyph} ${t('status.down')}`, color: 'error' }))
  } else if (snapshot.backend === null) {
    parts.push(statusPart(0, STATUS_SEPARATOR, { text: `${glyph} ${t('status.no_data')}`, dim: true }))
  } else {
    const busy = snapshot.backend === 'busy'
    const verb = busy ? 'busy' : snapshot.backend === 'loading' ? 'loading' : 'ready'
    const words = snapshot.model ? t(`status.${verb}_model`, { model: snapshot.model }) : t(`status.${verb}`)
    parts.push(statusPart(0, STATUS_SEPARATOR, { text: glyph, color: STATUS_COLOR[snapshot.backend] }, { text: ` ${words}` }))
    if (busy && snapshot.task) {
      parts.push(statusPart(1, STATUS_SEPARATOR, ...statusTaskPieces(snapshot.task)))
    }
    if (snapshot.backend === 'shared') {
      parts.push(statusSharedPart(STATUS_SEPARATOR))
    }
  }
  parts.push(...statusFigures(snapshot, lang, STATUS_SEPARATOR))
  const mode = statusReadMode(options)
  if (mode) {
    parts.push(statusPart(5, STATUS_SEPARATOR, { text: t(`status.reads_${mode}`), dim: true }))
  }
  return parts
}

/** The chip of the bar: its text and its props. */
function statusChip(snapshot) {
  const glyph = statusGlyph(snapshot)
  if (snapshot.daemon === 'down') {
    return { text: ` ${glyph} ${t('status.chip_daemon_down')} `, color: 'error' }
  }
  if (snapshot.backend === null) {
    return { text: ` ${glyph} ${t('status.chip_no_data')} `, dim: true }
  }
  const chip = snapshot.backend === 'busy' && snapshot.task && snapshot.task.waiting === 'waiting_backend'
    ? 'waiting_backend'
    : snapshot.backend
  return { text: ` ${glyph} ${t(`status.chip_${chip}`)} `, color: STATUS_COLOR[snapshot.backend] }
}

/** The bar's left parts (`status_style: bar`) and its read mode, for the right side. */
export function statusBarParts(snapshot, options, lang) {
  const parts = [statusPart(0, '', { ...statusChip(snapshot), inverse: true, bold: true })]
  if (snapshot.daemon === 'down') {
    return { parts, right: null }
  }
  if (snapshot.model && snapshot.backend !== 'down') {
    parts.push({ ...statusPart(1, ' ', { text: snapshot.model, dim: true }), kind: 'model' })
  }
  if (snapshot.backend === 'busy' && snapshot.task) {
    parts.push({ ...statusPart(1, STATUS_SEPARATOR, ...statusTaskPieces(snapshot.task)), kind: 'task' })
  }
  if (snapshot.backend === 'shared') {
    parts.push(statusSharedPart(STATUS_SEPARATOR))
  }
  parts.push(...statusFigures(snapshot, lang, STATUS_SEPARATOR))
  const mode = statusReadMode(options)
  const right = mode ? statusPart(5, ' ', { text: t(`status.reads_${mode}`), dim: true }) : null
  return { parts, right }
}

/** A text's width in terminal cells: one a character. */
function statusCells(text) {
  return text.length
}

/** A text's width in Desktop, in cells of its monospace font (see `STATUS_DESKTOP_CELL`). */
export function statusDesktopCells(text) {
  let cells = 0
  for (const char of text) {
    cells += char === ' ' ? STATUS_DESKTOP_WIDE : STATUS_DESKTOP_CELL
  }
  return cells
}

function statusWidth(list, measure) {
  return list.reduce((sum, part) => sum + measure(part.joint) + part.pieces.reduce((n, piece) => n + measure(piece.text), 0), 0)
}

/**
 * The parts that fit in `columns` cells, dropping the highest ranks first (rank 0 always stays).
 * `extra` counts the cells the tree adds around them (padding); `measure` gives a text's width in
 * cells (one a character in the terminal, `statusDesktopCells` in Desktop).
 */
export function statusFit(parts, columns, extra = 0, measure = statusCells) {
  let kept = parts
  while (statusWidth(kept, measure) + extra > columns) {
    const rank = Math.max(...kept.map(part => part.rank))
    if (rank === 0) {
      break
    }
    kept = kept.filter(part => part.rank !== rank)
  }
  return kept
}

function statusTextProps(piece) {
  const props = { wrap: 'truncate-end' }
  for (const key of ['color', 'bold', 'inverse']) {
    if (piece[key] !== undefined) {
      props[key] = piece[key]
    }
  }
  if (piece.dim) {
    props.dimColor = true
  }
  return props
}

/** The Texts of these parts in a row: each joint dim, each piece with its own props. */
function statusTexts(Text, parts) {
  const children = []
  for (const part of parts) {
    if (part.joint) {
      children.push(h(Text, { dimColor: true, wrap: 'truncate-end' }, part.joint))
    }
    for (const piece of part.pieces) {
      children.push(h(Text, statusTextProps(piece), piece.text))
    }
  }
  return children
}

/** Terminal, `line`: a dim rule over the line, and no empty row between them. */
function statusLineTree($, e, snapshot, options, columns) {
  const { Box, Text } = $.ui.resolve(e)
  const parts = statusFit(statusLineParts(snapshot, options, language()), columns)
  const rule = h(Text, { dimColor: true, wrap: 'truncate-end' }, STATUS_RULE.repeat(Math.max(1, columns)))
  return h(Box, { flexDirection: 'column' }, rule, h(Box, { flexDirection: 'row' }, ...statusTexts(Text, parts)))
}

/**
 * The bar's left parts as drawn: whatever comes right after the chip joins it with a space, never
 * with a separator (live 2026-10-23: with no model, `● LISTO · 29 delegaciones` left a loose `·`).
 * After `statusFit`, so a part it dropped does not leave its neighbour's separator behind either.
 */
function statusAfterChip(parts) {
  return parts.map((part, index) => (index === 1 && part.joint === STATUS_SEPARATOR ? { ...part, joint: ' ' } : part))
}

/** Terminal, `bar`: one row with the message background, the chip and figures left, reads right. */
function statusBarTree($, e, snapshot, options, columns) {
  const { Box, Text } = $.ui.resolve(e)
  const { parts, right } = statusBarParts(snapshot, options, language())
  // The right side fits like any other part (its joint is the gap); 2 cells of padding.
  const kept = statusFit(right ? [...parts, right] : parts, columns, 2)
  const keptRight = right && kept.includes(right) ? right : null
  const left = h(Box, { flexDirection: 'row', flexShrink: 1 }, ...statusTexts(Text, statusAfterChip(kept.filter(part => part !== right))))
  const children = [left]
  if (keptRight) {
    children.push(h(Text, statusTextProps(keptRight.pieces[0]), keptRight.pieces[0].text))
  }
  return h(
    Box,
    {
      flexDirection: 'row',
      justifyContent: 'space-between',
      backgroundColor: 'userMessageBackground',
      paddingX: 1,
      width: '100%',
    },
    ...children,
  )
}

/**
 * Desktop and the other remote surfaces (F4-live-fixes, design v2): ONE line of text, like the
 * app's own `Opus 5.5 Medio` or `Se inició en este ordenador · local-delegate`. The left side is a
 * single Text with inline Texts inside, so every span shares the baseline:
 * `local-delegate · ● Listo · qwen3-8b · 3 delegaciones · 12,3k tokens ahorrados ≈ $0,18`, and the
 * read mode dim on the right. Two tones and no more: the data (the state, the figures, the tool at
 * work) in the normal color, everything else dim; color only on the dot, and on the word too when
 * the model is down or the service does not answer. No border, background, link (the panel asks
 * for the token: a link would open on a 401), `gap`, padding nor typography props (the minimum CLI,
 * 2.1.292, refuses the whole tree over `size`): the spaces and the `·` are in the text.
 *
 * Live check pending: if Desktop stacks the inline Texts instead of running them on one line, the
 * fallback is a row of sibling Texts, without boxes or `gap`.
 */
function statusDesktopTree($, e, snapshot, options, columns) {
  const { Box, Text } = $.ui.resolve(e)
  const lang = language()
  const glyph = statusGlyph(snapshot)
  let word
  let color = null
  if (snapshot.daemon === 'down') {
    word = t('status.pill_daemon_down')
    color = 'error'
  } else if (snapshot.backend === null) {
    word = t('status.pill_no_data')
  } else {
    word = t(`status.pill_${snapshot.backend}`)
    color = STATUS_COLOR[snapshot.backend]
  }
  const dim = { dimColor: true }
  const name = t('status.name')
  const spans = [h(Text, dim, name), h(Text, dim, STATUS_DESKTOP_SEPARATOR), h(Text, color ? { color } : dim, glyph)]
  const wordAt = spans.length
  spans.push(h(Text, color === 'error' ? { color } : color ? {} : dim, `${STATUS_DESKTOP_BIND}${word}`))
  let right = null
  if (snapshot.daemon !== 'down') {
    const { parts, right: reads } = statusDesktopParts(snapshot, options, lang)
    const head = statusDesktopCells(`${name}${STATUS_DESKTOP_SEPARATOR}${glyph}${STATUS_DESKTOP_BIND}${word}`)
    const kept = statusFit(reads ? [...parts, reads] : parts, columns, head, statusDesktopCells)
    // While delegating the turning dot already says so: the verb goes dim and the tool at work
    // (the datum) keeps the normal color, so `Delegando local_summarize` no longer reads as one.
    if (kept.some(part => part.kind === 'task' && part.pieces[0]?.text === snapshot.task?.tool)) {
      spans[wordAt] = h(Text, dim, `${STATUS_DESKTOP_BIND}${word}`)
    }
    for (const part of kept) {
      if (part === reads) {
        right = h(Text, { dimColor: true, wrap: 'truncate-end' }, part.pieces[0].text)
        continue
      }
      if (part.joint) {
        spans.push(h(Text, dim, part.joint))
      }
      for (const piece of part.pieces) {
        spans.push(h(Text, piece.dim ? dim : {}, piece.text))
      }
    }
  }
  const left = h(Text, { wrap: 'truncate-end' }, ...spans)
  return h(Box, { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', width: '100%' }, left, ...(right ? [right] : []))
}

/**
 * Desktop's parts, after the state word: the tool at work right behind it (`Delegando
 * local_summarize 7/9 · 3 min 16 s +1 más`), then the model, the figures (no bold: the numbers
 * stand out by tone alone) and, apart, the read mode. Ranks as the terminal's, for `statusFit`.
 */
function statusDesktopParts(snapshot, options, lang) {
  const parts = []
  if (snapshot.backend === 'busy' && snapshot.task) {
    const pieces = statusTaskPieces(snapshot.task, 'status.more_title', STATUS_DESKTOP_SEPARATOR)
    parts.push({ ...statusPart(1, STATUS_DESKTOP_BIND, ...pieces), kind: 'task' })
  }
  if (snapshot.backend === 'shared') {
    parts.push(statusSharedPart(STATUS_DESKTOP_SEPARATOR))
  }
  if (snapshot.model && snapshot.backend !== 'down') {
    parts.push(statusPart(1, STATUS_DESKTOP_SEPARATOR, { text: snapshot.model, dim: true }))
  }
  for (const part of statusFigures(snapshot, lang, STATUS_DESKTOP_SEPARATOR, STATUS_DESKTOP_SEPARATOR)) {
    parts.push({ ...part, pieces: part.pieces.map(({ bold, ...piece }) => piece) })
  }
  const mode = statusReadMode(options)
  // Its joint is not drawn (the row's `space-between` sets it apart): it only keeps two cells of
  // air between the sides when `statusFit` counts.
  const right = mode ? statusPart(5, '  ', { text: t(`status.reads_${mode}_title`), dim: true }) : null
  return { parts, right }
}

/** The session id the stats are asked for, or `null` (no token, no valid id): no band. */
async function statusSession($) {
  if ((await token($)) === null) {
    return null
  }
  let sessionId
  try {
    sessionId = String(await $.session.id())
  } catch {
    return null
  }
  return STATUS_SESSION_ID.test(sessionId) ? sessionId : null
}

function statusBody(answer) {
  return answer && answer.ok && answer.json ? answer.json : null
}

/**
 * Asks the daemon and keeps the answer in `view`: the three answers when `full`, else the backend
 * and the inflight list alone, with the stats it kept. `false` without a token or a session id.
 */
async function statusRead($, view, full) {
  const sessionId = await statusSession($)
  if (sessionId === null) {
    return false
  }
  const lang = language()
  const session = encodeURIComponent(sessionId)
  const ask = { timeoutMs: STATUS_FETCH_TIMEOUT_MS }
  const asks = [daemonFetch($, `/api/backend?lang=${lang}`, ask), daemonFetch($, `/api/inflight?session=${session}`, ask)]
  if (full) {
    asks.push(daemonFetch($, `/api/stats?session=${session}&lang=${lang}`, ask))
  }
  const [backend, inflight, stats] = await Promise.all(asks)
  view.backend = statusBody(backend)
  // Each answer of `/api/backend` is a probe (issue #612): the panel's rule decides what is shown.
  // No answer at all is not a probe, as in the panel: the visible state stays.
  if (view.backend && typeof view.backend.available === 'boolean') {
    view.backendView = visibleState(view.backendView, view.backend)
  }
  view.inflight = statusBody(inflight)
  if (full) {
    view.stats = statusBody(stats)
  }
  return true
}

/**
 * The `/api/backend` body the band draws from: the panel's visible state (issue #612). The last good
 * probe while a single failure waits for the next one, the failed one once two in a row failed, and
 * none before any probe was good (the panel's «checking»). No answer at all: as it came.
 */
export function statusShownBackend(view) {
  const seen = view.backendView
  if (!view.backend || typeof view.backend.available !== 'boolean' || !seen) {
    return view.backend
  }
  if (seen.status === 'connected') {
    return seen.ref
  }
  return seen.status === 'down' ? seen.last : null
}

/** Redraws the band if the snapshot changed, and sets the timer's pace for it. */
async function statusApply($, view) {
  const snapshot = statusSnapshot(view.stats, statusShownBackend(view), view.inflight)
  if (JSON.stringify(snapshot) !== JSON.stringify(view.snapshot)) {
    view.snapshot = snapshot
    await $.ui.invalidate('ui.render')
  }
  // `shared` too: the band has to drop the note as soon as the other session's call ends.
  // A failure waiting for confirmation too: the next probe confirms or clears it in a second, not in
  // 30. Only that one: once down, the slow pace again (a long outage at 1 s would be ~20 probes a
  // minute per session, each one a call to the backend).
  const failing = view.backendView !== null && view.backendView.failures === 1
  const hot = snapshot.backend === 'busy' || snapshot.backend === 'shared' || snapshot.loading === true || failing
  statusArm($, view, hot ? STATUS_HOT_MS : STATUS_COLD_MS)
}

/** Asks everything (after a turn, after a call to a local-delegate tool). */
async function statusRefresh($, view) {
  if (await statusRead($, view, true)) {
    await statusApply($, view)
  } else {
    statusStop(view)
  }
}

/** One beat of the timer: the quick answers, and the stats too when the last delegation ended. */
async function statusTick($, view) {
  if (view.polling || view.stopped) {
    return
  }
  view.polling = true
  try {
    const wasBusy = view.snapshot !== null && view.snapshot.backend === 'busy'
    if (!(await statusRead($, view, false))) {
      statusStop(view)
      return
    }
    // Quiet for this session: another session's delegation does not hold its figures back.
    const quiet = statusInflight(view.inflight).ownCount === 0
    // Both quick answers missing means the daemon itself is gone: ask the stats to know it.
    if ((wasBusy && quiet) || (view.backend === null && view.inflight === null)) {
      await statusRead($, view, true)
    }
    await statusApply($, view)
  } catch {
    // The band is a courtesy: a failed beat waits for the next one.
  } finally {
    view.polling = false
  }
}

/** Runs the timer at `period`, replacing one at another pace. */
function statusArm($, view, period) {
  if (view.stopped || (view.timer && view.period === period)) {
    return
  }
  statusCancel(view)
  view.period = period
  view.timer = $.clock.every(period, () => statusTick($, view))
}

function statusCancel(view) {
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

function statusStop(view) {
  statusCancel(view)
}

/** Registers the refreshes, the timer's end and the hook that draws the band. */
export function register(on, options) {
  if (options[STATUS_SWITCH] === false) {
    return
  }
  // The last answers and snapshot; a reload starts empty and the next measurement fills it.
  const view = {
    snapshot: null,
    stats: null,
    backend: null,
    backendView: null,
    inflight: null,
    timer: null,
    period: 0,
    polling: false,
    stopped: false,
  }
  on('session.measure', async ($, e, next) => {
    const measured = await next(e)
    try {
      await statusRefresh($, view)
    } catch {
      // The band is a courtesy: a failure here must never reach the measurement.
    }
    return measured
  })
  on('tool.call', { tool: STATUS_TOOL }, async ($, e, next) => {
    // A delegation starts: the quick pace now, not at the next beat of the slow one.
    if (view.snapshot !== null) {
      try {
        statusArm($, view, STATUS_HOT_MS)
      } catch {
        // Never in the way of the call.
      }
    }
    const result = await next(e)
    try {
      await statusRefresh($, view)
    } catch {
      // Never in the way of the call.
    }
    return result
  })
  on('session.end', async ($, e, next) => {
    view.stopped = true
    statusStop(view)
    return next(e)
  })
  on('ui.render', { component: 'AbovePrompt' }, async ($, e, next) => {
    if (view.snapshot === null || e.props.hasSurvey) {
      return next(e)
    }
    const columns = e.props.bodyColumns
    if (e.surface !== 'terminal') {
      return statusDesktopTree($, e, view.snapshot, options, columns)
    }
    if (options[STATUS_STYLE] === 'line') {
      return statusLineTree($, e, view.snapshot, options, columns)
    }
    return statusBarTree($, e, view.snapshot, options, columns)
  })
}
