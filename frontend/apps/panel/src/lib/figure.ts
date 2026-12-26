import { setText } from "./dom.ts";

/** Writes a figure. When new DATA changes it (not the range, the language or the first load) it is
    underlined for a moment, once. */
export function setFigure(element: HTMLElement, text: string, options: { exact?: string; fresh?: boolean } = {}): void {
  const before = element.textContent;
  setText(element, text);
  element.title = options.exact ?? text;
  if (!options.fresh || before === text) return;
  element.classList.remove("changed");
  void element.offsetWidth; // restarts the animation when two changes come close
  element.classList.add("changed");
}
