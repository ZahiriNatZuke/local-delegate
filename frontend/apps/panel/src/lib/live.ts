import type { Inflight } from "../api/inflight.ts";
import { backendBadge, type BackendView } from "./backendState.ts";
import { fmtLocalTs, plural } from "./format.ts";
import { T } from "./i18n.ts";
import { steady } from "./ticker.ts";

/** Minutes without activity before the panel says it is at rest. */
export const IDLE_MINUTES = 30;

export interface Activity {
  running: number;
  lastEventTs: string | null;
  /** Browser clock minus server clock: with a wrong clock, "N minutes ago" is still right. */
  skewMs: number;
}

/** `before` is the last reading: its clock difference stays while the new one agrees, or "8 s ago" would
    go back to 7 with every slower answer. */
export function readActivity(data: Inflight, now = Date.now(), before: Activity | null = null): Activity {
  const server = Date.parse(data.now);
  return {
    running: data.inflight?.length ?? 0,
    lastEventTs: data.last_event_ts ?? null,
    skewMs: Number.isFinite(server) ? steady(before?.skewMs, now - server) : 0,
  };
}

export interface LiveBadge { tone: "busy" | "live" | "idle" | "warn" | "bad"; text: string; title: string }

export function liveBadge(activity: Activity | null, now = Date.now()): LiveBadge {
  if (activity?.running) {
    const n = activity.running;
    return {
      tone: "busy",
      text: T("live.busy") + (n > 1 ? ` (${n})` : ""),
      title: T("live.busy_title", { what: plural(n, "unit.delegation") }),
    };
  }
  const last = activity?.lastEventTs ? Date.parse(activity.lastEventTs) : Number.NaN;
  if (!activity || !Number.isFinite(last))
    return { tone: "idle", text: T("live.no_data"), title: T("live.none_title") };
  const minutes = (now - activity.skewMs - last) / 60_000;
  const when = fmtLocalTs(activity.lastEventTs);
  if (minutes > IDLE_MINUTES)
    return { tone: "idle", text: T("live.idle"), title: T("live.idle_title", { when, min: Math.round(minutes) }) };
  return { tone: "live", text: T("live.live"), title: T("live.last_title", { when }) };
}

/** The badge of the header. It looks first at who does the work: "live" next to a backend that is down
    would be two answers to the same question. */
export function headBadge(lost: boolean, view: BackendView | null, activity: Activity | null, now = Date.now()): LiveBadge {
  if (lost) return { tone: "bad", text: T("live.lost"), title: "" };
  if (view?.status === "down") {
    const { tone, text, title } = backendBadge(view);
    return tone === "warn" ? { tone, text: text.toUpperCase(), title } : { tone: "bad", text: T("live.down"), title };
  }
  return liveBadge(activity, now);
}

/** Whole seconds since an instant of the server's clock. */
export const secondsSince = (ts: string, skewMs: number, now = Date.now()) =>
  Math.max(0, Math.floor((now - skewMs - Date.parse(ts)) / 1000));
