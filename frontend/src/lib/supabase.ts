/**
 * The browser's Supabase client. Used ONLY for login/logout: it stores the
 * session (access token + refresh token) in localStorage and refreshes it
 * automatically. All claim data comes from the FastAPI backend, which checks
 * that token on every request.
 */
import { createClient, type SupabaseClient } from "@supabase/supabase-js";

// NEXT_PUBLIC_* values are copied into the JavaScript bundle when the dev server
// starts or the app is built, so after editing .env.local, restart `npm run dev`.
const url = process.env.NEXT_PUBLIC_SUPABASE_URL;
const key = process.env.NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY;

/** A readable message if the login settings are missing, else null. */
export const supabaseConfigError: string | null =
  !url || !key
    ? "Login is not configured: set NEXT_PUBLIC_SUPABASE_URL and NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY " +
      "in frontend/.env.local, then restart npm run dev."
    : null;

let client: SupabaseClient | null = null;

export function getSupabase(): SupabaseClient {
  if (supabaseConfigError || !url || !key) throw new Error(supabaseConfigError ?? "");
  client ??= createClient(url, key);
  return client;
}
