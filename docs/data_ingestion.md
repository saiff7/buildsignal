# Data ingestion

## Accepted formats

| Format | Parsing | Locator stored |
|---|---|---|
| CSV (UTF-8, BOM allowed) | `csv` module; header row 1 | `row N` (file line number) |
| JSON | array of objects, or `{"records": [...]}` | JSON pointer, e.g. `/records/3` |
| XLSX | first worksheet, header row 1, `read_only`, `data_only` (cached values; formulas never evaluated) | `Sheet!A{row}` |

PDF ingestion is intentionally out of scope.

## Import categories

Project activities, RFIs, submittals, material orders, delivery updates, inspections, activity dependencies and trade partner records. Each has a CSV template (`GET /api/imports/templates/{record_type}`) and a documented mapping (`GET /api/imports/specs`, and [data_dictionary.md](data_dictionary.md)).

## Workflow

1. Select project and category (UI: *Data Sources → Import a file*).
2. Upload. The server checks extension (allow-list), size (`BUILDSIGNAL_MAX_UPLOAD_MB`), content signature (XLSX must be a real OOXML zip; macro workbooks rejected; text formats must be UTF-8 with no NUL bytes).
3. SHA-256 of the file is computed.
4. Content is parsed.
5. Headers are mapped to canonical fields — exact header or documented alias only; unmapped headers are listed and ignored; missing required columns reject the file.
6. Values are normalised; invalid values reject the row with a reason (`REQUIRED_FIELD_MISSING`, `INVALID_DATE`, `INVALID_ENUM`, `INVALID_BOOLEAN`, `INVALID_NUMBER`, `DUPLICATE_IN_FILE`, `SELF_DEPENDENCY`, …).
7. Each accepted row is classified against what is already stored (below).
8. **Preview** shows file hash, mapping, per-row outcome and rejected rows. Nothing is written.
9. **Commit** (explicit confirmation) runs in one transaction: source file, batch, source records, canonical changes, declared references, relationship resolution, audit event and readiness recalculation. Any failure rolls everything back and records a `FAILED` import.
10. The import summary and rejected-row report (`/api/imports/{id}`, `/api/imports/{id}/errors.csv`) remain available.

Rejected rows are stored with the row number, field, error code and a message. Invalid raw values are **not** persisted or logged; the preview response shows a truncated value to the uploader only.

## Revisions and duplicates — imports never silently overwrite

Each row has a key (e.g. `rfi_number`; dependencies use `predecessor->successor`), a source revision (`Revision`, or the submittal's own revision) and a business-payload hash (excluding revision and timestamp).

| Outcome | Condition | Effect |
|---|---|---|
| NEW | No record with this key | Canonical record created |
| UPDATE | Revision higher than the applied version | Canonical updated; previous source record → SUPERSEDED |
| UNCHANGED | Same revision and identical payload already stored | Stored for provenance; duplicate copies raise `DUPLICATE_REVISION` (informational) |
| CONFLICT | Same revision, different payload | Stored, **not applied**; raises `REVISION_CONFLICT` / `RFI_STATUS_CONFLICT` |
| STALE | Revision lower than the applied version | Stored, **not applied** |
| — | File SHA-256 already committed for this project and category | Whole import is an idempotent no-op |

## Mapping and matching

The source-to-canonical mapping is explicit (see `backend/app/services/ingestion/templates.py`). Examples:

| External field | Canonical field |
|---|---|
| `Activity ID` / `Task ID` | `activity_code` |
| `Start` / `Task Start` / `Planned Start` | `planned_start` |
| `RFI #` | `rfi_number` |
| `Ball In Court` | `responsible_party` |
| `Required On Site` / `ROS Date` | `material.required_date` |
| `ETA` | `expected_delivery_date` |

Cross-record matching order: **exact canonical ID → documented project mapping (`id_mappings`, per source system) → exact external reference** (schedule ID, PO number, external log ID). If more than one candidate matches, the reference is `AMBIGUOUS` and nothing is linked. There is no fuzzy or similarity matching.

The demo shows each path: QA/QC references activities by schedule ID (`A1160` → ACT-116, `EXTERNAL_REFERENCE`, confidence 0.95); logistics references the AHU shipment by equipment tag (`AHU-4AB` → MAT-007, `PROJECT_MAPPING`); a delivery references PO `PO-4471`, which two materials share (`AMBIGUOUS`, not linked).

## Provenance retained for every normalised record

Source filename, source system, row number or JSON pointer, external record ID, import batch, file SHA-256 and payload SHA-256, import timestamp, source revision and source timestamp — plus the original raw values, so evidence can quote them verbatim.
