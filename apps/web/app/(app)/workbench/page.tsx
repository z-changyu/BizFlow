"use client";

import Link from "next/link";
import {
  AlertTriangle,
  ArrowUpRight,
  CalendarClock,
  LayoutGrid,
  ListChecks,
  Users,
} from "lucide-react";

import {
  Alert,
  Badge,
  Card,
  CardContent,
  CardHeader,
  CardTitle,
  EmptyState,
  PageHeader,
  Skeleton,
  StatCard,
} from "@/components/ui";
import { useAuth } from "@/lib/auth";
import {
  isOverdue,
  TASK_PRIORITY_LABELS,
  VISIT_STATUS_LABELS,
} from "@/lib/constants";
import { formatDate, formatDateTime } from "@/lib/format";
import {
  useCustomerMap,
  useDashboardOverview,
  useOpportunities,
  useTasks,
  useUserMap,
  useVisits,
} from "@/lib/hooks";

export default function WorkbenchPage() {
  const { user } = useAuth();
  if (!user) return null;
  if (user.role_code === "hr_ops") return <HrOverview />;
  return <BusinessWorkbench />;
}

function BusinessWorkbench() {
  const { user } = useAuth();
  const customers = useCustomerMap();
  const opportunities = useOpportunities();
  const tasks = useTasks({ status: "open" });
  const visits = useVisits();
  const canSeeUsers =
    user?.role_code === "sales_manager" || user?.role_code === "admin";
  const userMap = useUserMap(canSeeUsers);

  const openTasks = tasks.data ?? [];
  const overdue = openTasks.filter((task) => isOverdue(task.due_at));
  const recentVisits = (visits.data ?? []).slice(0, 5);
  const upcomingTasks = openTasks.slice(0, 5);
  const error = customers.error ?? opportunities.error ?? tasks.error ?? visits.error;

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
    </div>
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

function HrOverview() {
  const { user } = useAuth();
  const overview = useDashboardOverview();

  return (
    <div className="space-y-6">
      <PageHeader
        title={`你好，${user?.name ?? ""}`}
        description="HR / 商务运营视图：仅展示白名单聚合指标。"
      />

      {overview.error ? <Alert>{overview.error.message}</Alert> : null}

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
    </div>
  );
}
