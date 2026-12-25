import { request } from "./request.ts";

export const PATH = "/api/backend";
export const EVERY_MS = 2_000;

export interface RunningModel { model: string; state?: string }
export interface BackendModel { id: string; status?: string | null }

export interface Backend {
  available: boolean;
  running?: RunningModel[];
  running_ok?: boolean;
  models?: BackendModel[];
  models_stale?: boolean;
  role_models?: string[];
  /** Why it is not available, already worded by the daemon in the panel's language. */
  cause?: string | null;
  label?: string | null;
  detail?: string | null;
  origin?: string;
  host?: string;
  backend_kind?: string;
}

export const getBackend = (lang: string, signal?: AbortSignal) =>
  request<Backend>(PATH, `lang=${encodeURIComponent(lang)}`, signal);
