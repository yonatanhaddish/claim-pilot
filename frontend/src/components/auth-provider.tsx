"use client";

/**
 * Login state for the whole app, shared through React context.
 *
 *   loading     checking for a saved session (first render, also on the server)
 *   signed_out  no session: protected pages send you to /login
 *   signed_in   Supabase session + the staff profile from GET /me (id, role)
 *
 * The role shown here only decides what the UI offers (e.g. the Metrics link).
 * The backend enforces every permission again on each request.
 */
import type { Session } from "@supabase/supabase-js";
import { usePathname, useRouter } from "next/navigation";
import { createContext, useCallback, useContext, useEffect, useState } from "react";

import { ApiError, api, type Me } from "@/lib/api";
import { getSupabase, supabaseConfigError } from "@/lib/supabase";

type AuthState =
  | { status: "loading" }
  | { status: "signed_out"; message?: string }
  | { status: "signed_in"; session: Session; me: Me };

type AuthContextValue = {
  state: AuthState;
  signIn: (email: string, password: string) => Promise<string | null>;
  signOut: () => Promise<void>;
};

const AuthContext = createContext<AuthContextValue | null>(null);

export function useAuth(): AuthContextValue {
  const value = useContext(AuthContext);
  if (!value) throw new Error("useAuth must be used inside <AuthProvider>");
  return value;
}

/** The logged-in user (only call this below <RequireAuth>). */
export function useMe(): Me {
  const { state } = useAuth();
  if (state.status !== "signed_in") throw new Error("useMe needs a signed-in user");
  return state.me;
}

async function loadProfile(session: Session | null): Promise<AuthState> {
  if (!session) return { status: "signed_out" };
  try {
    return { status: "signed_in", session, me: await api.me() };
  } catch (error) {
    // A valid Supabase login that isn't staff (no profile) gets 403 from the API.
    await getSupabase().auth.signOut();
    const message =
      error instanceof ApiError && error.status === 403
        ? "This account is not set up as ClaimPilot staff."
        : error instanceof Error
          ? error.message
          : "Could not load your profile.";
    return { status: "signed_out", message };
  }
}

export function AuthProvider({ children }: { children: React.ReactNode }) {
  // Missing env values: show the problem on the login page instead of crashing.
  const [state, setState] = useState<AuthState>(() =>
    supabaseConfigError
      ? { status: "signed_out", message: supabaseConfigError }
      : { status: "loading" },
  );

  useEffect(() => {
    if (supabaseConfigError) return;
    const supabase = getSupabase();
    let active = true;
    supabase.auth.getSession().then(async ({ data }) => {
      const next = await loadProfile(data.session);
      if (active) setState(next);
    });
    // Logout (here or in another tab) and expired sessions.
    const { data } = supabase.auth.onAuthStateChange((event, session) => {
      if (event === "SIGNED_OUT" || !session) {
        setState((prev) => (prev.status === "signed_out" ? prev : { status: "signed_out" }));
      } else if (event === "TOKEN_REFRESHED") {
        setState((prev) => (prev.status === "signed_in" ? { ...prev, session } : prev));
      }
    });
    return () => {
      active = false;
      data.subscription.unsubscribe();
    };
  }, []);

  const signIn = useCallback(async (email: string, password: string) => {
    if (supabaseConfigError) return supabaseConfigError;
    const { data, error } = await getSupabase().auth.signInWithPassword({ email, password });
    if (error) return error.message;
    const next = await loadProfile(data.session);
    setState(next);
    return next.status === "signed_out" ? (next.message ?? "Login failed") : null;
  }, []);

  const signOut = useCallback(async () => {
    await getSupabase().auth.signOut();
    setState({ status: "signed_out" });
  }, []);

  return <AuthContext.Provider value={{ state, signIn, signOut }}>{children}</AuthContext.Provider>;
}

/** Renders children only for signed-in users; everyone else goes to /login. */
export function RequireAuth({
  children,
  supervisorOnly = false,
}: {
  children: React.ReactNode;
  supervisorOnly?: boolean;
}) {
  const { state } = useAuth();
  const router = useRouter();
  const pathname = usePathname();

  useEffect(() => {
    if (state.status === "signed_out") {
      router.replace(`/login?next=${encodeURIComponent(pathname)}`);
    }
  }, [state.status, router, pathname]);

  if (state.status !== "signed_in") {
    return <p className="p-8 text-sm text-slate-500">Loading…</p>;
  }
  if (supervisorOnly && state.me.role !== "supervisor") {
    return (
      <p className="p-8 text-sm text-slate-700" role="alert">
        This page is for supervisors only.
      </p>
    );
  }
  return <>{children}</>;
}
