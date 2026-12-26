import * as backendApi from "./api/backend.ts";
import * as backendStatsApi from "./api/backendStats.ts";
import * as eventsApi from "./api/events.ts";
import * as hooksApi from "./api/hooks.ts";
import * as inflightApi from "./api/inflight.ts";
import { ApiError } from "./api/request.ts";
import { createScheduler, type Task } from "./api/scheduler.ts";
import * as statsApi from "./api/stats.ts";
import * as statusApi from "./api/status.ts";
import * as systemApi from "./api/system.ts";
import { visibleState } from "./lib/backendState.ts";
import { applyTexts, byId, h, setText } from "./lib/dom.ts";
import { plural } from "./lib/format.ts";
import { isLang, lang, loadTexts, pickLang, setLang, T, type Boot } from "./lib/i18n.ts";
import { projectLabel } from "./lib/labels.ts";
import { readActivity } from "./lib/live.ts";
import { buildQuery, computeRange, tzOffsetMinutes, tzOffsetText } from "./lib/range.ts";
import { state, type Resource } from "./lib/state.ts";
import { readChoice, saveChoice } from "./lib/storage.ts";
import { pickTheme } from "./lib/theme.ts";
import { TICK_MS } from "./lib/ticker.ts";
import { bindCharts, paintCharts } from "./sections/charts.ts";
import { paintActivity, paintClients, paintHooks, paintProjects } from "./sections/detail.ts";
import { bindDialogs, paintExplanations, repaintDialogs } from "./sections/dialogs.ts";
import { paintBackendStats, paintSystem, paintTools } from "./sections/machine.ts";
import { paintNotices } from "./sections/notices.ts";
import { paintBackend, paintInflight, paintLast, paintLive } from "./sections/now.ts";
import { paintCost, paintFigures, paintImages, paintQuota, paintSpend } from "./sections/saving.ts";

function readBoot(): Partial<Boot> {
  try { return JSON.parse(byId("ld-boot").textContent ?? ""); } catch { return {}; }
}

// --- Requests ---------------------------------------------------------------------------------------

/** Runs one request and keeps its result or its failure. A request that was replaced says nothing. */
async function load<T>(name: Resource, signal: AbortSignal, ask: () => Promise<T>, done: (data: T) => void, failed?: () => void) {
  try {
    const data = await ask();
    if (signal.aborted) return;
    delete state.errors[name];
    done(data);
  } catch (error) {
    if (signal.aborted) return;
    if (!(error instanceof ApiError)) throw error;
    state.errors[name] = error;
    failed?.();
  }
  paintNotices();
}

const rangeQuery = () => buildQuery(computeRange(state.preset, state.custom), state.tests, lang(), state.project);
/** What the figures on screen describe; when it changes, a different figure is not news. */
let shownQuery = "";
const querySignature = () => JSON.stringify([state.preset, state.custom, state.tests, state.project, lang()]);

const isVisible = () => document.visibilityState === "visible";
const auto = () => state.auto;

const tasks: Task[] = [
  { name: "inflight", every: inflightApi.EVERY_MS, pauseHidden: true, run: (signal) => load("inflight", signal,
    () => inflightApi.getInflight(signal), (data) => {
      const first = !state.inflight;
      state.inflight = data;
      state.heardAt = new Date().toISOString();
      state.activity = readActivity(data, Date.now(), state.activity);
      state.callClock.sync(data.inflight ?? [], performance.now());
      paintBackend(); paintTools(); paintLive(); paintInflight(); paintLast();
      if (first) { paintActivity(); paintCharts(); } // now it is known whether the log has anything
    }, () => { state.callClock.hold(performance.now()); paintInflight(); paintBackend(); paintLive(); }) },
  { name: "backend", every: backendApi.EVERY_MS, pauseHidden: true, run: (signal) => load("backend", signal,
    () => backendApi.getBackend(lang(), signal), (data) => {
      const wasDown = state.view && !state.view.available;
      state.backend = data;
      state.heardAt = new Date().toISOString();
      state.view = visibleState(state.view, data);
      // Back again: identity and performance are asked now, not in a minute.
      if (wasDown && state.view.available) { void scheduler.refresh("status"); void scheduler.refresh("backendStats"); }
      paintBackend(); paintLive();
    }, () => { paintBackend(); paintLive(); }) },
  { name: "system", every: systemApi.EVERY_MS, pauseHidden: true, run: (signal) => load("system", signal,
    () => systemApi.getSystem(lang(), signal), (data) => { state.system = data; paintSystem(); }, paintSystem) },
  { name: "stats", every: statsApi.EVERY_MS, enabled: auto, run: (signal) => {
    const asked = querySignature();
    return load("stats", signal, () => statsApi.getStats(`${rangeQuery()}&tz_offset_min=${tzOffsetMinutes()}`, signal), (data) => {
      state.stats = data;
      const fresh = shownQuery === asked;
      shownQuery = asked;
      setRangeBusy(false);
      paintStats(fresh);
    }, () => { setRangeBusy(false); paintCharts(); });
  } },
  { name: "events", every: eventsApi.EVERY_MS, enabled: auto, run: (signal) => load("events", signal,
    () => eventsApi.getEvents(rangeQuery(), signal), (data) => { state.events = data; paintActivity(); paintFoot(); }) },
  { name: "hooks", every: hooksApi.EVERY_MS, enabled: auto, run: (signal) => load("hooks", signal,
    () => hooksApi.getHooks(rangeQuery(), signal), (data) => { state.hooks = data; paintHooks(); }, paintHooks) },
  { name: "status", every: statusApi.EVERY_MS, run: (signal) => load("status", signal,
    () => statusApi.getStatus(lang(), signal), (data) => {
      state.status = data;
      const version = byId("version");
      version.hidden = !data.version;
      setText(version, data.version ? `v${data.version}` : "");
      paintBackend(); paintTools();
    }) },
  { name: "backendStats", every: backendStatsApi.EVERY_MS, run: (signal) => load("backendStats", signal,
    () => backendStatsApi.getBackendStats(lang(), signal), (data) => { state.backendStats = data; paintBackendStats(); },
    () => { state.backendStats = null; paintBackendStats(); }) },
];
const scheduler = createScheduler(tasks, isVisible);

// The sections with figures of the range. Machine sits among them and is never busy because of it.
function setRangeBusy(busy: boolean): void {
  for (const id of ["saving", "breakdown", "detail"]) {
    if (busy) byId(id).setAttribute("aria-busy", "true");
    else byId(id).removeAttribute("aria-busy");
  }
}

function askRange(): void {
  setRangeBusy(true);
  for (const name of ["stats", "events", "hooks"]) void scheduler.refresh(name, { restart: true });
}
function askAll(): void {
  askRange();
  for (const name of ["inflight", "backend", "system", "status", "backendStats"]) void scheduler.refresh(name, { restart: true });
}

// --- Painting ---------------------------------------------------------------------------------------

function paintStats(fresh: boolean): void {
  paintFigures(fresh); paintCost(); paintSpend(); paintQuota(); paintImages(); paintCharts();
  paintClients(); paintProjects(); paintProjectOptions(); paintExplanations();
}

function paintFoot(): void {
  const meta = state.events?.meta;
  const zone = Intl.DateTimeFormat().resolvedOptions().timeZone || "local";
  const parts = [
    ...(meta ? [meta.log_dir ?? "", plural(meta.count ?? 0, "unit.event"), plural(meta.files_read?.length ?? 0, "unit.file_read"),
      T("foot.tokens", { cpt: meta.chars_per_token ?? 4 })] : []),
    T("foot.tz", { tz: zone, offset: tzOffsetText(tzOffsetMinutes()) }),
  ];
  byId("foot").replaceChildren(...parts.filter(Boolean).map((part) => h("li", {}, part)));
}

const projectNames = new Map<string, string>();
/** The filter's options come from the breakdown, which ignores the filter. The chosen one stays even
    when the range has none of its rows. Rebuilt only if it changed, or it would close while open. */
function paintProjectOptions(): void {
  const select = byId<HTMLSelectElement>("project");
  const wanted = new Map<string, string>();
  for (const row of state.stats?.by_project ?? []) {
    if (typeof row?.project !== "string" || wanted.has(row.project)) continue;
    if (row.name) projectNames.set(row.project, String(row.name));
    wanted.set(row.project, projectLabel(row));
  }
  if (state.project && !wanted.has(state.project))
    wanted.set(state.project, projectLabel({ project: state.project, name: projectNames.get(state.project) }));
  const current = [...select.options].slice(1).map((option) => [option.value, option.text]);
  if (JSON.stringify(current) !== JSON.stringify([...wanted])) {
    while (select.options.length > 1) select.remove(1);
    for (const [value, label] of wanted) select.append(h("option", { value }, label));
  }
  select.value = state.project;
}

function repaintAll(): void {
  paintStats(false); paintActivity(); paintHooks(); paintFoot();
  paintBackend(); paintTools(); paintInflight(); paintLast(); paintLive(); paintBackendStats(); paintSystem();
  paintNotices(); repaintDialogs();
}

function applyLanguage(): void {
  document.documentElement.lang = lang();
  document.title = T("page.title");
  document.querySelector('meta[name="description"]')?.setAttribute("content", T("page.description"));
  applyTexts();
  byId<HTMLSelectElement>("lang").value = lang();
}

// --- Controls --------------------------------------------------------------------------------------

function press(button: HTMLElement, on: boolean): void { button.setAttribute("aria-pressed", String(on)); }

function bindControls(): void {
  const range = byId<HTMLSelectElement>("range");
  const [from, to] = [byId<HTMLInputElement>("range-from"), byId<HTMLInputElement>("range-to")];
  range.addEventListener("change", () => {
    state.preset = range.value;
    state.page = 0;
    byId("range-custom").hidden = state.preset !== "custom";
    // A custom range asks when it has a date, not before.
    if (state.preset !== "custom" || state.custom.from || state.custom.to) askRange();
  });
  byId("activity-body").addEventListener("click", (event) => {
    if (!(event.target as Element).closest("#show-all")) return;
    range.value = "all";
    range.focus(); // the button goes away with the empty table
    range.dispatchEvent(new Event("change"));
  });
  for (const input of [from, to]) input.addEventListener("change", () => {
    state.custom = { from: from.value, to: to.value };
    state.page = 0;
    if (state.preset === "custom") askRange();
  });

  const tests = byId("tests");
  press(tests, state.tests);
  tests.addEventListener("click", () => {
    state.tests = !state.tests;
    press(tests, state.tests);
    saveChoice("ld-tests", state.tests ? "1" : "0");
    askRange();
  });

  const project = byId<HTMLSelectElement>("project");
  project.addEventListener("change", () => {
    state.project = project.value;
    state.page = 0;
    project.dataset.picked = String(!!state.project);
    askRange();
  });

  const autoButton = byId("auto");
  press(autoButton, state.auto);
  autoButton.addEventListener("click", () => { state.auto = !state.auto; press(autoButton, state.auto); });
  byId("reload").addEventListener("click", askAll);

  const languages = byId<HTMLSelectElement>("lang");
  languages.addEventListener("change", () => {
    if (!isLang(languages.value) || languages.value === lang()) return;
    setLang(languages.value);
    saveChoice("ld-lang", lang());
    applyLanguage();
    repaintAll();
    askAll(); // what the server words (causes, reasons, tool summaries) comes in the new language
  });

  const system = matchMedia("(prefers-color-scheme: dark)");
  const applyTheme = (theme: string) => {
    document.documentElement.dataset.theme = theme;
    paintCharts(true); // the canvases read the colours again
  };
  byId("theme").addEventListener("click", () => {
    const theme = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
    saveChoice("ld-theme", theme);
    applyTheme(theme);
  });
  system.addEventListener("change", (event) => {
    const theme = pickTheme(readChoice("ld-theme"), event.matches);
    if (theme !== document.documentElement.dataset.theme) applyTheme(theme);
  });

  const turnPage = (step: number) => { state.page += step; paintActivity(); };
  byId("pager-previous").addEventListener("click", () => turnPage(-1));
  byId("pager-next").addEventListener("click", () => turnPage(1));
}

loadTexts(readBoot());
setLang(pickLang(readChoice("ld-lang"), navigator.language));
state.tests = readChoice("ld-tests") === "1";
applyLanguage();
bindControls();
bindCharts();
bindDialogs();
repaintAll();
document.documentElement.dataset.ready = "";
scheduler.start();
// "Live" turns into "at rest", "8 s ago" into "9 s ago" and a call goes from 12 s to 13 s by the clock, not
// by new data. If the daemon stops answering, the clock of the calls is on hold.
setInterval(() => {
  if (!isVisible()) return;
  paintLive(); paintLast();
  if (state.inflight?.inflight?.length) paintInflight();
}, TICK_MS);
document.addEventListener("visibilitychange", () => { if (isVisible()) scheduler.wake(); });
