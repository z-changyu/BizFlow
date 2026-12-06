import type {
  AgentRunStatus,
  AmountMode,
  ClosePrecision,
  Opportunity,
  OpportunityStatus,
  ReviewStatus,
  StageCode,
  TaskPriority,
  TaskStatus,
  VisitMethod,
  VisitPurpose,
  VisitStatus,
} from "@/lib/types";

export const STAGES: Array<{
  code: StageCode;
  label: string;
  headerClass: string;
  dotClass: string;
  badgeClass: string;
}> = [
  {
    code: "initial_contact",
    label: "初步接触",
    headerClass: "border-slate-200 bg-slate-50",
    dotClass: "bg-slate-400",
    badgeClass: "bg-slate-100 text-slate-700",
  },
  {
    code: "needs_confirmed",
    label: "需求确认",
    headerClass: "border-sky-200 bg-sky-50",
    dotClass: "bg-sky-500",
    badgeClass: "bg-sky-100 text-sky-700",
  },
  {
    code: "solution_demo",
    label: "方案演示",
    headerClass: "border-violet-200 bg-violet-50",
    dotClass: "bg-violet-500",
    badgeClass: "bg-violet-100 text-violet-700",
  },
  {
    code: "commercial_negotiation",
    label: "报价 / 商务谈判",
    headerClass: "border-amber-200 bg-amber-50",
    dotClass: "bg-amber-500",
    badgeClass: "bg-amber-100 text-amber-700",
  },
  {
    code: "contract_signed",
    label: "合同签署",
    headerClass: "border-emerald-200 bg-emerald-50",
    dotClass: "bg-emerald-500",
    badgeClass: "bg-emerald-100 text-emerald-700",
  },
];

export const STAGE_LABELS: Record<string, string> = Object.fromEntries(
  STAGES.map((stage) => [stage.code, stage.label]),
);

export const STAGE_BADGES: Record<string, string> = Object.fromEntries(
  STAGES.map((stage) => [stage.code, stage.badgeClass]),
);

export const ROLE_LABELS: Record<string, string> = {
  sales: "商务人员",
  sales_manager: "商务负责人",
  hr_ops: "HR / 商务运营",
  admin: "管理员",
};

export const VISIT_STATUS_LABELS: Record<VisitStatus, string> = {
  planned: "计划中",
  completed: "已完成",
  cancelled: "已取消",
};

export const VISIT_PURPOSE_LABELS: Record<VisitPurpose, string> = {
  first_contact: "首次接触",
  needs_confirmed: "需求确认",
  solution_demo: "方案演示",
  commercial_negotiation: "商务谈判",
  delivery_acceptance: "交付验收",
  relationship: "关系维护",
  other: "其他",
};

export const VISIT_METHOD_LABELS: Record<VisitMethod, string> = {
  onsite: "上门",
  remote: "远程会议",
  phone: "电话",
  email: "邮件",
  other: "其他",
};

export const TASK_STATUS_LABELS: Record<TaskStatus, string> = {
  open: "待办",
  done: "已完成",
  cancelled: "已取消",
};

export const TASK_PRIORITY_LABELS: Record<TaskPriority, string> = {
  low: "低",
  normal: "普通",
  high: "高",
};

export const OPPORTUNITY_STATUS_LABELS: Record<OpportunityStatus, string> = {
  open: "推进中",
  won: "赢单",
  lost: "输单",
  on_hold: "暂停",
};

export const AMOUNT_MODE_LABELS: Record<AmountMode, string> = {
  unknown: "待确认",
  single: "单值",
  range: "区间",
};

export const CLOSE_PRECISION_LABELS: Record<ClosePrecision, string> = {
  exact_day: "具体日期",
  month: "月份",
  quarter: "季度",
  half_year: "半年",
  year: "年份",
  unknown: "待确认",
};

export const STAGE_CODES = STAGES.map((stage) => stage.code);

export const AGENT_RUN_STATUS_LABELS: Record<AgentRunStatus, string> = {
  queued: "排队中",
  running: "分析中",
  completed: "已完成",
  failed: "失败",
};

export const REVIEW_STATUS_LABELS: Record<ReviewStatus, string> = {
  pending: "待确认",
  approved: "已采纳",
  approved_with_edits: "修改后采纳",
  rejected: "已拒绝",
  deferred: "已暂缓",
};

export function stageLabel(code: string): string {
  return STAGE_LABELS[code] ?? code;
}

export function isOverdue(dueAt: string | null): boolean {
  return dueAt ? new Date(dueAt).getTime() < Date.now() : false;
}

export function opportunitySummary(opportunity: Opportunity): string {
  return `${opportunity.name} · ${stageLabel(opportunity.stage_code)}`;
}
