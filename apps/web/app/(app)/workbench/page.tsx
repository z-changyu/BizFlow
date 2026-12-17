"use client";

import { useState } from "react";
import Link from "next/link";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle,
  ArrowUpRight,
  CalendarClock,
  Download,
  LayoutGrid,
  ListChecks,
  Timer,
  TrendingUp,
  Users,
  Wallet,
} from "lucide-react";

import {
  Alert,
  Badge,
  Button,
  Card,
  CardContent,
  CardHeader,
  CardTitle,
  EmptyState,
  Field,
  Input,
  PageHeader,
  Select,
  Skeleton,
  StatCard,
} from "@/components/ui";
import { ApiError, apiFetch } from "@/lib/api";
import { GoalsSection } from "@/components/goal-progress";
import { DefinitionFooter } from "@/components/definition-footer";
import { PartialMark } from "@/components/data-cell";
import { VisitEffectivenessPanel } from "@/components/visit-effectiveness-panel";
import { useAuth } from "@/lib/auth";
import {
  isOverdue,
  STAGE_LABELS,
  TASK_PRIORITY_LABELS,
  VISIT_STATUS_LABELS,
} from "@/lib/constants";
import { formatDate, formatDateTime, formatDays, formatMoney, formatRate } from "@/lib/format";
import {
  useBaselines,
  useCustomerMap,
  useDashboardMetrics,
  useDashboardOverview,
  useHrDashboard,
  useOpportunities,
  useTasks,
  useUserMap,
  useVisits,
} from "@/lib/hooks";
import type { Baseline, DashboardMetrics, HrDashboard } from "@/lib/types";

export default function WorkbenchPage() {
  const { user } = useAuth();
  if (!user) return null;
  if (user.role_code === "hr_ops") return <HrOverview />;
  return <BusinessWorkbench />;
}

function BusinessWorkbench() {
  const { user } = useAuth();
  const [scope, setScope] = useState<DrillScope>({});
  const customers = useCustomerMap();
  const opportunities = useOpportunities();
  const tasks = useTasks({ status: "open" });
  const visits = useVisits();
  const metrics = useDashboardMetrics(90, {
    team_id: scope.teamId,
    owner_id: scope.ownerId,
  });
  const baselines = useBaselines();
  const canSeeUsers =
    user?.role_code === "sales_manager" || user?.role_code === "admin";
  const userMap = useUserMap(canSeeUsers);

  const openTasks = tasks.data ?? [];
  const overdue = openTasks.filter((task) => isOverdue(task.due_at));
  const recentVisits = (visits.data ?? []).slice(0, 5);
  const upcomingTasks = openTasks.slice(0, 5);
  const error =
    customers.error ??
    opportunities.error ??
    tasks.error ??
    visits.error ??
    metrics.error;

  return (
    <div className="space-y-6">
      <PageHeader
        title={`你好，${user?.name ?? ""}`}
        description="今天要推进的客户、商机与任务都在这里。"
        actions={
          <Link
            href="/customers"
            className="inline-flex h-10 items-center gap-2 rounded-lg bg-indigo-600 px-4 text-sm font-medium text-white shadow-sm transition hover:bg-indigo-700"
          >
            进入客户工作台
            <ArrowUpRight className="h-4 w-4" />
          </Link>
        }
      />

      {error ? <Alert>{error.message}</Alert> : null}

      <ScopeBreadcrumb scope={scope} onChange={setScope} />

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard
          label="客户"
          value={customers.isLoading ? <Skeleton className="h-7 w-12" /> : customers.map.size}
          hint="当前数据范围内"
          icon={<Users className="h-5 w-5" />}
          tone="indigo"
        />
        <StatCard
          label="商机"
          value={
            opportunities.isLoading ? (
              <Skeleton className="h-7 w-12" />
            ) : (
              opportunities.data?.length ?? 0
            )
          }
          hint="固定五阶段漏斗"
          icon={<LayoutGrid className="h-5 w-5" />}
          tone="sky"
        />
        <StatCard
          label="待办任务"
          value={tasks.isLoading ? <Skeleton className="h-7 w-12" /> : openTasks.length}
          hint="需要跟进"
          icon={<ListChecks className="h-5 w-5" />}
          tone="amber"
        />
        <StatCard
          label="逾期任务"
          value={tasks.isLoading ? <Skeleton className="h-7 w-12" /> : overdue.length}
          hint={overdue.length > 0 ? "建议今天处理" : "暂无逾期"}
          icon={<AlertTriangle className="h-5 w-5" />}
          tone={overdue.length > 0 ? "amber" : "emerald"}
        />
      </div>

      <GoalsSection teamId={scope.teamId} ownerId={scope.ownerId} />

      <BusinessMetricsSection
        metrics={metrics.data}
        loading={metrics.isLoading}
        ownerId={scope.ownerId}
        onSelectTeam={(teamId, teamName) => setScope({ teamId, teamName })}
      />

      <VisitEffectivenessPanel
        teamId={scope.teamId}
        ownerId={scope.ownerId}
        onSelectTeam={(teamId, teamName) => setScope({ teamId, teamName })}
        onSelectOwner={(ownerId, ownerName) =>
          setScope((current) => ({ ...current, ownerId, ownerName }))
        }
      />

      <BaselineSummary baselines={baselines.data ?? []} />

      <div className="grid gap-3 sm:grid-cols-3">
        <QuickAction
          href="/customers"
          icon={<Users className="h-4 w-4" />}
          title="客户管理"
          description="客户、联系人、拜访时间线"
        />
        <QuickAction
          href="/visits"
          icon={<CalendarClock className="h-4 w-4" />}
          title="记录拜访"
          description="沉淀纪要，作为后续证据"
        />
        <QuickAction
          href="/opportunities"
          icon={<LayoutGrid className="h-4 w-4" />}
          title="商机漏斗"
          description="五阶段 Kanban 与金额字段组"
        />
      </div>

      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <div>
              <CardTitle>最近拜访</CardTitle>
              <p className="mt-1 text-xs text-slate-500">
                最近 5 条客户拜访记录
              </p>
            </div>
            <Link
              href="/visits"
              className="text-xs font-medium text-indigo-600 hover:text-indigo-700"
            >
              查看全部
            </Link>
          </CardHeader>
          <CardContent>
            {visits.isLoading ? (
              <div className="space-y-3">
                <Skeleton className="h-12 w-full" />
                <Skeleton className="h-12 w-full" />
                <Skeleton className="h-12 w-full" />
              </div>
            ) : recentVisits.length === 0 ? (
              <EmptyState
                title="还没有拜访记录"
                description="从客户详情或拜访页记录第一次沟通。"
              />
            ) : (
              <ul className="divide-y divide-slate-100">
                {recentVisits.map((visit) => {
                  const customer = customers.map.get(visit.customer_id);
                  return (
                    <li key={visit.id} className="flex items-start justify-between gap-3 py-3">
                      <div className="min-w-0">
                        <p className="truncate text-xs font-medium text-slate-800">
                          {customer?.name ?? "未知客户"}
                        </p>
                        <p className="mt-1 line-clamp-1 text-[11px] text-slate-500">
                          {visit.raw_notes || "暂无纪要"}
                        </p>
                      </div>
                      <div className="shrink-0 text-right">
                        <Badge
                          tone={visit.status === "completed" ? "emerald" : "sky"}
                        >
                          {VISIT_STATUS_LABELS[visit.status]}
                        </Badge>
                        <p className="mt-1 text-[10px] text-slate-400">
                          {formatDate(visit.visit_at)}
                        </p>
                      </div>
                    </li>
                  );
                })}
              </ul>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <div>
              <CardTitle>待办任务</CardTitle>
              <p className="mt-1 text-xs text-slate-500">
                按截止时间排序，优先处理逾期项
              </p>
            </div>
            <Link
              href="/tasks"
              className="text-xs font-medium text-indigo-600 hover:text-indigo-700"
            >
              查看全部
            </Link>
          </CardHeader>
          <CardContent>
            {tasks.isLoading ? (
              <div className="space-y-3">
                <Skeleton className="h-12 w-full" />
                <Skeleton className="h-12 w-full" />
                <Skeleton className="h-12 w-full" />
              </div>
            ) : upcomingTasks.length === 0 ? (
              <EmptyState
                title="暂无待办任务"
                description="经理可以在任务页给团队分配跟进任务。"
              />
            ) : (
              <ul className="divide-y divide-slate-100">
                {upcomingTasks.map((task) => {
                  const late = isOverdue(task.due_at);
                  return (
                    <li key={task.id} className="flex items-start justify-between gap-3 py-3">
                      <div className="min-w-0">
                        <p className="truncate text-xs font-medium text-slate-800">
                          {task.title}
                        </p>
                        <p className="mt-1 text-[11px] text-slate-500">
                          {userMap.get(task.assignee_id ?? "") ?? "—"}
                          {task.due_at ? ` · 截止 ${formatDateTime(task.due_at)}` : ""}
                        </p>
                      </div>
                      <Badge tone={late ? "rose" : "slate"}>
                        {late ? "已逾期" : TASK_PRIORITY_LABELS[task.priority]}
                      </Badge>
                    </li>
                  );
                })}
              </ul>
            )}
          </CardContent>
        </Card>
      </div>

      <DefinitionFooter periodLabel="近 90 天滚动窗口" />
    </div>
  );
}

type DrillScope = {
  teamId?: string;
  teamName?: string;
  ownerId?: string;
  ownerName?: string;
};

function ScopeBreadcrumb({
  scope,
  onChange,
}: {
  scope: DrillScope;
  onChange: (next: DrillScope) => void;
}) {
  if (!scope.teamId && !scope.ownerId) return null;
  return (
    <nav
      aria-label="数据范围"
      data-testid="scope-breadcrumb"
      className="flex flex-wrap items-center gap-2 rounded-xl border border-slate-200 bg-white px-3 py-2 text-xs text-slate-500"
    >
      <button
        type="button"
        onClick={() => onChange({})}
        className="font-medium text-slate-600 hover:text-indigo-600"
      >
        全部数据范围
      </button>
      {scope.teamId ? (
        <>
          <span aria-hidden="true" className="text-slate-300">
            /
          </span>
          <button
            type="button"
            onClick={() =>
              onChange({ teamId: scope.teamId, teamName: scope.teamName })
            }
            className="font-medium text-slate-600 hover:text-indigo-600"
          >
            {scope.teamName ?? "团队"}
          </button>
        </>
      ) : null}
      {scope.ownerId ? (
        <>
          <span aria-hidden="true" className="text-slate-300">
            /
          </span>
          <span className="font-semibold text-slate-800">
            {scope.ownerName ?? "负责人"}
          </span>
        </>
      ) : null}
      <button
        type="button"
        onClick={() =>
          scope.ownerId
            ? onChange({ teamId: scope.teamId, teamName: scope.teamName })
            : onChange({})
        }
        className="ml-auto inline-flex h-7 items-center gap-1 rounded-lg border border-slate-200 px-2 text-slate-600 transition hover:bg-slate-50"
      >
        <span aria-hidden="true">←</span>
        返回上一级
      </button>
    </nav>
  );
}

function QuickAction({
  href,
  icon,
  title,
  description,
}: {
  href: string;
  icon: React.ReactNode;
  title: string;
  description: string;
}) {
  return (
    <Link
      href={href}
      className="group flex items-start gap-3 rounded-2xl border border-slate-200 bg-white p-4 shadow-sm transition hover:border-indigo-200 hover:shadow"
    >
      <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-slate-100 text-slate-600 transition group-hover:bg-indigo-50 group-hover:text-indigo-600">
        {icon}
      </span>
      <span>
        <span className="block text-xs font-semibold text-slate-800">{title}</span>
        <span className="mt-0.5 block text-[11px] text-slate-500">
          {description}
        </span>
      </span>
    </Link>
  );
}

function MetricBar({
  label,
  value,
  max,
  hint,
}: {
  label: string;
  value: number;
  max: number;
  hint?: React.ReactNode;
}) {
  const width = max > 0 ? Math.max(2, Math.round((value / max) * 100)) : 0;
  return (
    <div>
      <div className="flex items-center justify-between text-xs">
        <span className="text-slate-600">{label}</span>
        <span className="font-medium text-slate-800 tabular-nums">
          {hint ?? value}
        </span>
      </div>
      <div
        className="mt-1 h-2 overflow-hidden rounded-full bg-slate-100"
        role="img"
        aria-label={`${label}：${value}，占最大值 ${max} 的 ${width}%`}
      >
        <div
          className="h-full rounded-full bg-indigo-500"
          style={{ width: `${width}%` }}
        />
      </div>
    </div>
  );
}

function BusinessMetricsSection({
  metrics,
  loading,
  ownerId,
  onSelectTeam,
}: {
  metrics?: DashboardMetrics;
  loading: boolean;
  ownerId?: string;
  onSelectTeam?: (teamId: string, teamName: string) => void;
}) {
  if (loading) {
    return (
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        {Array.from({ length: 4 }).map((_, index) => (
          <Skeleton key={index} className="h-28 w-full" />
        ))}
      </div>
    );
  }
  if (!metrics) return null;
  const maxTrend = Math.max(1, ...metrics.visit_trend.map((item) => item.count));
  const maxStage = Math.max(
    1,
    ...metrics.stage_distribution.map((item) => item.count),
  );
  const dwellSamples = metrics.stage_dwell.reduce(
    (sum, item) => sum + item.sample_size,
    0,
  );
  const avgDwell =
    dwellSamples > 0
      ? metrics.stage_dwell.reduce(
          (sum, item) => sum + item.avg_days * item.sample_size,
          0,
        ) / dwellSamples
      : null;
  return (
    <div data-testid="business-metrics" className="space-y-6">
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard
          label="商机金额"
          value={formatMoney(metrics.amount_total, metrics.currency)}
          hint={`已知金额 ${metrics.amount_known_count} 个，待确认 ${metrics.amount_unknown_count} 个`}
          icon={<Wallet className="h-5 w-5" />}
          tone="emerald"
        />
        <StatCard
          label="任务逾期率"
          value={formatRate(metrics.tasks.overdue_rate)}
          hint={`逾期 ${metrics.tasks.overdue_count} / 待办 ${metrics.tasks.open_count}`}
          icon={<AlertTriangle className="h-5 w-5" />}
          tone={metrics.tasks.overdue_count > 0 ? "amber" : "emerald"}
        />
        <StatCard
          label="阶段平均停留"
          value={formatDays(avgDwell)}
          hint="按阶段事件加权"
          icon={<Timer className="h-5 w-5" />}
          tone="sky"
        />
        <StatCard
          label="近 90 天完成"
          value={metrics.tasks.completed_in_range}
          hint="已完成任务"
          icon={<TrendingUp className="h-5 w-5" />}
          tone="indigo"
        />
      </div>

      <div className="grid gap-6 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <CardHeader>
            <div>
              <CardTitle>拜访趋势</CardTitle>
              <p className="mt-1 text-xs text-slate-500">
                {metrics.start_date} ~ {metrics.end_date}，按日统计
              </p>
            </div>
          </CardHeader>
          <CardContent>
            <div
              className="flex h-40 items-end gap-1"
              role="img"
              aria-label={`${metrics.start_date} 至 ${metrics.end_date} 的每日拜访量，共 ${metrics.visit_trend.length} 天，合计 ${metrics.visit_trend.reduce(
                (sum, point) => sum + point.count,
                0,
              )} 次，单日最高 ${maxTrend} 次`}
            >
              {metrics.visit_trend.map((point) => (
                <div
                  key={point.date}
                  title={`${point.date}: ${point.count}`}
                  className="flex-1 rounded-t bg-indigo-400/80 transition hover:bg-indigo-600"
                  style={{
                    height: `${Math.max(
                      point.count > 0 ? 4 : 0,
                      (point.count / maxTrend) * 100,
                    )}%`,
                  }}
                />
              ))}
            </div>
            <div className="mt-2 flex justify-between text-[10px] text-slate-400">
              <span>{metrics.visit_trend[0]?.date}</span>
              <span>{metrics.visit_trend.at(-1)?.date}</span>
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>阶段分布</CardTitle>
          </CardHeader>
          <CardContent className="space-y-3">
            {metrics.stage_distribution.length === 0 ? (
              <EmptyState title="暂无商机" />
            ) : (
              metrics.stage_distribution.map((item) => (
                <MetricBar
                  key={item.stage_code}
                  label={STAGE_LABELS[item.stage_code] ?? item.stage_code}
                  value={item.count}
                  max={maxStage}
                  hint={
                    <>
                      {`${item.count} 个 · ${formatMoney(
                        item.amount_total,
                        metrics.currency,
                      )}`}
                      {item.amount_known_count > 0 &&
                      item.amount_unknown_count > 0 ? (
                        <PartialMark />
                      ) : null}
                    </>
                  }
                />
              ))
            )}
          </CardContent>
        </Card>
      </div>

      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <div>
              <CardTitle>阶段停留</CardTitle>
              <p className="mt-1 text-xs text-slate-500">
                从进入阶段到离开阶段的平均天数
              </p>
            </div>
          </CardHeader>
          <CardContent className="space-y-3">
            {metrics.stage_dwell.length === 0 ? (
              <EmptyState title="暂无阶段事件" />
            ) : (
              metrics.stage_dwell.map((item) => (
                <div
                  key={item.stage_code}
                  className="flex items-center justify-between text-xs"
                >
                  <span className="text-slate-600">
                    {STAGE_LABELS[item.stage_code] ?? item.stage_code}
                  </span>
                  <span className="font-medium text-slate-800">
                    {item.avg_days.toFixed(1)} 天
                    <span className="ml-2 font-normal text-slate-400">
                      {item.sample_size} 个样本
                    </span>
                  </span>
                </div>
              ))
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>团队聚合</CardTitle>
          </CardHeader>
          <CardContent>
            {metrics.teams.length === 0 ? (
              <EmptyState
                title="个人视角"
                description="团队聚合仅对经理及以上数据范围展示。"
              />
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <caption className="sr-only">团队聚合指标</caption>
                  <thead className="text-slate-400">
                    <tr>
                      <th scope="col" className="pb-2">
                        团队
                      </th>
                      <th scope="col" className="pb-2">
                        成员
                      </th>
                      <th scope="col" className="pb-2">
                        拜访
                      </th>
                      <th scope="col" className="pb-2">
                        商机
                      </th>
                      <th scope="col" className="pb-2">
                        金额
                      </th>
                      <th scope="col" className="pb-2">
                        逾期
                      </th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {metrics.teams.map((team) => (
                      <tr key={team.team_id}>
                        <td className="sticky left-0 bg-white py-2 font-medium text-slate-700 md:static">
                          {onSelectTeam && !ownerId ? (
                            <button
                              type="button"
                              onClick={() =>
                                onSelectTeam(team.team_id, team.team_name)
                              }
                              className="inline-flex items-center gap-1 text-left text-indigo-600 hover:text-indigo-700"
                            >
                              {team.team_name}
                              <span aria-hidden="true">→</span>
                            </button>
                          ) : (
                            team.team_name
                          )}
                        </td>
                        <td className="py-2 tabular-nums">{team.member_count}</td>
                        <td className="py-2 tabular-nums">{team.visit_count}</td>
                        <td className="py-2 tabular-nums">
                          {team.opportunity_count}
                        </td>
                        <td className="py-2 tabular-nums">
                          {formatMoney(team.amount_total, metrics.currency)}
                        </td>
                        <td className="py-2 tabular-nums">
                          {team.overdue_task_count}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}

const BASELINE_LABELS: Record<string, string> = {
  handoff_count: "数据交接次数",
  visit_to_opportunity_hours: "拜访到商机更新时间",
  hr_weekly_report_hours: "HR 周报制作耗时",
};

function BaselineSummary({ baselines }: { baselines: Baseline[] }) {
  const latest = new Map<string, Baseline>();
  for (const item of baselines) {
    if (!latest.has(item.metric_key)) latest.set(item.metric_key, item);
  }
  return (
    <Card>
      <CardHeader>
        <div>
          <CardTitle>人工基线</CardTitle>
          <p className="mt-1 text-xs text-slate-500">
            改造前的人工流程基线，用于 P5 效果对比。
          </p>
        </div>
        <Badge tone={latest.size ? "emerald" : "slate"}>
          {latest.size ? `${latest.size} 项已采集` : "未采集"}
        </Badge>
      </CardHeader>
      <CardContent>
        {latest.size === 0 ? (
          <EmptyState
            title="尚未采集基线"
            description="由 HR / 商务运营在工作台录入交接次数、拜访到商机更新时间与周报耗时。"
          />
        ) : (
          <div className="grid gap-3 sm:grid-cols-3">
            {Object.entries(BASELINE_LABELS).map(([key, label]) => {
              const item = latest.get(key);
              return (
                <div
                  key={key}
                  className="rounded-xl border border-slate-200 p-3"
                >
                  <p className="text-[11px] text-slate-500">{label}</p>
                  <p className="mt-1 text-sm font-semibold text-slate-800">
                    {item ? `${item.value} ${item.unit}` : "未采集"}
                  </p>
                  {item ? (
                    <p className="mt-1 text-[10px] text-slate-400">
                      {formatDate(item.collected_at)} · 样本 {item.sample_size}
                    </p>
                  ) : null}
                </div>
              );
            })}
          </div>
        )}
      </CardContent>
    </Card>
  );
}

function HrMetricsSection({
  dashboard,
  loading,
}: {
  dashboard?: HrDashboard;
  loading: boolean;
}) {
  if (loading) return <Skeleton className="h-48 w-full" />;
  if (!dashboard) return null;
  return (
    <div data-testid="hr-metrics">
      <Card>
        <CardHeader>
        <div>
          <CardTitle>团队经营聚合</CardTitle>
          <p className="mt-1 text-xs text-slate-500">
            仅展示团队、人数、拜访/商机数量、阶段分布与任务率；不含金额与客户敏感信息。
          </p>
        </div>
        <div className="flex items-center gap-2">
          <Badge tone="emerald">白名单</Badge>
          <a
            href="/api/dashboard/hr/export?days=90"
            className="inline-flex h-8 items-center gap-1 rounded-lg border border-slate-200 px-2 text-xs text-slate-600 transition hover:bg-slate-50"
          >
            <Download className="h-3.5 w-3.5" />
            导出 CSV
          </a>
        </div>
      </CardHeader>
      <CardContent>
        {dashboard.teams.length === 0 ? (
          <EmptyState
            title="暂无可展示团队"
            description={`小样本团队已抑制 ${dashboard.suppressed_team_count} 个。`}
          />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <caption className="sr-only">HR 白名单团队聚合</caption>
              <thead className="text-slate-400">
                <tr>
                  <th scope="col" className="pb-2">
                    团队
                  </th>
                  <th scope="col" className="pb-2">
                    成员
                  </th>
                  <th scope="col" className="pb-2">
                    拜访
                  </th>
                  <th scope="col" className="pb-2">
                    商机
                  </th>
                  <th scope="col" className="pb-2">
                    阶段分布
                  </th>
                  <th scope="col" className="pb-2">
                    完成率
                  </th>
                  <th scope="col" className="pb-2">
                    逾期率
                  </th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {dashboard.teams.map((team) => (
                  <tr key={team.team_id}>
                    <td className="sticky left-0 bg-white py-2 font-medium text-slate-700 md:static">
                      {team.team_name}
                    </td>
                    <td className="py-2 tabular-nums">{team.member_count}</td>
                    <td className="py-2 tabular-nums">{team.visit_count}</td>
                    <td className="py-2 tabular-nums">
                      {team.opportunity_count}
                    </td>
                    <td className="py-2">
                      {Object.entries(team.stage_distribution)
                        .map(
                          ([stage, count]) =>
                            `${STAGE_LABELS[stage] ?? stage} ${count}`,
                        )
                        .join(" · ") || "—"}
                    </td>
                    <td className="py-2 tabular-nums">
                      {formatRate(team.task_completion_rate)}
                    </td>
                    <td className="py-2 tabular-nums">
                      {formatRate(team.overdue_rate)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
            {dashboard.suppressed_team_count > 0 ? (
              <p className="mt-2 text-[10px] text-slate-400">
                已抑制 {dashboard.suppressed_team_count} 个小样本团队。
              </p>
            ) : null}
          </div>
        )}
      </CardContent>
      </Card>
    </div>
  );
}

function BaselineForm() {
  const queryClient = useQueryClient();
  const [metricKey, setMetricKey] = useState("handoff_count");
  const [value, setValue] = useState("");
  const [notes, setNotes] = useState("");
  const [error, setError] = useState<string | null>(null);
  const mutation = useMutation({
    mutationFn: () =>
      apiFetch<Baseline>("/dashboard/baselines", {
        method: "POST",
        body: JSON.stringify({
          metric_key: metricKey,
          value,
          unit:
            metricKey === "handoff_count"
              ? "次/周"
              : metricKey === "visit_to_opportunity_hours"
                ? "小时"
                : "小时/周",
          sample_size: 1,
          notes: notes || null,
        }),
      }),
    onSuccess: () => {
      setValue("");
      setNotes("");
      setError(null);
      void queryClient.invalidateQueries({
        queryKey: ["dashboard", "baselines"],
      });
    },
    onError: (err) => {
      setError(err instanceof ApiError ? err.message : "保存失败");
    },
  });
  return (
    <div data-testid="baseline-form">
      <Card>
        <CardHeader>
          <div>
            <CardTitle>录入人工基线</CardTitle>
            <p className="mt-1 text-xs text-slate-500">
              仅 HR / 商务运营可录入；录入后业务工作台可查看。
            </p>
          </div>
        </CardHeader>
        <CardContent className="space-y-3">
          {error ? <Alert>{error}</Alert> : null}
          <div className="grid gap-3 sm:grid-cols-2">
            <Field label="指标">
              <Select
                data-testid="baseline-metric"
                value={metricKey}
                onChange={(event) => setMetricKey(event.target.value)}
              >
                {Object.entries(BASELINE_LABELS).map(([key, label]) => (
                  <option key={key} value={key}>
                    {label}
                  </option>
                ))}
              </Select>
            </Field>
            <Field label="数值">
              <Input
                data-testid="baseline-value"
                inputMode="decimal"
                value={value}
                onChange={(event) => setValue(event.target.value)}
                placeholder="例如 12.5"
              />
            </Field>
          </div>
          <Field label="备注（可选）">
            <Input
              value={notes}
              onChange={(event) => setNotes(event.target.value)}
              placeholder="采集口径、样本周期等"
            />
          </Field>
          <Button
            data-testid="baseline-save"
            onClick={() => mutation.mutate()}
            loading={mutation.isPending}
            disabled={!value.trim()}
          >
            保存基线
          </Button>
        </CardContent>
      </Card>
    </div>
  );
}

function HrOverview() {
  const { user } = useAuth();
  const overview = useDashboardOverview();
  const hr = useHrDashboard(90);
  const baselines = useBaselines();

  return (
    <div className="space-y-6">
      <PageHeader
        title={`你好，${user?.name ?? ""}`}
        description="HR / 商务运营视图：仅展示白名单聚合指标。"
      />

      {overview.error ? <Alert>{overview.error.message}</Alert> : null}
      {hr.error ? <Alert>{hr.error.message}</Alert> : null}

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard
          label="客户总数"
          value={overview.data?.customer_count ?? "—"}
          icon={<Users className="h-5 w-5" />}
          tone="indigo"
        />
        <StatCard
          label="拜访总数"
          value={overview.data?.visit_count ?? "—"}
          icon={<CalendarClock className="h-5 w-5" />}
          tone="sky"
        />
        <StatCard
          label="商机总数"
          value={overview.data?.opportunity_count ?? "—"}
          icon={<LayoutGrid className="h-5 w-5" />}
          tone="emerald"
        />
        <StatCard
          label="待办任务"
          value={overview.data?.open_task_count ?? "—"}
          hint={
            overview.data
              ? `其中逾期 ${overview.data.overdue_task_count} 条`
              : undefined
          }
          icon={<ListChecks className="h-5 w-5" />}
          tone="amber"
        />
      </div>

      <HrMetricsSection dashboard={hr.data} loading={hr.isLoading} />

      <BaselineSummary baselines={baselines.data ?? []} />

      <BaselineForm />

      <Card>
        <CardHeader>
          <div>
            <CardTitle>字段白名单</CardTitle>
            <p className="mt-1 text-xs text-slate-500">
              当前 HR 视图只返回计数，不包含客户名称、联系人、单笔金额、拜访原文和附件。
            </p>
          </div>
          <Badge tone="emerald">白名单</Badge>
        </CardHeader>
        <CardContent className="text-xs leading-6 text-slate-600">
          团队名称、商务人员姓名、拜访次数、商机数量、阶段分布、任务完成率与逾期率属于允许范围；
          单笔金额与客户敏感信息不会返回。完整经营看板与图表将在 P5 提供。
        </CardContent>
      </Card>

      <DefinitionFooter periodLabel="近 90 天滚动窗口" />
    </div>
  );
}
