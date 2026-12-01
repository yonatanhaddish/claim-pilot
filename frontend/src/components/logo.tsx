/** The ClaimPilot AI wordmark (text only; the shield icon is just the browser-tab icon). */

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
    <span
      className={`inline-flex text-lg font-bold tracking-tight ${light ? "text-white" : "text-slate-900"} ${className}`}
    >
      ClaimPilot&nbsp;<span className={light ? "text-brand-300" : "text-brand-700"}>AI</span>
    </span>
  );
}
