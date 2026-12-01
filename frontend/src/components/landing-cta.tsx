"use client";

/** Landing-page button: "Login", or "Open dashboard" if already signed in. */
import Link from "next/link";

import { useAuth } from "./auth-provider";

export function LandingCta({ size = "lg" }: { size?: "lg" | "sm" }) {
  const { state } = useAuth();
  const signedIn = state.status === "signed_in";
  const big = size === "lg" ? "min-w-52 px-10 py-3 text-base" : "";
  return (
    <Link href={signedIn ? "/claims" : "/login"} className={`btn-primary ${big}`}>
      {signedIn ? "Open dashboard" : "Login"}
    </Link>
  );
}
