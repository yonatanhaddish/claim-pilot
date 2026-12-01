/** Small coloured labels used across pages. Colour is never the only signal: each has text. */
import type { ClaimStatus } from "@/lib/api";
import { ACTION_LABELS, LOW_CONFIDENCE, STATUS_LABELS } from "@/lib/format";

const STATUS_STYLES: Record<ClaimStatus, string> = {
  new: "bg-slate-100 text-slate-700 ring-white",
  analyzed: "bg-gradient-to-r from-sky-100 to-blue-100 text-blue-800 ring-white",
  needs_manual_review: "bg-amber-100/80 text-amber-900 ring-white",
  in_review: "bg-violet-100/80 text-violet-800 ring-white",
  approved: "bg-gradient-to-r from-emerald-100 to-teal-100 text-emerald-800 ring-white",
};

const base =
  "inline-flex items-center rounded-full px-2.5 py-1 text-xs font-semibold ring-1 shadow-xs";

export function StatusBadge({ status }: { status: ClaimStatus }) {
  return <span className={`${base} ${STATUS_STYLES[status]}`}>{STATUS_LABELS[status]}</span>;
}

const ACTION_STYLES: Record<string, string> = {
  priority_handling: "bg-rose-100/80 text-rose-800 ring-white",
  senior_review: "bg-violet-100/80 text-violet-800 ring-white",
  verify: "bg-amber-100/80 text-amber-900 ring-white",
};

export function ActionBadge({ action }: { action: string | null }) {
  const key = action ?? "verify";
  return (
    <span className={`${base} ${ACTION_STYLES[key] ?? ACTION_STYLES.verify}`}>
      {ACTION_LABELS[key] ?? key}
    </span>
  );
}

export function ConfidenceBadge({ confidence }: { confidence: number }) {
  const pct = `${Math.round(confidence * 100)}%`;
  if (confidence < LOW_CONFIDENCE) {
    return (
      <span
        className={`${base} bg-amber-100/80 text-amber-900 ring-white`}
        title="Low confidence: check this against the original text"
      >
        Low confidence {pct}
      </span>
    );
  }
  return <span className={`${base} bg-brand-50 text-brand-800 ring-white`}>{pct}</span>;
}
