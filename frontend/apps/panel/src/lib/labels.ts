import { legacyValue, T } from "./i18n.ts";

// Machine value (log, API) -> what the panel says, `panel.label.<kind>.<value>`. Names of tools and
// models are shown as they are.
const KNOWN: Record<string, readonly string[]> = {
  hookCategory: ["read", "shell", "lint", "summarize", "extract", "classify", "translate",
    "boilerplate", "no_category"],
  hookReason: ["suggested", "bounded", "code", "small", "foreign_mcp", "backend_missing",
    "model_cooled", "large_prose", "not_prose", "not_a_dump", "no_file", "block_off", "unrecorded",
    "step_aside", "mcp_absent", "backend_down", "protected_path", "dump_hint"],
  client: ["claude-code", "claude-desktop", "claude-ai", "codex", "codex-mcp-client", "opencode", "unknown"],
  effort: ["low", "medium", "high", "xhigh", "max", "no_data"],
  thread: ["main", "subagent"],
  origin: ["local", "remote", "unknown"],
  source: ["path", "inline", "unknown"],
  failureClass: ["endpoint", "request", "capacity_or_load", "read_timeout", "configuration", "model", "unclassified", "cooldown"],
  connectionCause: ["dns", "refused", "no_route", "connect_timeout", "credential", "http_error", "no_response",
    "invalid_response", "invalid_url", "transport", "unknown"],
  modelStatus: ["loaded", "unloaded", "starting", "stopping", "ready"],
};

/** A value without a text of its own: no underscores and a capital, never raw. */
export function humanLabel(value: string | null | undefined): string {
  if (value === null || value === undefined || value === "") return T("label.no_data");
  const words = String(value).replace(/_/g, " ").trim();
  return words.charAt(0).toUpperCase() + words.slice(1);
}

export function labelFor(kind: string, value: string | null | undefined): string {
  const now = legacyValue(kind, value);
  return now && KNOWN[kind]?.includes(now) ? T(`label.${kind}.${now}`) : humanLabel(now);
}

/** `local_summarize` -> `summarize`: the common prefix says nothing in a list of tools. */
export const shortTool = (tool: string | null | undefined) => String(tool ?? "").replace(/^local_/, "");

/** A project's name is the name of its folder; without one, it says so. */
export function projectLabel(project: { project: string; name?: string | null }): string {
  if (project.project === "none") return T("project.none");
  return project.name ? String(project.name) : T("project.unnamed");
}
