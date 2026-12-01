/**
 * Public landing page: a navbar and one hero on a grey (#e5e5e5) background.
 * Static (no data); the only client part is the login button.
 */
import Link from "next/link";

import { HeroImage } from "@/components/hero-image";
import { LandingCta } from "@/components/landing-cta";
import { Logo } from "@/components/logo";

export default function LandingPage() {
  return (
    <div className="relative flex min-h-dvh flex-1 flex-col overflow-hidden bg-[#e5e5e5]">
      {/* soft light glow behind the artwork */}
      <div
        aria-hidden="true"
        className="pointer-events-none absolute top-1/4 -right-40 h-[36rem] w-[36rem] rounded-full bg-white/20 blur-3xl"
      />

      <header className="relative z-10 border-b border-black/10 bg-[#e5e5e5]">
        <div className="mx-auto flex max-w-6xl items-center justify-between px-4 py-4 sm:px-6">
          <Link href="/" aria-label="ClaimPilot AI home">
            <Logo />
          </Link>
          <LandingCta size="sm" />
        </div>
      </header>

      <main className="relative z-10 flex flex-1 items-center">
        <div className="mx-auto grid w-full max-w-6xl items-center gap-10 px-4 py-10 sm:px-6 lg:grid-cols-2 lg:gap-12 lg:py-16 [@media(max-height:640px)]:lg:py-4">
          <div>
            <h1 className="text-4xl font-bold tracking-tight text-slate-900 sm:text-5xl lg:text-[3.4rem] lg:leading-[1.08]">
              Faster first notice of loss.{" "}
              <span className="bg-gradient-to-r from-brand-600 to-accent-600 bg-clip-text text-transparent">
                People still decide.
              </span>
            </h1>
            <p className="mt-5 max-w-xl text-lg leading-8 text-slate-800">
              ClaimPilot answers the claims line, verifies the caller and drafts each claim with
              evidence-linked facts, rule checks and cited policy wording, so adjusters review
              instead of retyping.
            </p>
            <div className="mt-8">
              <LandingCta />
            </div>
            <p className="mt-6 text-sm text-slate-700">
              Portfolio demo · synthetic data only · not a real insurer
            </p>
          </div>
          {/* short, wide screens (e.g. 1280x560): as big as fits without scrolling */}
          <HeroImage
            priority
            className="mx-auto w-full max-w-xl shadow-black/25 [@media(max-height:640px)]:lg:max-h-[calc(100dvh-7rem)] [@media(max-height:640px)]:lg:w-auto"
          />
        </div>
      </main>
    </div>
  );
}
