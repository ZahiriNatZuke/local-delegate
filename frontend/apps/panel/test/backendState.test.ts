import assert from "node:assert/strict";
import { beforeEach, test } from "node:test";
import type { Backend } from "../src/api/backend.ts";
import type { InflightCall } from "../src/api/inflight.ts";
import {
  activeFirst, backendBadge, fieldOf, modelState, roleChips, servesModel, sortModels, statusContradicts, visibleState,
  type BackendView,
} from "../src/lib/backendState.ts";
import { T } from "../src/lib/i18n.ts";
import { useTexts } from "./texts.ts";

beforeEach(() => useTexts());

const QWEN = "qwen36-35b-a3b";
const GOOD: Backend = {
  available: true, running_ok: true,
  running: [{ model: "gemma4-26b-a4b", state: "ready" }],
  models: ["gemma4-26b-a4b", QWEN, "gemma4-12b", "qwen35-2b"].map((id) => ({ id, status: id === "gemma4-26b-a4b" ? "loaded" : "unloaded" })),
};
const FAILED: Backend = {
  available: false, running_ok: false, running: [], models: GOOD.models!.map(({ id }) => ({ id, status: null })),
  models_stale: true, cause: "dns", label: "no resuelve", detail: "no se resuelve el nombre pc.lan (¿VPN o DNS?)",
};
const CATALOG = [
  { role: "mechanical", label: "mecánico", model: "gemma4-26b-a4b" },
  { role: "long", label: "largo", model: "gemma4-26b-a4b" },
  { role: "code", label: "código", model: QWEN },
  { role: "vision", label: "visión", model: "gemma4-12b" },
];
const after = (...probes: Backend[]) => probes.reduce<BackendView | null>((view, probe) => visibleState(view, probe), null)!;
const failed = (cause: string, label: string, detail = "") => ({ ...FAILED, cause, label, detail });

test("two failures in a row before saying it is down", () => {
  assert.deepEqual([GOOD, FAILED, FAILED, GOOD].map((_, i, all) => after(...all.slice(0, i + 1)).status),
    ["connected", "connected", "down", "connected"]);
  assert.equal(after(FAILED).status, "checking");
  assert.equal(after(FAILED, FAILED).status, "down");
});

test("the rows stand the first failure and go dim at the second", () => {
  const row = (...probes: Backend[]) => modelState("gemma4-26b-a4b", after(...probes));
  assert.equal(row(GOOD).text, "montado");
  assert.deepEqual([row(GOOD, FAILED).text, row(GOOD, FAILED).dimmed], ["montado", false]);
  const down = row(GOOD, FAILED, FAILED);
  assert.deepEqual([down.text, down.dimmed, down.title], ["desconocido", true, "sin conexión con el backend: no resuelve"]);
});

test("the badge says the cause", () => {
  const detail = "pc.lan:9292 responde 401: está arriba pero rechaza la credencial";
  const denied = failed("credential", "sin acceso", detail);
  assert.deepEqual(backendBadge(after(denied, denied)), { text: "sin acceso", tone: "warn", title: detail });
  const old = failed("credencial", "sin acceso", detail);
  assert.equal(backendBadge(after(old, old)).tone, "warn", "old cause names are understood");
  assert.deepEqual(backendBadge(after(FAILED, FAILED)), { text: "caído · no resuelve", tone: "bad", title: FAILED.detail });
  assert.deepEqual(backendBadge(after(GOOD), "http://pc.lan:9292/v1"), { text: "conectado", tone: "ok", title: "http://pc.lan:9292/v1" });
  const shaky = backendBadge(after(GOOD, FAILED));
  assert.equal(shaky.text, "conectado");
  assert.ok(shaky.title.includes(`último sondeo: ${FAILED.detail}`));
  assert.deepEqual([backendBadge(after(FAILED)).text, backendBadge(null).tone], ["comprobando…", "neutral"]);
});

test("the field says whose machine works", () => {
  assert.deepEqual([fieldOf(after(GOOD), "llama-swap"), fieldOf(after(GOOD), "paid"), fieldOf(after(FAILED, FAILED), "paid")],
    ["ground", "sky", "slab"]);
});

const withRunning = (state: string | null, over: Partial<Backend> = {}, status = "unloaded"): Backend => ({
  ...GOOD, running: state ? [{ model: QWEN, state }] : [],
  models: GOOD.models!.map((m) => (m.id === QWEN ? { ...m, status } : m)), ...over,
});
const CALL: InflightCall[] = [{ model: QWEN, tool: "local_summarize" }];
const state = (probe: Backend | Backend[], calls: InflightCall[] = [], model = QWEN) =>
  modelState(model, after(...[probe].flat()), calls);

test("model state: one rule per row, the first that fits", () => {
  const cases: [ReturnType<typeof state>, string][] = [
    [state([FAILED, FAILED], CALL), "esperando al backend"],
    [state([FAILED, FAILED]), "desconocido"],
    [state(withRunning("ready"), [{ ...CALL[0]!, local_wait: "slot" }]), "en cola local"],
    [state(withRunning(null, { running_ok: false }), CALL), "en curso"],
    [state(withRunning(null, { running_ok: false }, "loaded")), "montado"],
    [state(withRunning(null, { running_ok: false })), "frío"],
    [state(withRunning("starting", {}, "loaded"), CALL), "cargando"],
    [state(withRunning("ready"), CALL), "procesando"],
    [state(withRunning("ready")), "montado"],
    [state(withRunning(null, { running: [{ model: "gemma4-26b-a4b", state: "ready" }] }), CALL), "esperando turno"],
    [state(withRunning("stopping")), "descargando"],
    [state(withRunning(null)), "frío"],
  ];
  for (const [i, [row, text]] of cases.entries()) {
    assert.equal(row.text, text, `rule ${i + 1}`);
    assert.equal(row.dimmed, i < 2, `rule ${i + 1}`);
  }
  assert.equal(cases[2]![0].title, "esperando dentro de local-delegate: esperando plaza (máximo de llamadas a la vez)");
});

test("local wait: any reason counts, but only if every call waits", () => {
  const row = state(withRunning("ready"), [{ ...CALL[0]!, local_wait: "group_turn" }]);
  assert.equal(row.text, "en cola local");
  assert.ok(row.title.includes("group_turn"));
  assert.equal(state(withRunning("ready"), [{ ...CALL[0]!, local_wait: "slot" }, CALL[0]!]).text, "procesando");
  assert.equal(state(withRunning("ready"), [{ ...CALL[0]!, local_wait: "turn", turn_in_use: ["gemma4-26b-a4b"] }]).title,
    "esperando turno del daemon (en uso: gemma4-26b-a4b)");
});

test("waiting for a turn lists what is running, in words", () => {
  const running = [{ model: "gemma4-26b-a4b", state: "ready" }, { model: "qwen35-2b", state: "starting" }];
  assert.equal(state(withRunning(null, { running }), CALL).title,
    "llama-swap aún no lo atiende; en /running: gemma4-26b-a4b listo, qwen35-2b cargando");
  assert.equal(state(withRunning(null), CALL).title, "llama-swap aún no lo atiende; /running está vacío");
});

test("models go by role and then by id, with and without connection", () => {
  assert.deepEqual(sortModels(["gemma4-12b", "gemma4-26b-a4b", "qwen35-2b", QWEN], CATALOG),
    ["gemma4-26b-a4b", QWEN, "gemma4-12b", "qwen35-2b"]);
  assert.deepEqual(sortModels([], CATALOG), ["gemma4-26b-a4b", QWEN, "gemma4-12b"]);
  const alias = [{ role: "long", label: "largo", model: "long", names: ["long", "gemma4-26b-a4b"] }];
  assert.deepEqual(sortModels(["gemma4-26b-a4b"], alias), ["gemma4-26b-a4b"], "an alias adds no row of its own");
});

test("roles: main, fallback, none, and nothing without a catalogue", () => {
  const status = { catalog: CATALOG, fallback: [{ role: "long", label: "largo", model: "qwen38-backup" }, { role: "long", label: "largo", model: "gemma4-26b-a4b" }] };
  assert.deepEqual(roleChips("gemma4-26b-a4b", status).map((c) => [c.text, c.kind]), [["mecánico", "main"], ["largo", "main"]]);
  assert.deepEqual(roleChips("qwen38-backup", status).map((c) => [c.text, c.kind]), [["respaldo de largo", "fallback"]]);
  assert.deepEqual(roleChips("qwen35-2b", status).map((c) => [c.text, c.kind, c.title]), [["sin rol", "none", T("role.none_title")]]);
  assert.deepEqual([roleChips("qwen35-2b", null), roleChips("qwen35-2b", { catalog: [] })], [[], []]);
  const small = { role: "mechanical", label: "mecánico", model: "gemma3-4b" };
  assert.deepEqual([servesModel(small, "gemma3-4b:latest"), servesModel(small, "gemma3-4b:7b")], [true, false]);
});

test("the status chip accepts any value", () => {
  // The backend's word shows only when it says something else than the row.
  assert.deepEqual([statusContradicts("cold", "unloaded"), statusContradicts("mounted", "loaded"), statusContradicts("processing", "ready"),
    statusContradicts("loading", "starting"), statusContradicts("unknown", "loaded"), statusContradicts("cold", null)], Array(6).fill(false));
  assert.deepEqual([statusContradicts("cold", "loaded"), statusContradicts("mounted", "unloaded"), statusContradicts("cold", "sleeping")], [true, true, true]);
  const row = (id: string, state: "cold" | "processing" | "local_queue" | "mounted" | "unknown", dimmed = false) => ({ id, state, dimmed });
  assert.deepEqual(activeFirst([row("a", "cold"), row("b", "mounted"), row("c", "local_queue"), row("d", "processing"), row("e", "cold")]).map((r) => r.id), ["d", "c", "b", "a", "e"]);
  assert.deepEqual(activeFirst([row("a", "unknown", true), row("b", "unknown", true)]).map((r) => r.id), ["a", "b"]);
});
