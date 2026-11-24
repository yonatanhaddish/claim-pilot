/**
 * The browser's Supabase client. Used ONLY for login/logout: it stores the
 * session (access token + refresh token) in localStorage and refreshes it
 * automatically. All claim data comes from the FastAPI backend, which checks
 * that token on every request.
 */
import { createClient, type SupabaseClient } from "@supabase/supabase-js";

let client: SupabaseClient | null = null;

export function getSupabase(): SupabaseClient {
  if (client) return client;
  const url = process.env.NEXT_PUBLIC_SUPABASE_URL;
  const key = process.env.NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY;
  if (!url || !key) {
    throw new Error(
      "Missing NEXT_PUBLIC_SUPABASE_URL or NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY (see frontend/.env.example)",
    );
  }
  client = createClient(url, key);
  return client;
}
