"use client";

/** Landing-page button: "Login", or "Open dashboard" if already signed in. */
import Link from "next/link";

import { useAuth } from "./auth-provider";

export function LandingCta({ size = "lg" }: { size?: "lg" | "sm" }) {
  const { state } = useAuth();
  const signedIn = state.status === "signed_in";
  // The big hero button is a glowing cyan→indigo pill; the navbar one is the standard button.
  const style =
    size === "lg"
      ? "btn rounded-full bg-gradient-to-r from-brand-600 to-indigo-600 px-9 py-3.5 text-base text-white shadow-xl shadow-brand-700/30 hover:-translate-y-0.5 hover:shadow-2xl hover:shadow-indigo-600/30"
      : "btn-primary";
  return (
    <Link href={signedIn ? "/claims" : "/login"} className={style}>
      {signedIn ? "Open dashboard" : "Login"}
    </Link>
  );
}
