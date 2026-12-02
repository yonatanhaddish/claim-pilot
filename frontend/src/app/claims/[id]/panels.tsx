"use client";

/**
 * The smaller review-screen panels: rule flags, cited policy wording, the
 * insured policy, the approve action and the audit history.
 */
import { useState } from "react";

import { ActionBadge } from "@/components/badges";
import type { AuditEvent, ClaimDetail, FieldName, Me } from "@/lib/api";
import { FIELD_LABELS, flagLabel, formatDateTime, formatValue, humanize } from "@/lib/format";

const card = "card";

/** Deterministic rule results (computed in code, not by the AI). */
export function FlagsPanel({ claim }: { claim: ClaimDetail }) {
  const passed = claim.rule_results.filter((r) => r.outcome !== "flag");
  return (
    <section aria-labelledby="flags-heading" className={card}>
      <h2 id="flags-heading" className="font-semibold text-slate-900">
        Rule checks
      </h2>
      <p className="text-xs text-slate-500">Fixed business rules, run in code. Not AI.</p>
      {claim.flags.length === 0 ? (
        <p className="mt-2 text-sm text-slate-600">No flags raised.</p>
      ) : (
        <ul className="mt-2 space-y-2">
          {claim.flags.map((f) => (
            <li key={f.rule_id} className="flex flex-wrap items-start gap-2 text-sm">
              <ActionBadge action={f.action} />
              <span>{f.message}</span>
            </li>
          ))}
        </ul>
      )}
      {passed.length > 0 && (
        <details className="mt-3 text-sm">
          <summary className="cursor-pointer text-slate-600">
            {passed.length} other check{passed.length === 1 ? "" : "s"} (passed or skipped)
          </summary>
          <ul className="mt-2 space-y-1 text-slate-600">
            {passed.map((r) => (
              <li key={r.rule_id}>
                <span className="font-mono text-xs">{r.outcome}</span> · {r.message}
              </li>
            ))}
          </ul>
        </details>
      )}
    </section>
  );
}

const POLICY_STATUS: Record<string, string> = {
  no_relevant_policy:
    "No policy section matched this claim closely enough. Check the policy manually.",
  needs_manual_review: "The policy search step failed. Check the policy manually.",
};

/** Policy wording the AI pointed to. Every quote was checked in code to be verbatim. */
export function FindingsPanel({ claim }: { claim: ClaimDetail }) {
  const findings = claim.policy_findings;
  return (
    <section aria-labelledby="findings-heading" className={card}>
      <h2 id="findings-heading" className="font-semibold text-slate-900">
        Relevant policy wording
      </h2>
      <p className="text-xs text-slate-500">
        Synthetic policy documents. Quotes are verified word for word; coverage is for you to
        decide.
      </p>
      {claim.policy_status && POLICY_STATUS[claim.policy_status] && (
        <p className="mt-2 border border-amber-200 bg-amber-50 px-3 py-2 text-sm text-amber-900">
          {POLICY_STATUS[claim.policy_status]}
        </p>
      )}
      {findings.length === 0 && claim.policy_status === "ok" && (
        <p className="mt-2 text-sm text-slate-600">No specific wording to point out.</p>
      )}
      <ul className="mt-2 space-y-2">
        {findings.map((f) => (
          <li key={f.citation} id={`finding-${f.citation.replace(/\W+/g, "-")}`}>
            <details className="group border border-slate-200 open:border-brand-200">
              <summary className="flex cursor-pointer flex-wrap items-center gap-2 px-3 py-2.5 text-sm hover:bg-slate-50">
                <span className="bg-brand-50 px-1.5 py-0.5 font-mono text-xs font-semibold text-brand-800">
                  {f.citation}
                </span>
                <span className="font-medium">{f.section_title}</span>
                <span className="ml-auto text-xs text-slate-500" title="Search similarity score">
                  match {f.similarity.toFixed(2)}
                </span>
              </summary>
              <div className="space-y-2 border-t border-slate-100 px-3 py-2 text-sm">
                <blockquote className="border-l-4 border-brand-200 pl-3 italic text-slate-700">
                  “{f.quote}”
                </blockquote>
                <p>
                  <span className="font-medium">Why it matters: </span>
                  {f.relevance}
                </p>
                <p>
                  <span className="font-medium">Check: </span>
                  {f.adjuster_check}
                </p>
              </div>
            </details>
          </li>
        ))}
      </ul>
    </section>
  );
}

export function InsuredPolicyPanel({ claim }: { claim: ClaimDetail }) {
  const p = claim.insured_policy;
  return (
    <section aria-labelledby="policy-heading" className={card}>
      <h2 id="policy-heading" className="font-semibold text-slate-900">
        Insured policy
      </h2>
      {p ? (
        <dl className="mt-2 grid grid-cols-[8rem_1fr] gap-y-1 text-sm">
          <dt className="text-slate-600">Policy</dt>
          <dd className="font-mono">{p.policy_number}</dd>
          <dt className="text-slate-600">In force</dt>
          <dd>
            {p.effective_from} to {p.effective_to}
          </dd>
          <dt className="text-slate-600">Vehicle</dt>
          <dd>
            {[p.vehicle_year, p.vehicle_make, p.vehicle_model].filter(Boolean).join(" ") || "—"}
          </dd>
        </dl>
      ) : (
        <p className="mt-2 text-sm text-slate-600">
          No policy number in the text matched an insured policy.
        </p>
      )}
    </section>
  );
}

/** The human decision. Only enabled for reviewable claims; the backend re-checks every rule. */
export function ApprovePanel({
  claim,
  me,
  onApprove,
}: {
  claim: ClaimDetail;
  me: Me;
  onApprove: (note: string) => Promise<void>;
}) {
  const [note, setNote] = useState("");
  const [confirmed, setConfirmed] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  if (claim.status === "approved") {
    return (
      <section className="card border-emerald-200 border-l-4 border-l-emerald-600 bg-emerald-50">
        <h2 className="font-semibold text-emerald-900">Approved</h2>
        <p className="text-sm text-emerald-900">
          This draft was approved by a person. It is final; see the history below.
        </p>
      </section>
    );
  }
  if (claim.status === "new") {
    return (
      <section className={card}>
        <h2 className="font-semibold text-slate-900">Decision</h2>
        <p className="text-sm text-slate-600">Run the analysis before reviewing this claim.</p>
      </section>
    );
  }

  const needsSupervisor =
    claim.flags.some((f) => f.action === "senior_review") && me.role !== "supervisor";
  const needsNote = claim.status === "needs_manual_review";

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await onApprove(note.trim());
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <section aria-labelledby="decision-heading" className={card}>
      <h2 id="decision-heading" className="font-semibold text-slate-900">
        Decision
      </h2>
      <p className="text-sm text-slate-600">
        Approving records that you checked this draft. It does not decide coverage or a payment.
      </p>
      {needsSupervisor ? (
        <p className="mt-2 border border-violet-200 bg-violet-50 px-3 py-2 text-sm text-violet-900">
          This claim is flagged for senior review. A supervisor must approve it.
        </p>
      ) : (
        <form onSubmit={submit} className="mt-3 space-y-3">
          <div>
            <label htmlFor="approve-note" className="block text-xs font-medium text-slate-600">
              Note {needsNote ? "(required: the AI analysis was incomplete)" : "(optional)"}
            </label>
            <textarea
              id="approve-note"
              rows={2}
              maxLength={2000}
              required={needsNote}
              value={note}
              onChange={(e) => setNote(e.target.value)}
              className="field"
            />
          </div>
          <label className="flex items-start gap-2 text-sm">
            <input
              type="checkbox"
              checked={confirmed}
              onChange={(e) => setConfirmed(e.target.checked)}
              className="mt-1 accent-brand-700"
            />
            I checked the extracted fields against the original text and reviewed the flags.
          </label>
          {error && (
            <p
              role="alert"
              className="border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-800"
            >
              {error}
            </p>
          )}
          <button
            type="submit"
            disabled={!confirmed || busy || (needsNote && !note.trim())}
            className="btn bg-emerald-600 text-white hover:bg-emerald-700"
          >
            {busy ? "Approving…" : "Approve draft"}
          </button>
        </form>
      )}
    </section>
  );
}

function actorName(event: AuditEvent, me: Me): string {
  if (event.actor_id === null) return "System";
  if (event.actor_id === me.id) return "You";
  return `Staff ${event.actor_id.slice(0, 8)}`;
}

function eventSummary(event: AuditEvent): string[] {
  const after = (event.after ?? {}) as Record<string, unknown>;
  const lines: string[] = [];
  if (event.action === "analyzed") {
    lines.push(`Result: ${humanize(String(after.status ?? ""))}`);
    const flags = after.flags as string[] | undefined;
    if (flags?.length) lines.push(`Flags: ${flags.map(flagLabel).join(", ")}`);
    const reasons = after.reasons as string[] | undefined;
    if (reasons?.length) lines.push(`Reason: ${reasons.join("; ")}`);
    if (typeof after.cost_usd === "number" && typeof after.latency_ms === "number") {
      lines.push(
        `AI cost $${after.cost_usd.toFixed(5)}, ${(after.latency_ms / 1000).toFixed(1)} s`,
      );
    }
  }
  if (event.action === "field_edited") {
    const before = ((event.before ?? {}) as { fields?: Record<string, unknown> }).fields ?? {};
    const fields = (after.fields ?? {}) as Record<string, { value: unknown }>;
    for (const [name, f] of Object.entries(fields)) {
      const old = (before[name] as { value?: unknown } | undefined)?.value;
      const field = name as FieldName;
      const label = FIELD_LABELS[field] ?? humanize(name);
      lines.push(`${label}: ${formatValue(field, old)} → ${formatValue(field, f.value)}`);
    }
  }
  if (event.action === "escalated") {
    // A phone call handed to a human (by the code rules or by the voice agent).
    if (typeof after.reason === "string") lines.push(`Reason: ${humanize(after.reason)}`);
    if (typeof after.summary === "string" && after.summary) {
      lines.push(`Handoff summary: ${after.summary}`);
    }
  }
  if (event.action === "approved") {
    const open = after.open_flags as string[] | undefined;
    if (open?.length) lines.push(`Open flags at approval: ${open.map(flagLabel).join(", ")}`);
  }
  if (typeof after.note === "string" && after.note) lines.push(`Note: ${after.note}`);
  return lines;
}

/** The append-only audit log, oldest first. */
export function AuditTimeline({ events, me }: { events: AuditEvent[]; me: Me }) {
  return (
    <section aria-labelledby="history-heading" className={card}>
      <h2 id="history-heading" className="font-semibold text-slate-900">
        History
      </h2>
      <p className="text-xs text-slate-500">
        From the append-only audit log. Entries can’t be edited.
      </p>
      <ol className="mt-3 space-y-3 border-l-2 border-slate-200 pl-4">
        {events.map((e, i) => (
          <li key={`${e.created_at}-${i}`} className="relative text-sm">
            <span
              className="absolute top-1.5 -left-[1.4rem] h-2.5 w-2.5 bg-brand-700"
              aria-hidden
            />
            <p>
              <span className="font-medium">{humanize(e.action)}</span>
              <span className="text-slate-500">
                {" "}
                · {actorName(e, me)} · {formatDateTime(e.created_at)}
              </span>
            </p>
            {eventSummary(e).map((line) => (
              <p key={line} className="text-slate-600">
                {line}
              </p>
            ))}
          </li>
        ))}
      </ol>
    </section>
  );
}
