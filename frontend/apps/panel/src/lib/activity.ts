// The activity table and the detail of one delegation, as data. Every field is optional: a line of
// an old log only shows what it has.
import type { UsageEvent } from "../api/events.ts";
import { acct } from "./accounting.ts";
import { fmtLocalTs, fmtNum, fmtSec, int } from "./format.ts";
import { T } from "./i18n.ts";
import { labelFor } from "./labels.ts";

export interface Mark { text: string; title: string; kind: string }

/** Below its model's normal speed: `lento ×0,37`. */
export const slowText = (e: UsageEvent) =>
  e.slow === true && e.pace_rel != null ? T("activity.slow", { x: fmtNum(e.pace_rel, 2) }) : "";

/** Waiting and inference apart; without `inference_ms` no split is made up. */
export const splitText = (e: UsageEvent) =>
  e.inference_ms == null ? "" : T("activity.split", { wait: fmtSec(e.wait_ms), inference: fmtSec(e.inference_ms) });

/** Why it failed, in words: its class and, without a connection, what happened to it. */
export function failureText(e: UsageEvent): string {
  if (e.ok !== false || !e.error_class) return "";
  const cause = typeof e.connection_failure === "string" && e.connection_failure;
  return labelFor("failureClass", e.error_class) + (cause ? ` (${labelFor("connectionCause", cause)})` : "");
}

/** The pieces of a document as sheets: done and total. Of a failure only the steps in the log count. */
export function sheetsOf(e: UsageEvent): { done: number; total: number } | null {
  const total = Number(e.pieces) || 0;
  if (total < 2) return null;
  if (e.ok !== false) return { done: total, total };
  if (!Array.isArray(e.steps)) return null;
  return { done: Math.min(total, e.steps.filter((step) => step?.kind === "map").length), total };
}

export const isFallback = (e: UsageEvent) => !!e.model_requested && e.routing !== "affinity";

export function paramKeys(e: UsageEvent): string[] {
  const values = e.backend_params?.values;
  return values && typeof values === "object" ? Object.keys(values) : [];
}

/** `3 +1`: three pieces and one more backend call. Old lines only know the calls: `4×`. */
export function pieceMark(e: UsageEvent): Mark | null {
  if (!e.chunks) return null;
  const calls = Number(e.chunks) || 0;
  const pieces = Number(e.pieces) > 0 ? Number(e.pieces) : 0;
  if (!pieces) return { text: `${e.chunks}×`, title: T("activity.chunks_title", { n: String(e.chunks) }), kind: "pieces" };
  return {
    text: calls > pieces ? `${pieces} +${calls - pieces}` : `${pieces}×`,
    title: T("activity.pieces_title", { pieces, calls }),
    kind: "pieces",
  };
}

export function modelMarks(e: UsageEvent): Mark[] {
  const marks: Mark[] = [];
  if (isFallback(e)) {
    const cause = e.fallback_reason || e.fallback_class || T("activity.no_cause");
    marks.push({
      text: `↪ ${e.model_requested}`, kind: "fallback",
      title: T("activity.fallback_title", { model: e.model ?? "", requested: e.model_requested!, cause }),
    });
  }
  const reasoning = Number(e.reasoning_chars);
  if (reasoning > 0)
    marks.push({ text: T("activity.reasoning"), title: T("activity.reasoning_title", { n: int(reasoning) }), kind: "reasoning" });
  const rejected = e.backend_params_rejected === true;
  if (e.backend_params || rejected) {
    const vars = { role: e.backend_params?.role || "–", keys: paramKeys(e).join(", ") || "–" };
    marks.push({
      text: T(rejected ? "activity.params_rejected" : "activity.params"),
      title: T(rejected ? "activity.params_rejected_title" : "activity.params_title", vars),
      kind: rejected ? "rejected" : "params",
    });
  }
  return marks;
}

/** One line of a value: words, with an optional tag before or after. */
export interface Piece { text: string; tag?: string; kind?: string; sheets?: { done: number; total: number } | null }
export interface DetailRow { key: string; label: string; lines: Piece[] }

const MAX_ERROR = 400;
/** Label -> value rows of the dialog. A field that is missing gives no row. */
export function eventRows(e: UsageEvent | null | undefined): DetailRow[] {
  if (!e) return [];
  const rows: DetailRow[] = [];
  const add = (key: string, lines: Piece[]) => {
    if (lines.length) rows.push({ key, label: T(`event.key.${key}`), lines });
  };
  const count = (key: string, value: unknown) => add(key, Number(value) > 0 ? [{ text: int(Number(value)) }] : []);

  const why = failureText(e);
  add("result", [e.ok === false
    ? { text: why ? T("event.failed", { cause: why }) : T("event.failed_unknown"), kind: "bad" }
    : { text: T("event.ok") }]);
  add("error", e.ok === false && e.error ? [{ text: String(e.error).slice(0, MAX_ERROR), kind: "machine" }] : []);
  add("time", e.ts ? [{ text: fmtLocalTs(e.ts) }] : []);
  const split = splitText(e);
  add("latency", e.latency_ms == null ? [] : [{ text: fmtSec(e.latency_ms) }, ...(split ? [{ text: split, kind: "soft" }] : [])]);
  add("chars", e.chars_in == null && e.chars_out == null ? []
    : [{ text: `${int(Number(e.chars_in) || 0)} → ${int(Number(e.chars_out) || 0)}` }]);
  add("model", e.model ? [{ text: e.model, kind: "machine" }] : []);
  const params = e.backend_params && typeof e.backend_params === "object" ? e.backend_params : null;
  add("role", params?.role ? [{ text: params.role }] : []);
  add("params", paramKeys(e).map((key) => {
    const value = params!.values![key];
    const shown = typeof value === "boolean" ? (value ? "on" : "off")
      : value !== null && typeof value === "object" ? JSON.stringify(value) : String(value);
    const from = params!.source?.[key];
    return { tag: T(`event.source.${from === "env" || from === "model" ? from : "file"}`), text: `${key} = ${shown}`, kind: "machine" };
  }));
  add("rejected", e.backend_params_rejected === true ? [{ text: T("event.rejected"), kind: "bad" }] : []);
  const status: Piece[] = [];
  if (e.reasoning_skipped)
    status.push({ text: e.reasoning_skipped === "context" ? T("event.skipped.context") : String(e.reasoning_skipped), kind: "warn" });
  add("status", status);
  count("reasoning_chars", e.reasoning_chars);
  add("pieces", Number(e.pieces) > 0 ? [{ text: int(Number(e.pieces)), sheets: sheetsOf(e) }] : []);
  count("calls", e.chunks);
  const steps: [string, number][] = [];
  for (const step of Array.isArray(e.steps) ? e.steps : []) {
    const kind = String(step?.kind || "?");
    const last = steps.at(-1);
    if (last?.[0] === kind) last[1]++;
    else steps.push([kind, 1]);
  }
  add("steps", steps.length ? [{ text: steps.map(([kind, n]) => (n > 1 ? `${kind} ×${n}` : kind)).join(" → "), kind: "machine" }] : []);
  if (isFallback(e)) {
    const cause = e.fallback_reason || e.fallback_class;
    add("fallback", [{ text: `${e.model_requested} ↪ ${e.model ?? ""}`, kind: "machine" }, ...(cause ? [{ text: cause, kind: "warn" }] : [])]);
  }
  const account = acct(e);
  if (account.saved || account.returned)
    add("net", [{ text: `${int(account.net)} = ${int(account.saved)} − ${int(account.returned)}` }]);
  return rows;
}
