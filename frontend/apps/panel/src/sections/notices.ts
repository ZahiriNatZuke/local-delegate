// A route that fails says so in ITS section; the others go on, and what was painted stays.
import type { ApiError } from "../api/request.ts";
import { setText } from "../lib/dom.ts";
import { T } from "../lib/i18n.ts";
import { humanLabel } from "../lib/labels.ts";
import { state, type Resource } from "../lib/state.ts";

export function errorText(error: ApiError, path = error.path): string {
  if (error.status === 401) return humanLabel(T("token.missing"));
  return error.status ? T("error.http", { path, status: error.status }) : T("error.unreachable", { path });
}

export function paintNotices(): void {
  document.querySelectorAll<HTMLElement>("[data-notice]").forEach((element) => {
    const names = element.dataset.notice!.split(" ") as Resource[];
    const failed = names.map((name) => state.errors[name]).filter((e): e is ApiError => !!e);
    element.hidden = !failed.length;
    // The same failure on two routes is one sentence with both.
    const alike = Map.groupBy(failed, (error) => error.status);
    setText(element, [...alike.values()].map((errors) => errorText(errors[0]!, errors.map((e) => e.path).join(", "))).join(" · "));
  });
}
