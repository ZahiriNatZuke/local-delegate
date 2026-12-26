import { request } from "./request.ts";

export const PATH = "/api/hooks";
export const EVERY_MS = 15_000;

export interface Hooks {
  enabled: boolean;
  total?: number;
  suggested?: number;
  rate?: number;
  by_category?: { category: string; suggested: number; total: number }[];
  by_reason?: { reason: string; total: number }[];
  read_total?: number;
}

export const getHooks = (query: string, signal?: AbortSignal) => request<Hooks>(PATH, query, signal);
