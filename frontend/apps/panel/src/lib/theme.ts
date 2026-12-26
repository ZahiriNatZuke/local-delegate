export type Theme = "dark" | "light";
/** The saved choice wins; without one, the system. The same rule runs in `<head>` before painting. */
export function pickTheme(saved: unknown, systemDark: boolean): Theme {
  return saved === "dark" || saved === "light" ? saved : systemDark ? "dark" : "light";
}
