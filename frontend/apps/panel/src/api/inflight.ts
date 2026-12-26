import { request } from "./request.ts";

export const PATH = "/api/inflight";
export const EVERY_MS = 2_000;

export interface InflightCall {
  id?: string;
  tool: string | null;
  model: string | null;
  source?: string | null;
  chars_in?: number | null;
  backend?: string | null;
  host?: string | null;
  job?: string | null;
  elapsed_s?: number;
  /** `queued`, `waiting_backend` or running; daemons before 0.45 do not send it. */
  state?: string;
  phase?: string;
  chunk?: number;
  chunks?: number;
  part?: number;
  parts?: number;
  wait_s?: number;
  queue_position?: number;
  local_wait?: string | null;
  turn_in_use?: string[];
  backend_wait?: Record<string, string> | null;
}

export interface LastEvent {
  ts: string;
  tool: string | null;
  model: string | null;
  backend: string | null;
  chars_in: number | null;
  latency_ms: number | null;
  ok: boolean | null;
}

export interface Inflight {
  inflight: InflightCall[];
  count: number;
  last_event_ts: string | null;
  last_event: LastEvent | null;
  now: string;
}

export const getInflight = (signal?: AbortSignal) => request<Inflight>(PATH, "", signal);
