import { activeFirst, backendBadge, fieldOf, modelState, modelTone, roleChips, sortModels, statusContradicts } from "../lib/backendState.ts";
import { byId, fillSheets, h, icon, paint, reconcile, setText, setTitle, sheets } from "../lib/dom.ts";
import { fmtAgo, fmtLocalTs, fmtSec, int } from "../lib/format.ts";
import { T } from "../lib/i18n.ts";
import { inflightRow, type Group, type InflightRow } from "../lib/inflightRow.ts";
import { humanLabel, labelFor, shortTool } from "../lib/labels.ts";
import { headBadge, secondsSince } from "../lib/live.ts";
import { backendHost, backendKind, backendOrigin, daemonLost, state } from "../lib/state.ts";

export function paintLive(): void {
  const badge = headBadge(daemonLost(), state.view, state.activity);
  const element = byId("live");
  element.dataset.tone = badge.tone;
  element.title = badge.title;
  setText(byId("live-text"), badge.text);
}

export function paintBackend(): void {
  const { view, status } = state;
  const lost = daemonLost();
  const badge = lost ? { tone: "bad", text: T("backend.lost"), title: "" } : backendBadge(view, status?.base_url);
  byId("now").dataset.field = lost ? "slab" : fieldOf(view, backendKind());
  byId("now").dataset.stale = String(lost);
  byId("ranged").dataset.stale = String(lost);
  const heard = byId("backend-heard");
  heard.hidden = !lost || !state.heardAt;
  setText(heard, T("backend.last_data", { time: fmtLocalTs(state.heardAt) }));

  const word = byId("backend-state");
  word.dataset.tone = badge.tone;
  word.title = badge.title;
  setText(word, humanLabel(badge.text));
  // The reason in full, at hand also without a mouse.
  const detail = byId("backend-detail");
  detail.hidden = !(view && badge.tone !== "ok" && badge.title);
  setText(detail, badge.title);

  const origin = backendOrigin();
  const where = byId("backend-origin");
  where.hidden = !origin;
  if (origin) {
    const remote = origin === "remote";
    const paid = backendKind() === "paid";
    setText(byId("backend-kind"), humanLabel(T(paid ? "backend.kind_paid" : remote ? "backend.origin_remote" : "backend.origin_local")));
    setText(byId("backend-host"), backendHost());
    where.title = T(remote ? "backend.origin_remote_title" : "backend.origin_local_title", { host: backendHost() });
  }

  const probe = view?.ref;
  const statuses = new Map((probe?.models ?? []).map((model) => [model.id, model.status]));
  // What works or waits goes up; the cold ones stay below, in the order of the catalogue.
  const rows = activeFirst(sortModels([...statuses.keys()], status?.catalog).map((id) => ({
    id, roles: roleChips(id, status), status: statuses.get(id),
    ...modelState(id, view, state.inflight?.inflight),
  })));
  paint(byId("models"), rows.length ? rows : [view?.available, status?.base_url], () => {
    if (!rows.length)
      return [h("p", { class: "empty" }, view?.available ? T("backend.no_models", { url: status?.base_url || "?" }) : T("backend.querying"))];
    return rows.map((row) => {
      const tone = row.dimmed ? "off" : modelTone(row.state);
      // The backend's own word only when it does not say the same as ours; if not, in the title.
      const said = row.status ? labelFor("modelStatus", row.status) : "";
      const odd = statusContradicts(row.state, row.status);
      return h("li", { class: "model", "data-tone": tone, "data-state": row.state, "data-dimmed": row.dimmed },
        h("span", { class: "mark-state", "aria-hidden": "true" }),
        h("span", { class: "machine model-name", title: row.id }, row.id),
        h("span", { class: "roles" }, ...row.roles.map((role) =>
          h("span", { class: "chip", "data-kind": role.kind, title: role.title }, role.text))),
        h("span", { class: "model-state", title: [row.title, said].filter(Boolean).join(" · ") }, humanLabel(row.text)),
        odd ? h("span", { class: "chip model-status", title: row.status }, said) : null);
    });
  });
}

function callRow(): HTMLElement {
  return h("li", { class: "call" },
    sheets(),
    h("span", { class: "call-names" }, h("b", { class: "call-tool" }), h("span", { class: "machine call-model" })),
    h("span", { class: "call-meta num" }),
    h("span", { class: "call-chips" }));
}

function fillRow(element: HTMLElement, row: InflightRow): void {
  const [pieces, names, meta, chips] = [...element.children] as HTMLElement[];
  element.dataset.group = row.group;
  setTitle(element, row.title);
  const [tool, model] = [...names!.children] as HTMLElement[];
  setText(tool!, row.tool);
  tool!.title = row.toolTitle;
  setText(model!, row.model);
  model!.title = row.model;
  setText(meta!, row.meta);
  paint(chips!, row.chips, () => row.chips.map((chip) => h("span", { class: "chip", "data-kind": chip.kind, title: chip.title }, chip.text)));
  fillSheets(pieces!, row.pieces);
}

const HEADS: Record<Group, string> = {
  running: "backend.group_running", waiting: "backend.group_waiting_backend", queued: "backend.group_queued",
};
let seenCalls = false;

export function paintInflight(): void {
  const calls = state.callClock.at(state.inflight?.inflight ?? [], performance.now());
  setText(byId("inflight-count"), calls.length ? `(${calls.length})` : "");
  const rows = calls.map(inflightRow);
  // Daemons that do not say the state of each call get one plain list.
  const grouped = calls.some((call) => typeof call.state === "string");
  for (const group of ["running", "waiting", "queued"] as Group[]) {
    const box = byId(`calls-${group}`);
    const mine = rows.filter((row) => row.group === group);
    box.hidden = !mine.length;
    const head = box.querySelector<HTMLElement>("h4")!;
    head.hidden = !grouped;
    setText(head, `${T(HEADS[group])} (${mine.length})`);
    const list = box.querySelector("ul")!;
    reconcile(list, mine, (row) => row.id, () => {
      const element = callRow();
      if (seenCalls) element.classList.add("entering");
      return element;
    }, fillRow);
  }
  if (state.inflight) seenCalls = true;
  const none = byId("inflight-none");
  none.hidden = calls.length > 0;
  setText(none, T(state.inflight ? "backend.idle" : "state.loading"));
}

/** The last one to end, always in sight. Repainted every second: "8 s ago" grows without data. */
export function paintLast(): void {
  const last = state.inflight?.last_event;
  const element = byId("last-event");
  if (!last?.ts) {
    paint(element, [!!state.inflight], () => [state.inflight ? h("span", { class: "soft" }, T("backend.none_yet")) : null]);
    return;
  }
  const ago = T("backend.ago", { ago: fmtAgo(secondsSince(last.ts, state.activity?.skewMs ?? 0)) });
  const failed = last.ok === false;
  paint(element, last, () => [
    h("span", { class: failed ? "last-mark bad" : "last-mark" }, icon(failed ? "cross" : "check", failed ? T("unit.failure.one") : T("activity.col.ok"))),
    h("span", { class: "last-ago" }),
    h("b", { title: last.tool }, shortTool(last.tool) || "?"),
    h("span", { class: "machine" }, last.model || "?"),
    last.backend ? h("span", { class: "chip", "data-kind": "origin" }, labelFor("origin", last.backend)) : null,
    h("span", { class: "num" }, `${last.latency_ms != null ? `${fmtSec(last.latency_ms)} · ` : ""}${int(last.chars_in || 0)} ${T("unit.chars_short")}`),
  ]);
  setText(element.querySelector(".last-ago")!, ago);
}
