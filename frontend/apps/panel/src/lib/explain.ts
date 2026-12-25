// The long explanations of the dialogs, as lines of text. None of them calls the equivalent cost
// money in your pocket, and without calibration there is no quota percentage.
import type { BackendStats } from "../api/backendStats.ts";
import type { Quota, QuotaWindow, Spend, SpendRow, Stats } from "../api/stats.ts";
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

export function costLines(stats: Stats | null): string[] {
  const cost = stats?.cost;
  if (!cost) return [];
  const { figure, bar = {}, fallback = {}, n_origin = {}, n_declared = {}, density = {}, unpriced, outside_base, table } = cost;
  const lines = [
    figure ? T("cost.line.figure", { low: dollars(figure.low_bound), estimate: dollars(figure.estimate) })
      : T("cost.line.no_figure", { reason: cost.reason ?? "" }),
    T("cost.line.not_money"),
  ];
  if (figure) lines.push(T("cost.line.two_numbers"));
  lines.push(T("cost.line.coverage", {
    at_call: plural(bar.at_call || 0, "unit.attributed"), backfilled: int(bar.backfilled || 0),
    pending: int(bar.pending || 0), assumed: int(bar.assumed || 0), excluded: int(bar.excluded || 0),
  }));
  const thread = fallback.thread ?? "";
  lines.push(T("cost.line.assumed_model", {
    n: int(bar.with_assumed_model || 0), valued: int(bar.valued || 0), name: fallback.name ?? "",
    thread: THREADS.includes(thread) ? T(`cost.thread.${thread}`) : thread,
    invalid: fallback.invalid ? T("cost.line.invalid_variable", { variable: fallback.variable ?? "" }) : "",
  }));
  lines.push(T("cost.line.rereads", {
    backfill: int(n_origin.backfill || 0), aggregate: int(n_origin.aggregate || 0), declared: int(n_origin.declared || 0),
    main: int(n_declared.main), subagent: int(n_declared.subagent),
  }));
  const origin = density.origin ?? {};
  const families = Object.entries(density.families ?? {})
    .map(([family, n]) => `${FAMILIES.includes(family) ? T(`cost.family.${family}`) : family} ${int(n)}`).join(", ");
  lines.push(T("cost.line.density", {
    families: families || T("cost.family.none"), measured: int(origin.measured || 0),
    unnumbered: int(origin.unnumbered || 0), conservative: int(origin.conservative || 0),
    family_density: int(density.family_density || 0), assumed_family: int(density.assumed_family || 0),
  }));
  if (unpriced?.n)
    lines.push(T("cost.line.unpriced", { what: plural(unpriced.n, "unit.unpriced"), ids: (unpriced.ids ?? []).join(", ") }));
  lines.push(T("cost.line.outside", {
    images: plural(outside_base?.images || 0, "unit.image"), files: plural(outside_base?.output_to_file || 0, "unit.output_file"),
  }));
  lines.push(T("cost.line.counterfactual"));
  lines.push(T("cost.line.prices", { date: table?.consulted || T("cost.line.no_date") }));
  return lines;
}

export const isCalibrated = (w: QuotaWindow | null | undefined): w is QuotaWindow => w?.status === "calibrated";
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
