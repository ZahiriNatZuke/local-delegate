import assert from "node:assert/strict";
import { test } from "node:test";
import { createScheduler, type Task } from "../src/api/scheduler.ts";

/** A clock moved by hand, and tasks whose answers are released by hand. */
function bench(tasks: Partial<Task>[]) {
  let now = 0;
  let visible = true;
  let next = 1;
  const timers = new Map<number, { at: number; callback: () => void }>();
  const calls: Record<string, AbortSignal[]> = {};
  const release: Record<string, ((error?: Error) => void)[]> = {};
  const scheduler = createScheduler(
    tasks.map((task) => ({
      every: 2000,
      run: (signal) => {
        (calls[task.name!] ??= []).push(signal);
        return new Promise<void>((resolve, reject) => {
          (release[task.name!] ??= []).push((error) => (error ? reject(error) : resolve()));
        });
      },
      ...task,
    })) as Task[],
    () => visible,
    {
      setTimeout: (callback, ms) => (timers.set(next, { at: now + ms, callback }), next++),
      clearTimeout: (handle) => void timers.delete(handle as number),
    },
  );
  const settle = () => new Promise((resolve) => setImmediate(resolve));
  return {
    scheduler, calls, timers, settle,
    count: (name: string) => calls[name]?.length ?? 0,
    show: (value: boolean) => (visible = value),
    async finish(name: string, error?: Error) { release[name]!.shift()!(error); await settle(); },
    async advance(ms: number) {
      const end = now + ms;
      for (;;) {
        const due = [...timers].filter(([, t]) => t.at <= end).sort((a, b) => a[1].at - b[1].at)[0];
        if (!due) break;
        timers.delete(due[0]); now = due[1].at; due[1].callback(); await settle();
      }
      now = end;
    },
  };
}

test("the next turn starts its cadence after the last one ends", async () => {
  const b = bench([{ name: "inflight" }]);
  b.scheduler.start();
  assert.equal(b.count("inflight"), 1);
  await b.advance(10_000);
  assert.equal(b.count("inflight"), 1, "a slow answer must not pile up requests");
  await b.finish("inflight");
  await b.advance(1_999);
  assert.equal(b.count("inflight"), 1);
  await b.advance(1);
  assert.equal(b.count("inflight"), 2);
});

test("a failed turn keeps the cadence", async () => {
  const b = bench([{ name: "backend" }]);
  b.scheduler.start();
  await b.finish("backend", new Error("down"));
  await b.advance(2_000);
  assert.equal(b.count("backend"), 2);
});

test("a slow task does not hold the others", async () => {
  const b = bench([{ name: "inflight" }, { name: "backend" }]);
  b.scheduler.start();
  await b.finish("inflight");
  await b.advance(2_000);
  assert.deepEqual([b.count("inflight"), b.count("backend")], [2, 1]);
});

test("asking again joins the request in flight", async () => {
  const b = bench([{ name: "stats" }]);
  b.scheduler.start();
  void b.scheduler.refresh("stats");
  void b.scheduler.refresh("stats");
  assert.equal(b.count("stats"), 1);
});

test("a restart aborts the old request and only the new one plans the next turn", async () => {
  const b = bench([{ name: "stats", every: 15_000 }]);
  b.scheduler.start();
  void b.scheduler.refresh("stats", { restart: true });
  assert.equal(b.count("stats"), 2);
  assert.equal(b.calls.stats![0]!.aborted, true);
  assert.equal(b.calls.stats![1]!.aborted, false);
  await b.finish("stats", new Error("aborted"));
  assert.equal(b.timers.size, 0);
  await b.finish("stats");
  assert.equal(b.timers.size, 1);
});

test("fast polls stop with the tab hidden and slow ones do not", async () => {
  const b = bench([{ name: "inflight", pauseHidden: true }, { name: "stats", every: 15_000 }]);
  b.scheduler.start();
  await b.finish("inflight");
  await b.finish("stats");
  b.show(false);
  await b.advance(15_000);
  assert.deepEqual([b.count("inflight"), b.count("stats")], [1, 2]);
  b.show(true);
  b.scheduler.wake();
  assert.equal(b.count("inflight"), 2, "it refreshes at once, without waiting for its turn");
});

test("a task switched off waits, wakes when it is back on and obeys a manual refresh", async () => {
  let auto = false;
  const b = bench([{ name: "stats", every: 15_000, enabled: () => auto }]);
  b.scheduler.start();
  assert.equal(b.count("stats"), 1, "the first load does not depend on the switch");
  await b.finish("stats");
  await b.advance(60_000);
  b.scheduler.wake();
  assert.equal(b.count("stats"), 1);
  void b.scheduler.refresh("stats");
  assert.equal(b.count("stats"), 2);
  await b.finish("stats");
  auto = true;
  await b.advance(15_000);
  assert.equal(b.count("stats"), 3);
});

test("after stop nothing runs", async () => {
  const b = bench([{ name: "status" }]);
  b.scheduler.start();
  await b.finish("status");
  b.scheduler.stop();
  await b.advance(600_000);
  assert.equal(b.count("status"), 1);
});
