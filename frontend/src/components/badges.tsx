/** Small coloured labels used across pages. Colour is never the only signal: each has text. */
import type { ClaimStatus } from "@/lib/api";
import { ACTION_LABELS, LOW_CONFIDENCE, STATUS_LABELS } from "@/lib/format";

const STATUS_STYLES: Record<ClaimStatus, string> = {
  new: "bg-slate-100 text-slate-700 ring-slate-300",
  analyzed: "bg-blue-50 text-blue-800 ring-blue-200",
  needs_manual_review: "bg-amber-50 text-amber-900 ring-amber-300",
  in_review: "bg-violet-50 text-violet-800 ring-violet-200",
  approved: "bg-emerald-50 text-emerald-800 ring-emerald-200",
};

const base =
  "inline-flex items-center rounded-full px-2 py-0.5 text-xs font-medium ring-1 ring-inset";

export function StatusBadge({ status }: { status: ClaimStatus }) {
  return <span className={`${base} ${STATUS_STYLES[status]}`}>{STATUS_LABELS[status]}</span>;
}

const ACTION_STYLES: Record<string, string> = {
  priority_handling: "bg-red-50 text-red-800 ring-red-200",
  senior_review: "bg-violet-50 text-violet-800 ring-violet-200",
  verify: "bg-amber-50 text-amber-900 ring-amber-300",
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
        className={`${base} bg-amber-50 text-amber-900 ring-amber-300`}
        title="Low confidence: check this against the original text"
      >
        Low confidence {pct}
      </span>
    );
  }
  return <span className={`${base} bg-slate-50 text-slate-600 ring-slate-200`}>{pct}</span>;
}
