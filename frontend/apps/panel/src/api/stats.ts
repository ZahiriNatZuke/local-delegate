import { request } from "./request.ts";

export const PATH = "/api/stats";
export const EVERY_MS = 15_000;

export interface ClientRow {
  client: string;
  calls: number;
  backend_calls: number;
  tokens_net: number;
  main_calls?: number;
  subagent_calls?: number;
  mod_calls?: number;
  codex_calls?: number;
  unknown_caller_calls?: number;
}

export interface ProjectRow {
  /** Hash of the folder, or `none`. */
  project: string;
  name?: string | null;
  path?: string | null;
  calls: number;
  tokens_net: number;
}

export interface CostRow {
  name: string;
  thread: string;
  effort: string;
  cases: number;
  T: number;
  low_bound: number;
  estimate: number;
}

export interface Cost {
  figure?: { low_bound: number; estimate: number } | null;
  reason?: string | null;
  events?: number;
  T?: number;
  breakdown?: CostRow[];
  bar?: Record<string, number>;
  fallback?: { name?: string; thread?: string; invalid?: boolean; variable?: string };
  n_origin?: Record<string, number>;
  n_declared?: Record<string, number>;
  density?: {
    origin?: Record<string, number>;
    families?: Record<string, number>;
    family_density?: number;
    assumed_family?: number;
  };
  unpriced?: { n?: number; ids?: string[] };
  outside_base?: { images?: number; output_to_file?: number };
  table?: { consulted?: string };
}

export interface QuotaWindow {
  status: string;
  a_pct?: number | null;
  b_pct?: number | null;
  points?: number;
  rejection_points?: number;
  dispersion?: number | null;
  reason?: string | null;
  pct_reason?: string | null;
  warning?: string | null;
  discards?: Record<string, number>;
  drift?: boolean;
  reset?: string | null;
}

export interface Quota {
  five_hour?: QuotaWindow | null;
  seven_day?: QuotaWindow | null;
  has_aggregates?: boolean;
  command?: string;
}

export interface SpendRow {
  model: string;
  calls: number;
  reported?: number;
  estimated?: number;
  cost?: number;
}

export interface Spend {
  events?: number;
  total?: number;
  reported?: number;
  estimated?: number;
  n_reported?: number;
  n_estimated?: number;
  unpriced?: { n?: number; ids?: string[] };
  by_model?: SpendRow[];
  prices?: { consulted?: string; models?: Record<string, { input: number; output: number }> };
}

/** Totals of the whole range, computed by the server: their sums match the figures above them. */
export interface Series {
  by_day: { day: string; net: number; calls: number }[];
  by_tool: { tool: string; net: number; calls: number }[];
  by_model: { model: string; calls: number }[];
  by_source: { source: string; calls: number }[];
  latency_avg_ms: number | null;
}

export interface Stats {
  total?: { calls?: number; errors?: number };
  tokens_context_saved?: number;
  tokens_returned?: number;
  tokens_context_net?: number;
  tokens_generated_local?: number;
  tokens_local_input?: number;
  backend_calls?: number;
  estimated_events?: number;
  fallback_events?: number;
  by_backend?: { backend: string; calls: number }[];
  by_client?: ClientRow[];
  by_project?: ProjectRow[];
  cost?: Cost | null;
  images?: { n?: number; bytes?: number; chars_returned?: number } | null;
  backend_spend?: Spend | null;
  quota?: Quota | null;
  excluded_tests?: number;
  tests_in_range?: number;
  open_test_windows?: { id: string; start: string }[];
  series?: Series;
}

export const getStats = (query: string, signal?: AbortSignal) => request<Stats>(PATH, query, signal);
