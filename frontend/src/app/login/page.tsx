import { Suspense } from "react";

import { ServerStatus } from "@/components/server-status";

import { LoginForm } from "./login-form";

export default function LoginPage() {
  return (
    <main className="flex flex-1 items-center justify-center px-4 py-12">
      <div className="w-full max-w-sm">
        <h1 className="text-2xl font-semibold">
          ClaimPilot <span className="text-blue-700">AI</span>
        </h1>
        <p className="mt-1 text-sm text-slate-600">Staff sign-in. Synthetic demo data only.</p>
        {/* The form reads ?next= from the URL, so it renders in the browser. */}
        <Suspense fallback={<p className="mt-6 text-sm text-slate-500">Loading…</p>}>
          <LoginForm />
        </Suspense>
        <ServerStatus />
      </div>
    </main>
  );
}
