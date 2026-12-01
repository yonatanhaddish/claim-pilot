/** The ClaimPilot mark (a shield with a check) and wordmark. */

export function LogoMark({ className = "h-8 w-8" }: { className?: string }) {
  return (
    <svg viewBox="0 0 32 32" className={className} aria-hidden="true">
      <defs>
        <linearGradient id="logo-grad" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stopColor="#06b6d4" />
          <stop offset="1" stopColor="#0e7490" />
        </linearGradient>
      </defs>
      <rect width="32" height="32" rx="9" fill="url(#logo-grad)" />
      <path
        d="M16 6.5 23.5 9.5v6c0 4.6-3.1 8.4-7.5 10-4.4-1.6-7.5-5.4-7.5-10v-6L16 6.5Z"
        fill="white"
        fillOpacity="0.95"
      />
      <path
        d="m12.4 15.8 2.5 2.5 4.9-5"
        fill="none"
        stroke="#0e7490"
        strokeWidth="2.2"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}

/** `tone="light"` is for dark backgrounds (the landing page). */
export function Logo({
  className = "",
  tone = "dark",
}: {
  className?: string;
  tone?: "dark" | "light";
}) {
  const light = tone === "light";
  return (
    <span className={`inline-flex items-center gap-2 ${className}`}>
      <LogoMark />
      <span
        className={`text-base font-semibold tracking-tight ${light ? "text-white" : "text-slate-900"}`}
      >
        ClaimPilot <span className={light ? "text-brand-300" : "text-brand-700"}>AI</span>
      </span>
    </span>
  );
}
