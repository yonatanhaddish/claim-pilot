"use client";

/**
 * The claim queue: every claim the user may see (adjusters: their own;
 * supervisors: all), newest first. The status filter lives in the URL
 * (?status=...) so a filtered view can be bookmarked or shared.
 */
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useEffect, useState } from "react";

import { ActionBadge, StatusBadge } from "@/components/badges";
import { api, type ClaimStatus, type ClaimSummary } from "@/lib/api";
import { STATUS_LABELS, formatDateTime, humanize } from "@/lib/format";

const STATUSES = Object.keys(STATUS_LABELS) as ClaimStatus[];

export function ClaimsQueue() {
  const router = useRouter();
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

  function onFilter(value: string) {
    router.replace(value ? `/claims?status=${value}` : "/claims");
  }

  return (
    <section aria-labelledby="queue-heading">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 id="queue-heading" className="text-xl font-semibold">
            Claim queue
          </h1>
          <p className="text-sm text-slate-600">AI drafts waiting for a human decision.</p>
        </div>
        <div className="flex items-center gap-3">
          <label htmlFor="status-filter" className="text-sm font-medium">
            Status
          </label>
          <select
            id="status-filter"
            value={status ?? ""}
            onChange={(e) => onFilter(e.target.value)}
            className="rounded-md border border-slate-300 bg-white px-2 py-1.5 text-sm"
          >
            <option value="">All</option>
            {STATUSES.map((s) => (
              <option key={s} value={s}>
                {STATUS_LABELS[s]}
              </option>
            ))}
          </select>
          <Link
            href="/claims/new"
            className="rounded-md bg-blue-700 px-3 py-1.5 text-sm font-semibold text-white hover:bg-blue-800"
          >
            New claim
          </Link>
        </div>
      </div>

      {error && (
        <p role="alert" className="mt-4 rounded-md bg-red-50 px-3 py-2 text-sm text-red-800">
          {error}
        </p>
      )}

      <div className="mt-4 overflow-x-auto rounded-lg border border-slate-200 bg-white">
        <table className="w-full text-left text-sm">
          <thead className="border-b border-slate-200 bg-slate-50 text-xs uppercase text-slate-600">
            <tr>
              <th scope="col" className="px-4 py-2.5">
                Claim #
              </th>
              <th scope="col" className="px-4 py-2.5">
                Channel
              </th>
              <th scope="col" className="px-4 py-2.5">
                Status
              </th>
              <th scope="col" className="px-4 py-2.5">
                Flags
              </th>
              <th scope="col" className="px-4 py-2.5">
                Created
              </th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {claims === null && !error && (
              <tr>
                <td colSpan={5} className="px-4 py-6 text-slate-500">
                  Loading claims…
                </td>
              </tr>
            )}
            {claims?.length === 0 && (
              <tr>
                <td colSpan={5} className="px-4 py-6 text-slate-500">
                  No claims{status ? ` with status "${STATUS_LABELS[status]}"` : ""}.
                </td>
              </tr>
            )}
            {claims?.map((c) => (
              <tr key={c.id} className="hover:bg-slate-50">
                <td className="px-4 py-2.5 font-medium">
                  <Link href={`/claims/${c.id}`} className="text-blue-700 hover:underline">
                    {c.claim_number}
                  </Link>
                </td>
                <td className="px-4 py-2.5">{humanize(c.channel)}</td>
                <td className="px-4 py-2.5">
                  <StatusBadge status={c.status} />
                </td>
                <td className="px-4 py-2.5">
                  {c.flag_count > 0 ? (
                    <span
                      className="flex flex-wrap items-center gap-1"
                      title={`${c.flag_count} open flag${c.flag_count === 1 ? "" : "s"}`}
                    >
                      {(c.flag_actions ?? []).map((action) => (
                        <ActionBadge key={action} action={action} />
                      ))}
                      <span className="text-xs text-slate-500">({c.flag_count})</span>
                    </span>
                  ) : (
                    <span className="text-slate-400">None</span>
                  )}
                </td>
                <td className="px-4 py-2.5 text-slate-600">{formatDateTime(c.created_at)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}
