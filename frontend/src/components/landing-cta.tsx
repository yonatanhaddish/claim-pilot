"use client";

/** Landing-page call to action: "Sign in", or "Open dashboard" if already signed in. */
import Link from "next/link";

import { useAuth } from "./auth-provider";
import { ArrowRightIcon } from "./icons";

export function LandingCta({ size = "lg" }: { size?: "lg" | "sm" }) {
  const { state } = useAuth();
  const signedIn = state.status === "signed_in";
  const big = size === "lg" ? "px-5 py-3 text-base" : "";
  return (
    <Link href={signedIn ? "/claims" : "/login"} className={`btn-primary ${big}`}>
      {signedIn ? "Open dashboard" : size === "lg" ? "Sign in to the demo" : "Sign in"}
      <ArrowRightIcon className="h-4 w-4" />
    </Link>
  );
}
