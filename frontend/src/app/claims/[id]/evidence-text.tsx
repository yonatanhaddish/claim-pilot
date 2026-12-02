"use client";

/**
 * The claim text as the customer gave it, with each extracted field's evidence
 * quote highlighted. Clicking a highlight selects that field on the right;
 * selecting a field scrolls its quote into view here.
 *
 * Phone transcripts ("Agent: …" / "Caller: …" lines) are shown as a chat:
 * the AI agent on the left, the caller on the right.
 */
import { useEffect, useRef } from "react";

import type { FieldName } from "@/lib/api";
import { chatTurns, segmentText, type Segment, type Span } from "@/lib/evidence";
import { FIELD_LABELS } from "@/lib/format";

export function EvidenceText({
  text,
  spans,
  activeField,
  onSelect,
}: {
  text: string;
  spans: Partial<Record<FieldName, Span>>;
  activeField: FieldName | null;
  onSelect: (field: FieldName) => void;
}) {
  const container = useRef<HTMLDivElement>(null);
  const segments = segmentText(text, spans as Record<string, Span>);
  const turns = chatTurns(segments);

  useEffect(() => {
    if (!activeField) return;
    container.current
      ?.querySelector(`[data-fields~="${activeField}"]`)
      ?.scrollIntoView({ block: "nearest", behavior: "smooth" });
  }, [activeField]);

  function piece(seg: Segment) {
    if (seg.fields.length === 0) return <span key={seg.start}>{seg.text}</span>;
    const fields = seg.fields as FieldName[];
    const active = activeField !== null && fields.includes(activeField);
    const labels = fields.map((f) => FIELD_LABELS[f]).join(", ");
    return (
      <mark
        key={seg.start}
        data-fields={fields.join(" ")}
        title={`Evidence for: ${labels}`}
        onClick={() => onSelect(fields[0])}
        className={`cursor-pointer px-0.5 text-inherit ${
          active
            ? "bg-amber-200 ring-2 ring-amber-500"
            : "bg-amber-100 underline decoration-amber-400 decoration-2 underline-offset-4 hover:bg-amber-200"
        }`}
      >
        {seg.text}
      </mark>
    );
  }

  if (turns) {
    return (
      <div
        ref={container}
        className="max-h-[40rem] space-y-3 overflow-y-auto border border-slate-200 bg-slate-50 p-3 text-sm leading-6 sm:p-4"
      >
        {turns.map((turn, i) => {
          const agent = turn.speaker === "agent";
          return (
            <div
              key={i}
              className={`flex flex-col ${agent ? "items-start pr-8 sm:pr-12" : "items-end pl-8 sm:pl-12"}`}
            >
              <span className="mb-1 text-[11px] font-semibold tracking-wide text-slate-500 uppercase">
                {agent ? "AI agent" : "Caller"}
              </span>
              <p
                className={`border px-3 py-2 whitespace-pre-wrap ${
                  agent
                    ? "border-slate-200 bg-white text-slate-800"
                    : "border-brand-200 bg-brand-50 text-slate-900"
                }`}
              >
                {turn.pieces.map(piece)}
              </p>
            </div>
          );
        })}
      </div>
    );
  }

  return (
    <div
      ref={container}
      className="max-h-[32rem] overflow-y-auto border border-slate-200 bg-slate-50 p-4 text-sm leading-7 whitespace-pre-wrap"
    >
      {segments.map(piece)}
    </div>
  );
}
