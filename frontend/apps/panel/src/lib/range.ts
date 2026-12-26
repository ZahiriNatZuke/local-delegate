// Ranges are the VISITOR's: "today" starts at their midnight, not at UTC's. What goes to the server
// is always an absolute instant.

export const PRESETS = ["today", "7", "30", "prev-month", "all", "custom"] as const;
export type Preset = (typeof PRESETS)[number];
export interface Range { from: string | null; to: string | null }

export const localMidnight = (day: Date, deltaDays = 0) =>
  new Date(day.getFullYear(), day.getMonth(), day.getDate() + deltaDays);

/** `YYYY-MM-DD` in local time. */
export function localDayKey(day: Date): string {
  const two = (n: number) => String(n).padStart(2, "0");
  return `${day.getFullYear()}-${two(day.getMonth() + 1)}-${two(day.getDate())}`;
}

function parseDay(value: string | null | undefined): [number, number, number] | null {
  const parts = /^(\d{4,6})-(\d{2})-(\d{2})$/.exec(value ?? "");
  return parts ? [Number(parts[1]), Number(parts[2]) - 1, Number(parts[3])] : null;
}

export function computeRange(
  preset: string,
  custom: { from?: string | null; to?: string | null } = {},
  now: Date = new Date(),
): Range {
  const until = now.toISOString();
  switch (preset) {
    case "today": return { from: localMidnight(now).toISOString(), to: until };
    case "7": return { from: localMidnight(now, -6).toISOString(), to: until };
    case "30": return { from: localMidnight(now, -29).toISOString(), to: until };
    case "prev-month": {
      const [year, month] = [now.getFullYear(), now.getMonth()];
      return { from: new Date(year, month - 1, 1).toISOString(), to: new Date(year, month, 1).toISOString() };
    }
    case "all": return { from: "2000-01-01T00:00:00Z", to: until };
    case "custom": {
      const [from, to] = [parseDay(custom.from), parseDay(custom.to)];
      return {
        from: from ? new Date(...from, 0, 0, 0).toISOString() : null,
        // The whole last day counts.
        to: to ? new Date(...to, 23, 59, 59, 999).toISOString() : null,
      };
    }
    default: return { from: null, to: null };
  }
}

/** One query for every request of the range: the three cannot describe different sets. */
export function buildQuery(range: Range, includeTests: boolean, lang?: string, project?: string): string {
  const query = new URLSearchParams();
  if (range.from) query.set("from", range.from);
  if (range.to) query.set("to", range.to);
  if (includeTests) query.set("include_tests", "1");
  if (project) query.set("project", project);
  if (lang) query.set("lang", lang);
  return query.toString();
}

/** Minutes east of UTC, so the server can cut the days in the visitor's clock. */
export const tzOffsetMinutes = (now: Date = new Date()) => -now.getTimezoneOffset();

export function tzOffsetText(minutes: number): string {
  const size = Math.abs(minutes);
  const two = (n: number) => String(n).padStart(2, "0");
  return `UTC${minutes < 0 ? "-" : "+"}${two(Math.floor(size / 60))}:${two(size % 60)}`;
}

const MAX_FILLED_DAYS = 400;
/** Days without delegations between the first and the last, as zeros: the time axis must not skip. */
export function fillDays<Row extends { day: string }>(rows: Row[], empty: (day: string) => Row): Row[] {
  const first = parseDay(rows[0]?.day);
  const last = rows.at(-1)?.day;
  if (!first || !last || rows.length < 2) return rows;
  const known = new Map(rows.map((row) => [row.day, row]));
  const filled: Row[] = [];
  for (let i = 0; i <= MAX_FILLED_DAYS; i++) {
    const key = localDayKey(new Date(first[0], first[1], first[2] + i));
    filled.push(known.get(key) ?? empty(key));
    if (key === last) return filled;
  }
  return rows;
}
