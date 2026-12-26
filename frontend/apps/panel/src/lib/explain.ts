// The long explanations of the dialogs, as lines of text. None of them calls the equivalent cost
// money in your pocket, and without calibration there is no quota percentage.
import type { BackendStats } from "../api/backendStats.ts";
import type { CostRow, Quota, QuotaWindow, Spend, SpendRow, Stats } from "../api/stats.ts";
import { dec1, dollars, fmtLocalTs, int, plural } from "./format.ts";
import { T } from "./i18n.ts";

export const QUOTA_WINDOWS = ["five_hour", "seven_day"] as const;

export function testsLines(stats: Stats | null): string[] {
  if (!stats) return [];
  const excluded = stats.excluded_tests || 0;
  const included = stats.tests_in_range || 0;
  return [
    excluded ? T("tests.line.excluded", { n: plural(excluded, "unit.test_row") })
      : included ? T("tests.line.included", { n: plural(included, "unit.test_row") })
      : T("tests.line.none"),
    ...(stats.open_test_windows ?? []).map((w) => T("tests.line.window", { id: w.id, start: fmtLocalTs(w.start) })),
    T("tests.line.rule"),
    T("tests.line.cost"),
    T("tests.line.mark"),
  ];
}

const FAMILIES = ["new", "previous"];
const THREADS = ["main", "subagent"];

export interface Fact { label: string; text: string }
export interface CostFacts { lead: string; caution: string; facts: Fact[] }

/** The equivalent cost explained: the figure, what it is not, and each assumption with its name. */
export function costFacts(stats: Stats | null): CostFacts | null {
  const cost = stats?.cost;
  if (!cost) return null;
  const { figure, bar = {}, fallback = {}, n_origin = {}, n_declared = {}, density = {}, unpriced, outside_base, table } = cost;
  const facts: Fact[] = [];
  const fact = (name: string, line: string, vars?: Record<string, string>) =>
    facts.push({ label: T(`cost.fact.${name}`), text: T(`cost.line.${line}`, vars) });
  if (figure) fact("numbers", "two_numbers");
  fact("coverage", "coverage", {
    at_call: plural(bar.at_call || 0, "unit.attributed"), backfilled: int(bar.backfilled || 0),
    pending: int(bar.pending || 0), assumed: int(bar.assumed || 0), excluded: int(bar.excluded || 0),
  });
  const thread = fallback.thread ?? "";
  fact("assumed_model", "assumed_model", {
    n: int(bar.with_assumed_model || 0), valued: int(bar.valued || 0), name: fallback.name ?? "",
    thread: THREADS.includes(thread) ? T(`cost.thread.${thread}`) : thread,
    invalid: fallback.invalid ? T("cost.line.invalid_variable", { variable: fallback.variable ?? "" }) : "",
  });
  fact("rereads", "rereads", {
    backfill: int(n_origin.backfill || 0), aggregate: int(n_origin.aggregate || 0), declared: int(n_origin.declared || 0),
    main: int(n_declared.main), subagent: int(n_declared.subagent),
  });
  const origin = density.origin ?? {};
  const families = Object.entries(density.families ?? {})
    .map(([family, n]) => `${FAMILIES.includes(family) ? T(`cost.family.${family}`) : family} ${int(n)}`).join(", ");
  fact("density", "density", {
    families: families || T("cost.family.none"), measured: int(origin.measured || 0),
    unnumbered: int(origin.unnumbered || 0), conservative: int(origin.conservative || 0),
    family_density: int(density.family_density || 0), assumed_family: int(density.assumed_family || 0),
  });
  if (unpriced?.n)
    fact("unpriced", "unpriced", { what: plural(unpriced.n, "unit.unpriced"), ids: (unpriced.ids ?? []).join(", ") });
  fact("outside", "outside", {
    images: plural(outside_base?.images || 0, "unit.image"), files: plural(outside_base?.output_to_file || 0, "unit.output_file"),
  });
  fact("compared", "counterfactual");
  fact("prices", "prices", { date: table?.consulted || T("cost.line.no_date") });
  return {
    lead: figure ? T("cost.line.figure", { low: dollars(figure.low_bound), estimate: dollars(figure.estimate) })
      : T("cost.line.no_figure", { reason: cost.reason ?? "" }),
    caution: T("cost.line.not_money"),
    facts,
  };
}

const TOP_COST = 5;
/** The dearest rows and, together, the others: `rest` adds up what the table leaves out. */
export function foldCost(rows: CostRow[]): { top: CostRow[]; rest: { n: number; cases: number; T: number; low_bound: number; estimate: number } | null } {
  // Without a positive T there was no saving, and its figure is not one to add.
  const value = (row: CostRow) => (row.T > 0 ? row.estimate : 0);
  const sorted = [...rows].sort((a, b) => value(b) - value(a));
  // One row alone would take the same place as "Others (1)".
  if (sorted.length <= TOP_COST + 1) return { top: sorted, rest: null };
  const others = sorted.slice(TOP_COST);
  const sum = (of: (row: CostRow) => number) => others.reduce((total, row) => total + of(row), 0);
  return {
    top: sorted.slice(0, TOP_COST),
    rest: { n: others.length, cases: sum((r) => r.cases), T: sum((r) => r.T), low_bound: sum((r) => (r.T > 0 ? r.low_bound : 0)), estimate: sum(value) },
  };
}

export const isCalibrated = (w: QuotaWindow | null | undefined): boolean => w?.status === "calibrated";
/** Without a calibrated window there is no quota block; its explanation stays in the dialog. */
export const calibratedWindows = (quota: Quota | null | undefined) =>
  quota ? QUOTA_WINDOWS.filter((kind) => isCalibrated(quota[kind])).length : 0;

const DISCARDS = ["corrupt_line", "out_of_range", "small_delta", "no_local_use", "contaminated", "overlapping", "expired", "reset"];

export function quotaLines(stats: Stats | null): string[] {
  const quota = stats?.quota;
  if (!quota) return [];
  const lines: string[] = [];
  for (const kind of QUOTA_WINDOWS) {
    const w = quota[kind];
    if (!w) continue;
    const name = T(`quota.window.${kind}`);
    const dispersion = w.dispersion != null ? T("quota.dispersion", { x: dec1(w.dispersion * 100) }) : "";
    if (isCalibrated(w)) {
      lines.push(w.a_pct != null
        ? T("quota.line.calibrated", {
            name, a: dec1(w.a_pct), b: dec1(w.b_pct), scope: T(`quota.scope.${kind}`),
            points: plural(w.points || 0, "unit.point"), dispersion,
          })
        : T("quota.line.no_figure", { name, reason: w.pct_reason ?? "" }));
      if (w.warning) lines.push(`${name}: ${w.warning}.`);
      continue;
    }
    const how = quota.has_aggregates ? "" : T("quota.line.generated_by", { command: quota.command ?? "" });
    lines.push(`${T("quota.line.uncalibrated", { name, reason: w.reason ?? "" })}${how}.`);
    const discards = Object.entries(w.discards ?? {}).filter(([, n]) => n)
      .map(([why, n]) => `${DISCARDS.includes(why) ? T(`quota.discard.${why}`) : why.replace(/_/g, " ")} ${int(n)}`);
    lines.push(T("quota.line.points", {
      name, points: plural(w.points || 0, "unit.statusline_point"),
      rejections: plural(w.rejection_points || 0, "unit.rejection_point"), dispersion,
      discards: discards.length ? discards.join(", ") : T("quota.discards_none"),
      drift: w.drift ? T("quota.drift") : "", reset: w.reset ? T("quota.reset", { date: w.reset }) : "",
    }));
  }
  return lines;
}

export function imagesLines(stats: Stats | null): string[] {
  const images = stats?.images;
  if (!images) return [];
  return [
    T("images.line", { images: plural(images.n || 0, "unit.image"), bytes: int(images.bytes || 0), chars: int(images.chars_returned || 0) }),
    T("images.no_tokens"),
  ];
}

export function spendSource(row: SpendRow): string {
  if (row.reported && row.estimated) return T("spend.source.mixed");
  if (row.reported) return T("spend.source.reported");
  return T(row.estimated ? "spend.source.table" : "spend.source.none");
}

export function spendLines(spend: Spend | null | undefined): string[] {
  if (!spend) return [];
  const lines = [T("spend.line.what"), T("spend.line.reported", { reported: int(spend.n_reported || 0) })];
  if (spend.n_estimated) lines.push(T("spend.line.estimated", { estimated: int(spend.n_estimated) }));
  if (spend.unpriced?.n)
    lines.push(T("spend.line.unpriced", { unpriced: int(spend.unpriced.n), ids: (spend.unpriced.ids ?? []).join(", ") }));
  lines.push(Object.keys(spend.prices?.models ?? {}).length
    ? T("spend.line.prices", { consulted: spend.prices?.consulted || "–" })
    : T("spend.line.no_prices"));
  return lines;
}

/** Why llama-swap's figures are missing. Its version is only blamed for a 404. */
export function noStatsText(data: BackendStats | null): string {
  if (data?.status_http === 404) return T("stats.no_endpoint");
  return data?.label ? T("stats.no_data_label", { label: data.label }) : T("stats.no_data");
}
