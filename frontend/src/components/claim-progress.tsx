/**
 * Where a claim is in its life: Reported → AI draft → Human review → Approved.
 * Done steps get a check; the current one a ring (like the hero artwork's tracker).
 */
import type { ClaimStatus } from "@/lib/api";

const STEPS = ["Reported", "AI draft", "Human review", "Approved"] as const;

/** Index of the step the claim is currently AT (steps before it are done). */
function currentStep(status: ClaimStatus): number {
  switch (status) {
    case "new":
      return 1; // reported; waiting for the AI draft
    case "analyzed":
    case "needs_manual_review":
      return 2; // drafted; waiting for a person
    case "in_review":
      return 2;
    case "approved":
      return 4; // everything done
  }
}

export function ClaimProgress({ status }: { status: ClaimStatus }) {
  const current = currentStep(status);
  return (
    <ol aria-label="Claim progress" className="flex items-center">
      {STEPS.map((label, i) => {
        const done = i < current;
        const active = i === current;
        return (
          <li key={label} className="flex flex-1 items-center last:flex-none">
            <div className="flex flex-col items-center gap-1.5">
              <span
                className={`flex h-8 w-8 items-center justify-center rounded-full border-2 ${
                  done
                    ? "border-brand-600 bg-gradient-to-br from-brand-500 to-brand-700 text-white shadow-md shadow-brand-700/30"
                    : active
                      ? "border-brand-600 bg-white"
                      : "border-slate-200 bg-white/70"
                }`}
              >
                {done ? (
                  <svg viewBox="0 0 16 16" className="h-4 w-4" aria-hidden="true">
                    <path
                      d="m3.5 8.5 3 3 6-6.5"
                      fill="none"
                      stroke="currentColor"
                      strokeWidth="2"
                      strokeLinecap="round"
                      strokeLinejoin="round"
                    />
                  </svg>
                ) : (
                  <span
                    className={`h-2.5 w-2.5 rounded-full ${active ? "bg-brand-600" : "bg-slate-200"}`}
                  />
                )}
              </span>
              <span
                className={`text-[11px] font-medium whitespace-nowrap sm:text-xs ${
                  done || active ? "text-slate-700" : "text-slate-400"
                }`}
              >
                {label}
                <span className="sr-only">
                  {done ? " (done)" : active ? " (current step)" : " (to do)"}
                </span>
              </span>
            </div>
            {i < STEPS.length - 1 && (
              <span
                aria-hidden="true"
                className={`mx-1 mb-5 h-0.5 flex-1 rounded-full sm:mx-2 ${
                  i < current ? "bg-gradient-to-r from-brand-500 to-brand-700" : "bg-slate-200"
                }`}
              />
            )}
          </li>
        );
      })}
    </ol>
  );
}
