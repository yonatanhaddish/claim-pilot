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

      {/*
        Fits one screen, no scrolling:
          phones/tablets  text on top; the image fills exactly the space left below it
          desktop         two columns; on short screens (e.g. 1280x560) the image is
                          capped to the height left under the navbar
      */}
      <main className="relative z-10 flex flex-1 flex-col lg:flex-row lg:items-center">
        <div className="mx-auto flex w-full max-w-6xl flex-1 flex-col gap-6 px-4 py-6 sm:gap-8 sm:px-6 sm:py-8 lg:grid lg:flex-none lg:grid-cols-2 lg:items-center lg:gap-12 lg:py-16 [@media(max-height:640px)]:lg:py-4">
          <div>
            <h1 className="text-4xl font-bold tracking-tight text-slate-900 sm:text-5xl lg:text-[3.4rem] lg:leading-[1.08]">
              Faster first notice of loss.{" "}
              <span className="bg-gradient-to-r from-brand-600 to-accent-600 bg-clip-text text-transparent">
                People still decide.
              </span>
            </h1>
            <p className="mt-4 max-w-xl text-lg leading-8 text-slate-800 sm:mt-5">
              ClaimPilot answers the claims line, verifies the caller and drafts each claim with
              evidence-linked facts, rule checks and cited policy wording, so adjusters review
              instead of retyping.
            </p>
            <div className="mt-6 sm:mt-8">
              <LandingCta />
            </div>
            <p className="mt-4 text-sm text-slate-700 sm:mt-6">
              Portfolio demo · synthetic data only · not a real insurer
            </p>
          </div>
          {/* phones/tablets: a box that takes the remaining height; the image fits inside it */}
          <div className="relative min-h-40 flex-1 lg:min-h-0 lg:flex-none">
            <HeroImage
              priority
              className="absolute inset-0 m-auto h-auto max-h-full w-auto max-w-full shadow-black/25 lg:static lg:mx-auto lg:max-h-none lg:w-full lg:max-w-xl [@media(max-height:640px)]:lg:max-h-[calc(100dvh-7rem)] [@media(max-height:640px)]:lg:w-auto"
            />
          </div>
        </div>
      </main>
    </div>
  );
}
