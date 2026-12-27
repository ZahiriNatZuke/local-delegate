// One call in progress, as data: what its row says, chip by chip. The section only draws it.
import type { InflightCall } from "../api/inflight.ts";
import { turnWords } from "./backendState.ts";
import { fmtRunning, int } from "./format.ts";
import { T } from "./i18n.ts";
import { labelFor, shortTool } from "./labels.ts";

export type Group = "running" | "waiting" | "queued";
export interface Chip { text: string; title?: string; kind?: string }
export interface InflightRow {
  id: string;
  group: Group;
  tool: string;
  toolTitle: string;
  model: string;
  title: string;
  chips: Chip[];
  /** Pieces of the document: how many are done, how many in work and how many in all, one sheet each. */
  pieces: { done: number; active: number; total: number } | null;
  meta: string;
}

export const groupOf = (call: InflightCall): Group =>
  call.state === "queued" ? "queued" : call.state === "waiting_backend" ? "waiting" : "running";

const positive = (value: unknown): value is number => Number.isFinite(value) && (value as number) > 0;

function pieceChip(call: InflightCall, queued: boolean): Chip | null {
  const { chunks, phase } = call;
  const waited = queued && Number.isFinite(call.wait_s) && call.wait_s! >= 0 ? call.wait_s! : null;
  const waitText = waited === null ? "" : fmtRunning(waited);
  // A piece split again says how far its split has got.
  if (chunks && positive(call.part) && positive(call.parts)) {
    const words = { chunk: call.chunk || 1, chunks, part: call.part, parts: call.parts };
    return { text: T("backend.part", words), title: T("backend.part_title", words), kind: "piece" };
  }
  const words = { n: call.chunk || 1, total: chunks ?? 0 };
  let label = "";
  if (queued && chunks && phase !== "retry")
    label = T(phase === "reduce" ? "backend.combining_waiting" : "backend.chunk_waiting", words);
  else if (queued && waitText && !chunks) label = T("backend.waiting_short");
  if (label) {
    const why = [];
    if (chunks && phase !== "reduce")
      why.push(T("backend.chunk_waiting_title", { done: Math.max(0, words.n - 1), total: chunks, n: words.n }));
    if (waitText) why.push(T("backend.waited_title", { wait: waitText, total: fmtRunning(call.elapsed_s || 0) }));
    return { text: waitText ? `${label} · ${waitText}` : label, title: why.join(". "), kind: "piece" };
  }
  if (!chunks) return null;
  const key = phase === "reduce" ? "backend.combining" : phase === "retry" ? "backend.retrying" : "backend.chunk";
  return { text: T(key, words), kind: "piece" };
}

function queuedTitle(call: InflightCall, queued: boolean): string {
  if (call.local_wait === "turn") {
    const place = queued && positive(call.queue_position)
      ? T("backend.queue_position_title", { n: call.queue_position }) : "";
    return [turnWords(call), place].filter(Boolean).join(" · ");
  }
  if (!queued) return "";
  if (call.local_wait === "slot") return T("backend.queued_slot_title");
  return T(call.local_wait ? "backend.queued_local_title" : "backend.queued_start_title");
}

export function inflightRow(call: InflightCall, index = 0): InflightRow {
  const group = groupOf(call);
  const queued = group === "queued";
  const chips: Chip[] = [];
  const piece = pieceChip(call, queued);
  if (piece) chips.push(piece);

  let title = queuedTitle(call, queued);
  if (group === "waiting") {
    const loaded = Object.entries(call.backend_wait ?? {})
      .filter(([, state]) => state === "ready" || state === "starting").map(([model]) => model).sort().join(", ");
    title = loaded ? T("backend.wait_backend_title", { models: loaded }) : T("backend.wait_backend_unknown");
    chips.push({ text: loaded ? T("backend.loaded_chip", { models: loaded }) : title, title, kind: "loaded" });
  }
  if (call.backend) chips.push({ text: labelFor("origin", call.backend), kind: "origin" });
  if (typeof call.host === "string" && call.host)
    chips.push({ text: call.host, title: T("backend.host_title", { host: call.host }), kind: "host" });
  if (typeof call.job === "string" && call.job)
    chips.push({ text: T("backend.job_chip"), title: T("backend.job_title", { job: call.job }), kind: "job" });

  const total = Number(call.chunks) || 0;
  const done = call.phase === "reduce" ? total : Math.min(total, Math.max(0, (Number(call.chunk) || 1) - 1));
  // Only a call the backend is answering has a piece in work: one that waits has none.
  const active = group === "running" && done < total ? 1 : 0;
  return {
    id: String(call.id ?? `${call.tool}:${call.model}:${index}`),
    group,
    tool: shortTool(call.tool),
    toolTitle: String(call.tool ?? ""),
    model: String(call.model ?? ""),
    title,
    chips,
    pieces: total > 1 ? { done, active, total } : null,
    meta: `${fmtRunning(call.elapsed_s || 0)} · ${int(call.chars_in || 0)} ${T("unit.chars_short")}`,
  };
}
