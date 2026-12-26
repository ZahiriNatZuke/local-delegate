// What the panel says about the backend and each model. The visible state (two failed probes before
// "down") is the SAME code as the mod's band: it is imported from the plugin, never copied.
import type { Backend } from "../api/backend.ts";
import type { InflightCall } from "../api/inflight.ts";
import type { CatalogEntry, Status } from "../api/status.ts";
import {
  initialView as sharedInitialView,
  visibleState as sharedVisibleState,
} from "../../../../../src/local_delegate/resources/claude-plugin/local-delegate/mod/common.js";
import { legacyValue, T } from "./i18n.ts";

export interface BackendView {
  status: "checking" | "connected" | "down";
  available: boolean;
  /** Probe the rows are painted from: the last good one while a single failure is forgiven. */
  ref: Backend | null;
  lastGood: Backend | null;
  failures: number;
  last: Backend | null;
}

export const initialView = sharedInitialView as () => BackendView;
export const visibleState = sharedVisibleState as (previous: BackendView | null, probe: Backend) => BackendView;

/** Causes where SOMEBODY answers: a warning with its label, not "down". */
const ANSWERING = new Set(["credential", "http_error", "invalid_response", "no_response"]);

export type Tone = "ok" | "warn" | "bad" | "neutral";
export interface Badge { text: string; tone: Tone; title: string }

export function backendBadge(view: BackendView | null, baseUrl = ""): Badge {
  const { status, failures, last } = view ?? initialView();
  if (status === "connected") {
    const detail = last?.detail || last?.label || T("badge.no_answer");
    return { text: T("badge.connected"), tone: "ok", title: baseUrl + (failures > 0 ? T("badge.last_probe", { detail }) : "") };
  }
  const title = last?.detail || "";
  if (status === "checking") return { text: T("badge.checking"), tone: "neutral", title };
  const label = last?.label || last?.cause || T("badge.no_answer");
  if (ANSWERING.has(legacyValue("connectionCause", last?.cause) ?? "")) return { text: label, tone: "warn", title };
  return { text: T("badge.down", { label }), tone: "bad", title };
}

/** Which colour field the "now" band wears: whose machine does the work. */
export type Field = "ground" | "sky" | "slab";
export function fieldOf(view: BackendView | null, kind: string | null | undefined): Field {
  if (view?.status === "down") return "slab";
  return kind === "paid" ? "sky" : "ground";
}

/** Every id the backend may list for a role's entry: the role's, the real one and its aliases. */
const namesOf = (entry: CatalogEntry | null | undefined) =>
  entry?.names?.length ? entry.names : entry?.model ? [entry.model] : [];
/** Ollama lists `gemma3-4b:latest` for the id `gemma3-4b`. */
export const servesModel = (entry: CatalogEntry, model: string) =>
  namesOf(entry).some((name) => name === model || (!name.includes(":") && model === `${name}:latest`));

/** What the backend lists plus the catalogue, by the first role that uses each model and then by id. */
export function sortModels(ids: (string | null | undefined)[], catalog: CatalogEntry[] = []): string[] {
  const merged = [...new Set(ids.filter((id): id is string => !!id))];
  for (const entry of catalog)
    if (entry?.model && !merged.some((id) => servesModel(entry, id))) merged.push(entry.model);
  const position = (id: string) => {
    const found = catalog.findIndex((entry) => entry && servesModel(entry, id));
    return found < 0 ? catalog.length : found;
  };
  return merged.sort((a, b) => position(a) - position(b) || (a < b ? -1 : a > b ? 1 : 0));
}

export interface RoleChip { text: string; kind: "main" | "fallback" | "none"; title: string }

/** The roles of a model. Without a catalogue nothing is known, so nothing is said. */
export function roleChips(model: string, status: Status | null | undefined): RoleChip[] {
  const catalog = status?.catalog ?? [];
  if (!catalog.length) return [];
  const main = catalog.filter((entry) => servesModel(entry, model)).map((entry) => entry.label);
  const backup = new Set((status?.fallback ?? [])
    .filter((entry) => servesModel(entry, model) && !main.includes(entry.label))
    .map((entry) => entry.label));
  if (!main.length && !backup.size)
    return [{ text: T("role.none"), kind: "none", title: T("role.none_title") }];
  return [
    ...main.map((role): RoleChip => ({ text: role, kind: "main", title: "" })),
    ...[...backup].map((role): RoleChip =>
      ({ text: T("role.fallback", { role }), kind: "fallback", title: T("role.fallback_title", { role }) })),
  ];
}

/** The daemon's own turn, in words: which models hold it. */
export const turnWords = (call: InflightCall) =>
  T("model.turn", { models: (call.turn_in_use ?? []).join(", ") || T("model.turn_nothing") });

export type ModelCode =
  | "waiting_backend" | "unknown" | "local_queue" | "running" | "mounted" | "cold" | "loading"
  | "processing" | "waiting_turn" | "unloading";
export interface ModelRow { state: ModelCode; text: string; title: string; dimmed: boolean }

const KNOWN_RUNNING = ["ready", "starting", "stopping"];

/** State of one model. The rules go in order and the first that fits wins. */
export function modelState(model: string, view: BackendView | null, inflight: InflightCall[] = []): ModelRow {
  const { available, ref, last } = view ?? initialView();
  const calls = inflight.filter((call) => call?.model === model);
  const busy = calls.length > 0;
  const entry = (ref?.running ?? []).find((item) => item?.model === model);
  const running = entry ? entry.state || "ready" : null;
  const listed = (ref?.models ?? []).find((item) => item?.id === model)?.status ?? null;
  const row = (state: ModelCode, title = ""): ModelRow =>
    ({ state, text: T(`model.state.${state}`), title, dimmed: !available });

  if (!available && busy) return row("waiting_backend");
  if (!available) return row("unknown", T("model.title.no_connection", { label: last?.label || T("badge.checking") }));
  if (busy && calls.every((call) => call.local_wait != null)) {
    const reasons = new Set<string>();
    const turns = new Set<string>();
    for (const call of calls) {
      if (call.local_wait === "turn") turns.add(turnWords(call));
      else reasons.add(call.local_wait === "slot" ? T("model.wait.slot") : String(call.local_wait));
    }
    const inside = reasons.size ? [T("model.title.waiting_inside", { reasons: [...reasons].join(", ") })] : [];
    return row("local_queue", [...inside, ...turns].join("; "));
  }
  if (!ref?.running_ok) return row(busy ? "running" : listed === "loaded" ? "mounted" : "cold");
  if (running === "starting") return row("loading");
  if (running === "ready") return row(busy ? "processing" : "mounted");
  if (busy) {
    const list = (ref.running ?? []).filter((item) => item?.model).map((item) => {
      const state = item.state || "ready";
      return `${item.model} ${KNOWN_RUNNING.includes(state) ? T(`model.running.${state}`) : state}`;
    });
    return row("waiting_turn", list.length
      ? T("model.title.not_served_running", { list: list.join(", ") })
      : T("model.title.not_served_empty"));
  }
  return row(running === "stopping" ? "unloading" : "cold");
}

/** Colour of a model's mark, from the code of its state and never from its words. */
export function modelTone(state: ModelCode): "busy" | "ready" | "waiting" | "off" {
  if (state === "processing" || state === "running") return "busy";
  if (state === "mounted") return "ready";
  return state === "cold" || state === "unknown" ? "off" : "waiting";
}

const ORDER = { busy: 0, waiting: 1, ready: 2, off: 3 };
/** Busy, waiting and mounted models before the cold ones; within each, the order they came in. */
export const activeFirst = <Row extends { state: ModelCode; dimmed: boolean }>(rows: Row[]): Row[] =>
  [...rows].sort((a, b) => ORDER[a.dimmed ? "off" : modelTone(a.state)] - ORDER[b.dimmed ? "off" : modelTone(b.state)]);

/** What /v1/models may say of a model in each of our states without telling anything new. */
const AGREES: Partial<Record<ModelCode, string[]>> = {
  cold: ["unloaded"], mounted: ["loaded", "ready"], processing: ["loaded", "ready"], running: ["loaded", "ready", "unloaded"],
  loading: ["starting", "loaded", "unloaded"], unloading: ["stopping", "loaded", "unloaded"],
};
/** True when the status of /v1/models says something else than the state of the row. Without a backend
    that answers, or while the call waits here, there is nothing to compare. */
export function statusContradicts(state: ModelCode, status: string | null | undefined): boolean {
  if (!status || state === "unknown" || state === "waiting_backend") return false;
  const agrees = AGREES[state] ?? ["loaded", "ready", "unloaded"];
  return !agrees.includes(status);
}
