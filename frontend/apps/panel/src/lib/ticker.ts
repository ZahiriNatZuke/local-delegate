// The clock of the calls in progress. The daemon says how long each one has run only when it is asked,
// every two seconds and a bit; between answers the page counts by itself, so each second shows once.
import type { InflightCall } from "../api/inflight.ts";

/** How often the page looks at its clock. Under a second on purpose: a one-second timer drifts against
    the seconds it counts, and then one shows twice or is never seen. */
export const TICK_MS = 250;
/** Answers travel and are rounded: a start that moves less than this is the same start. */
export const TOLERANCE_MS = 1_500;

export interface CallClock {
  /** A new answer of the daemon, heard at `now`. */
  sync(calls: InflightCall[], now: number): void;
  /** The same calls with their whole seconds at `now`. */
  at(calls: InflightCall[], now: number): InflightCall[];
}

/** Keeps `kept` while the news agree with it, so a slower answer never sets a clock back. */
export const steady = (kept: number | undefined, heard: number): number =>
  kept !== undefined && Math.abs(kept - heard) < TOLERANCE_MS ? kept : heard;

const keyOf = (call: InflightCall, index: number) => String(call.id ?? `${call.tool}:${call.model}:${index}`);
const isTime = (value: unknown): value is number => Number.isFinite(value) && (value as number) >= 0;

export function createCallClock(): CallClock {
  let starts = new Map<string, number>();
  let waits = new Map<string, number>();
  const follow = (kept: Map<string, number>, calls: InflightCall[], field: "elapsed_s" | "wait_s", now: number) => {
    const next = new Map<string, number>();
    calls.forEach((call, index) => {
      const seconds = call[field];
      const key = keyOf(call, index);
      if (isTime(seconds)) next.set(key, steady(kept.get(key), now - seconds * 1000));
    });
    return next;
  };
  const seconds = (start: number | undefined, now: number) =>
    start === undefined ? undefined : Math.max(0, Math.floor((now - start) / 1000));
  return {
    sync(calls, now) {
      starts = follow(starts, calls, "elapsed_s", now);
      waits = follow(waits, calls, "wait_s", now);
    },
    at: (calls, now) => calls.map((call, index) => {
      const key = keyOf(call, index);
      return {
        ...call,
        elapsed_s: seconds(starts.get(key), now) ?? call.elapsed_s,
        wait_s: seconds(waits.get(key), now) ?? call.wait_s,
      };
    }),
  };
}
