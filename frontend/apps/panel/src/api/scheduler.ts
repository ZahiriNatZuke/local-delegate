// One scheduler for every poll of the page.
//
// Each task chains: its next turn is set when the last one ENDS, so a slow answer never piles up
// requests, and a failed one keeps its cadence. Asking for a refresh while a request is in flight
// joins it; with `restart` (the filters changed) the old one is aborted and its answer dropped.

export interface Task {
  name: string;
  /** Milliseconds between the end of a turn and the start of the next. */
  every: number;
  run: (signal: AbortSignal) => Promise<void>;
  /** Fast polls stop while the tab is hidden and run at once when it comes back. */
  pauseHidden?: boolean;
  /** Asked at every turn: a task that says no waits for the next one. A manual refresh ignores it. */
  enabled?: () => boolean;
}

export interface Clock {
  setTimeout: (callback: () => void, ms: number) => unknown;
  clearTimeout: (handle: unknown) => void;
}

interface Slot {
  task: Task;
  timer: unknown;
  flight: { abort: AbortController; done: Promise<void> } | null;
}

export interface Scheduler {
  start(): void;
  stop(): void;
  refresh(name: string, options?: { restart?: boolean }): Promise<void>;
  /** The page became visible: paused tasks and enabled ones run now. */
  wake(): void;
}

const browserClock: Clock = {
  setTimeout: (callback, ms) => globalThis.setTimeout(callback, ms),
  clearTimeout: (handle) => globalThis.clearTimeout(handle as number),
};

export function createScheduler(
  tasks: Task[],
  isVisible: () => boolean,
  clock: Clock = browserClock,
): Scheduler {
  const slots = new Map<string, Slot>(tasks.map((task) => [task.name, { task, timer: null, flight: null }]));
  let running = false;

  const plan = (slot: Slot) => {
    clock.clearTimeout(slot.timer);
    slot.timer = running ? clock.setTimeout(() => turn(slot), slot.task.every) : null;
  };

  const launch = (slot: Slot): Promise<void> => {
    clock.clearTimeout(slot.timer);
    slot.timer = null;
    const abort = new AbortController();
    const flight = { abort, done: Promise.resolve() };
    slot.flight = flight;
    flight.done = slot.task
      .run(abort.signal)
      .catch(() => {}) // the task paints its own failure; a poll never breaks the page
      .then(() => {
        if (slot.flight !== flight) return; // replaced by a restart, which plans the next turn
        slot.flight = null;
        plan(slot);
      });
    return flight.done;
  };

  const turn = (slot: Slot) => {
    const paused = slot.task.pauseHidden && !isVisible();
    if (paused || slot.task.enabled?.() === false) plan(slot);
    else void launch(slot);
  };

  const refresh = (name: string, options: { restart?: boolean } = {}): Promise<void> => {
    const slot = slots.get(name);
    if (!slot) throw new Error(`unknown task: ${name}`);
    if (slot.flight) {
      if (!options.restart) return slot.flight.done;
      slot.flight.abort.abort();
    }
    return launch(slot);
  };

  return {
    refresh,
    start() {
      running = true;
      for (const slot of slots.values()) if (!slot.flight) void launch(slot);
    },
    stop() {
      running = false;
      for (const slot of slots.values()) {
        clock.clearTimeout(slot.timer);
        slot.timer = null;
        slot.flight?.abort.abort();
        slot.flight = null;
      }
    },
    wake() {
      if (!running) return;
      for (const slot of slots.values()) {
        const due = slot.task.pauseHidden || (slot.task.enabled && slot.task.enabled());
        if (due && !slot.flight) void launch(slot);
      }
    },
  };
}
