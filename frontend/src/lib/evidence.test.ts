import { chatTurns, findQuote, segmentText } from "./evidence";

const TEXT =
  "Yesterday around 5:30 pm I was stopped at a red light on King St W when a " +
  "pickup truck hit me from behind.\nThe rear bumper is cracked and the trunk won’t close.";

describe("findQuote", () => {
  it("finds an exact quote", () => {
    const span = findQuote(TEXT, "hit me from behind");
    expect(span).not.toBeNull();
    expect(TEXT.slice(span!.start, span!.end)).toBe("hit me from behind");
  });

  it("forgives case, whitespace and curly quotes, like the backend check", () => {
    const span = findQuote(TEXT, "  the REAR bumper   is cracked and the trunk won't close ");
    expect(TEXT.slice(span!.start, span!.end)).toBe(
      "The rear bumper is cracked and the trunk won’t close",
    );
    // a line break in the text matches a space in the quote
    expect(findQuote(TEXT, "from behind. The rear")).not.toBeNull();
  });

  it("returns null when the quote isn't in the text (no fuzzy guessing)", () => {
    expect(findQuote(TEXT, "hit me from the side")).toBeNull();
    expect(findQuote(TEXT, null)).toBeNull();
    expect(findQuote(TEXT, "   ")).toBeNull();
  });

  it("treats regex characters in the quote literally", () => {
    expect(findQuote("Cost: $1,200 (approx.)", "$1,200 (approx.)")).toEqual({ start: 6, end: 22 });
    expect(findQuote("Cost: 1x200", "1.200")).toBeNull();
  });
});

describe("segmentText", () => {
  it("covers the whole text and marks which fields each piece belongs to", () => {
    const text = "abcdefghij";
    const segments = segmentText(text, { a: { start: 2, end: 6 }, b: { start: 4, end: 8 } });
    expect(segments.map((s) => s.text).join("")).toBe(text);
    expect(segments).toEqual([
      { text: "ab", start: 0, fields: [] },
      { text: "cd", start: 2, fields: ["a"] },
      { text: "ef", start: 4, fields: ["a", "b"] },
      { text: "gh", start: 6, fields: ["b"] },
      { text: "ij", start: 8, fields: [] },
    ]);
  });

  it("returns one plain segment when nothing is highlighted", () => {
    expect(segmentText("hello", {})).toEqual([{ text: "hello", start: 0, fields: [] }]);
  });
});

describe("chatTurns", () => {
  const transcript = "Agent: Hello.\nCaller: My car was hit\nyesterday.\nAgent: Thanks.";

  it("splits a phone transcript into speaker turns, dropping the prefixes", () => {
    const turns = chatTurns(segmentText(transcript, {}));
    expect(turns?.map((t) => t.speaker)).toEqual(["agent", "caller", "agent"]);
    expect(turns?.map((t) => t.pieces.map((p) => p.text).join(""))).toEqual([
      "Hello.",
      "My car was hit\nyesterday.",
      "Thanks.",
    ]);
  });

  it("keeps highlights, with offsets pointing into the full text", () => {
    const start = transcript.indexOf("hit");
    const spans = { damage: { start, end: start + "hit\nyesterday".length } };
    const caller = chatTurns(segmentText(transcript, spans))![1];
    const marked = caller.pieces.filter((p) => p.fields.includes("damage"));
    expect(marked.map((p) => p.text)).toEqual(["hit", "yesterday"]);
    for (const p of marked) expect(transcript.slice(p.start, p.start + p.text.length)).toBe(p.text);
  });

  it("returns null for written claims", () => {
    expect(chatTurns(segmentText("Someone stole my car.\nPlease call me.", {}))).toBeNull();
    expect(chatTurns(segmentText("Agent: only one line", {}))).toBeNull();
  });
});
