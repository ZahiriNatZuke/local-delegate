// Panel texts. The server puts the `panel.*` catalogue of both languages in the page, so changing
// the language needs no reload. The language belongs to the visitor: it is kept in this browser.

export const LANGS = ["es", "en"] as const;
export type Lang = (typeof LANGS)[number];
export type Catalog = Record<string, string>;
export type Vars = Record<string, string | number>;

export interface Boot {
  i18n: Partial<Record<Lang, Catalog>>;
  /** Old machine values (hook reasons, causes) -> new ones, by kind. */
  legacy_values: Record<string, Record<string, string>>;
}

let catalogs: Boot["i18n"] = {};
let legacy: Boot["legacy_values"] = {};
let current: Lang = "es";

export function loadTexts(boot: Partial<Boot>): void {
  catalogs = boot.i18n ?? {};
  legacy = boot.legacy_values ?? {};
}

export const isLang = (value: unknown): value is Lang => LANGS.includes(value as Lang);
export const lang = (): Lang => current;
export function setLang(value: Lang): void { current = value; }

/** The saved choice, or the browser's: Spanish if it starts with `es`, English for any other. */
export function pickLang(saved: unknown, browser: unknown): Lang {
  if (isLang(saved)) return saved;
  return /^es(?![a-z])/i.test(String(browser || "")) ? "es" : "en";
}

/** Text of `key` (without `panel.`): this language, then Spanish, then the key itself. */
export function T(key: string, vars?: Vars): string {
  const full = `panel.${key}`;
  const mine = catalogs[current] ?? {};
  const text = Object.hasOwn(mine, full) ? mine[full] : catalogs.es?.[full];
  if (text === undefined) return full;
  if (!vars) return text;
  return text.replace(/\{(\w+)\}/g, (match, name: string) =>
    Object.hasOwn(vars, name) ? String(vars[name]) : match);
}

export function legacyValue(kind: string, value: string): string;
export function legacyValue(kind: string, value: string | null | undefined): string | null | undefined;
export function legacyValue(kind: string, value: string | null | undefined) {
  const alias = legacy[kind];
  return alias && value != null && Object.hasOwn(alias, value) ? alias[value] : value;
}
