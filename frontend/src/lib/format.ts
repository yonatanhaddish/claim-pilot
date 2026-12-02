/**
 * Labels and formatting shared by the pages, plus turning form inputs back
 * into the typed values the review API expects.
 */
import type { ClaimExtraction, ClaimStatus, FieldName } from "./api";

/** Below this confidence a field gets an amber "check this" badge. */
export const LOW_CONFIDENCE = 0.7;

/** Evidence the backend stores when an adjuster typed the value in (app/claims.py). */
export const ADJUSTER_EVIDENCE = "[entered by adjuster]";

export const FIELD_ORDER: FieldName[] = [
  "incident_type",
  "date_of_loss",
  "time_of_loss",
  "location",
  "vehicle",
  "damage_description",
  "estimated_repair_cost",
  "injuries_reported",
  "police_report",
  "other_party_involved",
];

export const FIELD_LABELS: Record<FieldName, string> = {
  incident_type: "Incident type",
  date_of_loss: "Date of loss",
  time_of_loss: "Time of loss",
  location: "Location",
  vehicle: "Vehicle",
  damage_description: "Damage",
  estimated_repair_cost: "Estimated repair cost",
  injuries_reported: "Injuries reported",
  police_report: "Police report",
  other_party_involved: "Other party involved",
};

export const INCIDENT_TYPES = [
  "rear_end",
  "side_impact",
  "single_vehicle",
  "theft",
  "vandalism",
  "weather",
  "other",
] as const;

export const BOOLEAN_FIELDS: FieldName[] = [
  "injuries_reported",
  "police_report",
  "other_party_involved",
];

export const STATUS_LABELS: Record<ClaimStatus, string> = {
  new: "New",
  analyzed: "AI draft ready",
  needs_manual_review: "Needs manual review",
  in_review: "In review",
  approved: "Approved",
};

export const ACTION_LABELS: Record<string, string> = {
  priority_handling: "Priority handling",
  senior_review: "Senior review",
  verify: "Verify",
};

export function humanize(value: string): string {
  const text = value.replace(/_/g, " ");
  return text.charAt(0).toUpperCase() + text.slice(1);
}

/** "verify:policy_found" (as stored in the audit log) → "Verify: policy found". */
export function flagLabel(flag: string): string {
  const [action, rule] = flag.includes(":") ? flag.split(":", 2) : ["verify", flag];
  return `${ACTION_LABELS[action] ?? humanize(action)}: ${humanize(rule).toLowerCase()}`;
}

type Vehicle = { year: number | null; make: string | null; model: string | null };

/** A field's value as display text ("Not stated" for null). */
export function formatValue(field: FieldName, value: unknown): string {
  if (value === null || value === undefined) return "Not stated";
  if (typeof value === "boolean") return value ? "Yes" : "No";
  if (field === "vehicle") {
    const v = value as Vehicle;
    const parts = [v.year, v.make, v.model].filter((x) => x !== null && x !== "");
    return parts.join(" ") || "Not stated";
  }
  if (field === "estimated_repair_cost" && typeof value === "number") {
    return new Intl.NumberFormat("en-CA", { style: "currency", currency: "CAD" }).format(value);
  }
  if (field === "incident_type" && typeof value === "string") return humanize(value);
  if (field === "time_of_loss" && typeof value === "string") return value.slice(0, 5);
  return String(value);
}

export function formatDateTime(iso: string): string {
  return new Date(iso).toLocaleString("en-CA", { dateStyle: "medium", timeStyle: "short" });
}

/** Small amounts (fractions of a cent) keep 5 decimals, so they don't show as $0.00. */
export function formatUsd(value: number): string {
  return `$${value.toFixed(value < 0.01 ? 5 : 2)}`;
}

/** Form state for one field: always strings, like HTML inputs. */
export type VehicleForm = { year: string; make: string; model: string };
export type FormValue = string | VehicleForm;

/** The current value of a field, as form text. */
export function toFormValue(field: FieldName, value: unknown): FormValue {
  if (field === "vehicle") {
    const v = (value ?? { year: null, make: null, model: null }) as Vehicle;
    return { year: v.year?.toString() ?? "", make: v.make ?? "", model: v.model ?? "" };
  }
  if (value === null || value === undefined) return "";
  if (typeof value === "boolean") return value ? "yes" : "no";
  if (field === "time_of_loss") return String(value).slice(0, 5);
  return String(value);
}

/**
 * Form text → the value to send in field_edits (null = "not stated").
 * Throws an Error with a readable message for input that can't be converted;
 * the backend validates again anyway.
 */
export function fromFormValue(field: FieldName, form: FormValue): unknown {
  if (field === "vehicle") {
    const v = form as VehicleForm;
    if (!v.year.trim() && !v.make.trim() && !v.model.trim()) return null;
    const year = v.year.trim() ? Number(v.year) : null;
    if (year !== null && !Number.isInteger(year)) {
      throw new Error("Vehicle year must be a whole number");
    }
    return { year, make: v.make.trim() || null, model: v.model.trim() || null };
  }
  const text = (form as string).trim();
  if (text === "") return null;
  if (BOOLEAN_FIELDS.includes(field)) return text === "yes";
  if (field === "estimated_repair_cost") {
    const amount = Number(text.replace(/[$,\s]/g, ""));
    if (!Number.isFinite(amount) || amount < 0) throw new Error("Repair cost must be a number");
    return amount;
  }
  return text;
}

/** Only the fields whose value actually changed, ready for field_edits. */
export function changedFields(
  fields: ClaimExtraction | null,
  form: Partial<Record<FieldName, FormValue>>,
): Record<string, unknown> {
  const edits: Record<string, unknown> = {};
  for (const name of FIELD_ORDER) {
    const value = form[name];
    if (value === undefined) continue;
    const next = fromFormValue(name, value);
    const current = fromFormValue(name, toFormValue(name, fields?.[name]?.value ?? null));
    if (JSON.stringify(next) !== JSON.stringify(current)) edits[name] = next;
  }
  return edits;
}

/** "jordan.rivera@x.com" → "Jordan Rivera"; "supervisor@…" → "Supervisor". */
export function displayName(email: string | null): string {
  const local = (email ?? "").split("@")[0];
  if (!local) return "Signed in";
  return local
    .split(/[._-]+/)
    .filter(Boolean)
    .map((part) => part.charAt(0).toUpperCase() + part.slice(1))
    .join(" ");
}
