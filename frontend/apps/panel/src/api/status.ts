import { request } from "./request.ts";

export const PATH = "/api/status";
export const EVERY_MS = 60_000;

export interface CatalogEntry { role: string; label: string; model: string; names?: string[] }
export interface ToolInfo { name: string; summary?: string }

export interface Status {
  version?: string;
  base_url?: string;
  backend?: { origin?: string; host?: string; kind?: string };
  catalog?: CatalogEntry[];
  fallback?: CatalogEntry[];
  tools?: ToolInfo[];
  log_dir?: string;
}

export const getStatus = (lang: string, signal?: AbortSignal) =>
  request<Status>(PATH, `lang=${encodeURIComponent(lang)}`, signal);
