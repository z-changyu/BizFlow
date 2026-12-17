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

export type VisitPurpose =
  | "first_contact"
  | "needs_confirmed"
  | "solution_demo"
  | "commercial_negotiation"
  | "delivery_acceptance"
  | "relationship"
  | "other";

export type VisitMethod = "onsite" | "remote" | "phone" | "email" | "other";

export interface Visit {
  id: string;
  customer_id: string;
  primary_contact_id: string | null;
  opportunity_id: string | null;
  purpose: VisitPurpose | null;
  method: VisitMethod | null;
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

export interface Team {
  id: string;
  name: string;
  parent_team_id: string | null;
  manager_user_id: string | null;
  member_count: number;
}

export interface Role {
  id: string;
  role_code: string;
  name: string;
}

export interface AuditLog {
  id: string;
  actor_user_id: string | null;
  actor_name: string | null;
  action: string;
  entity_type: string;
  entity_id: string | null;
  before_snapshot: Record<string, unknown> | null;
  after_snapshot: Record<string, unknown> | null;
  request_id: string | null;
  created_at: string;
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

export type AgentRunStatus = "queued" | "running" | "completed" | "failed";
export type ReviewStatus =
  | "pending"
  | "approved"
  | "approved_with_edits"
  | "rejected"
  | "deferred";
export type ReviewDecision =
  | "approve"
  | "approve_with_edits"
  | "reject"
  | "defer";

export interface Evidence {
  attachment_id: string | null;
  locator_type: string | null;
  locator: Record<string, unknown>;
  source_text: string | null;
}

export interface DiffField {
  field_group: string;
  field: string;
  old_value: unknown;
  new_value: unknown;
  source_text: string | null;
  evidence: Evidence | null;
  confidence: number;
  requires_confirmation: boolean;
  validation_errors: string[];
}

export interface DiffTask {
  title: string;
  due_at: string | null;
  priority: TaskPriority;
  evidence: Evidence | null;
}

export interface AgentDiff {
  fields: DiffField[];
  customer_candidates: Array<{
    id: string;
    name: string;
    industry: string | null;
  }>;
  opportunity_candidates: Array<{
    id: string;
    name: string;
    stage_code: string;
    status: string;
    version: number;
  }>;
  target_opportunity_id: string | null;
  tasks: DiffTask[];
  summary: string | null;
  warnings: string[];
  confidence_policy_version: string;
}

export interface TokenUsage {
  prompt_tokens: number;
  completion_tokens: number;
  total_tokens: number;
  cached_tokens: number;
  calls: number;
}

export interface AgentRun {
  id: string;
  visit_id: string;
  status: AgentRunStatus;
  review_status: ReviewStatus;
  provider: string | null;
  model: string | null;
  prompt_version: string | null;
  schema_version: string | null;
  workflow_version: string | null;
  confidence_policy_version: string | null;
  diff: AgentDiff | null;
  output: Record<string, unknown> | null;
  usage: TokenUsage | null;
  cost: string | null;
  cost_currency: string | null;
  created_at: string;
  updated_at: string;
}

export interface ReviewTaskInput {
  title: string;
  assignee_id?: string | null;
  due_at?: string | null;
  priority: TaskPriority;
}

export interface ReviewChanges {
  name?: string;
  status?: OpportunityStatus;
  stage_code?: StageCode;
  amount_group?: Record<string, unknown>;
  expected_close_group?: Record<string, unknown>;
}

export interface ReviewResult {
  agent_run_id: string;
  decision: ReviewDecision;
  review_status: ReviewStatus;
  opportunity: Opportunity | null;
  opportunity_created: boolean;
  changed_groups: string[];
  task_ids: string[];
  replayed: boolean;
}

export interface Notification {
  id: string;
  type: string;
  title: string;
  body: string | null;
  link: string | null;
  read_at: string | null;
  created_at: string;
}

export type OutboxStatus = "pending" | "delivering" | "delivered" | "dead";

export interface OutboxEvent {
  id: string;
  event_type: string;
  aggregate_type: string;
  aggregate_id: string | null;
  payload: Record<string, unknown>;
  dedupe_key: string;
  status: OutboxStatus;
  attempts: number;
  next_attempt_at: string;
  last_error: string | null;
  created_at: string;
  delivered_at: string | null;
}

export interface TrendPoint {
  date: string;
  count: number;
}

export interface StageMetric {
  stage_code: string;
  count: number;
  amount_total: string | null;
  amount_known_count: number;
  amount_unknown_count: number;
}

export interface StageDwell {
  stage_code: string;
  avg_days: number;
  sample_size: number;
}

export interface TaskMetrics {
  open_count: number;
  overdue_count: number;
  overdue_rate: number | null;
  completed_in_range: number;
}

export interface TeamMetric {
  team_id: string;
  team_name: string;
  member_count: number;
  visit_count: number;
  opportunity_count: number;
  amount_total: string | null;
  overdue_task_count: number;
}

export interface DashboardMetrics {
  days: number;
  start_date: string;
  end_date: string;
  /** Instant the snapshot was computed at; pin it via the `as_of` query param. */
  as_of: string;
  currency: string;
  amount_total: string | null;
  amount_known_count: number;
  amount_unknown_count: number;
  visit_trend: TrendPoint[];
  stage_distribution: StageMetric[];
  stage_dwell: StageDwell[];
  tasks: TaskMetrics;
  teams: TeamMetric[];
}

export interface HrTeamMetric {
  team_id: string;
  team_name: string;
  member_count: number;
  visit_count: number;
  opportunity_count: number;
  stage_distribution: Record<string, number>;
  task_completion_rate: number | null;
  overdue_rate: number | null;
}

export interface HrDashboard {
  days: number;
  start_date: string;
  end_date: string;
  teams: HrTeamMetric[];
  suppressed_team_count: number;
}

export interface VisitEffectivenessSummary {
  completed_visits: number;
  covered_customers: number;
  assigned_customers: number;
  coverage_rate: number | null;
  linked_visits: number;
  opportunity_coverage_rate: number | null;
  repeat_groups: number;
  progressed_groups: number;
  push_rate: number | null;
  no_progress_groups: number;
  effective_visits: number;
  effective_visit_rate: number | null;
  avg_days_between_visits: number | null;
  won_opportunities: number;
}

export interface VisitPersonMetric {
  owner_user_id: string | null;
  owner_name: string;
  team_name: string | null;
  visits: number;
  covered_customers: number;
  assigned_customers: number;
  coverage_rate: number | null;
  repeat_groups: number;
  progressed_groups: number;
  push_rate: number | null;
  no_progress_groups: number;
}

export interface VisitTeamMetric {
  team_id: string | null;
  team_name: string;
  visits: number;
  covered_customers: number;
  assigned_customers: number;
  coverage_rate: number | null;
  repeat_groups: number;
  progressed_groups: number;
  push_rate: number | null;
  no_progress_groups: number;
}

export interface VisitSegmentMetric {
  team_id: string | null;
  team_name: string;
  industry: string;
  visits: number;
  covered_customers: number;
  repeat_groups: number;
  progressed_groups: number;
  push_rate: number | null;
}

export interface VisitRepeatGroup {
  customer_id: string;
  customer_name: string;
  industry: string;
  opportunity_id: string | null;
  opportunity_name: string | null;
  owner_user_id: string | null;
  owner_name: string;
  team_id: string | null;
  team_name: string | null;
  visit_count: number;
  last_visit_at: string;
  last_visit_id: string;
  visit_ids: string[];
  current_stage: string | null;
  progressed: boolean;
  progress_type: string | null;
  progress_at: string | null;
  progress_evidence: string | null;
  no_progress_days: number;
  action: string;
  action_label: string;
}

export interface VisitActionSummary {
  action: string;
  label: string;
  description: string;
  group_count: number;
  customer_count: number;
  max_no_progress_days: number;
}

export interface VisitRepeatGroupPage {
  items: VisitRepeatGroup[];
  total: number;
  limit: number;
  offset: number;
  action_summary: VisitActionSummary[];
}

export interface VisitDataQuality {
  visits_missing_opportunity: number;
  visits_missing_purpose: number;
  visits_missing_method: number;
  opportunities_missing_amount: number;
  opportunities_missing_close: number;
  stale_opportunities: number;
}

export interface VisitEffectiveness {
  days: number;
  start_date: string;
  end_date: string;
  progress_window_days: number;
  definition_version: string;
  summary: VisitEffectivenessSummary;
  people: VisitPersonMetric[];
  teams: VisitTeamMetric[];
  segments: VisitSegmentMetric[];
  repeat_groups: VisitRepeatGroup[];
  action_summary: VisitActionSummary[];
  data_quality: VisitDataQuality;
  suppressed_team_count: number;
}

export interface Baseline {
  id: string;
  metric_key: string;
  value: string;
  unit: string;
  sample_size: number;
  notes: string | null;
  collected_at: string;
  created_by: string | null;
}

export interface GoalPeriod {
  start_date: string;
  end_date: string;
  days: number;
  elapsed_days: number;
  time_progress: number;
  prior_start_date: string;
  prior_end_date: string;
}

export interface GoalScope {
  team_id: string | null;
  team_name: string | null;
  owner_id: string | null;
  owner_name: string | null;
}

export interface GoalMetric {
  metric_key: string;
  label: string;
  unit: string;
  current_value: string | null;
  target_value: string | null;
  target_scope: string | null;
  achievement_rate: number | null;
  time_progress: number;
  status: "good" | "slow" | "neutral";
  status_text: string;
  prior_value: string | null;
  yoy_rate: number | null;
  known_count: number;
  unknown_count: number;
  incomplete: boolean;
  formula: string;
  source: string;
}

export interface GoalDashboard {
  definition_version: string;
  generated_at: string;
  currency: string;
  scope: GoalScope;
  period: GoalPeriod;
  metrics: GoalMetric[];
}

export interface MetricTarget {
  id: string;
  metric_key: string;
  scope_type: "global" | "team" | "owner";
  team_id: string | null;
  owner_user_id: string | null;
  period_start: string;
  period_end: string;
  target_value: string;
  unit: string;
  notes: string | null;
  created_by: string | null;
  created_at: string;
  updated_at: string;
}

export interface GoalTargetMetricOption {
  key: string;
  label: string;
  unit: string;
  formula: string;
  source: string;
}

export interface GoalTargetScopeOption {
  id: string;
  name: string;
  team_id: string | null;
}

export interface GoalTargetOptions {
  metrics: GoalTargetMetricOption[];
  teams: GoalTargetScopeOption[];
  owners: GoalTargetScopeOption[];
}

export interface MetricDefinition {
  key: string;
  module: string;
  label: string;
  formula: string;
  source: string;
  exclusions: string | null;
}

export interface DashboardDefinitions {
  definition_version: string;
  generated_at: string;
  currency: string;
  amount_unit: string;
  versions: Record<string, string>;
  notes: string[];
  items: MetricDefinition[];
}
