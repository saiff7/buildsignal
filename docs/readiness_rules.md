# Readiness rules

BuildSignal's readiness engine (`backend/app/services/readiness_engine`) is deterministic Python. It never uses a language model to decide anything. Every rule is a pure function of a read-only snapshot of one project's records plus that rule's **versioned configuration**.

These are **administrative record checks**. They say whether supporting records are present, connected, consistent and current. They do not determine physical jobsite conditions, safety, or whether work may start.

## Classification

Each rule has a configurable **severity** (`CRITICAL`, `HIGH`, `MEDIUM`, `LOW`) for prioritisation and a configurable **classification effect**:

| Effect | Contributes | Meaning |
|---|---|---|
| `BLOCKING` | `BLOCKED` | An explicitly configured hard prerequisite is unresolved |
| `REVIEW` | `NEEDS_REVIEW` | Important information is missing, ambiguous, conflicting or unverifiable |
| `WARNING` | `AT_RISK` | Records are identifiable, but warnings require attention |
| `INFORMATIONAL` | — | Recorded for monitoring; never changes the classification |

**Precedence:** `BLOCKED` if any active finding is BLOCKING; otherwise `NEEDS_REVIEW` if any is REVIEW; otherwise `AT_RISK` if any is WARNING; otherwise `READY`.

`READY` therefore means: *all configured administrative prerequisites are documented and no blocking, review or warning findings remain.* It is shown in the UI as "Checks satisfied", never as permission to start.

Completed activities are not assessed (classification `null`).

### Fail-closed guarantees

- **Requirements are explicit.** Per-trade *requirement profiles* state whether an activity needs a submittal, material, inspection, owner, trade partner and work area. Missing required records raise `*_REQUIRED_MISSING` (REVIEW).
- **No profile is not "nothing required".** An activity whose trade has no profile raises `REQUIREMENT_PROFILE_MISSING` (REVIEW). Base requirements (owner, trade partner, work area) default to required when no profile exists.
- **Unknown is never approved.** Unrecognised submittal, delivery and inspection-result values normalise to `UNKNOWN` and raise REVIEW findings. "Approved as noted" is *not* approval unless configuration explicitly says so (`SUBMITTAL_APPROVED_AS_NOTED.interpretation = APPROVED`).
- **Ambiguity is never resolved by guessing.** A reference that matches several records creates no link and raises `AMBIGUOUS_REFERENCE`.
- **Locked rules** (🔒 below) cannot be disabled and their effect cannot be lowered below the default, so a configuration change can never silently clear a hard-blocking or review condition.
- **Human workflow never changes classification.** Acknowledging, resolving or dismissing a finding records follow-up only. If the condition is still present at the next recalculation, a RESOLVED finding is automatically REOPENED.

## Engine phases

1. **Primary rules**: every enabled rule runs over the snapshot.
2. **Classification**: effects are combined per activity.
3. **Post rule**: `PREDECESSOR_BLOCKED` adds a WARNING to successors whose finish-to-start predecessor is classified BLOCKED; the activities are then reclassified.
4. **Workflow rule**: `FINDING_OWNER_UNASSIGNED` (INFORMATIONAL) flags activities whose CRITICAL/HIGH blocking or review findings have stayed unassigned longer than `threshold_hours` (wall-clock time since detection).
5. **Persistence**: findings are matched by a fingerprint `SHA256(project | rule | activity | subject)`. New conditions create OPEN findings; persisting ones are updated (`last_detected_at`, rule version, evidence); conditions no longer detected get `condition_active = false`, and if their workflow status was open they are RESOLVED by the system with an explanatory review action.
6. **History**: an `activity_assessments` row per assessed activity per run stores the classification and reasoning (findings, rule versions, requirement profile, linked-record counts). Earlier assessments are never overwritten, so the UI can explain why a classification changed.
7. **Data-quality snapshot** for the trend chart, plus an `ASSESSMENT_RUN` audit event.

Recalculation runs after every import commit, rule-configuration change and requirement-profile change.

## Record attachment

Activity-level rules attach to the activity. Record-level rules (revision conflicts, timestamps, stale records, missing provenance, invalid dates) attach to every **assessable** activity linked to the record, or to the project when the record has no assessable link (for example an RFI whose related activity does not exist).

## Evidence

Every finding stores evidence items:

| Type | Content |
|---|---|
| `SOURCE_FIELD` | The exact original value of a field (from the stored raw payload), with file, row/JSON pointer, header and payload hash |
| `ABSENCE` | The source record that should carry a value, with the empty value quoted |
| `RELATIONSHIP` | The source record and field that declared a relationship, with match method and confidence |
| `CONFIGURATION` | The requirement profile or rule parameter that made the condition a finding |
| `MISSING_PROVENANCE` | An explicit statement that the record cannot be traced to a source (never an invented source) |

## Rule catalogue

<!-- GENERATED: rule catalogue (scripts/generate_docs.py) -->

52 rules. 🔒 = locked safety rule (cannot be disabled; effect cannot be lowered).

### Rfi

| Code | Checks | Default severity | Default effect | Parameters |
|---|---|---|---|---|
| `RFI_BLOCKING_OPEN` 🔒 | A linked RFI is explicitly marked as blocking work and its status is still open. | CRITICAL | BLOCKING | `open_statuses=['OPEN']` |
| `RFI_NO_LINKED_ACTIVITY` | An RFI has no valid relationship to any schedule activity. | MEDIUM | INFORMATIONAL | — |
| `RFI_NO_RESPONSIBLE_PARTY` | A linked open RFI does not name a responsible party (ball-in-court). | MEDIUM | REVIEW | `open_statuses=['OPEN']` |
| `RFI_OVERDUE` | A linked open RFI has a due date earlier than the reference date. | HIGH | WARNING | `open_statuses=['OPEN']`, `grace_days=0` |
| `RFI_STATUS_CONFLICT` 🔒 | Two imported versions of the same RFI with the same revision report different statuses. | HIGH | REVIEW | — |

### Submittal

| Code | Checks | Default severity | Default effect | Parameters |
|---|---|---|---|---|
| `SUBMITTAL_APPROVED_AS_NOTED` | 'Approved as noted' is not treated as an ordinary approval unless configuration explicitly says so. | MEDIUM | REVIEW | `interpretation=REVIEW` |
| `SUBMITTAL_AWAITING_REVIEW` | A linked submittal has not yet been returned with an approval. | HIGH | WARNING | `pending_statuses=['NOT_SUBMITTED', 'SUBMITTED', 'UNDER_REVIEW']` |
| `SUBMITTAL_LATE_FOR_NEED_DATE` | A pending submittal's required approval date falls after the activity's planned start (less lead time). | MEDIUM | WARNING | `review_lead_days=0` |
| `SUBMITTAL_NO_REVIEWER` | A linked submittal awaiting review does not name a responsible reviewer. | MEDIUM | REVIEW | — |
| `SUBMITTAL_REJECTED` 🔒 | A linked submittal was returned as rejected. | CRITICAL | BLOCKING | — |
| `SUBMITTAL_REQUIRED_MISSING` 🔒 | The activity's requirement profile requires a submittal but none is linked. | HIGH | REVIEW | — |
| `SUBMITTAL_REVISE_RESUBMIT` 🔒 | A linked submittal was returned 'revise and resubmit'. | HIGH | BLOCKING | — |
| `SUBMITTAL_REVISION_MISMATCH` | A linked material order references a submittal revision that differs from the current submittal revision. | MEDIUM | REVIEW | — |
| `SUBMITTAL_STATUS_UNKNOWN` 🔒 | A linked submittal has a status outside the configured vocabulary. | HIGH | REVIEW | — |

### Material

| Code | Checks | Default severity | Default effect | Parameters |
|---|---|---|---|---|
| `DELIVERY_DATE_CONFLICT` | Delivery records sharing a shipment reference report different expected dates. | HIGH | REVIEW | — |
| `DELIVERY_LATE` | An undelivered shipment is expected after the material's required-on-site date or the activity start. | HIGH | WARNING | `buffer_days=0` |
| `DELIVERY_PARTIAL` | A delivery for a linked material is recorded as partial. | MEDIUM | WARNING | — |
| `DELIVERY_QUANTITY_SHORT` | All deliveries are complete but the quantity received is below the ordered quantity. | MEDIUM | WARNING | — |
| `DELIVERY_STATUS_UNKNOWN` 🔒 | A delivery's status is unrecognised, or an undelivered shipment has no expected date. | HIGH | REVIEW | — |
| `MATERIAL_NO_DELIVERY` | A linked material has no (non-cancelled) delivery record. | HIGH | REVIEW | — |
| `MATERIAL_REQUIRED_MISSING` 🔒 | The activity's requirement profile requires material records but none are linked. | HIGH | REVIEW | — |

### Inspection

| Code | Checks | Default severity | Default effect | Parameters |
|---|---|---|---|---|
| `INSPECTION_FAILED` 🔒 | A linked inspection result is FAIL. | CRITICAL | BLOCKING | — |
| `INSPECTION_INCOMPLETE` | A linked inspection is incomplete, partially passed, or its scheduled date has passed without completion. | MEDIUM | WARNING | — |
| `INSPECTION_NOT_SCHEDULED` | A linked inspection that is not complete has no scheduled date. | HIGH | WARNING | — |
| `INSPECTION_REQUIRED_MISSING` 🔒 | The activity's requirement profile requires an inspection but none is linked. | HIGH | REVIEW | — |
| `INSPECTION_RESULT_UNKNOWN` 🔒 | A linked inspection is complete but its result is missing or unrecognised. | HIGH | REVIEW | — |

### Ownership

| Code | Checks | Default severity | Default effect | Parameters |
|---|---|---|---|---|
| `FINDING_OWNER_UNASSIGNED` | A CRITICAL/HIGH blocking or review finding has remained open without an assigned action owner longer than the configured threshold (wall-clock hours since detection). *(phase: workflow)* | LOW | INFORMATIONAL | `threshold_hours=48` |
| `OWNER_MISSING` | No responsible owner is supplied for the activity. | HIGH | REVIEW | — |
| `OWNER_UNRESOLVED` | The owner named on the activity does not match any project user. | HIGH | REVIEW | — |
| `TRADE_PARTNER_INACTIVE` | The activity's trade partner is not active in the project directory. | HIGH | REVIEW | — |
| `TRADE_PARTNER_MISSING` | No responsible trade partner is supplied for the activity. | MEDIUM | REVIEW | — |

### Dependency

| Code | Checks | Default severity | Default effect | Parameters |
|---|---|---|---|---|
| `DEPENDENCY_LOOP` 🔒 | Schedule logic contains a cycle, so no valid sequence exists. | HIGH | REVIEW | — |
| `DEPENDENCY_MISSING_ACTIVITY` | A schedule dependency names a predecessor or successor that does not exist. | HIGH | REVIEW | — |
| `PREDECESSOR_BLOCKED` | A finish-to-start predecessor is itself classified BLOCKED (evaluated after primary classification). *(phase: post)* | MEDIUM | WARNING | — |
| `PREDECESSOR_FINISH_AFTER_SUCCESSOR_START` | An incomplete finish-to-start predecessor is planned to finish after the successor's planned start. | HIGH | REVIEW | — |
| `PREDECESSOR_INCOMPLETE` | A finish-to-start predecessor is not complete although it is past its planned finish, or the successor is already due to start. | MEDIUM | WARNING | — |
| `SUCCESSOR_STARTED_BEFORE_PREDECESSOR` | A successor is recorded as started while its finish-to-start predecessor is incomplete. | HIGH | REVIEW | — |

### Data Integrity

| Code | Checks | Default severity | Default effect | Parameters |
|---|---|---|---|---|
| `AMBIGUOUS_REFERENCE` 🔒 | A reference matches more than one candidate record; BuildSignal does not guess and creates no link. | HIGH | REVIEW | — |
| `DUPLICATE_EXTERNAL_ID` | Two or more records of the same type share an external reference, so cross-system matching on it is unreliable. | HIGH | REVIEW | — |
| `DUPLICATE_REVISION` | The same revision of a record with identical content was received in more than one file. | LOW | INFORMATIONAL | — |
| `INCONSISTENT_SOURCE_TIMESTAMPS` | A source timestamp is later than the reference date, or a higher revision carries an older timestamp than a lower revision. | MEDIUM | REVIEW | — |
| `INVALID_DATE_ORDER` | Dates on a record are in an impossible order (e.g. RFI due before it was submitted). | MEDIUM | REVIEW | — |
| `MISSING_PROVENANCE` 🔒 | A canonical record has no link to the source file and row it came from. | HIGH | REVIEW | — |
| `ORPHANED_RECORD` | A submittal, material or inspection has no activity relationship, or a delivery has no resolvable material. | LOW | INFORMATIONAL | — |
| `REFERENCE_UNRESOLVED` | A source record references an activity, RFI, material, work area or trade partner that does not exist. | HIGH | REVIEW | — |
| `REVISION_CONFLICT` 🔒 | Two versions of the same record with the same revision number contain different values. | HIGH | REVIEW | — |
| `STALE_RECORD` | An open record has not been updated in the source system within the configured number of days. | MEDIUM | WARNING | `stale_after_days=30` |

### Configuration

| Code | Checks | Default severity | Default effect | Parameters |
|---|---|---|---|---|
| `REQUIREMENT_PROFILE_MISSING` 🔒 | No requirement profile is configured for the activity's trade, so its prerequisites cannot be confirmed. BuildSignal does not assume that nothing is required. | HIGH | REVIEW | — |

### Schedule

| Code | Checks | Default severity | Default effect | Parameters |
|---|---|---|---|---|
| `SCHEDULE_FINISH_BEFORE_START` 🔒 | The activity's planned finish date is earlier than its planned start date. | HIGH | REVIEW | — |
| `SCHEDULE_MISSING_START` 🔒 | The activity has no planned start date. | HIGH | REVIEW | — |
| `SCHEDULE_MISSING_TRADE_OR_AREA` | The activity has no trade, or no work area where the requirement profile requires one. | MEDIUM | REVIEW | — |
| `SCHEDULE_PAST_NOT_STARTED` | The planned start is before the reference date and the activity is still marked not started. | MEDIUM | WARNING | — |
