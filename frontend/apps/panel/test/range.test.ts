import assert from "node:assert/strict";
import { test } from "node:test";
import { buildQuery, computeRange, fillDays, localDayKey, localMidnight, tzOffsetText } from "../src/lib/range.ts";

process.env.TZ = "America/Bogota"; // UTC-5, no daylight saving
const NOW = new Date("2026-07-15T03:30:00Z"); // still the 14th in Bogota

test("today starts at YOUR midnight", () => {
  assert.deepEqual(computeRange("today", {}, NOW), { from: "2026-07-14T05:00:00.000Z", to: NOW.toISOString() });
  assert.equal(localDayKey(NOW), "2026-07-14");
});

test("7 and 30 days include today", () => {
  for (const [preset, days] of [["7", 7], ["30", 30]] as const) {
    const from = new Date(computeRange(preset, {}, NOW).from!);
    assert.equal((localMidnight(NOW).getTime() - from.getTime()) / 86_400_000, days - 1);
  }
});

test("the previous month goes from day 1 to day 1, also in January", () => {
  assert.deepEqual(computeRange("prev-month", {}, NOW), { from: "2026-06-01T05:00:00.000Z", to: "2026-07-01T05:00:00.000Z" });
  assert.equal(computeRange("prev-month", {}, new Date("2026-01-10T12:00:00Z")).from, "2025-12-01T05:00:00.000Z");
});

test("the custom range covers the whole last day, and half a range is allowed", () => {
  assert.deepEqual(computeRange("custom", { from: "2026-07-01", to: "2026-07-02" }, NOW),
    { from: "2026-07-01T05:00:00.000Z", to: "2026-07-03T04:59:59.999Z" });
  assert.deepEqual(computeRange("custom", { from: "", to: "2026-07-02" }, NOW).from, null);
});

test("an unknown preset makes nothing up", () => assert.deepEqual(computeRange("nope", {}, NOW), { from: null, to: null }));

test("one query for the three requests", () => {
  const range = { from: "a", to: "b" };
  assert.equal(buildQuery(range, false), "from=a&to=b");
  assert.equal(buildQuery(range, true, "es", "none"), "from=a&to=b&include_tests=1&project=none&lang=es");
  assert.equal(buildQuery({ from: null, to: null }, false), "");
});

test("the offset is written with its sign", () =>
  assert.deepEqual([-180, 0, 330].map(tzOffsetText), ["UTC-03:00", "UTC+00:00", "UTC+05:30"]));

test("days without delegations are zeros, not a gap", () => {
  const empty = (day: string) => ({ day, net: 0 });
  assert.deepEqual(fillDays([{ day: "2026-02-27", net: 5 }, { day: "2026-03-01", net: 7 }], empty).map((d) => [d.day, d.net]),
    [["2026-02-27", 5], ["2026-02-28", 0], ["2026-03-01", 7]]);
  const far = [{ day: "2020-01-01", net: 1 }, { day: "2026-01-01", net: 1 }];
  assert.equal(fillDays(far, empty), far);
  assert.deepEqual(fillDays([], empty), []);
});
