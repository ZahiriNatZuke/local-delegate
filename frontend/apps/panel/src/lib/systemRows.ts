import type { System } from "../api/system.ts";
import { T } from "./i18n.ts";

export interface SystemRow { label: string; value: string | null; href: string | null }

/** What cannot be measured here, as label and value: with the backend elsewhere, a link to its own
    panel; without memory figures, a dash. The why goes in the section's dialog. */
export function systemRows(data: System | null | undefined): { rows: SystemRow[]; showProcesses: boolean } {
  const platform = data?.platform ?? "";
  const remote = data?.origin === "remote";
  const processes = data?.processes?.length ?? 0;
  const rows: SystemRow[] = [];
  if (remote) {
    const url = String(data?.panel_url ?? "");
    rows.push({
      label: T("system.row.backend"),
      value: String(data?.host ?? "").replace(/:\d+$/, "") || null,
      href: /^https?:\/\//.test(url) ? url : null,
    });
  }
  if (!data?.ram && !data?.vram) rows.push({ label: "RAM / VRAM", value: null, href: null });
  const listable = !platform || platform === "win32" || platform === "linux";
  if (!remote && !listable && !processes) rows.push({ label: T("system.row.processes"), value: null, href: null });
  return { rows, showProcesses: processes > 0 || (!remote && listable) };
}
