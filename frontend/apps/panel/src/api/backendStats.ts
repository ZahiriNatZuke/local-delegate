import { request } from "./request.ts";

export const PATH = "/api/backend/stats";
export const EVERY_MS = 60_000;

export interface Percentiles { p50?: number | null; p95?: number | null }

export interface BackendStats {
  available: boolean;
  backend_kind?: string;
  status_http?: number | null;
  label?: string | null;
  detail?: string | null;
  stats?: {
    total_requests?: number | null;
    gen_histogram?: Percentiles | null;
    prompt_histogram?: Percentiles | null;
    total_input_tokens?: number;
    total_output_tokens?: number;
    total_cache_tokens?: number;
  } | null;
}

export const getBackendStats = (lang: string, signal?: AbortSignal) =>
  request<BackendStats>(PATH, `lang=${encodeURIComponent(lang)}`, signal);
