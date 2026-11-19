# Data dictionary

Generated from the SQLAlchemy models (`backend/app/models`) by `backend/scripts/generate_docs.py`. Timestamps are naive UTC. `PK` primary key, `FK` foreign key, `UQ` unique constraint.

## `activities`

Unique: (project_id, activity_code)  

| Column | Type | Null | Keys / references |
|---|---|---|---|
| `id` | INTEGER | no | PK |
| `project_id` | INTEGER | no | FK → `projects.id` (on delete CASCADE); indexed |
| `activity_code` | VARCHAR(32) | no |  |
| `description` | VARCHAR(300) | no |  |
| `trade_type` | VARCHAR(64) | yes |  |
| `work_area_id` | INTEGER | yes | FK → `work_areas.id` (on delete SET NULL) |
| `trade_partner_id` | INTEGER | yes | FK → `trade_partners.id` (on delete SET NULL) |
| `owner_id` | INTEGER | yes | FK → `users.id` (on delete SET NULL) |
| `planned_start` | DATE | yes |  |
| `planned_finish` | DATE | yes |  |
| `actual_start` | DATE | yes |  |
| `actual_finish` | DATE | yes |  |
| `status` | VARCHAR(32) | no |  |
| `priority` | VARCHAR(16) | no |  |
| `external_schedule_id` | VARCHAR(64) | yes | indexed |
| `source_record_id` | INTEGER | yes | FK → `source_records.id` (on delete SET NULL); indexed |
| `readiness_status` | VARCHAR(16) | yes | indexed |
| `readiness_assessed_at` | DATETIME | yes |  |
| `created_at` | DATETIME | no |  |
| `updated_at` | DATETIME | no |  |

## `activity_assessments`

Unique: (assessment_run_id, activity_id)  

| Column | Type | Null | Keys / references |
|---|---|---|---|
| `id` | INTEGER | no | PK |
| `assessment_run_id` | INTEGER | no | FK → `assessment_runs.id` (on delete CASCADE); indexed |
| `activity_id` | INTEGER | no | FK → `activities.id` (on delete CASCADE); indexed |
| `classification` | VARCHAR(16) | no |  |
| `reasoning_json` | TEXT | no |  |
| `finding_ids_json` | TEXT | no |  |
| `assessed_at` | DATETIME | no |  |

## `activity_dependencies`

Unique: (predecessor_activity_id, successor_activity_id)  
Check: `predecessor_activity_id <> successor_activity_id`  

| Column | Type | Null | Keys / references |
|---|---|---|---|
| `id` | INTEGER | no | PK |
| `project_id` | INTEGER | no | FK → `projects.id` (on delete CASCADE); indexed |
| `predecessor_activity_id` | INTEGER | no | FK → `activities.id` (on delete CASCADE); indexed |
| `successor_activity_id` | INTEGER | no | FK → `activities.id` (on delete CASCADE); indexed |
| `dependency_type` | VARCHAR(4) | no |  |
| `relationship_source` | VARCHAR(200) | yes |  |
| `source_record_id` | INTEGER | yes | FK → `source_records.id` (on delete SET NULL) |
| `created_at` | DATETIME | no |  |

## `activity_inspections`

Unique: (activity_id, inspection_id)  

| Column | Type | Null | Keys / references |
|---|---|---|---|
| `id` | INTEGER | no | PK |
| `activity_id` | INTEGER | no | FK → `activities.id` (on delete CASCADE); indexed |
| `inspection_id` | INTEGER | no | FK → `inspections.id` (on delete CASCADE); indexed |
| `source_record_id` | INTEGER | yes | FK → `source_records.id` (on delete SET NULL) |
| `match_method` | VARCHAR(32) | no |  |
| `confidence` | FLOAT | no |  |
| `relationship_source` | VARCHAR(200) | yes |  |
| `created_at` | DATETIME | no |  |

## `activity_materials`

Unique: (activity_id, material_id)  

| Column | Type | Null | Keys / references |
|---|---|---|---|
| `id` | INTEGER | no | PK |
| `activity_id` | INTEGER | no | FK → `activities.id` (on delete CASCADE); indexed |
| `material_id` | INTEGER | no | FK → `materials.id` (on delete CASCADE); indexed |
| `source_record_id` | INTEGER | yes | FK → `source_records.id` (on delete SET NULL) |
| `match_method` | VARCHAR(32) | no |  |
| `confidence` | FLOAT | no |  |
| `relationship_source` | VARCHAR(200) | yes |  |
| `created_at` | DATETIME | no |  |

## `activity_rfis`

Unique: (activity_id, rfi_id)  

| Column | Type | Null | Keys / references |
|---|---|---|---|
| `id` | INTEGER | no | PK |
| `activity_id` | INTEGER | no | FK → `activities.id` (on delete CASCADE); indexed |
| `rfi_id` | INTEGER | no | FK → `rfis.id` (on delete CASCADE); indexed |
| `source_record_id` | INTEGER | yes | FK → `source_records.id` (on delete SET NULL) |
| `match_method` | VARCHAR(32) | no |  |
| `confidence` | FLOAT | no |  |
| `relationship_source` | VARCHAR(200) | yes |  |
| `created_at` | DATETIME | no |  |

## `activity_submittals`

Unique: (activity_id, submittal_id)  

| Column | Type | Null | Keys / references |
|---|---|---|---|
| `id` | INTEGER | no | PK |
| `activity_id` | INTEGER | no | FK → `activities.id` (on delete CASCADE); indexed |
| `submittal_id` | INTEGER | no | FK → `submittals.id` (on delete CASCADE); indexed |
| `source_record_id` | INTEGER | yes | FK → `source_records.id` (on delete SET NULL) |
| `match_method` | VARCHAR(32) | no |  |
| `confidence` | FLOAT | no |  |
| `relationship_source` | VARCHAR(200) | yes |  |
| `created_at` | DATETIME | no |  |

## `ai_extractions`


| Column | Type | Null | Keys / references |
|---|---|---|---|
| `id` | INTEGER | no | PK |
| `project_id` | INTEGER | no | FK → `projects.id` (on delete CASCADE); indexed |
| `note_text` | TEXT | no |  |
| `note_sha256` | VARCHAR(64) | no |  |
| `model` | VARCHAR(80) | no |  |
| `result_json` | TEXT | no |  |
| `validation_json` | TEXT | no |  |
| `status` | VARCHAR(24) | no |  |
| `reviewer_id` | INTEGER | yes | FK → `users.id` (on delete SET NULL) |
| `review_comment` | TEXT | yes |  |
| `created_at` | DATETIME | no |  |
| `reviewed_at` | DATETIME | yes |  |

## `assessment_runs`


| Column | Type | Null | Keys / references |
|---|---|---|---|
| `id` | INTEGER | no | PK |
| `project_id` | INTEGER | no | FK → `projects.id` (on delete CASCADE); indexed |
| `trigger` | VARCHAR(64) | no |  |
| `actor` | VARCHAR(120) | no |  |
| `reference_date` | DATE | no |  |
| `rule_set_hash` | VARCHAR(64) | no |  |
| `rule_versions_json` | TEXT | no |  |
| `started_at` | DATETIME | no |  |
| `completed_at` | DATETIME | yes |  |
| `activities_assessed` | INTEGER | no |  |
| `blocked` | INTEGER | no |  |
| `needs_review` | INTEGER | no |  |
| `at_risk` | INTEGER | no |  |
| `ready` | INTEGER | no |  |
| `findings_active` | INTEGER | no |  |
| `findings_created` | INTEGER | no |  |
| `findings_cleared` | INTEGER | no |  |
| `findings_reopened` | INTEGER | no |  |

## `audit_events`

Unique: (sequence_number)  

| Column | Type | Null | Keys / references |
|---|---|---|---|
| `id` | INTEGER | no | PK |
| `sequence_number` | INTEGER | no | UQ |
| `actor` | VARCHAR(120) | no |  |
| `action` | VARCHAR(64) | no | indexed |
| `entity_type` | VARCHAR(48) | no |  |
| `entity_id` | VARCHAR(64) | yes |  |
| `event_payload` | TEXT | no |  |
| `previous_hash` | VARCHAR(64) | no |  |
| `event_hash` | VARCHAR(64) | no |  |
| `created_at` | DATETIME | no |  |

## `data_quality_snapshots`


| Column | Type | Null | Keys / references |
|---|---|---|---|
| `id` | INTEGER | no | PK |
| `project_id` | INTEGER | no | FK → `projects.id` (on delete CASCADE); indexed |
| `assessment_run_id` | INTEGER | yes | FK → `assessment_runs.id` (on delete CASCADE) |
| `reference_date` | DATE | no |  |
| `dimension` | VARCHAR(32) | no |  |
| `evaluated` | INTEGER | no |  |
| `passing` | INTEGER | no |  |
| `created_at` | DATETIME | no |  |

## `declared_references`


| Column | Type | Null | Keys / references |
|---|---|---|---|
| `id` | INTEGER | no | PK |
| `project_id` | INTEGER | no | FK → `projects.id` (on delete CASCADE); indexed |
| `source_record_id` | INTEGER | no | FK → `source_records.id` (on delete CASCADE) |
| `from_type` | VARCHAR(32) | no |  |
| `from_key` | VARCHAR(120) | no |  |
| `to_type` | VARCHAR(32) | no |  |
| `to_value` | VARCHAR(160) | no |  |
| `field_name` | VARCHAR(120) | no |  |
| `attributes_json` | TEXT | no |  |
| `created_at` | DATETIME | no |  |

## `deliveries`

Unique: (project_id, delivery_code)  

| Column | Type | Null | Keys / references |
|---|---|---|---|
| `id` | INTEGER | no | PK |
| `project_id` | INTEGER | no | FK → `projects.id` (on delete CASCADE); indexed |
| `delivery_code` | VARCHAR(32) | no |  |
| `material_id` | INTEGER | yes | FK → `materials.id` (on delete SET NULL); indexed |
| `expected_delivery_date` | DATE | yes |  |
| `actual_delivery_date` | DATE | yes |  |
| `delivery_status` | VARCHAR(32) | no |  |
| `quantity_received` | NUMERIC(14, 3) | yes |  |
| `delivery_reference` | VARCHAR(64) | yes | indexed |
| `source_record_id` | INTEGER | yes | FK → `source_records.id` (on delete SET NULL); indexed |

## `evaluation_runs`


| Column | Type | Null | Keys / references |
|---|---|---|---|
| `id` | INTEGER | no | PK |
| `evaluation_name` | VARCHAR(64) | no | indexed |
| `status` | VARCHAR(16) | no |  |
| `rule_version` | VARCHAR(64) | no |  |
| `dataset_version` | VARCHAR(64) | no |  |
| `total_cases` | INTEGER | no |  |
| `passed_cases` | INTEGER | no |  |
| `failed_cases` | INTEGER | no |  |
| `false_clear_count` | INTEGER | no |  |
| `metrics_json` | TEXT | no |  |
| `results_json` | TEXT | no |  |
| `triggered_by` | VARCHAR(120) | no |  |
| `completed_at` | DATETIME | no |  |

## `finding_evidence`


| Column | Type | Null | Keys / references |
|---|---|---|---|
| `id` | INTEGER | no | PK |
| `finding_id` | INTEGER | no | FK → `findings.id` (on delete CASCADE); indexed |
| `source_record_id` | INTEGER | yes | FK → `source_records.id` (on delete SET NULL) |
| `evidence_type` | VARCHAR(24) | no |  |
| `evidence_reference` | TEXT | no |  |
| `field_name` | VARCHAR(120) | yes |  |
| `quoted_value` | TEXT | yes |  |
| `source_hash` | VARCHAR(64) | yes |  |

## `findings`

Unique: (project_id, fingerprint)  

| Column | Type | Null | Keys / references |
|---|---|---|---|
| `id` | INTEGER | no | PK |
| `project_id` | INTEGER | no | FK → `projects.id` (on delete CASCADE); indexed |
| `activity_id` | INTEGER | yes | FK → `activities.id` (on delete CASCADE); indexed |
| `rule_code` | VARCHAR(64) | no | indexed |
| `category` | VARCHAR(32) | no |  |
| `severity` | VARCHAR(16) | no |  |
| `classification_effect` | VARCHAR(16) | no |  |
| `title` | VARCHAR(300) | no |  |
| `description` | TEXT | no |  |
| `status` | VARCHAR(16) | no |  |
| `detection_timestamp` | DATETIME | no |  |
| `last_detected_at` | DATETIME | no |  |
| `rule_version` | INTEGER | no |  |
| `confidence` | FLOAT | no |  |
| `resolution_timestamp` | DATETIME | yes |  |
| `condition_active` | BOOLEAN | no |  |
| `fingerprint` | VARCHAR(64) | no |  |
| `subject_key` | VARCHAR(200) | no |  |
| `input_record_ids_json` | TEXT | no |  |
| `assigned_owner_id` | INTEGER | yes | FK → `users.id` (on delete SET NULL) |
| `first_reviewed_at` | DATETIME | yes |  |

## `id_mappings`

Unique: (project_id, record_type, source_system, external_value)  

| Column | Type | Null | Keys / references |
|---|---|---|---|
| `id` | INTEGER | no | PK |
| `project_id` | INTEGER | no | FK → `projects.id` (on delete CASCADE); indexed |
| `record_type` | VARCHAR(32) | no |  |
| `source_system` | VARCHAR(64) | no |  |
| `external_value` | VARCHAR(120) | no |  |
| `canonical_value` | VARCHAR(120) | no |  |
| `note` | TEXT | yes |  |
| `created_at` | DATETIME | no |  |
| `created_by` | VARCHAR(120) | no |  |

## `import_batches`


| Column | Type | Null | Keys / references |
|---|---|---|---|
| `id` | INTEGER | no | PK |
| `project_id` | INTEGER | no | FK → `projects.id` (on delete CASCADE); indexed |
| `batch_number` | INTEGER | no |  |
| `status` | VARCHAR(32) | no |  |
| `started_at` | DATETIME | no |  |
| `completed_at` | DATETIME | yes |  |
| `records_processed` | INTEGER | no |  |
| `records_rejected` | INTEGER | no |  |
| `error_summary` | TEXT | yes |  |

## `import_row_errors`


| Column | Type | Null | Keys / references |
|---|---|---|---|
| `id` | INTEGER | no | PK |
| `source_file_id` | INTEGER | no | FK → `source_files.id` (on delete CASCADE); indexed |
| `row_number` | INTEGER | no |  |
| `source_locator` | VARCHAR(120) | no |  |
| `field_name` | VARCHAR(120) | yes |  |
| `error_code` | VARCHAR(48) | no |  |
| `message` | TEXT | no |  |

## `inspections`

Unique: (project_id, inspection_code)  

| Column | Type | Null | Keys / references |
|---|---|---|---|
| `id` | INTEGER | no | PK |
| `project_id` | INTEGER | no | FK → `projects.id` (on delete CASCADE); indexed |
| `inspection_code` | VARCHAR(32) | no |  |
| `inspection_type` | VARCHAR(160) | no |  |
| `work_area_id` | INTEGER | yes | FK → `work_areas.id` (on delete SET NULL) |
| `required_date` | DATE | yes |  |
| `scheduled_date` | DATE | yes |  |
| `completed_date` | DATE | yes |  |
| `status` | VARCHAR(32) | no |  |
| `result` | VARCHAR(32) | yes |  |
| `inspector` | VARCHAR(160) | yes |  |
| `source_record_id` | INTEGER | yes | FK → `source_records.id` (on delete SET NULL); indexed |

## `materials`

Unique: (project_id, material_code)  

| Column | Type | Null | Keys / references |
|---|---|---|---|
| `id` | INTEGER | no | PK |
| `project_id` | INTEGER | no | FK → `projects.id` (on delete CASCADE); indexed |
| `material_code` | VARCHAR(32) | no |  |
| `description` | VARCHAR(300) | no |  |
| `supplier` | VARCHAR(160) | yes |  |
| `quantity` | NUMERIC(14, 3) | yes |  |
| `unit` | VARCHAR(16) | yes |  |
| `required_date` | DATE | yes |  |
| `criticality` | VARCHAR(16) | yes |  |
| `submittal_number` | VARCHAR(32) | yes |  |
| `submittal_revision` | INTEGER | yes |  |
| `external_reference` | VARCHAR(64) | yes | indexed |
| `source_record_id` | INTEGER | yes | FK → `source_records.id` (on delete SET NULL); indexed |

## `projects`


| Column | Type | Null | Keys / references |
|---|---|---|---|
| `id` | INTEGER | no | PK |
| `project_code` | VARCHAR(32) | no | UQ; indexed |
| `name` | VARCHAR(200) | no |  |
| `description` | TEXT | yes |  |
| `location` | VARCHAR(200) | yes |  |
| `project_type` | VARCHAR(80) | yes |  |
| `start_date` | DATE | yes |  |
| `planned_finish_date` | DATE | yes |  |
| `status` | VARCHAR(32) | no |  |
| `created_at` | DATETIME | no |  |
| `updated_at` | DATETIME | no |  |

## `requirement_profiles`

Unique: (project_id, trade_type)  

| Column | Type | Null | Keys / references |
|---|---|---|---|
| `id` | INTEGER | no | PK |
| `project_id` | INTEGER | no | FK → `projects.id` (on delete CASCADE); indexed |
| `trade_type` | VARCHAR(64) | no |  |
| `requires_submittal` | BOOLEAN | no |  |
| `requires_material` | BOOLEAN | no |  |
| `requires_inspection` | BOOLEAN | no |  |
| `requires_owner` | BOOLEAN | no |  |
| `requires_trade_partner` | BOOLEAN | no |  |
| `requires_work_area` | BOOLEAN | no |  |
| `notes` | TEXT | yes |  |
| `version` | INTEGER | no |  |
| `updated_at` | DATETIME | no |  |
| `updated_by` | VARCHAR(120) | no |  |

## `review_actions`


| Column | Type | Null | Keys / references |
|---|---|---|---|
| `id` | INTEGER | no | PK |
| `finding_id` | INTEGER | no | FK → `findings.id` (on delete CASCADE); indexed |
| `action_type` | VARCHAR(32) | no |  |
| `reviewer_id` | INTEGER | yes | FK → `users.id` (on delete SET NULL) |
| `actor` | VARCHAR(120) | no |  |
| `from_status` | VARCHAR(16) | yes |  |
| `to_status` | VARCHAR(16) | yes |  |
| `comment` | TEXT | yes |  |
| `assigned_owner_id` | INTEGER | yes | FK → `users.id` (on delete SET NULL) |
| `created_at` | DATETIME | no | indexed |

## `rfis`

Unique: (project_id, rfi_number)  

| Column | Type | Null | Keys / references |
|---|---|---|---|
| `id` | INTEGER | no | PK |
| `project_id` | INTEGER | no | FK → `projects.id` (on delete CASCADE); indexed |
| `rfi_number` | VARCHAR(32) | no |  |
| `subject` | VARCHAR(300) | no |  |
| `description` | TEXT | yes |  |
| `status` | VARCHAR(32) | no |  |
| `priority` | VARCHAR(16) | yes |  |
| `submitted_date` | DATE | yes |  |
| `due_date` | DATE | yes |  |
| `response_date` | DATE | yes |  |
| `responsible_party` | VARCHAR(160) | yes |  |
| `blocks_work` | BOOLEAN | no |  |
| `external_reference` | VARCHAR(64) | yes | indexed |
| `source_record_id` | INTEGER | yes | FK → `source_records.id` (on delete SET NULL); indexed |

## `rule_versions`

Unique: (rule_code, version)  

| Column | Type | Null | Keys / references |
|---|---|---|---|
| `id` | INTEGER | no | PK |
| `rule_code` | VARCHAR(64) | no | indexed |
| `version` | INTEGER | no |  |
| `configuration_json` | TEXT | no |  |
| `enabled` | BOOLEAN | no |  |
| `change_reason` | TEXT | yes |  |
| `created_at` | DATETIME | no |  |
| `created_by` | VARCHAR(120) | no |  |

## `source_files`


| Column | Type | Null | Keys / references |
|---|---|---|---|
| `id` | INTEGER | no | PK |
| `project_id` | INTEGER | no | FK → `projects.id` (on delete CASCADE); indexed |
| `import_batch_id` | INTEGER | yes | FK → `import_batches.id` (on delete SET NULL) |
| `record_type` | VARCHAR(32) | no |  |
| `original_filename` | VARCHAR(255) | no |  |
| `stored_filename` | VARCHAR(255) | no |  |
| `file_type` | VARCHAR(8) | no |  |
| `sha256` | VARCHAR(64) | no |  |
| `file_size` | INTEGER | no |  |
| `imported_at` | DATETIME | no |  |
| `import_status` | VARCHAR(32) | no |  |
| `imported_by` | VARCHAR(120) | no |  |
| `source_system` | VARCHAR(64) | no |  |
| `records_read` | INTEGER | no |  |
| `records_accepted` | INTEGER | no |  |
| `records_rejected` | INTEGER | no |  |
| `header_mapping_json` | TEXT | yes |  |
| `outcome_counts_json` | TEXT | yes |  |

## `source_records`


| Column | Type | Null | Keys / references |
|---|---|---|---|
| `id` | INTEGER | no | PK |
| `project_id` | INTEGER | no | FK → `projects.id` (on delete CASCADE); indexed |
| `source_file_id` | INTEGER | no | FK → `source_files.id` (on delete CASCADE); indexed |
| `source_system` | VARCHAR(64) | no |  |
| `external_id` | VARCHAR(120) | no |  |
| `record_type` | VARCHAR(32) | no |  |
| `original_row_number` | INTEGER | no |  |
| `source_locator` | VARCHAR(120) | no |  |
| `raw_payload_json` | TEXT | no |  |
| `normalized_payload_json` | TEXT | no |  |
| `field_map_json` | TEXT | no |  |
| `payload_sha256` | VARCHAR(64) | no |  |
| `source_revision` | INTEGER | no |  |
| `source_timestamp` | DATETIME | yes |  |
| `apply_status` | VARCHAR(16) | no |  |
| `created_at` | DATETIME | no |  |

## `submittals`

Unique: (project_id, submittal_number)  

| Column | Type | Null | Keys / references |
|---|---|---|---|
| `id` | INTEGER | no | PK |
| `project_id` | INTEGER | no | FK → `projects.id` (on delete CASCADE); indexed |
| `submittal_number` | VARCHAR(32) | no |  |
| `title` | VARCHAR(300) | no |  |
| `specification_section` | VARCHAR(32) | yes |  |
| `revision` | INTEGER | no |  |
| `status` | VARCHAR(32) | no |  |
| `submitted_date` | DATE | yes |  |
| `required_date` | DATE | yes |  |
| `review_date` | DATE | yes |  |
| `reviewer` | VARCHAR(160) | yes |  |
| `external_reference` | VARCHAR(64) | yes | indexed |
| `source_record_id` | INTEGER | yes | FK → `source_records.id` (on delete SET NULL); indexed |

## `trade_partners`

Unique: (project_id, external_reference)  

| Column | Type | Null | Keys / references |
|---|---|---|---|
| `id` | INTEGER | no | PK |
| `project_id` | INTEGER | no | FK → `projects.id` (on delete CASCADE); indexed |
| `company_name` | VARCHAR(200) | no |  |
| `trade_type` | VARCHAR(64) | yes |  |
| `external_reference` | VARCHAR(64) | no |  |
| `status` | VARCHAR(32) | no |  |
| `source_record_id` | INTEGER | yes | FK → `source_records.id` (on delete SET NULL); indexed |

## `unresolved_references`


| Column | Type | Null | Keys / references |
|---|---|---|---|
| `id` | INTEGER | no | PK |
| `project_id` | INTEGER | no | FK → `projects.id` (on delete CASCADE); indexed |
| `declared_reference_id` | INTEGER | no | FK → `declared_references.id` (on delete CASCADE) |
| `source_record_id` | INTEGER | no | FK → `source_records.id` (on delete CASCADE) |
| `from_type` | VARCHAR(32) | no |  |
| `from_key` | VARCHAR(120) | no |  |
| `to_type` | VARCHAR(32) | no |  |
| `to_value` | VARCHAR(160) | no |  |
| `field_name` | VARCHAR(120) | no |  |
| `reason` | VARCHAR(16) | no |  |
| `candidates_json` | TEXT | no |  |
| `detected_at` | DATETIME | no |  |

## `users`


| Column | Type | Null | Keys / references |
|---|---|---|---|
| `id` | INTEGER | no | PK |
| `display_name` | VARCHAR(120) | no |  |
| `email` | VARCHAR(200) | no | UQ; indexed |
| `role` | VARCHAR(64) | no |  |
| `company_id` | INTEGER | yes | FK → `trade_partners.id` (on delete SET NULL) |
| `active` | BOOLEAN | no |  |

## `work_areas`

Unique: (project_id, area_code)  

| Column | Type | Null | Keys / references |
|---|---|---|---|
| `id` | INTEGER | no | PK |
| `project_id` | INTEGER | no | FK → `projects.id` (on delete CASCADE); indexed |
| `area_code` | VARCHAR(32) | no |  |
| `name` | VARCHAR(160) | no |  |
| `floor` | VARCHAR(32) | yes |  |
| `zone` | VARCHAR(64) | yes |  |

## Import field mappings

Source header → canonical field for each import category (also downloadable as CSV templates).

### Project activities (`activities`)

Schedule activities exported from a scheduling tool. Key: `activity_code`. Default source system `SCHEDULE_EXPORT`.

| Source header | Aliases | Canonical field | Type | Required |
|---|---|---|---|---|
| Activity ID | Activity Code, Task ID | `activity_code` | text | yes |
| Description | Activity Name, Task Name | `description` | text | yes |
| Trade | Trade Type | `trade_type` | trade |  |
| Area Code | Work Area, Location Code | `area_code` | text |  |
| Company | Trade Partner, Subcontractor Code | `trade_partner_code` | text |  |
| Owner Email | Responsible Owner, Owner | `owner_email` | text |  |
| Start | Task Start, Planned Start | `planned_start` | date |  |
| Finish | Task Finish, Planned Finish | `planned_finish` | date |  |
| Actual Start | — | `actual_start` | date |  |
| Actual Finish | — | `actual_finish` | date |  |
| Status | Activity Status | `status` | enum (activity_status) | yes |
| Priority | — | `priority` | enum (priority) |  |
| Schedule ID | P6 ID, Schedule Activity ID | `external_schedule_id` | text |  |
| Constraint RFIs | Linked RFIs | `constraint_rfis` | list |  |
| Revision | Rev, Source Revision, Version | `source_revision` | int |  |
| Last Modified | Updated At, Source Timestamp, Modified, Last Updated | `source_timestamp` | datetime |  |

### Requests for Information (`rfis`)

RFI log export. Key: `rfi_number`. Default source system `RFI_LOG`.

| Source header | Aliases | Canonical field | Type | Required |
|---|---|---|---|---|
| RFI Number | RFI #, RFI ID | `rfi_number` | text | yes |
| Subject | Title | `subject` | text | yes |
| Description | Question | `description` | text |  |
| Status | — | `status` | enum (rfi_status) | yes |
| Priority | — | `priority` | enum (priority) |  |
| Submitted Date | Date Initiated | `submitted_date` | date |  |
| Due Date | Response Due | `due_date` | date |  |
| Response Date | Answered Date | `response_date` | date |  |
| Responsible Party | Ball In Court, Assignee | `responsible_party` | text |  |
| Blocks Work | Work Stopping, Schedule Impact | `blocks_work` | bool |  |
| Related Activities | Activity IDs | `related_activities` | list |  |
| External Reference | System ID | `external_reference` | text |  |
| Revision | Rev, Source Revision, Version | `source_revision` | int |  |
| Last Modified | Updated At, Source Timestamp, Modified, Last Updated | `source_timestamp` | datetime |  |

### Submittals and approvals (`submittals`)

Submittal log export. The revision column is both the domain revision and the source revision. Key: `submittal_number`. Default source system `SUBMITTAL_LOG`.

| Source header | Aliases | Canonical field | Type | Required |
|---|---|---|---|---|
| Submittal Number | Submittal #, Submittal ID | `submittal_number` | text | yes |
| Title | Description | `title` | text | yes |
| Spec Section | Specification Section | `specification_section` | text |  |
| Revision | Rev | `revision` | int | yes |
| Status | Review Status | `status` | enum (submittal_status) | yes |
| Submitted Date | — | `submitted_date` | date |  |
| Required Date | Approval Needed By | `required_date` | date |  |
| Review Date | Returned Date | `review_date` | date |  |
| Reviewer | Ball In Court | `reviewer` | text |  |
| Related Activities | Activity IDs | `related_activities` | list |  |
| External Reference | — | `external_reference` | text |  |
| Last Modified | Updated At, Source Timestamp, Modified, Last Updated | `source_timestamp` | datetime |  |

### Material orders (`materials`)

Procurement / material order log. Key: `material_code`. Default source system `PROCUREMENT`.

| Source header | Aliases | Canonical field | Type | Required |
|---|---|---|---|---|
| Material Code | Material ID, Item Code | `material_code` | text | yes |
| Description | Item | `description` | text | yes |
| Supplier | — | `supplier` | text |  |
| Quantity | Qty Ordered | `quantity` | decimal |  |
| Unit | UOM | `unit` | text |  |
| Required On Site | Need By, ROS Date | `required_date` | date |  |
| Criticality | — | `criticality` | enum (criticality) |  |
| Related Activities | Activity IDs | `related_activities` | list |  |
| Submittal Ref | Released Against Submittal | `submittal_number` | text |  |
| Submittal Rev | — | `submittal_revision` | int |  |
| PO Number | External Reference, PO | `external_reference` | text |  |
| Revision | Rev, Source Revision, Version | `source_revision` | int |  |
| Last Modified | Updated At, Source Timestamp, Modified, Last Updated | `source_timestamp` | datetime |  |

### Delivery updates (`deliveries`)

Logistics / delivery tracker. Key: `delivery_code`. Default source system `LOGISTICS`.

| Source header | Aliases | Canonical field | Type | Required |
|---|---|---|---|---|
| Delivery ID | Delivery Code | `delivery_code` | text | yes |
| Material Ref | Material Code, Material | `material_ref` | text | yes |
| Expected Date | ETA, Expected Delivery | `expected_delivery_date` | date |  |
| Actual Date | Received Date | `actual_delivery_date` | date |  |
| Status | Delivery Status | `delivery_status` | enum (delivery_status) | yes |
| Qty Received | Quantity Received | `quantity_received` | decimal |  |
| Delivery Reference | ASN, BOL | `delivery_reference` | text |  |
| Revision | Rev, Source Revision, Version | `source_revision` | int |  |
| Last Modified | Updated At, Source Timestamp, Modified, Last Updated | `source_timestamp` | datetime |  |

### Inspections (`inspections`)

QA/QC inspection log. Key: `inspection_code`. Default source system `QA_QC`.

| Source header | Aliases | Canonical field | Type | Required |
|---|---|---|---|---|
| Inspection ID | Inspection Code | `inspection_code` | text | yes |
| Type | Inspection Type | `inspection_type` | text | yes |
| Area Code | Work Area | `area_code` | text |  |
| Required Date | — | `required_date` | date |  |
| Scheduled Date | — | `scheduled_date` | date |  |
| Completed Date | — | `completed_date` | date |  |
| Status | — | `status` | enum (inspection_status) | yes |
| Result | — | `result` | enum (inspection_result) |  |
| Inspector | — | `inspector` | text |  |
| Related Activities | Activity IDs | `related_activities` | list |  |
| Revision | Rev, Source Revision, Version | `source_revision` | int |  |
| Last Modified | Updated At, Source Timestamp, Modified, Last Updated | `source_timestamp` | datetime |  |

### Activity dependencies (`dependencies`)

Schedule logic ties. Finish-to-start (FS) relationships are evaluated by the dependency rules. Key: `predecessor + successor`. Default source system `SCHEDULE_EXPORT`.

| Source header | Aliases | Canonical field | Type | Required |
|---|---|---|---|---|
| Predecessor | Predecessor ID | `predecessor` | text | yes |
| Successor | Successor ID | `successor` | text | yes |
| Type | Relationship Type | `dependency_type` | enum (dependency_type) |  |
| Revision | Rev, Source Revision, Version | `source_revision` | int |  |
| Last Modified | Updated At, Source Timestamp, Modified, Last Updated | `source_timestamp` | datetime |  |

### Trade partner records (`trade_partners`)

Trade partner directory export. Key: `external_reference`. Default source system `PROJECT_DIRECTORY`.

| Source header | Aliases | Canonical field | Type | Required |
|---|---|---|---|---|
| Company Code | Vendor ID | `external_reference` | text | yes |
| Company Name | Company | `company_name` | text | yes |
| Trade | — | `trade_type` | trade |  |
| Status | — | `status` | enum (partner_status) | yes |
| Revision | Rev, Source Revision, Version | `source_revision` | int |  |
| Last Modified | Updated At, Source Timestamp, Modified, Last Updated | `source_timestamp` | datetime |  |
