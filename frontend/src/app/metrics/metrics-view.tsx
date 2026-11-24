"use client";

/**
 * Supervisor dashboard: how fast, how expensive and how reliable the AI is.
 * Data comes from GET /metrics (supervisors only; the backend checks the role).
 * The eval score arrives in Phase 8.
 */
import { useEffect, useState } from "react";

import { api, type Metrics } from "@/lib/api";
import { STATUS_LABELS, formatUsd, humanize } from "@/lib/format";

function Stat({ label, value, hint }: { label: string; value: string; hint?: string }) {
  return (
    <div className="rounded-lg border border-slate-200 bg-white p-4">
      <dt className="text-sm text-slate-600">{label}</dt>
      <dd className="mt-1 text-2xl font-semibold tabular-nums">{value}</dd>
      {hint && <dd className="mt-1 text-xs text-slate-500">{hint}</dd>}
    </div>
  );
}

const seconds = (ms: number) => `${(ms / 1000).toFixed(1)} s`;

export function MetricsView() {
  const [m, setM] = useState<Metrics | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api
      .metrics()
      .then(setM)
      .catch((e: Error) => setError(e.message));
  }, []);

  if (error) {
    return (
      <p role="alert" className="rounded-md bg-red-50 px-3 py-2 text-sm text-red-800">
        {error}
      </p>
    );
  }
  if (!m) return <p className="text-sm text-slate-500">Loading metrics…</p>;

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-semibold">AI metrics</h1>
        <p className="text-sm text-slate-600">
          All time, from the telemetry saved with every AI call.
        </p>
      </div>

      <dl className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <Stat
          label="Avg latency per claim"
          value={seconds(m.avg_latency_ms)}
          hint={`p50 ${seconds(m.p50_latency_ms)} · p95 ${seconds(m.p95_latency_ms)}`}
        />
        <Stat
          label="Avg cost per claim"
          value={formatUsd(m.avg_cost_usd)}
          hint={`${formatUsd(m.total_cost_usd)} total · ${m.avg_tokens_per_claim.toLocaleString()} tokens/claim`}
        />
        <Stat
          label="Manual-review rate"
          value={`${(m.manual_review_rate * 100).toFixed(1)}%`}
          hint={`of ${m.analysis_runs} analysis run${m.analysis_runs === 1 ? "" : "s"}`}
        />
        <Stat label="Eval score" value="—" hint="Available after Phase 8 (evaluation suite)" />
      </dl>

      <section
        aria-labelledby="status-heading"
        className="rounded-lg border border-slate-200 bg-white p-4"
      >
        <h2 id="status-heading" className="font-semibold">
          Claims by status ({m.claims_total})
        </h2>
        <ul className="mt-2 flex flex-wrap gap-x-6 gap-y-1 text-sm">
          {Object.entries(m.claims_by_status).map(([status, n]) => (
            <li key={status}>
              {STATUS_LABELS[status as keyof typeof STATUS_LABELS] ?? humanize(status)}:{" "}
              <span className="font-semibold tabular-nums">{n}</span>
            </li>
          ))}
        </ul>
      </section>

      <section
        aria-labelledby="steps-heading"
        className="overflow-x-auto rounded-lg border border-slate-200 bg-white"
      >
        <h2 id="steps-heading" className="px-4 pt-4 font-semibold">
          By step, model and prompt version
        </h2>
        <table className="mt-2 w-full text-left text-sm">
          <thead className="border-y border-slate-200 bg-slate-50 text-xs uppercase text-slate-600">
            <tr>
              <th scope="col" className="px-4 py-2">
                Step
              </th>
              <th scope="col" className="px-4 py-2">
                Model
              </th>
              <th scope="col" className="px-4 py-2">
                Prompt
              </th>
              <th scope="col" className="px-4 py-2 text-right">
                Calls
              </th>
              <th scope="col" className="px-4 py-2 text-right">
                Avg latency
              </th>
              <th scope="col" className="px-4 py-2 text-right">
                Avg tokens in/out
              </th>
              <th scope="col" className="px-4 py-2 text-right">
                Total cost
              </th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100 tabular-nums">
            {m.by_step.map((s) => (
              <tr key={`${s.step}-${s.model}-${s.prompt_version}`}>
                <td className="px-4 py-2">{humanize(s.step)}</td>
                <td className="px-4 py-2 font-mono text-xs">{s.model}</td>
                <td className="px-4 py-2 font-mono text-xs">{s.prompt_version ?? "—"}</td>
                <td className="px-4 py-2 text-right">{s.calls}</td>
                <td className="px-4 py-2 text-right">{seconds(s.avg_latency_ms)}</td>
                <td className="px-4 py-2 text-right">
                  {s.avg_tokens_in} / {s.avg_tokens_out}
                </td>
                <td className="px-4 py-2 text-right">{formatUsd(s.total_cost_usd)}</td>
              </tr>
            ))}
            {m.by_step.length === 0 && (
              <tr>
                <td colSpan={7} className="px-4 py-4 text-slate-500">
                  No AI calls recorded yet.
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </section>
    </div>
  );
}
