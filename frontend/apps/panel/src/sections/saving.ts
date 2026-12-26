import type { CostRow, QuotaWindow } from "../api/stats.ts";
import { byId, h, paint, rich, setText, setVar, table, type Cell, type Column } from "../lib/dom.ts";
import { calibratedWindows, foldCost, QUOTA_WINDOWS, spendSource } from "../lib/explain.ts";
import { setFigure } from "../lib/figure.ts";
import { dec1, dollars, fmtBytes, fmtSec, fmtSecExact, int, percent, plural, usd } from "../lib/format.ts";
import { T } from "../lib/i18n.ts";
import { labelFor } from "../lib/labels.ts";
import { servedElsewhere, state } from "../lib/state.ts";

const clamp = (value: number, low = 0, high = 100) => Math.max(low, Math.min(high, value));

/** One failure among many is a fact, not an alarm. */
const MANY_ERRORS = 0.05;

/** `fresh`: the figures come from a refresh of the same range, so a change is news. */
export function paintFigures(fresh: boolean): void {
  const stats = state.stats;
  const none = "–";
  const net = stats?.tokens_context_net || 0;
  const gross = stats?.tokens_context_saved || 0;
  const returned = stats?.tokens_returned || 0;
  setFigure(byId("saved-net"), stats ? int(net) : none, { fresh });
  byId("saved-hint").replaceChildren(stats ? rich(T("kpi.saved.hint_html", { gross: int(gross), returned: int(returned) })) : "");
  // Of what was read here, how much stayed and how much came back.
  const back = gross > 0 ? clamp((returned / gross) * 100) : 0;
  const bar = byId("saved-bar");
  bar.dataset.empty = String(!(gross > 0));
  setVar(bar, "--back", `${back}%`);
  setText(byId("saved-stayed"), gross > 0 ? percent(100 - back) : none);
  setText(byId("saved-back"), gross > 0 ? percent(back) : none);

  const calls = stats?.total?.calls ?? 0;
  const errors = stats?.total?.errors ?? 0;
  // `??`: with the backend out of reach the real calls can be 0.
  const backendCalls = stats?.backend_calls ?? calls;
  const latency = stats?.series?.latency_avg_ms ?? null;
  const value = (id: string, text: string, exact = text) => setFigure(byId(id), stats ? text : none, { exact: stats ? exact : "", fresh });
  value("figure-calls", int(calls));
  value("figure-generated", int(stats?.tokens_generated_local || 0));
  value("figure-cost", int(stats?.tokens_local_input || 0));
  value("figure-latency", fmtSec(latency), fmtSecExact(latency));
  value("figure-errors", percent(calls ? (100 * errors) / calls : 0));
  byId("figure-errors").dataset.tone = calls && errors / calls >= MANY_ERRORS ? "bad" : "";
  // "Local models" and "the GPU" would be false for what a paid API did.
  const elsewhere = servedElsewhere();
  setText(byId("hint-generated"), T(elsewhere ? "kpi.gen.hint_backend" : "kpi.gen.hint"));
  setText(byId("label-cost"), T(elsewhere ? "kpi.cost.label_backend" : "kpi.cost.label"));
  setText(byId("hint-cost"), T(elsewhere ? "kpi.cost.hint_backend" : "kpi.cost.hint"));
  const hint = (id: string, key: string, vars: Record<string, string>) =>
    byId(id).replaceChildren(stats ? rich(T(key, vars)) : "");
  hint("hint-calls", "kpi.calls.hint_html", { n: int(backendCalls), calls: T(backendCalls === 1 ? "unit.call.one" : "unit.call.other") });
  hint("hint-errors", "kpi.errors.hint_html", { n: int(errors), what: T(errors === 1 ? "unit.failure.one" : "unit.failure.other") });
}

function figure(label: string, value: string, hint: string, options: { unit?: string; tone?: string; exact?: string } = {}): HTMLElement {
  return h("div", { class: "stat", "data-tone": options.tone },
    h("dt", {}, label),
    h("dd", {}, h("span", { class: "stat-value num", title: options.exact }, value), options.unit ? h("span", { class: "unit" }, options.unit) : null),
    h("dd", { class: "hint" }, hint));
}
const figures = (...items: (HTMLElement | null)[]) => h("dl", { class: "stats" }, ...items);

const COST_COLUMNS: Column[] = [
  { key: "cost.col.model", id: "name" }, { key: "cost.col.thread", id: "thread" }, { key: "cost.col.effort", id: "effort" },
  { key: "cost.col.cases", num: true, id: "cases" }, { key: "cost.col.t", num: true, id: "tokens" },
  { key: "cost.low_bound", num: true, id: "low" }, { key: "cost.estimate", num: true, id: "estimate" },
];
// Without a positive T there was no saving: no figure, instead of $0.00 or a negative.
const valued = (row: { T: number; low_bound: number; estimate: number }): Cell[] =>
  row.T > 0 ? [dollars(row.low_bound), dollars(row.estimate)] : ["–", { text: T("cost.no_saving"), class: "soft" }];

/** `all`: every row, for the dialog; the section only has the dearest and the sum of the others. */
export function costTable(rows: CostRow[], all = false): HTMLElement {
  const { top, rest } = all ? { top: rows, rest: null } : foldCost(rows);
  const cells: Cell[][] = top.map((row) => [
    { text: row.name, class: "machine" }, labelFor("thread", row.thread), labelFor("effort", row.effort),
    int(row.cases), int(row.T), ...valued(row)]);
  if (rest) cells.push([{ text: T("cost.others", { n: int(rest.n) }), class: "soft" }, "", "", int(rest.cases), int(rest.T), ...valued(rest)]);
  return table(COST_COLUMNS, cells, { class: "stacked cost" });
}

export function paintCost(): void {
  const cost = state.stats?.cost;
  // With nothing in the range the empty activity already says why there is no figure.
  byId("cost").hidden = !cost || !state.stats?.total?.calls;
  if (!cost) return;
  // What was paid goes before what it would have cost.
  const paid = !!state.stats?.backend_spend;
  byId("cost").dataset.secondary = String(paid);
  const [first, second] = paid ? [byId("spend"), byId("cost")] : [byId("cost"), byId("spend")];
  if (first.nextElementSibling !== second) second.before(first);
  setText(byId("cost-head"), cost.figure ? plural(cost.events || 0, "unit.delegation") : "");
  paint(byId("cost-body"), [cost, state.stats?.tokens_context_net], () => [
    cost.figure
      ? figures(
          figure(T("cost.low_bound"), dollars(cost.figure.low_bound), T("cost.low_bound_hint")),
          figure(T("cost.estimate"), `~${dollars(cost.figure.estimate)}`, T("cost.estimate_hint")),
          // The same as the net above says nothing new.
          cost.T === undefined || cost.T === state.stats?.tokens_context_net ? null : figure(T("cost.valued"), int(cost.T), T("cost.valued_hint"), { unit: "tok" }))
      : figures(figure(T("cost.estimate"), "–", T("cost.no_figure", { reason: cost.reason ?? "" }))),
    cost.breakdown?.length ? costTable(cost.breakdown) : null,
  ]);
}

export function paintSpend(): void {
  const spend = state.stats?.backend_spend;
  byId("spend").hidden = !spend;
  if (!spend) return;
  setText(byId("spend-head"), `${int(spend.events || 0)} ${T("spend.col.calls").toLowerCase()}`);
  paint(byId("spend-body"), spend, () => [
    figures(
      figure(T("spend.total"), usd(spend.total), T("spend.total_hint")),
      figure(T("spend.reported"), usd(spend.reported), T("spend.reported_hint")),
      figure(T("spend.estimated"), usd(spend.estimated), T("spend.estimated_hint")),
      spend.unpriced?.n ? figure(T("spend.unpriced"), int(spend.unpriced.n), T("spend.unpriced_hint"), { tone: "warn" }) : null),
    spend.by_model?.length
      ? table([{ key: "spend.col.model", id: "name" }, { key: "spend.col.calls", short: "spend.short.calls", num: true },
          { key: "spend.col.cost", short: "spend.short.cost", num: true }, { key: "spend.col.source" }],
          spend.by_model.map((row) => [
            { text: row.model, class: "machine" }, int(row.calls), row.reported || row.estimated ? usd(row.cost) : "–", spendSource(row),
          ]))
      : null,
  ]);
}

/** From 0 to the low bound in solid and up to the estimate in light, over the whole window. */
function quotaMeter(name: string, window: QuotaWindow | null | undefined): HTMLElement {
  if (window?.status !== "calibrated" || window.a_pct == null)
    return figures(figure(name, "–", T(window?.status === "calibrated" ? "quota.meter.no_figure" : "quota.meter.uncalibrated")));
  const low = clamp(window.a_pct);
  const high = clamp(window.b_pct ?? low, low);
  const [a, b] = [dec1(window.a_pct), dec1(window.b_pct)];
  const meter = h("div", { class: "quota-meter", role: "img", "aria-label": T("quota.meter.aria", { a, b }) });
  setVar(meter, "--low", `${low}%`);
  setVar(meter, "--high", `${high}%`);
  return h("div", {},
    figures(figure(name, `${a} – ${b}`, T("quota.meter.calibrated_with", { points: plural(window.points || 0, "unit.point") }), { unit: "%" })),
    meter,
    h("div", { class: "scale", "aria-hidden": "true" }, h("span", {}, "0 %"), h("span", {}, "100 %")));
}

export function paintQuota(): void {
  const quota = state.stats?.quota;
  const ready = calibratedWindows(quota);
  byId("quota").hidden = !ready;
  if (!ready) return;
  setText(byId("quota-head"), plural(ready, "unit.calibrated_window"));
  paint(byId("quota-body"), quota, () => QUOTA_WINDOWS.map((kind) => quotaMeter(T(`quota.window.${kind}`), quota?.[kind])));
}

export function paintImages(): void {
  const images = state.stats?.images;
  byId("images").hidden = !images?.n;
  if (!images?.n) return;
  paint(byId("images-body"), images, () => [figures(
    figure(T("images.count"), int(images.n), T("images.count_hint")),
    figure(T("images.bytes"), fmtBytes(images.bytes || 0), T("images.bytes_hint"), { exact: `${int(images.bytes || 0)} B` }),
    figure(T("images.returned"), int(images.chars_returned || 0), T("images.returned_hint"), { unit: T("unit.chars_short") }))]);
}
