import Link from "next/link";
import { Suspense } from "react";

import { HeroImage } from "@/components/hero-image";
import { ArrowLeftIcon } from "@/components/icons";
import { Logo } from "@/components/logo";
import { ServerStatus } from "@/components/server-status";

import { LoginForm } from "./login-form";

export default function LoginPage() {
  return (
    <main className="grid flex-1 lg:grid-cols-2">
      {/* brand panel (large screens) */}
      <div className="relative m-4 hidden overflow-hidden rounded-[2rem] border border-white/80 bg-gradient-to-br from-white/70 via-sky-50/60 to-brand-100/60 shadow-[0_10px_40px_-12px_rgb(14_116_144/0.2)] backdrop-blur-xl lg:flex lg:flex-col lg:justify-between lg:p-12">
        <Link href="/" aria-label="ClaimPilot AI home">
          <Logo />
        </Link>
        <HeroImage className="mx-auto w-full max-w-md shadow-xl shadow-brand-900/10" />
        <div>
          <p className="text-2xl font-semibold tracking-tight text-slate-900">
            The AI drafts. You decide.
          </p>
          <p className="mt-2 max-w-md text-sm leading-6 text-slate-600">
            Evidence-linked fields, rule checks and cited policy wording for every claim, with a
            full audit trail.
          </p>
        </div>
      </div>

      {/* sign-in form */}
      <div className="flex flex-col px-4 py-6 sm:px-6">
        <Link
          href="/"
          className="inline-flex items-center gap-1.5 self-start text-sm font-medium text-slate-500 hover:text-slate-900"
        >
          <ArrowLeftIcon className="h-4 w-4" />
          Home
        </Link>
        <div className="flex flex-1 items-center justify-center py-10">
          <div className="card w-full max-w-md p-6 sm:p-8">
            <Logo className="lg:hidden" />
            <h1 className="mt-6 text-2xl font-bold tracking-tight text-slate-900 lg:mt-0">
              Welcome back
            </h1>
            <p className="mt-1 text-sm text-slate-600">
              Staff sign-in. Use the demo adjuster or supervisor account.
            </p>
            {/* The form reads ?next= from the URL, so it renders in the browser. */}
            <Suspense fallback={<p className="mt-6 text-sm text-slate-500">Loading…</p>}>
              <LoginForm />
            </Suspense>
            <ServerStatus />
            <p className="mt-8 text-xs text-slate-500">
              Synthetic demo data only. Not a real insurer.
            </p>
          </div>
        </div>
      </div>
    </main>
  );
}
