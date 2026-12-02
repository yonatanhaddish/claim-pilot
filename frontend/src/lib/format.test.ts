import type { ClaimExtraction } from "./api";
import {
  changedFields,
  displayName,
  flagLabel,
  formatValue,
  fromFormValue,
  toFormValue,
} from "./format";

const field = <T>(value: T | null) => ({
  value,
  confidence: 0.9,
  evidence: value === null ? null : "quote",
});

const FIELDS = {
  incident_type: field("rear_end"),
  date_of_loss: field("2026-11-20"),
  time_of_loss: field("17:30:00"),
  location: field("King St W, Toronto"),
  vehicle: field({ year: 2019, make: "Honda", model: "Civic" }),
  damage_description: field("Rear bumper cracked"),
  estimated_repair_cost: field(null),
  injuries_reported: field(false),
  police_report: field(true),
  other_party_involved: field(true),
  missing_information: ["estimated_repair_cost"],
} as ClaimExtraction;

describe("formatValue", () => {
  it("formats each kind of value for display", () => {
    expect(formatValue("incident_type", "rear_end")).toBe("Rear end");
    expect(formatValue("vehicle", { year: 2019, make: "Honda", model: null })).toBe("2019 Honda");
    expect(formatValue("estimated_repair_cost", 4200)).toBe("$4,200.00");
    expect(formatValue("injuries_reported", false)).toBe("No");
    expect(formatValue("time_of_loss", "17:30:00")).toBe("17:30");
    expect(formatValue("location", null)).toBe("Not stated");
  });
});

describe("flagLabel", () => {
  it("reads as a to-do, not as a result", () => {
    expect(flagLabel("verify:policy_found")).toBe("Verify: policy found");
    expect(flagLabel("senior_review:repair_estimate")).toBe("Senior review: repair estimate");
  });
});

describe("form round trip", () => {
  it("converts form text back to typed values", () => {
    expect(fromFormValue("estimated_repair_cost", "$4,200")).toBe(4200);
    expect(fromFormValue("police_report", "no")).toBe(false);
    expect(fromFormValue("location", "  ")).toBeNull();
    expect(fromFormValue("vehicle", { year: "2020", make: "Kia", model: "" })).toEqual({
      year: 2020,
      make: "Kia",
      model: null,
    });
    expect(fromFormValue("vehicle", { year: "", make: "", model: "" })).toBeNull();
  });

  it("rejects input that isn't a number where one is needed", () => {
    expect(() => fromFormValue("estimated_repair_cost", "about 4k")).toThrow(/number/);
    expect(() => fromFormValue("vehicle", { year: "20.5", make: "", model: "" })).toThrow();
  });

  it("an unchanged form produces no edits", () => {
    const form = Object.fromEntries(
      Object.entries(FIELDS)
        .filter(([name]) => name !== "missing_information")
        .map(([name, f]) => [name, toFormValue(name as never, (f as { value: unknown }).value)]),
    );
    expect(changedFields(FIELDS, form)).toEqual({});
  });

  it("only changed fields are sent", () => {
    const edits = changedFields(FIELDS, {
      date_of_loss: "2026-11-21",
      location: "King St W, Toronto",
      estimated_repair_cost: "3500",
    });
    expect(edits).toEqual({ date_of_loss: "2026-11-21", estimated_repair_cost: 3500 });
  });

  it("works when the AI produced no extraction at all", () => {
    expect(changedFields(null, { incident_type: "theft" })).toEqual({ incident_type: "theft" });
  });
});

describe("displayName", () => {
  it("turns the part before @ into a readable name", () => {
    expect(displayName("jordan.rivera@example.com")).toBe("Jordan Rivera");
    expect(displayName("supervisor@claimpilot.demo")).toBe("Supervisor");
    expect(displayName("sam_tran-2@x.ca")).toBe("Sam Tran 2");
  });

  it("falls back when there is no email", () => {
    expect(displayName(null)).toBe("Signed in");
    expect(displayName("")).toBe("Signed in");
  });
});
