"use client";

/**
 * Demo intake: paste or type a claim description. Submitting creates the claim
 * AND runs the full AI analysis (POST /claims), which takes ~10-20 s because
 * two model calls run one after the other. Then it opens the review screen.
 */
import { useRouter } from "next/navigation";
import { useState } from "react";

import { api } from "@/lib/api";

// Synthetic examples (made-up people, numbers and places) for quick demos.
const EXAMPLES = [
  {
    label: "Rear-end collision",
    text:
      "Hi, this is Jordan Rivera (policy AUT-4821-0093). Yesterday around 5:30 pm I was stopped " +
      "at a red light on Dundas St W in Toronto when a pickup truck hit me from behind. " +
      "My 2019 Honda Civic has a cracked rear bumper and the trunk won't close. Nobody was " +
      "hurt. Police came and gave me an occurrence number. The body shop quoted $3,800. " +
      "You can reach me at 416-555-0142.",
  },
  {
    label: "Theft, few details",
    text:
      "Someone stole my car from the driveway overnight. I reported it to the police this " +
      "morning. Please call me back at 647-555-0199.",
  },
  {
    label: "Injury, big estimate",
    text:
      "Priya Nair here, policy AUT-7710-2245. On November 18 my 2021 Toyota RAV4 slid on black ice on Highway 401 near Kingston and hit the " +
      "guardrail. My passenger hurt her neck and went to the hospital. The front end is " +
      "crushed and the shop estimates $14,500 to repair it. OPP attended.",
  },
];

export function NewClaimForm() {
  const router = useRouter();
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function onSubmit(event: React.FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const claim = await api.createClaim(text.trim());
      // Next 16 (Cache Components) keeps this page alive in the background when
      // you leave it, so clear the form now or it reappears filled in next time.
      // An unsent draft is kept on purpose, so you don't lose what you typed.
      setText("");
      setBusy(false);
      router.push(`/claims/${claim.id}`);
    } catch (e) {
      setError((e as Error).message);
      setBusy(false);
    }
  }

  return (
    <section aria-labelledby="new-heading" className="mx-auto max-w-3xl space-y-5">
      <div>
        <h1 id="new-heading" className="text-2xl font-bold tracking-tight text-slate-900">
          New claim
        </h1>
        <p className="mt-1 text-sm text-slate-600">
          Paste a first notice of loss as the customer wrote it. Personal details are masked before
          any text is sent to the AI. Use synthetic data only.
        </p>
      </div>

      <form onSubmit={onSubmit} className="card space-y-4">
        <div>
          <p className="text-xs font-semibold tracking-wide text-slate-500 uppercase">
            Try an example
          </p>
          <div className="mt-2 flex flex-wrap gap-2">
            {EXAMPLES.map((ex) => (
              <button
                key={ex.label}
                type="button"
                disabled={busy}
                onClick={() => setText(ex.text)}
                className="rounded-full bg-brand-50 px-3 py-1.5 text-sm font-medium text-brand-800 ring-1 ring-brand-100 hover:bg-brand-100 disabled:opacity-60"
              >
                {ex.label}
              </button>
            ))}
          </div>
        </div>

        <div>
          <label htmlFor="claim-text" className="block text-sm font-medium text-slate-700">
            Claim description
          </label>
          <textarea
            id="claim-text"
            required
            maxLength={10_000}
            rows={10}
            value={text}
            disabled={busy}
            onChange={(e) => setText(e.target.value)}
            placeholder="What happened, when and where, the vehicle, damage, injuries, police…"
            className="field mt-1.5 leading-6"
          />
          <p className="mt-1 text-right text-xs text-slate-400">
            {text.length.toLocaleString()} / 10,000
          </p>
        </div>

        {error && (
          <p role="alert" className="rounded-xl bg-red-50 px-3 py-2 text-sm text-red-800">
            {error}
          </p>
        )}

        <div className="flex flex-col gap-3 sm:flex-row sm:items-center">
          <button type="submit" disabled={busy || !text.trim()} className="btn-primary sm:w-auto">
            {busy && (
              <span
                aria-hidden="true"
                className="h-4 w-4 animate-spin rounded-full border-2 border-white/40 border-t-white"
              />
            )}
            {busy ? "Analyzing…" : "Create and analyze"}
          </button>
          {busy && (
            <p role="status" className="text-sm text-slate-600">
              Masking personal details, extracting fields, checking rules and searching the policy
              wording. This usually takes 10-20 seconds.
            </p>
          )}
        </div>
      </form>
    </section>
  );
}
