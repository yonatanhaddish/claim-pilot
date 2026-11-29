"use client";

/**
 * The AI's extracted fields: value, confidence and a link to the evidence.
 * "Correct fields" switches to a form; saving sends ONLY the changed fields
 * (POST /claims/{id}/review, action "edit"). The backend stores them as a new
 * version, keeps the AI draft, re-runs the rules and writes the audit log.
 */
import { useState } from "react";

import { ConfidenceBadge } from "@/components/badges";
import type { ClaimDetail, ClaimExtraction, FieldName } from "@/lib/api";
import type { Span } from "@/lib/evidence";
import {
  ADJUSTER_EVIDENCE,
  BOOLEAN_FIELDS,
  FIELD_LABELS,
  FIELD_ORDER,
  INCIDENT_TYPES,
  changedFields,
  formatValue,
  humanize,
  toFormValue,
  type FormValue,
  type VehicleForm,
} from "@/lib/format";

const input = "w-full rounded-md border border-slate-300 bg-white px-2 py-1.5 text-sm";

function FieldInput({
  name,
  value,
  onChange,
}: {
  name: FieldName;
  value: FormValue;
  onChange: (value: FormValue) => void;
}) {
  const id = `edit-${name}`;
  if (name === "vehicle") {
    const v = value as VehicleForm;
    return (
      <fieldset className="grid grid-cols-3 gap-2">
        <legend className="sr-only">{FIELD_LABELS.vehicle}</legend>
        {(["year", "make", "model"] as const).map((part) => (
          <input
            key={part}
            aria-label={`Vehicle ${part}`}
            placeholder={humanize(part)}
            inputMode={part === "year" ? "numeric" : undefined}
            value={v[part]}
            onChange={(e) => onChange({ ...v, [part]: e.target.value })}
            className={input}
          />
        ))}
      </fieldset>
    );
  }
  const text = value as string;
  const common = { id, value: text, className: input };
  if (name === "incident_type") {
    return (
      <select {...common} onChange={(e) => onChange(e.target.value)}>
        <option value="">Not stated</option>
        {INCIDENT_TYPES.map((t) => (
          <option key={t} value={t}>
            {humanize(t)}
          </option>
        ))}
      </select>
    );
  }
  if (BOOLEAN_FIELDS.includes(name)) {
    return (
      <select {...common} onChange={(e) => onChange(e.target.value)}>
        <option value="">Not stated</option>
        <option value="yes">Yes</option>
        <option value="no">No</option>
      </select>
    );
  }
  if (name === "damage_description" || name === "location") {
    return <textarea {...common} rows={2} onChange={(e) => onChange(e.target.value)} />;
  }
  const type = name === "date_of_loss" ? "date" : name === "time_of_loss" ? "time" : "text";
  return (
    <input
      {...common}
      type={type}
      inputMode={name === "estimated_repair_cost" ? "decimal" : undefined}
      onChange={(e) => onChange(e.target.value)}
    />
  );
}

export function FieldsPanel({
  claim,
  spans,
  activeField,
  onSelect,
  canEdit,
  onSave,
}: {
  claim: ClaimDetail;
  spans: Partial<Record<FieldName, Span>>;
  activeField: FieldName | null;
  onSelect: (field: FieldName) => void;
  canEdit: boolean;
  onSave: (fieldEdits: Record<string, unknown>, note: string) => Promise<void>;
}) {
  const fields = (claim.extraction?.fields ?? null) as ClaimExtraction | null;
  const [editing, setEditing] = useState(false);
  const [form, setForm] = useState<Partial<Record<FieldName, FormValue>>>({});
  const [note, setNote] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  function startEditing() {
    setForm(
      Object.fromEntries(
        FIELD_ORDER.map((name) => [name, toFormValue(name, fields?.[name]?.value ?? null)]),
      ),
    );
    setNote("");
    setError(null);
    setEditing(true);
  }

  async function save(event: React.FormEvent) {
    event.preventDefault();
    let edits: Record<string, unknown>;
    try {
      edits = changedFields(fields, form);
    } catch (e) {
      setError((e as Error).message);
      return;
    }
    // No field changed but a note was written: that's saved as a note on its own.
    if (Object.keys(edits).length === 0 && !note.trim()) {
      setError("Nothing changed. Correct a field or write a note.");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      await onSave(edits, note.trim());
      setEditing(false);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <section
      aria-labelledby="fields-heading"
      className="rounded-lg border border-slate-200 bg-white p-4"
    >
      <div className="flex items-center justify-between gap-2">
        <h2 id="fields-heading" className="font-semibold">
          Extracted fields
        </h2>
        {canEdit && !editing && (
          <button
            type="button"
            onClick={startEditing}
            className="rounded-md border border-slate-300 px-3 py-1 text-sm font-medium hover:bg-slate-50"
          >
            Correct fields
          </button>
        )}
      </div>
      {claim.extraction?.edited_by_adjuster && (
        <p className="mt-1 text-xs text-slate-500">
          Includes corrections by an adjuster. The original AI draft is kept in the history.
        </p>
      )}
      {!fields && (
        <p className="mt-2 text-sm text-amber-900">
          The AI could not produce fields for this claim. Enter them by hand with “Correct fields”.
        </p>
      )}

      {editing ? (
        <form onSubmit={save} className="mt-3 space-y-3">
          {FIELD_ORDER.map((name) => (
            <div key={name}>
              <label htmlFor={`edit-${name}`} className="block text-xs font-medium text-slate-600">
                {FIELD_LABELS[name]}
              </label>
              <FieldInput
                name={name}
                value={form[name] ?? ""}
                onChange={(value) => setForm((prev) => ({ ...prev, [name]: value }))}
              />
            </div>
          ))}
          <div>
            <label htmlFor="edit-note" className="block text-xs font-medium text-slate-600">
              Note for the history (optional; can be saved on its own)
            </label>
            <textarea
              id="edit-note"
              rows={2}
              maxLength={2000}
              value={note}
              onChange={(e) => setNote(e.target.value)}
              className={input}
            />
          </div>
          {error && (
            <p role="alert" className="rounded-md bg-red-50 px-3 py-2 text-sm text-red-800">
              {error}
            </p>
          )}
          <div className="flex gap-2">
            <button
              type="submit"
              disabled={busy}
              className="rounded-md bg-blue-700 px-3 py-1.5 text-sm font-semibold text-white hover:bg-blue-800 disabled:opacity-60"
            >
              {busy ? "Saving…" : "Save corrections"}
            </button>
            <button
              type="button"
              disabled={busy}
              onClick={() => setEditing(false)}
              className="rounded-md border border-slate-300 px-3 py-1.5 text-sm font-medium hover:bg-slate-50"
            >
              Cancel
            </button>
          </div>
        </form>
      ) : (
        <dl className="mt-3 divide-y divide-slate-100">
          {FIELD_ORDER.map((name) => {
            const f = fields?.[name];
            const value = f?.value ?? null;
            const byAdjuster = f?.evidence === ADJUSTER_EVIDENCE;
            const located = spans[name] !== undefined;
            const active = activeField === name;
            return (
              <div
                key={name}
                id={`field-${name}`}
                className={`grid grid-cols-[9rem_1fr] gap-x-3 gap-y-1 py-2 ${
                  active ? "-mx-2 rounded-md bg-blue-50 px-2" : ""
                }`}
              >
                <dt className="text-sm text-slate-600">{FIELD_LABELS[name]}</dt>
                <dd className="text-sm">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className={value === null ? "text-slate-400" : "font-medium"}>
                      {formatValue(name, value)}
                    </span>
                    {value !== null && f && !byAdjuster && (
                      <ConfidenceBadge confidence={f.confidence} />
                    )}
                    {byAdjuster && (
                      <span className="rounded-full bg-violet-50 px-2 py-0.5 text-xs font-medium text-violet-800 ring-1 ring-inset ring-violet-200">
                        Entered by adjuster
                      </span>
                    )}
                  </div>
                  {value !== null &&
                    !byAdjuster &&
                    (located ? (
                      <button
                        type="button"
                        onClick={() => onSelect(name)}
                        aria-pressed={active}
                        className="mt-0.5 text-left text-xs text-blue-700 hover:underline"
                      >
                        Evidence: “{f?.evidence}”
                      </button>
                    ) : (
                      <p className="mt-0.5 text-xs text-amber-800">
                        Evidence “{f?.evidence}” not found in the text. Check this value.
                      </p>
                    ))}
                </dd>
              </div>
            );
          })}
        </dl>
      )}

      {fields && fields.missing_information.length > 0 && !editing && (
        <div className="mt-3 rounded-md bg-slate-50 p-3">
          <h3 className="text-xs font-semibold uppercase text-slate-600">Missing information</h3>
          <ul className="mt-1 list-disc pl-5 text-sm">
            {fields.missing_information.map((m) => (
              <li key={m}>{FIELD_LABELS[m as FieldName] ?? humanize(m)}</li>
            ))}
          </ul>
        </div>
      )}
    </section>
  );
}
