export type RoleCode = "sales" | "sales_manager" | "hr_ops" | "admin";

export interface User {
  id: string;
  email: string;
  name: string;
  role_code: RoleCode;
  team_id: string | null;
}

export interface AuthResponse {
  user: User;
  csrf_token: string;
}

export interface Customer {
  id: string;
  name: string;
  industry: string | null;
  region: string | null;
  owner_user_id: string | null;
  team_id: string | null;
  status: "active" | "inactive";
  version: number;
}

export interface Contact {
  id: string;
  customer_id: string;
  name: string;
  title: string | null;
  email: string | null;
  phone: string | null;
  decision_role: string | null;
}

export type VisitStatus = "planned" | "completed" | "cancelled";

export interface Visit {
  id: string;
  customer_id: string;
  primary_contact_id: string | null;
  owner_user_id: string | null;
  team_id: string | null;
  visit_at: string;
  raw_notes: string | null;
  status: VisitStatus;
}

export type StageCode =
  | "initial_contact"
  | "needs_confirmed"
  | "solution_demo"
  | "commercial_negotiation"
  | "contract_signed";

export type OpportunityStatus = "open" | "won" | "lost" | "on_hold";
export type AmountMode = "unknown" | "single" | "range";
export type ClosePrecision =
  | "exact_day"
  | "month"
  | "quarter"
  | "half_year"
  | "year"
  | "unknown";

export interface Opportunity {
  id: string;
  customer_id: string;
  name: string;
  owner_user_id: string | null;
  team_id: string | null;
  stage_code: StageCode;
  status: OpportunityStatus;
  amount_mode: AmountMode;
  amount_value: string | null;
  amount_min_value: string | null;
  amount_max_value: string | null;
  amount_currency: string | null;
  amount_is_estimate: boolean | null;
  expected_close_start: string | null;
  expected_close_end: string | null;
  expected_close_precision: ClosePrecision;
  version: number;
}

export interface OpportunityUpdateResult {
  opportunity: Opportunity;
  changed_groups: string[];
}

export interface StageEvent {
  id: string;
  from_stage: string | null;
  to_stage: string;
  changed_by: string | null;
  changed_at: string;
  source_visit_id: string | null;
  change_reason: string | null;
}

export type TaskStatus = "open" | "done" | "cancelled";
export type TaskPriority = "low" | "normal" | "high";

export interface Task {
  id: string;
  opportunity_id: string | null;
  visit_id: string | null;
  assignee_id: string | null;
  created_by: string | null;
  due_at: string | null;
  title: string;
  status: TaskStatus;
  priority: TaskPriority;
}

export interface UserSummary {
  id: string;
  name: string;
  email: string;
  role_code: RoleCode;
  team_id: string | null;
}

export interface DashboardOverview {
  customer_count: number;
  visit_count: number;
  opportunity_count: number;
  open_task_count: number;
  overdue_task_count: number;
}

export type ParseStatus =
  | "pending"
  | "processing"
  | "succeeded"
  | "partial"
  | "failed";

export interface ParseReport {
  parser_type?: string;
  parser_version?: string;
  total_pages?: number | null;
  parsed_pages?: number;
  ocr_pages?: number;
  low_text_pages?: number[];
  failed_pages?: number[];
  docx_image_count?: number;
  block_count?: number | null;
  coverage?: number | null;
  error_code?: string | null;
  error_message?: string | null;
  warnings?: string[];
  completed_at?: string;
}

export interface Attachment {
  id: string;
  visit_id: string;
  filename: string;
  mime_type: string;
  file_size: number;
  parse_status: ParseStatus;
  parser_type: string | null;
  parse_report: ParseReport | null;
  created_at: string;
}

export interface AttachmentReport {
  attachment_id: string;
  filename: string;
  parse_status: ParseStatus;
  parser_type: string | null;
  report: ParseReport | null;
  page_count: number;
  block_count: number;
}
