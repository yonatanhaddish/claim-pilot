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
    <section aria-labelledby="new-heading" className="max-w-3xl">
      <h1 id="new-heading" className="text-xl font-semibold">
        New claim
      </h1>
      <p className="text-sm text-slate-600">
        Paste a first notice of loss as the customer wrote it. Personal details are masked before
        any text is sent to the AI. Use synthetic data only.
      </p>

      <div className="mt-4 flex flex-wrap items-center gap-2 text-sm">
        <span className="text-slate-600">Try an example:</span>
        {EXAMPLES.map((ex) => (
          <button
            key={ex.label}
            type="button"
            disabled={busy}
            onClick={() => setText(ex.text)}
            className="rounded-full border border-slate-300 bg-white px-3 py-1 hover:bg-slate-50 disabled:opacity-60"
          >
            {ex.label}
          </button>
        ))}
      </div>

      <form onSubmit={onSubmit} className="mt-4 space-y-3">
        <label htmlFor="claim-text" className="block text-sm font-medium">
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
          className="w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm leading-6"
        />
        {error && (
          <p role="alert" className="rounded-md bg-red-50 px-3 py-2 text-sm text-red-800">
            {error}
          </p>
        )}
        <div className="flex items-center gap-4">
          <button
            type="submit"
            disabled={busy || !text.trim()}
            className="rounded-md bg-blue-700 px-4 py-2 text-sm font-semibold text-white hover:bg-blue-800 disabled:opacity-60"
          >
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
