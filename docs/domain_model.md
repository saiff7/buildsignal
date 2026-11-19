# Domain model

## Core idea

A **planned activity** is only administratively ready when the records it depends on — in other systems — are present, connected, consistent and current. BuildSignal models those dependencies explicitly.

```
Project ─┬─ WorkArea
         ├─ TradePartner ──< User (trade foremen)
         ├─ RequirementProfile (per trade: submittal? material? inspection? owner? partner? area?)
         ├─ IdMapping (documented cross-system identifiers)
         └─ Activity ─┬─ owner → User, trade_partner → TradePartner, work_area → WorkArea
                      ├─< ActivityDependency >─ Activity   (predecessor → successor, FS/SS/FF/SF)
                      ├─< ActivityRfi >─ Rfi
                      ├─< ActivitySubmittal >─ Submittal
                      ├─< ActivityMaterial >─ Material ──< Delivery
                      ├─< ActivityInspection >─ Inspection → WorkArea
                      ├─< Finding ──< FindingEvidence → SourceRecord
                      │      └──< ReviewAction
                      └─< ActivityAssessment >─ AssessmentRun
```

## Provenance model

```
SourceFile (sha256, original/stored name, source system, counts, header mapping)
  └─< SourceRecord (external_id, record type, row / JSON pointer, raw payload, normalised payload,
                    field map, payload sha256, source revision, source timestamp, apply status)
        ├─< DeclaredReference (from record → to type/value, field)   — what the source *claimed*
        │      └─ UnresolvedReference (NOT_FOUND | AMBIGUOUS + candidates)
        └─ canonical record.source_record_id  — the applied version
```

- Canonical tables hold the **current** version; every received version stays in `source_records` with an `apply_status` of APPLIED, SUPERSEDED, UNCHANGED, CONFLICT or STALE.
- Links between canonical records are **derived** from declared references by the resolver, so they can be rebuilt at any time and are independent of import order.
- Each link records `match_method` (`EXACT_ID`, `PROJECT_MAPPING`, `EXTERNAL_REFERENCE`), `confidence` and `relationship_source` (system, row, field) — the answer to "how was this relationship established, and how reliable is it?"

## Who declares which relationship

| Source system (fictional exports) | Declares |
|---|---|
| Schedule export (activities) | work area, trade partner, owner, constraint RFIs |
| Schedule export (logic ties) | predecessor → successor |
| RFI log | related activities |
| Submittal log | related activities |
| Procurement | related activities; submittal + revision the order was released against |
| Logistics tracker | material (by code, documented alias or PO number) |
| QA/QC log | work area; related activities (by activity ID or schedule ID) |

## Status vocabularies

| Entity | Canonical statuses |
|---|---|
| Activity | NOT_STARTED, IN_PROGRESS, COMPLETE |
| RFI | OPEN, ANSWERED, CLOSED, VOID |
| Submittal | NOT_SUBMITTED, SUBMITTED, UNDER_REVIEW, APPROVED, APPROVED_AS_NOTED, REVISE_RESUBMIT, REJECTED, UNKNOWN |
| Delivery | SCHEDULED, IN_TRANSIT, PARTIAL, DELIVERED, CANCELLED, UNKNOWN |
| Inspection | NOT_SCHEDULED, SCHEDULED, COMPLETED, INCOMPLETE, CANCELLED; result PASS, FAIL, PARTIAL, UNKNOWN |
| Trade partner | ACTIVE, INACTIVE |
| Finding (workflow) | OPEN, ACKNOWLEDGED, IN_PROGRESS, RESOLVED, DISMISSED, REOPENED |
| Readiness | BLOCKED, NEEDS_REVIEW, AT_RISK, READY (null = completed, not assessed) |

Synonyms are listed in `backend/app/services/normalization/normalizers.py`.

## The demo project

**Harbor Point Commercial Tower (HPT-001)** — fictional 14-storey office tower with a retail podium on a fictional Boston-area waterfront site. 8 trade partners (one inactive), 12 simulated users, 8 work areas, 30 activities (4 complete), 15 RFIs, 12 submittals, 15 materials, 15 deliveries, 10 inspections, 25 dependencies, imported from 10 source files in 8 fictional systems. Its intentional defects are listed in `backend/seed_data/ground_truth.json`.

The central story is **ACT-104 — Level 4 mechanical equipment installation (AHU-4A/4B)**: RFI-042 is open and explicitly blocking, SUB-019 is still under review, and DEL-007 (found through a documented logistics alias `AHU-4AB → MAT-007`) is expected seven days after the material's required-on-site date. Three separate findings, one BLOCKED classification, and its successor ACT-106 is AT_RISK because its predecessor is blocked. ACT-107, ACT-108, ACT-109, ACT-115, ACT-129 and ACT-130 show that the engine does not simply block everything.
