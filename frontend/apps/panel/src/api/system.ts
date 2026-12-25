import { request } from "./request.ts";

export const PATH = "/api/system";
export const EVERY_MS = 5_000;

export interface ProcessInfo {
  name: string;
  pid: number;
  ram_mb?: number | null;
  vram_mb?: number | null;
  self?: boolean;
}

export interface System {
  ram?: { used_gb: number; total_gb: number; pct: number } | null;
  vram?: { used_mb: number; total_mb: number; pct: number; gpu_util_pct?: number | null } | null;
  processes?: ProcessInfo[];
  backend_kind?: string;
  platform?: string;
  origin?: string;
  host?: string;
  panel_url?: string;
}

export const getSystem = (lang: string, signal?: AbortSignal) =>
  request<System>(PATH, `lang=${encodeURIComponent(lang)}`, signal);
