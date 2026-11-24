import { Suspense } from "react";

import { AppShell } from "@/components/app-shell";

import { ClaimReview } from "./claim-review";

/** The review screen. The claim id comes from the URL and is read in the browser. */
export default function ClaimPage() {
  return (
    <Suspense fallback={<p className="p-8 text-sm text-slate-500">Loading…</p>}>
      <AppShell>
        <ClaimReview />
      </AppShell>
    </Suspense>
  );
}
