/**
 * Public landing page: a navbar and one hero on a dark grey background.
 * Static (no data); the only client part is the login button.
 */
import Link from "next/link";

import { HeroImage } from "@/components/hero-image";
import { LandingCta } from "@/components/landing-cta";
import { Logo } from "@/components/logo";

export default function LandingPage() {
  return (
    <div className="relative flex min-h-dvh flex-1 flex-col overflow-hidden bg-gradient-to-b from-slate-900 via-slate-800 to-slate-900">
      {/* soft cyan glow behind the artwork */}
      <div
        aria-hidden="true"
        className="pointer-events-none absolute top-1/4 -right-40 h-[36rem] w-[36rem] rounded-full bg-brand-500/15 blur-3xl"
      />

      <header className="relative z-10 border-b border-white/10 bg-slate-900/60 backdrop-blur">
        <div className="mx-auto flex max-w-6xl items-center justify-between px-4 py-4 sm:px-6">
          <Link href="/" aria-label="ClaimPilot AI home">
            <Logo tone="light" />
          </Link>
          <LandingCta size="sm" />
        </div>
      </header>

      <main className="relative z-10 flex flex-1 items-center">
        <div className="mx-auto grid w-full max-w-6xl items-center gap-10 px-4 py-10 sm:px-6 lg:grid-cols-2 lg:gap-12 lg:py-16">
          <div>
            <h1 className="text-4xl font-bold tracking-tight text-white sm:text-5xl lg:text-[3.4rem] lg:leading-[1.08]">
              Faster first notice of loss.{" "}
              <span className="bg-gradient-to-r from-brand-300 to-sky-400 bg-clip-text text-transparent">
                People still decide.
              </span>
            </h1>
            <p className="mt-5 max-w-xl text-lg leading-8 text-slate-300">
              ClaimPilot answers the claims line, verifies the caller and drafts each claim with
              evidence-linked facts, rule checks and cited policy wording, so adjusters review
              instead of retyping.
            </p>
            <div className="mt-8">
              <LandingCta />
            </div>
            <p className="mt-6 text-sm text-slate-400">
              Portfolio demo · synthetic data only · not a real insurer
            </p>
          </div>
          <HeroImage priority className="mx-auto w-full max-w-xl shadow-black/40" />
        </div>
      </main>
    </div>
  );
}
