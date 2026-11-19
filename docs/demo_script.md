# Demo script (about 10 minutes)

Setup: `make reset-demo && make serve`, then open http://127.0.0.1:8000. In the top bar, select the simulated user **Lena Sorensen — Project Engineer**.

## 1. Frame it (30 s)

"A schedule says what's planned. BuildSignal checks whether the records behind each planned activity — RFIs, submittals, deliveries, inspections, owners, logic ties — are complete, connected and consistent. All data is fictional." Point to the disclaimer.

## 2. Overview (1 min)

- 26 activities in the 3-week lookahead from Nov 16, 2026: **5 blocked, 10 need review, 5 at risk, 6 with all checks satisfied**.
- Findings by category and by responsible company; source completeness; 100% evidence coverage.
- Click the **Blocked** bar to open the filtered lookahead.

## 3. Lookahead (1 min)

Group by date, then by **Responsible company**. Note ACT-129 (survey control) is READY even with no records, because its requirement profile (General Conditions) explicitly requires none, while ACT-128 (Elevator) needs review because *no* profile exists. Open **ACT-104**.

## 4. ACT-104: the core story (2 min)

- **Why this classification**: BLOCKED — 1 blocking, 2 warnings:
  1. RFI-042 is open and marked as blocking work.
  2. SUB-019 rev 1 is still under review.
  3. DEL-007 is expected 7 days after MAT-007's required-on-site date.
- Requirement profile MECHANICAL: submittal ✓, material ✓, inspection not required.
- **Relationship map**: Activity → RFI-042 → SUB-019 → MAT-007 / DEL-007 → findings.
- Linked records show *how* each link was made. DEL-007 came from the logistics tracker as `AHU-4AB`, matched through a **documented project mapping**, not a guess.
- **Successors**: ACT-106 is AT_RISK because its predecessor is blocked.
- **Assessment history**: classification by run.

## 5. Evidence and review (2 min)

Open the RFI-042 finding.

- Evidence quotes the exact source values `"Open"` and `"Yes"` from `rfi_log_export.csv` row 8, with external ID, revision and SHA-256.
- Rule `RFI_BLOCKING_OPEN` v1 is a locked safety rule.
- Review history shows the seeded assignment to Jamal Reyes.
- Add a note, then try **Resolve**: the panel explains that resolving records follow-up only. The activity stays BLOCKED until the RFI log changes; if it hasn't changed by the next recalculation, the finding reopens automatically.
- Optional: **Explain this finding** (local model if running; template otherwise). Source evidence stays authoritative.
- Switch the user to **Sam Delgado (Trade Foreman)**: review controls disappear, and the API would return 403 anyway.

## 6. A clean activity (30 s)

Open **ACT-107** (L2 electrical rough-in): all checks satisfied — approved submittal, delivered material, closed RFI. BuildSignal is not "block everything".

## 7. Integration and data quality (1.5 min)

*Data Quality*:

- Seven dimensions scored separately (completeness 91.4%, referential integrity 95.2%, …).
- *Integration exceptions*: **DEL-013 references PO-4471, which MAT-012 and MAT-013 share**, so BuildSignal refused to link it; SUB-024 rev 1 is Approved in the submittal log but Revise & Resubmit in the design-review portal; INS-008 has a timestamp in the future; RFI-050 points to non-existent ACT-199.
- *Relationship reliability*: exact-ID vs external-reference links with confidence.

## 8. Imports (1 min)

*Data Sources*: download the RFI template, upload a small CSV with one valid row and one bad row (blank subject, bad date) → preview shows the column mapping, NEW / REJECTED outcomes and reasons → confirm → readiness recalculates. Upload the same file again: "already imported", nothing changes.

## 9. Governance (1 min)

- *Rules & Configuration*: 52 rules, locked rules, versioned editor (Victor Lindqvist, BSA, can edit; Lena cannot).
- *Evaluations*: 71/71 golden scenarios, 25/25 critical, **0 false clears**; seed matches ground truth; AI reported separately.
- *Audit & Operations*: **Verify audit chain** → intact; expand an event payload.

## Close (20 s)

"Python validates the data. SQL preserves the relationships. Rules identify exceptions. AI assists with unstructured notes. Evidence explains every finding. Humans retain control."
