/**
 * Public landing page: what ClaimPilot does, how, and its guardrails.
 * Static (no data); the only client part is the sign-in button.
 */
import Link from "next/link";

import { HeroIllustration } from "@/components/hero-illustration";
import {
  AlertIcon,
  DocumentIcon,
  EyeOffIcon,
  ListIcon,
  PhoneIcon,
  ShieldIcon,
  SparkIcon,
  UserCheckIcon,
} from "@/components/icons";
import { LandingCta } from "@/components/landing-cta";
import { Logo } from "@/components/logo";

const STEPS = [
  {
    icon: PhoneIcon,
    title: "Intake",
    text: "Customers call the claims line and talk to an AI assistant in English or French, verified by a one-time text code. Or staff paste a written report.",
  },
  {
    icon: SparkIcon,
    title: "AI draft",
    text: "Personal details are masked, facts are extracted with evidence and confidence, business rules run in code, and relevant policy wording is cited.",
  },
  {
    icon: UserCheckIcon,
    title: "Human decision",
    text: "Adjusters check the draft against the original words, correct it, and approve. Supervisors handle flagged claims. Every step is audited.",
  },
];

const GUARDRAILS = [
  {
    icon: ShieldIcon,
    title: "Never decides",
    text: "The AI never approves claims, denies coverage or calculates payouts.",
  },
  {
    icon: AlertIcon,
    title: "Fails safe",
    text: "Any AI failure or invalid output goes to manual review, never a guess.",
  },
  {
    icon: EyeOffIcon,
    title: "Privacy first",
    text: "Names, phones, plates and policy numbers are masked before any AI call.",
  },
  {
    icon: ListIcon,
    title: "Fully audited",
    text: "An append-only history records every edit, note and approval.",
  },
];

const STATS = [
  { value: "98–99%", label: "field accuracy on the 25-case eval set" },
  { value: "0%", label: "hallucinated fields, every eval run" },
  { value: "< $0.001", label: "AI cost per written claim" },
];

export default function LandingPage() {
  return (
    <div className="flex flex-1 flex-col bg-white">
      <header className="sticky top-0 z-30 border-b border-slate-200/70 bg-white/80 backdrop-blur">
        <div className="mx-auto flex max-w-6xl items-center justify-between px-4 py-3 sm:px-6">
          <Link href="/" aria-label="ClaimPilot AI home">
            <Logo />
          </Link>
          <nav aria-label="Landing" className="flex items-center gap-2 sm:gap-6">
            <a
              href="#how"
              className="hidden text-sm font-medium text-slate-600 hover:text-slate-900 sm:block"
            >
              How it works
            </a>
            <a
              href="#guardrails"
              className="hidden text-sm font-medium text-slate-600 hover:text-slate-900 sm:block"
            >
              Guardrails
            </a>
            <LandingCta size="sm" />
          </nav>
        </div>
      </header>

      <main className="flex-1">
        {/* hero */}
        <section className="relative overflow-hidden">
          <div
            aria-hidden="true"
            className="pointer-events-none absolute inset-x-0 top-0 -z-10 h-[36rem] bg-gradient-to-b from-brand-50 via-white to-white"
          />
          <div className="mx-auto grid max-w-6xl items-center gap-10 px-4 pt-12 pb-16 sm:px-6 lg:grid-cols-2 lg:gap-12 lg:pt-20 lg:pb-24">
            <div>
              <p className="inline-flex items-center gap-2 rounded-full border border-brand-200 bg-white px-3 py-1 text-xs font-semibold text-brand-800 shadow-xs">
                <span className="h-1.5 w-1.5 rounded-full bg-brand-500" />
                Human-in-the-loop AI for auto claims
              </p>
              <h1 className="mt-5 text-4xl font-bold tracking-tight text-slate-900 sm:text-5xl lg:text-[3.4rem] lg:leading-[1.08]">
                Faster first notice of loss.{" "}
                <span className="bg-gradient-to-r from-brand-600 to-indigo-600 bg-clip-text text-transparent">
                  People still decide.
                </span>
              </h1>
              <p className="mt-5 max-w-xl text-lg leading-8 text-slate-600">
                ClaimPilot answers the claims line, verifies the caller and drafts each claim with
                evidence-linked facts, rule checks and cited policy wording, so adjusters review
                instead of retyping.
              </p>
              <div className="mt-8 flex flex-wrap items-center gap-3">
                <LandingCta />
                <a href="#how" className="btn-secondary px-5 py-3 text-base">
                  How it works
                </a>
              </div>
              <p className="mt-6 text-sm text-slate-500">
                Portfolio demo · synthetic data only · not a real insurer
              </p>
            </div>
            <HeroIllustration className="mx-auto w-full max-w-xl" />
          </div>
        </section>

        {/* stats */}
        <section aria-label="Evaluation results" className="border-y border-slate-200 bg-slate-50">
          <dl className="mx-auto grid max-w-6xl gap-6 px-4 py-10 sm:grid-cols-3 sm:px-6">
            {STATS.map((s) => (
              <div key={s.label} className="text-center sm:text-left">
                <dd className="text-3xl font-bold tracking-tight text-slate-900">{s.value}</dd>
                <dt className="mt-1 text-sm text-slate-600">{s.label}</dt>
              </div>
            ))}
          </dl>
        </section>

        {/* how it works */}
        <section id="how" className="scroll-mt-20">
          <div className="mx-auto max-w-6xl px-4 py-16 sm:px-6 lg:py-24">
            <p className="text-sm font-semibold text-brand-700">How it works</p>
            <h2 className="mt-2 text-3xl font-bold tracking-tight text-slate-900">
              From a phone call to a reviewed claim
            </h2>
            <ol className="mt-10 grid gap-5 md:grid-cols-3">
              {STEPS.map((step, i) => (
                <li key={step.title} className="card relative">
                  <span className="absolute top-5 right-5 text-sm font-semibold text-slate-300">
                    0{i + 1}
                  </span>
                  <span className="inline-flex h-11 w-11 items-center justify-center rounded-xl bg-brand-50 text-brand-700">
                    <step.icon className="h-6 w-6" />
                  </span>
                  <h3 className="mt-4 text-lg font-semibold text-slate-900">{step.title}</h3>
                  <p className="mt-2 text-sm leading-6 text-slate-600">{step.text}</p>
                </li>
              ))}
            </ol>
          </div>
        </section>

        {/* guardrails */}
        <section id="guardrails" className="scroll-mt-20 bg-slate-900">
          <div className="mx-auto max-w-6xl px-4 py-16 sm:px-6 lg:py-20">
            <p className="text-sm font-semibold text-brand-300">Guardrails</p>
            <h2 className="mt-2 text-3xl font-bold tracking-tight text-white">
              Built so the AI can&apos;t overstep
            </h2>
            <ul className="mt-10 grid gap-5 sm:grid-cols-2 lg:grid-cols-4">
              {GUARDRAILS.map((g) => (
                <li key={g.title} className="rounded-2xl border border-white/10 bg-white/5 p-5">
                  <g.icon className="h-6 w-6 text-brand-300" />
                  <h3 className="mt-3 font-semibold text-white">{g.title}</h3>
                  <p className="mt-1.5 text-sm leading-6 text-slate-300">{g.text}</p>
                </li>
              ))}
            </ul>
          </div>
        </section>

        {/* closing call to action */}
        <section>
          <div className="mx-auto max-w-6xl px-4 py-16 sm:px-6">
            <div className="flex flex-col items-start justify-between gap-6 rounded-3xl bg-gradient-to-br from-brand-600 to-brand-800 p-8 sm:flex-row sm:items-center sm:p-10">
              <div>
                <h2 className="text-2xl font-bold text-white">See it on a real claim</h2>
                <p className="mt-2 max-w-lg text-brand-50">
                  Sign in as an adjuster or supervisor, create a claim and watch the AI draft it.
                </p>
              </div>
              <Link
                href="/login"
                className="btn bg-white px-5 py-3 text-base text-brand-800 hover:bg-brand-50"
              >
                Try the demo
              </Link>
            </div>
          </div>
        </section>
      </main>

      <footer className="border-t border-slate-200">
        <div className="mx-auto flex max-w-6xl flex-col items-start justify-between gap-3 px-4 py-6 text-sm text-slate-500 sm:flex-row sm:items-center sm:px-6">
          <span className="inline-flex items-center gap-2">
            <DocumentIcon className="h-4 w-4" />
            Synthetic demo data only. The AI drafts; a human decides.
          </span>
          <span>ClaimPilot AI · portfolio project</span>
        </div>
      </footer>
    </div>
  );
}
