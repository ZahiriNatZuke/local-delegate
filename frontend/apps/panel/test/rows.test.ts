import assert from "node:assert/strict";
import { beforeEach, test } from "node:test";
import type { InflightCall } from "../src/api/inflight.ts";
import type { UsageEvent } from "../src/api/events.ts";
import { eventRows, failureText, modelMarks, pieceMark, sheetsOf, slowText, splitText } from "../src/lib/activity.ts";
import { calibratedWindows, costFacts, foldCost, noStatsText, quotaLines, spendLines, testsLines } from "../src/lib/explain.ts";
import { inflightRow } from "../src/lib/inflightRow.ts";
import { labelFor, projectLabel } from "../src/lib/labels.ts";
import { headBadge, liveBadge, readActivity, secondsSince } from "../src/lib/live.ts";
import { memoryLevel, systemRows } from "../src/lib/systemRows.ts";
import { visibleState } from "../src/lib/backendState.ts";
import { fmtBytes } from "../src/lib/format.ts";
import { T } from "../src/lib/i18n.ts";
import { useTexts } from "./texts.ts";

beforeEach(() => useTexts());

const call = (extra: Partial<InflightCall> = {}): InflightCall => ({ id: "1", tool: "local_summarize", model: "m", elapsed_s: 1, chars_in: 1234, ...extra });
const chip = (extra: Partial<InflightCall>) => inflightRow(call(extra)).chips[0];
const event = (extra: Partial<UsageEvent> = {}): UsageEvent => ({ ts: "2026-07-15T10:00:00Z", tool: "local_explain_code", model: "m", ...extra });

test("in progress: the phase of a chunked call and its sheets", () => {
  assert.equal(chip({ chunks: 3, chunk: 2 })!.text, "Trozo 2/3");
  assert.equal(chip({ chunks: 3, chunk: 3, phase: "reduce" })!.text, "Combinando 3 trozos…");
  assert.equal(chip({ chunks: 3, chunk: 1, phase: "retry" })!.text, "Dividiendo trozo 1/3");
  const split = chip({ chunks: 4, chunk: 3, phase: "retry", part: 2, parts: 3 })!;
  assert.equal(split.text, "Trozo 3/4 · dividido en 3 · parte 2");
  assert.ok(split.title!.startsWith("La respuesta del trozo 3 no cupo y se dividió en 3 partes"));
  assert.deepEqual(inflightRow(call({ chunks: 3, chunk: 2 })).pieces, { done: 1, active: 1, total: 3 });
  assert.deepEqual(inflightRow(call({ chunks: 3, chunk: 3, phase: "reduce" })).pieces, { done: 3, active: 0, total: 3 });
  for (const waiting of ["waiting_backend", "queued"])
    assert.deepEqual(inflightRow(call({ chunks: 3, chunk: 2, state: waiting })).pieces, { done: 1, active: 0, total: 3 });
  assert.equal(inflightRow(call()).pieces, null);
});

test("in progress: what waits, for how long and why", () => {
  const queued = inflightRow(call({ state: "queued", chunks: 3, chunk: 2, wait_s: 41, elapsed_s: 90, local_wait: "slot" }));
  assert.equal(queued.group, "queued");
  assert.equal(queued.chips[0]!.text, "Espera 2/3 · 41 s");
  assert.equal(queued.chips[0]!.title, "1 de 3 trozos hechos; el trozo 2 espera para enviarse. Lleva 41 s esperando; 1 min 30 s desde que empezó la llamada");
  assert.equal(queued.title, T("backend.queued_slot_title"));
  assert.equal(inflightRow(call({ state: "queued", wait_s: 5 })).chips[0]!.text, "Espera · 5 s");
  const turn = inflightRow(call({ state: "queued", local_wait: "turn", turn_in_use: ["gemma4-26b-a4b"], queue_position: 2 }));
  assert.equal(turn.title, "esperando turno del daemon (en uso: gemma4-26b-a4b) · Puesto 2 en la cola de turno");
  const swap = inflightRow(call({ state: "waiting_backend", backend_wait: { b: "ready", a: "starting", c: "stopping" } }));
  assert.deepEqual([swap.group, swap.chips[0]!.text], ["waiting", "cargado: a, b"]);
});

test("in progress: what a queued row says in each case", () => {
  const queued = (extra: Partial<InflightCall>) => inflightRow(call({ state: "queued", elapsed_s: 115, ...extra }));
  assert.equal(queued({ local_wait: "turn" }).title, "esperando turno del daemon (en uso: nada)");
  assert.equal(queued({}).title, "Aún no ha empezado");
  assert.equal(inflightRow(call({ state: "running" })).title, "");
  const long = queued({ local_wait: "slot", chunks: 4, chunk: 1, wait_s: 113 }).chips[0]!;
  assert.equal(long.text, "Espera 1/4 · 1 min 53 s");
  assert.ok(long.title!.endsWith("Lleva 1 min 53 s esperando; 1 min 55 s desde que empezó la llamada"));
  // A daemon that does not say how long it waited: the total only, no chip.
  assert.deepEqual(queued({ local_wait: "slot" }).chips, []);
  const reduce = queued({ local_wait: "slot", chunks: 3, chunk: 3, phase: "reduce" }).chips;
  assert.deepEqual(reduce.map((c) => c.text), ["Espera combinar 3"]);
});

test("in progress: the machine shows only when the call says one", () => {
  const hosts = (extra: Partial<InflightCall>) => inflightRow(call(extra)).chips.filter((c) => c.kind === "host");
  assert.deepEqual(hosts({ host: "remote-mac" }).map((c) => [c.text, c.title]), [["remote-mac", "Pedida desde remote-mac"]]);
  assert.deepEqual(hosts({}), []);
});

test("the detail says where each parameter came from", () => {
  const params = eventRows(event({ backend_params: {
    role: "code", values: { a: 1, b: 2, c: 3 }, source: { a: "model", b: "env", c: "file" },
  } })).find((r) => r.key === "params")!;
  assert.deepEqual(params.lines.map((l) => l.tag), ["modelo", "variable", "fichero"]);
});

test("in progress: origin, machine and background job", () => {
  const row = inflightRow(call({ backend: "remote", host: "mac", job: "j-1" }));
  assert.deepEqual(row.chips.map((c) => c.text), ["Remoto", "mac", "trabajo"]);
  assert.deepEqual([row.tool, row.toolTitle, row.meta], ["summarize", "local_summarize", "1 s · 1.234 car."]);
});

test("activity marks", () => {
  assert.deepEqual([slowText(event({ slow: true, pace_rel: 0.37 })), slowText(event({ slow: false, pace_rel: 0.8 })), slowText(event({ pace_rel: 0.4 }))], ["lento ×0,37", "", ""]);
  assert.equal(splitText(event({ wait_ms: 47_000, inference_ms: 10_500 })), "espera 47,0 s · inferencia 10,5 s");
  assert.equal(splitText(event({ latency_ms: 57_500 })), "");
  assert.deepEqual([pieceMark(event({ chunks: 4, pieces: 3 }))!.text, pieceMark(event({ chunks: 3, pieces: 3 }))!.text, pieceMark(event({ chunks: 4 }))!.text, pieceMark(event())], ["3 +1", "3×", "4×", null]);
  assert.equal(pieceMark(event({ chunks: 4, pieces: 3 }))!.title, "3 trozos · 4 llamadas al backend");
  assert.deepEqual(modelMarks(event()), []);
  assert.deepEqual(modelMarks(event({ model_requested: "x", routing: "affinity" })), []);
  const marks = modelMarks(event({ model_requested: "big", fallback_class: "model", reasoning_chars: 1200, backend_params: { role: "code", values: { temperature: 1 } }, backend_params_rejected: true }));
  assert.deepEqual(marks.map((m) => m.text), ["↪ big", "razonó", "parám. ✕"]);
  assert.equal(marks[2]!.title, "El backend rechazó los parámetros del rol code (temperature)");
});

test("the detail only has rows for what the event has", () => {
  assert.deepEqual(eventRows(event()).map((r) => r.key), ["result", "time", "model"]);
  assert.deepEqual(eventRows(null), []);
  const rows = Object.fromEntries(eventRows(event({
    chunks: 4, pieces: 3, reasoning_skipped: "context", steps: [{ kind: "map" }, { kind: "map" }, { kind: "reduce" }],
    model_requested: "big", fallback_reason: "http_500",
    backend_params: { role: "code", values: { think: false, top: { k: 1 } }, source: { think: "env" } },
    source: "path", chars_in: 4000, chars_out: 400, density: { text: [250, "measured"], returned: [200, "unnumbered"] },
  })).map((r) => [r.key, r.lines.map((l) => l.text)]));
  assert.deepEqual(rows.params, ["think = off", 'top = {"k":1}']);
  assert.deepEqual([rows.pieces, rows.calls, rows.steps, rows.status], [["3"], ["4"], ["map ×2 → reduce"], ["sin razonamiento: contexto"]]);
  assert.deepEqual(rows.fallback, ["big ↪ m", "http_500"]);
  assert.deepEqual(rows.net, ["1.400 = 1.600 − 200"]);
});

const detail = (extra: Partial<UsageEvent>) =>
  Object.fromEntries(eventRows(event(extra)).map((r) => [r.key, r.lines.map((l) => l.text)]));

test("the detail says how it ended and why", () => {
  assert.equal(eventRows(event())[0]!.lines[0]!.text, "Correcta");
  const failed = detail({ ok: false, error_class: "read_timeout", error: "ReadTimeout", latency_ms: 57_500, wait_ms: 47_000, inference_ms: 10_500, chars_in: 72_563, chars_out: 0 });
  assert.deepEqual([failed.result, failed.error, failed.chars], [["Falló: Tiempo agotado"], ["ReadTimeout"], ["72.563 → 0"]]);
  assert.deepEqual(failed.latency, ["57,5 s", "espera 47,0 s · inferencia 10,5 s"]);
  assert.equal(eventRows(event({ ok: false }))[0]!.lines[0]!.text, "Falló, sin causa registrada");
  assert.equal(eventRows(event({ ok: false }))[0]!.lines[0]!.kind, "bad");
  assert.equal(failureText(event({ ok: false, error_class: "endpoint", connection_failure: "refused" })), "No se pudo conectar (conexión rechazada)");
  assert.equal(failureText(event({ ok: true, error_class: "endpoint" })), "");
  assert.equal(detail({ error: "left over" }).error, undefined, "a call that went well shows no error");
  assert.equal(detail({ ok: false, error: "x".repeat(900) }).error![0]!.length, 400);
  const rejected = eventRows(event({ backend_params_rejected: true })).find((r) => r.key === "rejected")!;
  assert.deepEqual([rejected.label, rejected.lines[0]!.text], ["Parámetros rechazados", "el backend no los aceptó"]);
});

test("the sheets of a chunked delegation", () => {
  assert.deepEqual(sheetsOf(event({ pieces: 4 })), { done: 4, total: 4 });
  assert.deepEqual(sheetsOf(event({ ok: false, pieces: 4, steps: [{ kind: "map" }, { kind: "map" }] })), { done: 2, total: 4 });
  assert.equal(sheetsOf(event({ ok: false, pieces: 4 })), null, "how far it got is not known");
  assert.deepEqual([sheetsOf(event()), sheetsOf(event({ pieces: 1 }))], [null, null]);
});

test("the memories warn late, and with a word", () => {
  const ram = (pct: number) => memoryLevel("ram", pct);
  assert.deepEqual([ram(84).tone, ram(85), ram(92).tone, ram(93)], ["", { tone: "warn", word: "justa" }, "warn", { tone: "bad", word: "al límite" }]);
  assert.deepEqual([memoryLevel("vram", 96), memoryLevel("vram", 97).tone], [{ tone: "", word: "" }, "bad"]);
});

test("the header says the backend is down before saying it is live", () => {
  const now = Date.parse("2026-07-15T12:00:00Z");
  const recent = readActivity({ inflight: [], count: 0, last_event_ts: "2026-07-15T11:59:00Z", now: "2026-07-15T12:00:00Z" }, now);
  const probe = (extra: object) => ({ available: false, ...extra }) as Parameters<typeof visibleState>[1];
  const down = (extra: object) => visibleState(visibleState(null, probe(extra)), probe(extra));
  assert.equal(headBadge(false, visibleState(null, probe({ available: true })), recent, now).tone, "live");
  assert.deepEqual([headBadge(false, down({ cause: "refused", label: "nadie escucha" }), recent, now).tone, headBadge(false, down({ cause: "refused" }), recent, now).text], ["bad", "BACKEND CAÍDO"]);
  const denied = headBadge(false, down({ cause: "credential", label: "sin acceso" }), recent, now);
  assert.deepEqual([denied.tone, denied.text], ["warn", "SIN ACCESO"]);
  assert.equal(headBadge(true, visibleState(null, probe({ available: true })), recent, now).text, "SIN CONEXIÓN");
});

test("the breakdown of cost keeps every row, on its own or in the sum", () => {
  const row = (estimate: number, T = 100) => ({ name: "m", thread: "main", effort: "low", cases: 2, T, low_bound: estimate / 2, estimate });
  const eight = [1, 8, 3, 7, 2, 6, 5].map((n) => row(n)).concat(row(99, -50));
  const { top, rest } = foldCost(eight);
  assert.deepEqual(top.map((r) => r.estimate), [8, 7, 6, 5, 3]);
  assert.deepEqual(rest, { n: 3, cases: 6, T: 150, low_bound: 1.5, estimate: 3 });
  assert.deepEqual([foldCost(eight.slice(0, 6)).top.length, foldCost(eight.slice(0, 6)).rest], [6, null]);
});

test("bytes in the unit that reads best", () => {
  assert.deepEqual([fmtBytes(17_232_705), fmtBytes(900), fmtBytes(2048), fmtBytes(null)], ["16,4 MiB", "900 B", "2,0 KiB", "–"]);
});

test("the system says what it does not measure", () => {
  const mac = { platform: "darwin", origin: "remote", host: "pc.ts.net:9292", panel_url: "https://pc.ts.net:9393/", ram: null, vram: null, processes: [] };
  assert.deepEqual(systemRows(mac), { showProcesses: false, rows: [
    { label: "Backend", value: "pc.ts.net", href: "https://pc.ts.net:9393/" }, { label: "RAM / VRAM", value: null, href: null }] });
  const ram = { used_gb: 1, total_gb: 2, pct: 1 };
  assert.deepEqual(systemRows({ platform: "win32", origin: "local", ram, processes: [] }), { rows: [], showProcesses: true });
  const linux = systemRows({ platform: "linux", origin: "remote", host: "pc.lan:9292", panel_url: "javascript:alert(1)", ram, processes: [{ name: "python", pid: 1 }] });
  assert.deepEqual(linux, { rows: [{ label: "Backend", value: "pc.lan", href: null }], showProcesses: true });
  assert.deepEqual(systemRows({ platform: "darwin", origin: "local", processes: [] }).rows.map((r) => r.label), ["RAM / VRAM", "Procesos"]);
});

test("live, idle, busy and nothing yet, against the server's clock", () => {
  const now = Date.parse("2026-07-15T12:00:00Z");
  const activity = (minutes: number, running = 0) => readActivity({
    inflight: Array.from({ length: running }, () => call()), count: running, last_event: null,
    last_event_ts: new Date(now - minutes * 60_000).toISOString(), now: new Date(now - 3_600_000).toISOString(),
  }, now);
  // The browser is one hour ahead of the server, so 65 minutes by its clock are 5.
  assert.equal(liveBadge(activity(65), now).tone, "live");
  assert.equal(liveBadge(activity(95), now).tone, "idle");
  assert.equal(liveBadge(activity(65, 2), now).text, "EN CURSO (2)");
  assert.equal(liveBadge(null, now).text, "SIN DATOS");
  assert.equal(secondsSince(new Date(now - 3_608_000).toISOString(), 3_600_000, now), 8);
});

test("the tests dialog", () => {
  assert.match(testsLines({ excluded_tests: 3 })[0]!, /3 filas de prueba/);
  assert.match(testsLines({ tests_in_range: 1 })[0]!, /1 fila de prueba/);
  assert.equal(testsLines({})[0], T("tests.line.none"));
  assert.match(testsLines({ open_test_windows: [{ id: "w-1", start: "2026-07-15T10:00:00Z" }] })[1]!, /`w-1`/);
});

test("cost, quota and spend never make a figure up", () => {
  assert.deepEqual([costFacts({}), quotaLines({}), spendLines(null)], [null, [], []]);
  assert.equal(costFacts({ cost: { figure: null, reason: "sin precio" } })!.lead, "Sin cifra: sin precio");
  assert.equal(costFacts({ cost: { figure: { low_bound: 1, estimate: 2.5 } } })!.lead, "Entre $1,00 y ~$2,50");
  const quota = { five_hour: { status: "uncalibrated", reason: "x", discards: { reset: 2, small_delta: 0 } }, seven_day: { status: "calibrated", a_pct: 1, b_pct: 2, points: 3 }, command: "cmd" };
  assert.equal(calibratedWindows(quota), 1);
  const lines = quotaLines({ quota });
  assert.match(lines[0]!, /los genera cmd/);
  assert.match(lines[1]!, /reinicio 2/);
  assert.ok(!lines[1]!.includes("variación"));
  assert.match(lines[2]!, /entre 1,0 % y 2,0 %/);
  assert.equal(spendLines({ n_reported: 4 }).at(-1), T("spend.line.no_prices"));
});

test("llama-swap's version is only blamed for a 404", () => {
  assert.match(noStatsText({ available: false, status_http: 404, label: "x" }), /v236/);
  assert.equal(noStatsText({ available: false, label: "no resuelve" }), "sin datos: no resuelve");
  assert.equal(noStatsText(null), "sin datos");
});

test("labels: known values, old ones and unknown ones", () => {
  assert.equal(labelFor("hookReason", "avisó"), "Avisó");
  assert.equal(labelFor("hookReason", "new_reason"), "New reason");
  assert.equal(labelFor("client", null), "Sin dato");
  assert.deepEqual([projectLabel({ project: "none" }), projectLabel({ project: "ab", name: null }), projectLabel({ project: "ab", name: "x" })],
    ["Sin proyecto", "Proyecto sin nombre", "x"]);
});
