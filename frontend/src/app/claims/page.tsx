import { Suspense } from "react";

import { AppShell } from "@/components/app-shell";

import { ClaimsQueue } from "./claims-queue";

export default function ClaimsPage() {
  return (
    <AppShell>
      <Suspense fallback={<p className="text-sm text-slate-500">Loading…</p>}>
        <ClaimsQueue />
      </Suspense>
    </AppShell>
  );
}
