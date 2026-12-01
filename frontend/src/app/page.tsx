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
        <div className="mx-auto flex max-w-7xl items-center justify-between px-4 py-4 sm:px-6">
          <Link href="/" aria-label="ClaimPilot AI home">
            <Logo />
          </Link>
          <LandingCta size="sm" />
        </div>
      </header>

      {/*
        Fits one screen, no scrolling:
          phones          text on top (left-aligned), full-width image below
          tablets         same, centred, with a larger headline (iPad portrait)
          desk            wide + landscape: two columns, image in the wider one, as big as
                          the screen height allows (e.g. 1280x560 still fits)
      */}
      <main className="relative z-10 flex flex-1 flex-col desk:flex-row desk:items-center">
        <div className="mx-auto flex w-full max-w-7xl flex-1 flex-col gap-6 px-4 py-6 sm:gap-8 sm:px-6 sm:py-8 md:gap-10 md:py-10 desk:grid desk:flex-none desk:grid-cols-[1fr_1.2fr] desk:items-center desk:gap-12 desk:py-8 [@media(max-height:640px)]:desk:py-4">
          <div className="md:text-center desk:text-left">
            <h1 className="text-4xl font-bold tracking-tight text-slate-900 sm:text-5xl md:text-6xl md:leading-[1.08] desk:text-[3.4rem]">
              Faster first notice of loss.{" "}
              <span className="bg-gradient-to-r from-brand-600 to-accent-600 bg-clip-text text-transparent md:block desk:inline">
                People still decide.
              </span>
            </h1>
            <p className="mt-4 max-w-xl text-lg leading-8 text-slate-800 sm:mt-5 md:mx-auto md:mt-6 md:max-w-2xl md:text-xl md:leading-9 desk:mx-0 desk:mt-5 desk:max-w-xl desk:text-lg desk:leading-8">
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
          {/*
            The image is as large as its space allows:
              phones          full width, always (short phones scroll a little)
              tablets         the box takes the height left under the text; the image fills it
                              and scales to fit (object-contain), shadow follows the picture
              desk            a square of min(column width, screen height minus navbar),
                              using container units → never scrolls
          */}
          <div className="md:relative md:min-h-40 md:flex-1 desk:min-h-0 desk:flex-none desk:[container-type:inline-size]">
            <HeroImage
              priority
              className="h-auto w-full drop-shadow-[0_18px_24px_rgb(0_0_0/0.22)] md:absolute md:inset-0 md:h-full md:object-contain desk:static desk:mx-auto desk:size-[min(100cqw,calc(100dvh-9rem))]"
            />
          </div>
        </div>
      </main>
    </div>
  );
}
