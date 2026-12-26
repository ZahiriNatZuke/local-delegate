import { byId, h, icon, paint, setText, setVar, table } from "../lib/dom.ts";
import { noStatsText } from "../lib/explain.ts";
import { dec1, int, megabytes, plural } from "../lib/format.ts";
import { T } from "../lib/i18n.ts";
import { shortTool } from "../lib/labels.ts";
import { state } from "../lib/state.ts";
import { memoryLevel, systemRows } from "../lib/systemRows.ts";

/** A row with its bar. A busy GPU is just work: only the memories have a level that warns. */
function meter(label: string, amount: string, pct: number, memory?: "ram" | "vram"): HTMLElement {
  const { tone, word } = memory ? memoryLevel(memory, pct) : { tone: "", word: "" };
  const bar = h("div", { class: "meter-bar", "aria-hidden": "true" });
  setVar(bar, "--level", `${Math.max(0, Math.min(100, pct))}%`);
  return h("div", { class: "meter", "data-tone": tone },
    h("div", { class: "meter-text" }, h("span", {}, label),
      h("span", { class: "num" }, amount ? h("b", {}, amount) : null, amount ? ` · ${int(pct)} %` : h("b", {}, `${int(pct)} %`),
        word ? h("b", { class: "level-word" }, ` · ${word}`) : null)),
    bar);
}

export function paintSystem(): void {
  const system = state.system;
  if (!system) {
    // With the route down, its notice is what there is to read.
    const failed = !!state.errors.system;
    byId("processes").hidden = failed;
    paint(byId("system-body"), [failed], () => [failed ? null : h("p", { class: "empty" }, T("system.reading"))]);
    return;
  }
  const { ram, vram } = system;
  const extra = systemRows(system);
  paint(byId("system-body"), [ram, vram, extra.rows], () => [
    ram ? meter(T("system.ram"), `${dec1(ram.used_gb)} / ${dec1(ram.total_gb)} GiB`, ram.pct, "ram") : null,
    vram?.gpu_util_pct != null ? meter(T("system.gpu_load"), "", vram.gpu_util_pct) : null,
    vram ? meter("VRAM", `${dec1(vram.used_mb / 1024)} / ${dec1(vram.total_mb / 1024)} GiB`, vram.pct, "vram") : null,
    ...extra.rows.map((row) => h("div", { class: "pair" }, h("span", {}, row.label),
      row.value === null ? h("span", { class: "soft" }, "—")
        : row.href
          ? h("a", { href: row.href, target: "_blank", rel: "noopener noreferrer", title: T("system.open_panel") }, row.value, icon("out"))
          : h("span", { class: "machine" }, row.value))),
  ]);
  const processes = system.processes ?? [];
  byId("processes").hidden = !extra.showProcesses;
  paint(byId("processes-body"), processes, () => [processes.length
    ? h("div", { class: "scroll-x" }, h("table", {},
        h("thead", {}, h("tr", {}, h("th", { scope: "col" }, T("system.col.process")),
          ...["PID", "RAM", "VRAM"].map((name) => h("th", { scope: "col", class: "num" }, name)))),
        h("tbody", {}, ...processes.map((p) => h("tr", {},
          h("td", { class: "process" }, h("span", { class: "machine" }, p.name), p.self ? h("span", { class: "chip" }, T("system.daemon_chip")) : null),
          h("td", { class: "num" }, String(p.pid)), h("td", { class: "num" }, megabytes(p.ram_mb || 0)),
          h("td", { class: "num" }, p.vram_mb != null ? megabytes(p.vram_mb) : "—"))))))
    : h("p", { class: "empty" }, T("system.no_processes"))]);
}

/** Figures llama-swap keeps. With a paid API there is nothing to wait for: no block. */
export function paintBackendStats(): void {
  const data = state.backendStats;
  const box = byId("performance");
  box.hidden = data?.backend_kind === "paid";
  if (box.hidden) return;
  const stats = data?.available ? data.stats : null;
  setText(byId("performance-head"), stats?.total_requests != null ? plural(stats.total_requests, "unit.request") : "");
  paint(byId("performance-body"), [data, !!state.errors.backendStats], () => {
    if (!stats) return [h("p", { class: "empty", title: data?.detail }, data ? noStatsText(data) : T(state.errors.backendStats ? "stats.no_data" : "state.loading"))];
    const speed = (label: string, histogram: typeof stats.gen_histogram) => h("div", { class: "pair" }, h("span", {}, label),
      h("span", { class: "num" }, h("b", {}, dec1(histogram?.p50)), " p50", h("span", { class: "soft" }, ` · ${dec1(histogram?.p95)} p95`)));
    return [
      speed(T("stats.gen"), stats.gen_histogram),
      speed(T("stats.prompt"), stats.prompt_histogram),
      h("div", { class: "pair" }, h("span", {}, T("stats.tokens")),
        h("span", { class: "num" }, h("b", {}, `${int(stats.total_input_tokens || 0)} / ${int(stats.total_output_tokens || 0)}`),
          h("span", { class: "soft" }, ` · ${T("stats.cache", { n: int(stats.total_cache_tokens || 0) })}`))),
    ];
  });
}

export function paintTools(): void {
  const tools = state.status?.tools ?? [];
  const busy = new Set((state.inflight?.inflight ?? []).map((call) => call.tool));
  setText(byId("tools-count"), tools.length ? `(${tools.length})` : "");
  paint(byId("tools-body"), [tools, [...busy], !!state.status], () => (tools.length
    ? tools.map((tool) => h("li", { class: "chip machine", "data-busy": busy.has(tool.name), title: `${tool.name}: ${tool.summary ?? ""}` }, shortTool(tool.name)))
    : [h("li", { class: "empty" }, T(state.status ? "tools.no_data" : "state.loading"))]));
}
