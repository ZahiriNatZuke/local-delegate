import { request } from "./request.ts";

export const PATH = "/api/events";
export const EVERY_MS = 15_000;

/** `[c100, origin]`: characters per 100 Claude tokens, resolved by the server. */
export type DensityCell = [number, string] | null;

/** One line of the usage log. Every field is optional: old lines have fewer. */
export interface UsageEvent {
  ts: string;
  tool?: string | null;
  model?: string | null;
  source?: string | null;
  backend?: string | null;
  backend_host?: string | null;
  ok?: boolean | number | null;
  chars_in?: number | string | null;
  chars_out?: number | string | null;
  tokens_in?: number | string | null;
  tokens_out?: number | string | null;
  latency_ms?: number | null;
  wait_ms?: number | null;
  inference_ms?: number | null;
  tok_s?: number | null;
  slow?: boolean;
  pace_rel?: number | null;
  /** Calls to the backend, not pieces. */
  chunks?: number | string | null;
  pieces?: number | null;
  steps?: { kind?: string }[] | null;
  program_only?: boolean;
  coalesced?: boolean;
  /** Why there was no connection. Old lines only say that there was none. */
  connection_failure?: string | boolean | null;
  output_to_file?: boolean;
  input_unit?: string | null;
  density?: Record<string, DensityCell> | null;
  model_requested?: string | null;
  routing?: string | null;
  fallback_reason?: string | null;
  fallback_class?: string | null;
  error_class?: string | null;
  /** What the tool or the backend said, as the log has it. */
  error?: string | null;
  reasoning_chars?: number | null;
  reasoning_skipped?: string | null;
  backend_params?: {
    role?: string;
    values?: Record<string, unknown>;
    source?: Record<string, string>;
  } | null;
  backend_params_rejected?: boolean;
}

export interface Events {
  meta?: {
    chars_per_token?: number;
    log_dir?: string;
    count?: number;
    files_read?: string[];
  };
  /** Newest first, at most 5000: figures and charts come from `/api/stats`, never from here. */
  events?: UsageEvent[];
}

export const getEvents = (query: string, signal?: AbortSignal) => request<Events>(PATH, query, signal);
