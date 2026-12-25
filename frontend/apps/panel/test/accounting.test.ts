import assert from "node:assert/strict";
import { test } from "node:test";
import { acct, claudeTokens } from "../src/lib/accounting.ts";
import type { UsageEvent } from "../src/api/events.ts";
import { useTexts } from "./texts.ts";

useTexts();
const DENSITY = { text: [250, "measured"], returned: [223, "unnumbered"], output: [223, "unnumbered"] } as UsageEvent["density"];
const event = (extra: Partial<UsageEvent> = {}): UsageEvent =>
  ({ ts: "2026-07-15T10:00:00+00:00", tool: "local_summarize", model: "m", source: "path", chars_in: 4000, chars_out: 400, ok: true, density: DENSITY, ...extra });

test("text that is not a number is not added as text", () => {
  const [garbage, asText, numbers] = [
    event({ chars_in: "abc", chars_out: "12 KB", chunks: "x", tokens_in: "y" }),
    event({ chars_in: "4000", chars_out: "400", chunks: "2" }),
    event({ chunks: 2, tokens_in: 7, tokens_out: 3 }),
  ].map(acct);
  for (const field of ["calls", "tokensIn", "tokensOut", "saved", "returned", "charsSavedText"] as const)
    assert.equal(typeof garbage![field], "number", field);
  assert.equal(garbage!.charsSavedText, 0);
  assert.equal(garbage!.calls, 1);
  assert.deepEqual([asText!.calls, asText!.charsSavedText], [2, 4000]);
  assert.deepEqual([numbers!.calls, numbers!.tokensIn, numbers!.tokensOut], [2, 7, 3]);
});

test("saved and returned go through the resolved density, rounded down", () => {
  const a = acct(event());
  assert.deepEqual([a.saved, a.returned, a.net], [1600, 179, 1421]);
  assert.equal(claudeTokens(4000, "text", { density: { text: [200, "measured"] } }), 2000);
  assert.throws(() => claudeTokens(1, "other" as never, {}));
});

test("without density both are zero", () => {
  const a = acct(event({ density: null }));
  assert.deepEqual([a.saved, a.returned], [0, 0]);
});

test("a net can be negative and a failure counts nothing", () => {
  assert.ok(acct(event({ chars_in: 400, chars_out: 800 })).net < 0);
  const failed = acct(event({ ok: false, tokens_in: 900, chunks: 3 }));
  assert.deepEqual([failed.saved, failed.returned, failed.tokensIn, failed.estimated, failed.calls], [0, 0, 900, false, 3]);
  for (const ok of [null, 0, undefined]) assert.equal(acct(event({ ok })).failed, false);
});

test("an image does not subtract from the net", () => {
  const a = acct(event({ tool: "local_describe_image", chars_in: 250_000, chars_out: 800, tokens_in: 1200, density: { text: null, returned: null } }));
  assert.deepEqual([a.bytesSavedImage, a.net, a.charsReturned], [250_000, 0, 800]);
});

test("output written to a file is saved and returns nothing", () => {
  const a = acct(event({ source: "inline", chars_out: 4000, output_to_file: true }));
  assert.deepEqual([a.saved, a.returned], [Math.floor(400_000 / 223), 0]);
});

test("backend calls: connection failures, program rows and joined calls", () => {
  const calls = (extra: Partial<UsageEvent>) => acct(event(extra)).calls;
  assert.equal(calls({ ok: false, connection_failure: true }), 0);
  assert.equal(calls({ ok: false, connection_failure: true, chunks: 2 }), 2);
  assert.equal(calls({ program_only: true }), 0);
  const joined = acct(event({ coalesced: true }));
  assert.deepEqual([joined.calls, joined.saved, joined.failed], [0, 0, false]);
});

test("affinity is not a fallback, and old causes are translated", () => {
  assert.equal(acct(event({ model_requested: "a" })).fallback, true);
  assert.equal(acct(event({ model_requested: "a", routing: "affinity" })).fallback, false);
  assert.equal(acct(event({ ok: false, error_class: "configuracion" })).cause, "configuration");
});
