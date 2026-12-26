// The three dialogs: help, explanations by group and the detail of one delegation. They are modal
// <dialog>: Esc closes them and the focus goes back to where it was.
import type { UsageEvent } from "../api/events.ts";
import { eventRows, type Piece } from "../lib/activity.ts";
import { byId, fillSheets, h, paint, paragraphs, setText, sheets, table } from "../lib/dom.ts";
import { costFacts, imagesLines, quotaLines, spendLines, testsLines } from "../lib/explain.ts";
import { int, plural, usd } from "../lib/format.ts";
import { T } from "../lib/i18n.ts";
import { servedElsewhere, state } from "../lib/state.ts";
import { costTable } from "./saving.ts";

const TITLES: Record<string, string> = {
  cost: "info.cost", hooks: "info.hooks", system: "info.system", tests: "info.tests", kpi: "info.kpi",
};

/** The explanation of each figure, with what this range has to add. */
function figureLines(): [string, string][] {
  const stats = state.stats;
  const calls = stats?.total?.calls ?? 0;
  const extra = (stats?.backend_calls ?? calls) - calls;
  const fallbacks = stats?.fallback_events || 0;
  const elsewhere = servedElsewhere();
  const estimated = stats?.estimated_events || 0;
  const breakdown = (extra > 0 ? T("kpi.calls.breakdown", { n: int(extra) }) : "")
    + (fallbacks ? T(extra > 0 ? "kpi.calls.breakdown_fb_more" : "kpi.calls.breakdown_fb", { n: int(fallbacks) }) : "");
  return [
    [T("kpi.saved.label"), T("kpi.saved.tip")],
    [T("kpi.calls.label"), T("kpi.calls.tip") + (breakdown ? `${breakdown}.` : "")],
    [T("kpi.gen.label"), T("kpi.gen.tip") + (estimated ? T("kpi.gen.estimated", { what: plural(estimated, "unit.estimated") }) : "")],
    [T(elsewhere ? "kpi.cost.label_backend" : "kpi.cost.label"), T(elsewhere ? "kpi.cost.tip_backend" : "kpi.cost.tip")],
    [T("kpi.latency.label"), T("kpi.latency.tip")],
    [T("kpi.errors.label"), T("kpi.errors.tip")],
  ];
}

export function paintExplanations(): void {
  const { stats } = state;
  const fill = (id: string, lines: string[], empty = "", options = {}) =>
    paint(byId(id), lines.length ? lines : empty, () => paragraphs(lines.length ? lines : empty ? [empty] : [], options));
  const cost = costFacts(stats);
  const breakdown = stats?.cost?.breakdown ?? [];
  paint(byId("explain-cost"), [cost, breakdown], () => (cost ? [
    h("p", { class: "lead" }, cost.lead),
    h("p", { class: "caution" }, cost.caution),
    h("dl", { class: "facts" }, ...cost.facts.flatMap(({ label, text }) => [h("dt", {}, label), h("dd", {}, text)])),
    ...(breakdown.length ? [h("h4", {}, T("cost.full_table")), costTable(breakdown, true)] : []),
  ] : []));
  fill("explain-quota", quotaLines(stats), T("quota.dialog_empty"));
  fill("explain-images", imagesLines(stats), T("images.dialog_empty"));
  fill("explain-tests", testsLines(stats), "", { lead: true, code: true });
  const spend = stats?.backend_spend;
  const prices = Object.entries(spend?.prices?.models ?? {});
  paint(byId("explain-spend"), spend ?? null, () => [
    ...paragraphs(spend ? spendLines(spend) : [T("spend.dialog_empty")], { lead: !!spend }),
    prices.length
      ? table([{ key: "spend.col.model" }, { key: "spend.col.input", num: true }, { key: "spend.col.output", num: true }],
          prices.map(([model, price]) => [{ text: model, class: "machine" }, usd(price.input), usd(price.output)]))
      : null,
  ]);
  const lines = figureLines();
  paint(byId("explain-kpi"), lines, () => lines.map(([name, text]) => h("section", {}, h("h4", {}, name), h("p", {}, text))));
  byId("tests-dot").hidden = !stats?.open_test_windows?.length;
}

function openInfo(group: string, section?: string): void {
  const dialog = byId<HTMLDialogElement>("info-dialog");
  dialog.dataset.group = group;
  setText(byId("info-title"), T(TITLES[group]!));
  dialog.querySelectorAll<HTMLElement>("section[data-group]").forEach((s) => { s.hidden = s.dataset.group !== group; });
  if (dialog.open) return;
  dialog.showModal();
  const target = section ? byId(section).closest("section") : null;
  const first = dialog.querySelector(`section[data-group="${group}"]`);
  if (target && target !== first) target.scrollIntoView({ block: "start" });
  else dialog.scrollTop = 0;
}

function eventLine(line: Piece): HTMLElement {
  const strip = line.sheets ? sheets() : null;
  if (strip) fillSheets(strip, line.sheets);
  return h("div", { class: line.kind }, strip, line.tag ? h("span", { class: "chip" }, line.tag) : null, line.text);
}

let openedEvent: UsageEvent | null = null;
export function openEvent(event: UsageEvent): void {
  openedEvent = event;
  const dialog = byId<HTMLDialogElement>("event-dialog");
  setText(byId("event-title"), event.tool || "?");
  paint(byId("event-body"), event, () => eventRows(event).flatMap((row) => [
    h("dt", {}, row.label),
    h("dd", {}, ...row.lines.map(eventLine)),
  ]));
  if (!dialog.open) dialog.showModal();
}

/** After a language change, what is open changes with the rest. */
export function repaintDialogs(): void {
  const info = byId<HTMLDialogElement>("info-dialog");
  if (info.open && info.dataset.group) openInfo(info.dataset.group);
  if (byId<HTMLDialogElement>("event-dialog").open && openedEvent) openEvent(openedEvent);
}

export function bindDialogs(): void {
  byId("help").addEventListener("click", () => byId<HTMLDialogElement>("help-dialog").showModal());
  document.querySelectorAll<HTMLElement>("[data-info]").forEach((button) =>
    button.addEventListener("click", () => openInfo(button.dataset.info!, button.dataset.explain)));
  document.querySelectorAll<HTMLDialogElement>("dialog").forEach((dialog) => {
    dialog.querySelector("[data-close]")!.addEventListener("click", () => dialog.close());
    dialog.addEventListener("click", (event) => { if (event.target === dialog) dialog.close(); });
  });
  byId("activity-body").addEventListener("click", (event) => {
    const row = (event.target as Element).closest<HTMLElement>("tr[data-i]");
    const chosen = row && state.pageRows[Number(row.dataset.i)];
    if (!chosen) return;
    // The focus comes back to the row's button also when the click was elsewhere in the row.
    row.querySelector<HTMLElement>(".row-open")?.focus({ preventScroll: true });
    openEvent(chosen);
  });
}
