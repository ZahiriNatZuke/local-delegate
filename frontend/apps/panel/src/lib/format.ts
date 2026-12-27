import { lang, T } from "./i18n.ts";

const NONE = "–";
type Num = number | null | undefined;
const missing = (n: Num): n is null | undefined => n === null || n === undefined || !Number.isFinite(n);

/** `8.003` and `1,5` in Spanish, `8,003` and `1.5` in English. Not `Intl`: Spanish leaves four-digit
    numbers ungrouped there, and the option that fixes it fails silently in older browsers. */
export function fmtNum(n: Num, decimals = 0): string {
  if (missing(n)) return NONE;
  const english = lang() === "en";
  const scale = 10 ** decimals;
  const rounded = Math.round(Math.abs(n) * scale);
  const whole = Math.floor(rounded / scale);
  let text = String(whole).replace(/\B(?=(\d{3})+(?!\d))/g, english ? "," : ".");
  if (decimals > 0) text += (english ? "." : ",") + String(rounded - whole * scale).padStart(decimals, "0");
  return (n < 0 && rounded > 0 ? "-" : "") + text;
}

export const int = (n: Num) => fmtNum(n, 0);
export const dec1 = (n: Num) => fmtNum(n, 1);

/** Seconds with one decimal; under 50 ms it says `< 0,1 s`, never a zero. */
export function fmtSecExact(ms: Num): string {
  if (missing(ms)) return NONE;
  return ms < 50 ? `< ${fmtNum(0.1, 1)} s` : `${dec1(ms / 1000)} s`;
}

/** Seconds under a minute, then `15 min 47 s`, then `1 h 5 min`. Each tier rounds in its own unit and
    that rounding picks the tier, so 59.96 s is `1 min` and never `60,0 s`. */
export function fmtSec(ms: Num): string {
  if (missing(ms)) return NONE;
  if (Math.round(ms / 100) < 600) return fmtSecExact(ms);
  const seconds = Math.round(ms / 1000);
  if (seconds < 3600) {
    const rest = seconds % 60;
    return `${Math.floor(seconds / 60)} min${rest ? ` ${rest} s` : ""}`;
  }
  const minutes = Math.round(ms / 60_000);
  const rest = minutes % 60;
  return `${Math.floor(minutes / 60)} h${rest ? ` ${rest} min` : ""}`;
}

/** The time of something still running: whole seconds, because it is a clock and not a measurement. */
export const fmtRunning = (seconds: number): string =>
  seconds < 60 ? `${int(Math.floor(seconds))} s` : fmtSec(Math.floor(seconds) * 1000);

/** Short form of a big figure: `1,2 M` and `1,2 mil M` in Spanish, `1.2M` and `1.2B` in English. */
export function fmtCompact(n: Num): string {
  if (missing(n)) return NONE;
  const english = lang() === "en";
  const size = Math.abs(n);
  if (size < 1e6) return int(n);
  if (size < 1e9) return dec1(n / 1e6) + (english ? "M" : " M");
  return dec1(n / 1e9) + (english ? "B" : " mil M");
}

/** `1 evento`, `1.234 eventos`: the figure and the word that agrees with it. */
export const plural = (n: number, key: string) => `${int(n)} ${T(`${key}${n === 1 ? ".one" : ".other"}`)}`;

export function fmtAgo(seconds: number): string {
  if (seconds < 60) return `${seconds}s`;
  if (seconds < 3600) return `${Math.floor(seconds / 60)} min`;
  if (seconds < 86_400) return `${Math.floor(seconds / 3600)} h`;
  return `${Math.floor(seconds / 86_400)} d`;
}

export const dollars = (n: Num) => `$${fmtNum(n, 2)}`;
/** Real spend: four decimals under a dollar, where two would say $0.00. */
export const usd = (n: Num) => `$${fmtNum(n, n && Math.abs(n) < 1 ? 4 : 2)}`;
export const percent = (n: Num) => `${dec1(n)} %`;
export const share = (part: number, total: number) => percent(total ? (part / total) * 100 : 0);
export const megabytes = (mb: number) => (mb >= 1024 ? `${dec1(mb / 1024)} GiB` : `${int(Math.round(mb))} MiB`);

/** `16,4 MiB`; under a KiB, the bytes. */
export function fmtBytes(n: Num): string {
  if (missing(n)) return NONE;
  const units = ["B", "KiB", "MiB", "GiB"];
  let [size, i] = [n, 0];
  while (size >= 1024 && i < units.length - 1) { size /= 1024; i++; }
  return `${i ? dec1(size) : int(size)} ${units[i]}`;
}

let clock: { lang: string; format: Intl.DateTimeFormat } | null = null;
/** Day and time in the visitor's clock; the log keeps UTC. */
export function fmtLocalTs(ts: string | null | undefined): string {
  const date = new Date(ts ?? "");
  if (Number.isNaN(date.getTime())) return ts ?? "";
  if (clock?.lang !== lang()) {
    const format = new Intl.DateTimeFormat(lang(), {
      day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit", hour12: false,
    });
    clock = { lang: lang(), format };
  }
  return clock.format.format(date).replace(",", "");
}
