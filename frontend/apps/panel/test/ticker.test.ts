import assert from "node:assert/strict";
import { beforeEach, test } from "node:test";
import type { InflightCall } from "../src/api/inflight.ts";
import { fmtRunning } from "../src/lib/format.ts";
import { readActivity, secondsSince } from "../src/lib/live.ts";
import { AHEAD_MS, createCallClock, TICK_MS } from "../src/lib/ticker.ts";
import { useTexts } from "./texts.ts";

beforeEach(() => useTexts());

const call = (extra: Partial<InflightCall> = {}): InflightCall => ({ id: "a", tool: "local_summarize", model: "m", ...extra });

/** What the page would show looking at its clock every `TICK_MS`, with an answer of the daemon every
    2 s plus a delay that changes, each rounded to a tenth as the daemon does. */
function shown(seconds: number, field: "elapsed_s" | "wait_s", delays = [30, 410, 5, 900, 120, 700, 15]): number[] {
  const clock = createCallClock();
  let calls: InflightCall[] = [];
  let answer = 0;
  let next = 0;
  const seen: number[] = [];
  for (let now = 0; now <= seconds * 1000; now += TICK_MS) {
    while (next <= now) {
      const delay = delays[answer++ % delays.length]!;
      calls = [call({ [field]: Math.round(next / 100) / 10 })];
      clock.sync(calls, next + delay);
      next += 2000 + delay;
    }
    seen.push(clock.at(calls, now)[0]![field]!);
  }
  return seen;
}

for (const field of ["elapsed_s", "wait_s"] as const)
  test(`${field}: every second shows once and in order, whatever the daemon takes to answer`, () => {
    const seen = shown(60, field);
    const steps = seen.slice(1).map((value, index) => value - seen[index]!);
    assert.ok(steps.every((step) => step === 0 || step === 1), JSON.stringify(seen));
    assert.ok(seen.at(-1)! >= 58, `stuck at ${seen.at(-1)}`);
  });

test("answers that take very different times never set it back", () => {
  const seen = shown(60, "elapsed_s", [1_700, 20, 2_900, 40]);
  assert.ok(seen.slice(1).every((value, index) => value >= seen[index]!), JSON.stringify(seen));
});

test("without answers it stops: at once if the daemon fails, soon if it hangs", () => {
  const clock = createCallClock();
  const calls = [call({ elapsed_s: 12, wait_s: 3 })];
  clock.sync(calls, 0);
  assert.equal(clock.at(calls, 600_000)[0]!.elapsed_s, 12 + AHEAD_MS / 1000); // the tab was hidden
  clock.hold(2_000);
  clock.hold(4_000);
  assert.deepEqual([2_000, 60_000].map((now) => clock.at(calls, now)[0]!.elapsed_s), [14, 14]);
  assert.equal(clock.at(calls, 60_000)[0]!.wait_s, 5);
  clock.sync([call({ elapsed_s: 70 })], 58_000); // it answers again
  assert.equal(clock.at(calls, 59_000)[0]!.elapsed_s, 71);
});

test("a clock that is really off follows the daemon", () => {
  const clock = createCallClock();
  clock.sync([call({ elapsed_s: 10 })], 0);
  clock.sync([call({ elapsed_s: 40 })], 2_000); // the computer slept
  assert.equal(clock.at([call()], 3_000)[0]!.elapsed_s, 41);
  clock.sync([call({ elapsed_s: 43, wait_s: 9 })], 5_000);
  clock.sync([call({ elapsed_s: 45 })], 7_000);
  clock.sync([call({ elapsed_s: 47, wait_s: 0 })], 9_000); // another wait, from zero
  assert.equal(clock.at([call()], 9_100)[0]!.wait_s, 0);
});

test("each call has its own clock and a daemon without seconds shows none", () => {
  const clock = createCallClock();
  const calls = [call({ id: "a", elapsed_s: 5 }), call({ id: "b", elapsed_s: 70 }), call({ id: "c" })];
  clock.sync(calls, 1_000);
  assert.deepEqual(clock.at(calls, 3_000).map((one) => one.elapsed_s), [7, 72, undefined]);
  assert.equal(clock.at(calls, 3_000)[0]!.wait_s, undefined);
});

test("what is running shows whole seconds", () => {
  assert.deepEqual([0, 9.9, 59.9, 60, 75, 3_900].map(fmtRunning), ["0 s", "9 s", "59 s", "1 min", "1 min 15 s", "1 h 5 min"]);
});

test("«ago» does not go back when an answer takes longer", () => {
  const server = Date.parse("2026-07-15T12:00:00Z");
  const data = (ms: number) => ({ inflight: [], count: 0, last_event_ts: null, last_event: null, now: new Date(server + ms).toISOString() });
  const ts = new Date(server - 8_000).toISOString();
  const first = readActivity(data(0), server + 10);
  const slow = readActivity(data(2_000), server + 2_900, first);
  assert.equal(secondsSince(ts, first.skewMs, server + 2_020), 10);
  assert.equal(secondsSince(ts, slow.skewMs, server + 2_900), 10);
  assert.equal(readActivity(data(0), server + 60_000, first).skewMs, 60_000);
});
