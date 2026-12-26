// What the page knows. Requests write here, sections read from here.
import type { Backend } from "../api/backend.ts";
import type { BackendStats } from "../api/backendStats.ts";
import type { Events, UsageEvent } from "../api/events.ts";
import type { Hooks } from "../api/hooks.ts";
import type { Inflight } from "../api/inflight.ts";
import type { ApiError } from "../api/request.ts";
import type { Stats } from "../api/stats.ts";
import type { Status } from "../api/status.ts";
import type { System } from "../api/system.ts";
import type { BackendView } from "./backendState.ts";
import type { Activity } from "./live.ts";
import { createCallClock } from "./ticker.ts";

export type Resource = "inflight" | "backend" | "backendStats" | "status" | "system" | "stats" | "events" | "hooks";

/** The daemon itself does not answer: what is on screen is the last it said, not how things are now. */
export const daemonLost = () => [state.errors.backend, state.errors.inflight].every((error) => error && !error.status);

export const state = {
  inflight: null as Inflight | null,
  activity: null as Activity | null,
  /** Counts the seconds of `inflight` between two answers. */
  callClock: createCallClock(),
  backend: null as Backend | null,
  view: null as BackendView | null,
  backendStats: null as BackendStats | null,
  status: null as Status | null,
  system: null as System | null,
  stats: null as Stats | null,
  events: null as Events | null,
  hooks: null as Hooks | null,
  /** When the daemon last answered a probe, by the visitor's clock. */
  heardAt: null as string | null,
  errors: {} as Partial<Record<Resource, ApiError>>,

  preset: "today",
  custom: { from: "", to: "" },
  tests: false,
  /** Not remembered on purpose: the panel never opens hiding most of the data. */
  project: "",
  auto: true,
  page: 0,
  /** Rows of the activity page on screen, for the detail dialog. */
  pageRows: [] as UsageEvent[],
};

/** The log is empty: nobody has delegated yet, in this range or in any other. */
export const neverUsed = () => !!state.inflight && !state.inflight.last_event;

/** Local, remote or paid, from the fastest answer that knows it. */
export const backendKind = () => state.backend?.backend_kind ?? state.status?.backend?.kind ?? null;
export const backendOrigin = () => state.backend?.origin ?? state.status?.backend?.origin ?? null;
export const backendHost = () => state.backend?.host ?? state.status?.backend?.host ?? state.status?.base_url ?? "";

/** Whether "local models" and "the GPU" would be wrong for these figures: the backend is a paid API, or
    the range has work done somewhere else. */
export const servedElsewhere = () => backendKind() === "paid"
  || (state.stats?.by_backend ?? []).some((row) => row.backend === "remote" && row.calls > 0);
