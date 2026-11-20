export type Readiness = "BLOCKED" | "NEEDS_REVIEW" | "AT_RISK" | "READY";
export type Severity = "CRITICAL" | "HIGH" | "MEDIUM" | "LOW";
export type Effect = "BLOCKING" | "REVIEW" | "WARNING" | "INFORMATIONAL";
export type FindingStatus = "OPEN" | "ACKNOWLEDGED" | "IN_PROGRESS" | "RESOLVED" | "DISMISSED" | "REOPENED";

export interface Page<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
}

export interface Project {
  id: number;
  project_code: string;
  name: string;
  description: string | null;
  location: string | null;
  project_type: string | null;
  start_date: string | null;
  planned_finish_date: string | null;
  status: string;
  created_at: string;
  total_activities: number;
  open_findings: number;
  last_import_at: string | null;
}

export interface DemoUser {
  id: number;
  display_name: string;
  email: string;
  role: string;
  role_label: string;
  permissions: string[];
  active: boolean;
}

export interface ActivitySummary {
  id: number;
  activity_code: string;
  description: string;
  trade_type: string | null;
  work_area_code: string | null;
  work_area_name: string | null;
  floor: string | null;
  zone: string | null;
  responsible_company: string | null;
  trade_partner_status: string | null;
  owner_id: number | null;
  owner_name: string | null;
  planned_start: string | null;
  planned_finish: string | null;
  actual_start: string | null;
  actual_finish: string | null;
  status: string;
  priority: string;
  external_schedule_id: string | null;
  readiness_status: Readiness | null;
  linked_records?: number;
  open_findings?: number;
}

export interface Finding {
  id: number;
  project_id: number;
  activity_id: number | null;
  activity_code: string | null;
  activity_description: string | null;
  rule_code: string;
  category: string;
  severity: Severity;
  classification_effect: Effect;
  title: string;
  description: string;
  status: FindingStatus;
  condition_active: boolean;
  detection_timestamp: string;
  last_detected_at: string;
  rule_version: number;
  confidence: number;
  resolution_timestamp: string | null;
  assigned_owner_id: number | null;
  assigned_owner_name: string | null;
  responsible_company: string | null;
  evidence_count: number;
}

export interface Evidence {
  id: number;
  source_record_id: number | null;
  evidence_type: string;
  evidence_reference: string;
  field_name: string | null;
  quoted_value: string | null;
  source_hash: string | null;
  source_filename: string | null;
  source_system: string | null;
  source_locator: string | null;
  external_id: string | null;
  source_revision: number | null;
  imported_at: string | null;
}

export interface ReviewAction {
  id: number;
  finding_id: number;
  action_type: string;
  reviewer_id: number | null;
  actor: string;
  from_status: string | null;
  to_status: string | null;
  comment: string | null;
  assigned_owner_id: number | null;
  created_at: string;
  reviewer_name: string | null;
  assigned_owner_name: string | null;
  finding_title: string | null;
  activity_code: string | null;
}

export interface Provenance {
  source_record_id: number;
  source_filename: string;
  source_file_id: number;
  source_system: string;
  external_id: string;
  record_type: string;
  row_number: number;
  locator: string;
  source_revision: number;
  source_timestamp: string | null;
  imported_at: string;
  import_batch_id: number | null;
  payload_sha256: string;
  file_sha256: string;
  apply_status: string;
  raw_payload: Record<string, string>;
}

export interface LinkInfo {
  match_method: string;
  confidence: number;
  relationship_source: string | null;
  declared_by_source_record_id: number | null;
}

export interface SystemInfo {
  app: string;
  version: string;
  environment: string;
  reference_date: string;
  lookahead_weeks: number;
  database: string;
  max_upload_mb: number;
  ai_enabled: boolean;
  ai_model: string;
  audit_events: number;
  synthetic_data_notice: string;
  identity_notice: string;
}
