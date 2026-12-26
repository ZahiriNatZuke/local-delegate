// Accounting of ONE event: exact mirror of `_accounting` in Python (`web/metrics.py`). The panel's
// totals come from the server; this is for the detail of a single delegation, and the tests hold
// both copies together. A failure (`ok` exactly false) saves, returns, estimates and generates
// nothing; the net is gross minus returned and can be negative.
import type { UsageEvent } from "../api/events.ts";
import { legacyValue } from "./i18n.ts";

export const CHARS_PER_TOKEN = 4;
/** Floor, like Python's `//`. */
const localTokens = (chars: number) => Math.floor(chars / CHARS_PER_TOKEN);

export type ContentKind = "text" | "returned" | "output" | "image";
const KINDS: readonly string[] = ["text", "returned", "output", "image"];

/** Claude tokens of what was saved or returned, with the density the server resolved for the row.
    An image, or a row without density, is 0. */
export function claudeTokens(amount: number, kind: ContentKind, event: Pick<UsageEvent, "density">): number {
  if (!KINDS.includes(kind)) throw new Error(`claudeTokens: ${kind}`);
  if (kind === "image") return 0;
  const cell = event?.density?.[kind];
  return cell ? Math.floor((amount * 100) / cell[0]) : 0;
}

/** A numeric field that arrives as text counts only if it is a whole number. */
function numeric(value: unknown): number {
  if (typeof value === "number") return Number.isFinite(value) ? value : 0;
  if (typeof value === "string" && /^\s*-?\d+\s*$/.test(value)) return Number(value);
  return 0;
}
const given = (value: unknown) => value !== undefined && value !== null;

export function acct(e: UsageEvent) {
  const failed = e.ok === false;
  const joined = !!e.coalesced;
  const connectionFailed = failed && !!e.connection_failure;
  const charsIn = numeric(e.chars_in);
  const charsOut = numeric(e.chars_out);
  const tokensInRaw = numeric(e.tokens_in);
  const tokensOutRaw = numeric(e.tokens_out);
  const hasIn = given(e.tokens_in);
  const hasOut = given(e.tokens_out);
  // `chunks` counts backend calls and is left out when it is 1. A connection failure reached the
  // backend only as many times as it says; a row answered by the program or joined to another, none.
  const chunks = numeric(e.chunks);
  const calls = e.program_only || joined ? 0 : connectionFailed ? chunks : chunks || 1;
  // For an image `chars_in` is BYTES.
  const unit = e.input_unit || (e.tool === "local_describe_image" ? "bytes" : "chars");
  const isText = unit === "chars";

  const tokensIn = hasIn ? tokensInRaw : failed || !isText ? 0 : localTokens(charsIn);
  const tokensOut = hasOut ? tokensOutRaw : failed ? 0 : localTokens(charsOut);
  const estimated = !failed && (!hasIn || !hasOut);

  const viaPath = e.source === "path";
  const toFile = !!e.output_to_file;
  let charsSavedText = 0;
  let bytesSavedImage = 0;
  let charsSavedOutput = 0;
  let charsReturned = 0;
  if (!failed && !joined) {
    if (viaPath && isText) charsSavedText = charsIn;
    if (viaPath && !isText) bytesSavedImage = charsIn;
    if (toFile) charsSavedOutput = charsOut;
    if (viaPath && !toFile && (isText ? charsIn > 0 : tokensInRaw > 0)) charsReturned = charsOut;
  }
  const saved = claudeTokens(charsSavedText, "text", e)
    + claudeTokens(bytesSavedImage, "image", e)
    + claudeTokens(charsSavedOutput, "output", e);
  const returned = claudeTokens(charsReturned, "returned", e);
  return {
    calls, tokensIn, tokensOut, saved, returned, net: saved - returned, estimated,
    // Affinity also carries `model_requested`, but it is not a fallback.
    fallback: !!e.model_requested && e.routing !== "affinity",
    cause: legacyValue("failureClass", e.error_class || e.fallback_class || null) ?? null,
    charsSavedText, bytesSavedImage, charsSavedOutput, charsReturned, failed, connectionFailed,
    tool: e.tool ?? null, model: e.model ?? null, source: e.source ?? null, unit,
  };
}
