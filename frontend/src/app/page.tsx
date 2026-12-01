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
        <div className="mx-auto grid w-full max-w-6xl items-center gap-10 px-4 py-10 sm:px-6 lg:grid-cols-2 lg:gap-12 lg:py-16">
          <div>
            <h1 className="text-4xl font-extrabold tracking-tight text-slate-800 sm:text-5xl lg:text-[3.6rem] lg:leading-[1.05]">
              Faster first notice of loss.
              <span className="mt-1 block bg-gradient-to-r from-brand-600 via-sky-600 to-indigo-600 bg-clip-text pb-1 text-transparent">
                People still decide.
              </span>
            </h1>
            <span
              aria-hidden="true"
              className="mt-6 block h-1.5 w-20 rounded-full bg-gradient-to-r from-brand-500 to-indigo-500"
            />
            <p className="mt-6 max-w-xl text-lg leading-8 text-slate-600">
              ClaimPilot answers the claims line, verifies the caller and drafts each claim with{" "}
              <span className="font-semibold text-brand-800">evidence-linked facts</span>,{" "}
              <span className="font-semibold text-brand-800">rule checks</span> and{" "}
              <span className="font-semibold text-brand-800">cited policy wording</span>, so
              adjusters review instead of retyping.
            </p>
            <div className="mt-9">
              <LandingCta />
            </div>
            <ul className="mt-8 flex flex-wrap gap-2 text-xs font-medium text-slate-600">
              {["Portfolio demo", "Synthetic data only", "Not a real insurer"].map((item) => (
                <li
                  key={item}
                  className="inline-flex items-center gap-1.5 rounded-full border border-white bg-white/70 px-3 py-1.5 shadow-sm"
                >
                  <span className="h-1.5 w-1.5 rounded-full bg-gradient-to-r from-brand-500 to-indigo-500" />
                  {item}
                </li>
              ))}
            </ul>
          </div>
          <HeroImage priority className="mx-auto w-full max-w-xl shadow-black/25" />
        </div>
      </main>
    </div>
  );
}
