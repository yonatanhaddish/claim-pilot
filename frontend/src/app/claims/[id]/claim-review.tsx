"use client";

/**
 * The review screen for one claim.
 *
 *   left   the original text with evidence highlighted (+ the masked text the AI saw)
 *   right  extracted fields (editable), rule flags, cited policy wording, policy
 *   bottom the human decision and the audit history
 *
 * Every change goes through the API, which returns the updated claim; the
 * screen then shows exactly what the server saved.
 */
import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useMemo, useState } from "react";

import { useMe } from "@/components/auth-provider";
import { StatusBadge } from "@/components/badges";
import { ClaimProgress } from "@/components/claim-progress";
import { AlertIcon, ArrowLeftIcon, DocumentIcon, PhoneIcon } from "@/components/icons";
import { api, type ClaimDetail, type ClaimExtraction, type FieldName } from "@/lib/api";
import { findQuote, type Span } from "@/lib/evidence";
import { ADJUSTER_EVIDENCE, FIELD_ORDER, formatDateTime, formatUsd, humanize } from "@/lib/format";

import { EvidenceText } from "./evidence-text";
import { FieldsPanel } from "./fields-panel";
import {
  ApprovePanel,
  AuditTimeline,
  FindingsPanel,
  FlagsPanel,
  InsuredPolicyPanel,
} from "./panels";

function evidenceSpans(claim: ClaimDetail): Partial<Record<FieldName, Span>> {
  const fields = claim.extraction?.fields as ClaimExtraction | undefined;
  const spans: Partial<Record<FieldName, Span>> = {};
  if (!fields) return spans;
  for (const name of FIELD_ORDER) {
    const f = fields[name];
    if (!f || f.value === null || f.evidence === ADJUSTER_EVIDENCE) continue;
    const span = findQuote(claim.raw_text, f.evidence);
    if (span) spans[name] = span;
  }
  return spans;
}

export function ClaimReview() {
  const { id } = useParams<{ id: string }>();
  const me = useMe();
  const [claim, setClaim] = useState<ClaimDetail | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [activeField, setActiveField] = useState<FieldName | null>(null);
  const [showMasked, setShowMasked] = useState(false);
  const [analyzing, setAnalyzing] = useState(false);

  useEffect(() => {
    let active = true;
    api
      .getClaim(id)
      .then((c) => active && setClaim(c))
      .catch((e: Error) => active && setError(e.message));
    return () => {
      active = false;
    };
  }, [id]);

  const spans = useMemo(() => (claim ? evidenceSpans(claim) : {}), [claim]);

  if (error && !claim) {
    return (
      <div className="space-y-3">
        <p role="alert" className="border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-800">
          {error}
        </p>
        <Link href="/claims" className="text-sm font-medium text-brand-700 hover:underline">
          ← Back to the queue
        </Link>
      </div>
    );
  }
  if (!claim) {
    return (
      <div className="space-y-4" aria-busy="true">
        <p className="sr-only">Loading claim…</p>
        <div className="h-8 w-48 animate-pulse bg-slate-300/60" />
        <div className="grid gap-4 lg:grid-cols-2">
          <div className="card h-80 animate-pulse" />
          <div className="card h-80 animate-pulse" />
        </div>
      </div>
    );
  }

  const reviewable = ["analyzed", "needs_manual_review", "in_review"].includes(claim.status);

  async function analyze() {
    setAnalyzing(true);
    setError(null);
    try {
      setClaim(await api.analyzeClaim(id));
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setAnalyzing(false);
    }
  }

  async function saveEdits(fieldEdits: Record<string, unknown>, note: string) {
    // Only a note, no field changes → "comment": recorded in the history, nothing else changes.
    const action = Object.keys(fieldEdits).length === 0 ? "comment" : "edit";
    setClaim(await api.reviewClaim(id, { action, field_edits: fieldEdits, note: note || null }));
  }

  async function approve(note: string) {
    setClaim(await api.reviewClaim(id, { action: "approve", field_edits: {}, note: note || null }));
  }

  const t = claim.telemetry;

  return (
    <div className="space-y-4 sm:space-y-5">
      <Link
        href="/claims"
        className="inline-flex items-center gap-1.5 text-sm font-medium text-slate-500 hover:text-slate-900"
      >
        <ArrowLeftIcon className="h-4 w-4" />
        Claim queue
      </Link>
      <section className="card space-y-6">
        <div className="flex flex-col gap-4 sm:flex-row sm:items-center">
          <div className="flex min-w-0 flex-1 items-center gap-4">
            <span className="icon-tile h-14 w-14">
              {claim.channel === "voice" ? (
                <PhoneIcon className="h-6 w-6" />
              ) : (
                <DocumentIcon className="h-6 w-6" />
              )}
            </span>
            <div className="min-w-0">
              <div className="flex flex-wrap items-center gap-2.5">
                <h1 className="text-2xl font-bold tracking-tight text-slate-900 sm:text-3xl">
                  {claim.claim_number}
                </h1>
                <StatusBadge status={claim.status} />
              </div>
              <p className="mt-1 text-sm text-slate-500">
                {humanize(claim.channel)} · Created {formatDateTime(claim.created_at)}
              </p>
            </div>
          </div>
          {claim.status !== "approved" && (
            <button
              type="button"
              onClick={analyze}
              disabled={analyzing}
              className="btn-secondary self-start sm:self-auto"
            >
              {analyzing
                ? "Analyzing… (10-20 s)"
                : claim.status === "new"
                  ? "Run AI analysis"
                  : "Re-run AI analysis"}
            </button>
          )}
        </div>
        <ClaimProgress status={claim.status} />
      </section>

      <div
        role="note"
        className="flex gap-3 border border-amber-200 border-l-4 border-l-amber-500 bg-amber-50 px-4 py-3.5 text-sm font-medium text-amber-950"
      >
        <AlertIcon className="mt-0.5 h-5 w-5 shrink-0 text-amber-600" />
        <p>
          AI-generated draft. Human decision required.
          <span className="font-normal">
            {" "}
            The AI extracts facts and points to policy wording. It never approves claims, decides
            coverage or calculates payouts.
          </span>
        </p>
      </div>

      {claim.status_reason && (
        <p
          role="alert"
          className="border border-amber-300 bg-amber-50 px-3 py-2 text-sm text-amber-900"
        >
          <span className="font-semibold text-slate-900">Needs manual review: </span>
          {claim.status_reason}
        </p>
      )}
      {error && (
        <p role="alert" className="border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-800">
          {error}
        </p>
      )}

      <div className="grid gap-4 lg:grid-cols-2">
        <div className="space-y-4">
          <section aria-labelledby="text-heading" className="card">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h2 id="text-heading" className="font-semibold text-slate-900">
                {showMasked
                  ? "What the AI saw (personal details masked)"
                  : claim.channel === "voice"
                    ? "Call transcript"
                    : "Original claim text"}
              </h2>
              {claim.masked_text && (
                <button
                  type="button"
                  onClick={() => setShowMasked((v) => !v)}
                  aria-pressed={showMasked}
                  className="text-sm font-medium text-brand-700 hover:underline"
                >
                  {showMasked ? "Show original" : "Show masked version"}
                </button>
              )}
            </div>
            <p className="mt-1 mb-3 text-xs text-slate-500">
              {showMasked
                ? "Names, phone numbers, emails, plates, policy numbers and postal codes were replaced before any AI call."
                : "Highlighted text is the evidence for an extracted field. Click it to see which one."}
            </p>
            {showMasked ? (
              <div className="max-h-[32rem] overflow-y-auto border border-slate-200 bg-slate-50 p-4 font-mono text-sm leading-7 whitespace-pre-wrap">
                {claim.masked_text}
              </div>
            ) : (
              <EvidenceText
                text={claim.raw_text}
                spans={spans}
                activeField={activeField}
                onSelect={setActiveField}
              />
            )}
          </section>
          <InsuredPolicyPanel claim={claim} />
          <FlagsPanel claim={claim} />
        </div>

        <div className="space-y-4">
          <FieldsPanel
            key={claim.extraction?.created_at ?? "none"}
            claim={claim}
            spans={spans}
            activeField={activeField}
            onSelect={(f) => {
              setShowMasked(false);
              setActiveField(f);
            }}
            canEdit={reviewable}
            onSave={saveEdits}
          />
          <FindingsPanel claim={claim} />
        </div>
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        <ApprovePanel key={claim.status} claim={claim} me={me} onApprove={approve} />
        <AuditTimeline events={claim.events} me={me} />
      </div>

      {t.calls > 0 && (
        <p className="text-xs text-slate-500">
          AI usage for this claim: {t.calls} calls · {t.tokens_in + t.tokens_out} tokens ·{" "}
          {(t.latency_ms / 1000).toFixed(1)} s · {formatUsd(t.cost_usd)}
        </p>
      )}
    </div>
  );
}
