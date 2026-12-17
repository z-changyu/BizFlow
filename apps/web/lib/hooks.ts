"use client";

import { useEffect } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";

import { apiFetch, apiFetchWithTotal } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import type {
  AgentRun,
  Attachment,
  AuditLog,
  Baseline,
  Contact,
  Customer,
  DashboardDefinitions,
  DashboardMetrics,
  DashboardOverview,
  GoalDashboard,
  GoalTargetOptions,
  HrDashboard,
  MetricTarget,
  Notification,
  Opportunity,
  OutboxEvent,
  Role,
  Task,
  Team,
  UserSummary,
  Visit,
  VisitEffectiveness,
  VisitRepeatGroupPage,
} from "@/lib/types";

function qs(params: Record<string, string | number | boolean | undefined>) {
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined && value !== "") {
      search.set(key, String(value));
    }
  }
  return search.toString();
}

export function useCustomers(
  params: { q?: string; status?: string; limit?: number; offset?: number } = {},
) {
  const query = useQuery({
    queryKey: ["customers", params],
    queryFn: () =>
      apiFetchWithTotal<Customer[]>(`/customers?${qs({ limit: 200, ...params })}`),
  });
  return { ...query, data: query.data?.items, total: query.data?.total ?? null };
}

export function useCustomerMap() {
  const query = useCustomers();
  const map = new Map<string, Customer>();
  for (const customer of query.data ?? []) {
    map.set(customer.id, customer);
  }
  return { ...query, map };
}

export function useContacts(customerId?: string) {
  return useQuery({
    queryKey: ["contacts", customerId ?? "all"],
    queryFn: () =>
      apiFetch<Contact[]>(
        `/contacts?${qs({ limit: 200, customer_id: customerId })}`,
      ),
  });
}

export function useVisits(
  params: {
    customer_id?: string;
    status?: string;
    limit?: number;
    offset?: number;
  } = {},
) {
  const query = useQuery({
    queryKey: ["visits", params],
    queryFn: () =>
      apiFetchWithTotal<Visit[]>(`/visits?${qs({ limit: 200, ...params })}`),
  });
  return { ...query, data: query.data?.items, total: query.data?.total ?? null };
}

export function useVisit(visitId: string) {
  return useQuery({
    queryKey: ["visits", visitId],
    queryFn: () => apiFetch<Visit>(`/visits/${visitId}`),
    enabled: Boolean(visitId),
  });
}

export function useAttachments(visitId: string) {
  return useQuery({
    queryKey: ["attachments", visitId],
    queryFn: () =>
      apiFetch<Attachment[]>(`/visits/${visitId}/attachments`),
    enabled: Boolean(visitId),
    refetchInterval: (query) => {
      const data = query.state.data;
      const parsing = data?.some(
        (item) =>
          item.parse_status === "pending" || item.parse_status === "processing",
      );
      return parsing ? 2000 : false;
    },
  });
}

export function useOpportunities(
  params: {
    customer_id?: string;
    stage_code?: string;
    status?: string;
    q?: string;
    limit?: number;
    offset?: number;
  } = {},
) {
  const query = useQuery({
    queryKey: ["opportunities", params],
    queryFn: () =>
      apiFetchWithTotal<Opportunity[]>(
        `/opportunities?${qs({ limit: 200, ...params })}`,
      ),
  });
  return { ...query, data: query.data?.items, total: query.data?.total ?? null };
}

export function useOpportunityMap() {
  const query = useOpportunities();
  const map = new Map<string, Opportunity>();
  for (const opportunity of query.data ?? []) {
    map.set(opportunity.id, opportunity);
  }
  return { ...query, map };
}

export function useTasks(
  params: {
    status?: string;
    assignee_id?: string;
    opportunity_id?: string;
    overdue?: boolean;
    limit?: number;
    offset?: number;
  } = {},
) {
  const query = useQuery({
    queryKey: ["tasks", params],
    queryFn: () =>
      apiFetchWithTotal<Task[]>(`/tasks?${qs({ limit: 200, ...params })}`),
  });
  return { ...query, data: query.data?.items, total: query.data?.total ?? null };
}

export function useUsers(enabled = true) {
  return useQuery({
    queryKey: ["users"],
    queryFn: () => apiFetch<UserSummary[]>("/users?limit=200"),
    enabled,
  });
}

export function useRoles(enabled = true) {
  return useQuery({
    queryKey: ["roles"],
    queryFn: () => apiFetch<Role[]>("/roles"),
    enabled,
  });
}

export function useTeams(enabled = true) {
  return useQuery({
    queryKey: ["teams"],
    queryFn: () => apiFetch<Team[]>("/teams"),
    enabled,
  });
}

export function useAuditLogs(enabled = true) {
  return useQuery({
    queryKey: ["audit-logs"],
    queryFn: () => apiFetch<AuditLog[]>("/audit-logs?limit=100"),
    enabled,
  });
}

export function useUserMap(enabled = true) {
  const { user } = useAuth();
  const query = useUsers(enabled);
  const map = new Map<string, string>();
  if (user) map.set(user.id, user.name);
  for (const item of query.data ?? []) {
    map.set(item.id, item.name);
  }
  return map;
}

export function useDashboardOverview() {
  return useQuery({
    queryKey: ["dashboard", "overview"],
    queryFn: () => apiFetch<DashboardOverview>("/dashboard/overview"),
  });
}

export function useDashboardMetrics(
  days = 90,
  params: { team_id?: string; owner_id?: string } = {},
) {
  return useQuery({
    queryKey: ["dashboard", "metrics", days, params],
    queryFn: () =>
      apiFetch<DashboardMetrics>(
        `/dashboard/metrics?${qs({ days, ...params })}`,
      ),
  });
}

export function useGoals(
  params: {
    team_id?: string;
    owner_id?: string;
    period_start?: string;
    period_end?: string;
  } = {},
) {
  return useQuery({
    queryKey: ["dashboard", "goals", params],
    queryFn: () => apiFetch<GoalDashboard>(`/dashboard/goals?${qs(params)}`),
  });
}

export function useGoalTargets(metricKey?: string) {
  return useQuery({
    queryKey: ["dashboard", "goal-targets", metricKey ?? "all"],
    queryFn: () =>
      apiFetch<MetricTarget[]>(
        `/dashboard/goals/targets?${qs({ metric_key: metricKey })}`,
      ),
  });
}

export function useGoalTargetOptions(enabled = true) {
  return useQuery({
    queryKey: ["dashboard", "goal-target-options"],
    queryFn: () =>
      apiFetch<GoalTargetOptions>("/dashboard/goals/target-options"),
    enabled,
  });
}

export function useDashboardDefinitions() {
  return useQuery({
    queryKey: ["dashboard", "definitions"],
    queryFn: () => apiFetch<DashboardDefinitions>("/dashboard/definitions"),
    staleTime: 5 * 60 * 1000,
  });
}

export function useVisitEffectiveness(
  days = 90,
  params: { team_id?: string; owner_id?: string; industry?: string } = {},
) {
  return useQuery({
    queryKey: ["dashboard", "visit-effectiveness", days, params],
    queryFn: () =>
      apiFetch<VisitEffectiveness>(
        `/dashboard/visit-effectiveness?${qs({ days, ...params })}`,
      ),
  });
}

export function useVisitEffectivenessGroups(
  days = 90,
  params: {
    team_id?: string;
    owner_id?: string;
    industry?: string;
    action?: string;
    progress?: string;
    q?: string;
    limit?: number;
    offset?: number;
  } = {},
) {
  return useQuery({
    queryKey: ["dashboard", "visit-effectiveness-groups", days, params],
    queryFn: () =>
      apiFetch<VisitRepeatGroupPage>(
        `/dashboard/visit-effectiveness/groups?${qs({ days, ...params })}`,
      ),
  });
}

export function useHrDashboard(days = 90) {
  return useQuery({
    queryKey: ["dashboard", "hr", days],    queryFn: () => apiFetch<HrDashboard>(`/dashboard/hr?days=${days}`),
  });
}

export function useBaselines() {
  return useQuery({
    queryKey: ["dashboard", "baselines"],
    queryFn: () => apiFetch<Baseline[]>("/dashboard/baselines?limit=50"),
  });
}

export function useAgentRuns(visitId: string) {
  return useQuery({
    queryKey: ["agent-runs", "visit", visitId],
    queryFn: () => apiFetch<AgentRun[]>(`/visits/${visitId}/agent-runs`),
    enabled: Boolean(visitId),
    refetchInterval: (query) => {
      const runs = query.state.data;
      const active = runs?.some(
        (run) => run.status === "queued" || run.status === "running",
      );
      return active ? 2000 : false;
    },
  });
}

export function useAgentRun(runId: string) {
  return useQuery({
    queryKey: ["agent-runs", runId],
    queryFn: () => apiFetch<AgentRun>(`/agent-runs/${runId}`),
    enabled: Boolean(runId),
    refetchInterval: (query) => {
      const status = query.state.data?.status;
      return status === "queued" || status === "running" ? 2000 : false;
    },
  });
}

export function useAgentRunEvents(runId: string | undefined, enabled = true) {
  const queryClient = useQueryClient();

  useEffect(() => {
    if (!runId || !enabled || typeof window === "undefined") return;
    const source = new EventSource(`/api/agent-runs/${runId}/events`);
    const refresh = () => {
      void queryClient.invalidateQueries({
        queryKey: ["agent-runs", runId],
      });
    };
    const onDone = () => {
      refresh();
      source.close();
    };
    source.addEventListener("agent.node.completed", refresh);
    source.addEventListener("agent.run.completed", onDone);
    source.addEventListener("agent.run.failed", onDone);
    return () => source.close();
  }, [runId, enabled, queryClient]);
}

export function useOpportunity(opportunityId?: string | null) {
  return useQuery({
    queryKey: ["opportunities", opportunityId],
    queryFn: () => apiFetch<Opportunity>(`/opportunities/${opportunityId}`),
    enabled: Boolean(opportunityId),
  });
}

export function useNotifications(enabled = true) {
  return useQuery({
    queryKey: ["notifications"],
    queryFn: () => apiFetch<Notification[]>("/notifications?limit=20"),
    enabled,
  });
}

export function useOutboxEvents(status = "dead", enabled = true) {
  return useQuery({
    queryKey: ["outbox", status],
    queryFn: () =>
      apiFetch<OutboxEvent[]>(`/outbox?status=${status}&limit=100`),
    enabled,
  });
}
