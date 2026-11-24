/**
 * Evidence highlighting: find where each extracted field's quote appears in
 * the original claim text, then cut the text into segments for rendering.
 *
 * Matching forgives the same things the backend's evidence check does
 * (app/extraction.py normalize_for_match): case, runs of whitespace and curly
 * vs straight quotes. Nothing else, so a highlight always marks real text.
 */

export type Span = { start: number; end: number };

/** One piece of the text, and which fields' evidence covers it (if any). */
export type Segment = { text: string; start: number; fields: string[] };

const SINGLE_QUOTES = "['‘’]";
const DOUBLE_QUOTES = '["“”]';

function escapeChar(ch: string): string {
  if ("'‘’".includes(ch)) return SINGLE_QUOTES;
  if ('"“”'.includes(ch)) return DOUBLE_QUOTES;
  return ch.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}

/** A regex that matches `quote` with flexible case, whitespace and quote marks. */
export function quotePattern(quote: string): RegExp | null {
  const words = quote.trim().split(/\s+/).filter(Boolean);
  if (words.length === 0) return null;
  const source = words.map((w) => Array.from(w, escapeChar).join("")).join("\\s+");
  return new RegExp(source, "iu");
}

/** Where `quote` first appears in `text`, or null if it doesn't. */
export function findQuote(text: string, quote: string | null | undefined): Span | null {
  if (!quote) return null;
  const match = quotePattern(quote)?.exec(text);
  return match ? { start: match.index, end: match.index + match[0].length } : null;
}

/**
 * Split `text` at every span boundary. Overlapping spans are fine: a segment
 * lists every field whose evidence covers it.
 */
export function segmentText(text: string, spans: Record<string, Span>): Segment[] {
  const cuts = new Set([0, text.length]);
  for (const { start, end } of Object.values(spans)) {
    cuts.add(start);
    cuts.add(end);
  }
  const points = [...cuts].sort((a, b) => a - b);
  const segments: Segment[] = [];
  for (let i = 0; i < points.length - 1; i++) {
    const start = points[i];
    const end = points[i + 1];
    if (start === end) continue;
    const fields = Object.entries(spans)
      .filter(([, s]) => s.start <= start && end <= s.end)
      .map(([name]) => name);
    segments.push({ text: text.slice(start, end), start, fields });
  }
  return segments;
}
