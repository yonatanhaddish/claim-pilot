"use client";

/**
 * The backend runs on Render's free tier, which sleeps after 15 minutes without
 * traffic and takes about a minute to wake up. This pings /health when the page
 * opens; if there's no answer within a few seconds it explains the wait, so the
 * app doesn't just look broken during a demo.
 */
import { useEffect, useState } from "react";

import { apiIsUp } from "@/lib/api";

const SHOW_AFTER_MS = 3000;
const RETRY_MS = 5000;

export function ServerStatus() {
  const [state, setState] = useState<"checking" | "slow" | "up" | "down">("checking");

  useEffect(() => {
    let active = true;
    const slow = setTimeout(
      () => active && setState((s) => (s === "checking" ? "slow" : s)),
      SHOW_AFTER_MS,
    );
    const started = Date.now();

    async function check() {
      const up = await apiIsUp();
      if (!active) return;
      if (up) {
        setState("up");
      } else if (Date.now() - started > 120_000) {
        setState("down");
      } else {
        setTimeout(check, RETRY_MS);
      }
    }
    check();
    return () => {
      active = false;
      clearTimeout(slow);
    };
  }, []);

  if (state === "slow") {
    return (
      <p
        role="status"
        className="mt-4 border border-brand-200 bg-brand-50 px-3 py-2 text-sm text-brand-900"
      >
        Waking up the demo server (free hosting sleeps when idle). This can take up to a minute. You
        can sign in meanwhile.
      </p>
    );
  }
  if (state === "down") {
    return (
      <p
        role="alert"
        className="mt-4 border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-800"
      >
        The API isn&apos;t answering. Check that the backend is running.
      </p>
    );
  }
  return null;
}
