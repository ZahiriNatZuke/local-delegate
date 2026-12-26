import type { UsageEvent } from "../api/events.ts";
import { modelMarks, pieceMark, slowText, splitText, type Mark } from "../lib/activity.ts";
import { byId, h, icon, paint, setText, table, type Column } from "../lib/dom.ts";
import { dec1, fmtLocalTs, fmtNum, fmtSec, int, percent, plural, share } from "../lib/format.ts";
import { T } from "../lib/i18n.ts";
import { labelFor, projectLabel, shortTool } from "../lib/labels.ts";
import { state } from "../lib/state.ts";

const PAGE = 10;
const chip = (mark: Mark) => h("span", { class: "chip", "data-kind": mark.kind, title: mark.title }, mark.text);

function activityRow(e: UsageEvent, index: number): HTMLElement {
  const failed = e.ok === false;
  const pieces = pieceMark(e);
  const slow = slowText(e);
  const split = splitText(e);
  const origin = e.backend || "unknown";
  const cause = failed && e.error_class ? T("activity.cause_title", { cause: e.error_class }) : "";
  const cell = (name: string, ...children: Parameters<typeof h>[2][]) => h("td", { role: "cell", class: `at-${name}` }, ...children);
  return h("tr", { role: "row", "data-i": index, "data-failed": failed },
    cell("time", h("time", { class: "num", datetime: e.ts, title: e.ts }, fmtLocalTs(e.ts))),
    cell("tool",
      h("button", { type: "button", class: "row-open", "data-event": `${e.ts} ${e.tool}`, "aria-haspopup": "dialog",
        "aria-label": T("activity.row_aria", { tool: e.tool ?? "", model: e.model ?? "" }), title: e.tool }, shortTool(e.tool) || "?"),
      pieces ? chip(pieces) : null),
    cell("model", h("span", { class: "machine", title: e.model }, e.model || "?"), ...modelMarks(e).map(chip)),
    cell("input", h("span", { title: labelFor("source", e.source) }, e.source || "–")),
    cell("compute", h("span", { title: e.backend_host || T("label.no_data") }, labelFor("origin", origin))),
    cell("chars", h("span", { class: "num" }, `${int(Number(e.chars_in) || 0)} → ${int(Number(e.chars_out) || 0)}`)),
    cell("latency",
      h("span", { class: "num" }, fmtSec(e.latency_ms)),
      slow ? chip({ text: slow, title: T("activity.slow_title", { speed: fmtNum(e.tok_s, 1), model: e.model ?? "" }), kind: "slow" }) : null,
      split ? h("small", { class: "soft" }, split) : null),
    cell("ok", h("span", { class: failed ? "result bad" : "result", title: cause },
      icon(failed ? "cross" : "check", failed ? cause || T("unit.failure.one") : T("activity.col.ok")))));
}

const COLUMNS = ["time", "tool", "model", "input", "compute", "chars", "latency", "ok"];

export function paintActivity(): void {
  const events = state.events?.events ?? [];
  const total = state.events?.meta?.count ?? events.length;
  const capped = total > events.length && events.length ? ` · ${T("activity.capped", { n: int(events.length) })}` : "";
  setText(byId("activity-head"), state.events ? plural(total, "unit.delegation") + capped : "");
  const pages = Math.max(1, Math.ceil(events.length / PAGE));
  state.page = Math.min(Math.max(state.page, 0), pages - 1);
  const rows = events.slice(state.page * PAGE, (state.page + 1) * PAGE);
  state.pageRows = rows;

  const body = byId("activity-body");
  const focused = body.contains(document.activeElement) ? (document.activeElement as HTMLElement).dataset.event : undefined;
  const rebuilt = paint(body, events.length ? rows : [!!state.events], () => {
    if (!events.length) return [h("p", { class: "empty" }, T(state.events ? "activity.empty" : "state.loading"))];
    // The roles keep it a table for screen readers where the narrow layout turns rows into blocks.
    return [h("table", { class: "activity", role: "table", "aria-label": T("activity.title") },
      h("thead", { role: "rowgroup" }, h("tr", { role: "row" }, ...COLUMNS.map((name) =>
        h("th", { role: "columnheader", scope: "col", class: `at-${name}` }, T(`activity.col.${name}`))))),
      h("tbody", { role: "rowgroup" }, ...rows.map(activityRow)))];
  });
  if (rebuilt && focused)
    [...body.querySelectorAll<HTMLElement>("[data-event]")].find((el) => el.dataset.event === focused)?.focus();

  byId("pager").hidden = pages < 2;
  setText(byId("pager-info"), `${state.page + 1} / ${pages}`);
  byId<HTMLButtonElement>("pager-previous").disabled = state.page === 0;
  byId<HTMLButtonElement>("pager-next").disabled = state.page >= pages - 1;
}

export function paintClients(): void {
  const rows = state.stats?.by_client ?? [];
  byId("clients").hidden = !rows.length;
  if (!rows.length) return;
  setText(byId("clients-head"), plural(rows.length, "unit.client"));
  const total = rows.reduce((sum, row) => sum + row.calls, 0);
  // Two columns that only show when some row has them.
  const codex = rows.some((row) => (row.codex_calls || 0) > 0);
  const unknown = rows.some((row) => (row.unknown_caller_calls || 0) > 0);
  const some = (n = 0, title = "") => (n ? { text: int(n), title } : { text: "0", class: "soft" });
  const columns: Column[] = [{ key: "clients.col.client" },
    ...["delegations", "backend_calls", "net", "share", "main", "subagent", "mod", ...(codex ? ["codex"] : []), ...(unknown ? ["unknown"] : [])]
      .map((name) => ({ key: `clients.col.${name}`, num: true }))];
  paint(byId("clients-body"), rows, () => [table(columns, rows.map((row) => [
    { text: labelFor("client", row.client), title: row.client },
    int(row.calls), int(row.backend_calls), int(row.tokens_net), share(row.calls, total),
    some(row.main_calls), some(row.subagent_calls),
    some(row.mod_calls, T("clients.mod_calls", { n: int(row.mod_calls || 0) })),
    ...(codex ? [some(row.codex_calls)] : []), ...(unknown ? [some(row.unknown_caller_calls)] : []),
  ]))]);
}

export function paintProjects(): void {
  const rows = state.stats?.by_project ?? [];
  byId("projects").hidden = !rows.length;
  if (!rows.length) return;
  setText(byId("projects-head"), plural(rows.length, "unit.project"));
  const total = rows.reduce((sum, row) => sum + row.calls, 0);
  paint(byId("projects-body"), [rows, state.project], () => [table(
    [{ key: "projects.col.project" }, { key: "projects.col.delegations", num: true }, { key: "projects.col.net", num: true }, { key: "projects.col.share", num: true }],
    rows.map((row) => [
      { text: projectLabel(row), title: row.project === "none" ? "" : row.path || row.project, class: row.name && row.project !== "none" ? "" : "soft" },
      int(row.calls), int(row.tokens_net), share(row.calls, total),
    ]),
    (i) => (state.project && rows[i]!.project === state.project ? "selected" : ""))]);
}

/** Hidden without telemetry: a zero would read as "the hooks suggest nothing", which nobody knows. */
export function paintHooks(): void {
  const hooks = state.hooks;
  const active = !!hooks?.enabled && !!hooks.total;
  byId("hooks").hidden = !active && !state.errors.hooks;
  byId("hooks-body").hidden = !active;
  setText(byId("hooks-head"), active
    ? T("hooks.head", { n: int(hooks!.suggested), total: int(hooks!.total), pct: dec1((hooks!.rate || 0) * 100) }) : "");
  if (!active) return;
  const seen = hooks!.read_total || 0;
  paint(byId("hooks-body"), hooks, () => [
    table([{ key: "hooks.col.category" }, { key: "hooks.col.suggested", num: true }, { key: "hooks.col.seen", num: true }, { key: "hooks.col.rate", num: true }],
      (hooks!.by_category ?? []).map((row) => [
        { text: labelFor("hookCategory", row.category), title: row.category }, int(row.suggested), int(row.total), share(row.suggested, row.total)])),
    hooks!.by_reason?.length
      ? table([{ key: "hooks.col.reads" }, { key: "hooks.col.events", num: true }, { key: "hooks.col.share", num: true }],
          hooks!.by_reason.map((row) => [
            { text: labelFor("hookReason", row.reason), title: row.reason }, int(row.total), percent(seen ? (row.total / seen) * 100 : 0)]))
      : null,
  ]);
}
