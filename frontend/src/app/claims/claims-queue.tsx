"use client";

/**
 * The claim queue: every claim the user may see (adjusters: their own;
 * supervisors: all), newest first. The status filter lives in the URL
 * (?status=...) so a filtered view can be bookmarked or shared.
 * Desktop shows a table; phones show one card per claim.
 */
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useEffect, useState } from "react";

import { ActionBadge, StatusBadge } from "@/components/badges";
import { ChevronRightIcon, DocumentIcon, InboxIcon, PhoneIcon, PlusIcon } from "@/components/icons";
import { PageHeader } from "@/components/page-header";
import { api, type ClaimStatus, type ClaimSummary } from "@/lib/api";
import { STATUS_LABELS, formatDateTime, humanize } from "@/lib/format";

const STATUSES = Object.keys(STATUS_LABELS) as ClaimStatus[];

/** In the table, `srLabel` names the channel for screen readers while the Channel column is hidden. */
function ChannelTile({
  channel,
  size = "h-11 w-11",
  srLabel = false,
}: {
  channel: string;
  size?: string;
  srLabel?: boolean;
}) {
  const Icon = channel === "voice" ? PhoneIcon : DocumentIcon;
  return (
    <span className={`icon-tile ${size}`} title={humanize(channel)}>
      <Icon className="h-5 w-5" />
      {srLabel && <span className="sr-only xl:hidden">{humanize(channel)} claim</span>}
    </span>
  );
}

function ChannelLabel({ channel }: { channel: string }) {
  const Icon = channel === "voice" ? PhoneIcon : DocumentIcon;
  return (
    <span className="inline-flex items-center gap-1.5 text-slate-600">
      <Icon className="h-4 w-4 text-slate-400" />
      {humanize(channel)}
    </span>
  );
}

function Flags({ claim }: { claim: ClaimSummary }) {
  if (claim.flag_count === 0) return <span className="text-sm text-slate-400">No flags</span>;
  return (
    <span
      className="flex flex-wrap items-center gap-1"
      title={`${claim.flag_count} open flag${claim.flag_count === 1 ? "" : "s"}`}
    >
      {(claim.flag_actions ?? []).map((action) => (
        <ActionBadge key={action} action={action} />
      ))}
      <span className="text-xs text-slate-500">({claim.flag_count})</span>
    </span>
  );
}

function FilterTabs({ status }: { status?: ClaimStatus }) {
  const tabs: { value?: ClaimStatus; label: string }[] = [
    { label: "All" },
    ...STATUSES.map((s) => ({ value: s, label: STATUS_LABELS[s] })),
  ];
  return (
    <nav
      aria-label="Filter by status"
      className="-mx-4 no-scrollbar overflow-x-auto overflow-y-hidden border-b border-black/10 px-4 sm:mx-0 sm:px-0"
    >
      <ul className="flex w-max gap-1">
        {tabs.map((tab) => {
          const active = tab.value === status;
          return (
            <li key={tab.label}>
              <Link
                href={tab.value ? `/claims?status=${tab.value}` : "/claims"}
                replace
                aria-current={active ? "page" : undefined}
                className={`-mb-px inline-flex border-b-2 px-3 py-2.5 text-sm font-medium whitespace-nowrap transition-colors ${
                  active
                    ? "border-brand-700 text-brand-800"
                    : "border-transparent text-slate-600 hover:border-slate-300 hover:text-slate-900"
                }`}
              >
                {tab.label}
              </Link>
            </li>
          );
        })}
      </ul>
    </nav>
  );
}

function EmptyState({ status }: { status?: ClaimStatus }) {
  return (
    <div className="card flex flex-col items-center py-12 text-center">
      <span className="icon-tile h-14 w-14">
        <InboxIcon className="h-6 w-6" />
      </span>
      <p className="mt-3 font-semibold text-slate-900">
        No claims{status ? ` with status “${STATUS_LABELS[status]}”` : " yet"}
      </p>
      <p className="mt-1 text-sm text-slate-500">New phone and written claims appear here.</p>
      <Link href="/claims/new" className="btn-primary mt-5">
        <PlusIcon className="h-4 w-4" />
        New claim
      </Link>
    </div>
  );
}

export function ClaimsQueue() {
  const param = useSearchParams().get("status");
  const status = STATUSES.includes(param as ClaimStatus) ? (param as ClaimStatus) : undefined;
  const [claims, setClaims] = useState<ClaimSummary[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    api
      .listClaims(status)
      .then((rows) => {
        if (!active) return;
        setClaims(rows);
        setError(null);
      })
      .catch((e: Error) => active && setError(e.message));
    return () => {
      active = false;
    };
  }, [status]);

  return (
    <section aria-labelledby="queue-heading" className="space-y-5">
      <PageHeader
        id="queue-heading"
        title="Claim queue"
        description="AI drafts waiting for a human decision."
        actions={
          claims && (
            <span className="border border-black/10 bg-white px-3 py-1.5 text-sm font-medium text-slate-700 tabular-nums">
              {claims.length} claim{claims.length === 1 ? "" : "s"}
            </span>
          )
        }
      />

      <FilterTabs status={status} />

      {error && (
        <p role="alert" className="border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-800">
          {error}
        </p>
      )}

      {claims === null && !error && (
        <div className="space-y-3" aria-busy="true">
          <p className="sr-only">Loading claims…</p>
          {[0, 1, 2].map((i) => (
            <div key={i} className="card h-20 animate-pulse" />
          ))}
        </div>
      )}

      {claims?.length === 0 && <EmptyState status={status} />}

      {claims && claims.length > 0 && (
        <>
          {/* phones: one card per claim */}
          <ul className="space-y-2 md:hidden">
            {claims.map((c) => (
              <li key={c.id}>
                <Link
                  href={`/claims/${c.id}`}
                  className="card flex items-center gap-3 p-4 transition-colors hover:border-brand-300 sm:p-4"
                >
                  <ChannelTile channel={c.channel} />
                  <div className="min-w-0 flex-1 space-y-2">
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-semibold text-slate-900">{c.claim_number}</span>
                      <StatusBadge status={c.status} />
                    </div>
                    <div className="flex items-center justify-between gap-2 text-sm">
                      <ChannelLabel channel={c.channel} />
                      <span className="text-slate-500">{formatDateTime(c.created_at)}</span>
                    </div>
                    {c.flag_count > 0 && <Flags claim={c} />}
                  </div>
                  <ChevronRightIcon className="h-5 w-5 shrink-0 text-slate-400" />
                </Link>
              </li>
            ))}
          </ul>

          {/* desktop: table */}
          <div className="card hidden overflow-x-auto p-0 sm:p-0 md:block">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-black/10 bg-slate-50 text-xs font-semibold tracking-wide text-slate-500 uppercase">
                <tr>
                  <th scope="col" className="px-5 py-3">
                    Claim
                  </th>
                  <th scope="col" className="hidden px-5 py-3 xl:table-cell">
                    Channel
                  </th>
                  <th scope="col" className="px-5 py-3">
                    Status
                  </th>
                  <th scope="col" className="px-5 py-3">
                    Flags
                  </th>
                  <th scope="col" className="px-5 py-3">
                    Created
                  </th>
                  <th scope="col" className="hidden px-5 py-3 xl:table-cell">
                    <span className="sr-only">Open</span>
                  </th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {claims.map((c) => (
                  <tr key={c.id} className="group transition-colors hover:bg-slate-50">
                    <td className="px-5 py-3.5 font-semibold whitespace-nowrap">
                      <span className="flex items-center gap-3">
                        <ChannelTile channel={c.channel} size="h-9 w-9" srLabel />
                        <Link
                          href={`/claims/${c.id}`}
                          className="text-slate-900 group-hover:text-brand-700"
                        >
                          {c.claim_number}
                        </Link>
                      </span>
                    </td>
                    <td className="hidden px-5 py-3.5 xl:table-cell">
                      <ChannelLabel channel={c.channel} />
                    </td>
                    <td className="px-5 py-3.5">
                      <StatusBadge status={c.status} />
                    </td>
                    <td className="px-5 py-3.5">
                      <Flags claim={c} />
                    </td>
                    <td className="px-5 py-3.5 whitespace-nowrap text-slate-500">
                      {formatDateTime(c.created_at)}
                    </td>
                    <td className="hidden px-5 py-3.5 text-right whitespace-nowrap xl:table-cell">
                      {/* same target as the claim number: hidden from keyboard/screen readers */}
                      <Link
                        href={`/claims/${c.id}`}
                        tabIndex={-1}
                        aria-hidden="true"
                        className="inline-flex items-center gap-1 text-sm font-medium text-brand-700 group-hover:text-brand-900"
                      >
                        Review
                        <ChevronRightIcon className="h-4 w-4" />
                      </Link>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </section>
  );
}
