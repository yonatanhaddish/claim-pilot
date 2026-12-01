"use client";

/**
 * The claim text as the customer wrote it, with each extracted field's
 * evidence quote highlighted. Clicking a highlight selects that field on the
 * right; selecting a field scrolls its quote into view here.
 */
import { useEffect, useRef } from "react";

import type { FieldName } from "@/lib/api";
import { segmentText, type Span } from "@/lib/evidence";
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

  useEffect(() => {
    if (!activeField) return;
    container.current
      ?.querySelector(`[data-fields~="${activeField}"]`)
      ?.scrollIntoView({ block: "nearest", behavior: "smooth" });
  }, [activeField]);

  return (
    <div
      ref={container}
      className="max-h-[32rem] overflow-y-auto rounded-2xl bg-white/70 p-4 text-sm leading-7 whitespace-pre-wrap ring-1 ring-slate-100"
    >
      {segments.map((seg) => {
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
            className={`cursor-pointer rounded-sm px-0.5 ${
              active ? "bg-brand-100 ring-2 ring-brand-500" : "bg-sky-100 hover:bg-sky-200"
            }`}
          >
            {seg.text}
          </mark>
        );
      })}
    </div>
  );
}
