// Everything the panel draws goes through here. Text is always text: names of projects, tools,
// models and paths come from a log and are never read as markup.
import { T } from "./i18n.ts";

type Child = Node | string | null | undefined | false;
type Props = Record<string, string | number | boolean | null | undefined>;

export function h<K extends keyof HTMLElementTagNameMap>(tag: K, props: Props = {}, ...children: Child[]): HTMLElementTagNameMap[K] {
  const element = document.createElement(tag);
  for (const [name, value] of Object.entries(props)) {
    if (value === null || value === undefined || value === false || value === "") continue;
    element.setAttribute(name === "class" ? "class" : name, value === true ? "" : String(value));
  }
  for (const child of children) if (child !== null && child !== undefined && child !== false) element.append(child);
  return element;
}

export function byId<E extends HTMLElement = HTMLElement>(id: string): E {
  const element = document.getElementById(id);
  if (!element) throw new Error(`missing element: #${id}`);
  return element as E;
}

const ICONS = {
  check: "m5 12.5 4.5 4.5L19 7.5",
  cross: "M6 6l12 12M18 6 6 18",
  out: "M14 4h6v6M20 4l-9 9M19 14v6H4V5h6",
};
export function icon(name: keyof typeof ICONS, label = ""): SVGSVGElement {
  const space = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(space, "svg");
  const attributes = { viewBox: "0 0 24 24", class: "icon", fill: "none", stroke: "currentColor", "stroke-width": "2.25" };
  for (const [key, value] of Object.entries(attributes)) svg.setAttribute(key, value);
  if (label) { svg.setAttribute("role", "img"); svg.setAttribute("aria-label", label); }
  else svg.setAttribute("aria-hidden", "true");
  const path = document.createElementNS(space, "path");
  path.setAttribute("d", ICONS[name]);
  svg.append(path);
  return svg;
}

export function setText(element: Element, text: string): void {
  if (element.textContent !== text) element.textContent = text;
}
export function setTitle(element: Element, title: string): void {
  if (title) element.setAttribute("title", title);
  else element.removeAttribute("title");
}
/** A CSS custom property set by script: the page's content policy allows no `style=` in the markup. */
export const setVar = (element: HTMLElement, name: string, value: string | number) =>
  element.style.setProperty(name, String(value));

export const MAX_SHEETS = 24;
/** One sheet per piece of a document: full, done; half full and beating, in work; empty, still to go. */
export const sheets = (): HTMLElement =>
  h("span", { class: "sheets", "aria-hidden": "true" }, h("i", { class: "units on-field" }), h("i", { class: "units on-field active" }),
    h("i", { class: "units on-field empty" }));
export function fillSheets(element: HTMLElement, pieces: { done: number; active?: number; total: number } | null | undefined): void {
  const [full, active, empty] = [...element.children] as HTMLElement[];
  element.hidden = !pieces || pieces.total > MAX_SHEETS;
  if (element.hidden || !pieces) return;
  const working = pieces.active ?? 0;
  const left = pieces.total - pieces.done - working;
  full!.hidden = !pieces.done;
  active!.hidden = !working;
  empty!.hidden = left <= 0;
  setVar(full!, "--n", pieces.done);
  setVar(active!, "--n", working);
  setVar(empty!, "--n", left);
}

const painted = new WeakMap<Element, string>();
/** Rebuilds `element` only when what it says changed, so a poll does not steal focus or scroll. */
export function paint(element: Element, said: unknown, build: () => Child[]): boolean {
  const mark = JSON.stringify([document.documentElement.lang, said]);
  if (painted.get(element) === mark) return false;
  painted.set(element, mark);
  element.replaceChildren(...build().filter((child): child is Node | string => !!child));
  return true;
}

/** Keeps one element per item: what stays is updated in place, only what is new comes in. */
export function reconcile<Item>(
  parent: Element, items: Item[], keyOf: (item: Item) => string,
  create: (item: Item) => HTMLElement, update: (element: HTMLElement, item: Item) => void,
): void {
  const known = new Map([...parent.children].map((child) => [(child as HTMLElement).dataset.key ?? "", child as HTMLElement]));
  const kept: HTMLElement[] = [];
  for (const item of items) {
    const key = keyOf(item);
    const element = known.get(key) ?? create(item);
    known.delete(key);
    element.dataset.key = key;
    update(element, item);
    kept.push(element);
  }
  for (const gone of known.values()) gone.remove();
  kept.forEach((element, i) => { if (parent.children[i] !== element) parent.insertBefore(element, parent.children[i] ?? null); });
}

const RICH_TAGS = new Set(["P", "B", "I", "CODE", "SPAN", "DIV", "BR"]);
/** Catalogue texts with a little markup. Only plain tags and their class survive. */
export function rich(html: string): DocumentFragment {
  const source = new DOMParser().parseFromString(html, "text/html").body;
  const copy = (from: Node, to: Node) => {
    for (const node of from.childNodes) {
      if (node.nodeType === Node.TEXT_NODE) to.appendChild(document.createTextNode(node.textContent ?? ""));
      else if (node instanceof Element) {
        const target = RICH_TAGS.has(node.tagName) ? document.createElement(node.tagName) : to;
        if (target !== to) {
          const name = node.getAttribute("class");
          if (name) (target as Element).setAttribute("class", name);
          to.appendChild(target);
        }
        copy(node, target);
      }
    }
  };
  const result = document.createDocumentFragment();
  copy(source, result);
  return result;
}

/** Lines of text as paragraphs; what goes between backticks is a command or an id. */
export function paragraphs(lines: string[], options: { lead?: boolean; code?: boolean } = {}): HTMLElement[] {
  return lines.map((line, i) => {
    const parts = options.code ? line.split("`") : [line];
    return h("p", { class: options.lead && i === 0 ? "lead" : "" },
      ...parts.map((part, n) => (n % 2 ? h("code", {}, part) : part)));
  });
}

/** `short`: another key for the head where the screen is narrow. `id`: what the styles call the column. */
export interface Column { key: string; num?: boolean; short?: string; id?: string }
export type Cell = string | { text: string; title?: string; class?: string } | Node;

/** A table of figures. The first column names the row. */
export function table(columns: Column[], rows: Cell[][], options: { rowClass?: (index: number) => string; class?: string } = {}): HTMLElement {
  // With a class, the narrow layout turns each row into blocks: the roles keep it a table for screen
  // readers and `data-label` carries the head of the figures that go below the first line.
  const stacked = !!options.class;
  const role = (name: string) => (stacked ? name : "");
  const cell = (value: Cell, i: number) => {
    const column = columns[i]!;
    const props = { role: role("cell"), "data-col": column.id, "data-label": stacked ? T(column.key) : "" };
    const align = column.num ? "num" : "";
    if (typeof value === "string" || value instanceof Node) return h("td", { ...props, class: align }, value);
    return h("td", { ...props, class: `${align} ${value.class ?? ""}`.trim(), title: value.title }, value.text);
  };
  const head = (c: Column) => (c.short
    ? [h("span", { class: "wide" }, T(c.key)), h("span", { class: "narrow" }, T(c.short))] : [T(c.key)]);
  return h("div", { class: "scroll-x" }, h("table", { class: options.class, role: role("table") },
    h("thead", { role: role("rowgroup") }, h("tr", { role: role("row") }, ...columns.map((c) =>
      h("th", { scope: "col", role: role("columnheader"), "data-col": c.id, class: c.num ? "num" : "" }, ...head(c))))),
    h("tbody", { role: role("rowgroup") }, ...rows.map((row, i) =>
      h("tr", { role: role("row"), class: options.rowClass?.(i) }, ...row.map(cell))))));
}

/** Fills the fixed texts of the page: `data-t` (text), `data-t-rich`, `data-t-title`, `data-t-aria`. */
export function applyTexts(root: ParentNode = document): void {
  root.querySelectorAll<HTMLElement>("[data-t]").forEach((el) => setText(el, T(el.dataset.t!)));
  root.querySelectorAll<HTMLElement>("[data-t-rich]").forEach((el) => el.replaceChildren(rich(T(el.dataset.tRich!))));
  root.querySelectorAll<HTMLElement>("[data-t-title]").forEach((el) => el.setAttribute("title", T(el.dataset.tTitle!)));
  root.querySelectorAll<HTMLElement>("[data-t-aria]").forEach((el) => el.setAttribute("aria-label", T(el.dataset.tAria!)));
}
