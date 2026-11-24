# Policy documents (synthetic)

These are **invented** documents for the ClaimPilot demo. They are loosely modelled
on the *structure* of Ontario auto insurance, which has standard coverages such as
Direct Compensation, Accident Benefits, Collision and Comprehensive. They are not
any insurer's real wording.

| File | Code | What it is |
|---|---|---|
| `cp_standard_auto_v1.md` | `CP-AUTO` | The base auto policy (coverages, exclusions, duties) |
| `cp_endorsements_v1.md` | `CP-END` | Optional add-ons (rental car, depreciation waiver, ...) |
| `cp_claims_guidelines_v1.md` | `CP-GUIDE` | Internal claims handling guidelines |

**Reference:** Ontario's real standard policy is the *Ontario Automobile Policy
(OAP 1)*, published by the Financial Services Regulatory Authority of Ontario
(FSRA). It was used only as a mental model for which topics exist. No wording was
copied from it.

## Format (the ingester relies on it)
```
---
name: CP-AUTO        # short code used in citations, unique per document
version: 2026.1      # bump when the wording changes materially
title: ...
---
## Section 7.2 Collision or Upset Coverage
text...
```
Each `## Section <id> <title>` heading starts one chunk. Citations look like
`CP-AUTO 7.2`. Text before the first section heading (the disclaimer) is not
indexed.

To load or update the documents: `python -m scripts.ingest_policies` (see
`backend/scripts.md`). Re-running only re-embeds sections whose text changed.
