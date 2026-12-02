"use client";

/** Email + password login through Supabase Auth, then back to the page you came from. */
import { useRouter, useSearchParams } from "next/navigation";
import { useEffect, useState } from "react";

import { useAuth } from "@/components/auth-provider";

/** Only same-site paths, so ?next= can't send someone to another website. */
function safeNext(next: string | null): string {
  return next && next.startsWith("/") && !next.startsWith("//") ? next : "/claims";
}

export function LoginForm() {
  const { state, signIn } = useAuth();
  const router = useRouter();
  const next = safeNext(useSearchParams().get("next"));
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (state.status === "signed_in") router.replace(next);
  }, [state.status, router, next]);

  const message = error ?? (state.status === "signed_out" ? state.message : undefined);

  async function onSubmit(event: React.FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    const problem = await signIn(email.trim(), password);
    setBusy(false);
    if (problem) setError(problem);
  }

  return (
    <form onSubmit={onSubmit} className="mt-6 space-y-4">
      <div>
        <label htmlFor="email" className="block text-sm font-medium text-slate-700">
          Email
        </label>
        <input
          id="email"
          type="email"
          autoComplete="username"
          required
          value={email}
          onChange={(e) => setEmail(e.target.value)}
          className="field mt-1.5 py-2.5"
        />
      </div>
      <div>
        <label htmlFor="password" className="block text-sm font-medium text-slate-700">
          Password
        </label>
        <input
          id="password"
          type="password"
          autoComplete="current-password"
          required
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          className="field mt-1.5 py-2.5"
        />
      </div>
      {message && (
        <p role="alert" className="border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-800">
          {message}
        </p>
      )}
      <button
        type="submit"
        disabled={busy || state.status === "loading"}
        className="btn-primary w-full py-2.5"
      >
        {busy ? "Signing in…" : "Sign in"}
      </button>
    </form>
  );
}
