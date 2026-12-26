// Choices kept in this browser. With storage blocked they last for the visit.
export type StorageKey = "ld-theme" | "ld-lang" | "ld-tests";
export function readChoice(key: StorageKey): string | null {
  try { return localStorage.getItem(key); } catch { return null; }
}
export function saveChoice(key: StorageKey, value: string): void {
  try { localStorage.setItem(key, value); } catch { /* blocked: it lasts for this visit */ }
}
