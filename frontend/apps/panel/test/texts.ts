// The real catalogue, so a test reads what the panel says.
import { readFileSync } from "node:fs";
import { loadTexts, setLang, type Lang } from "../src/lib/i18n.ts";

const read = (lang: Lang) => JSON.parse(readFileSync(
  new URL(`../../../../src/local_delegate/resources/i18n/${lang}/panel.json`, import.meta.url), "utf-8"));

export const catalogs = { es: read("es"), en: read("en") };
export function useTexts(lang: Lang = "es") {
  loadTexts({
    i18n: catalogs,
    legacy_values: {
      connectionCause: { credencial: "credential" },
      hookReason: { "avisó": "suggested" },
      failureClass: { configuracion: "configuration" },
    },
  });
  setLang(lang);
}
