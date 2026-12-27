// The clock of the calls in progress. The daemon says how long each one has run only when it is asked,
// every two seconds and a bit; between answers the page counts by itself, so each second shows once.
import type { InflightCall } from "../api/inflight.ts";

/** How often the page looks at its clock. Under a second on purpose: a one-second timer drifts against
    the seconds it counts, and then one shows twice or is never seen. */
export const TICK_MS = 250;
/** How far the page counts on its own after an answer. Past it, it would be making the figure up: the
    daemon hangs, or the tab was hidden and nothing was asked. */
export const AHEAD_MS = 10_000;
/** A start heard this much earlier is a better one: the answer before it took long to arrive. */
const EARLIER_MS = 1_500;
/** A slow answer can only make a start look later. This much later is not a delay any more. */
const LATER_MS = 5_000;

export interface CallClock {
  /** A new answer of the daemon, heard at `now`. */
  sync(calls: InflightCall[], now: number): void;
  /** The daemon stopped answering: the seconds stay as they are until the next answer. */
  hold(now: number): void;
  /** The same calls with their whole seconds at `now`. */
  at(calls: InflightCall[], now: number): InflightCall[];
}

/** Keeps `kept` while the news agree with it, so a slower answer never sets a clock back. */
export const steady = (kept: number | undefined, heard: number): number =>
  kept !== undefined && heard > kept - EARLIER_MS && heard < kept + LATER_MS ? kept : heard;

interface Count { start: number; said: number }

const keyOf = (call: InflightCall, index: number) => String(call.id ?? `${call.tool}:${call.model}:${index}`);
const isTime = (value: unknown): value is number => Number.isFinite(value) && (value as number) >= 0;

export function createCallClock(): CallClock {
  let runs = new Map<string, Count>();
  let waits = new Map<string, Count>();
  let limit = 0;
  const follow = (kept: Map<string, Count>, calls: InflightCall[], field: "elapsed_s" | "wait_s", now: number) => {
    const next = new Map<string, Count>();
    calls.forEach((call, index) => {
      const said = call[field];
      if (!isTime(said)) return;
      const key = keyOf(call, index);
      const before = kept.get(key);
      const heard = now - said * 1000;
      // Fewer seconds than last time: it is another wait, counted from zero.
      const same = before && said >= before.said ? before.start : undefined;
      next.set(key, { start: steady(same, heard), said });
    });
    return next;
  };
  const seconds = (count: Count | undefined, now: number) =>
    count && Math.max(0, Math.floor((Math.min(now, limit) - count.start) / 1000));
  return {
    sync(calls, now) {
      runs = follow(runs, calls, "elapsed_s", now);
      waits = follow(waits, calls, "wait_s", now);
      limit = now + AHEAD_MS;
    },
    hold(now) { limit = Math.min(limit, now); },
    at: (calls, now) => calls.map((call, index) => {
      const key = keyOf(call, index);
      return {
        ...call,
        elapsed_s: seconds(runs.get(key), now) ?? call.elapsed_s,
        wait_s: seconds(waits.get(key), now) ?? call.wait_s,
      };
    }),
  };
}
