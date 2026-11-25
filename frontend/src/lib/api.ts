/**
 * Typed client for the FastAPI backend.
 *
 * The types come from api-schema.ts, which is GENERATED from the backend's
 * OpenAPI schema (npm run gen:api). If a Python model changes and the types
 * aren't regenerated, `npm run typecheck` catches the mismatch.
 *
 * Every call sends the Supabase access token as "Authorization: Bearer ...".
 * The backend verifies it and loads the user's role; the browser is never
 * trusted to say who it is or what it may do.
 */
import type { components } from "./api-schema";
import { getSupabase } from "./supabase";

type Schemas = components["schemas"];
export type ClaimSummary = Schemas["ClaimSummary"];
export type ClaimDetail = Schemas["ClaimDetail"];
export type ClaimStatus = ClaimSummary["status"];
export type ClaimExtraction = Schemas["ClaimExtraction"];
export type RuleResult = Schemas["RuleResultOut"];
export type PolicyFinding = Schemas["PolicyFindingOut"];
export type AuditEvent = Schemas["EventOut"];
export type Me = Schemas["MeOut"];
export type Metrics = Schemas["MetricsOut"];
export type ReviewRequest = Schemas["ReviewRequest"];
export type FieldName = Exclude<keyof ClaimExtraction, "missing_information">;

/** An HTTP error from the API, with the backend's human-readable message. */
export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

const API_URL = (process.env.NEXT_PUBLIC_API_URL ?? "http://127.0.0.1:8000").replace(/\/$/, "");

/** FastAPI errors are {"detail": "..."} or, for validation, {"detail": [{msg, loc}, ...]}. */
export function errorMessage(body: unknown, status: number): string {
  const detail = (body as { detail?: unknown } | null)?.detail;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    return detail
      .map((d: { msg?: string; loc?: unknown[] }) =>
        [d.loc?.slice(1).join("."), d.msg].filter(Boolean).join(": "),
      )
      .join("; ");
  }
  return `Request failed (HTTP ${status})`;
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const { data } = await getSupabase().auth.getSession();
  const token = data.session?.access_token;
  if (!token) throw new ApiError(401, "Not logged in");

  let response: Response;
  try {
    response = await fetch(`${API_URL}${path}`, {
      ...init,
      headers: {
        Authorization: `Bearer ${token}`,
        ...(init.body ? { "Content-Type": "application/json" } : {}),
      },
    });
  } catch {
    throw new ApiError(0, `Can't reach the API at ${API_URL}. Is the backend running?`);
  }
  const body = await response.json().catch(() => null);
  if (!response.ok) throw new ApiError(response.status, errorMessage(body, response.status));
  return body as T;
}

const post = <T>(path: string, body?: unknown) =>
  request<T>(path, { method: "POST", body: body === undefined ? undefined : JSON.stringify(body) });

/** True once GET /health answers (no login needed). Used to detect a sleeping server. */
export async function apiIsUp(): Promise<boolean> {
  try {
    return (await fetch(`${API_URL}/health`, { cache: "no-store" })).ok;
  } catch {
    return false;
  }
}

export const api = {
  me: () => request<Me>("/me"),
  listClaims: (status?: ClaimStatus) =>
    request<ClaimSummary[]>(`/claims?limit=200${status ? `&status=${status}` : ""}`),
  getClaim: (id: string) => request<ClaimDetail>(`/claims/${encodeURIComponent(id)}`),
  createClaim: (text: string) => post<ClaimDetail>("/claims", { text, channel: "web" }),
  analyzeClaim: (id: string) => post<ClaimDetail>(`/claims/${encodeURIComponent(id)}/analyze`),
  reviewClaim: (id: string, body: ReviewRequest) =>
    post<ClaimDetail>(`/claims/${encodeURIComponent(id)}/review`, body),
  metrics: () => request<Metrics>("/metrics"),
};
