import assert from "node:assert/strict";
import { beforeEach, test } from "node:test";
import { fmtAgo, fmtCompact, fmtNum, fmtSec, fmtSecExact, int, plural, dec1, usd } from "../src/lib/format.ts";
import { LANGS, pickLang, setLang, T } from "../src/lib/i18n.ts";
import { pickTheme } from "../src/lib/theme.ts";
import { catalogs, useTexts } from "./texts.ts";

beforeEach(() => useTexts());

test("thousands are grouped from four digits, with each language's marks", () => {
  assert.deepEqual([int(8003), dec1(1718.25), int(-1234567), fmtNum(-0.2), int(null)], ["8.003", "1.718,3", "-1.234.567", "0", "–"]);
  setLang("en");
  assert.deepEqual([int(8003), dec1(1234.5)], ["8,003", "1,234.5"]);
});

test("durations round in the unit they show, and that picks the tier", () => {
  const cases: [number, string, string][] = [
    [30, "< 0,1 s", "< 0.1 s"], [120, "0,1 s", "0.1 s"], [45_300, "45,3 s", "45.3 s"], [59_940, "59,9 s", "59.9 s"],
    [59_960, "1 min", "1 min"], [60_000, "1 min", "1 min"], [116_948, "1 min 57 s", "1 min 57 s"],
    [947_200, "15 min 47 s", "15 min 47 s"], [120_000, "2 min", "2 min"], [3_599_400, "59 min 59 s", "59 min 59 s"],
    [3_599_600, "1 h", "1 h"], [3_600_000, "1 h", "1 h"], [3_900_000, "1 h 5 min", "1 h 5 min"], [9_000_000, "2 h 30 min", "2 h 30 min"],
  ];
  for (const [i, lang] of LANGS.entries()) {
    setLang(lang);
    assert.deepEqual(cases.map(([ms]) => fmtSec(ms)), cases.map((c) => c[i + 1]));
  }
  setLang("es");
  assert.deepEqual([fmtSec(null), fmtSecExact(116_948)], ["–", "116,9 s"]);
});

test("ago changes unit at the exact boundaries", () => {
  assert.deepEqual([0, 59, 60, 119, 3599, 3600, 7199, 86_399, 86_400, 172_800].map(fmtAgo),
    ["0s", "59s", "1 min", "1 min", "59 min", "1 h", "1 h", "23 h", "1 d", "2 d"]);
});

test("the short figure speaks the panel's language", () => {
  const values = [999_999, 1_234_567, 1_234_567_890, null];
  assert.deepEqual(values.map(fmtCompact), ["999.999", "1,2 M", "1,2 mil M", "–"]);
  setLang("en");
  assert.deepEqual(values.map(fmtCompact), ["999,999", "1.2M", "1.2B", "–"]);
});

test("small spend keeps its cents", () => assert.deepEqual([usd(0.0123), usd(12.5), usd(0)], ["$0,0123", "$12,50", "$0,00"]));

test("plurals agree in both languages", () => {
  assert.deepEqual([plural(1, "unit.estimated"), plural(4, "unit.estimated"), plural(1234, "unit.event")], ["1 estimado", "4 estimados", "1.234 eventos"]);
  setLang("en");
  assert.deepEqual([plural(1, "unit.event"), plural(1234, "unit.event")], ["1 event", "1,234 events"]);
});

test("the language is the saved one, then the browser's", () => {
  assert.deepEqual([pickLang("en", "es-UY"), pickLang(null, "es-UY"), pickLang("fr", "ES"), pickLang(null, "est"), pickLang(null, undefined)],
    ["en", "es", "es", "en", "en"]);
});

test("a text falls back to Spanish and then to its key, and fills its blanks", () => {
  assert.equal(T("backend.ago", { ago: "8s" }), "hace 8s");
  assert.equal(T("backend.ago"), "hace {ago}");
  assert.equal(T("does.not.exist"), "panel.does.not.exist");
  setLang("en");
  const kept = catalogs.en["panel.backend.title"];
  delete catalogs.en["panel.backend.title"];
  assert.equal(T("backend.title"), catalogs.es["panel.backend.title"]);
  catalogs.en["panel.backend.title"] = kept;
});

test("both catalogues have the same keys", () =>
  assert.deepEqual(Object.keys(catalogs.es).sort(), Object.keys(catalogs.en).sort()));

test("the theme follows the system until there is a saved choice", () => {
  assert.deepEqual([pickTheme(null, true), pickTheme(null, false), pickTheme("light", true), pickTheme("x", true)], ["dark", "light", "light", "dark"]);
});
