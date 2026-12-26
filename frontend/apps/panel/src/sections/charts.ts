// Charts of the range. Every one comes from `series`, which the server adds up over the whole range,
// so they match the figures above. Each canvas has the same data in a table for screen readers.
import type { Series } from "../api/stats.ts";
import { byId, h, paint, setText, setVar, table } from "../lib/dom.ts";
import { int, share } from "../lib/format.ts";
import { lang, T } from "../lib/i18n.ts";
import { labelFor, shortTool } from "../lib/labels.ts";
import { fillDays } from "../lib/range.ts";
import { neverUsed, state } from "../lib/state.ts";
import { errorText } from "./notices.ts";

/* Chart.js is served by the daemon as a plain script; without it the rest of the panel works. */
interface ChartInstance { destroy(): void }
type ChartLibrary = (new (canvas: HTMLCanvasElement, config: unknown) => ChartInstance) & { defaults: any };
const library = (globalThis as { Chart?: ChartLibrary }).Chart;

const live = new Map<string, ChartInstance>();
const token = (name: string) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();
const still = () => matchMedia("(prefers-reduced-motion: reduce)").matches;

/* Chart.js reads from the KEYS of this object which options an animation takes. With only the two of
   ours it forgets `type`, fails on the first colour it animates (a bar under the mouse), and its
   animation loop never runs again: every chart drawn after that stays blank. */
const animation = { ...library?.defaults.animation, duration: 240, easing: "easeOutQuart" };

function setDefaults(): void {
  if (!library) return;
  const { defaults } = library;
  defaults.font.family = token("--font-sans") || "Jost, sans-serif";
  defaults.font.size = 13;
  defaults.color = token("--ink-soft");
  // `de-DE` groups thousands with a dot from four digits, like the rest of the panel in Spanish.
  defaults.locale = lang() === "en" ? "en-US" : "de-DE";
  defaults.animation = still() ? false : animation;
  Object.assign(defaults.plugins.tooltip, {
    backgroundColor: token("--slab"), titleColor: token("--on-slab"), bodyColor: token("--on-slab"),
    padding: 10, cornerRadius: 0, displayColors: false,
  });
  defaults.plugins.legend.display = false;
}

function draw(id: string, config: unknown): void {
  live.get(id)?.destroy();
  live.delete(id);
  if (library) live.set(id, new library(byId<HTMLCanvasElement>(id), config));
}

const grid = () => ({ color: token("--line"), drawTicks: false });
const bars = (data: number[], color: string, thickness: number) =>
  ({ data, backgroundColor: color, hoverBackgroundColor: token("--ink"), maxBarThickness: thickness, minBarLength: 2 });

const shortDay = (day: string) => {
  const [year, month, date] = day.split("-").map(Number);
  return new Intl.DateTimeFormat(lang(), { day: "numeric", month: "short" }).format(new Date(year!, month! - 1, date));
};

/** Two charts, one under the other, that share the days: one axis each, never two scales in one. */
function drawDays(series: Series): void {
  const days = fillDays(series.by_day, (day) => ({ day, net: 0, calls: 0 }));
  const labels = days.map((row) => shortDay(row.day));
  const one = (id: string, data: number[], color: string, unit: string, last: boolean) => draw(id, {
    type: "bar",
    data: { labels, datasets: [bars(data, color, 40)] },
    options: {
      responsive: true, maintainAspectRatio: false, interaction: { mode: "index", intersect: false },
      plugins: { tooltip: { callbacks: { label: (c: any) => `${int(c.parsed.y)} ${unit}` } } },
      scales: {
        x: { grid: { display: false }, border: { color: token("--line") }, ticks: { display: last, maxRotation: 0, autoSkipPadding: 16 } },
        y: {
          beginAtZero: true, grid: grid(), border: { display: false },
          ticks: { maxTicksLimit: last ? 3 : 5, padding: 8, precision: 0 },
          afterFit: (axis: any) => { axis.width = 76; },
        },
      },
    },
  });
  one("chart-net", days.map((row) => row.net), token("--series-1"), T("chart.ts.net"), false);
  one("chart-calls", days.map((row) => row.calls), token("--series-2"), T("chart.ts.calls"), true);
}

const ROW_HEIGHT = 30;
function drawRanking(id: string, rows: { name: string; label: string; value: number }[], color: string, unit: string): void {
  setVar(byId(id).parentElement!, "--chart-height", `${rows.length * ROW_HEIGHT + 34}px`);
  draw(id, {
    type: "bar",
    data: { labels: rows.map((row) => row.label), datasets: [bars(rows.map((row) => row.value), color, 16)] },
    options: {
      responsive: true, maintainAspectRatio: false, indexAxis: "y",
      plugins: { tooltip: { callbacks: { title: (items: any) => rows[items[0].dataIndex]!.name, label: (c: any) => `${int(c.parsed.x)} ${unit}` } } },
      scales: {
        // A small negative must not open half an empty chart to the left of the zero.
        x: { min: Math.min(0, ...rows.map((row) => row.value)), grid: grid(), border: { display: false }, ticks: { maxTicksLimit: 5, includeBounds: false, padding: 6, precision: 0 } },
        y: { grid: { display: false }, border: { color: token("--line") }, ticks: { color: token("--ink"), padding: 8, autoSkip: false } },
      },
    },
  });
}

/** Net running total of the range; the zero stays at the bottom while it is positive. */
function drawTrend(series: Series): void {
  let total = 0;
  const data = fillDays(series.by_day, (day) => ({ day, net: 0, calls: 0 })).map((row) => (total += row.net));
  byId("trend").hidden = !library || data.length < 2;
  if (data.length < 2) return;
  const color = token("--series-1");
  draw("chart-trend", {
    type: "line",
    data: { labels: data.map(String), datasets: [{ data, borderColor: color, borderWidth: 2, pointRadius: 0, stepped: "middle", fill: "origin", backgroundColor: color.replace(")", " / 0.18)") }] },
    options: {
      responsive: true, maintainAspectRatio: false, events: [], animation: false,
      plugins: { tooltip: { enabled: false } },
      scales: { x: { display: false }, y: { display: false, suggestedMin: 0 } },
    },
  });
}

const MAX_MODELS = 12;
/** The models past the limit go together, so the bars still add up to the total. */
function rankModels(rows: Series["by_model"]) {
  const sorted = [...rows].sort((a, b) => b.calls - a.calls);
  if (sorted.length <= MAX_MODELS) return sorted;
  const rest = sorted.slice(MAX_MODELS - 1);
  return [...sorted.slice(0, MAX_MODELS - 1), { model: T("chart.other", { n: rest.length }), calls: rest.reduce((sum, row) => sum + row.calls, 0) }];
}

function paintSources(series: Series): void {
  const rows = [...series.by_source].sort((a, b) => b.calls - a.calls);
  const total = rows.reduce((sum, row) => sum + row.calls, 0);
  const viaPath = rows.find((row) => row.source === "path")?.calls ?? 0;
  setText(byId("source-share"), share(viaPath, total));
  paint(byId("source-body"), rows, () => [
    h("div", { class: "split-bar", "aria-hidden": "true" }, ...rows.map((row) => {
      const part = h("i", { "data-source": row.source });
      setVar(part, "--part", row.calls);
      return part;
    })),
    h("ul", { class: "split-legend" }, ...rows.map((row) => h("li", { "data-source": row.source },
      h("i", { class: "swatch", "aria-hidden": "true" }),
      h("span", {}, labelFor("source", row.source)),
      h("span", { class: "num" }, int(row.calls)),
      h("span", { class: "num soft" }, share(row.calls, total))))),
  ]);
}

const drawn = { key: "" };
/** The browser empties a canvas when the graphics card is reset or runs out of memory, and gives it
    back blank: Chart.js does not notice, and equal data would never be painted again. */
export function bindCharts(): void {
  let asked = 0;
  document.addEventListener("contextrestored", () => {
    // One event per canvas, all at once: one repaint is enough.
    cancelAnimationFrame(asked);
    asked = requestAnimationFrame(() => paintCharts(true));
  }, true);
}

/** `force` repaints with the same data: the theme changed and the colours are other. */
export function paintCharts(force = false): void {
  const series = state.stats?.series;
  const root = byId("charts");
  const empty = !!series && !series.by_day.length;
  // With its route down the section already says so: nothing is on its way.
  const failed = !series && !!state.errors.stats;
  root.dataset.state = failed ? "failed" : !series ? "loading" : empty ? "empty" : library ? "ready" : "missing";
  // An empty range is said once, in the activity; an empty log is said here too.
  const note = byId("charts-note");
  const first = empty && neverUsed();
  setText(note, failed ? errorText(state.errors.stats!) : T(!series ? "state.loading" : first ? "backend.none_yet" : "chart.unavailable"));
  note.className = failed ? "notice" : "empty";
  note.hidden = first ? false : empty || !!series && !!library;
  for (const id of ["saving", "breakdown"]) byId(id).dataset.empty = String(empty);
  // An empty range with no block to show would leave a bare title: the section and its link go.
  const bare = empty && !first && !byId("breakdown").querySelector(".block:not([hidden])");
  byId("breakdown").hidden = bare;
  byId("nav-breakdown").hidden = bare;
  if (!series || empty) {
    byId("trend").hidden = true;
    drawn.key = "";
    return;
  }
  const key = JSON.stringify([series, lang()]);
  if (!force && key === drawn.key) return;
  drawn.key = key;
  paintSources(series);
  const tools = [...series.by_tool].filter((row) => row.net !== 0).sort((a, b) => b.net - a.net);
  const models = rankModels(series.by_model);
  const days = series.by_day;
  // The figures behind each drawing, for whoever does not see it.
  byId("data-days").replaceChildren(table([{ key: "chart.col.day" }, { key: "chart.ts.net", num: true }, { key: "chart.ts.calls", num: true }],
    days.map((row) => [row.day, int(row.net), int(row.calls)])));
  byId("data-tools").replaceChildren(table([{ key: "activity.col.tool" }, { key: "chart.tool.unit", num: true }], tools.map((row) => [row.tool, int(row.net)])));
  byId("data-models").replaceChildren(table([{ key: "activity.col.model" }, { key: "chart.model.unit", num: true }], models.map((row) => [row.model, int(row.calls)])));
  if (!library) { byId("trend").hidden = true; return; }
  setDefaults();
  drawTrend(series);
  drawDays(series);
  drawRanking("chart-tools", tools.map((row) => ({ name: row.tool, label: shortTool(row.tool), value: row.net })), token("--series-1"), T("chart.tool.unit"));
  drawRanking("chart-models", models.map((row) => ({ name: row.model, label: row.model, value: row.calls })), token("--series-2"), T("chart.model.unit"));
}
